"""一期 MVP 验收：开两个测试租户 -> 各自录入结算单 -> 各自算酬互不可见 -> 各自打款批次 -> 总端全可见。"""
from decimal import Decimal

from .conftest import admin_headers, create_member, create_tenant, login

PERIOD = "2026-11"


def _d(x) -> Decimal:
    return Decimal(x)


def test_full_mvp_loop(client):
    admin = admin_headers(client)
    ta = create_tenant(client, admin, "team-a", "leader_a")
    tb = create_tenant(client, admin, "team-b", "leader_b")
    ha = login(client, "leader_a", "leader-pass")
    hb = login(client, "leader_b", "leader-pass")

    # ---------- 租户 A：leader_a(根) -> p1 -> p2 -> p3 -> p4 ----------
    nodes = {}
    parent = ta["leader_node_id"]
    for name in ("p1", "p2", "p3", "p4"):
        nodes[name] = create_member(client, ha, name, parent)["node_id"]
        parent = nodes[name]

    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": PERIOD,
            "broker": "BrokerA",
            "master_account": "M-A",
            "items": [
                {
                    "investor_account": "A-9001",
                    "member_username": "p4",
                    "net_profit": "5000",
                    "performance_fee": "1000",
                    "hwm_flag": True,
                }
            ],
        },
        headers=ha,
    )
    assert r.status_code == 200, r.text

    r = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=ha)
    assert r.status_code == 200, r.text
    s = r.json()
    assert _d(s["pool_total"]) == _d("1000")
    assert _d(s["grade_total"]) == _d("180")  # p3 拿 L1 18%
    assert _d(s["matching_total"]) == _d("18")  # p2 拿 p3 级差收入 10%
    assert _d(s["payable_total"]) == _d("198")
    assert _d(s["residual_total"]) == _d("802")  # 沉没归租户

    stmts = {x["username"]: x for x in client.get(f"/api/v1/ledger/statements?period={PERIOD}", headers=ha).json()}
    assert _d(stmts["p3"]["grade_total"]) == _d("180") and _d(stmts["p3"]["payable"]) == _d("180")
    assert _d(stmts["p2"]["matching_total"]) == _d("18") and _d(stmts["p2"]["payable"]) == _d("18")
    assert "leader_a" not in stmts  # 根节点当月没有活跃直推，不拿钱

    entries = client.get(f"/api/v1/ledger/entries?period={PERIOD}", headers=ha).json()
    assert sorted(e["kind"] for e in entries) == ["grade", "matching"]

    # 推广员 p3 只能看自己的账单
    hp3 = login(client, "p3", "member-pass")
    own = client.get(f"/api/v1/ledger/statements?period={PERIOD}", headers=hp3).json()
    assert [x["username"] for x in own] == ["p3"]

    # ---------- 租户 A 打款：首笔小额试付，再付余款 ----------
    for name, addr in (("p3", "TAddrP3xxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"), ("p2", "TAddrP2xxxxxxxxxxxxxxxxxxxxxxxxxxxxxx")):
        r = client.put(f"/api/v1/payouts/address/{nodes[name]}", json={"address": addr, "chain": "TRC20"}, headers=ha)
        assert r.status_code == 200 and r.json()["active_address"] == addr

    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD}, headers=ha)
    assert r.status_code == 200, r.text
    b1 = r.json()
    assert _d(b1["total_amount"]) == _d("20")  # 首笔试付上限 10 × 2 人
    assert client.post(f"/api/v1/payouts/batches/{b1['id']}/execute", json={"tx_ref": "tx-1"}, headers=ha).status_code == 200
    entries = client.get(f"/api/v1/ledger/entries?period={PERIOD}", headers=ha).json()
    assert all(e["status"] == "payable" for e in entries)  # 未付清，仍为 payable

    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD}, headers=ha)
    assert r.status_code == 200, r.text
    b2 = r.json()
    assert _d(b2["total_amount"]) == _d("178")
    assert client.post(f"/api/v1/payouts/batches/{b2['id']}/execute", json={"tx_ref": "tx-2"}, headers=ha).status_code == 200
    entries = client.get(f"/api/v1/ledger/entries?period={PERIOD}", headers=ha).json()
    assert all(e["status"] == "paid" for e in entries)

    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD}, headers=ha)
    assert r.status_code == 400  # 没有可打款项目

    r = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=ha)
    assert r.status_code == 400  # 已打款周期不能重算

    # ---------- 租户 B：独立数据，互不可见 ----------
    create_member(client, hb, "b_p1")
    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": PERIOD,
            "broker": "BrokerB",
            "master_account": "M-B",
            "items": [
                {
                    "investor_account": "B-1",
                    "member_username": "b_p1",
                    "net_profit": "10000",
                    "performance_fee": "2000",
                }
            ],
        },
        headers=hb,
    )
    assert r.status_code == 200, r.text
    r = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=hb)
    assert r.status_code == 200, r.text
    s = r.json()
    assert _d(s["pool_total"]) == _d("2000")
    assert _d(s["grade_total"]) == _d("360")  # 根节点 18%
    assert _d(s["matching_total"]) == _d("0")
    assert _d(s["payable_total"]) == _d("360")
    assert _d(s["residual_total"]) == _d("1640")

    stmts_b = client.get(f"/api/v1/ledger/statements?period={PERIOD}", headers=hb).json()
    assert {x["username"] for x in stmts_b} == {"leader_b"}

    # B 看不到 A 的租户数据
    assert {x["username"] for x in client.get(f"/api/v1/ledger/statements?period={PERIOD}", headers=hb).json()} == {"leader_b"}

    # ---------- 总端全可见 + 平台结算 ----------
    ledger = client.get(f"/api/v1/platform/ledger?period={PERIOD}", headers=admin).json()
    assert {x["tenant_code"] for x in ledger} == {"team-a", "team-b"}
    a_row = next(x for x in ledger if x["tenant_code"] == "team-a")
    assert _d(a_row["payable_total"]) == _d("198")

    all_stmts = client.get(f"/api/v1/platform/statements?period={PERIOD}", headers=admin).json()
    assert {x["tenant_code"] for x in all_stmts} == {"team-a", "team-b"}

    r = client.post("/api/v1/platform/settlements/generate", json={"period": PERIOD}, headers=admin)
    assert r.status_code == 200, r.text
    ps = {x["tenant_code"]: x for x in r.json()}
    assert _d(ps["team-a"]["customer_profit"]) == _d("5000")
    assert _d(ps["team-a"]["platform_share"]) == _d("1000")
    assert _d(ps["team-a"]["tenant_pool"]) == _d("1000")
    assert _d(ps["team-b"]["customer_profit"]) == _d("10000")
    assert _d(ps["team-b"]["platform_share"]) == _d("2000")
    assert _d(ps["team-b"]["tenant_pool"]) == _d("2000")

    r = client.patch(f"/api/v1/platform/settlements/{ps['team-a']['id']}", json={"status": "paid"}, headers=admin)
    assert r.status_code == 200 and r.json()["status"] == "paid"


def test_multi_broker_merge_and_clawback(client):
    admin = admin_headers(client)
    ta = create_tenant(client, admin, "team-m", "leader_m")
    h = login(client, "leader_m", "leader-pass")
    p1 = create_member(client, h, "m1", ta["leader_node_id"])["node_id"]
    create_member(client, h, "m2", p1)

    # 两家券商并行：同一客户 p2 的业绩费合并口径沿同一棵树分配
    for broker, fee in (("BrokerA", "1000"), ("BrokerB", "500")):
        r = client.post(
            "/api/v1/settlements/import",
            json={
                "period": PERIOD,
                "broker": broker,
                "master_account": f"M-{broker}",
                "items": [
                    {
                        "investor_account": f"{broker}-1",
                        "member_username": "m2",
                        "net_profit": "5000",
                        "performance_fee": fee,
                    }
                ],
            },
            headers=h,
        )
        assert r.status_code == 200, r.text
    r = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h)
    s = r.json()
    assert _d(s["pool_total"]) == _d("1500")
    assert _d(s["grade_total"]) == _d("270")  # m1 拿 18% × 1500
    assert _d(s["matching_total"]) == _d("27")  # 根节点拿 m1 级差 10%
    assert _d(s["residual_total"]) == _d("1203")

    entries = client.get(f"/api/v1/ledger/entries?period={PERIOD}", headers=h).json()
    grade_entries = [e for e in entries if e["kind"] == "grade"]
    assert sorted(e["broker"] for e in grade_entries) == ["BrokerA", "BrokerB"]
    assert _d(sum(_d(e["amount"]) for e in grade_entries)) == _d("270")

    # 回冲：负调整结转，冲抵未来佣金，余额不为负
    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": "2026-12",
            "broker": "BrokerA",
            "master_account": "M-BrokerA",
            "items": [
                {
                    "investor_account": "BrokerA-1",
                    "member_username": "m2",
                    "net_profit": "5000",
                    "performance_fee": "1000",
                }
            ],
            "adjustments": [{"member_username": "m1", "type": "withdrawal_reversal", "amount": "-200"}],
        },
        headers=h,
    )
    assert r.status_code == 200, r.text
    s = client.post("/api/v1/settlements/compute", json={"period": "2026-12"}, headers=h).json()
    assert _d(s["grade_total"]) == _d("180")
    stmts = {x["username"]: x for x in client.get("/api/v1/ledger/statements?period=2026-12", headers=h).json()}
    assert _d(stmts["m1"]["payable"]) == _d("0")
    assert _d(stmts["m1"]["offset_total"]) == _d("180")
    assert _d(stmts["m1"]["debt_balance"]) == _d("20")  # 余额 20 结转

    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": "2027-01",
            "broker": "BrokerA",
            "master_account": "M-BrokerA",
            "items": [
                {
                    "investor_account": "BrokerA-1",
                    "member_username": "m2",
                    "net_profit": "5000",
                    "performance_fee": "1000",
                }
            ],
        },
        headers=h,
    )
    assert r.status_code == 200
    s = client.post("/api/v1/settlements/compute", json={"period": "2027-01"}, headers=h).json()
    stmts = {x["username"]: x for x in client.get("/api/v1/ledger/statements?period=2027-01", headers=h).json()}
    assert _d(stmts["m1"]["offset_total"]) == _d("20")
    assert _d(stmts["m1"]["payable"]) == _d("160")
    assert _d(stmts["m1"]["debt_balance"]) == _d("0")


def test_csv_import_and_tenant_rule_override(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "team-csv", "leader_csv")
    h = login(client, "leader_csv", "leader-pass")
    create_member(client, h, "c1")

    csv_text = (
        "record_type,investor_account,member_username,net_profit,performance_fee,hwm_flag,"
        "adjustment_type,adjustment_amount,related_period,note\n"
        "item,C-1,c1,3000,600,true,,,,\n"
    )
    r = client.post(
        "/api/v1/settlements/import-csv",
        json={"period": PERIOD, "broker": "CSVBroker", "csv": csv_text},
        headers=h,
    )
    assert r.status_code == 200, r.text
    assert r.json()["items"] == 1

    # 租户覆盖参数：L1 从 18% 调到 16%（不得低于平台下限 15%）
    r = client.put(f"/api/v1/tenants/{t['id']}/rules", json={"config": {"grade_rates": {"1": "0.16"}}}, headers=h)
    assert r.status_code == 200, r.text
    r = client.put(f"/api/v1/tenants/{t['id']}/rules", json={"config": {"grade_rates": {"1": "0.10"}}}, headers=h)
    assert r.status_code == 400

    s = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h).json()
    assert _d(s["grade_total"]) == _d("96")  # 600 × 16%
    assert _d(s["matching_total"]) == _d("0")
    assert _d(s["residual_total"]) == _d("504")


def test_address_cooldown_and_same_source_flag(client):
    admin = admin_headers(client)
    create_tenant(client, admin, "team-x", "leader_x")
    create_tenant(client, admin, "team-y", "leader_y")
    hx = login(client, "leader_x", "leader-pass")
    hy = login(client, "leader_y", "leader-pass")
    x1 = create_member(client, hx, "x1")["node_id"]
    y1 = create_member(client, hy, "y1")["node_id"]

    addr = "TSharedAddressxxxxxxxxxxxxxxxxxxxxxxxx"
    r = client.put(f"/api/v1/payouts/address/{x1}", json={"address": addr}, headers=hx)
    assert r.status_code == 200 and r.json()["active_address"] == addr

    # 修改地址：冷静期，active 不变
    r = client.put(f"/api/v1/payouts/address/{x1}", json={"address": "TNewAddressxxxxxxxxxxxxxxxxxxxxxxxxx"}, headers=hx)
    assert r.status_code == 200
    body = r.json()
    assert body["active_address"] == addr
    assert body["pending_address"] == "TNewAddressxxxxxxxxxxxxxxxxxxxxxxxxx"
    assert body["pending_effective_at"] is not None

    # 同一地址出现在另一个租户 -> 同源识别命中，双方 suspect
    r = client.put(f"/api/v1/payouts/address/{y1}", json={"address": addr}, headers=hy)
    assert r.status_code == 200
    scan = client.get("/api/v1/platform/risk/cross-tenant-scan", headers=admin).json()
    assert {n["username"] for n in scan["suspect_nodes"]} == {"x1", "y1"}
    assert len(scan["flags"]) >= 2

    # 被标记 suspect 的节点不计入活跃直推：根节点拿不到级差
    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": PERIOD,
            "broker": "BrokerY",
            "master_account": "M-Y",
            "items": [
                {
                    "investor_account": "Y-1",
                    "member_username": "y1",
                    "net_profit": "5000",
                    "performance_fee": "1000",
                }
            ],
        },
        headers=hy,
    )
    assert r.status_code == 200
    s = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=hy).json()
    assert _d(s["grade_total"]) == _d("0")
    assert _d(s["residual_total"]) == _d("1000")
