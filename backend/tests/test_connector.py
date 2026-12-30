"""connector 推送接口测试：凭证鉴权、幂等、归属解析、吊销/停用拦截。"""
from decimal import Decimal

from .conftest import admin_headers, create_member, create_tenant, login

PERIOD = "2026-11"


def _setup(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "team-c", "leader_c")
    h = login(client, "leader_c", "leader-pass1")
    node = create_member(client, h, "c1")["node_id"]
    r = client.post(
        "/api/v1/accounts",
        json={"member_node_id": node, "broker": "BrokerX", "account_no": "70001", "master_account": "M-X"},
        headers=h,
    )
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/tenants/{t['id']}/api-credentials", headers=admin)
    assert r.status_code == 200, r.text
    cred = r.json()
    return admin, t, h, cred["key"], cred["id"], node


def _payload(**over):
    p = {
        "period": PERIOD,
        "broker": "BrokerX",
        "master_account": "M-X",
        "external_ref": "mt5:BrokerX:M-X:2026-11",
        "items": [
            {"investor_account": "70001", "net_profit": "5000", "performance_fee": "1000", "hwm_flag": True}
        ],
    }
    p.update(over)
    return p


def test_connector_push_idempotent_then_compute(client):
    admin, t, h, key, cred_id, node = _setup(client)
    hk = {"X-API-Key": key}

    r = client.get("/api/v1/connector/whoami", headers=hk)
    assert r.status_code == 200, r.text
    assert r.json()["tenant_code"] == "team-c" and r.json()["status"] == "active"

    r = client.post("/api/v1/connector/settlements", json=_payload(), headers=hk)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["duplicate"] is False and out["items"] == 1

    # 重复推送同一 external_ref：幂等，不产生第二张结算单
    r2 = client.post("/api/v1/connector/settlements", json=_payload(), headers=hk)
    assert r2.status_code == 200
    assert r2.json()["duplicate"] is True
    assert r2.json()["settlement_id"] == out["settlement_id"]

    sts = client.get(f"/api/v1/settlements?period={PERIOD}", headers=h).json()
    assert len(sts) == 1 and sts[0]["source"] == "mt5"

    # 归属按已挂载账户解析：c1 有流水 -> 根节点活跃直推 1 -> 拿 L1 18%
    s = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h).json()
    assert Decimal(s["pool_total"]) == Decimal("1000")
    assert Decimal(s["grade_total"]) == Decimal("180")
    assert Decimal(s["payable_total"]) == Decimal("180")
    assert Decimal(s["residual_total"]) == Decimal("820")

    # 另一租户看不到
    create_tenant(client, admin, "team-d", "leader_d")
    hd = login(client, "leader_d", "leader-pass1")
    assert client.get(f"/api/v1/ledger/statements?period={PERIOD}", headers=hd).json() == []


def test_connector_rejects_unmapped_account(client):
    admin, t, h, key, cred_id, node = _setup(client)
    hk = {"X-API-Key": key}
    bad = _payload(
        external_ref="mt5:BrokerX:M-X:2026-12",
        period="2026-12",
        items=[
            {"investor_account": "70001", "net_profit": "5000", "performance_fee": "1000"},
            {"investor_account": "99999", "net_profit": "2000", "performance_fee": "400"},
        ],
    )
    r = client.post("/api/v1/connector/settlements", json=bad, headers=hk)
    assert r.status_code == 400
    assert "99999" in r.json()["detail"]
    # 整单拒绝，不留半截结算单
    assert client.get("/api/v1/settlements?period=2026-12", headers=h).json() == []


def test_connector_auth_failures(client):
    admin, t, h, key, cred_id, node = _setup(client)
    payload = _payload()

    assert client.post("/api/v1/connector/settlements", json=payload).status_code == 401
    assert client.post("/api/v1/connector/settlements", json=payload, headers={"X-API-Key": "fx_wrong"}).status_code == 401

    # 吊销后立即失效
    r = client.delete(f"/api/v1/tenants/{t['id']}/api-credentials/{cred_id}", headers=admin)
    assert r.status_code == 200
    assert client.post("/api/v1/connector/settlements", json=payload, headers={"X-API-Key": key}).status_code == 401

    # 重新签发后，停用租户 -> 403
    key2 = client.post(f"/api/v1/tenants/{t['id']}/api-credentials", headers=admin).json()["key"]
    r = client.patch(f"/api/v1/tenants/{t['id']}", json={"status": "disabled"}, headers=admin)
    assert r.status_code == 200
    assert client.post("/api/v1/connector/settlements", json=payload, headers={"X-API-Key": key2}).status_code == 403


def test_connector_does_not_need_member_username(client):
    """connector 明细不带 member_username 也能正确归属（由账户挂载决定）。"""
    admin, t, h, key, cred_id, node = _setup(client)
    hk = {"X-API-Key": key}
    # 另一个成员也挂一个账户
    n2 = create_member(client, h, "c2", node)["node_id"]
    r = client.post(
        "/api/v1/accounts",
        json={"member_node_id": n2, "broker": "BrokerX", "account_no": "70002", "master_account": "M-X"},
        headers=h,
    )
    assert r.status_code == 200
    p = _payload(
        external_ref="mt5:BrokerX:M-X:2026-11",
        items=[
            {"investor_account": "70001", "net_profit": "5000", "performance_fee": "1000"},
            {"investor_account": "70002", "net_profit": "3000", "performance_fee": "600"},
        ],
    )
    r = client.post("/api/v1/connector/settlements", json=p, headers=hk)
    assert r.status_code == 200, r.text
    s = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h).json()
    # 70001 挂 c1（根节点直推）：根拿 L1 18% = 180
    # 70002 挂 c2（c1 的直推）：c1 拿 L1 18% = 108；根拿 L2（需活跃直推≥1：根有 c1 活跃）15% = 90
    # 匹配：根拿 c1 级差收入 108 × 10% = 10.8
    assert Decimal(s["grade_total"]) == Decimal("378")
    assert Decimal(s["matching_total"]) == Decimal("10.8")
    assert Decimal(s["payable_total"]) == Decimal("388.8")
    assert Decimal(s["residual_total"]) == Decimal("1211.2")
