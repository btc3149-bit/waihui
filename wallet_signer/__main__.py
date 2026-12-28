"""CLI：python -m wallet_signer sign --config signer.toml --batch-id 3 [--dry-run]

私钥只从环境变量 HOT_WALLET_PRIVATE_KEY（或 --key-env 指定的变量）或终端交互输入读取，
不写任何文件、不上传、不进日志。系统只下发未签名转账单，签名和广播都在本机完成。
"""
import argparse
import getpass
import json
import os
import sys
import time

from eth_account import Account

from .api import ApiError, BackendClient
from .config import load_config
from .evm import build_tx, raw_hex, sign_tx, signed_hash_hex
from .rpc import JsonRpc, RpcError


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="wallet_signer", description="热钱包本地签名器（私钥不离开本机）")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("sign", help="拉取热钱包批次转账单 → 本机签名广播 → 等回执确认 → 逐笔上报")
    s.add_argument("--config", required=True)
    s.add_argument("--batch-id", type=int, required=True)
    s.add_argument("--dry-run", action="store_true", help="只构造并签名，不广播不上报")
    s.add_argument("--key-env", default=None, help="私钥所在环境变量名（默认 HOT_WALLET_PRIVATE_KEY）")
    s.add_argument("--wait", type=int, default=180, help="广播后等待链上打包的秒数（0 表示不等直接上报）")

    c = sub.add_parser("check", help="检查配置/登录/批次/私钥地址（不签名不广播）")
    c.add_argument("--config", required=True)
    c.add_argument("--batch-id", type=int, required=True)
    c.add_argument("--key-env", default=None)
    return p


def _get_secret(env_name: str, prompt: str) -> str:
    value = os.environ.get(env_name)
    if value:
        return value.strip()
    if sys.stdin.isatty():
        value = getpass.getpass(prompt).strip()
        if value:
            return value
    print(f"[signer] 环境变量 {env_name} 未设置，且当前不是交互终端", file=sys.stderr)
    raise SystemExit(2)


def _normalize_key(raw: str) -> str:
    key = raw if raw.startswith("0x") else "0x" + raw
    try:
        Account.from_key(key)
    except Exception as exc:
        print(f"[signer] 私钥格式不正确：{exc}", file=sys.stderr)
        raise SystemExit(2)
    return key


def _wait_receipt(rpc: JsonRpc, tx_hash: str, wait_seconds: int):
    """等链上打包。返回回执 dict；超时返回 None。status=0 说明交易执行失败（如合约 revert）。"""
    deadline = time.time() + wait_seconds
    while time.time() < deadline:
        try:
            rcpt = rpc.call("eth_getTransactionReceipt", [tx_hash])
        except RpcError:
            rcpt = None
        if rcpt:
            return rcpt
        time.sleep(2)
    return None


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        cfg = load_config(args.config)
    except (OSError, ValueError) as exc:
        print(f"[signer] 配置错误：{exc}", file=sys.stderr)
        return 2

    key_env = args.key_env or cfg.key_env
    key = _normalize_key(_get_secret(key_env, "热钱包私钥（不回显）: "))
    address = Account.from_key(key).address

    password = _get_secret(cfg.api.password_env, "团队长登录密码（不回显）: ")
    client = BackendClient(cfg.api.base_url, cfg.api.timeout)
    try:
        client.login(cfg.api.username, password)
        batch = client.get_batch(args.batch_id)
    except ApiError as exc:
        print(f"[signer] {exc}", file=sys.stderr)
        return 1

    if batch.get("channel") != "hot_wallet":
        print(f"[signer] 批次 #{args.batch_id} 的通道是 {batch.get('channel')}，不是 hot_wallet", file=sys.stderr)
        return 2

    print(f"[signer] 批次 #{batch['id']} 通道={batch['channel']} 状态={batch['status']} 总额={batch['total_amount']}")
    print(f"[signer] 热钱包地址：{address}")

    if args.cmd == "check":
        try:
            intents = client.get_intents(args.batch_id)
        except ApiError as exc:
            print(f"[signer] {exc}", file=sys.stderr)
            return 1
        print(f"[signer] 待签名转账单 {len(intents['items'])} 笔：{[it['chain'] for it in intents['items']]}")
        return 0

    try:
        intents = client.get_intents(args.batch_id)
    except ApiError as exc:
        print(f"[signer] {exc}", file=sys.stderr)
        return 1
    items = intents.get("items", [])
    if not items:
        print("[signer] 没有待签名的转账单")
        return 0

    ok = 0
    for it in items:
        rpc_url = cfg.rpc.get(it["chain"])
        if not rpc_url:
            print(f"[signer] 明细 {it['item_id']}：未配置 {it['chain']} 的 RPC，跳过", file=sys.stderr)
            continue
        rpc = JsonRpc(rpc_url, cfg.api.timeout)
        try:
            tx = build_tx(
                rpc=rpc,
                chain_id=it["chain_id"],
                token=it["token"],
                to=it["to"],
                amount_units=int(it["amount_units"]),
                from_address=address,
            )
            signed, raw = sign_tx(tx, key)
            expected = signed_hash_hex(signed)
            if args.dry_run:
                print(
                    json.dumps(
                        {
                            "item_id": it["item_id"],
                            "chain": it["chain"],
                            "to": it["to"],
                            "amount": it["amount"],
                            "tx_hash": expected,
                            "nonce": tx["nonce"],
                            "gas": tx["gas"],
                        },
                        ensure_ascii=False,
                    )
                )
                ok += 1
                continue
            tx_hash = rpc.call("eth_sendRawTransaction", [raw_hex(raw)])
            if str(tx_hash).lower() != expected.lower():
                print(f"[signer] 警告：节点返回哈希 {tx_hash} 与本地 {expected} 不一致", file=sys.stderr)
            if args.wait > 0:
                rcpt = _wait_receipt(rpc, tx_hash, args.wait)
                if rcpt is None:
                    raise RuntimeError(
                        f"交易 {tx_hash} 在 {args.wait}s 内未被打包（可能 gasPrice 偏低被节点丢弃）；未上报，可重跑"
                    )
                status = int(rcpt.get("status") or "0x0", 16)
                if status != 1:
                    raise RuntimeError(f"交易 {tx_hash} 已上链但执行失败（status=0）；未上报")
            client.report(args.batch_id, it["item_id"], tx_hash)
            print(f"[signer] 已广播并上报：明细 {it['item_id']} → {it['to']} {it['amount']} USDT，tx={tx_hash}")
            ok += 1
        except (RpcError, ApiError, Exception) as exc:  # noqa: BLE001 - 单笔失败不影响其余
            print(f"[signer] 明细 {it['item_id']} 失败：{exc}", file=sys.stderr)

    print(f"[signer] 完成：{ok}/{len(items)} 笔{'（dry-run，未广播）' if args.dry_run else ''}")
    return 0 if ok == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
