"""connector 配置（TOML）。密钥不进文件：MT5 密码与 API Key 只从环境变量读取。"""
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path
import os
import re

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    import tomli as tomllib  # type: ignore


@dataclass
class Mt5Config:
    terminal_path: str
    login: int
    server: str
    password_env: str = "MT5_MASTER_PASSWORD"


@dataclass
class PushConfig:
    api_base_url: str
    broker: str
    master_account: str = ""
    api_key_env: str = "FOREX_CONNECTOR_API_KEY"
    fee_rate: Decimal = Decimal("0.20")
    comment_regex: str = r"(?i)(performance|profit\s*fee|pamm|业绩费)"
    investor_login_regex: str = r"(\d{5,})"
    deal_types: tuple[int, ...] = (2,)  # 2 = MT5 DEAL_TYPE_BALANCE
    hwm_flag: bool = True
    timeout_seconds: int = 30
    allow_http: bool = False
    use_server_config: bool = False  # true = 券商/master/费率/正则等从后台接入实例拉取（只在本机留 API Key 与终端路径）


@dataclass
class ConnectorConfig:
    push: PushConfig
    mt5: Mt5Config | None = None


def load_config(path: str | os.PathLike) -> ConnectorConfig:
    raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    push_raw = raw.get("push") or {}
    mt5_raw = raw.get("mt5")

    api_base_url = str(push_raw.get("api_base_url") or os.environ.get("FOREX_API_BASE_URL") or "").rstrip("/")
    if not api_base_url:
        raise ValueError("缺少 [push].api_base_url（或环境变量 FOREX_API_BASE_URL）")
    allow_http = bool(push_raw.get("allow_http", False))
    if not api_base_url.startswith("https://") and not (allow_http and api_base_url.startswith("http://")):
        raise ValueError("api_base_url 必须为 https://（本机联调可显式设 allow_http = true）")

    use_server_config = bool(push_raw.get("use_server_config", False))
    broker = str(push_raw.get("broker") or "")
    if not broker and not use_server_config:
        raise ValueError("缺少 [push].broker（启用 use_server_config = true 时由后台接入实例下发）")

    mt5 = None
    if mt5_raw:
        if "terminal_path" not in mt5_raw:
            raise ValueError("[mt5] 缺少 terminal_path")
        if not use_server_config:
            for key in ("login", "server"):
                if key not in mt5_raw:
                    raise ValueError(f"[mt5] 缺少 {key}")
        mt5 = Mt5Config(
            terminal_path=str(mt5_raw["terminal_path"]),
            login=int(mt5_raw.get("login") or 0),
            server=str(mt5_raw.get("server") or ""),
            password_env=str(mt5_raw.get("password_env", "MT5_MASTER_PASSWORD")),
        )

    deal_types = push_raw.get("deal_types", [2])
    if not isinstance(deal_types, list) or not deal_types:
        raise ValueError("[push].deal_types 必须为非空数组")
    fee_rate = Decimal(str(push_raw.get("fee_rate", "0.20")))
    if fee_rate <= 0 or fee_rate > 1:
        raise ValueError("[push].fee_rate 必须在 (0, 1] 之间")

    comment_regex = str(push_raw.get("comment_regex", r"(?i)(performance|profit\s*fee|pamm|业绩费)"))
    investor_login_regex = str(push_raw.get("investor_login_regex", r"(\d{5,})"))
    for name, pattern in (("comment_regex", comment_regex), ("investor_login_regex", investor_login_regex)):
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ValueError(f"[push].{name} 不是合法正则：{exc}") from exc

    master_account = str(push_raw.get("master_account") or (mt5.login if mt5 and mt5.login else "") or "")
    push = PushConfig(
        api_base_url=api_base_url,
        broker=broker,
        master_account=master_account,
        api_key_env=str(push_raw.get("api_key_env", "FOREX_CONNECTOR_API_KEY")),
        fee_rate=fee_rate,
        comment_regex=comment_regex,
        investor_login_regex=investor_login_regex,
        deal_types=tuple(int(t) for t in deal_types),
        hwm_flag=bool(push_raw.get("hwm_flag", True)),
        timeout_seconds=int(push_raw.get("timeout_seconds", 30)),
        allow_http=allow_http,
        use_server_config=use_server_config,
    )
    return ConnectorConfig(push=push, mt5=mt5)


def apply_server_config(cfg: ConnectorConfig, remote: dict) -> ConnectorConfig:
    """把后台接入实例下发的配置合并进本地配置（步骤 5）。

    券商/master/费率/注释正则/投资者账号正则/deal_types/hwm_flag 以后台为准；
    终端路径与 MT5 密码仍只在本机（[mt5].terminal_path + 环境变量）。
    """
    broker = str(remote.get("broker") or cfg.push.broker)
    master_account = str(remote.get("master_account") or cfg.push.master_account)
    if not broker or not master_account:
        raise ValueError("后台接入实例缺少券商或 master 账户")
    fee_rate = Decimal(str(remote.get("fee_rate") or cfg.push.fee_rate))
    if fee_rate <= 0 or fee_rate > 1:
        raise ValueError("后台下发的 fee_rate 必须在 (0, 1] 之间")
    comment_regex = str(remote.get("comment_regex") or cfg.push.comment_regex)
    investor_login_regex = str(remote.get("investor_login_regex") or cfg.push.investor_login_regex)
    for name, pattern in (("comment_regex", comment_regex), ("investor_login_regex", investor_login_regex)):
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ValueError(f"后台下发的 {name} 不是合法正则：{exc}") from exc
    deal_types = tuple(int(t) for t in (remote.get("deal_types") or cfg.push.deal_types))
    push = replace(
        cfg.push,
        broker=broker,
        master_account=master_account,
        fee_rate=fee_rate,
        comment_regex=comment_regex,
        investor_login_regex=investor_login_regex,
        deal_types=deal_types,
        hwm_flag=bool(remote.get("hwm_flag", cfg.push.hwm_flag)),
    )
    mt5 = cfg.mt5
    if mt5 is not None:
        login = mt5.login or (int(master_account) if master_account.isdigit() else 0)
        server = mt5.server or str(remote.get("mt5_server") or "")
        mt5 = replace(mt5, login=login, server=server)
    return replace(cfg, push=push, mt5=mt5)
