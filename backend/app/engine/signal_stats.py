"""信号源业绩自动计算（步骤 3）。

口径（全部基于结算流水 SettlementItem.net_profit，跨租户按「券商名称 + master 账户」聚合）：
- 匹配：Settlement.broker == 信号源所属券商名称 且 Settlement.master_account == 信号源 master_account
- 每期盈亏 period_pnl = Σ net_profit
- 收益率 = period_pnl / 基准资金(base_capital) × 100%；近 N 月 = 以最新数据周期为终点往前 N 个自然月（含最新周期）的盈亏合计 / 基准资金
- 净值曲线：起点 1.0，每期 nav = 1 + 累计盈亏 / 基准资金
- 最大回撤：净值曲线从峰值到谷底的最大跌幅 %
- 胜率：结算明细中 net_profit > 0 的条数 / net_profit != 0 的条数 × 100%
- 运行天数：填了 start_date 按 start_date 到今天；否则最早有流水的周期 1 号到今天
- 跟单人数：匹配流水里的 distinct investor_account_no 数
- 跟单规模（stat_aum）不做自动估算，保留人工填写值
"""
import logging
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..database import AdminSessionLocal
from ..models import Broker, Settlement, SettlementItem, SignalSource, utcnow
from sqlalchemy import func

logger = logging.getLogger("app.signal_stats")

PCT_Q = Decimal("0.0001")
NAV_Q = Decimal("0.00000001")


def _r4(x: Decimal) -> Decimal:
    return Decimal(x).quantize(PCT_Q, rounding=ROUND_HALF_UP)


def _month_index(period: str) -> int:
    y, m = period.split("-")
    return int(y) * 12 + (int(m) - 1)


def compute_signal_stats(
    periods: list[dict],
    base_capital: Decimal,
    start_date: str = "",
    today: date | None = None,
) -> dict | None:
    """纯函数：由每期聚合流水计算信号源业绩指标（无 DB 依赖，可单测）。

    periods: [{"period": "YYYY-MM", "pnl": Decimal, "n_win": int, "n_nonzero": int, ...}]
    """
    today = today or date.today()
    base = Decimal(str(base_capital))
    if base <= 0:
        raise ValueError("基准资金必须大于 0")
    rows = sorted([p for p in periods if p.get("period")], key=lambda x: x["period"])
    if not rows:
        return None

    cum = Decimal("0")
    peak = Decimal("1")
    max_dd = Decimal("0")
    curve: list[dict] = []
    for r in rows:
        pnl = Decimal(str(r.get("pnl") or 0))
        cum += pnl
        nav = Decimal("1") + cum / base
        if nav > peak:
            peak = nav
        if peak > 0:
            dd = (peak - nav) / peak * Decimal("100")
            if dd > max_dd:
                max_dd = dd
        curve.append(
            {
                "period": r["period"],
                "pnl": str(pnl.quantize(NAV_Q, rounding=ROUND_HALF_UP)),
                "nav": str(nav.quantize(NAV_Q, rounding=ROUND_HALF_UP)),
                "return_pct": str(_r4(pnl / base * Decimal("100"))),
            }
        )

    latest_idx = _month_index(rows[-1]["period"])

    def window(n_months: int) -> Decimal:
        total = Decimal("0")
        for r in rows:
            if _month_index(r["period"]) > latest_idx - n_months:
                total += Decimal(str(r.get("pnl") or 0))
        return total

    n_win = sum(int(r.get("n_win") or 0) for r in rows)
    n_nonzero = sum(int(r.get("n_nonzero") or 0) for r in rows)
    win_rate = _r4(Decimal(n_win) / Decimal(n_nonzero) * Decimal("100")) if n_nonzero else None

    first = rows[0]["period"]
    start = None
    if start_date:
        try:
            start = date.fromisoformat(start_date)
        except ValueError:
            start = None
    if start is None:
        start = date(int(first[:4]), int(first[5:7]), 1)
    days = (today - start).days
    if days < 0:
        days = 0

    return {
        "return_total": _r4(cum / base * Decimal("100")),
        "return_1m": _r4(window(1) / base * Decimal("100")),
        "return_3m": _r4(window(3) / base * Decimal("100")),
        "return_6m": _r4(window(6) / base * Decimal("100")),
        "return_12m": _r4(window(12) / base * Decimal("100")),
        "max_drawdown": _r4(max_dd),
        "win_rate": win_rate,
        "running_days": days,
        "equity_curve": curve,
    }


def broker_aliases(broker: Broker) -> list[str]:
    """券商匹配别名：接入目录里的名称与编码（去首尾空格、忽略大小写）。

    结算单/connector 推送里的 broker 是自由文本，可能填名称（如 "EC Markets"）也可能填编码（如 "ecmarkets"），
    两种都认；仍不匹配时请在「接入管理」核对券商名称。
    """
    vals = {(broker.name or "").strip().lower(), (broker.code or "").strip().lower()}
    return sorted(v for v in vals if v)


def _period_rows(db: Session, broker: Broker, master_account: str) -> list[dict]:
    stmt = (
        select(
            Settlement.period.label("period"),
            func.coalesce(func.sum(SettlementItem.net_profit), 0).label("pnl"),
            func.count(SettlementItem.id).label("n_items"),
            func.coalesce(func.sum(case((SettlementItem.net_profit > 0, 1), else_=0)), 0).label("n_win"),
            func.coalesce(func.sum(case((SettlementItem.net_profit != 0, 1), else_=0)), 0).label("n_nonzero"),
        )
        .join(Settlement, SettlementItem.settlement_id == Settlement.id)
        .where(
            func.lower(func.trim(Settlement.broker)).in_(broker_aliases(broker)),
            func.trim(Settlement.master_account) == master_account,
        )
        .group_by(Settlement.period)
        .order_by(Settlement.period)
    )
    return [
        {
            "period": r.period,
            "pnl": Decimal(str(r.pnl or 0)),
            "n_items": int(r.n_items or 0),
            "n_win": int(r.n_win or 0),
            "n_nonzero": int(r.n_nonzero or 0),
        }
        for r in db.execute(stmt).all()
    ]


def _followers(db: Session, broker: Broker, master_account: str) -> int:
    stmt = (
        select(func.count(func.distinct(SettlementItem.investor_account_no)))
        .join(Settlement, SettlementItem.settlement_id == Settlement.id)
        .where(
            func.lower(func.trim(Settlement.broker)).in_(broker_aliases(broker)),
            func.trim(Settlement.master_account) == master_account,
        )
    )
    return int(db.scalar(stmt) or 0)


def recompute_signal_stats(db: Session, signal: SignalSource, today: date | None = None) -> dict:
    """按信号源绑定的券商 + master 账户，从结算流水重算业绩并写回 signal。

    无匹配数据或信息不全时不改动现有业绩，返回 {"computed": False, "reason": ...}。
    调用方负责 commit。
    """
    if signal.broker_id is None:
        return {"computed": False, "reason": "未绑定所属券商"}
    broker = db.get(Broker, signal.broker_id)
    if broker is None:
        return {"computed": False, "reason": "所属券商不存在"}
    master = (signal.master_account or "").strip()
    if not master:
        return {"computed": False, "reason": "未填写 master 账户"}
    rows = _period_rows(db, broker, master)
    if not rows:
        return {"computed": False, "reason": f"无匹配结算流水（券商={broker.name} master={master}）"}
    stats = compute_signal_stats(rows, signal.base_capital or Decimal("10000"), signal.start_date or "", today=today)
    followers = _followers(db, broker, master)

    signal.stat_return_total = stats["return_total"]
    signal.stat_return_1m = stats["return_1m"]
    signal.stat_return_3m = stats["return_3m"]
    signal.stat_return_6m = stats["return_6m"]
    signal.stat_return_12m = stats["return_12m"]
    signal.stat_max_drawdown = stats["max_drawdown"]
    signal.stat_win_rate = stats["win_rate"]
    signal.stat_running_days = stats["running_days"]
    signal.stat_followers = followers
    # stat_aum 不做自动估算（保留人工填写值）
    signal.equity_curve = stats["equity_curve"]
    signal.stats_source = "auto"
    signal.stats_updated_at = utcnow()
    return {
        "computed": True,
        "periods": len(rows),
        "followers": followers,
        "stats": {k: (str(v) if v is not None else None) for k, v in stats.items() if k != "equity_curve"},
    }


def refresh_signal_stats_for_master(broker: str, master_account: str) -> int:
    """结算流水导入后自动刷新匹配信号源的业绩（独立超管会话；异常只记日志，不影响导入结果）。"""
    broker_name = (broker or "").strip()
    master = (master_account or "").strip()
    if not broker_name or not master:
        return 0
    db = AdminSessionLocal()
    try:
        # 券商匹配与业绩口径一致：名称或编码（去空格、忽略大小写）
        key = broker_name.lower()
        broker_ids = [
            b.id
            for b in db.scalars(select(Broker)).all()
            if key in broker_aliases(b)
        ]
        if not broker_ids:
            return 0
        sigs = db.scalars(
            select(SignalSource).where(
                SignalSource.broker_id.in_(broker_ids), SignalSource.master_account == master
            )
        ).all()
        refreshed = 0
        for s in sigs:
            if recompute_signal_stats(db, s).get("computed"):
                refreshed += 1
        if refreshed:
            db.commit()
        return refreshed
    except Exception:  # noqa: BLE001 - 业绩刷新失败不能影响结算导入
        db.rollback()
        logger.exception("自动刷新信号源业绩失败 broker=%s master=%s", broker_name, master)
        return 0
    finally:
        db.close()
