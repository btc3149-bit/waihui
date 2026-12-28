"""打款三条通道测试：manual 导出、exchange 提币 API（本地假交易所验签）、hot_wallet 本地签名。"""
import hashlib
import hmac
import json
import threading
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from app.config import settings
from app.database import AdminSessionLocal
from app.models import TenantExchangeConfig
from app.payouts.crypto import decrypt_secret

from .conftest import admin_headers, create_member, create_tenant, login

PERIOD = "2026-11"
BEP20_ADDR = "0x1234567890abcdef1234567890ABCDEF12345678"


class _Binance(BaseHTTPRequestHandler):
    captured: dict = {}
    status = 200
    body: dict = {}

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        type(self).captured = {
            "path": self.path,
            "api_key": self.headers.get("X-MBX-APIKEY"),
            "body": self.rfile.read(length).decode() if length else "",
        }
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
    _Binance.captured = {}
    _Binance.status = 200
    _Binance.body = {"id": "ord-123"}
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


def _prepare(client, chain="TRC20", address="TAddrLeaderxxxxxxxxxxxxxxxxxxxxxxxx"):
    """建租户 -> 成员 m1 挂账户 -> 导入业绩费 1000 -> 计算 -> 给团队长根节点绑地址。"""
    admin = admin_headers(client)
    t = create_tenant(client, admin, "team-p", "leader_p")
    h = login(client, "leader_p", "leader-pass")
    create_member(client, h, "m1")
    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": PERIOD,
            "broker": "BrokerA",
            "master_account": "M-A",
            "items": [
                {"investor_account": "A-1", "member_username": "m1", "net_profit": "5000", "performance_fee": "1000"}
            ],
        },
        headers=h,
    )
    assert r.status_code == 200, r.text
    r = client.post("/api/v1/settlements/compute", json={"period": PERIOD}, headers=h)
    assert r.status_code == 200, r.text
    r = client.put(
        f"/api/v1/payouts/address/{t['leader_node_id']}", json={"address": address, "chain": chain}, headers=h
    )
    assert r.status_code == 200, r.text
    return admin, t, h


def test_manual_channel_export_and_confirm(client):
    admin, t, h = _prepare(client)
    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "manual"}, headers=h)
    assert r.status_code == 200, r.text
    batch = r.json()
    assert batch["channel"] == "manual" and Decimal(batch["total_amount"]) == Decimal("10")  # 首笔试付上限

    r = client.get(f"/api/v1/payouts/batches/{batch['id']}/export.csv", headers=h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    csv = r.text
    assert "TAddrLeaderxxxxxxxxxxxxxxxxxxxxxxxx" in csv or "TAddrLeader" in csv
    assert csv.splitlines()[0] == "item_id,member_node_id,chain,address,amount_usdt"

    r = client.post(f"/api/v1/payouts/batches/{batch['id']}/execute", json={"tx_ref": "manual-tx-1"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "executed"

    detail = client.get(f"/api/v1/payouts/batches/{batch['id']}", headers=h).json()
    assert detail["items"][0]["status"] == "paid" and detail["items"][0]["tx_hash"] == "manual-tx-1"

    # 热钱包批次不走 execute、只有草稿可取消等校验不在这里重复
    r = client.post(f"/api/v1/payouts/batches/{batch['id']}/cancel", headers=h)
    assert r.status_code == 400


def test_exchange_channel_signs_and_submits(client, fake_binance):
    admin, t, h = _prepare(client)
    r = client.post(
        "/api/v1/payouts/batches",
        json={"period": PERIOD, "channel": "exchange"},
        headers=h,
    )
    assert r.status_code == 400  # 未配置交易所凭证

    r = client.put(
        "/api/v1/payouts/exchange-config",
        json={"exchange": "binance", "api_key": "test-key-12345678", "api_secret": "test-secret-12345678", "network": "TRC20"},
        headers=h,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["api_key_masked"] == "test…5678"
    assert "api_secret" not in body and "test-secret" not in json.dumps(body)

    # 库里存的是密文
    db = AdminSessionLocal()
    cfg = db.query(TenantExchangeConfig).first()
    assert "test-key-12345678" not in cfg.api_key_enc and "test-secret" not in cfg.api_secret_enc
    assert decrypt_secret(cfg.api_key_enc) == "test-key-12345678"
    db.close()

    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "exchange"}, headers=h)
    assert r.status_code == 200, r.text
    batch = r.json()
    r = client.post(f"/api/v1/payouts/batches/{batch['id']}/execute", json={}, headers=h)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "executed" and out["results"][0]["ok"] is True
    assert out["results"][0]["order_id"] == "ord-123"

    detail = client.get(f"/api/v1/payouts/batches/{batch['id']}", headers=h).json()
    item = detail["items"][0]
    assert item["status"] == "paid" and item["external_id"] == "ord-123"

    # 验签：路径、请求头、参数、HMAC
    cap = fake_binance.captured
    parsed = urlparse(cap["path"])
    assert parsed.path == "/sapi/v1/capital/withdraw/apply"
    assert cap["api_key"] == "test-key-12345678"
    qs = parse_qs(parsed.query)
    assert qs["coin"] == ["USDT"] and qs["network"] == ["TRX"] and qs["amount"] == ["10"]
    assert qs["address"] == ["TAddrLeaderxxxxxxxxxxxxxxxxxxxxxxxx"]
    assert qs["clientOrderId"] == [f"fx-{batch['id']}-{item['id']}"]
    sig = qs["signature"][0]
    query = parsed.query.rsplit("&signature=", 1)[0]
    expect = hmac.new(b"test-secret-12345678", query.encode(), hashlib.sha256).hexdigest()
    assert sig == expect


def test_exchange_failure_marks_item_and_allows_retry(client, fake_binance):
    admin, t, h = _prepare(client)
    client.put(
        "/api/v1/payouts/exchange-config",
        json={"exchange": "binance", "api_key": "test-key-12345678", "api_secret": "test-secret-12345678"},
        headers=h,
    )
    batch = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "exchange"}, headers=h).json()

    fake_binance.status = 400
    fake_binance.body = {"code": -2010, "msg": "insufficient balance"}
    r = client.post(f"/api/v1/payouts/batches/{batch['id']}/execute", json={}, headers=h)
    assert r.status_code == 200
    assert r.json()["status"] == "draft" and r.json()["results"][0]["ok"] is False
    detail = client.get(f"/api/v1/payouts/batches/{batch['id']}", headers=h).json()
    assert detail["items"][0]["status"] == "failed" and "insufficient balance" in detail["items"][0]["error"]

    # 恢复后重试：只处理 pending/failed
    fake_binance.status = 200
    fake_binance.body = {"id": "ord-retry"}
    r = client.post(f"/api/v1/payouts/batches/{batch['id']}/execute", json={}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "executed"
    detail = client.get(f"/api/v1/payouts/batches/{batch['id']}", headers=h).json()
    assert detail["items"][0]["status"] == "paid" and detail["items"][0]["external_id"] == "ord-retry"


def test_hot_wallet_channel_intents_report_and_guards(client):
    admin, t, h = _prepare(client, chain="BEP20", address=BEP20_ADDR)
    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "hot_wallet"}, headers=h)
    assert r.status_code == 200, r.text
    batch = r.json()
    assert batch["channel"] == "hot_wallet"

    # 热钱包批次不能直接 execute
    r = client.post(f"/api/v1/payouts/batches/{batch['id']}/execute", json={}, headers=h)
    assert r.status_code == 400 and "wallet_signer" in r.json()["detail"]

    # 未签名转账单
    r = client.get(f"/api/v1/payouts/batches/{batch['id']}/intents", headers=h)
    assert r.status_code == 200, r.text
    intents = r.json()
    it = intents["items"][0]
    assert it["chain"] == "BEP20" and it["chain_id"] == 56
    assert it["token"] == "0x55d398326f99059fF775485246999027B3197955" and it["decimals"] == 18
    assert it["to"] == BEP20_ADDR
    assert it["amount_units"] == str(10 * 10**18)  # 首笔试付 10 USDT

    # 非法哈希被拒
    r = client.post(
        f"/api/v1/payouts/batches/{batch['id']}/report",
        json={"item_id": it["item_id"], "tx_hash": "not-a-hash"},
        headers=h,
    )
    assert r.status_code == 400

    good_hash = "0x" + "ab" * 32
    r = client.post(
        f"/api/v1/payouts/batches/{batch['id']}/report",
        json={"item_id": it["item_id"], "tx_hash": good_hash},
        headers=h,
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "paid" and r.json()["batch_status"] == "executed"

    # 重复上报幂等
    r = client.post(
        f"/api/v1/payouts/batches/{batch['id']}/report",
        json={"item_id": it["item_id"], "tx_hash": good_hash},
        headers=h,
    )
    assert r.status_code == 200 and r.json().get("duplicate") is True

    detail = client.get(f"/api/v1/payouts/batches/{batch['id']}", headers=h).json()
    assert detail["items"][0]["status"] == "paid" and detail["items"][0]["tx_hash"] == good_hash
    assert detail["status"] == "executed"


def test_hot_wallet_rejects_trc20_address(client):
    admin, t, h = _prepare(client)  # TRC20
    r = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "hot_wallet"}, headers=h)
    assert r.status_code == 400
    assert "TRC20" in r.json()["detail"]


def test_intents_and_report_reject_non_hot_wallet_batch(client):
    admin, t, h = _prepare(client)
    batch = client.post("/api/v1/payouts/batches", json={"period": PERIOD, "channel": "manual"}, headers=h).json()
    assert client.get(f"/api/v1/payouts/batches/{batch['id']}/intents", headers=h).status_code == 400
    r = client.post(
        f"/api/v1/payouts/batches/{batch['id']}/report",
        json={"item_id": 1, "tx_hash": "0x" + "ab" * 32},
        headers=h,
    )
    assert r.status_code == 400


def test_evm_chains_override_for_testnet():
    from app.payouts.chains import load_evm_chains

    c = load_evm_chains('{"BEP20": {"chain_id": 97, "usdt": "0x000000000000000000000000000000000000dEaD"}}')
    assert c["BEP20"] == {"chain_id": 97, "usdt": "0x000000000000000000000000000000000000dEaD", "decimals": 18}
    assert c["ERC20"]["chain_id"] == 1  # 未覆盖的链保持主网默认
    assert load_evm_chains("")["BEP20"]["chain_id"] == 56
    for bad in ('not-json', "[]", '{"TRC20": {"chain_id": 1}}', '{"BEP20": {"chain_id": "97"}}', '{"BEP20": {"usdt": "abc"}}'):
        with pytest.raises(ValueError):
            load_evm_chains(bad)
