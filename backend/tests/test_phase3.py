"""三期测试：PAMM API connector / 晋级机制（Silver/Gold + 领导奖池）/ 计费配额与用量。"""
from decimal import Decimal

from .conftest import admin_headers, create_member, create_tenant, login

PERIOD = "2026-11"


def _d(x) -> Decimal:
    return Decimal(x)


def _import_and_compute(client, h, broker, account, username, fee="1000", net="5000", period=PERIOD):
    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": period,
            "broker": broker,
            "master_account": f"M-{broker}",
            "items": [
                {
                    "investor_account": account,
                    "member_username": username,
                    "net_profit": net,
                    "performance_fee": fee,
                }
            ],
        },
        headers=h,
    )
    assert r.status_code == 200, r.text
    r = client.post("/api/v1/settlements/compute", json={"period": period}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- PAMM connector


def _pamm_setup(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "team-pm", "leader_pm")
    h = login(client, "leader_pm", "leader-pass1")
    node = create_member(client, h, "pm_1")["node_id"]
    r = client.post(
        "/api/v1/accounts",
        json={"member_node_id": node, "broker": "BrokerPM", "account_no": "90001", "master_account": "M-PM"},
        headers=h,
    )
    assert r.status_code == 200, r.text
    cred = client.post(f"/api/v1/tenants/{t['id']}/api-credentials", headers=admin).json()
    return admin, t, h, cred["key"]


def _pamm_payload(**over):
    p = {
        "period": PERIOD,
        "broker": "BrokerPM",
        "master_account": "M-PM",
        "items": [
            {"investor_account": "90001", "net_profit": "5000", "performance_fee": "1000", "hwm_flag": True}
        ],
    }
    p.update(over)
    return p


def test_pamm_connector_whoami_and_push(client):
    admin, t, h, key = _pamm_setup(client)
    hk = {"X-API-Key": key}

    r = client.get("/api/v1/pamm/whoami", headers=hk)
    assert r.status_code == 200, r.text
    assert r.json()["tenant_code"] == "team-pm" and r.json()["source"] == "pamm_api"

    # 未带 external_ref：服务端自动生成 pamm:broker:master:period
    r = client.post("/api/v1/pamm/settlements", json=_pamm_payload(), headers=hk)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["duplicate"] is False and out["items"] == 1
    # 推送后自动计算
    assert _d(out["compute"]["pool_total"]) == _d("1000")
    assert _d(out["compute"]["grade_total"]) == _d("180")

    sts = client.get(f"/api/v1/settlements?period={PERIOD}", headers=h).json()
    assert len(sts) == 1 and sts[0]["source"] == "pamm_api"

    # 同参数再推：幂等
    r2 = client.post("/api/v1/pamm/settlements", json=_pamm_payload(), headers=hk)
    assert r2.status_code == 200
    assert r2.json()["duplicate"] is True
    assert r2.json()["settlement_id"] == out["settlement_id"]

    # 无 key / 错 key 拦截
    assert client.get("/api/v1/pamm/whoami").status_code == 401
    assert client.get("/api/v1/pamm/whoami", headers={"X-API-Key": "bad"}).status_code == 401


def test_pamm_connector_source_isolated_from_mt5(client):
    """同一周期同一 broker：PAMM 与 MT5 使用不同 external_ref 前缀，互不冲突。"""
    admin, t, h, key = _pamm_setup(client)
    hk = {"X-API-Key": key}
    mt5 = _pamm_payload(external_ref="mt5:BrokerPM:M-PM:2026-11")
    r1 = client.post("/api/v1/connector/settlements", json=mt5, headers=hk)
    assert r1.status_code == 200 and r1.json()["duplicate"] is False
    r2 = client.post("/api/v1/pamm/settlements", json=_pamm_payload(), headers=hk)
    assert r2.status_code == 200
    sts = client.get(f"/api/v1/settlements?period={PERIOD}", headers=h).json()
    assert {s["source"] for s in sts} == {"mt5", "pamm_api"}


# ---------------------------------------------------------------- 晋级机制


def _enable_tiers(client, tenant_id, h, silver="100", gold="100000", extra_silver=2, leadership="0.05"):
    r = client.put(
        f"/api/v1/tenants/{tenant_id}/rules",
        json={
            "config": {
                "tier_enabled": True,
                "active_gate_enabled": False,
                "tier_rules": {
                    "Silver": {"threshold": silver, "extra_generations": extra_silver, "rate_bonus": "0.00"},
                    "Gold": {
                        "threshold": gold,
                        "extra_generations": 5,
                        "rate_bonus": "0.00",
                        "leadership_pool_share": leadership,
                    },
                },
            }
        },
        headers=h,
    )
    assert r.status_code == 200, r.text


def test_tier_silver_unlocks_extra_generation(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "team-tier", "leader_tier")
    h = login(client, "leader_tier", "leader-pass1")
    # 开晋级 + 关匹配奖，单独验证晋级解锁的额外代数
    r = client.put(
        f"/api/v1/tenants/{t['id']}/rules",
        json={
            "config": {
                "tier_enabled": True,
                "active_gate_enabled": False,
                "matching_enabled": False,
                "tier_rules": {
                    "Silver": {"threshold": "100", "extra_generations": 2, "rate_bonus": "0.00"},
                    "Gold": {
                        "threshold": "100000",
                        "extra_generations": 5,
                        "rate_bonus": "0.00",
                        "leadership_pool_share": "0.05",
                    },
                },
            }
        },
        headers=h,
    )
    assert r.status_code == 200, r.text

    # 11 代链：root(leader) -> m1 -> ... -> m11
    parent = t["leader_node_id"]
    username = "leader_tier"
    for i in range(1, 12):
        username = f"tier_m{i}"
        parent = create_member(client, h, username, parent)["node_id"]

    s = _import_and_compute(client, h, "BrokerT", "T-1", username)
    # 前 10 代 90% + 第 11 代 2%（Silver 解锁）= 92%
    assert _d(s["grade_total"]) == _d("920")

    tiers = client.get(f"/api/v1/tenants/{t['id']}/tiers", headers=h).json()
    by_node = {x["node_id"]: x for x in tiers}
    root = by_node[t["leader_node_id"]]
    assert root["tier"] == "Silver"
    assert _d(root["qualified_amount"]) == _d("1000")

    entries = client.get(f"/api/v1/ledger/entries?period={PERIOD}", headers=h).json()
    root_gen11 = [
        e
        for e in entries
        if e["beneficiary_node_id"] == t["leader_node_id"] and e["generation"] == 11
    ]
    assert len(root_gen11) == 1
    assert _d(root_gen11[0]["rate"]) == _d("0.02")
    assert _d(root_gen11[0]["amount"]) == _d("20")


def test_gold_tier_leadership_pool(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "team-gold", "leader_gold")
    h = login(client, "leader_gold", "leader-pass1")
    _enable_tiers(client, t["id"], h, silver="50", gold="100", leadership="0.05")
    a = create_member(client, h, "gold_a")["node_id"]

    s = _import_and_compute(client, h, "BrokerG", "G-1", "gold_a")
    # 池子 1000 × 5% = 50 领导奖池；root 与 gold_a 均达标 Gold（团队业绩含自身），各 25
    assert _d(s["leadership_total"]) == _d("50")
    assert _d(s["residual_total"]) == _d("1000") - _d(s["grade_total"]) - _d(s["matching_total"]) - _d("50")

    entries = client.get(f"/api/v1/ledger/entries?period={PERIOD}", headers=h).json()
    lead = [e for e in entries if e["kind"] == "leadership"]
    assert {e["beneficiary_node_id"] for e in lead} == {t["leader_node_id"], a}
    assert all(_d(e["amount"]) == _d("25") for e in lead)

    stmts = client.get(f"/api/v1/ledger/statements?period={PERIOD}", headers=h).json()
    root_stmt = [x for x in stmts if x["member_node_id"] == t["leader_node_id"]][0]
    assert _d(root_stmt["leadership_total"]) == _d("25")
    # 级差 L1 18% = 180 + 领导奖 25
    assert _d(root_stmt["grade_total"]) == _d("180")
    assert _d(root_stmt["payable"]) == _d("205")

    tiers = {x["node_id"]: x["tier"] for x in client.get(f"/api/v1/tenants/{t['id']}/tiers", headers=h).json()}
    assert tiers[t["leader_node_id"]] == "Gold" and tiers[a] == "Gold"


def test_tier_disabled_by_default_no_leadership(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "team-notier", "leader_notier")
    h = login(client, "leader_notier", "leader-pass1")
    create_member(client, h, "notier_a")
    s = _import_and_compute(client, h, "BrokerN", "N-1", "notier_a")
    assert _d(s["leadership_total"]) == _d("0")
    tiers = client.get(f"/api/v1/tenants/{t['id']}/tiers", headers=h).json()
    assert all(x["tier"] == "Regular" for x in tiers)


# ---------------------------------------------------------------- 计费配额与用量


def test_tenant_quota_blocks_member_creation(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "team-q", "leader_q")
    h = login(client, "leader_q", "leader-pass1")
    # 配额收紧：最多 1 个推广员
    r = client.patch(f"/api/v1/tenants/{t['id']}", json={"max_members": 1, "billing_plan": "pro"}, headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["max_members"] == 1 and r.json()["billing_plan"] == "pro"

    create_member(client, h, "q_1")
    r = client.post(
        "/api/v1/members",
        json={"username": "q_2", "password": "member-pass1"},
        headers=h,
    )
    assert r.status_code == 402
    assert "配额" in r.json()["detail"]

    # 用量统计
    u = client.get(f"/api/v1/tenants/{t['id']}/usage", headers=admin).json()
    assert u["members"] == {"used": 1, "quota": 1}
    assert u["billing_plan"] == "pro"
    # 全局用量报表
    all_usage = client.get("/api/v1/platform/usage", headers=admin).json()
    mine = [x for x in all_usage if x["tenant_id"] == t["id"]][0]
    assert mine["members"]["used"] == 1 and mine["nodes"]["quota"] == t.get("max_nodes", 10000)
