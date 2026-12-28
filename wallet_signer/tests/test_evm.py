"""EVM 本地签名测试：calldata 编码、构造、签名回验（不联网）。"""
import pytest
from eth_account import Account

from wallet_signer.evm import (
    DEFAULT_GAS,
    TRANSFER_SELECTOR,
    build_tx,
    encode_transfer,
    raw_hex,
    sign_tx,
    signed_hash_hex,
)
from wallet_signer.rpc import RpcError

KEY = "0x" + "11" * 32
ADDRESS = Account.from_key(KEY).address
TOKEN = "0x55d398326f99059fF775485246999027B3197955"  # BEP20 USDT
TO = "0x1234567890abcdef1234567890ABCDEF12345678"
AMOUNT_UNITS = 10 * 10**18  # 10 USDT，BEP20 精度 18


class FakeRpc:
    def __init__(self, estimate="0xea60", base_fee=None):
        self.estimate = estimate
        self.base_fee = base_fee
        self.calls: list[str] = []

    def call(self, method, params):
        self.calls.append(method)
        if method == "eth_getTransactionCount":
            assert params == [ADDRESS, "pending"]
            return "0x5"
        if method == "eth_gasPrice":
            return hex(3_000_000_000)
        if method == "eth_getBlockByNumber":
            assert params == ["latest", False]
            if self.base_fee is None:
                raise RpcError("unsupported")
            return {"number": "0x1", "baseFeePerGas": hex(self.base_fee)}
        if method == "eth_estimateGas":
            if self.estimate is None:
                raise RpcError("execution reverted")
            return self.estimate
        raise AssertionError(f"unexpected {method}")


def test_encode_transfer_exact_calldata():
    data = encode_transfer(TO, AMOUNT_UNITS)
    assert data.startswith("0x" + TRANSFER_SELECTOR)
    assert len(data) == 2 + 8 + 64 + 64
    assert data[10:74] == "0" * 24 + TO[2:].lower()
    assert data[74:] == format(AMOUNT_UNITS, "x").rjust(64, "0")


def test_build_and_sign_roundtrip():
    rpc = FakeRpc()
    tx = build_tx(
        rpc=rpc, chain_id=56, token=TOKEN, to=TO, amount_units=AMOUNT_UNITS, from_address=ADDRESS
    )
    assert tx["nonce"] == 5
    assert tx["gas"] == 60000
    assert tx["gasPrice"] == 4_500_000_000  # 3 gwei × 1.5 缓冲（无 baseFee 信息时）
    assert tx["chainId"] == 56
    assert tx["to"] == TOKEN
    assert tx["value"] == 0
    assert tx["data"] == encode_transfer(TO, AMOUNT_UNITS)

    signed, raw = sign_tx(tx, KEY)
    assert raw[:1] == b"\x02" or raw[:1] == b"\xf8"  # 0x02 = EIP-1559 类型化交易；否则为 legacy RLP
    # 用签名交易反推出签名地址，确认就是热钱包地址
    assert Account.recover_transaction(raw_hex(raw)) == ADDRESS
    assert signed_hash_hex(signed).startswith("0x") and len(signed_hash_hex(signed)) == 66


def test_estimate_gas_failure_falls_back():
    rpc = FakeRpc(estimate=None)
    tx = build_tx(
        rpc=rpc, chain_id=1, token=TOKEN, to=TO, amount_units=1, from_address=ADDRESS
    )
    assert tx["gas"] == DEFAULT_GAS


def test_gas_price_floor_uses_base_fee():
    # baseFee 高时，gasPrice 至少是 2×baseFee（legacy 交易才能被后续区块接受）
    rpc = FakeRpc(base_fee=4_000_000_000)
    tx = build_tx(rpc=rpc, chain_id=1, token=TOKEN, to=TO, amount_units=1, from_address=ADDRESS)
    assert tx["gasPrice"] == 8_000_000_000
    # 节点不支持查区块时退回 eth_gasPrice × 1.5
    rpc2 = FakeRpc()
    tx2 = build_tx(rpc=rpc2, chain_id=1, token=TOKEN, to=TO, amount_units=1, from_address=ADDRESS)
    assert tx2["gasPrice"] == 4_500_000_000
