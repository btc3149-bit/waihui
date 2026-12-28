#!/usr/bin/env python3
"""本地真实 EVM 端到端联调（不花钱、不联网）：eth-tester + py-evm 起一条 chain_id=56 的真实 EVM，
把 wallet_signer 的 JSON-RPC 接口接上去，跑「后端建批次 → intents → 本机签名 → 广播 → 上报 → 回执」。

依赖（单独 venv 即可，别装进产品 venv）：
    uv venv /Volumes/ExtSSD/tools/evm-test-venv --python 3.12
    uv pip install --python /Volumes/ExtSSD/tools/evm-test-venv/bin/python eth-tester py-evm

用法（仓库根目录）：
    /Volumes/ExtSSD/tools/evm-test-venv/bin/python wallet_signer/tools/e2e_local_evm.py

会做什么：
  1. 起真实 EVM 链（chain_id 56），用预置账户给「热钱包」打 gas
  2. 部署 miniusdt.bytecode.hex（最小 BEP20，transfer/balanceOf/mint），给热钱包铸 1000 USDT
  3. 起 JSON-RPC HTTP 服务（eth_chainId / eth_getTransactionCount / eth_gasPrice / eth_estimateGas / eth_sendRawTransaction）
  4. 起后端（PAYOUT_EVM_CHAINS 把 BEP20 指向该代币）→ 建租户/成员/业绩费/计算/绑 BEP20 地址 → 生成 hot_wallet 批次
  5. 跑 `python -m wallet_signer sign` → 校验回执 status=1、收款人余额 +10 USDT、热钱包余额 -10 USDT、gas 扣减
  6. 额外校验：超额转账在真实 EVM 里 revert（revert 文案与 USDT 一致）
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
FOREX_PY = os.environ.get("FOREX_PY", "/Volumes/ExtSSD/tools/forex-venv/bin/python")
sys.path.insert(0, str(REPO))

from eth_account import Account  # noqa: E402
from eth_tester import EthereumTester, PyEVMBackend  # noqa: E402

USDT = 10**18  # 本链 BEP20 精度 18
HOT_KEY = "0x" + "44" * 32  # 一次性测试私钥，仅本次内存使用
HOT = Account.from_key(HOT_KEY).address
RECIPIENT = Account.from_key("0x" + "55" * 32).address
MINI_USDT_BIN = (Path(__file__).resolve().parent / "miniusdt.bytecode.hex").read_text().strip()
MINT_SELECTOR = "40c10f19"  # mint(address,uint256)
BALANCE_SELECTOR = "70a08231"  # balanceOf(address)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def call_api(base: str, method: str, path: str, data: dict | None = None, token: str | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        base + path,
        data=json.dumps(data).encode() if data is not None else None,
        method=method,
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path} -> {e.code}: {e.read().decode()[:400]}") from e


def hex_addr(addr: str) -> str:
    return addr[2:].lower().rjust(64, "0")


def hex_uint(v: int) -> str:
    return format(v, "x").rjust(64, "0")


def balance_of(tester: EthereumTester, token: str, who: str) -> int:
    sender = tester.get_accounts()[0]  # eth_tester.call 要求发送方能付得起 gas
    out = tester.call({"from": sender, "to": token, "data": "0x" + BALANCE_SELECTOR + hex_addr(who)})
    return int(out.hex(), 16) if hasattr(out, "hex") else int(out, 16)


def reset_db(env: dict, admin_password: str) -> None:
    code = (
        "import app.models  # noqa: F401  (必须先导入模型，Base.metadata 才含全部表)\n"
        "from app.database import Base, engine; "
        "Base.metadata.drop_all(engine); Base.metadata.create_all(engine); print('db reset')"
    )
    subprocess.run([FOREX_PY, "-c", code], cwd=BACKEND, env=env, check=True)
    subprocess.run(
        [FOREX_PY, "-m", "app.seed"],
        cwd=BACKEND,
        env=dict(env, ADMIN_USERNAME="admin", ADMIN_PASSWORD=admin_password),
        check=True,
        stdout=subprocess.DEVNULL,
    )


def main() -> int:
    # 1) 真实 EVM：chain_id 56
    backend = PyEVMBackend()
    tester = EthereumTester(backend=backend)
    backend.chain.chain_id = 56
    assert tester.get_block_by_number("latest")["number"] == 0

    # 2) 部署最小 BEP20 + 铸币 + 给热钱包打 gas
    acct0 = tester.get_accounts()[0]
    deploy_rcpt = tester.get_transaction_receipt(
        tester.send_transaction({"from": acct0, "data": "0x" + MINI_USDT_BIN, "gas": 3_000_000})
    )
    token = deploy_rcpt["contract_address"]
    tester.get_transaction_receipt(
        tester.send_transaction(
            {"from": acct0, "to": token, "data": "0x" + MINT_SELECTOR + hex_addr(HOT) + hex_uint(1000 * USDT), "gas": 200_000}
        )
    )
    tester.get_transaction_receipt(
        tester.send_transaction({"from": acct0, "to": HOT, "value": USDT, "gas": 21_000})
    )
    print(f"[evm] chain_id=56 token={token}")
    print(f"[evm] 热钱包 {HOT} 初始：{balance_of(tester, token, HOT) / USDT} USDT，gas 余额 {tester.get_balance(HOT)} wei")

    # 3) JSON-RPC HTTP 服务（签名器只用到这 5 个方法）
    def dispatch(method: str, params: list):
        if method == "eth_chainId":
            return "0x38"
        if method == "eth_blockNumber":
            return hex(tester.get_block_by_number("latest")["number"])
        if method == "eth_getTransactionCount":
            return hex(tester.get_nonce(params[0]))
        if method == "eth_gasPrice":
            base_fee = int(tester.get_block_by_number("latest")["base_fee_per_gas"])
            return hex(base_fee * 2 + 1_000_000_000)
        if method == "eth_estimateGas":
            tx = params[0]
            return hex(tester.estimate_gas({k: tx[k] for k in ("from", "to", "data", "value") if k in tx}))
        if method == "eth_sendRawTransaction":
            h = tester.send_raw_transaction(params[0])
            hx = h.hex() if hasattr(h, "hex") else str(h)
            return hx if hx.startswith("0x") else "0x" + hx
        raise ValueError(f"unsupported method {method}")

    class Rpc(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            req = json.loads(self.rfile.read(n) or b"{}")
            try:
                body = {"jsonrpc": "2.0", "id": req.get("id", 1), "result": dispatch(req["method"], req.get("params") or [])}
            except Exception as exc:  # noqa: BLE001 - 原样回给调用方
                body = {"jsonrpc": "2.0", "id": req.get("id", 1), "error": {"code": -32000, "message": str(exc)}}
            payload = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *a):
            pass

    rpc = HTTPServer(("127.0.0.1", 0), Rpc)
    rpc_url = f"http://127.0.0.1:{rpc.server_address[1]}"
    threading.Thread(target=rpc.serve_forever, daemon=True).start()

    # 4) 后端：读 backend/.env + PAYOUT_EVM_CHAINS 覆盖 BEP20
    env = dict(os.environ)
    for raw in (BACKEND / ".env").read_text().splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    env["PAYOUT_EVM_CHAINS"] = json.dumps({"BEP20": {"chain_id": 56, "usdt": token, "decimals": 18}})
    admin_password = "local-evm-admin-pass"
    reset_db(env, admin_password)

    port = free_port()
    base = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [FOREX_PY, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=BACKEND,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        for _ in range(80):
            try:
                if json.loads(urllib.request.urlopen(base + "/health", timeout=1).read())["status"] == "ok":
                    break
            except Exception:
                time.sleep(0.25)
        else:
            raise RuntimeError("后端未起来：" + (proc.stdout.read() if proc.stdout else ""))

        ts = int(time.time())
        admin = call_api(base, "POST", "/api/v1/auth/login", {"username": "admin", "password": admin_password})["access_token"]
        tenant = call_api(
            base,
            "POST",
            "/api/v1/tenants",
            {
                "name": f"LocalEVM {ts}",
                "code": f"evm{ts}",
                "leader_username": f"leader{ts}",
                "leader_password": "leader-pass",
                "platform_route": "escrow",
            },
            admin,
        )
        leader = call_api(base, "POST", "/api/v1/auth/login", {"username": f"leader{ts}", "password": "leader-pass"})["access_token"]
        call_api(base, "POST", "/api/v1/members", {"username": f"m1{ts}", "password": "member-pass"}, leader)
        call_api(
            base,
            "POST",
            "/api/v1/settlements/import",
            {
                "period": "2026-11",
                "broker": "BrokerA",
                "master_account": f"M-{ts}",
                "items": [{"investor_account": f"A-{ts}", "member_username": f"m1{ts}", "net_profit": "5000", "performance_fee": "1000"}],
            },
            leader,
        )
        call_api(base, "POST", "/api/v1/settlements/compute", {"period": "2026-11"}, leader)
        call_api(
            base,
            "PUT",
            f"/api/v1/payouts/address/{tenant['leader_node_id']}",
            {"address": RECIPIENT, "chain": "BEP20"},
            leader,
        )
        batch = call_api(base, "POST", "/api/v1/payouts/batches", {"period": "2026-11", "channel": "hot_wallet"}, leader)
        print(f"[api] 批次 #{batch['id']} 通道={batch['channel']} 状态={batch['status']} 总额={batch['total_amount']}")
        intents = call_api(base, "GET", f"/api/v1/payouts/batches/{batch['id']}/intents", None, leader)
        it = intents["items"][0]
        print(f"[api] intent: chain={it['chain']} chain_id={it['chain_id']} token={it['token']} to={it['to']} amount_units={it['amount_units']}")
        assert it["token"] == token and it["chain_id"] == 56 and int(it["amount_units"]) == 10 * USDT

        # 5) 本机签名器 CLI：签名 → 广播 → 上报
        eth_before = tester.get_balance(HOT)
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "signer.toml"
            cfg.write_text(
                f"[api]\nbase_url = '{base}'\nusername = 'leader{ts}'\npassword_env = 'FOREX_LEADER_PASSWORD'\nallow_http = true\n"
                f"[rpc]\nBEP20 = '{rpc_url}'\n",
                encoding="utf-8",
            )
            senv = dict(os.environ, HOT_WALLET_PRIVATE_KEY=HOT_KEY, FOREX_LEADER_PASSWORD="leader-pass")
            r = subprocess.run(
                [FOREX_PY, "-m", "wallet_signer", "sign", "--config", str(cfg), "--batch-id", str(batch["id"])],
                cwd=REPO,
                env=senv,
                capture_output=True,
                text=True,
                timeout=120,
            )
        print("[signer] rc =", r.returncode)
        print(r.stdout.strip())
        if r.stderr.strip():
            print("[signer] STDERR:", r.stderr.strip())

        # 6) 链上核验
        detail = call_api(base, "GET", f"/api/v1/payouts/batches/{batch['id']}", None, leader)
        item = detail["items"][0]
        print(f"[api] 批次状态={detail['status']} 明细状态={item['status']} tx={item['tx_hash']}")
        assert r.returncode == 0, "签名器失败"
        assert detail["status"] == "executed" and item["status"] == "paid"
        tx_hash = item["tx_hash"]
        assert tx_hash and len(tx_hash) == 66
        rcpt = tester.get_transaction_receipt(tx_hash)
        assert rcpt["status"] == 1, f"交易失败 status={rcpt['status']}"
        print(f"[evm] 回执 status=1 block={rcpt['block_number']} gasUsed={rcpt['gas_used']} from={rcpt['from']} to={rcpt['to']}")

        hot_after = balance_of(tester, token, HOT)
        rcpt_after = balance_of(tester, token, RECIPIENT)
        eth_after = tester.get_balance(HOT)
        print(f"[evm] 收款人 USDT: {rcpt_after / USDT}（应为 10）")
        print(f"[evm] 热钱包 USDT: {hot_after / USDT}（应为 990）")
        print(f"[evm] 热钱包 gas 扣减: {eth_before - eth_after} wei")
        assert Decimal(rcpt_after) == Decimal(10 * USDT), "收款人到账金额不对"
        assert Decimal(hot_after) == Decimal(990 * USDT), "热钱包扣减金额不对"
        assert eth_before > eth_after, "热钱包应被扣 gas"
        assert rcpt["from"].lower() == HOT.lower() and rcpt["to"].lower() == token.lower()

        # 7) 负例：超额转账在真实 EVM 里 revert
        try:
            tester.estimate_gas(
                {
                    "from": HOT,
                    "to": token,
                    "data": "0x" + "a9059cbb" + hex_addr(RECIPIENT) + hex_uint(10**30),
                }
            )
            raise AssertionError("超额转账不应通过 estimateGas")
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            assert "transfer amount exceeds balance" in msg, f"revert 文案不符：{msg[:200]}"
            print(f"[evm] 超额转账被真实 EVM 拒绝：{msg[:110]}")

        print("E2E OK（真实 EVM 执行：签名校验 / 合约执行 / 状态变更 / 回执）")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        rpc.shutdown()
        try:
            reset_db(env, admin_password)  # 还原干净开发库
        except Exception as exc:  # noqa: BLE001
            print("[warn] 开发库还原失败:", exc)


if __name__ == "__main__":
    sys.exit(main())
