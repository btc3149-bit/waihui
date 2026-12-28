"""connector 配置（TOML）。密钥不进文件：MT5 密码与 API Key 只从环境变量读取。"""
from dataclasses import dataclass, field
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

    broker = str(push_raw.get("broker") or "")
    if not broker:
        raise ValueError("缺少 [push].broker")

    mt5 = None
    if mt5_raw:
        for key in ("terminal_path", "login", "server"):
            if key not in mt5_raw:
                raise ValueError(f"[mt5] 缺少 {key}")
        mt5 = Mt5Config(
            terminal_path=str(mt5_raw["terminal_path"]),
            login=int(mt5_raw["login"]),
            server=str(mt5_raw["server"]),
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

    master_account = str(push_raw.get("master_account") or (mt5.login if mt5 else "") or "")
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
    )
    return ConnectorConfig(push=push, mt5=mt5)
