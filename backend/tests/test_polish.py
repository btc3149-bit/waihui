"""打磨回归测试：对账状态回退 / 热钱包批次收口 / 取消批次条件更新 / 入参长度校验 / CSV BOM。"""
from decimal import Decimal
from types import SimpleNamespace

from app.database import AdminSessionLocal
from app.models import PayoutBatch, PayoutItem, RiskFlag

from .conftest import admin_headers, create_member, create_tenant, login

PERIOD = "2026-12"
TRC20_A = "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb"
TRC20_B = "TQ3z2uX1oP4vN7mK8sL5dF6gH9jC2bY4eK"
EVM_A = "0x" + "ab" * 20
EVM_B = "0x" + "cd" * 20


def _d(x) -> Decimal:
    return Decimal(x)


def _setup_chain(client, code):
    """租户 leader(root) -> a -> b，关活跃门控使 L1/L2 都发：fee 1000 on b => a 级差 180，root 级差 150 + 匹配 18 = 168。"""
    admin = admin_headers(client)
    t = create_tenant(client, admin, code, f"leader_{code}")
    h = login(client, f"leader_{code}", "leader-pass1")
    a = create_member(client, h, f"{code}_a", t["leader_node_id"])["node_id"]
    b = create_member(client, h, f"{code}_b", a)["node_id"]
    r = client.put(
        f"/api/v1/tenants/{t['id']}/rules",
        json={"config": {"active_gate_enabled": False}},
        headers=h,
    )
    assert r.status_code == 200, r.text
    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": PERIOD,
            "broker": "BrokerP",
            "master_account": "M-P",
            "items": [
                {
                    "investor_account": f"ACC-{code}",
                    "member_username": f"{code}_b",
                    "net_profit": "5000",
                    "performance_fee": "1000",
                }
            ],
        },
        headers=h,
    )
    assert r.status_code == 200, r.text
    r = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h)
    assert r.status_code == 200, r.text
    return admin, t, h, a, b


def _bind(client, h, node_id, address, chain):
    r = client.put(f"/api/v1/payouts/address/{node_id}", json={"address": address, "chain": chain}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- 对账状态回退


def test_reconcile_with_diff_after_reconciled_resets_pending(client):
    """cascade 对账：已 reconciled 的结算单若重新对账出现差额，必须回到 pending 待查（不能停留在 reconciled）。"""
    admin = admin_headers(client)
    t = create_tenant(client, admin, "pol-rc", "leader_polrc", route="cascade")
    h = login(client, "leader_polrc", "leader-pass1")
    create_member(client, h, "polrc_a")
    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": PERIOD,
            "broker": "BrokerRC",
            "master_account": "M-RC",
            "items": [
                {"investor_account": "RC-1", "member_username": "polrc_a", "net_profit": "5000", "performance_fee": "1000"}
            ],
        },
        headers=h,
    )
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/platform/periods/{PERIOD}/close", headers=admin)
    assert r.status_code == 200, r.text
    row = [x for x in client.get(f"/api/v1/platform/settlements?period={PERIOD}", headers=admin).json() if x["tenant_id"] == t["id"]][0]

    r = client.post(f"/api/v1/platform/settlements/{row['id']}/reconcile", json={"reported_platform_share": "1000"}, headers=admin)
    assert r.status_code == 200 and r.json()["status"] == "reconciled"

    # 券商更正上报 900：与系统算的 1000 有差额 → 回到 pending
    r = client.post(f"/api/v1/platform/settlements/{row['id']}/reconcile", json={"reported_platform_share": "900"}, headers=admin)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["matched"] is False and _d(body["diff"]) == _d("100") and body["status"] == "pending", body


# ---------------------------------------------------------------- 热钱包批次收口


def test_hot_wallet_batch_finishes_after_forfeit_cancels_pending_item(client):
    """热钱包批次：一笔已上报 paid、另一笔被平台没收作废（cancelled）后，批次应自动收口为 executed，而不是永远卡在 draft。"""
    admin, t, h, a, b = _setup_chain(client, "polhw")
    _bind(client, h, t["leader_node_id"], EVM_A, "BEP20")
    _bind(client, h, a, EVM_B, "BEP20")

    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "hot_wallet"}, headers=h)
    assert r.status_code == 200, r.text
    batch = r.json()
    detail = client.get(f"/api/v1/payouts/batches/{batch['id']}", headers=h).json()
    assert len(detail["items"]) == 2

    root_item = next(it for it in detail["items"] if it["member_node_id"] == t["leader_node_id"])
    r = client.post(
        f"/api/v1/payouts/batches/{batch['id']}/report",
        json={"item_id": root_item["id"], "tx_hash": "0x" + "ab" * 32},
        headers=h,
    )
    assert r.status_code == 200 and r.json()["batch_status"] == "draft"

    # 平台没收节点 a 的佣金：a 的待打款明细被作废
    db = AdminSessionLocal()
    try:
        flag = RiskFlag(tenant_id=t["id"], kind="shared_address", member_node_id=a, detail="polish test")
        db.add(flag)
        db.commit()
        db.refresh(flag)
        fid = flag.id
    finally:
        db.close()
    r = client.patch(f"/api/v1/platform/risk/flags/{fid}", json={"action": "forfeit", "period": PERIOD}, headers=admin)
    assert r.status_code == 200, r.text

    detail = client.get(f"/api/v1/payouts/batches/{batch['id']}", headers=h).json()
    statuses = sorted(it["status"] for it in detail["items"])
    assert statuses == ["cancelled", "paid"], statuses
    assert detail["status"] == "executed", detail["status"]

    # 草稿已收口：该周期可以继续新建批次拿 root 的余款
    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "manual"}, headers=h)
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------- 取消批次条件更新


def test_cancel_batch_cannot_overwrite_executed_batch_with_stale_snapshot(client, monkeypatch):
    """取消批次用条件更新（WHERE status='draft'）抢占：并发执行已把批次置为 executed 时，过期快照不能再把明细改成 cancelled。"""
    admin, t, h, a, b = _setup_chain(client, "polcx")
    _bind(client, h, t["leader_node_id"], TRC20_A, "TRC20")
    _bind(client, h, a, TRC20_B, "TRC20")
    batch = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "manual"}, headers=h).json()

    # 模拟并发：另一个事务已把批次置为 executed（DB 真实状态），但取消请求拿到的是过期快照（status=draft）
    db = AdminSessionLocal()
    try:
        pb = db.get(PayoutBatch, batch["id"])
        pb.status = "executed"
        db.commit()
    finally:
        db.close()

    import app.routers.payouts as payouts_mod

    real_get_batch = payouts_mod._get_batch

    def stale_get_batch(db_, tenant_id, batch_id):
        obj = real_get_batch(db_, tenant_id, batch_id)
        return SimpleNamespace(id=obj.id, status="draft", tenant_id=obj.tenant_id)

    monkeypatch.setattr(payouts_mod, "_get_batch", stale_get_batch)

    r = client.post(f"/api/v1/payouts/batches/{batch['id']}/cancel", headers=h)
    assert r.status_code == 400, r.text

    db = AdminSessionLocal()
    try:
        assert db.get(PayoutBatch, batch["id"]).status == "executed"
        items = db.query(PayoutItem).filter_by(batch_id=batch["id"]).all()
        assert all(it.status == "pending" for it in items), [it.status for it in items]
    finally:
        db.close()


# ---------------------------------------------------------------- 入参长度校验


def test_overlong_tx_ref_and_broker_rejected_with_422(client):
    """超长 tx_ref / broker 应被 schema 拦下返回 422，而不是写库时触发数据库错误变成 500。"""
    admin, t, h, a, b = _setup_chain(client, "polln")
    _bind(client, h, t["leader_node_id"], TRC20_A, "TRC20")

    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "manual", "broker": "B" * 65}, headers=h)
    assert r.status_code == 422, r.text

    batch = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "manual"}, headers=h).json()
    r = client.post(f"/api/v1/payouts/batches/{batch['id']}/execute", json={"tx_ref": "x" * 129}, headers=h)
    assert r.status_code == 422, r.text

    r = client.post(
        "/api/v1/settlements/import-csv",
        json={
            "period": PERIOD,
            "broker": "B" * 65,
            "csv": "investor_account,member_username,net_profit,performance_fee\nX1,polln_b,100,10\n",
        },
        headers=h,
    )
    assert r.status_code == 422, r.text


# ---------------------------------------------------------------- CSV BOM


def test_import_csv_accepts_utf8_bom(client):
    """Excel 导出的 UTF-8 CSV 带 BOM：首列表头不能变成 '\\ufeffinvestor_account' 导致解析失败。"""
    admin = admin_headers(client)
    create_tenant(client, admin, "polbom", "leader_polbom")
    h = login(client, "leader_polbom", "leader-pass1")
    create_member(client, h, "polbom_a")
    csv_text = "\ufeffinvestor_account,member_username,net_profit,performance_fee\nBOM-1,polbom_a,5000,1000\n"
    r = client.post(
        "/api/v1/settlements/import-csv",
        json={"period": PERIOD, "broker": "BrokerB", "csv": csv_text},
        headers=h,
    )
    assert r.status_code == 200, r.text
    assert r.json()["items"] == 1


def test_create_tenant_and_member_reject_weak_password(client):
    """建租户 / 建成员与改密、重置密码同一套密码强度规则（≥8 位且含字母与数字）。"""
    admin = admin_headers(client)
    r = client.post(
        "/api/v1/tenants",
        json={"name": "弱密码团队", "code": "weak-pw", "leader_username": "leader_weakpw", "leader_password": "abcdefgh"},
        headers=admin,
    )
    assert r.status_code == 400 and "字母与数字" in r.json()["detail"]

    t = create_tenant(client, admin, "weak-pw-ok", "leader_weakpw_ok")
    h = login(client, "leader_weakpw_ok", "leader-pass1")
    # 6 位以上但只有字母 → 应用层强度校验 400；过短（<6）由 schema 直接 422
    r = client.post("/api/v1/members", json={"username": "weak_pw_member", "password": "abcdefgh"}, headers=h)
    assert r.status_code == 400 and "字母与数字" in r.json()["detail"]
    r = client.post("/api/v1/members", json={"username": "weak_pw_member2", "password": "short"}, headers=h)
    assert r.status_code == 422
    r = client.post("/api/v1/members", json={"username": "ok_pw_member", "password": "good-pass1"}, headers=h)
    assert r.status_code == 200


# ================================================================ 第二轮打磨（审计报告遗留 7 项）


def test_dynamic_compression_renumbers_generations(client):
    """动态压缩：跳过不活跃节点后，后面的节点顶上并重新编号（L1、L2…连续），而不是保留原代数留空档。"""
    admin = admin_headers(client)
    t = create_tenant(client, admin, "polzip", "leader_polzip")
    h = login(client, "leader_polzip", "leader-pass1")
    a = create_member(client, h, "polzip_a", t["leader_node_id"])["node_id"]
    b = create_member(client, h, "polzip_b", a)["node_id"]
    c = create_member(client, h, "polzip_c", b)["node_id"]
    d = create_member(client, h, "polzip_d", c)["node_id"]
    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": PERIOD,
            "broker": "BrokerZip",
            "master_account": "M-Zip",
            "items": [
                {"investor_account": "ZIP-1", "member_username": "polzip_d", "net_profit": "5000", "performance_fee": "1000"},
                {"investor_account": "ZIP-2", "member_username": "polzip_b", "net_profit": "5000", "performance_fee": "1000"},
            ],
        },
        headers=h,
    )
    assert r.status_code == 200, r.text
    r = client.put(f"/api/v1/tenants/{t['id']}/rules", json={"config": {"active_gate_enabled": False}}, headers=h)
    assert r.status_code == 200, r.text
    s = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h).json()
    assert _d(s["grade_total"]) == _d("880")  # d: 180+150+120+100；b: 180+150

    r = client.put(
        f"/api/v1/tenants/{t['id']}/rules",
        json={"config": {"active_gate_enabled": False, "dynamic_compression": True}},
        headers=h,
    )
    assert r.status_code == 200, r.text
    s = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h).json()
    # d 的链 [c(活跃直推) → b(跳过) → a(活跃直推) → root(跳过)] 压缩后重新编号为 [c=L1 180, a=L2 150]；
    # b 的链 [a → root(跳过)] → [a=L1 180] → 合计 510（若保留原代数，a 会拿 L3 12% → 480）
    assert _d(s["grade_total"]) == _d("510"), s["grade_total"]


def test_concurrent_duplicate_external_ref_returns_duplicate(client, monkeypatch):
    """并发同 external_ref 推送：查重窗口内撞唯一约束时，回滚重查返回 duplicate（幂等），而不是 500。"""
    from sqlalchemy.orm import Session

    admin = admin_headers(client)
    t = create_tenant(client, admin, "poldup", "leader_poldup")
    h = login(client, "leader_poldup", "leader-pass1")
    node = create_member(client, h, "poldup_a")["node_id"]
    r = client.post(
        "/api/v1/accounts",
        json={"member_node_id": node, "broker": "BrokerDup", "account_no": "90001", "master_account": "M-Dup"},
        headers=h,
    )
    assert r.status_code == 200, r.text
    key = client.post(f"/api/v1/tenants/{t['id']}/api-credentials", headers=admin).json()["key"]
    hk = {"X-API-Key": key}
    payload = {
        "period": PERIOD,
        "broker": "BrokerDup",
        "master_account": "M-Dup",
        "external_ref": "mt5:BrokerDup:M-Dup:2026-12",
        "items": [{"investor_account": "90001", "net_profit": "5000", "performance_fee": "1000", "hwm_flag": True}],
    }
    r = client.post("/api/v1/connector/settlements", json=payload, headers=hk)
    assert r.status_code == 200 and r.json()["duplicate"] is False, r.text

    real_scalar = Session.scalar
    state = {"faked": 0}

    def fake_scalar(self, statement, *a, **kw):
        s = str(statement)
        if state["faked"] == 0 and "settlements.external_ref" in s:
            state["faked"] = 1
            return None  # 模拟「查重时还没有」的并发窗口
        return real_scalar(self, statement, *a, **kw)

    monkeypatch.setattr(Session, "scalar", fake_scalar)
    r = client.post("/api/v1/connector/settlements", json=payload, headers=hk)
    assert r.status_code == 200, r.text
    assert r.json()["duplicate"] is True and state["faked"] == 1


def test_concurrent_create_tenant_returns_409(client, monkeypatch):
    """并发创建同名租户：前置查重漏过时由唯一约束兜底，返回 409 而不是 500。"""
    from sqlalchemy.orm import Session

    admin = admin_headers(client)
    create_tenant(client, admin, "polct", "leader_polct")

    real_scalar = Session.scalar
    state = {"n": 0}

    def fake_scalar(self, statement, *a, **kw):
        s = str(statement)
        if state["n"] < 2 and ("tenants.code" in s or "users.username" in s):
            state["n"] += 1
            return None
        return real_scalar(self, statement, *a, **kw)

    monkeypatch.setattr(Session, "scalar", fake_scalar)
    r = client.post(
        "/api/v1/tenants",
        json={"name": "重复团队", "code": "polct", "leader_username": "leader_polct", "leader_password": "good-pass1"},
        headers=admin,
    )
    assert r.status_code == 409, r.text
    assert state["n"] == 2


def test_risk_scan_and_clusters_treat_trc20_case_sensitive(client):
    """TRC20 地址大小写敏感：仅大小写不同的两个 TRC20 地址不是同一地址（不能按 .lower() 误判同源）。"""
    admin = admin_headers(client)
    t = create_tenant(client, admin, "poltrc", "leader_poltrc")
    h = login(client, "leader_poltrc", "leader-pass1")
    a = create_member(client, h, "poltrc_a")["node_id"]
    _bind(client, h, t["leader_node_id"], "T" + "A" * 33, "TRC20")
    _bind(client, h, a, "T" + "a" * 33, "TRC20")

    r = client.post("/api/v1/platform/risk/scan", headers=admin)
    assert r.status_code == 200, r.text
    clusters = client.get("/api/v1/platform/risk/clusters", headers=admin).json()
    shared = [c for c in clusters["clusters"] if c["kind"] == "shared_address"]
    assert shared == [], shared


def test_platform_rules_template_structure_validated(client):
    """平台模板写入前校验结构：非对象/非数字/未知字段/合计超 90% → 400，而不是等到租户校验/计算时 500。"""
    admin = admin_headers(client)
    bad_cases = [
        {"grade_rates": "not-a-dict"},
        {"grade_rates": {"1": "abc"}},
        {"grade_rates": {"99": "0.01"}},
        {"grade_rates": {"1": "0.50", "2": "0.50"}},
        {"unknown_key": 1},
        {"matching_enabled": "yes"},
        {"payout_cap": "1.5"},
        {"tier_rules": {"Silver": "bad"}},
    ]
    for cfg in bad_cases:
        r = client.put("/api/v1/platform/rules", json={"config": cfg}, headers=admin)
        assert r.status_code == 400, (cfg, r.status_code, r.text)

    r = client.put("/api/v1/platform/rules", json={"config": {"matching_rate": "0.08"}}, headers=admin)
    assert r.status_code == 200, r.text


def test_login_failures_dict_is_bounded(monkeypatch):
    """登录失败计数有容量上限：大量随机用户名失败不会让进程内 dict 无限增长。"""
    from app.routers import auth as auth_mod

    auth_mod.reset_login_limits()
    monkeypatch.setattr(auth_mod, "_LOGIN_FAILURES_MAX_KEYS", 50)
    for i in range(200):
        auth_mod._record_failure(f"user{i}|1.2.3.4", 1_000_000.0)
    assert len(auth_mod._login_failures) <= 50
    auth_mod.reset_login_limits()


def test_report_and_cancel_take_per_batch_lock(client, monkeypatch):
    """report_item 与 cancel_batch 取同一把批次级 advisory 锁（串行化「取消 vs 上报」的反向竞态）。"""
    import app.routers.payouts as payouts_mod

    calls = []
    real_lock = payouts_mod.advisory_xact_lock

    def spy(db, scope, *parts):
        calls.append((scope, *parts))
        return real_lock(db, scope, *parts)

    monkeypatch.setattr(payouts_mod, "advisory_xact_lock", spy)

    admin, t, h, a, b = _setup_chain(client, "polck")
    _bind(client, h, t["leader_node_id"], EVM_A, "BEP20")
    _bind(client, h, a, EVM_B, "BEP20")
    batch = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "hot_wallet"}, headers=h).json()
    detail = client.get(f"/api/v1/payouts/batches/{batch['id']}", headers=h).json()
    calls.clear()
    r = client.post(
        f"/api/v1/payouts/batches/{batch['id']}/report",
        json={"item_id": detail["items"][0]["id"], "tx_hash": "0x" + "cd" * 32},
        headers=h,
    )
    assert r.status_code == 200, r.text
    assert ("payout_batch_item", t["id"], batch["id"]) in calls

    # cancel 同样取锁（另起租户，避免同周期草稿批次冲突）
    admin2, t2, h2, a2, b2 = _setup_chain(client, "polck2")
    _bind(client, h2, t2["leader_node_id"], "0x" + "11" * 20, "BEP20")
    batch2 = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "manual"}, headers=h2).json()
    calls.clear()
    r = client.post(f"/api/v1/payouts/batches/{batch2['id']}/cancel", headers=h2)
    assert r.status_code == 200, r.text
    assert ("payout_batch_item", t2["id"], batch2["id"]) in calls
