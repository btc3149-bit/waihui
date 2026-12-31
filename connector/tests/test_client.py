"""推送客户端测试：用本机临时 HTTP 服务验证请求头、路径、请求体和错误处理。"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from mt5_connector.client import PushError, fetch_config, push_settlement, whoami


class _Handler(BaseHTTPRequestHandler):
    captured: dict = {}
    status = 200
    body: dict = {}

    def _reply(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        type(self).captured = {
            "method": self.command,
            "path": self.path,
            "headers": {k.lower(): v for k, v in self.headers.items()},
            "body": self.rfile.read(length) if length else b"",
        }
        payload = json.dumps(type(self).body).encode("utf-8")
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = _reply
    do_POST = _reply

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    _Handler.captured = {}
    _Handler.status = 200
    _Handler.body = {}
    srv = HTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()


def test_push_sets_api_key_and_body(server):
    _Handler.body = {"settlement_id": 7, "items": 1, "duplicate": False}
    out = push_settlement(
        server,
        "fx_test",
        {"period": "2026-11", "broker": "Exness", "external_ref": "r", "items": [{"investor_account": "70001"}]},
    )
    assert out == {"settlement_id": 7, "items": 1, "duplicate": False}
    c = _Handler.captured
    assert c["method"] == "POST"
    assert c["path"] == "/api/v1/connector/settlements"
    assert c["headers"].get("x-api-key") == "fx_test"
    body = json.loads(c["body"])
    assert body["period"] == "2026-11" and body["items"][0]["investor_account"] == "70001"


def test_push_raises_on_http_error(server):
    _Handler.status = 401
    _Handler.body = {"detail": "API 凭证无效或已吊销"}
    with pytest.raises(PushError) as ei:
        push_settlement(server, "bad-key", {})
    assert "401" in str(ei.value)


def test_whoami(server):
    _Handler.body = {"tenant_code": "team-c"}
    assert whoami(server, "fx_test") == {"tenant_code": "team-c"}
    assert _Handler.captured["path"] == "/api/v1/connector/whoami"


def test_connection_error_raises_push_error():
    with pytest.raises(PushError):
        push_settlement("http://127.0.0.1:1", "fx", {}, timeout=1)


def test_fetch_config(server):
    _Handler.body = {"instance_id": 1, "broker": "EC Markets", "master_account": "M-100", "fee_rate": "0.2000"}
    out = fetch_config(server, "fx_test")
    assert out["broker"] == "EC Markets" and out["master_account"] == "M-100"
    assert _Handler.captured["method"] == "GET"
    assert _Handler.captured["path"] == "/api/v1/connector/config"
    assert _Handler.captured["headers"]["x-api-key"] == "fx_test"


def test_fetch_config_http_error_raises(server):
    _Handler.status = 404
    _Handler.body = {"detail": "该 API 凭证未绑定接入实例"}
    with pytest.raises(PushError) as exc:
        fetch_config(server, "fx_test")
    assert "404" in str(exc.value)
