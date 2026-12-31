"""二期：月结全自动（平台侧）——对所有启用租户计算周期佣金，并生成平台↔团队长 20% 结算单。

- 已打款 / 已没收的周期跳过（compute_period 会拒绝重算）
- 无结算数据的租户跳过
- 幂等：平台结算单已 paid 的跳过，其余按最新结算数据刷新
"""
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import audit
from ..models import PlatformSettlement, SettlementItem, Tenant
from .commission import compute_period
from .signal_shares import generate_signal_shares

Q = Decimal("0.000001")
ZERO = Decimal("0")


def q(x: Decimal) -> Decimal:
    return Decimal(x).quantize(Q, rounding=ROUND_HALF_UP)


def generate_platform_settlements(db: Session, period: str) -> list[dict]:
    """按租户+周期生成/刷新平台 20% 结算单（平台收入 = 客户利润 20%，团队计酬池 = 业绩费合计）。"""
    out: list[dict] = []
    for t in db.scalars(select(Tenant).order_by(Tenant.id)).all():
        items = db.scalars(
            select(SettlementItem).where(SettlementItem.tenant_id == t.id, SettlementItem.period == period)
        ).all()
        if not items:
            continue
        profit = sum((i.net_profit for i in items), ZERO)
        pool = sum((i.performance_fee for i in items), ZERO)
        share = q(profit * Decimal("0.20"))
        row = db.scalar(
            select(PlatformSettlement).where(
                PlatformSettlement.tenant_id == t.id, PlatformSettlement.period == period
            )
        )
        if row is not None and row.status == "paid":
            out.append({"tenant_id": t.id, "tenant_code": t.code, "period": period, "skipped": "已结算"})
            continue
        if row is None:
            row = PlatformSettlement(tenant_id=t.id, period=period, route=t.platform_route)
            db.add(row)
        row.route = t.platform_route
        row.customer_profit = q(profit)
        row.platform_share = share
        row.tenant_pool = q(pool)
        db.flush()
        out.append(
            {
                "id": row.id,
                "tenant_id": t.id,
                "tenant_code": t.code,
                "period": period,
                "route": row.route,
                "customer_profit": str(row.customer_profit),
                "platform_share": str(row.platform_share),
                "tenant_pool": str(row.tenant_pool),
                "status": row.status,
            }
        )
    return out


def close_period(db: Session, period: str, actor_user_id: int | None) -> dict:
    """月结：全部启用租户计算该周期佣金 → 生成平台结算单。可重复调用（幂等）。"""
    tenants = db.scalars(select(Tenant).where(Tenant.status == "active").order_by(Tenant.id)).all()
    computed: list[dict] = []
    skipped: list[dict] = []
    for t in tenants:
        try:
            summary = compute_period(db, t.id, period, actor_user_id)
        except ValueError as exc:
            db.rollback()
            skipped.append({"tenant_id": t.id, "tenant_code": t.code, "reason": str(exc)})
            continue
        computed.append(
            {
                "tenant_id": t.id,
                "tenant_code": t.code,
                "pool_total": str(summary.pool_total),
                "payable_total": str(summary.payable_total),
                "residual_total": str(summary.residual_total),
            }
        )
    platform = generate_platform_settlements(db, period)
    # 信号源分成（平台 20% 中单列）：月结时同步生成/刷新
    signal_shares = generate_signal_shares(db, period)
    audit(
        db,
        None,
        actor_user_id,
        "platform.period.close",
        f"period={period} computed={len(computed)} skipped={len(skipped)} platform_rows={len(platform)} signal_shares={len(signal_shares)}",
    )
    db.commit()
    return {"period": period, "computed": computed, "skipped": skipped, "platform_settlements": platform, "signal_shares": signal_shares}
