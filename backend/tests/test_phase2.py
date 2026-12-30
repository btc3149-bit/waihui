"""二期测试：跨租户风控扫描 / 旗标处置（解除、没收）/ 月结全自动 / 全局报表 / 动态压缩。"""
from decimal import Decimal

from app.database import AdminSessionLocal
from app.models import CommissionEntry, PeriodStatement, PeriodSummary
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


def _flags_for(client, admin, node_id):
    return [
        f
        for f in client.get("/api/v1/platform/risk/cross-tenant-scan", headers=admin).json()["flags"]
        if f["member_node_id"] == node_id and f["status"] == "open"
    ]


def test_cross_tenant_scan_account_then_dismiss(client):
    admin = admin_headers(client)
    t1 = create_tenant(client, admin, "team-s1", "leader_s1")
    create_tenant(client, admin, "team-s2", "leader_s2")
    h1 = login(client, "leader_s1", "leader-pass1")
    h2 = login(client, "leader_s2", "leader-pass1")
    a1 = create_member(client, h1, "s1_a")["node_id"]
    a2 = create_member(client, h2, "s2_a")["node_id"]

    # 同一 (broker, account_no) 挂在两个租户 -> 跨租户同源信号
    for h, node in ((h1, a1), (h2, a2)):
        r = client.post(
            "/api/v1/accounts",
            json={"member_node_id": node, "broker": "BrokerZ", "account_no": "55555", "master_account": "M-Z"},
            headers=h,
        )
        assert r.status_code == 200, r.text

    r = client.post("/api/v1/platform/risk/scan", headers=admin)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["created"] == 2
    assert {f["kind"] for f in body["flags"]} == {"cross_tenant_account"}
    assert {n["username"] for n in body["suspect_nodes"]} == {"s1_a", "s2_a"}

    # 幂等：再扫不重复建旗标
    r2 = client.post("/api/v1/platform/risk/scan", headers=admin)
    assert r2.json()["created"] == 0

    # 解除 s1_a 的旗标：该节点无其他 open 旗标 -> 取消 suspect
    flag = _flags_for(client, admin, a1)[0]
    r = client.patch(f"/api/v1/platform/risk/flags/{flag['id']}", json={"action": "dismiss", "note": "已核实"}, headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "dismissed"
    scan = client.get("/api/v1/platform/risk/cross-tenant-scan", headers=admin).json()
    assert {n["username"] for n in scan["suspect_nodes"]} == {"s2_a"}

    # 已处理的旗标不能再处理
    r = client.patch(f"/api/v1/platform/risk/flags/{flag['id']}", json={"action": "dismiss"}, headers=admin)
    assert r.status_code == 400


def test_forfeit_freezes_period_and_blocks_recompute(client):
    admin = admin_headers(client)
    t1 = create_tenant(client, admin, "team-f1", "leader_f1")
    create_tenant(client, admin, "team-f2", "leader_f2")
    h1 = login(client, "leader_f1", "leader-pass1")
    h2 = login(client, "leader_f2", "leader-pass1")
    f2 = create_member(client, h2, "f2_a")["node_id"]
    create_member(client, h1, "f1_a", t1["leader_node_id"])

    # 根节点拿 L1 18% = 180
    s = _import_and_compute(client, h1, "BrokerF", "F-1", "f1_a")
    assert _d(s["payable_total"]) == _d("180")

    # 同一地址绑定在两个租户 -> 双方 suspect，并产生 shared_address 旗标
    addr = "TMZrE7BQ4dfUNTstn5VcQXsE4V3eguFG49"
    assert client.put(f"/api/v1/payouts/address/{t1['leader_node_id']}", json={"address": addr}, headers=h1).status_code == 200
    assert client.put(f"/api/v1/payouts/address/{f2}", json={"address": addr}, headers=h2).status_code == 200
    flag = _flags_for(client, admin, t1["leader_node_id"])[0]
    assert flag["kind"] == "shared_address"

    # 未指定周期 -> 400
    r = client.patch(f"/api/v1/platform/risk/flags/{flag['id']}", json={"action": "forfeit"}, headers=admin)
    assert r.status_code == 400

    r = client.patch(
        f"/api/v1/platform/risk/flags/{flag['id']}", json={"action": "forfeit", "period": PERIOD}, headers=admin
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "forfeited" and _d(r.json()["forfeited_amount"]) == _d("180")

    db = AdminSessionLocal()
    entries = (
        db.query(CommissionEntry)
        .filter_by(tenant_id=t1["id"], period=PERIOD, beneficiary_node_id=t1["leader_node_id"])
        .all()
    )
    assert entries and all(e.status == "forfeited" for e in entries)
    stmt = (
        db.query(PeriodStatement)
        .filter_by(tenant_id=t1["id"], period=PERIOD, member_node_id=t1["leader_node_id"])
        .one()
    )
    assert _d(stmt.payable) == _d("0")
    summary = db.query(PeriodSummary).filter_by(tenant_id=t1["id"], period=PERIOD).one()
    assert _d(summary.payable_total) == _d("0") and _d(summary.residual_total) == _d("820")
    db.close()

    # 没收后该周期不可重算，也不再生成打款
    r = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h1)
    assert r.status_code == 400 and "没收" in r.json()["detail"]
    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD}, headers=h1)
    assert r.status_code == 400

    # 报表体现没收金额
    rep = client.get(f"/api/v1/platform/reports/overview?period={PERIOD}", headers=admin).json()
    assert _d(rep["funds"]["forfeited_total"]) == _d("180")
    assert _d(rep["funds"]["payable_total"]) == _d("0")


def test_forfeit_refuses_paid_period(client):
    admin = admin_headers(client)
    t1 = create_tenant(client, admin, "team-p1", "leader_p1")
    create_tenant(client, admin, "team-p2", "leader_p2")
    h1 = login(client, "leader_p1", "leader-pass1")
    h2 = login(client, "leader_p2", "leader-pass1")
    p2 = create_member(client, h2, "p2_a")["node_id"]
    create_member(client, h1, "p1_a", t1["leader_node_id"])
    _import_and_compute(client, h1, "BrokerP", "P-1", "p1_a")

    addr = "TScfhQSwjSEDmaL51cYTRNC1jEUjBLQyMr"
    client.put(f"/api/v1/payouts/address/{t1['leader_node_id']}", json={"address": addr}, headers=h1)
    client.put(f"/api/v1/payouts/address/{p2}", json={"address": addr}, headers=h2)
    # 首笔 10 + 余款 170，两批付清
    for _ in range(2):
        r = client.post("/api/v1/payouts/batches", json={"period": PERIOD}, headers=h1)
        if r.status_code != 200:
            break
        assert client.post(f"/api/v1/payouts/batches/{r.json()['id']}/execute", json={"tx_ref": "t"}, headers=h1).status_code == 200

    # 付清后：没收被拒
    flag = _flags_for(client, admin, t1["leader_node_id"])[0]
    r = client.patch(
        f"/api/v1/platform/risk/flags/{flag['id']}", json={"action": "forfeit", "period": PERIOD}, headers=admin
    )
    assert r.status_code == 400 and "已打款" in r.json()["detail"]


def test_monthly_close_auto_compute_and_reports(client):
    admin = admin_headers(client)
    create_tenant(client, admin, "team-c1", "leader_c1")
    create_tenant(client, admin, "team-c2", "leader_c2")
    create_tenant(client, admin, "team-c3", "leader_c3")
    h1 = login(client, "leader_c1", "leader-pass1")
    h3 = login(client, "leader_c3", "leader-pass1")
    create_member(client, h1, "c1_a")
    create_member(client, h3, "c3_a")

    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": PERIOD,
            "broker": "BrokerC",
            "master_account": "M-C1",
            "items": [
                {"investor_account": "C-1", "member_username": "c1_a", "net_profit": "5000", "performance_fee": "1000"}
            ],
        },
        headers=h1,
    )
    assert r.status_code == 200
    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": PERIOD,
            "broker": "BrokerC",
            "master_account": "M-C3",
            "items": [
                {"investor_account": "C-3", "member_username": "c3_a", "net_profit": "5000", "performance_fee": "1000"}
            ],
        },
        headers=h3,
    )
    assert r.status_code == 200

    r = client.post(f"/api/v1/platform/periods/{PERIOD}/close", headers=admin)
    assert r.status_code == 200, r.text
    out = r.json()
    assert {c["tenant_code"] for c in out["computed"]} == {"team-c1", "team-c3"}
    assert {s["tenant_code"] for s in out["skipped"]} == {"team-c2"}
    assert "没有结算数据" in out["skipped"][0]["reason"]
    assert {p["tenant_code"] for p in out["platform_settlements"]} == {"team-c1", "team-c3"}

    # 平台结算已 paid 的租户：再次月结跳过（幂等）
    ps = {p["tenant_code"]: p for p in out["platform_settlements"]}
    assert client.patch(f"/api/v1/platform/settlements/{ps['team-c1']['id']}", json={"status": "paid"}, headers=admin).status_code == 200
    r2 = client.post(f"/api/v1/platform/periods/{PERIOD}/close", headers=admin)
    assert r2.status_code == 200
    again = {p["tenant_code"]: p for p in r2.json()["platform_settlements"]}
    assert again["team-c1"].get("skipped") == "已结算"
    assert _d(again["team-c3"]["platform_share"]) == _d("1000")

    rep = client.get(f"/api/v1/platform/reports/overview?period={PERIOD}", headers=admin).json()
    assert rep["tenants"] == {"total": 3, "active": 3}
    assert rep["nodes"] == 5  # 3 个根 + c1_a + c3_a
    assert rep["members"] == 2
    assert _d(rep["funds"]["pool_total"]) == _d("2000")
    assert _d(rep["funds"]["grade_total"]) == _d("360")
    assert _d(rep["funds"]["payable_total"]) == _d("360")
    assert _d(rep["funds"]["residual_total"]) == _d("1640")
    assert _d(rep["funds"]["forfeited_total"]) == _d("0")
    assert _d(rep["platform"]["platform_share"]) == _d("2000")
    assert rep["platform"]["by_status"]["paid"] == 1 and rep["platform"]["by_status"]["pending"] == 1
    assert rep["payouts"]["batches"] == 0
    assert rep["risk"] == {"open_flags": 0, "suspect_nodes": 0}


def test_dynamic_compression_skips_inactive_node(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "team-dc", "leader_dc")
    h = login(client, "leader_dc", "leader-pass1")
    d1 = create_member(client, h, "dc_1", t["leader_node_id"])["node_id"]
    create_member(client, h, "dc_2", d1)
    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": PERIOD,
            "broker": "BrokerD",
            "master_account": "M-BrokerD",
            "items": [
                {"investor_account": "D-1", "member_username": "dc_2", "net_profit": "5000", "performance_fee": "1000"}
            ],
        },
        headers=h,
    )
    assert r.status_code == 200, r.text

    # 关掉活跃门控后：dc_1 拿 L1 18%，根节点（0 个活跃直推）拿 L2 15%
    r = client.put(
        f"/api/v1/tenants/{t['id']}/rules",
        json={"config": {"active_gate_enabled": False}},
        headers=h,
    )
    assert r.status_code == 200, r.text
    s = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h).json()
    assert _d(s["grade_total"]) == _d("330")  # 180 + 150

    # 打开动态压缩：不活跃（无活跃直推）的根节点被跳过
    r = client.put(
        f"/api/v1/tenants/{t['id']}/rules",
        json={"config": {"active_gate_enabled": False, "dynamic_compression": True}},
        headers=h,
    )
    assert r.status_code == 200, r.text
    s = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h).json()
    assert _d(s["grade_total"]) == _d("180")  # 只剩 dc_1


def test_connector_push_auto_computes(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "team-cc", "leader_cc")
    h = login(client, "leader_cc", "leader-pass1")
    node = create_member(client, h, "cc_1")["node_id"]
    r = client.post(
        "/api/v1/accounts",
        json={"member_node_id": node, "broker": "BrokerCC", "account_no": "88001", "master_account": "M-CC"},
        headers=h,
    )
    assert r.status_code == 200, r.text
    cred = client.post(f"/api/v1/tenants/{t['id']}/api-credentials", headers=admin).json()
    hk = {"X-API-Key": cred["key"]}
    payload = {
        "period": PERIOD,
        "broker": "BrokerCC",
        "master_account": "M-CC",
        "external_ref": "mt5:BrokerCC:M-CC:2026-11",
        "items": [{"investor_account": "88001", "net_profit": "5000", "performance_fee": "1000", "hwm_flag": True}],
    }
    r = client.post("/api/v1/connector/settlements", json=payload, headers=hk)
    assert r.status_code == 200, r.text
    out = r.json()
    assert "compute" in out, out
    assert _d(out["compute"]["pool_total"]) == _d("1000")
    assert _d(out["compute"]["grade_total"]) == _d("180")
    assert _d(out["compute"]["payable_total"]) == _d("180")
    # 推送即落台账（月结全自动）
    stmts = client.get(f"/api/v1/ledger/statements?period={PERIOD}", headers=h).json()
    assert any(s["username"] == "leader_cc" for s in stmts)

    # 重复推送：幂等，不重算
    r2 = client.post("/api/v1/connector/settlements", json=payload, headers=hk)
    assert r2.status_code == 200 and r2.json()["duplicate"] is True and "compute" not in r2.json()
