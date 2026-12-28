# 热钱包本地签名器（私钥不离开团队长本机）

系统（主 VPS）只下发**未签名转账单**（收款地址、金额、链、代币合约），
本工具在团队长自己的电脑上构造交易、签名、广播，再把交易哈希报回系统。
私钥只从环境变量 `HOT_WALLET_PRIVATE_KEY` 或终端交互输入读取，**不写文件、不上传、不进日志**。

```
团队长电脑                                主系统
wallet_signer sign  ──登录/取 intents──▶  批次 #N（channel=hot_wallet）
  ├─ 本机构造 ERC20/BEP20 transfer
  ├─ 本机用热钱包私钥签名
  ├─ 广播到 RPC 节点  ──────────────▶  链上
  └─ 上报 tx_hash  ────POST report──▶  明细 paid → 批次 executed
```

## 支持范围

- 目前支持 EVM 链：**ERC20**（USDT 精度 6）和 **BEP20**（USDT 精度 18）
- **TRC20 暂不支持本地签名**（需要 TRON 专用签名库与链参数，本机无法验证）——
  TRC20 地址请选「交易所提币 API」或「手动导出」通道

## 用法

```bash
cd wallet_signer
pip install -r requirements.txt        # eth-account（仅签名器需要）
cp config.example.toml signer.toml     # 填 [api] 与 [rpc]

export HOT_WALLET_PRIVATE_KEY='0x...'   # 或运行时按提示输入（不回显）
export FOREX_LEADER_PASSWORD='...'

python -m wallet_signer check --config signer.toml --batch-id 3
python -m wallet_signer sign  --config signer.toml --batch-id 3 --dry-run
python -m wallet_signer sign  --config signer.toml --batch-id 3                # 广播后等回执（默认 180s）
python -m wallet_signer sign  --config signer.toml --batch-id 3 --wait 0        # 广播后立即上报（不等回执）
```

- **gas 定价**：`gasPrice = max(1.5 × eth_gasPrice, 2 × 最新 baseFee)`。真实节点上 `eth_gasPrice` 只比当前 baseFee 高几 wei，
  区块一满 baseFee 上涨，legacy 交易会被接受后丢弃——所以必须留缓冲（Sepolia 实测踩过）。
- **等回执再上报**：广播后轮询 `eth_getTransactionReceipt`，拿到回执且 `status=1` 才 `report`；超时（交易可能被丢弃）或
  `status=0`（合约 revert）都不上报，该笔保持 pending，可重跑。`--wait N` 调整等待秒数。

## 安全注意

- 用**独立小额热钱包**，只放当月预算，余额不留过夜；
- 私钥只放环境变量或交互输入，别写进 signer.toml、shell 历史或脚本；
- 先 `--dry-run` 核对收款地址、金额、链、nonce；
- `sign` 会逐笔广播、等回执确认后再上报；单笔失败不影响其余，可重跑（已 paid 的不会重复签）。

## Sepolia 真实网络验证记录（2026-12-28）

测试助记词钱包（Sepolia ETH + 50 LINK），后端 `PAYOUT_EVM_CHAINS` 把 ERC20 指向 Sepolia LINK（chain_id 11155111，18 位小数）：
批次 #1（首笔 10）→ `wallet_signer sign` → tx `0x6acfdcdaecdd5e182e4b02f3468293071d22d54f62413255b823c4844d2ae25d` →
回执 `status=1`、block 12427500、gasUsed 140,878；热钱包 LINK 50→40、收款地址 0→10、ETH 被扣 gas。浏览器可查
`https://sepolia.etherscan.io/tx/0x6acfdcdaecdd5e182e4b02f3468293071d22d54f62413255b823c4844d2ae25d`。
（第一次广播未加 gas 缓冲时交易被节点接受后丢弃——已按上面「gas 定价 + 等回执」修复后重跑通过。）

## 本地真实 EVM 联调（不花钱、不联网）

`tools/e2e_local_evm.py` 用 `eth-tester + py-evm` 起一条 **chain_id=56 的真实 EVM**，把本签名器的 JSON-RPC
接口接上去，跑「后端建批次 → intents → 本机签名 → 广播 → 上报 → 回执」，并核验回执 status=1、收款人到账、
热钱包扣减与 gas 变化；另附超额转账在真实 EVM 里 revert 的负例。

```bash
uv venv /Volumes/ExtSSD/tools/evm-test-venv --python 3.12
uv pip install --python /Volumes/ExtSSD/tools/evm-test-venv/bin/python eth-tester py-evm
/Volumes/ExtSSD/tools/evm-test-venv/bin/python wallet_signer/tools/e2e_local_evm.py
```

脚本用 `PAYOUT_EVM_CHAINS` 环境变量把后端 BEP20 指向部署出的测试代币（见 backend `app/payouts/chains.py`），
跑完自动还原开发库。`tools/miniusdt.bytecode.hex` 是最小 BEP20（transfer/balanceOf/mint）的编译产物。
