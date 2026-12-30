"""CAPA-3 审计缺陷回归测试：F1–F5（打款防重 / 结转幂等 / RLS 平台模板 / 重算冲突）。"""
import json
import threading
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.config import settings
from app.database import AdminSessionLocal
from app.models import CarryForward, PayoutBatch, PayoutItem, PeriodStatement

from .conftest import admin_headers, create_member, create_tenant, login

PERIOD = "2026-12"
ADDR_A = "0x" + "11" * 20
ADDR_B = "0x" + "22" * 20


def _d(x) -> Decimal:
    return Decimal(x)


class _Binance(BaseHTTPRequestHandler):
    status = 200
    body: dict = {}

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        if length:
            self.rfile.read(length)
        payload = json.dumps(type(self).body).encode()
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *a):
        pass


@pytest.fixture
def fake_binance(monkeypatch):
    _Binance.status = 200
    _Binance.body = {"id": "ord-ok"}
    srv = HTTPServer(("127.0.0.1", 0), _Binance)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    monkeypatch.setattr(settings, "exchange_base_url", url)
    try:
        yield _Binance
    finally:
        srv.shutdown()
        srv.server_close()


def _chain(client, code):
    """租户 leader(root) -> a -> b，关闭活跃门控使 L1/L2 都发：fee 1000 on b => a=180, root=168。"""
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


def _import_and_compute(client, h, period, username, fee="1000", adjustments=None):
    body = {
        "period": period,
        "broker": "BrokerF",
        "master_account": "M-F",
        "items": [
            {
                "investor_account": f"ACC-{username}",
                "member_username": username,
                "net_profit": "5000",
                "performance_fee": fee,
            }
        ],
    }
    if adjustments:
        body["adjustments"] = adjustments
    r = client.post("/api/v1/settlements/import", json=body, headers=h)
    assert r.status_code == 200, r.text
    r = client.post("/api/v1/settlements/compute", json={"period": period}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- F1


def test_cancel_rejects_partially_paid_batch(client):
    admin, t, h, a, b, username = _chain(client, "f1")
    _import_and_compute(client, h, PERIOD, username)

    addr = {t["leader_node_id"]: ADDR_A, a: ADDR_B}
    for node_id, address in addr.items():
        r = client.put(f"/api/v1/payouts/address/{node_id}", json={"address": address, "chain": "BEP20"}, headers=h)
        assert r.status_code == 200, r.text

    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "hot_wallet"}, headers=h)
    assert r.status_code == 200, r.text
    batch = r.json()
    detail = client.get(f"/api/v1/payouts/batches/{batch['id']}", headers=h).json()
    assert len(detail["items"]) == 2

    # 逐笔上报第一笔成功：批次仍为 draft，但已有一条 paid
    first = detail["items"][0]
    r = client.post(
        f"/api/v1/payouts/batches/{batch['id']}/report",
        json={"item_id": first["id"], "tx_hash": "0x" + "ab" * 32},
        headers=h,
    )
    assert r.status_code == 200 and r.json()["status"] == "paid"

    # 取消必须被拒绝，已付明细保持 paid
    r = client.post(f"/api/v1/payouts/batches/{batch['id']}/cancel", headers=h)
    assert r.status_code == 400, r.text
    detail = client.get(f"/api/v1/payouts/batches/{batch['id']}", headers=h).json()
    assert detail["status"] == "draft"
    assert any(it["status"] == "paid" for it in detail["items"])

    # 不能边重算边保留已付打款明细（F5 覆盖已付 PayoutItem）
    r = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h)
    assert r.status_code == 400 and "已打款" in r.json()["detail"]

    # 未结束草稿批次期间不能新建批次
    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "hot_wallet"}, headers=h)
    assert r.status_code == 400

    # 完成第二笔后批次执行完毕，重新生成余款批次不含已付部分
    second = next(it for it in detail["items"] if it["status"] != "paid")
    r = client.post(
        f"/api/v1/payouts/batches/{batch['id']}/report",
        json={"item_id": second["id"], "tx_hash": "0x" + "cd" * 32},
        headers=h,
    )
    assert r.status_code == 200 and r.json()["batch_status"] == "executed"
    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "hot_wallet"}, headers=h)
    assert r.status_code == 200, r.text
    # 168 - 10 + 180 - 10 = 328
    assert _d(r.json()["total_amount"]) == _d("328")


# ---------------------------------------------------------------- F2


def test_failed_item_holds_quota_and_blocks_duplicate_batch(client, fake_binance):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "f2", "leader_f2")
    h = login(client, "leader_f2", "leader-pass1")
    create_member(client, h, "f2_m1")
    _import_and_compute(client, h, PERIOD, "f2_m1")  # root L1 18% = 180

    r = client.put(f"/api/v1/payouts/address/{t['leader_node_id']}", json={"address": "T4tPbWL1qAxDFGpoPQ6yurpMFEko3U41KA", "chain": "TRC20"}, headers=h)
    assert r.status_code == 200, r.text
    r = client.put(
        "/api/v1/payouts/exchange-config",
        json={"exchange": "binance", "api_key": "test-key-12345678", "api_secret": "test-secret-12345678"},
        headers=h,
    )
    assert r.status_code == 200, r.text

    batch = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "exchange"}, headers=h).json()
    assert _d(batch["total_amount"]) == _d("10")

    fake_binance.status = 400
    fake_binance.body = {"code": -2010, "msg": "insufficient balance"}
    r = client.post(f"/api/v1/payouts/batches/{batch['id']}/execute", json={}, headers=h)
    assert r.status_code == 200 and r.json()["results"][0]["ok"] is False

    # 失败明细仍占用额度，且旧批次未终止：不能新建批次再拿一遍额度
    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "exchange"}, headers=h)
    assert r.status_code == 400

    # 旧批次仍可在原批次内重试成功
    fake_binance.status = 200
    fake_binance.body = {"id": "ord-retry"}
    r = client.post(f"/api/v1/payouts/batches/{batch['id']}/execute", json={}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "executed"

    # 余款 = 180 - 10
    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "exchange"}, headers=h)
    assert r.status_code == 200, r.text
    assert _d(r.json()["total_amount"]) == _d("170")
    r = client.post(f"/api/v1/payouts/batches/{r.json()['id']}/execute", json={}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "executed"

    # 已全部付清，不能再生成第三批
    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "exchange"}, headers=h)
    assert r.status_code == 400


def test_cancelled_failed_batch_releases_quota_and_cannot_retry(client, fake_binance):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "f2b", "leader_f2b")
    h = login(client, "leader_f2b", "leader-pass1")
    create_member(client, h, "f2b_m1")
    _import_and_compute(client, h, PERIOD, "f2b_m1")
    client.put(f"/api/v1/payouts/address/{t['leader_node_id']}", json={"address": "T95CvojQN7X6ePHzcw9xvZH8n7BtY3Dakj", "chain": "TRC20"}, headers=h)
    client.put(
        "/api/v1/payouts/exchange-config",
        json={"exchange": "binance", "api_key": "test-key-12345678", "api_secret": "test-secret-12345678"},
        headers=h,
    )
    batch = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "exchange"}, headers=h).json()
    fake_binance.status = 400
    fake_binance.body = {"code": -2010, "msg": "fail"}
    client.post(f"/api/v1/payouts/batches/{batch['id']}/execute", json={}, headers=h)

    # 无 paid 的草稿批次可取消，明细作废
    r = client.post(f"/api/v1/payouts/batches/{batch['id']}/cancel", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    # 已取消的旧批次不能再重试
    r = client.post(f"/api/v1/payouts/batches/{batch['id']}/execute", json={}, headers=h)
    assert r.status_code == 400

    # 新批次重新拿到额度并支付成功
    fake_binance.status = 200
    fake_binance.body = {"id": "ord-new"}
    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "exchange"}, headers=h)
    assert r.status_code == 200 and _d(r.json()["total_amount"]) == _d("10")
    r = client.post(f"/api/v1/payouts/batches/{r.json()['id']}/execute", json={}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "executed"

    db = AdminSessionLocal()
    try:
        items = db.query(PayoutItem).all()
        assert sum(1 for it in items if it.status == "paid") == 1
    finally:
        db.close()


# ---------------------------------------------------------------- F3


def test_recompute_with_negative_adjustment_is_idempotent(client):
    admin, t, h, a, b, username = _chain(client, "f3")
    # a 应得 180，负调整 -200 → payable 0，结转债务 20
    _import_and_compute(
        client,
        h,
        PERIOD,
        username,
        adjustments=[{"member_username": "f3_a", "type": "withdrawal_reversal", "amount": "-200"}],
    )

    def stmt(user):
        rows = client.get(f"/api/v1/ledger/statements?period={PERIOD}", headers=h).json()
        return next(x for x in rows if x["username"] == user)

    assert _d(stmt("f3_a")["payable"]) == _d("0")
    assert _d(stmt("f3_a")["debt_balance"]) == _d("20")

    # 连续重算同一周期：债务与应付必须保持不变
    for _ in range(2):
        r = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h)
        assert r.status_code == 200, r.text
        assert _d(stmt("f3_a")["debt_balance"]) == _d("20")
        assert _d(stmt("f3_a")["payable"]) == _d("0")

    db = AdminSessionLocal()
    try:
        cf = db.query(CarryForward).filter_by(tenant_id=t["id"], member_node_id=a).one()
        assert _d(cf.debt) == _d("20")
    finally:
        db.close()

    # 下一周期正常冲抵 20，再重算上一周期仍幂等且后续周期保持一致
    _import_and_compute(client, h, "2027-01", username)
    rows = client.get("/api/v1/ledger/statements?period=2027-01", headers=h).json()
    cur = next(x for x in rows if x["username"] == "f3_a")
    assert _d(cur["offset_total"]) == _d("20") and _d(cur["payable"]) == _d("160") and _d(cur["debt_balance"]) == _d("0")

    r = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h)
    assert r.status_code == 200, r.text
    assert _d(stmt("f3_a")["debt_balance"]) == _d("20")
    rows = client.get("/api/v1/ledger/statements?period=2027-01", headers=h).json()
    cur = next(x for x in rows if x["username"] == "f3_a")
    assert _d(cur["offset_total"]) == _d("20") and _d(cur["payable"]) == _d("160")
    db = AdminSessionLocal()
    try:
        cf = db.query(CarryForward).filter_by(tenant_id=t["id"], member_node_id=a).one()
        assert _d(cf.debt) == _d("0")
    finally:
        db.close()


# ---------------------------------------------------------------- F4


def test_platform_rule_template_applies_to_tenant_compute(client):
    admin = admin_headers(client)
    t = create_tenant(client, admin, "f4", "leader_f4")
    h = login(client, "leader_f4", "leader-pass1")
    create_member(client, h, "f4_m1")

    # 超管把平台默认模板 L1 改成 15%（区别于代码内 DEFAULT_CONFIG 的 18%）
    r = client.put("/api/v1/platform/rules", json={"config": {"grade_rates": {"1": "0.15"}}}, headers=admin)
    assert r.status_code == 200, r.text

    s = _import_and_compute(client, h, PERIOD, "f4_m1")
    assert _d(s["grade_total"]) == _d("150")  # 1000 × 15%，而非代码内默认 180


# ---------------------------------------------------------------- F5


def test_recompute_blocked_by_open_payout_batch(client):
    admin, t, h, a, b, username = _chain(client, "f5")
    _import_and_compute(client, h, PERIOD, username)
    client.put(f"/api/v1/payouts/address/{t['leader_node_id']}", json={"address": "TE89FEzw3v6qBNcByUCo5GcuTrc73UWH3J", "chain": "TRC20"}, headers=h)
    client.put(f"/api/v1/payouts/address/{a}", json={"address": "TBK6aXPUisfiaM5WC1Pn675gzj3CYufzL1", "chain": "TRC20"}, headers=h)

    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "manual"}, headers=h)
    assert r.status_code == 200, r.text
    batch = r.json()

    # 存在草稿批次时重算被拒（400），且结单/批次不被破坏
    r = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h)
    assert r.status_code == 400 and "批次" in r.json()["detail"]

    db = AdminSessionLocal()
    try:
        stmts = db.query(PeriodStatement).filter_by(tenant_id=t["id"], period=PERIOD).all()
        assert len(stmts) == 2
        items = db.query(PayoutItem).filter_by(batch_id=batch["id"]).all()
        assert len(items) == 2 and all(it.statement_id in {s.id for s in stmts} for it in items)
        pb = db.get(PayoutBatch, batch["id"])
        assert pb.status == "draft"
    finally:
        db.close()

    # 取消草稿批次后可以重算（旧明细已作废，不再引用旧结单）
    r = client.post(f"/api/v1/payouts/batches/{batch['id']}/cancel", headers=h)
    assert r.status_code == 200
    r = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h)
    assert r.status_code == 200, r.text
