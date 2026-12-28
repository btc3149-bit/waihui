"""EVM（ERC20 / BEP20）USDT 转账的构造与本地签名。私钥只在本进程内存里用一次。"""
from eth_account import Account
from eth_utils import to_checksum_address

from .rpc import RpcError

TRANSFER_SELECTOR = "a9059cbb"
DEFAULT_GAS = 120_000


def encode_transfer(to: str, amount_units: int) -> str:
    """ERC20 transfer(address,uint256) 的 calldata。"""
    addr = to_checksum_address(to)[2:].lower().rjust(64, "0")
    amount = format(int(amount_units), "x").rjust(64, "0")
    return "0x" + TRANSFER_SELECTOR + addr + amount


def _gas_price(rpc) -> int:
    """legacy 交易的 gasPrice：eth_gasPrice 只略高于当前 baseFee，区块一满 baseFee 就会涨，
    直接用它签的交易会被节点接受后丢弃。这里加 50% 缓冲，且不低于 2× 最新 baseFee。"""
    gas_price = int(rpc.call("eth_gasPrice", []), 16)
    base_fee = 0
    try:
        block = rpc.call("eth_getBlockByNumber", ["latest", False])
        base_fee = int(block.get("baseFeePerGas") or "0x0", 16)
    except RpcError:
        pass
    return max(gas_price * 3 // 2, base_fee * 2, 1)


def build_tx(*, rpc, chain_id: int, token: str, to: str, amount_units: int, from_address: str) -> dict:
    nonce = int(rpc.call("eth_getTransactionCount", [from_address, "pending"]), 16)
    gas_price = _gas_price(rpc)
    data = encode_transfer(to, amount_units)
    try:
        gas = int(rpc.call("eth_estimateGas", [{"from": from_address, "to": to_checksum_address(token), "data": data}]), 16)
    except RpcError:
        gas = DEFAULT_GAS
    return {
        "nonce": nonce,
        "gasPrice": gas_price,
        "gas": gas,
        "to": to_checksum_address(token),
        "value": 0,
        "data": data,
        "chainId": int(chain_id),
    }


def sign_tx(tx: dict, private_key: str):
    """返回 (signed, raw_bytes)。raw_bytes 为可直接广播的已签名交易。"""
    signed = Account.sign_transaction(tx, private_key)
    raw = getattr(signed, "raw_transaction", None)
    if raw is None:  # 兼容旧版 eth-account
        raw = signed.rawTransaction
    return signed, bytes(raw)


def raw_hex(raw: bytes) -> str:
    h = raw.hex()
    return h if h.startswith("0x") else "0x" + h


def signed_hash_hex(signed) -> str:
    h = signed.hash.hex()
    return h if h.startswith("0x") else "0x" + h
