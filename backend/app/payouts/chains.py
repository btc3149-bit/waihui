"""USDT 多链参数：链 ID、代币合约、精度、交易所网络名。"""
import json
import os

# chain 字段取值：TRC20 | ERC20 | BEP20
_DEFAULT_EVM_CHAINS: dict[str, dict] = {
    "ERC20": {"chain_id": 1, "usdt": "0xdAC17F958D2ee523a2206206994597C13D831ec7", "decimals": 6},
    "BEP20": {"chain_id": 56, "usdt": "0x55d398326f99059fF775485246999027B3197955", "decimals": 18},
}


def load_evm_chains(raw: str | None = None) -> dict[str, dict]:
    """默认主网参数；可用环境变量 PAYOUT_EVM_CHAINS 覆盖（测试网/本地 EVM 联调）。

    例：PAYOUT_EVM_CHAINS='{"BEP20": {"chain_id": 97, "usdt": "0xToken...", "decimals": 18}}'
    """
    chains = {k: dict(v) for k, v in _DEFAULT_EVM_CHAINS.items()}
    text = raw if raw is not None else os.environ.get("PAYOUT_EVM_CHAINS", "")
    if not text.strip():
        return chains
    try:
        override = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"PAYOUT_EVM_CHAINS 不是合法 JSON：{exc}") from exc
    if not isinstance(override, dict):
        raise ValueError("PAYOUT_EVM_CHAINS 必须是对象")
    for chain, values in override.items():
        if chain not in chains:
            raise ValueError(f"PAYOUT_EVM_CHAINS 不支持的链：{chain}（支持 {'/'.join(chains)}）")
        if not isinstance(values, dict):
            raise ValueError(f"PAYOUT_EVM_CHAINS.{chain} 必须是对象")
        merged = {**chains[chain], **values}
        if not isinstance(merged["chain_id"], int) or not isinstance(merged["decimals"], int):
            raise ValueError(f"PAYOUT_EVM_CHAINS.{chain} 的 chain_id / decimals 必须是整数")
        if not isinstance(merged["usdt"], str) or not merged["usdt"].startswith("0x") or len(merged["usdt"]) != 42:
            raise ValueError(f"PAYOUT_EVM_CHAINS.{chain}.usdt 必须是 0x 开头的 40 位十六进制地址")
        chains[chain] = merged
    return chains


EVM_CHAINS: dict[str, dict] = load_evm_chains()

# 交易所提币接口里的网络名（Binance）
EXCHANGE_NETWORKS: dict[str, str] = {"TRC20": "TRX", "ERC20": "ETH", "BEP20": "BSC"}
