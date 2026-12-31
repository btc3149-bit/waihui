"""推送客户端：HTTPS + X-API-Key，只用标准库。"""
import json
import urllib.error
import urllib.request


class PushError(RuntimeError):
    pass


def _headers(api_key: str) -> dict:
    return {"Content-Type": "application/json; charset=utf-8", "X-API-Key": api_key}


def whoami(api_base_url: str, api_key: str, timeout: int = 30) -> dict:
    url = api_base_url.rstrip("/") + "/api/v1/connector/whoami"
    req = urllib.request.Request(url, headers=_headers(api_key), method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise PushError(f"鉴权失败 HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise PushError(f"无法连接主系统：{getattr(exc, 'reason', exc)}") from exc


def fetch_config(api_base_url: str, api_key: str, timeout: int = 30) -> dict:
    """拉取后台接入实例配置（步骤 5）：券商/master/费率/正则等，不再写在本地 config.toml。"""
    url = api_base_url.rstrip("/") + "/api/v1/connector/config"
    req = urllib.request.Request(url, headers=_headers(api_key), method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise PushError(f"拉取接入配置失败 HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise PushError(f"无法连接主系统：{getattr(exc, 'reason', exc)}") from exc


def push_settlement(api_base_url: str, api_key: str, payload: dict, timeout: int = 30) -> dict:
    url = api_base_url.rstrip("/") + "/api/v1/connector/settlements"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=_headers(api_key), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise PushError(f"推送失败 HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise PushError(f"无法连接主系统：{getattr(exc, 'reason', exc)}") from exc
