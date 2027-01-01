"""信号广场 v1（P1 第二批）：分页/排序/筛选、榜单、公开规则、作者脱敏分成与审核时间轴、
同租户团队长只读、违禁词机审。

覆盖：
1. `/catalog/signals`：默认仍返回列表（旧前端兼容）；`paged=true` 返回 {items,total,page,size}；
   sort=return/drawdown/running_days/followers；筛选 verification_level/ea_declared/
   min_running_days/max_drawdown；非法参数 422。
2. `/catalog/signals/leaderboard`：硬门槛（L1 / 周期<2 / 回撤>30 / 天数<60 / 非 auto）不进榜；
   综合分五因子排序 + 单期暴涨异常降权 ×0.5；return/drawdown/new/profit 分榜；草稿/软隐藏不进榜。
3. `/catalog/signals/rules`：门槛/权重合计 1.0/榜单列表/免责声明；未登录 401。
4. `/my/signals/{id}/shares`：只给汇总+周期，**不含 details / tenant_code / tenant_id**；越权 404。
5. `/my/signals/{id}/reviews`：作者看审核时间轴（倒序）。
6. `/tenant/signals`：同租户团队长只读（不含 platform_share_pct）；promoter 403；超管 403。
7. 违禁词：create/patch 命中即 400（含插空格绕过）；submit 二次机审（词库更新后兜底）。
"""
from decimal import Decimal

from sqlalchemy import select

from app.database import AdminSessionLocal
from app.models import SignalShare, SignalSource, utcnow

from .conftest import ack_disclosure, admin_headers, create_member, create_tenant, login

BROKER = {"name": "EC Markets", "code": "ecmarkets", "website": "https://www.ecmarkets.com", "access_modes": ["mt5", "csv"]}


def _setup(client, code="sq"):
    ha = admin_headers(client)
    b = client.post("/api/v1/platform/brokers", json=BROKER, headers=ha).json()
    ta = create_tenant(client, ha, f"{code}-a", f"{code}_leader")
    hl = login(client, f"{code}_leader", "leader-pass1")
    create_member(client, hl, f"{code}_m1")
    create_member(client, hl, f"{code}_m2")
    hm1 = login(client, f"{code}_m1", "member-pass1")
    hm2 = login(client, f"{code}_m2", "member-pass1")
    tb = create_tenant(client, ha, f"{code}-b", f"{code}_bleader")
    hb = login(client, f"{code}_bleader", "leader-pass1")
    _verify(client, ha, hm1)
    _verify(client, ha, hm2)
    for h in (hl, hm1, hm2, hb):
        ack_disclosure(client, h)
    return ha, hl, hm1, hm2, hb, b, ta, tb


def _verify(client, ha, headers, name="张三", id_no="110101199001011234"):
    """实名认证（P1 第三批起：提交审核前必须 verified）。"""
    r = client.post("/api/v1/my/verification", json={"real_name": name, "id_no": id_no}, headers=headers)
    assert r.status_code == 200, r.text
    r = client.post(
        f"/api/v1/platform/verifications/{r.json()['id']}/review", json={"action": "approve"}, headers=ha
    )
    assert r.status_code == 200, r.text


def _mk(client, ha, b, code, **extra):
    body = {
        "code": code,
        "name": f"信号 {code}",
        "status": "running",
        "broker_id": b["id"],
        "master_account": f"M-{code}",
        "pamm_url": f"https://pamm.ecmarkets.com/{code}",
        **extra,
    }
    r = client.post("/api/v1/platform/signals", json=body, headers=ha)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _force(sid, **fields):
    """直接改 DB 行（造 auto 业绩/验证等级等只能由系统或超管后置写入的字段）。"""
    db = AdminSessionLocal()
    try:
        row = db.get(SignalSource, sid)
        for k, v in fields.items():
            setattr(row, k, v)
        db.commit()
    finally:
        db.close()


def _curve(*pcts):
    return [
        {"period": f"2026-{i + 1:02d}", "pnl": "0", "nav": "1.0", "return_pct": str(p)}
        for i, p in enumerate(pcts)
    ]


def _conn(client, ha, tenant_id, broker_id, master):
    """给租户开一个接入实例（会员上架绑定 master 的前提）。"""
    r = client.post(
        "/api/v1/platform/connections",
        json={
            "name": f"实例 {master}",
            "kind": "mt5",
            "tenant_id": tenant_id,
            "broker_id": broker_id,
            "master_account": master,
            "mt5_server": "ECMarkets-Live",
            "fee_rate": "0.20",
            "deal_types": [2],
            "hwm_flag": True,
            "issue_key": False,
        },
        headers=ha,
    )
    assert r.status_code == 200, r.text


def _draft(client, headers, b, name="会员信号", master="M-SQ7", **extra):
    body = {
        "name": name,
        "broker_id": b["id"],
        "master_account": master,
        "pamm_url": "https://pamm.ecmarkets.com/sq",
        "summary": "趋势跟随策略",
        **extra,
    }
    r = client.post("/api/v1/my/signals", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- 分页 / 排序 / 筛选


def test_catalog_pagination_sort_and_filters(client):
    ha, _hl, _hm1, hm2, _hb, b, _ta, _tb = _setup(client, "sqpage")

    p1 = _mk(client, ha, b, "p1", sort_order=3)
    p2 = _mk(client, ha, b, "p2", sort_order=1)
    p3 = _mk(client, ha, b, "p3", sort_order=2)
    for sid, ret, dd, days, fol, ver, ea in (
        (p1, "10", "20", 120, 5, "L2", "ea"),
        (p2, "30", "5", 300, 40, "L3", "manual"),
        (p3, "20", "10", 60, 15, "L2", "ea"),
    ):
        r = client.patch(
            f"/api/v1/platform/signals/{sid}",
            json={
                "stat_return_total": ret,
                "stat_max_drawdown": dd,
                "stat_running_days": days,
                "stat_followers": fol,
                "verification_level": ver,
                "ea_declared": ea,
            },
            headers=ha,
        )
        assert r.status_code == 200, r.text

    # 默认行为向后兼容：返回 list，按运营位 sort_order
    lst = client.get("/api/v1/catalog/signals", headers=hm2)
    assert lst.status_code == 200
    assert [x["code"] for x in lst.json()] == ["p2", "p3", "p1"]

    # 分页：paged=true → {items,total,page,size}
    pg = client.get("/api/v1/catalog/signals?paged=true&size=2&page=1", headers=hm2).json()
    assert pg["total"] == 3 and pg["page"] == 1 and pg["size"] == 2
    assert [x["code"] for x in pg["items"]] == ["p2", "p3"]
    pg2 = client.get("/api/v1/catalog/signals?paged=true&size=2&page=2", headers=hm2).json()
    assert [x["code"] for x in pg2["items"]] == ["p1"]

    # 排序
    def codes(qs):
        return [x["code"] for x in client.get(f"/api/v1/catalog/signals?{qs}", headers=hm2).json()]

    assert codes("sort=return") == ["p2", "p3", "p1"]
    assert codes("sort=drawdown") == ["p2", "p3", "p1"]
    assert codes("sort=running_days") == ["p2", "p1", "p3"]
    assert codes("sort=followers") == ["p2", "p3", "p1"]
    # 综合分：p2（L3/低回撤/天数长）> p1 > p3
    assert codes("sort=score")[0] == "p2"

    # 筛选
    assert codes("verification_level=L3") == ["p2"]
    assert codes("ea_declared=ea") == ["p3", "p1"]  # 按 sort_order
    assert codes("min_running_days=120") == ["p2", "p1"]
    assert codes("max_drawdown=10") == ["p2", "p3"]
    pgf = client.get("/api/v1/catalog/signals?paged=true&ea_declared=ea", headers=hm2).json()
    assert pgf["total"] == 2 and [x["code"] for x in pgf["items"]] == ["p3", "p1"]

    # 非法参数 422
    assert client.get("/api/v1/catalog/signals?size=101", headers=hm2).status_code == 422
    assert client.get("/api/v1/catalog/signals?page=0", headers=hm2).status_code == 422
    assert client.get("/api/v1/catalog/signals?sort=bogus", headers=hm2).status_code == 422
    assert client.get("/api/v1/catalog/signals?paged=true&page=5", headers=hm2).json()["items"] == []


# ---------------------------------------------------------------- 榜单 v1


def test_leaderboard_gates_and_ranking(client):
    ha, _hl, _hm1, hm2, _hb, b, _ta, _tb = _setup(client, "sqboard")

    good1 = _mk(client, ha, b, "good1")
    good2 = _mk(client, ha, b, "good2")
    abn = _mk(client, ha, b, "abn")
    l1 = _mk(client, ha, b, "lvl1")
    dd = _mk(client, ha, b, "dd")
    per = _mk(client, ha, b, "per")
    draft = _mk(client, ha, b, "draft", status="draft", pamm_url="")
    hidden = _mk(client, ha, b, "hidden")

    # 达标：L2/L3 + auto 业绩 + 周期>=2 + 天数>=60 + 回撤<=30
    _force(
        good1,
        verification_level="L2",
        stats_source="auto",
        equity_curve=_curve("5", "3", "-1"),
        stat_running_days=200,
        stat_max_drawdown=Decimal("12"),
        stat_followers=30,
        stat_return_total=Decimal("25"),
    )
    _force(
        good2,
        verification_level="L3",
        stats_source="auto",
        equity_curve=_curve("4", "3", "2", "1"),
        stat_running_days=300,
        stat_max_drawdown=Decimal("5"),
        stat_followers=80,
        stat_return_total=Decimal("40"),
    )
    # 单期暴涨 20% > 15% → 异常降权 ×0.5（仍进榜但靠后）
    _force(
        abn,
        verification_level="L2",
        stats_source="auto",
        equity_curve=_curve("20", "2"),
        stat_running_days=100,
        stat_max_drawdown=Decimal("10"),
        stat_followers=10,
        stat_return_total=Decimal("60"),
    )
    # 不达标：L1 / 回撤 45% / 只有 1 期
    _force(l1, verification_level="L1", stats_source="auto", equity_curve=_curve("5", "3"), stat_running_days=200, stat_max_drawdown=Decimal("8"))
    _force(dd, verification_level="L2", stats_source="auto", equity_curve=_curve("5", "3"), stat_running_days=200, stat_max_drawdown=Decimal("45"))
    _force(per, verification_level="L2", stats_source="auto", equity_curve=_curve("5"), stat_running_days=200, stat_max_drawdown=Decimal("8"))
    # 软隐藏不进榜
    _force(
        hidden,
        verification_level="L2",
        stats_source="auto",
        discoverable=False,
        equity_curve=_curve("5", "3"),
        stat_running_days=200,
        stat_max_drawdown=Decimal("8"),
    )

    # 未登录 401
    assert client.get("/api/v1/catalog/signals/leaderboard").status_code == 401
    # 非法榜单 422
    assert client.get("/api/v1/catalog/signals/leaderboard?board=nope", headers=hm2).status_code == 422

    # 综合榜
    r = client.get("/api/v1/catalog/signals/leaderboard?board=score", headers=hm2)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["board"] == "score" and j["board_label"] == "综合榜" and j["rules_version"] == "v1"
    ids = [x["id"] for x in j["items"]]
    assert ids == [good2, good1, abn], [x["code"] for x in j["items"]]
    assert [x["rank"] for x in j["items"]] == [1, 2, 3]
    assert {l1, dd, per, draft, hidden}.isdisjoint(ids)
    by_id = {x["id"]: x for x in j["items"]}
    assert Decimal(by_id[good2]["score"]) > Decimal(by_id[good1]["score"]) > Decimal(by_id[abn]["score"])
    assert by_id[abn]["abnormal"] is True and by_id[good1]["abnormal"] is False
    assert set(by_id[good1]["factors"]) == {"stability", "drawdown_control", "maturity", "verification", "followers"}
    assert "platform_share_pct" not in by_id[good1]

    # limit
    assert [x["id"] for x in client.get("/api/v1/catalog/signals/leaderboard?limit=2", headers=hm2).json()["items"]] == [good2, good1]
    assert client.get("/api/v1/catalog/signals/leaderboard?limit=0", headers=hm2).status_code == 422

    # 收益榜（按 stat_return_total 降序；abn 最高）
    ret = client.get("/api/v1/catalog/signals/leaderboard?board=return", headers=hm2).json()
    assert [x["id"] for x in ret["items"]] == [abn, good2, good1]

    # 回撤榜（按最大回撤升序）
    dr = client.get("/api/v1/catalog/signals/leaderboard?board=drawdown", headers=hm2).json()
    assert [x["id"] for x in dr["items"]] == [good2, abn, good1]

    # 新秀榜（运行 <180 天：只有 abn 100 天）
    new = client.get("/api/v1/catalog/signals/leaderboard?board=new", headers=hm2).json()
    assert [x["id"] for x in new["items"]] == [abn]

    # 为客户创造利润榜（平台级聚合，Σ customer_profit；挂不到台账的排在最后）
    db = AdminSessionLocal()
    try:
        db.add(SignalShare(signal_source_id=good1, period="2026-01", customer_profit=Decimal("1000"), platform_fee=Decimal("200"), share_pct=Decimal("25"), share_amount=Decimal("50"), platform_retained=Decimal("150"), details=[{"tenant_code": "x"}]))
        db.add(SignalShare(signal_source_id=good2, period="2026-01", customer_profit=Decimal("2500"), platform_fee=Decimal("500"), share_pct=Decimal("25"), share_amount=Decimal("125"), platform_retained=Decimal("375"), details=[]))
        db.add(SignalShare(signal_source_id=good1, period="2026-02", customer_profit=Decimal("500"), platform_fee=Decimal("100"), share_pct=Decimal("25"), share_amount=Decimal("25"), platform_retained=Decimal("75"), details=[]))
        db.commit()
    finally:
        db.close()
    prof = client.get("/api/v1/catalog/signals/leaderboard?board=profit", headers=hm2).json()
    assert prof["board_label"] == "为客户创造利润榜"
    assert [x["id"] for x in prof["items"]] == [good2, good1, abn]
    assert Decimal(prof["items"][0]["profit_total"]) == Decimal("2500")
    assert Decimal(prof["items"][1]["profit_total"]) == Decimal("1500")
    assert Decimal(prof["items"][2]["profit_total"]) == Decimal("0")
    assert "details" not in prof["items"][0]


# ---------------------------------------------------------------- 公开规则


def test_catalog_signal_rules(client):
    ha, _hl, _hm1, hm2, _hb, b, _ta, _tb = _setup(client, "sqrules")
    assert client.get("/api/v1/catalog/signals/rules").status_code == 401
    r = client.get("/api/v1/catalog/signals/rules", headers=hm2)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["rules_version"] == "v1"
    th = j["thresholds"]
    assert th["min_verification_level"] == "L2" and th["min_periods"] == 2 and th["min_running_days"] == 60
    assert Decimal(th["max_drawdown_pct"]) == Decimal("30")
    assert sum(Decimal(v) for v in j["score_weights"].values()) == Decimal("1")
    assert {x["key"] for x in j["boards"]} == {"score", "return", "drawdown", "new", "profit"}
    assert "不构成投资建议" in j["disclaimer"]
    # 词库不外泄
    assert "BANNED" not in r.text and "保本" not in r.text


# ---------------------------------------------------------------- 作者：脱敏分成 + 审核时间轴


def test_member_shares_redaction_and_review_timeline(client):
    ha, hl, hm1, hm2, hb, b, ta, _tb = _setup(client, "sqsh")
    _conn(client, ha, ta["id"], b["id"], "M-SQ7")
    s = _draft(client, hm1, b, name="分成信号")
    sid = s["id"]
    assert client.post(f"/api/v1/my/signals/{sid}/submit", headers=hm1).status_code == 200
    assert client.post(f"/api/v1/platform/signals/{sid}/review", json={"action": "reject", "reason": "简介太短"}, headers=ha).status_code == 200
    assert client.patch(f"/api/v1/my/signals/{sid}", json={"summary": "趋势跟随策略，严格止损"}, headers=hm1).status_code == 200
    assert client.post(f"/api/v1/my/signals/{sid}/submit", headers=hm1).status_code == 200
    assert client.post(f"/api/v1/platform/signals/{sid}/review", json={"action": "approve"}, headers=ha).status_code == 200

    # 审核时间轴（倒序）：approve / submit / reject / submit
    tl = client.get(f"/api/v1/my/signals/{sid}/reviews", headers=hm1)
    assert tl.status_code == 200, tl.text
    assert [x["action"] for x in tl.json()] == ["approve", "submit", "reject", "submit"]
    assert tl.json()[2]["reason"] == "简介太短"
    # 别人看不到（404）
    for h in (hm2, hl, hb):
        assert client.get(f"/api/v1/my/signals/{sid}/reviews", headers=h).status_code == 404

    # 造两期分成台账（details 含跨租户明细，绝不能下发）
    db = AdminSessionLocal()
    try:
        db.add(
            SignalShare(
                signal_source_id=sid,
                period="2026-01",
                signal_code=s["code"],
                signal_name=s["name"],
                customer_profit=Decimal("1500"),
                platform_fee=Decimal("300"),
                share_pct=Decimal("25"),
                share_amount=Decimal("75"),
                platform_retained=Decimal("225"),
                details=[
                    {"tenant_id": 1, "tenant_code": "ta", "customer_profit": "1000", "share_amount": "50"},
                    {"tenant_id": 2, "tenant_code": "tb", "customer_profit": "500", "share_amount": "25"},
                ],
                status="settled",
                settled_at=utcnow(),
            )
        )
        db.add(
            SignalShare(
                signal_source_id=sid,
                period="2026-02",
                signal_code=s["code"],
                signal_name=s["name"],
                customer_profit=Decimal("-200"),
                platform_fee=Decimal("-40"),
                share_pct=Decimal("25"),
                share_amount=Decimal("-10"),
                platform_retained=Decimal("-30"),
                details=[{"tenant_id": 9, "tenant_code": "tc", "customer_profit": "-200", "share_amount": "-10"}],
                status="accrued",
            )
        )
        db.commit()
    finally:
        db.close()

    r = client.get(f"/api/v1/my/signals/{sid}/shares", headers=hm1)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["signal_code"] == s["code"] and j["period_count"] == 2
    assert Decimal(j["totals"]["customer_profit"]) == Decimal("1300")
    assert Decimal(j["totals"]["platform_fee"]) == Decimal("260")
    assert Decimal(j["totals"]["share_amount"]) == Decimal("65")
    assert Decimal(j["totals"]["settled_share"]) == Decimal("75")
    assert Decimal(j["totals"]["accrued_share"]) == Decimal("-10")
    assert [p["period"] for p in j["periods"]] == ["2026-02", "2026-01"]
    assert j["periods"][1]["status"] == "settled" and j["periods"][1]["settled_at"]
    # 脱敏：不含跨租户明细字段
    raw = r.text
    assert "details" not in raw
    assert "tenant_id" not in raw
    assert "tenant_code" not in raw
    assert '"ta"' not in raw and '"tb"' not in raw and '"tc"' not in raw
    assert Decimal(j["platform_share_pct"]) == Decimal("0")

    # 越权 404（同租户别人 / 同租户团队长 / 别租户）
    for h in (hm2, hl, hb):
        assert client.get(f"/api/v1/my/signals/{sid}/shares", headers=h).status_code == 404
    # 未登录 401；超管调 /my 403
    assert client.get(f"/api/v1/my/signals/{sid}/shares").status_code == 401
    assert client.get(f"/api/v1/my/signals/{sid}/shares", headers=ha).status_code == 403


# ---------------------------------------------------------------- 同租户团队长只读


def test_tenant_signals_readonly_list(client):
    ha, hl, hm1, hm2, hb, b, ta, _tb = _setup(client, "sqlead")
    _conn(client, ha, ta["id"], b["id"], "M-L1")
    _conn(client, ha, ta["id"], b["id"], "M-L2")
    s1 = _draft(client, hm1, b, name="A 会员信号", master="M-L1")
    s2 = _draft(client, hm2, b, name="A 另一会员信号", master="M-L2")
    _mk(client, ha, b, "plat1")  # 平台自营信号，不属于本租户会员列表

    r = client.get("/api/v1/tenant/signals", headers=hl)
    assert r.status_code == 200, r.text
    rows = r.json()
    assert {x["id"] for x in rows} == {s1["id"], s2["id"]}
    assert all(x["owner_kind"] == "member" and x["review_status"] == "none" for x in rows)
    assert all("platform_share_pct" not in x for x in rows)  # 团队长看不到平台商务条款
    assert all(x["owner_user_id"] for x in rows)

    # 只读：团队长不能改会员信号（/my/* 走 owner 校验 → 404）
    assert client.patch(f"/api/v1/my/signals/{s1['id']}", json={"name": "改不了"}, headers=hl).status_code == 404
    assert client.post(f"/api/v1/my/signals/{s1['id']}/submit", headers=hl).status_code == 404

    # 权限：推广员 403；别租户团队长看不到；超管 403；未登录 401
    assert client.get("/api/v1/tenant/signals", headers=hm1).status_code == 403
    assert client.get("/api/v1/tenant/signals", headers=hb).json() == []
    assert client.get("/api/v1/tenant/signals", headers=ha).status_code == 403
    assert client.get("/api/v1/tenant/signals").status_code == 401


# ---------------------------------------------------------------- 违禁词机审


def test_banned_words_guard(client):
    ha, _hl, hm1, _hm2, _hb, b, ta, _tb = _setup(client, "sqban")
    _conn(client, ha, ta["id"], b["id"], "M-B2")
    # create 命中违禁词 → 400（指出词）
    r = client.post(
        "/api/v1/my/signals",
        json={"name": "保本稳赚一号", "broker_id": b["id"], "master_account": "M-B1", "summary": "x", "pamm_url": "https://pamm.ec.com/b1"},
        headers=hm1,
    )
    assert r.status_code == 400 and "违禁词" in r.json()["detail"], r.text
    # 插空格绕过也拦（归一化去空白）
    r = client.post("/api/v1/my/signals", json={"name": "稳健策略", "summary": "稳 赚 不赔"}, headers=hm1)
    assert r.status_code == 400 and "违禁词" in r.json()["detail"], r.text
    # 简介/标签/公告里命中同样拦
    r = client.post("/api/v1/my/signals", json={"name": "正常名字", "tags": ["带单"]}, headers=hm1)
    assert r.status_code == 400 and "违禁词" in r.json()["detail"], r.text

    # 合规文案可创建；patch 命中违禁词 → 400
    s = _draft(client, hm1, b, name="合规信号", master="M-B2")
    r = client.patch(f"/api/v1/my/signals/{s['id']}", json={"description": "稳定保收益，月入百万"}, headers=hm1)
    assert r.status_code == 400 and "违禁词" in r.json()["detail"], r.text
    assert client.patch(f"/api/v1/my/signals/{s['id']}", json={"notice": "无风险套利"}, headers=hm1).status_code == 400
    # 正常文案照常可改
    assert client.patch(f"/api/v1/my/signals/{s['id']}", json={"description": "趋势跟随，严格止损"}).status_code == 401
    assert client.patch(f"/api/v1/my/signals/{s['id']}", json={"description": "趋势跟随，严格止损，历史业绩不代表未来"}, headers=hm1).status_code == 200

    # submit 二次机审：词库更新后（直接改库模拟）仍能在提交时兜住
    db = AdminSessionLocal()
    try:
        row = db.get(SignalSource, s["id"])
        row.description = "老师带单，稳赚不赔"
        db.commit()
    finally:
        db.close()
    r = client.post(f"/api/v1/my/signals/{s['id']}/submit", headers=hm1)
    assert r.status_code == 400 and "违禁词" in r.json()["detail"], r.text
    # 改干净后可提交
    db = AdminSessionLocal()
    try:
        row = db.get(SignalSource, s["id"])
        row.description = "趋势跟随，严格止损"
        db.commit()
    finally:
        db.close()
    assert client.post(f"/api/v1/my/signals/{s['id']}/submit", headers=hm1).status_code == 200
