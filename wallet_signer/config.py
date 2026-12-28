"""签名器配置（TOML）。私钥与团队长密码只从环境变量或终端交互输入读，不写进配置文件。"""
from dataclasses import dataclass, field
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    import tomli as tomllib  # type: ignore

SUPPORTED_CHAINS = ("ERC20", "BEP20")


@dataclass
class ApiConfig:
    base_url: str
    username: str
    password_env: str = "FOREX_LEADER_PASSWORD"
    allow_http: bool = False
    timeout: int = 30


@dataclass
class SignerConfig:
    api: ApiConfig
    rpc: dict[str, str] = field(default_factory=dict)
    key_env: str = "HOT_WALLET_PRIVATE_KEY"


def load_config(path: str | Path) -> SignerConfig:
    raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    api_raw = raw.get("api") or {}
    base_url = str(api_raw.get("base_url") or "").rstrip("/")
    if not base_url:
        raise ValueError("缺少 [api].base_url")
    allow_http = bool(api_raw.get("allow_http", False))
    if not base_url.startswith("https://") and not (allow_http and base_url.startswith("http://")):
        raise ValueError("base_url 必须为 https://（本机联调可显式设 allow_http = true）")
    username = str(api_raw.get("username") or "")
    if not username:
        raise ValueError("缺少 [api].username（团队长登录账号）")

    rpc_raw = raw.get("rpc") or {}
    rpc: dict[str, str] = {}
    for chain, url in rpc_raw.items():
        if chain not in SUPPORTED_CHAINS:
            raise ValueError(f"[rpc] 不支持的链 {chain}（支持 {'/'.join(SUPPORTED_CHAINS)}）")
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            raise ValueError(f"[rpc].{chain} 必须是 http(s) 地址")
        rpc[chain] = url
    if not rpc:
        raise ValueError("缺少 [rpc] 段（至少配置 ERC20 或 BEP20 的 RPC 地址）")

    return SignerConfig(
        api=ApiConfig(
            base_url=base_url,
            username=username,
            password_env=str(api_raw.get("password_env", "FOREX_LEADER_PASSWORD")),
            allow_http=allow_http,
            timeout=int(api_raw.get("timeout", 30)),
        ),
        rpc=rpc,
        key_env=str(raw.get("key_env", "HOT_WALLET_PRIVATE_KEY")),
    )
