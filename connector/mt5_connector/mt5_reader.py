"""MT5 只读读取层（Windows 专用）。

MetaTrader5 官方 Python 包只支持 Windows，且需要本机装有 MT5 客户端；
这里延迟导入，保证解析器/推送客户端在 macOS/Linux 上也能单测。
读取范围仅限 master 账户的历史成交（只读），不交易、不转账。
"""
from datetime import datetime


def read_master_deals(
    *,
    terminal_path: str,
    login: int,
    password: str,
    server: str,
    date_from: datetime,
    date_to: datetime,
) -> list[dict]:
    """连接 master 账户并返回 [date_from, date_to) 的历史成交列表。"""
    try:
        import MetaTrader5 as mt5  # type: ignore
    except ImportError as exc:  # pragma: no cover - 仅 Windows 可装
        raise RuntimeError("未安装 MetaTrader5 包（仅 Windows 支持）：pip install MetaTrader5") from exc

    try:
        ok = mt5.initialize(
            path=terminal_path,
            login=int(login),
            password=password,
            server=server,
            timeout=60_000,
        )
        if not ok:
            raise RuntimeError(f"MT5 初始化/登录失败：{mt5.last_error()}")
        deals = mt5.history_deals_get(date_from, date_to)
        if deals is None:
            raise RuntimeError(f"MT5 history_deals_get 失败：{mt5.last_error()}")
        return [_deal_to_dict(d) for d in deals]
    finally:
        mt5.shutdown()


def _deal_to_dict(d) -> dict:
    def get(name, default=""):
        return getattr(d, name, default)

    return {
        "ticket": get("ticket", 0),
        "order": get("order", 0),
        "time": get("time", 0),
        "type": get("type", -1),
        "entry": get("entry", 0),
        "magic": get("magic", 0),
        "volume": get("volume", 0),
        "price": get("price", 0),
        "profit": get("profit", 0),
        "commission": get("commission", 0),
        "swap": get("swap", 0),
        "fee": get("fee", 0),
        "symbol": get("symbol", ""),
        "comment": get("comment", "") or "",
        "external_id": get("external_id", "") or "",
    }
