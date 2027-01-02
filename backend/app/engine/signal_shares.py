"""信号源分成（步骤 4）：平台 20% 服务费中单列为信号源分成，平台级台账、线下结算。

口径（与平台结算单一致）：
- 匹配：结算明细所属结算单的 broker == 信号源绑定券商名称，且 master_account == 信号源 master_account（跨租户）
- 每个租户：客户利润 = Σ net_profit；平台服务费 = 客户利润 × 20%（q 到 6 位，与 PlatformSettlement.platform_share 同口径）
- 信号源分成 = 平台服务费 × 分成比例%（share_pct，按信号源配置，0~100）；平台留存 = 平台服务费 - 信号源分成
- 仅对「已上架（raising/running/paused）+ 已绑券商 + 填了 master 账户 + share_pct > 0」的信号源生成
- 亏损月按同一公式为负数（冲减），与平台结算口径一致
- 不影响团队计酬池 / 99% 封顶 / 月结单；分成记在平台账上，线下结算（状态 accrued → settled）
- 幂等：已 settled 的行跳过不改；未结算行按最新数据刷新；不再匹配的未结算行删除
"""
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Broker, Settlement, SettlementItem, SignalShare, SignalSource, Tenant
from .signal_stats import broker_aliases

PUBLIC_STATUSES = ("raising", "running", "paused")
PLATFORM_RATE = Decimal("0.20")
Q = Decimal("0.000001")
Q4 = Decimal("0.0001")
ZERO = Decimal("0")


def _q(x: Decimal) -> Decimal:
    return Decimal(x).quantize(Q, rounding=ROUND_HALF_UP)


def _q4(x: Decimal) -> Decimal:
    return Decimal(x).quantize(Q4, rounding=ROUND_HALF_UP)


def share_out(r: SignalShare) -> dict:
    return {
        "id": r.id,
        "signal_source_id": r.signal_source_id,
        "signal_code": r.signal_code,
        "signal_name": r.signal_name,
        "period": r.period,
        "broker_name": r.broker_name,
        "master_account": r.master_account,
        "customer_profit": str(r.customer_profit),
        "platform_fee": str(r.platform_fee),
        "share_pct": str(r.share_pct),
        "share_amount": str(r.share_amount),
        "platform_retained": str(r.platform_retained),
        "details": r.details or [],
        "status": r.status,
        "settled_at": r.settled_at.isoformat() if r.settled_at else None,
        "settled_note": r.settled_note or "",
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


def _tenant_profits(db: Session, broker: Broker, master_account: str, period: str) -> list[tuple[int, Decimal]]:
    stmt = (
        select(SettlementItem.tenant_id, SettlementItem.net_profit)
        .join(Settlement, SettlementItem.settlement_id == Settlement.id)
        .where(
            func.lower(func.trim(Settlement.broker)).in_(broker_aliases(broker)),
            func.trim(Settlement.master_account) == master_account,
            SettlementItem.period == period,
        )
    )
    grouped: dict[int, Decimal] = {}
    for tid, profit in db.execute(stmt).all():
        grouped[tid] = grouped.get(tid, ZERO) + Decimal(str(profit or 0))
    return sorted(grouped.items())


def _calc_details(rows: list[tuple[int, Decimal]], pct: Decimal, tenant_codes: dict[int, str]) -> tuple[list[dict], Decimal, Decimal, Decimal]:
    details: list[dict] = []
    tot_profit = tot_fee = tot_share = ZERO
    for tid, profit_raw in rows:
        profit = _q(profit_raw)
        fee = _q(profit * PLATFORM_RATE)
        share = _q(fee * pct / Decimal("100"))
        details.append(
            {
                "tenant_id": tid,
                "tenant_code": tenant_codes.get(tid, str(tid)),
                "customer_profit": str(profit),
                "platform_fee": str(fee),
                "share_amount": str(share),
            }
        )
        tot_profit += profit
        tot_fee += fee
        tot_share += share
    return details, _q(tot_profit), _q(tot_fee), _q(tot_share)


def generate_signal_shares(db: Session, period: str) -> list[dict]:
    """生成/刷新某周期的信号源分成台账。调用方负责 commit。"""
    tenant_codes = {t.id: t.code for t in db.scalars(select(Tenant)).all()}
    signals = db.scalars(
        select(SignalSource)
        .where(
            SignalSource.status.in_(PUBLIC_STATUSES),
            SignalSource.broker_id.is_not(None),
            SignalSource.master_account != "",
            SignalSource.platform_share_pct > 0,
        )
        .order_by(SignalSource.sort_order, SignalSource.id)
    ).all()

    out: list[dict] = []
    kept_ids: set[int] = set()
    for sig in signals:
        broker = db.get(Broker, sig.broker_id)
        if broker is None:
            continue
        # 采集开放、跟单收口：分成口径只认合作券商流水；非合作券商信号仅业绩展示
        if not broker.is_partner:
            continue
        master = (sig.master_account or "").strip()
        if not master:
            continue
        rows = _tenant_profits(db, broker, master, period)
        if not rows:
            continue
        pct = _q4(sig.platform_share_pct or ZERO)
        details, total_profit, total_fee, total_share = _calc_details(rows, pct, tenant_codes)
        retained = _q(total_fee - total_share)

        share = db.scalar(
            select(SignalShare).where(SignalShare.signal_source_id == sig.id, SignalShare.period == period)
        )
        if share is not None and share.status == "settled":
            kept_ids.add(share.id)
            out.append({**share_out(share), "skipped": "已结算"})
            continue
        if share is None:
            share = SignalShare(signal_source_id=sig.id, period=period)
            db.add(share)
        share.signal_code = sig.code
        share.signal_name = sig.name
        share.broker_name = broker.name
        share.master_account = master
        share.customer_profit = total_profit
        share.platform_fee = total_fee
        share.share_pct = pct
        share.share_amount = total_share
        share.platform_retained = retained
        share.details = details
        share.status = "accrued"
        db.flush()
        kept_ids.add(share.id)
        out.append(share_out(share))

    # 清理不再匹配（分成比例改 0 / 券商或 master 变更 / 下线 / 流水删除）的未结算行
    stale = db.scalars(
        select(SignalShare).where(SignalShare.period == period, SignalShare.status == "accrued")
    ).all()
    for r in stale:
        if r.id not in kept_ids:
            db.delete(r)
    db.flush()
    return out
