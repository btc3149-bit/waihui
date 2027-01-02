"""转户转化漏斗（P2-1）测试：埋点上报/幂等去重/超管不计入/漏斗分组与比率/RLS append-only。

口径（docs/P2-扩展采集面与转化-立项.md P2-1）：
- 事件 square_view → detail_view → follow_click / cooperation_contact；
- 去重粒度 = (signal, event, session_hash, day)；super_admin 上报直接跳过；
- 漏斗分组 = 绑定券商 is_partner；比率分母为 0 取 0。
"""
import pytest
from sqlalchemy import select

from app.database import SessionLocal, rls_enabled, set_tenant_context
from app.engine.funnel import funnel_group, funnel_out
from app.models import SignalEvent

from .conftest import admin_headers, create_member, create_tenant, login

BROKER_PARTNER = {"name": "EC Markets", "code": "ecmarkets", "website": "https://www.ecmarkets.com", "access_modes": ["mt5", "csv"], "is_partner": True}
BROKER_OTHER = {"name": "冷门券商 A", "code": "colda", "website": "https://colda.example"}


def _setup(client, code="fnl"):
    """超管 + 租户 + 团队长 + 会员 + 合作/非合作两券商 + 各一个已上架信号。返回 (ha, hm, sigA, sigB)。"""
    ha = admin_headers(client)
    bA = client.post("/api/v1/platform/brokers", json=BROKER_PARTNER, headers=ha).json()
    bB = client.post("/api/v1/platform/brokers", json=BROKER_OTHER, headers=ha).json()
    ta = create_tenant(client, ha, f"{code}-t", f"{code}_leader")
    hl = login(client, f"{code}_leader", "leader-pass1")
    create_member(client, hl, f"{code}_m1")
    hm = login(client, f"{code}_m1", "member-pass1")
    # 接入实例（信号绑定要求 broker+master 已开通）
    for b, master in [(bA, f"{code.upper()}MA"), (bB, f"{code.upper()}MB")]:
        r = client.post(
            "/api/v1/platform/connections",
            json={
                "name": f"实例 {code} {b['code']}",
                "kind": "mt5",
                "tenant_id": ta["id"],
                "broker_id": b["id"],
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
    # 实名（提交审核前必须）
    r = client.post("/api/v1/my/verification", json={"real_name": "张三", "id_no": "110101199001011234"}, headers=hm)
    assert r.status_code == 200
    assert client.post(f"/api/v1/platform/verifications/{r.json()['id']}/review", json={"action": "approve"}, headers=ha).status_code == 200

    sigs = []
    for i, (b, master) in enumerate([(bA, f"{code.upper()}MA"), (bB, f"{code.upper()}MB")]):
        r = client.post(
            "/api/v1/my/signals",
            json={
                "name": f"漏斗信号{'合作' if i == 0 else '冷门'} {code}{i}",
                "broker_id": b["id"],
                "master_account": master,
                "pamm_url": "https://www.ecmarkets.com/pamm/fnl" if i == 0 else "https://pamm.colda.example/share/b",
                "risk_level": "medium",
                "summary": "漏斗埋点测试信号",
            },
            headers=hm,
        )
        assert r.status_code == 200, r.text
        sid = r.json()["id"]
        assert client.post(f"/api/v1/my/signals/{sid}/submit", headers=hm).status_code == 200
        assert client.post(f"/api/v1/platform/signals/{sid}/review", json={"action": "approve", "reason": "测试"}, headers=ha).status_code == 200
        sigs.append(sid)
    return ha, hm, sigs[0], sigs[1]


def _report(client, headers, items, session="sess-fnl-0001"):
    return client.post(
        "/api/v1/catalog/signals/events",
        json={"session_id": session, "items": items},
        headers=headers,
    )


def test_funnel_engine_pure():
    """比率纯函数：缺键=0、分母 0=0、分组归属（None 归 non_partner）。"""
    g = funnel_group({"square_view": 10, "detail_view": 4, "follow_click": 1})
    assert g["events"] == {"square_view": 10, "detail_view": 4, "follow_click": 1, "cooperation_contact": 0}
    assert g["rates"]["detail_view_per_square_view"] == 0.4
    assert g["rates"]["follow_click_per_detail_view"] == 0.25
    assert g["rates"]["cooperation_per_detail_view"] == 0.0
    empty = funnel_group({})
    assert empty["rates"]["detail_view_per_square_view"] == 0.0 and empty["events"]["detail_view"] == 0
    out = funnel_out("2027-01", [("detail_view", True, 3), ("detail_view", None, 2), ("follow_click", False, 1)])
    assert out["totals"]["events"]["detail_view"] == 5
    assert out["groups"][0]["events"]["detail_view"] == 3 and out["groups"][0]["label"] == "合作券商"
    assert out["groups"][1]["events"]["follow_click"] == 1


def test_event_report_dedupe_and_validation(client):
    ha, hm, sigA, sigB = _setup(client, "fnla")

    # 未登录 → 401
    assert client.post("/api/v1/catalog/signals/events", json={"session_id": "sess-fnl-0001", "items": [{"signal_id": sigA, "event_type": "detail_view"}]}).status_code == 401
    # 非法事件类型 / session 过短 → 422
    assert _report(client, hm, [{"signal_id": sigA, "event_type": "bogus"}], session="sess-fnl-0002").status_code == 422
    assert _report(client, hm, [{"signal_id": sigA, "event_type": "detail_view"}], session="short").status_code == 422
    # items 超限 → 422
    assert _report(client, hm, [{"signal_id": sigA, "event_type": "detail_view"}] * 51, session="sess-fnl-0003").status_code == 422

    # 正常上报 → recorded=1；同会话同事件重复 → 幂等 recorded=0
    r = _report(client, hm, [{"signal_id": sigA, "event_type": "detail_view"}])
    assert r.status_code == 200 and r.json()["recorded"] == 1
    assert _report(client, hm, [{"signal_id": sigA, "event_type": "detail_view"}]).json()["recorded"] == 0
    # 同会话不同事件 / 换会话同事件 → 各计 1
    assert _report(client, hm, [{"signal_id": sigA, "event_type": "follow_click"}]).json()["recorded"] == 1
    assert _report(client, hm, [{"signal_id": sigA, "event_type": "detail_view"}], session="sess-fnl-0009").json()["recorded"] == 1
    # 批量混含非法 signal → 跳过非法项
    r = _report(client, hm, [{"signal_id": sigA, "event_type": "square_view"}, {"signal_id": 999999, "event_type": "detail_view"}], session="sess-fnl-0010")
    assert r.json()["recorded"] == 1

    # super_admin 上报不计入
    r = _report(client, ha, [{"signal_id": sigA, "event_type": "detail_view"}], session="sess-admin-001")
    assert r.json()["recorded"] == 0

    # 汇总：detail_view(sigA) = 2（两个会话）+ follow 1 + square 1
    funnels = client.get("/api/v1/platform/funnels", headers=ha).json()
    assert funnels["totals"]["events"]["detail_view"] == 2
    assert funnels["totals"]["events"]["follow_click"] == 1 and funnels["totals"]["events"]["square_view"] == 1


def test_funnel_groups_and_period(client):
    ha, hm, sigA, sigB = _setup(client, "fnlb")

    _report(client, hm, [
        {"signal_id": sigA, "event_type": "square_view"},
        {"signal_id": sigA, "event_type": "detail_view"},
        {"signal_id": sigA, "event_type": "follow_click"},
        {"signal_id": sigB, "event_type": "detail_view"},
        {"signal_id": sigB, "event_type": "cooperation_contact"},
    ], session="sess-fnlb-001")

    funnels = client.get("/api/v1/platform/funnels", headers=ha).json()
    partner = next(g for g in funnels["groups"] if g["group"] == "partner")
    nonp = next(g for g in funnels["groups"] if g["group"] == "non_partner")
    assert partner["events"] == {"square_view": 1, "detail_view": 1, "follow_click": 1, "cooperation_contact": 0}
    assert partner["rates"]["follow_click_per_detail_view"] == 1.0
    assert nonp["events"]["detail_view"] == 1 and nonp["events"]["cooperation_contact"] == 1
    assert nonp["rates"]["cooperation_per_detail_view"] == 1.0
    assert funnels["totals"]["events"]["square_view"] == 1

    # 周期过滤：当月命中，远期全 0，格式错误 422
    today = client.get("/api/v1/platform/funnels?period=2027-01", headers=ha).json()
    assert today["totals"]["events"]["detail_view"] >= 1
    empty = client.get("/api/v1/platform/funnels?period=2020-01", headers=ha).json()
    assert all(v == 0 for v in empty["totals"]["events"].values())
    assert client.get("/api/v1/platform/funnels?period=202701", headers=ha).status_code == 422
    # 非超管 → 403
    assert client.get("/api/v1/platform/funnels", headers=hm).status_code == 403


def test_signal_events_rls_append_only(client):
    ha, hm, sigA, sigB = _setup(client, "fnlc")
    assert _report(client, hm, [{"signal_id": sigA, "event_type": "detail_view"}], session="sess-fnlc-001").json()["recorded"] == 1
    if not rls_enabled():
        pytest.skip("RLS 未启用")
    db = SessionLocal()
    try:
        # 无租户上下文 → 0 行
        assert db.scalars(select(SignalEvent)).all() == []
        # 带租户上下文 → 可读本租户事件
        set_tenant_context(db, 1)
        got = db.scalars(select(SignalEvent)).all()
        assert len(got) == 1 and got[0].event_type == "detail_view"
        # append-only：UPDATE 被 REVOKE
        got[0].event_type = "follow_click"
        with pytest.raises(Exception):
            db.commit()
        db.rollback()
    finally:
        db.close()
