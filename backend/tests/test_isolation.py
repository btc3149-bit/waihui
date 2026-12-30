"""多租户隔离测试：资金级安全硬性项。"""
from decimal import Decimal

from .conftest import admin_headers, create_member, create_tenant, login

PERIOD = "2026-11"


def _seed_tenant_a(client, ha) -> int:
    node = create_member(client, ha, "a_p1")["node_id"]
    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": PERIOD,
            "broker": "BrokerA",
            "master_account": "M-A",
            "items": [
                {
                    "investor_account": "A-1",
                    "member_username": "a_p1",
                    "net_profit": "5000",
                    "performance_fee": "1000",
                }
            ],
        },
        headers=ha,
    )
    assert r.status_code == 200, r.text
    r = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=ha)
    assert r.status_code == 200, r.text
    return node


def test_two_tenants_are_isolated(client):
    admin = admin_headers(client)
    ta = create_tenant(client, admin, "tenant-a", "leader_a")
    create_tenant(client, admin, "tenant-b", "leader_b")
    ha = login(client, "leader_a", "leader-pass1")
    hb = login(client, "leader_b", "leader-pass1")

    a_node = _seed_tenant_a(client, ha)

    for path in (
        f"/api/v1/ledger/statements?period={PERIOD}",
        f"/api/v1/ledger/entries?period={PERIOD}",
        f"/api/v1/ledger/summary?period={PERIOD}",
        f"/api/v1/settlements?period={PERIOD}",
    ):
        r = client.get(path, headers=hb)
        assert r.status_code == 200
        assert r.json() == [], path

    # B 的成员列表只有自己的根节点
    members_b = client.get("/api/v1/members", headers=hb).json()
    assert {m["username"] for m in members_b} == {"leader_b"}

    # B 没有数据，不能算出任何东西
    r = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=hb)
    assert r.status_code == 400

    # B 不能触碰 A 的节点、租户参数
    assert client.get(f"/api/v1/payouts/address/{a_node}", headers=hb).status_code == 404
    assert client.put(f"/api/v1/tenants/{ta['id']}/rules", json={"config": {}}, headers=hb).status_code == 403
    r = client.post(
        "/api/v1/members",
        json={"username": "x_child", "password": "member-pass1", "parent_node_id": a_node},
        headers=hb,
    )
    assert r.status_code == 404

    # A 自己的数据完好
    stmts = client.get(f"/api/v1/ledger/statements?period={PERIOD}", headers=ha).json()
    assert len(stmts) == 1 and stmts[0]["username"] == "leader_a"
    assert Decimal(stmts[0]["payable"]) == Decimal("180")


def test_disabled_tenant_is_blocked(client):
    admin = admin_headers(client)
    tb = create_tenant(client, admin, "tenant-b", "leader_b")
    hb = login(client, "leader_b", "leader-pass1")
    assert client.get("/api/v1/members", headers=hb).status_code == 200

    r = client.patch(f"/api/v1/tenants/{tb['id']}", json={"status": "disabled"}, headers=admin)
    assert r.status_code == 200

    assert client.get("/api/v1/members", headers=hb).status_code == 403
    r = client.post("/api/v1/auth/login", json={"username": "leader_b", "password": "leader-pass1"})
    assert r.status_code == 403


def test_promoter_sees_only_own_ledger(client):
    admin = admin_headers(client)
    create_tenant(client, admin, "tenant-a", "leader_a")
    ha = login(client, "leader_a", "leader-pass1")
    p1 = create_member(client, ha, "p1")["node_id"]
    p2 = create_member(client, ha, "p2", p1)["node_id"]
    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": PERIOD,
            "broker": "BrokerA",
            "master_account": "M-A",
            "items": [
                {
                    "investor_account": "A-2",
                    "member_username": "p2",
                    "net_profit": "5000",
                    "performance_fee": "1000",
                }
            ],
        },
        headers=ha,
    )
    assert r.status_code == 200
    assert client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=ha).status_code == 200

    hp2 = login(client, "p2", "member-pass1")
    own = client.get(f"/api/v1/ledger/statements?period={PERIOD}", headers=hp2).json()
    assert own == []  # p2 自己是业绩来源，没有级差收入
    own_entries = client.get(f"/api/v1/ledger/entries?period={PERIOD}", headers=hp2).json()
    assert own_entries == []
    assert client.get("/api/v1/ledger/summary", headers=hp2).status_code == 403

    hp1 = login(client, "p1", "member-pass1")
    stmts = client.get(f"/api/v1/ledger/statements?period={PERIOD}", headers=hp1).json()
    assert [s["username"] for s in stmts] == ["p1"]
    assert Decimal(stmts[0]["payable"]) == Decimal("180")
    entries = client.get(f"/api/v1/ledger/entries?period={PERIOD}", headers=hp1).json()
    assert len(entries) == 1 and entries[0]["beneficiary_username"] == "p1"

    # 推广员只能看到自己的成员
    assert [m["username"] for m in client.get("/api/v1/members", headers=hp1).json()] == ["p1"]
