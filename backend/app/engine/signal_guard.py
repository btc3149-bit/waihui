"""信号源文案机审（P1）：违禁词 / 收益承诺词表（起步版）。

用途：会员创建/编辑草稿与提交审核时对 `name / summary / description / notice / fee_note /
strategy_type / tags` 做关键词检查（`find_banned_terms`），命中即 400 拒绝并提示改写。

口径来源（见 docs/信号广场-会员自助上架-构建计划.md §0 第 4 条 / §4.6）：
- 产品文案长期违禁词：保本、稳赚、爆仓赔付、月收益 X%、带单、跟单必赚、付费置顶；
- 境内「有偿提供市场走势分析/预测/建议」按非法经营罪论处（最高法指导性案例 286 号）→ 带单/喊单/荐股/代客理财一律拦截。

注意：**不收**「承诺收益」「不承诺收益」「保证盈利」这类可作否定表述的词（合规文案本来就写
「不承诺收益 / 不保证盈利」，收进去会把合规文案拦了）；也不做否定句语义判断 —— 词表只拦
硬承诺类（保本/稳赚/保收益/无风险/赔付承诺/带单）。

边界：关键词级初筛，**不能替代超管人工审核**（驳回修改 → 二次违规冻结提交 7 天）。
词库 = 本文件内置词表 + `platform_settings['signal_guard.extra_terms']` 追加词（运营可随时加词，
不用发版；见 `engine/platform_settings.py`）。匹配前做归一化：转小写 + 去空白（防「保 本」插空格绕过）。
"""
import re

BANNED_TERMS: tuple[str, ...] = (
    # 收益承诺 / 保本类
    "保本",
    "保收益",
    "保本保息",
    "保底收益",
    "稳赚",
    "稳赚不赔",
    "包赚",
    "躺赚",
    "必赚",
    "稳赢",
    "只赚不赔",
    "无风险",
    "零风险",
    # 夸大 / 暴利
    "暴利",
    "翻倍",
    "一夜暴富",
    "高额回报",
    "月入百万",
    # 带单 / 代客 / 荐股类（境内非法经营口径）
    "带单",
    "喊单",
    "荐股",
    "代客理财",
    "代客操盘",
    "代操盘",
    "老师带",
    # 赔付承诺
    "爆仓赔付",
    "亏损赔付",
    "亏损包赔",
    "全额赔付",
    # 站外引流
    "加微信",
    "加v",
    "私聊",
    "内部群",
    "体验群",
)

_WS = re.compile(r"\s+")


def _norm(text: str) -> str:
    return _WS.sub("", (text or "")).lower()


def find_banned_terms(*texts: str | None, extra: list[str] | tuple[str, ...] | None = None) -> list[str]:
    """返回命中的违禁词（按词表顺序去重）；空列表 = 通过。

    `extra` 是平台参数追加词（`platform_settings['signal_guard.extra_terms']`），拼在内置词表后面。
    """
    hay = "|".join(_norm(t) for t in texts if t)
    if not hay:
        return []
    terms = list(BANNED_TERMS) + [t for t in (extra or []) if t and t.strip()]
    hits: list[str] = []
    seen: set[str] = set()
    for term in terms:
        n = _norm(term)
        if n and n not in seen and n in hay:
            seen.add(n)
            hits.append(term)
    return hits
