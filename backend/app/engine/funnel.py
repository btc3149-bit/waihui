"""转户转化漏斗（P2-1）：埋点事件的口径与比率计算。

事件类型与漏斗：
    square_view（广场卡片曝光）→ detail_view（详情页）→ follow_click（PAMM 跟单按钮）
                                                    └→ cooperation_contact（非合作信号合作意向）

口径：
- 去重粒度 = (signal, event, session_hash, day)，服务端幂等；
- super_admin 的上报端点直接跳过，不落库（漏斗只算真实租户用户）；
- 比率 = 分子事件数 / 分母事件数，分母为 0 时取 0（不抛错、不显示 NaN）。
"""

EVENT_TYPES = ("square_view", "detail_view", "follow_click", "cooperation_contact")
EVENT_LABELS = {
    "square_view": "广场曝光",
    "detail_view": "详情访问",
    "follow_click": "跟单点击",
    "cooperation_contact": "合作意向",
}

GROUPS = (
    ("partner", "合作券商"),
    ("non_partner", "非合作/未绑券商"),
)


def funnel_group(counts: dict[str, int]) -> dict:
    """一组（合作/非合作）事件的计数与转化率。counts 缺键视为 0。"""
    events = {k: int(counts.get(k, 0)) for k in EVENT_TYPES}

    def rate(num: str, den: str) -> float:
        d = events[den]
        return round(events[num] / d, 4) if d else 0.0

    rates = {
        "detail_view_per_square_view": rate("detail_view", "square_view"),
        "follow_click_per_detail_view": rate("follow_click", "detail_view"),
        "cooperation_per_detail_view": rate("cooperation_contact", "detail_view"),
    }
    return {"events": events, "rates": rates}


def funnel_out(period: str | None, rows: list[tuple[str, bool | None, int]]) -> dict:
    """把 (event_type, is_partner, n) 聚合行转成响应结构。

    is_partner=True → partner 组；False/None（未绑券商）→ non_partner 组。
    """
    buckets: dict[str, dict[str, int]] = {"partner": {}, "non_partner": {}}
    total: dict[str, int] = {}
    for event_type, is_partner, n in rows:
        key = "partner" if is_partner else "non_partner"
        buckets[key][event_type] = buckets[key].get(event_type, 0) + int(n)
        total[event_type] = total.get(event_type, 0) + int(n)

    groups = []
    for key, label in GROUPS:
        out = {"group": key, "label": label}
        out.update(funnel_group(buckets[key]))
        groups.append(out)

    out_total = {"group": "total", "label": "全部"}
    out_total.update(funnel_group(total))
    return {"period": period or "all", "groups": groups, "totals": out_total}
