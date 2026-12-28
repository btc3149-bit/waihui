"""签名器用的主系统 API 客户端（标准库）。"""
import json
import urllib.error
import urllib.request


class ApiError(RuntimeError):
    pass


class BackendClient:
    def __init__(self, base_url: str, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.token: str | None = None

    def _call(self, method: str, path: str, data: dict | None = None, auth: bool = True):
        headers = {"Content-Type": "application/json"}
        if auth and self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(
            self.base_url + path,
            data=json.dumps(data).encode("utf-8") if data is not None else None,
            method=method,
            headers=headers,
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise ApiError(f"HTTP {exc.code}：{detail}") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise ApiError(f"无法连接主系统：{getattr(exc, 'reason', exc)}") from exc

    def login(self, username: str, password: str) -> None:
        data = self._call("POST", "/api/v1/auth/login", {"username": username, "password": password}, auth=False)
        self.token = data["access_token"]

    def get_batch(self, batch_id: int) -> dict:
        return self._call("GET", f"/api/v1/payouts/batches/{batch_id}")

    def get_intents(self, batch_id: int) -> dict:
        return self._call("GET", f"/api/v1/payouts/batches/{batch_id}/intents")

    def report(self, batch_id: int, item_id: int, tx_hash: str) -> dict:
        return self._call(
            "POST", f"/api/v1/payouts/batches/{batch_id}/report", {"item_id": item_id, "tx_hash": tx_hash}
        )
