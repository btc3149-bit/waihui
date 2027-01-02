"""信号源榜单 v1（P1）：入选门槛 + 综合分（可解释、因子公开）。

纯函数模块（无 DB 依赖，可直接单测）。

入选门槛（硬门，§4.5；全部满足才进榜）：
1. 验证等级 >= L2（券商对账口径；L0 自报 / L1 人工录入不进榜）
2. 业绩来源 `stats_source == "auto"`（券商对账自动计算）
3. 已结算周期 >= 2 期（`equity_curve` 期数）
4. 运行天数 >= 60 天
5. 最大回撤 <= 30%
6. 未标记 stale（`stale_at` 为空）

综合分（0~100，五因子公开，权重合计 1.0）：
- 收益稳定性 0.30：equity_curve 中 `return_pct > 0` 的期数占比
- 回撤控制   0.25：max(0, 1 - 最大回撤 / 100)
- 成熟度     0.15：min(运行天数, 365) / 365
- 验证等级   0.15：L2 = 0.7，L3 = 1.0
- 跟单热度   0.15：min(跟单人数, 100) / 100

异常降权：任一期 `return_pct > 15%` → 综合分 × 0.5（单期暴涨视为异常，仍可上榜但靠后；
对齐 MQL5「周增速 > 15% 归零」思路，这里用降权而非直接剔除，避免误伤真实行情月）。
"""
from decimal import ROUND_HALF_UP, Decimal

RULES_VERSION = "v1"

# 门槛
MIN_VERIFICATION = "L2"
MIN_PERIODS = 2
MIN_RUNNING_DAYS = 60
MAX_DRAWDOWN_PCT = Decimal("30")
NEW_SIGNAL_DAYS = 180
MAX_SINGLE_PERIOD_RETURN_PCT = Decimal("15")

# 综合分权重（合计 1.0）
WEIGHTS = {
    "stability": Decimal("0.30"),
    "drawdown_control": Decimal("0.25"),
    "maturity": Decimal("0.15"),
    "verification": Decimal("0.15"),
    "followers": Decimal("0.15"),
}
ANOMALY_FACTOR = Decimal("0.5")

VERIFICATION_RANK = {"L0": 0, "L1": 1, "L2": 2, "L3": 3}
VERIFICATION_FACTOR = {"L0": Decimal("0"), "L1": Decimal("0"), "L2": Decimal("0.7"), "L3": Decimal("1.0")}

ZERO = Decimal("0")
Q2 = Decimal("0.01")

# 榜单类型（board 参数 → 中文名）
BOARDS = {
    "score": "综合榜",
    "return": "收益榜",
    "drawdown": "回撤榜",
    "new": "新秀榜",
    "profit": "为客户创造利润榜",
}


def _d(v) -> Decimal:
    return Decimal(str(v)) if v is not None else ZERO


def _d2(v: Decimal) -> Decimal:
    return Decimal(v).quantize(Q2, rounding=ROUND_HALF_UP)


def period_returns(sig) -> list[Decimal]:
    """从 equity_curve 取每期收益率（%）。"""
    out: list[Decimal] = []
    for p in sig.equity_curve or []:
        if isinstance(p, dict) and p.get("return_pct") is not None:
            out.append(_d(p.get("return_pct")))
    return out


def eligible(sig, waive_periods_days: bool = False) -> list[str]:
    """返回不达标原因列表；空列表 = 可进榜。

    `waive_periods_days=True`：豁免「已结算周期 / 运行天数」两项（新秀榜对
    `history_source == imported_verified`（历史导入已核验）的冷启动信号开放观察通道；
    验证等级 L2、stats_source=auto、回撤、stale 等底线一律不豁免。
    """
    reasons: list[str] = []
    lvl = sig.verification_level or "L0"
    if VERIFICATION_RANK.get(lvl, 0) < VERIFICATION_RANK[MIN_VERIFICATION]:
        reasons.append(f"验证等级需达到 {MIN_VERIFICATION}（当前 {lvl}）")
    if (sig.stats_source or "none") != "auto":
        reasons.append("业绩必须由券商对账自动计算（stats_source=auto）")
    n = len(sig.equity_curve or [])
    if n < MIN_PERIODS and not waive_periods_days:
        reasons.append(f"已结算周期不足 {MIN_PERIODS} 期（当前 {n} 期）")
    days = sig.stat_running_days or 0
    if days < MIN_RUNNING_DAYS and not waive_periods_days:
        reasons.append(f"运行天数不足 {MIN_RUNNING_DAYS} 天（当前 {days} 天）")
    dd = sig.stat_max_drawdown
    if dd is None or _d(dd) > MAX_DRAWDOWN_PCT:
        reasons.append(f"最大回撤需不超过 {MAX_DRAWDOWN_PCT}%")
    if sig.stale_at is not None:
        reasons.append("数据已标记过期（stale）")
    return reasons


def compute_score(sig) -> dict:
    """综合分（0~100）：返回 {score, abnormal, factors}（factors 各项 0~1，便于公开解释）。"""
    rets = period_returns(sig)
    n = len(rets)
    stability = Decimal(sum(1 for r in rets if r > 0)) / Decimal(n) if n else ZERO
    dd = _d(sig.stat_max_drawdown) if sig.stat_max_drawdown is not None else Decimal("100")
    dd_ctrl = max(ZERO, Decimal("1") - dd / Decimal("100"))
    days = Decimal(sig.stat_running_days or 0)
    maturity = min(days, Decimal("365")) / Decimal("365")
    lvl = VERIFICATION_FACTOR.get(sig.verification_level or "L2", Decimal("0"))
    followers = Decimal(sig.stat_followers or 0)
    heat = min(followers, Decimal("100")) / Decimal("100")
    abnormal = any(r > MAX_SINGLE_PERIOD_RETURN_PCT for r in rets)

    raw = (
        stability * WEIGHTS["stability"]
        + dd_ctrl * WEIGHTS["drawdown_control"]
        + maturity * WEIGHTS["maturity"]
        + lvl * WEIGHTS["verification"]
        + heat * WEIGHTS["followers"]
    )
    score = raw * Decimal("100")
    if abnormal:
        score = score * ANOMALY_FACTOR
    return {
        "score": _d2(score),
        "abnormal": abnormal,
        "factors": {
            "stability": _d2(stability),
            "drawdown_control": _d2(dd_ctrl),
            "maturity": _d2(maturity),
            "verification": _d2(lvl),
            "followers": _d2(heat),
        },
    }


def board_rules() -> dict:
    """公开规则（`GET /catalog/signals/rules`）：门槛 + 权重 + 降权规则 + 免责声明。"""
    return {
        "rules_version": RULES_VERSION,
        "thresholds": {
            "min_verification_level": MIN_VERIFICATION,
            "min_periods": MIN_PERIODS,
            "min_running_days": MIN_RUNNING_DAYS,
            "max_drawdown_pct": str(MAX_DRAWDOWN_PCT),
            "new_signal_max_days": NEW_SIGNAL_DAYS,
            "max_single_period_return_pct": str(MAX_SINGLE_PERIOD_RETURN_PCT),
            "require_stats_source": "auto",
            "new_show_waiver": "新秀榜：历史导入业绩经平台核验（imported_verified）的信号可豁免「已结算周期 / 运行天数」进入新秀榜观察；验证等级 L2、回撤与 stats_source=auto 底线不豁免",
        },
        "score_weights": {k: str(v) for k, v in WEIGHTS.items()},
        "abnormality_rule": {
            "single_period_return_pct_above": str(MAX_SINGLE_PERIOD_RETURN_PCT),
            "factor": str(ANOMALY_FACTOR),
            "note": "任一期收益率超过阈值视为异常，综合分 × 0.5（降权不剔除）",
        },
        "boards": [{"key": k, "label": v} for k, v in BOARDS.items()],
        "verification_levels": [
            {"level": "L0", "label": "自报", "in_board": False},
            {"level": "L1", "label": "人工录入业绩", "in_board": False},
            {"level": "L2", "label": "券商对账", "in_board": True},
            {"level": "L3", "label": "券商对账 + 权属确认", "in_board": True},
        ],
        "disclaimer": (
            "榜单仅按公开规则对历史业绩做统计排序，不构成投资建议，不承诺未来收益；"
            "历史业绩不代表未来表现，跟单前请自行阅读券商 PAMM 协议并评估风险。"
        ),
    }
