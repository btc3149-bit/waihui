"""历史业绩导入认证（P2 批次 2）：解析 + 留证 + 防伪三道。

设计（拍板稿 `docs/信号源-多券商接入-采集开放跟单收口-方案.md` §5 P1）：
- 作者上传历史对账单 CSV（≤2MB，UTF-8，首行表头 `period,net_profit[,deposit,withdrawal]`），
  period 为 `YYYY-MM`；**不进 settlements**，不污染分成口径，只做展示层徽章。
- 防伪三道：
  1. 文件 SHA256 留档（同信号同哈希去重 → 409）；
  2. 与平台已有结算流水（broker + master 匹配口径同 signal_stats）重叠月交叉比对，不一致记入 anomalies；
  3. 异常检测：单月收益率相对 base_capital > 15%（复用榜单异常阈值）、月份断档、出金后盈利口径提示。
- 核验状态机 pending → verified / rejected，只由超管写；徽章随核验结果驱动
  `signal_sources.history_source`（imported_verified / imported_unverified）。

纯解析函数无 DB 依赖，可直接单测；交叉比对需要 admin 会话。
"""
import csv
import hashlib
import io
import re
from calendar import monthrange
from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Settlement, SettlementItem

IMPORT_MAX_BYTES = 2 * 1024 * 1024  # 与 CSV 导入 ≤2MB 边界一致
BASE_CAPITAL_DEFAULT = Decimal("10000")  # 与 signal_stats base_capital 默认口径一致
MAX_SINGLE_PERIOD_RETURN_PCT = Decimal("15")  # 复用榜单单期异常阈值

_PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class ImportParseError(ValueError):
    """解析失败（表头缺失 / 行格式错误 / period 非法等）。"""


def file_digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _next_month(period: str) -> str:
    y, m = int(period[:4]), int(period[5:7])
    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return f"{y:04d}-{m:02d}"


def parse_statement_csv(text: str, base_capital: Decimal | None = None) -> dict:
    """解析历史对账单 CSV → {months, total_profit, month_count, win_ratio, period_start, period_end}。

    表头：`period,net_profit`（必填），`deposit,withdrawal`（可选，出/入金）。金额全程 Decimal。
    """
    base = Decimal(str(base_capital)) if base_capital is not None else BASE_CAPITAL_DEFAULT
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise ImportParseError("CSV 为空或没有表头")
    fields = [f.strip().lstrip("\ufeff").lower() for f in reader.fieldnames]
    if "period" not in fields or "net_profit" not in fields:
        raise ImportParseError("CSV 表头必须包含 period 与 net_profit 列")
    has_flow = "deposit" in fields and "withdrawal" in fields

    months: list[dict] = []
    seen: set[str] = set()
    for i, row in enumerate(reader, start=2):
        raw = { (k or "").strip().lstrip("\ufeff").lower(): (v or "").strip() for k, v in row.items() if k is not None }
        period = raw.get("period", "")
        if not period:
            continue
        if not _PERIOD_RE.match(period):
            raise ImportParseError(f"CSV 第 {i} 行 period 非法（需 YYYY-MM）：{period!r}")
        if period in seen:
            raise ImportParseError(f"CSV 第 {i} 行 period 重复：{period}")
        seen.add(period)
        try:
            pnl = Decimal(raw.get("net_profit", "0") or "0")
        except InvalidOperation as exc:
            raise ImportParseError(f"CSV 第 {i} 行 net_profit 非数字：{raw.get('net_profit')!r}") from exc
        entry = {"period": period, "net_profit": str(pnl)}
        if has_flow:
            try:
                dep = Decimal(raw.get("deposit", "0") or "0")
                wdr = Decimal(raw.get("withdrawal", "0") or "0")
            except InvalidOperation as exc:
                raise ImportParseError(f"CSV 第 {i} 行 deposit/withdrawal 非数字") from exc
            entry["deposit"] = str(dep)
            entry["withdrawal"] = str(wdr)
        months.append(entry)

    if not months:
        raise ImportParseError("CSV 没有有效数据行")

    months.sort(key=lambda m: m["period"])
    period_start, period_end = months[0]["period"], months[-1]["period"]

    # 月份断档：period_start..period_end 之间缺失的自然月
    gaps: list[str] = []
    cur = period_start
    while cur < period_end:
        cur = _next_month(cur)
        if cur < period_end and cur not in seen:
            gaps.append(cur)

    total_profit = sum(Decimal(m["net_profit"]) for m in months)
    month_count = len(months)
    win_ratio = (Decimal(sum(1 for m in months if Decimal(m["net_profit"]) > 0)) / Decimal(month_count)).quantize(
        Decimal("0.0001")
    )

    # 异常检测
    anomalies: list[str] = []
    anomaly_months: list[str] = []
    for m in months:
        ret_pct = (Decimal(m["net_profit"]) / base * Decimal("100")) if base > 0 else Decimal("0")
        if ret_pct > MAX_SINGLE_PERIOD_RETURN_PCT:
            anomaly_months.append(m["period"])
    if anomaly_months:
        anomalies.append(f"single_period_return_above_{MAX_SINGLE_PERIOD_RETURN_PCT}%:{','.join(anomaly_months)}")
    if gaps:
        anomalies.append(f"month_gaps:{','.join(gaps)}")
    # 出金后盈利口径提示（有出入金列且出金 > 0 的月份存在）
    if has_flow and any(Decimal(m.get("withdrawal", "0")) > 0 for m in months):
        anomalies.append("withdrawal_present:收益口径可能受出金影响，核验时注意")

    return {
        "months": months,
        "total_profit": str(total_profit),
        "month_count": month_count,
        "win_ratio": str(win_ratio),
        "period_start": period_start,
        "period_end": period_end,
        "gaps": gaps,
        "anomaly_months": anomaly_months,
        "base_capital": str(base),
    }


def cross_check_overlap(db: Session, broker_aliases_: list[str], master_account: str, parsed: dict) -> list[str]:
    """与平台已有结算流水重叠月交叉比对：月度客户利润与导入 net_profit 不一致 → 记入 anomalies。

    返回 anomalies 追加项列表（含 mismatch 周期明细，供超管核验参考；不自动拒绝）。
    """
    if not broker_aliases_ or not (master_account or "").strip():
        return ["cross_check_skipped:信号未绑定券商/master，无法与平台流水比对"]
    master = master_account.strip()
    months = {m["period"]: Decimal(m["net_profit"]) for m in parsed.get("months", [])}
    if not months:
        return []
    rows = db.execute(
        select(Settlement.period.label("period"), func.coalesce(func.sum(SettlementItem.net_profit), 0).label("pnl"))
        .join(Settlement, SettlementItem.settlement_id == Settlement.id)
        .where(
            func.lower(func.trim(Settlement.broker)).in_([a.lower() for a in broker_aliases_]),
            func.trim(Settlement.master_account) == master,
            Settlement.period.in_(list(months)),
        )
        .group_by(Settlement.period)
    ).all()
    mismatches: list[str] = []
    for r in rows:
        platform_pnl = Decimal(str(r.pnl or 0))
        imported = months.get(r.period)
        if imported is not None and platform_pnl != imported:
            mismatches.append(f"{r.period}:platform={platform_pnl},imported={imported}")
    if mismatches:
        return [f"cross_check_mismatch:{';'.join(mismatches[:20])}"]
    if rows:
        return [f"cross_check_ok:{len(rows)} 个重叠月与平台流水一致"]
    return ["cross_check_no_overlap:平台无该券商/master 的重叠月流水，无法交叉验证"]


def month_count_between(start: str, end: str) -> int:
    """两个 YYYY-MM 之间的自然月数（含首尾）。"""
    if not (_PERIOD_RE.match(start) and _PERIOD_RE.match(end)):
        return 0
    sy, sm = int(start[:4]), int(start[5:7])
    ey, em = int(end[:4]), int(end[5:7])
    return (ey - sy) * 12 + (em - sm) + 1


def days_in_month(period: str) -> int:
    return monthrange(int(period[:4]), int(period[5:7]))[1]


def imported_period_span_months(parsed: dict) -> int:
    """导入覆盖的月跨度（含断档），用于新秀榜观察期提示。"""
    return month_count_between(parsed.get("period_start", ""), parsed.get("period_end", ""))


def today_period(today: date | None = None) -> str:
    d = today or date.today()
    return f"{d.year:04d}-{d.month:02d}"
