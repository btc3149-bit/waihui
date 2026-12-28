"""MT5 流水 → 统一结算单（纯函数，便于非 Windows 环境测试）。

MT5 成交（deal）字段：ticket / type / time / profit / comment / external_id ...
- type == 2 是 DEAL_TYPE_BALANCE（入金/出金/业绩费划转等余额类操作）
- 业绩费入账：master 账户收到来自 investor 的正向余额类成交，comment（或 external_id）带投资者账号
- 净利润 = 业绩费 / fee_rate（业绩费率默认 20%，即利润的 20% 进团队计酬池）
"""
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
import re

Q = Decimal("0.000001")
ZERO = Decimal("0")


def q(x: Decimal) -> Decimal:
    return Decimal(x).quantize(Q, rounding=ROUND_HALF_UP)


def period_range(period: str) -> tuple[datetime, datetime]:
    """'YYYY-MM' -> (当月 1 日 00:00, 次月 1 日 00:00)，左闭右开。"""
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", period or ""):
        raise ValueError(f"周期格式必须为 YYYY-MM：{period!r}")
    year, month = int(period[:4]), int(period[5:7])
    start = datetime(year, month, 1)
    end = datetime(year + 1, 1, 1) if month == 12 else datetime(year, month + 1, 1)
    return start, end


def previous_period(today: date | None = None) -> str:
    today = today or date.today()
    year, month = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
    return f"{year:04d}-{month:02d}"


def default_external_ref(broker: str, master_account: str, period: str) -> str:
    return f"mt5:{broker}:{master_account or 'default'}:{period}"


def build_settlement(
    deals: list[dict],
    *,
    period: str,
    broker: str,
    master_account: str,
    cfg,
    external_ref: str | None = None,
) -> tuple[dict, dict]:
    """把 master 账户的成交列表转成统一结算单 payload + 识别报告。"""
    if cfg.fee_rate <= 0:
        raise ValueError("fee_rate 必须大于 0")
    comment_re = re.compile(cfg.comment_regex) if cfg.comment_regex else None
    login_re = re.compile(cfg.investor_login_regex)
    deal_types = set(cfg.deal_types)

    agg: dict[str, dict] = {}
    skipped: list[dict] = []
    scanned = 0
    for d in deals:
        scanned += 1
        try:
            dtype = int(d.get("type", -1))
        except (TypeError, ValueError):
            continue
        if dtype not in deal_types:
            continue
        try:
            amount = Decimal(str(d.get("profit", 0)))
        except Exception:
            continue
        text = f"{d.get('comment', '')} {d.get('external_id', '')}"
        if amount <= 0:
            continue
        if comment_re is not None and not comment_re.search(text):
            continue
        m = login_re.search(text)
        if not m:
            skipped.append({"ticket": d.get("ticket"), "comment": str(d.get("comment", ""))[:80], "reason": "无法识别投资者账号"})
            continue
        login = m.group(1)
        slot = agg.setdefault(login, {"fee": ZERO, "count": 0})
        slot["fee"] += amount
        slot["count"] += 1

    items = [
        {
            "investor_account": login,
            "net_profit": str(q(slot["fee"] / cfg.fee_rate)),
            "performance_fee": str(q(slot["fee"])),
            "hwm_flag": bool(cfg.hwm_flag),
        }
        for login, slot in sorted(agg.items())
    ]
    payload = {
        "period": period,
        "broker": broker,
        "master_account": master_account,
        "external_ref": external_ref or default_external_ref(broker, master_account, period),
        "items": items,
        "adjustments": [],
    }
    report = {
        "scanned_deals": scanned,
        "matched_investors": len(items),
        "total_fee": str(q(sum((slot["fee"] for slot in agg.values()), ZERO))),
        "skipped": skipped,
    }
    return payload, report
