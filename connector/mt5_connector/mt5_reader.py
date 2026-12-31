"""MT5 只读读取层（Windows 专用）。

MetaTrader5 官方 Python 包只支持 Windows，且需要本机装有 MT5 客户端；
这里延迟导入，保证解析器/推送客户端在 macOS/Linux 上也能单测。
读取范围仅限 master 账户的历史成交（只读），不交易、不转账。

两种连接方式：
- 给了密码（password 非空）：用 login/password/server 登录终端后再读；
- 没给密码（password 为空）：只附着到终端里**当前已登录**的账户（终端勾选「保存密码」并由
  人工登录好），校验附着账户的 login/server 与预期一致后再读，绝不触发重新登录。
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
        if password:
            ok = mt5.initialize(
                path=terminal_path,
                login=int(login),
                password=password,
                server=server,
                timeout=60_000,
            )
            if not ok:
                raise RuntimeError(f"MT5 初始化/登录失败：{mt5.last_error()}")
        else:
            # 未提供密码：只附着终端当前已登录的账户，不传 login/password/server（不会触发重新登录）
            ok = mt5.initialize(path=terminal_path, timeout=60_000)
            if not ok:
                raise RuntimeError(
                    f"MT5 附着已登录终端失败：{mt5.last_error()}（请确认终端已人工登录 master 账户，或设置密码环境变量）"
                )
            acct = mt5.account_info()
            if acct is None:
                raise RuntimeError("MT5 终端当前未登录任何账户（请人工登录 master 账户，或设置密码环境变量）")
            if int(getattr(acct, "login", 0) or 0) != int(login):
                raise RuntimeError(
                    f"MT5 终端当前登录账户 {getattr(acct, 'login', None)} 与期望 master {login} 不一致"
                    "（请登录正确账户，或设置密码环境变量）"
                )
            acct_server = str(getattr(acct, "server", "") or "")
            if server and acct_server.lower() != server.lower():
                raise RuntimeError(f"MT5 终端当前服务器 {acct_server!r} 与期望 {server!r} 不一致")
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
