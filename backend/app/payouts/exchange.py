"""交易所提币通道：目前实现 Binance Spot 提币（HMAC-SHA256 签名）。

平台不碰私钥：API Key 只开「提币」权限 + 绑定服务器 IP + 交易所侧地址白名单。
"""
import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal


class ExchangeError(RuntimeError):
    pass


def _amount_str(amount: Decimal) -> str:
    s = format(amount, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s or "0"


class BinanceProvider:
    def __init__(self, api_key: str, api_secret: str, base_url: str = "https://api.binance.com", timeout: int = 20):
        self.api_key = api_key
        self.api_secret = api_secret
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def submit_withdrawal(
        self,
        *,
        coin: str,
        network: str,
        address: str,
        amount: Decimal,
        client_order_id: str | None = None,
    ) -> dict:
        params: dict[str, str] = {
            "coin": coin,
            "network": network,
            "address": address,
            "amount": _amount_str(amount),
            "timestamp": str(int(time.time() * 1000)),
            "recvWindow": "5000",
        }
        if client_order_id:
            params["clientOrderId"] = client_order_id
        query = urllib.parse.urlencode(params)
        signature = hmac.new(self.api_secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()
        url = f"{self.base_url}/sapi/v1/capital/withdraw/apply?{query}&signature={signature}"
        req = urllib.request.Request(url, method="POST", headers={"X-MBX-APIKEY": self.api_key})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise ExchangeError(f"交易所返回 HTTP {exc.code}：{detail}") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise ExchangeError(f"无法连接交易所：{getattr(exc, 'reason', exc)}") from exc
        if not isinstance(body, dict) or "id" not in body:
            raise ExchangeError(f"交易所响应异常：{str(body)[:200]}")
        return body
