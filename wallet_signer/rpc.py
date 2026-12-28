"""极简 JSON-RPC 客户端（标准库）。"""
import json
import urllib.error
import urllib.request


class RpcError(RuntimeError):
    pass


class JsonRpc:
    def __init__(self, url: str, timeout: int = 30):
        self.url = url
        self.timeout = timeout

    def call(self, method: str, params: list):
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise RpcError(f"RPC HTTP {exc.code}：{exc.read().decode('utf-8', 'replace')[:200]}") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise RpcError(f"RPC 连接失败：{getattr(exc, 'reason', exc)}") from exc
        if not isinstance(body, dict):
            raise RpcError("RPC 响应格式异常")
        if body.get("error"):
            raise RpcError(f"RPC 错误：{body['error']}")
        if "result" not in body or body["result"] is None:
            raise RpcError(f"RPC 无返回：{method}")
        return body["result"]
