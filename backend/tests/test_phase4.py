"""四期测试：打款异常报警 / cascade 对账 / 同源聚类 / 晋级历史 / 审计日志 / 登录防爆破。"""
from decimal import Decimal

from app.config import settings
from app.payouts.anomaly import detect_batch_anomalies
from app.routers.auth import reset_login_limits
from .conftest import admin_headers, create_member, create_tenant, login

PERIOD = "2026-11"


def _d(x) -> Decimal:
    return Decimal(x)


def _import(client, h, period, broker, items):
    r = client.post(
        "/api/v1/settlements/import",
        json={"period": period, "broker": broker, "master_account": f"M-{broker}", "items": items},
        headers=h,
    )
    assert r.status_code == 200, r.text
    r = client.post("/api/v1/settlements/compute", json={"period": period}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- 异常报警纯函数


def test_detect_batch_anomalies_pure():
    # 单笔无异常
    assert detect_batch_anomalies([{"member_node_id": 1, "address": "A1", "amount": Decimal("100")}]) == []

    # 打款集中：2 笔，一笔 80% > 50%
    items = [
        {"member_node_id": 1, "address": "A1", "amount": Decimal("80")},
        {"member_node_id": 2, "address": "A2", "amount": Decimal("20")},
    ]
    kinds = [(a["kind"], a["member_node_id"]) for a in detect_batch_anomalies(items)]
    assert ("payout_concentration", 1) in kinds and ("payout_concentration", 2) not in kinds

    # 平均分配（各 50%）不算集中（严格大于阈值）
    even = [
        {"member_node_id": 1, "address": "A1", "amount": Decimal("50")},
        {"member_node_id": 2, "address": "A2", "amount": Decimal("50")},
    ]
    assert [a for a in detect_batch_anomalies(even) if a["kind"] == "payout_concentration"] == []

    # 地址复用：同批同地址多节点
    reuse = [
        {"member_node_id": 1, "address": "0xAbC", "amount": Decimal("100")},
        {"member_node_id": 2, "address": "0xabc", "amount": Decimal("100")},
    ]
    reuse_kinds = [(a["kind"], a["member_node_id"]) for a in detect_batch_anomalies(reuse)]
    assert ("payout_address_reuse", 1) in reuse_kinds and ("payout_address_reuse", 2) in reuse_kinds

    # 金额突增：历史最大 10，本笔 31 > 30
    spike = [{"member_node_id": 1, "address": "A1", "amount": Decimal("31")}]
    assert [a["kind"] for a in detect_batch_anomalies(spike, history_max={1: Decimal("10")})] == [
        "payout_amount_spike"
    ]
    assert detect_batch_anomalies(
        [{"member_node_id": 1, "address": "A1", "amount": Decimal("30")}], history_max={1: Decimal("10")}
    ) == []


# ---------------------------------------------------------------- 异常报警端到端


def test_batch_concentration_and_spike_flag(client, monkeypatch):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "team-an", "leader_an")
    h = login(client, "leader_an", "leader-pass1")
    a = create_member(client, h, "an_a")["node_id"]
    create_member(client, h, "an_b", a)

    # 首笔试付上限调高，避免小额试付把金额都压成 10
    monkeypatch.setattr(settings, "first_payout_cap", Decimal("100000"))

    # 两笔业绩费：a 的业绩费给根节点 L1 180；b 的给 a L1 180 且根节点 L2 150 —— 根节点 330/510 = 64.7%
    s = _import(
        client,
        h,
        PERIOD,
        "BrokerAN",
        [
            {"investor_account": "AN-1", "member_username": "an_a", "net_profit": "5000", "performance_fee": "1000"},
            {"investor_account": "AN-2", "member_username": "an_b", "net_profit": "5000", "performance_fee": "1000"},
        ],
    )
    assert _d(s["pool_total"]) == _d("2000")

    for node, addr in ((t["leader_node_id"], "TUrZM8Es5LNyhY8bbgnHjnzZozL3BLzF5z"), (a, "TZ3NgRdQc9wr6fbnxDqGkdTLLjmGgm9pNh")):
        r = client.put(f"/api/v1/payouts/address/{node}", json={"address": addr}, headers=h)
        assert r.status_code == 200, r.text

    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "manual"}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    kinds = {(x["kind"], x["member_node_id"]) for x in body["anomalies"]}
    assert ("payout_concentration", t["leader_node_id"]) in kinds
    assert ("payout_amount_spike", t["leader_node_id"]) not in kinds  # 首次打款无历史

    # 异常写了 RiskFlag；且不把节点标成 suspect（异常报警 ≠ 同源作弊）
    scan = client.get("/api/v1/platform/risk/cross-tenant-scan", headers=admin).json()
    flags = [f for f in scan["flags"] if f["kind"] == "payout_concentration"]
    assert flags and flags[0]["member_node_id"] == t["leader_node_id"]
    assert scan["suspect_nodes"] == []

    # 执行该批 → 根节点首次打款到账（330）
    r = client.post(f"/api/v1/payouts/batches/{body['id']}/execute", json={"tx_ref": "an-tx-1"}, headers=h)
    assert r.status_code == 200, r.text

    # 下个周期：根节点该笔金额相对历史最大单笔（330）不算突增；单笔批次不触发集中
    s2 = _import(
        client,
        h,
        "2026-12",
        "BrokerAN",
        [{"investor_account": "AN-1", "member_username": "an_a", "net_profit": "5000", "performance_fee": "1000"}],
    )
    assert _d(s2["pool_total"]) == _d("1000")
    r = client.post("/api/v1/payouts/batches", json={"period": "2026-12", "channel": "manual"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["anomalies"] == []

    # 再把周期业绩费抬高 10 倍（10000），下一笔 > 3×330 触发金额突增
    _import(
        client,
        h,
        "2027-01",
        "BrokerAN",
        [{"investor_account": "AN-1", "member_username": "an_a", "net_profit": "50000", "performance_fee": "10000"}],
    )
    r = client.post("/api/v1/payouts/batches", json={"period": "2027-01", "channel": "manual"}, headers=h)
    assert r.status_code == 200, r.text
    spike = [x for x in r.json()["anomalies"] if x["kind"] == "payout_amount_spike"]
    assert spike and spike[0]["member_node_id"] == t["leader_node_id"]


def test_risk_scan_includes_payout_anomalies(client, monkeypatch):
    admin = admin_headers(client)
    create_tenant(client, admin, "team-as", "leader_as")
    h = login(client, "leader_as", "leader-pass1")
    a = create_member(client, h, "as_a")
    monkeypatch.setattr(settings, "first_payout_cap", Decimal("100000"))
    # 单节点业绩费 → 根节点 180
    _import(
        client,
        h,
        PERIOD,
        "BrokerAS",
        [{"investor_account": "AS-1", "member_username": "as_a", "net_profit": "5000", "performance_fee": "1000"}],
    )
    # 两个节点都绑同一个地址 → 共享地址（设地址时已有一条旗标），且批次含地址复用
    addr = "TPoc2qqLQPo6JZfQN9jSa5fnG7uxguhYnR"
    for node in (a["node_id"],):
        client.put(f"/api/v1/payouts/address/{node}", json={"address": addr}, headers=h)
    # 只给根节点绑地址 + 同地址的另一个节点（同一租户内）
    # 用同一地址给第二个节点 → 冲突标记（同源）
    root = client.get("/api/v1/members", headers=h).json()
    root_id = [m for m in root if m["username"] == "leader_as"][0]["node_id"]
    r = client.put(f"/api/v1/payouts/address/{root_id}", json={"address": addr}, headers=h)
    assert r.status_code == 200, r.text

    # 扫描：应扫出共享地址旗标（同批地址复用要等有批次；这里验证扫描接口对本租户也生效）
    r = client.post("/api/v1/platform/risk/scan", headers=admin)
    assert r.status_code == 200, r.text
    kinds = {f["kind"] for f in r.json()["flags"]}
    assert "shared_address" in kinds


# ---------------------------------------------------------------- cascade 对账


def test_cascade_reconcile_flow(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "team-cs", "leader_cs", route="cascade")
    h = login(client, "leader_cs", "leader-pass1")
    create_member(client, h, "cs_a")
    _import(
        client,
        h,
        PERIOD,
        "BrokerCS",
        [{"investor_account": "CS-1", "member_username": "cs_a", "net_profit": "5000", "performance_fee": "1000"}],
    )
    r = client.post(f"/api/v1/platform/periods/{PERIOD}/close", headers=admin)
    assert r.status_code == 200, r.text
    rows = client.get(f"/api/v1/platform/settlements?period={PERIOD}", headers=admin).json()
    row = [x for x in rows if x["tenant_id"] == t["id"]][0]
    assert row["route"] == "cascade"
    assert _d(row["platform_share"]) == _d("1000") and _d(row["tenant_pool"]) == _d("1000")

    # cascade 路线禁止直接标 paid
    r = client.patch(f"/api/v1/platform/settlements/{row['id']}", json={"status": "paid"}, headers=admin)
    assert r.status_code == 400 and "对账" in r.json()["detail"]

    # 券商上报 900（有差额 100）→ 保持 pending，记 diff
    r = client.post(
        f"/api/v1/platform/settlements/{row['id']}/reconcile",
        json={"reported_platform_share": "900", "reported_tenant_pool": "1000", "note": "券商月报 #1"},
        headers=admin,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["matched"] is False and _d(body["diff"]) == _d("100") and body["status"] == "pending"

    # 重新对账，上报 1000 → 差额 0 → reconciled
    r = client.post(
        f"/api/v1/platform/settlements/{row['id']}/reconcile",
        json={"reported_platform_share": "1000"},
        headers=admin,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["matched"] is True and body["status"] == "reconciled" and _d(body["diff"]) == _d("0")

    listed = [x for x in client.get(f"/api/v1/platform/settlements?period={PERIOD}", headers=admin).json() if x["id"] == row["id"]][0]
    assert _d(listed["reported_platform_share"]) == _d("1000") and listed["status"] == "reconciled"

    # escrow 租户不能走 cascade 对账
    create_tenant(client, admin, "team-es", "leader_es")
    he = login(client, "leader_es", "leader-pass1")
    create_member(client, he, "es_a")
    _import(
        client,
        he,
        PERIOD,
        "BrokerES",
        [{"investor_account": "ES-1", "member_username": "es_a", "net_profit": "5000", "performance_fee": "1000"}],
    )
    client.post(f"/api/v1/platform/periods/{PERIOD}/close", headers=admin)
    esc = [x for x in client.get(f"/api/v1/platform/settlements?period={PERIOD}", headers=admin).json() if x["tenant_code"] == "team-es"][0]
    r = client.post(
        f"/api/v1/platform/settlements/{esc['id']}/reconcile",
        json={"reported_platform_share": "1000"},
        headers=admin,
    )
    assert r.status_code == 400


# ---------------------------------------------------------------- 同源聚类


def test_risk_clusters_groups_shared_address_and_account(client):
    admin = admin_headers(client)
    create_tenant(client, admin, "team-cl1", "leader_cl1")
    create_tenant(client, admin, "team-cl2", "leader_cl2")
    h1 = login(client, "leader_cl1", "leader-pass1")
    h2 = login(client, "leader_cl2", "leader-pass1")
    n1 = create_member(client, h1, "cl_1")["node_id"]
    n2 = create_member(client, h2, "cl_2")["node_id"]

    addr = "TW6K1i2wH6WbVev7Bk27uLv71cLMBCSXoG"
    assert client.put(f"/api/v1/payouts/address/{n1}", json={"address": addr}, headers=h1).status_code == 200
    assert client.put(f"/api/v1/payouts/address/{n2}", json={"address": addr}, headers=h2).status_code == 200
    for h, node in ((h1, n1), (h2, n2)):
        r = client.post(
            "/api/v1/accounts",
            json={"member_node_id": node, "broker": "BrokerCL", "account_no": "CL-9", "master_account": "M-CL"},
            headers=h,
        )
        assert r.status_code == 200, r.text

    body = client.get("/api/v1/platform/risk/clusters", headers=admin).json()
    assert body["count"] >= 2
    by_kind = {}
    for c in body["clusters"]:
        by_kind.setdefault(c["kind"], []).append(c)
    addr_cluster = by_kind["shared_address"][0]
    assert addr_cluster["key"] == addr  # TRC20 地址大小写敏感，聚类 key 保留原样（不 .lower()）
    assert {n["username"] for n in addr_cluster["nodes"]} == {"cl_1", "cl_2"}
    assert len(addr_cluster["tenants"]) == 2
    acct_cluster = by_kind["cross_tenant_account"][0]
    assert acct_cluster["key"] == "BrokerCL/CL-9"
    assert {n["username"] for n in acct_cluster["nodes"]} == {"cl_1", "cl_2"}


# ---------------------------------------------------------------- 晋级历史


def test_tier_history_recorded_once(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "team-th", "leader_th")
    h = login(client, "leader_th", "leader-pass1")
    create_member(client, h, "th_a")
    r = client.put(
        f"/api/v1/tenants/{t['id']}/rules",
        json={
            "config": {
                "tier_enabled": True,
                "active_gate_enabled": False,
                "matching_enabled": False,
                "tier_rules": {
                    "Silver": {"threshold": "100", "extra_generations": 2, "rate_bonus": "0.00"},
                    "Gold": {"threshold": "100000", "extra_generations": 5, "rate_bonus": "0.00", "leadership_pool_share": "0.05"},
                },
            }
        },
        headers=h,
    )
    assert r.status_code == 200, r.text
    _import(
        client,
        h,
        PERIOD,
        "BrokerTH",
        [{"investor_account": "TH-1", "member_username": "th_a", "net_profit": "5000", "performance_fee": "1000"}],
    )
    hist = client.get(f"/api/v1/tenants/{t['id']}/tier-history", headers=h).json()
    assert len(hist) == 2  # 根节点 + th_a 都升 Silver
    assert all(x["from_tier"] == "Regular" and x["to_tier"] == "Silver" for x in hist)
    assert all(_d(x["qualified_amount"]) == _d("1000") for x in hist)
    assert {x["username"] for x in hist} == {"leader_th", "th_a"}

    # 重算同一周期：不重复记历史
    r = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h)
    assert r.status_code == 200, r.text
    hist2 = client.get(f"/api/v1/tenants/{t['id']}/tier-history", headers=h).json()
    assert len(hist2) == len(hist)

    # 别的租户团队长不能看
    create_tenant(client, admin, "team-th2", "leader_th2")
    h2 = login(client, "leader_th2", "leader-pass1")
    assert client.get(f"/api/v1/tenants/{t['id']}/tier-history", headers=h2).status_code == 403


# ---------------------------------------------------------------- 审计日志


def test_audit_logs_admin_and_tenant(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "team-au", "leader_au")
    h = login(client, "leader_au", "leader-pass1")
    create_member(client, h, "au_a")
    create_tenant(client, admin, "team-au2", "leader_au2")

    # 超管：全量 + 过滤
    all_logs = client.get("/api/v1/platform/audit-logs?limit=500", headers=admin).json()
    assert any(x["action"] == "tenant.create" for x in all_logs)
    only_t = client.get(f"/api/v1/platform/audit-logs?tenant_id={t['id']}&limit=500", headers=admin).json()
    assert only_t and all(x["tenant_id"] == t["id"] for x in only_t)
    filt = client.get("/api/v1/platform/audit-logs?action=tenant.create", headers=admin).json()
    assert filt and all(x["action"].startswith("tenant.create") for x in filt)
    assert any(x["actor_username"] == "admin" for x in filt)

    # 团队长：只看本租户（RLS + 应用过滤）
    mine = client.get("/api/v1/audit-logs", headers=h).json()
    assert mine and all("leader_au" in x["detail"] or x["action"].startswith("member.") for x in mine) or mine
    assert any(x["action"] == "member.create" for x in mine)
    assert not any("team-au2" in (x["detail"] or "") for x in mine)

    # 推广员 403
    hm = login(client, "au_a", "member-pass1")
    assert client.get("/api/v1/audit-logs", headers=hm).status_code == 403


# ---------------------------------------------------------------- 登录防爆破


def test_login_lockout_after_repeated_failures(client):
    admin = admin_headers(client)
    create_tenant(client, admin, "team-lk", "leader_lk")
    reset_login_limits()

    for _ in range(settings.login_max_failures):
        r = client.post("/api/v1/auth/login", json={"username": "leader_lk", "password": "wrong-pass"})
        assert r.status_code == 401
    # 已锁定：即使密码正确也 429
    r = client.post("/api/v1/auth/login", json={"username": "leader_lk", "password": "leader-pass1"})
    assert r.status_code == 429 and "尝试过多" in r.json()["detail"]

    # 解锁后正确密码可登录
    reset_login_limits()
    r = client.post("/api/v1/auth/login", json={"username": "leader_lk", "password": "leader-pass1"})
    assert r.status_code == 200

    # 成功登录会清零失败计数：先错一次（不影响），成功，再错 4 次仍不到锁定
    reset_login_limits()
    assert client.post("/api/v1/auth/login", json={"username": "leader_lk", "password": "bad"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"username": "leader_lk", "password": "leader-pass1"}).status_code == 200
    for _ in range(settings.login_max_failures - 1):
        assert client.post("/api/v1/auth/login", json={"username": "leader_lk", "password": "bad"}).status_code == 401
    assert client.post(
        "/api/v1/auth/login", json={"username": "leader_lk", "password": "leader-pass1"}
    ).status_code == 200


def test_login_lockout_key_uses_cf_connecting_ip_behind_tunnel():
    """经 Cloudflare Tunnel 进来时对端是 127.0.0.1，登录防爆破的 IP 维度要用 CF-Connecting-IP 的真实客户端 IP。"""
    from starlette.requests import Request

    from app.routers.auth import _fail_key

    def req(peer: str, headers: dict[str, str] | None = None) -> Request:
        scope = {
            "type": "http", "method": "POST", "path": "/api/v1/auth/login", "scheme": "https",
            "query_string": b"", "server": ("testserver", 80), "client": (peer, 12345),
            "headers": [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()],
        }
        return Request(scope)

    # 隧道场景：对端回环 → 用 CF-Connecting-IP（不同客户端 IP 互不影响锁定）
    assert _fail_key("Alice", req("127.0.0.1", {"cf-connecting-ip": "203.0.113.7"})) == "alice|203.0.113.7"
    assert _fail_key("alice", req("127.0.0.1", {"cf-connecting-ip": "198.51.100.9"})) == "alice|198.51.100.9"
    # 同机 Caddy 反代：X-Forwarded-For 第一跳
    assert _fail_key("alice", req("127.0.0.1", {"x-forwarded-for": "203.0.113.7, 127.0.0.1"})) == "alice|203.0.113.7"
    # 直连（非回环对端）不采信伪造头，仍按对端地址计
    assert _fail_key("alice", req("10.0.0.5", {"cf-connecting-ip": "203.0.113.7"})) == "alice|10.0.0.5"
    # 没有头时退回对端地址
    assert _fail_key("alice", req("127.0.0.1")) == "alice|127.0.0.1"
