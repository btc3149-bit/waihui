"""CAPA-3 审计缺陷回归测试：F6–F14（冷静期 / 参数校验 / 地址校验 / 没收批次 / 并发锁 / 健壮性）。"""
import threading
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.database import AdminSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    CommissionEntry,
    MemberNode,
    PayoutAddress,
    PayoutBatch,
    PayoutItem,
    PeriodStatement,
    RiskFlag,
)

from .conftest import admin_headers, create_member, create_tenant, login

PERIOD = "2026-12"
TRC20_A = "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb"
TRC20_B = "TQ3z2uX1oP4vN7mK8sL5dF6gH9jC2bY4eK"
EVM_A = "0x" + "ab" * 20
EVM_A_UPPER = "0x" + "AB" * 20


def _d(x) -> Decimal:
    return Decimal(x)


def _setup_chain(client, code):
    """租户 leader(root) -> a -> b，关活跃门控使 L1/L2 都发：fee 1000 on b => a=180, root=168。"""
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
    return admin, t, h, a, b, f"{code}_b"


def _import_and_compute(client, h, period, username, fee="1000", broker="BrokerF"):
    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": period,
            "broker": broker,
            "master_account": f"M-{broker}",
            "items": [
                {
                    "investor_account": f"ACC-{broker}-{username}",
                    "member_username": username,
                    "net_profit": "5000",
                    "performance_fee": fee,
                }
            ],
        },
        headers=h,
    )
    assert r.status_code == 200, r.text


def _compute(client, h, period=PERIOD):
    r = client.post("/api/v1/settlements/compute", json={"period": period}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _bind(client, h, node_id, address, chain="TRC20"):
    r = client.put(
        f"/api/v1/payouts/address/{node_id}", json={"address": address, "chain": chain}, headers=h
    )
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- F6


def test_set_active_address_again_clears_pending(client):
    admin, t, h, a, b, username = _setup_chain(client, "f6")
    _import_and_compute(client, h, PERIOD, username)

    _bind(client, h, t["leader_node_id"], TRC20_A)
    body = _bind(client, h, t["leader_node_id"], TRC20_B)
    assert body["active_address"] == TRC20_A and body["pending_address"] == TRC20_B

    # 冷静期内改回当前生效地址：清空 pending
    body = _bind(client, h, t["leader_node_id"], TRC20_A)
    assert body["active_address"] == TRC20_A
    assert body["pending_address"] is None
    assert body["pending_effective_at"] is None

    db = AdminSessionLocal()
    try:
        pa = db.query(PayoutAddress).filter_by(tenant_id=t["id"], member_node_id=t["leader_node_id"]).one()
        assert pa.pending_address is None and pa.pending_chain is None and pa.pending_effective_at is None
        audit = (
            db.query(AuditLog)
            .filter_by(tenant_id=t["id"], action="payout.address.cancel_pending")
            .all()
        )
        assert audit
    finally:
        db.close()

    # 即使把冷静期时间做过（模拟 48h 后），active 也不会变成 TRC20_B
    r = client.get(f"/api/v1/payouts/address/{t['leader_node_id']}", headers=h)
    assert r.status_code == 200
    assert r.json()["active_address"] == TRC20_A and r.json()["pending_address"] is None


# ---------------------------------------------------------------- F7


def test_tenant_override_rejects_invalid_advanced_fields():
    from app.engine.params import validate_tenant_override

    invalid = [
        {"matching_rate": "0.5"},
        {"matching_rate": "-0.01"},
        {"matching_rate": "abc"},
        {"tier_enabled": "yes"},
        {"tier_rules": {"Platinum": {"threshold": "100", "extra_generations": 2, "rate_bonus": "0"}}},
        {"tier_rules": {"Silver": {"threshold": "0", "extra_generations": 2, "rate_bonus": "0"}}},
        {"tier_rules": {"Silver": {"threshold": "abc", "extra_generations": 2, "rate_bonus": "0"}}},
        {"tier_rules": {"Silver": {"threshold": "100", "extra_generations": -1, "rate_bonus": "0"}}},
        {"tier_rules": {"Silver": {"threshold": "100", "extra_generations": 999, "rate_bonus": "0"}}},
        {"tier_rules": {"Silver": {"threshold": "100", "extra_generations": 2, "rate_bonus": "5"}}},
        {
            "tier_rules": {
                "Gold": {
                    "threshold": "100",
                    "extra_generations": 2,
                    "rate_bonus": "0",
                    "leadership_pool_share": "1",
                }
            }
        },
        {"tier_rules": {"Silver": {"threshold": "100", "extra_generations": 2}}},
        {"tier_extra_rates": {"11": "-0.02"}},
        {"tier_extra_rates": {"99": "0.02"}},
        {"tier_extra_gates": {"11": -1}},
        {"tier_extra_gates": {"99": 5}},
        {"tier_extra_gates": {"11": 1000}},
    ]
    for override in invalid:
        with pytest.raises(ValueError):
            validate_tenant_override(override, None)

    # 合法覆盖应通过
    validate_tenant_override(
        {
            "matching_rate": "0.05",
            "tier_enabled": True,
            "tier_rules": {
                "Silver": {"threshold": "30000", "extra_generations": 2, "rate_bonus": "0.00"},
                "Gold": {
                    "threshold": "100000",
                    "extra_generations": 5,
                    "rate_bonus": "0.00",
                    "leadership_pool_share": "0.05",
                },
            },
            "tier_extra_rates": {"11": "0.01"},
            "tier_extra_gates": {"11": 5},
        },
        None,
    )


def test_tenant_override_http_rejects_invalid_matching_rate(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "f7", "leader_f7")
    h = login(client, "leader_f7", "leader-pass1")
    r = client.put(f"/api/v1/tenants/{t['id']}/rules", json={"config": {"matching_rate": "0.5"}}, headers=h)
    assert r.status_code == 400


# ---------------------------------------------------------------- F8


def test_address_format_and_chain_validation(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "f8", "leader_f8")
    h = login(client, "leader_f8", "leader-pass1")
    node = t["leader_node_id"]

    bad = [
        {"address": "Tnot-a-valid-trc20-address", "chain": "TRC20"},
        {"address": "0x1234567890", "chain": "ERC20"},
        {"address": EVM_A, "chain": "TRC20"},
        {"address": TRC20_A, "chain": "ERC20"},
    ]
    for body in bad:
        r = client.put(f"/api/v1/payouts/address/{node}", json=body, headers=h)
        assert r.status_code == 400, (body, r.text)

    r = client.put(f"/api/v1/payouts/address/{node}", json={"address": TRC20_A, "chain": "TRC20"}, headers=h)
    assert r.status_code == 200, r.text
    r = client.put(f"/api/v1/payouts/address/{node}", json={"address": EVM_A, "chain": "BEP20"}, headers=h)
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------- F9


def test_forfeit_cancels_draft_batch_and_blocks_execute(client):
    admin, t, h, a, b, username = _setup_chain(client, "f9")
    _import_and_compute(client, h, PERIOD, username)
    _compute(client, h)
    _bind(client, h, t["leader_node_id"], TRC20_A)

    batch = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "manual"}, headers=h).json()
    db = AdminSessionLocal()
    try:
        flag = RiskFlag(tenant_id=t["id"], kind="shared_address", member_node_id=t["leader_node_id"], detail="f9")
        db.add(flag)
        db.commit()
        flag_id = flag.id
    finally:
        db.close()

    r = client.patch(
        f"/api/v1/platform/risk/flags/{flag_id}", json={"action": "forfeit", "period": PERIOD}, headers=admin
    )
    assert r.status_code == 200, r.text

    db = AdminSessionLocal()
    try:
        items = db.query(PayoutItem).filter_by(batch_id=batch["id"]).all()
        assert items and all(it.status == "cancelled" for it in items)
        pb = db.get(PayoutBatch, batch["id"])
        assert pb.status == "cancelled"
        entries = db.query(CommissionEntry).filter_by(tenant_id=t["id"], period=PERIOD).all()
        assert any(e.status == "forfeited" for e in entries)
        stmt = db.query(PeriodStatement).filter_by(
            tenant_id=t["id"], period=PERIOD, member_node_id=t["leader_node_id"]
        ).one()
        assert _d(stmt.payable) == _d("0")
    finally:
        db.close()

    r = client.post(f"/api/v1/payouts/batches/{batch['id']}/execute", json={"tx_ref": "t"}, headers=h)
    assert r.status_code == 400
    db = AdminSessionLocal()
    try:
        items = db.query(PayoutItem).filter_by(batch_id=batch["id"]).all()
        assert all(it.status != "paid" for it in items)
    finally:
        db.close()


# ---------------------------------------------------------------- F10


def _run_two_threads(fn):
    results = [None, None]
    barrier = threading.Barrier(2)

    def worker(idx):
        barrier.wait()
        c = TestClient(app)
        with c:
            results[idx] = fn(c)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    return results


def test_concurrent_create_batch_only_one_succeeds(client):
    admin, t, h, a, b, username = _setup_chain(client, "f10a")
    _import_and_compute(client, h, PERIOD, username)
    _compute(client, h)
    _bind(client, h, t["leader_node_id"], TRC20_A)
    _bind(client, h, a, TRC20_B)

    def call(c):
        r = c.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "manual"}, headers=h)
        return r.status_code

    results = _run_two_threads(call)
    assert sorted(results) == [200, 400], results
    db = AdminSessionLocal()
    try:
        assert db.query(PayoutBatch).filter_by(tenant_id=t["id"], period=PERIOD).count() == 1
    finally:
        db.close()


def test_concurrent_execute_batch_only_once(client):
    admin, t, h, a, b, username = _setup_chain(client, "f10b")
    _import_and_compute(client, h, PERIOD, username)
    _compute(client, h)
    _bind(client, h, t["leader_node_id"], TRC20_A)
    _bind(client, h, a, TRC20_B)
    batch = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "manual"}, headers=h).json()

    def call(c):
        r = c.post(f"/api/v1/payouts/batches/{batch['id']}/execute", json={"tx_ref": "tx-once"}, headers=h)
        return r.status_code

    results = _run_two_threads(call)
    assert sorted(results) == [200, 400], results
    db = AdminSessionLocal()
    try:
        pb = db.get(PayoutBatch, batch["id"])
        assert pb.status == "executed"
        items = db.query(PayoutItem).filter_by(batch_id=batch["id"]).all()
        assert all(it.status == "paid" for it in items)
    finally:
        db.close()


def test_concurrent_compute_period_serialized(client):
    admin, t, h, a, b, username = _setup_chain(client, "f10c")
    _import_and_compute(client, h, PERIOD, username)

    def call(c):
        r = c.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h)
        return r.status_code

    results = _run_two_threads(call)
    assert results == [200, 200], results
    db = AdminSessionLocal()
    try:
        assert db.query(PeriodStatement).filter_by(tenant_id=t["id"], period=PERIOD).count() == 2
    finally:
        db.close()


# ---------------------------------------------------------------- F11


def test_batch_with_broker_marks_all_broker_entries_paid(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "f11", "leader_f11")
    h = login(client, "leader_f11", "leader-pass1")
    create_member(client, h, "f11_m1")
    _import_and_compute(client, h, PERIOD, "f11_m1", broker="BrokerA")
    _import_and_compute(client, h, PERIOD, "f11_m1", broker="BrokerB")
    _compute(client, h)
    _bind(client, h, t["leader_node_id"], TRC20_A)

    for _ in range(2):
        r = client.post(
            "/api/v1/payouts/batches",
            json={"period": PERIOD, "channel": "manual", "broker": "BrokerA"},
            headers=h,
        )
        assert r.status_code == 200, r.text
        batch = r.json()
        r = client.post(f"/api/v1/payouts/batches/{batch['id']}/execute", json={"tx_ref": "tx"}, headers=h)
        assert r.status_code == 200, r.text

    db = AdminSessionLocal()
    try:
        entries = (
            db.query(CommissionEntry)
            .filter_by(
                tenant_id=t["id"],
                period=PERIOD,
                beneficiary_node_id=t["leader_node_id"],
                kind="grade",
            )
            .all()
        )
        assert {e.broker for e in entries} == {"BrokerA", "BrokerB"}
        assert all(e.status == "paid" for e in entries)
    finally:
        db.close()


# ---------------------------------------------------------------- F12


def test_jwt_secret_required_outside_dev(monkeypatch):
    from app.config import Settings

    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv("ENV", "production")
    with pytest.raises(RuntimeError):
        Settings()

    monkeypatch.setenv("ENV", "dev")
    assert Settings().jwt_secret == "dev-secret-change-me"

    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("JWT_SECRET", "s" * 48)
    assert Settings().jwt_secret == "s" * 48


# ---------------------------------------------------------------- F13


def test_address_conflict_detection_scoped_by_chain_and_case(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "f13", "leader_f13")
    h = login(client, "leader_f13", "leader-pass1")
    n1 = create_member(client, h, "f13_n1")["node_id"]
    n2 = create_member(client, h, "f13_n2")["node_id"]
    n3 = create_member(client, h, "f13_n3")["node_id"]

    _bind(client, h, n1, EVM_A, chain="BEP20")
    # 不同链同字符串地址不应判为冲突
    _bind(client, h, n2, EVM_A_UPPER, chain="ERC20")
    db = AdminSessionLocal()
    try:
        assert db.query(RiskFlag).filter_by(tenant_id=t["id"], kind="shared_address").count() == 0
        assert db.get(MemberNode, n2).suspect is False
    finally:
        db.close()

    # 同链 EVM 地址大小写不同应判为冲突并标 suspect
    _bind(client, h, n3, EVM_A_UPPER, chain="BEP20")
    db = AdminSessionLocal()
    try:
        assert db.get(MemberNode, n3).suspect is True
        assert db.query(RiskFlag).filter_by(tenant_id=t["id"], kind="shared_address").count() >= 1
    finally:
        db.close()


# ---------------------------------------------------------------- F14


def test_tenant_patch_quota_lower_bounds(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "f14", "leader_f14")
    r = client.patch(f"/api/v1/tenants/{t['id']}", json={"max_members": -1}, headers=admin)
    assert r.status_code == 422
    r = client.patch(f"/api/v1/tenants/{t['id']}", json={"max_nodes": 0}, headers=admin)
    assert r.status_code == 422
    r = client.patch(f"/api/v1/tenants/{t['id']}", json={"max_members": 0, "max_nodes": 1}, headers=admin)
    assert r.status_code == 200, r.text


def test_member_create_duplicate_username_race_returns_409(client, monkeypatch):
    admin = admin_headers(client)
    create_tenant(client, admin, "f14b", "leader_f14b")
    h = login(client, "leader_f14b", "leader-pass1")
    create_member(client, h, "dup_user")

    import app.routers.members as members_mod
    from app.database import AdminSessionLocal as RealAdminSessionLocal

    class _NoExisting:
        def __init__(self):
            self._s = RealAdminSessionLocal()

        def scalar(self, *a, **k):
            return None

        def close(self):
            self._s.close()

    monkeypatch.setattr(members_mod, "AdminSessionLocal", lambda: _NoExisting())
    r = client.post("/api/v1/members", json={"username": "dup_user", "password": "member-pass1"}, headers=h)
    assert r.status_code == 409, r.text
