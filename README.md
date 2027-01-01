# 外汇会员系统 · EA 盈利分成 + 团队计酬 SaaS

> 方案文档：[`docs/方案文档-v2.md`](docs/方案文档-v2.md)（2026-12-27 拍板稿，v2.0）
> 线上地址：**https://updusk.com**（Cloudflare Workers Static Assets 前端 + Cloudflare Tunnel `api.updusk.com` → origin；部署见 [`docs/Cloudflare部署方案.md`](docs/Cloudflare部署方案.md)；当前 origin 为本机 Windows 的 uvicorn + PostgreSQL）
> 状态：**一期 MVP 后端（模块 1~8）+ 前端三端 + MT5 只读 connector + USDT 打款三通道（含热钱包本地签名器）+ 二期（模块 9~11：风控扫描与没收、月结全自动、全局报表）+ 三期（PAMM API connector、晋级机制 Silver/Gold + 领导奖池、计费配额留位）+ PostgreSQL RLS 加固（全部测试在 RLS 生效下运行）+ 四期（打款异常报警、cascade 对账、同源聚类、晋级历史、审计日志查询、登录防爆破）+ 部署产物（Dockerfile 多阶段内置前端、compose、备份/恢复脚本、部署文档）已实现；另有平台接入目录（券商/交易所，超管维护、三端可见）+ 信号源管理 / 信号源广场 / 信号源详情 + 信号源业绩自动计算（按结算流水聚合 + 净值曲线）+ 信号源分成（平台 20% 内单列、比例可调、线下结算台账）+ 接入实例 / 凭证后台化（每路对接一条实例记录，connector 只持 API Key 从后台拉取券商 / master / 费率 / 正则，健康状态与密钥轮换、租户交易所配置巡检）；后端 140 项（含 RLS 6 项、三期 6 项、四期 9 项、审计修复回归 19 项、密码管理 17 项、打磨回归 13 项、上线加固 9 项、接入目录 3 项、信号源 3 项、信号源业绩 2 项、信号源分成 3 项、接入实例 3 项、信号源 RLS 写策略 7 项）、connector 33 项（含 MT5 读取层 mock 9 项、CLI 4 项）、wallet_signer 4 项测试全绿；前端 build 通过；浏览器端到端、connector 真实联调（含零配置接入实例全链路）、热钱包本地真实 EVM 与 Sepolia 真实转账均通过**。

## 一句话

平台方（超管）→ 团队长（租户）→ 推广员/客户（租户内）。客户利润 60% 归客户、20% 归平台、20% 进入团队计酬池，由团队长用系统按封版规则（10 代级差 + 门控 + 匹配奖）分配；打款用 USDT，团队长自主执行、平台事后审计。

## 目录

```
docs/                  方案文档（v1 历史 / v2 拍板稿）+ Cloudflare部署方案.md（推荐）+ 部署文档.md（备选）
backend/               FastAPI + SQLAlchemy 2 + PostgreSQL（一期 MVP 模块 1~8）
  app/
    config.py          配置（backend/.env 与环境变量）
    database.py        DB 引擎与会话
    models.py          全部数据模型（全表 tenant_id）
    schemas.py         Pydantic 请求/响应（金额 Decimal）
    security.py        PBKDF2 密码哈希 + JWT
    deps.py            认证、角色、租户作用域、审计
    engine/params.py   封版默认参数 + 租户覆盖校验
    engine/commission.py 计酬引擎（级差/门控/匹配/封顶/回冲）
    routers/           auth / tenants / members / settlements / connector / pamm_connector / ledger / payouts / platform / audit
    payouts/           chains（USDT 合约与链参数）/ crypto（Fernet 加密密钥）/ exchange（交易所提币 API 签名）/ anomaly（打款异常模式检测）
    main.py            应用入口（/api/v1，/health，托管前端 dist）
    seed.py            初始化平台超管
    close.py           月结全自动 CLI（供 cron）
    migrate_rls.py     RLS 加固迁移（创建 forex_app 角色 + RLS 策略）
    docker-entrypoint.sh  容器启动：seed → migrate_rls → uvicorn
  migrations/          SQL 迁移（001_rls.sql / 002_rls_revert.sql）
  tests/               pytest（140 项，含 RLS 6 项 / 三期 6 项 / 四期 9 项 / 审计修复回归 19 项 / 密码管理 17 项 / 打磨回归 13 项 / 上线加固 9 项 / 接入目录 3 项 / 信号源 3 项 / 信号源业绩 2 项 / 信号源分成 3 项 / 接入实例 3 项 / 信号源 RLS 写策略 7 项；全部在 RLS 生效下运行）
frontend/              Vue3 + Element Plus + Vite 单页应用（按角色自动切换三个端）
  src/views/admin/     总端：租户管理、全局台账、平台结算、参数模板、跨租户风控
  src/views/tenant/    子端：概览、归属树、交易账户、结算接入、台账、打款、计酬参数
  src/views/member/    成员端：我的账单、我的团队、收款地址、我的账户
connector/             MT5 只读 connector（Windows VPS 专用）：拉 master 流水 → 识别业绩费 → 推送到主系统
  mt5_connector/       config / parser（纯函数）/ mt5_reader（Windows 专用）/ client / CLI
  tests/               pytest（25 项，全部通过；含 MT5 读取层 mock 5 项）
wallet_signer/         热钱包本地签名器（团队长本机运行）：私钥只在本机，系统只下发未签名转账单
  wallet_signer/       config / rpc / evm（ERC20·BEP20 转账单构造与签名）/ api / CLI
  tests/               pytest（4 项，全部通过）
scripts/               backup.sh（pg_dump + openssl 加密 + 保留策略）/ restore.sh（恢复）/ local-backup.ps1（Windows 本机自动备份 + 计划任务 ForexBackup + 恢复演练）
docker-compose.yml     PostgreSQL 15 + API（多阶段 Dockerfile 内置前端）+ cloudflared（Cloudflare 隧道，纯出站）；含 RLS/备份所需环境变量
cloudflare/            Cloudflare Workers 部署（wrangler.toml + worker.js：前端 Static Assets + /api 代理到 api.updusk.com）
```

## 快速开始

### 方式 A：本地开发（已在本机验证）

```bash
# 1. 起专用 PostgreSQL（127.0.0.1:55432，库/用户 forex）
docker run -d --name forex-pg -e POSTGRES_USER=forex -e POSTGRES_PASSWORD='<强密码>' \
  -e POSTGRES_DB=forex -p 127.0.0.1:55432:5432 postgres:15-alpine

# 2. 配置 backend/.env（变量见 .env.example / backend/.env）

# 3. 初始化平台超管
cd backend
ADMIN_USERNAME=admin ADMIN_PASSWORD='<强密码>' python -m app.seed

# 4. 启动 API（Swagger 文档：http://127.0.0.1:8000/docs —— 仅 APP_ENV=dev 或显式 DOCS_ENABLED=1 时开启，生产默认关闭）
#    前端已构建时，http://127.0.0.1:8000 直接打开登录页
uvicorn app.main:app --host 127.0.0.1 --port 8000

# 5. 跑测试（需要上面的 PostgreSQL；必须显式指向 *_test 测试库）
#    conftest 有护栏：DATABASE_URL 不是 *_test 直接拒绝启动，并把 DATABASE_APP_URL
#    改写到同一个测试库（否则 forex_app 引擎会串到 .env 里的生产库 forex）。
DATABASE_URL='postgresql+psycopg2://forex:<强密码>@127.0.0.1:55432/forex_test' python -m pytest -q
```

前端开发（热更新）：另开一个终端

```bash
cd frontend
npm install        # 安装前端依赖（node_modules 不入库）
npm run dev        # http://127.0.0.1:5173 ，/api 自动代理到 8000
npm run build      # 产出 dist/，由后端直接托管
```

本机环境：Windows + Python 3.12（已装 `backend/requirements.txt`）+ Node.js/npm；前端 `npm install && npm run build` 产出 `frontend/dist`（`scripts/local-server.ps1 start` 会自动处理构建）。

### 方式 B：Docker Compose（VPS 部署）

**推荐**：Cloudflare 优先部署（`updusk.com`）——前端静态在 Cloudflare Workers Static Assets、入口走 Cloudflare Tunnel（VPS 不需要公网 IP/不开端口/不用 Nginx）、备份进 R2，VPS 1C2G 起步，详见 [`docs/Cloudflare部署方案.md`](docs/Cloudflare部署方案.md)。

备选：有公网 IP + Caddy 反代的完整步骤（环境变量、HTTPS 反代、RLS 验证、备份 cron、升级、排错）见 [`docs/部署文档.md`](docs/部署文档.md)。

```bash
cp .env.example .env    # 填 POSTGRES_PASSWORD / FOREX_APP_PASSWORD / JWT_SECRET / ADMIN_PASSWORD / PAYOUT_ENC_KEY
docker compose up -d --build
```

## 一期 MVP 已实现（方案模块 1~8）

| # | 模块 | 实现 |
|---|---|---|
| 1 | 多租户基座 | `tenants` 表 + 全表 `tenant_id`；超管开租户（自动建团队长与根节点）、停用租户；所有接口按租户过滤，跨租户返回 404 |
| 2 | 权限体系 | `super_admin` / `tenant_leader` / `promoter` 三级角色；推广员只能看自己的账单、成员、地址，且只能在自己的节点下发展直推 |
| 3 | 归属树 | 一人一节点（`tenant_id+user_id` 唯一）、父节点注册时锁定（无修改接口）、交易账户挂节点不占树位 |
| 4 | 结算接入 | 统一结算单 schema（周期/券商/master/investor 明细/调整项）+ JSON 与 CSV 导入；账户不存在时按成员自动挂载；多券商并行（台账按券商留痕） |
| 5 | 规则引擎 | 级差 18/15/12/10/9/8/6/5/4/3%（合计 90%）+ 门控（1 人 2 代 / 2 人 4 代 / 3 人 6 代 / 4 人 8 代 / 5 人 10 代）+ 匹配奖 10%×直推级差收入 + 99% 封顶保护 + 负调整结转回冲；参数全部在配置表，租户覆盖受平台下限约束（如 L1 ≥ 15%） |
| 6 | 结算台账 | 成员月结单（级差/匹配/调整/冲抵/应付/结转余额）、佣金明细（按券商、代数、来源节点留痕）、周期汇总（池子/拨出/残差归租户） |
| 7 | 打款模块 | USDT 地址首次绑定即生效并锁定；改址冷静期 48h；同地址跨节点/跨租户命中同源识别（双方标记 suspect + 风险旗标）；批次生成（未绑地址跳过）、首笔小额试付（默认 10）、可取消草稿。**三条打款通道**：`manual` 导出 CSV + 确认单号、`exchange` 交易所提币 API（Binance）、`hot_wallet` 热钱包本地签名（ERC20/BEP20） |
| 8 | 平台结算 | 按租户+周期生成平台 20% 结算单（平台收入 = 客户利润 20%，团队计酬池 = 结算单业绩费合计），cascade/escrow 路线记录，状态流转 pending/reconciled/paid；全局台账与跨租户风控扫描 |

### 规则要点（与 v2 文档一致）

- 总拨出 ≤ 99% × 业绩费池（级差 ≤ 90% + 匹配 ≤ 9%），未达门控的代数和链短残差归租户（团队长）。
- 活跃直推 = 名下 investor 账户当月有结算流水（与盈利脱钩），被同源识别标记的节点不计入。
- 亏损月挂零不结转负数；负调整先冲抵本期毛额，剩余结转未来，余额不为负，不追讨现金。
- 已打款周期禁止重算；参数调整只影响新周期。

### 资金链路与安全加固（审计 F1–F14 修复）

- 打款状态机：同周期存在草稿批次时拒绝新建批次；`failed` 明细继续占用该成员可打款额度；批次含有 `paid` 明细时不可取消（已付金额不释放）；取消批次只释放 `pending` / `failed` 额度。
- 并发控制：`app/locks.py` 提供 PostgreSQL advisory 事务锁，批次创建/执行与周期计算按 `(租户, 周期)` 串行化；批次执行用条件更新抢占草稿状态，避免重复提交打款。
- 重算前置：周期存在已打款/已没收佣金、未取消的打款批次或未作废的打款明细时拒绝重算；结转基线按周期顺序重放，重算历史周期幂等，后续已打款周期若会被改动则拒绝。
- 平台规则模板：RLS 下租户会话可读取平台模板（策略 `rule_configs_platform_template_read`），计算时按租户覆盖生效。
- forfeit 没收：除将明细置 `forfeited`、月结单应付清零外，同时作废该周期关联的草稿打款批次与明细，并阻止事后执行。
- 地址与参数校验：收款地址按链校验格式（TRC20 / EVM），EVM 地址小写归一化后判冲突；租户参数覆盖扩展校验 `tier_rules`、`tier_extra_rates`、`tier_extra_gates`、`matching_rate`、配额下限等字段。
- 启动与认证：非开发环境未设置 `JWT_SECRET` 时启动直接失败，禁止使用默认密钥。
- RLS 迁移幂等：`001_rls.sql` 为每条策略加 `DROP POLICY IF EXISTS`，可重复执行；24 张表启用 RLS、共 26 条策略（含 `rule_configs_platform_template_read`、`brokers_read_all`、`exchanges_read_all`、`signal_sources_read_all`、`signal_shares_read_all`、`broker_connections_isolation`）。

## USDT 打款三通道（团队长在「USDT 打款」页自选）

| 通道 | 流程 | 适用 |
|---|---|---|
| `manual` 手动导出 | 生成批次 → 导出 `export.csv` → 线下/交易所手动转账 → 「确认已打款」填单号 | 兜底、任何链 |
| `exchange` 交易所提币 API | 在页面配置 Binance API Key/Secret（Fernet 加密存库、只写不读，只回显掩码）→ 生成批次 → 执行：逐笔 `POST /sapi/v1/capital/withdraw/apply`（HMAC-SHA256 签名，`clientOrderId=fx-<batch>-<item>` 防重）；失败笔标 `failed`，再次执行只重试未成功笔 | 团队长把 USDT 存在交易所 |
| `hot_wallet` 热钱包本地签名 | 生成批次 → 取未签名转账单 `intents` → 团队长在本机跑 `wallet_signer`：构造 ERC20/BEP20 `transfer` 交易、本地签名、通过自配 RPC 广播、逐笔 `report` 交易哈希；全部上报后批次自动 `executed` | 团队长自己掌握热钱包私钥（私钥永不进服务器） |

统一护栏：地址白名单（首次绑定即锁定、改址 48h 冷静期）、首笔小额试付 `FIRST_PAYOUT_CAP`、同源识别。

```bash
# 热钱包签名器（在团队长本机，私钥/密码只从环境变量或终端输入读）
cd wallet_signer
cp config.example.toml signer.toml        # 填 [api].base_url（主系统 HTTPS）与团队长账号、[rpc] 各链节点
export FOREX_LEADER_PASSWORD='...'
export HOT_WALLET_PRIVATE_KEY='0x...'
python -m wallet_signer check --config signer.toml --batch-id 3      # 只检查登录/批次/转账单，不签名
python -m wallet_signer sign  --config signer.toml --batch-id 3 --dry-run   # 只构造并签名，不广播
python -m wallet_signer sign  --config signer.toml --batch-id 3      # 签名 → 广播 → 等回执确认 → 逐笔上报
```

- `hot_wallet` 目前只支持 ERC20/BEP20；批次含 TRC20 地址会直接拒绝并提示改用 `exchange` 或 `manual`（TRC20 本地签名需联网构造，未做）。
- 联调记录（2026-12-28）：假 BSC RPC + 真实后端，批次 #2（首笔 10 USDT，BEP20）→ `wallet_signer sign` → 广播 1 笔、签名地址回验与热钱包地址一致 → 上报后批次 `executed`、明细 `paid`。
- 真实链验证（2026-12-28）：
  - **本地真实 EVM**（eth-tester + py-evm，chain_id 56）：部署最小 BEP20 → 后端 `PAYOUT_EVM_CHAINS` 指向该代币 → 批次 #3 → `wallet_signer sign` → 回执 `status=1`、gasUsed 51,572、收款人 +10 USDT、热钱包 −10 USDT 且被扣 gas；超额转账被真实 EVM 以 `BEP20: transfer amount exceeds balance` revert。脚本：`wallet_signer/tools/e2e_local_evm.py`。
  - **BSC 主网只读**：真实 USDT 合约对签名器编码的 calldata 执行 `eth_estimateGas` 成功（34,862 gas），超额对照按预期 revert——calldata 与真实合约 ABI 一致。
  - **BSC 测试网节点**：真实测试网节点接受签名器签出的原始交易格式与签名，仅因测试钱包余额为 0 被拒（`insufficient funds`）。
  - **Sepolia 真实网络实际转账（2026-12-28）**：测试钱包（50 LINK + 0.0999 ETH gas）→ `PAYOUT_EVM_CHAINS` 指向 Sepolia（chainId 11155111，代币 LINK，18 位小数）→ 批次 #1（首笔 10）→ `wallet_signer sign` → `tx=0x6acfdcda…e25d`，回执 `status=1`、block 12427500、gasUsed 140,878，热钱包 LINK 50→40、收款地址 0→10、ETH 扣 gas。
    过程中发现并修复一个真实链上 bug：Sepolia 的 `eth_gasPrice` 只比 baseFee 高 2 wei，区块一满 baseFee 就涨，legacy 交易被节点接受后丢弃 → 签名器改为 `gasPrice = max(1.5×eth_gasPrice, 2×baseFee)`，且**广播后等回执 status=1 才上报**（`--wait`，默认 180 秒；未打包/执行失败都不上报，可重跑）。
  - 仍未验证：BSC 测试网水龙头需 hCaptcha 未领到 tBNB；**Binance API 经本机出口全部返回 HTTP 451 地域受限**（直连超时、经本机 10808 代理对 api.binance.com / api1~4 / testnet.binance.vision 均被拒），且本机库没有 API Key，交易所通道未对真实交易所验证。
- `PAYOUT_EVM_CHAINS`（可选，后端环境变量）：覆盖各 EVM 链的 `chain_id / usdt / decimals`，用于测试网或本地 EVM 联调，例：`PAYOUT_EVM_CHAINS='{"BEP20":{"chain_id":97,"usdt":"0x...","decimals":18}}'`；不设则为主网默认（ERC20:1 / BEP20:56）。

## MT5 只读 connector（Windows VPS 推模式）

主系统新增 `POST /api/v1/connector/settlements`（`X-API-Key` 鉴权，凭证由平台签发、可吊销）：

- **推模式**：connector 主动 HTTPS 推送，主系统不需要对公网开任何入站端口
- **只读**：`history_deals_get` 读 master 账户历史成交，识别 `DEAL_TYPE_BALANCE` 的业绩费入账
- **归属解析**：明细只带 investor 账户号，归属按子端已挂载的 `(broker, 账户号)` 解析；未挂载账户整单拒绝（400），不会把钱记错人
- **幂等**：`external_ref = mt5:<broker>:<master>:<period>`，重复推送返回已存在结算单
- **净利润**：`业绩费 / fee_rate`（默认 0.20），HWM 标记默认 true
- **识别规则全在配置里**：`comment_regex` / `investor_login_regex` / `deal_types` / `fee_rate`，换券商只改 `connector/config.toml`

```powershell
# Windows VPS 上（Python 3.11+，先 pip install -r connector/requirements.txt）
python -m mt5_connector check --config config.toml                      # 凭证连通性
python -m mt5_connector push  --config config.toml --period 2026-11 --dry-run
python -m mt5_connector push  --config config.toml --period auto       # 推上一个自然月
powershell -ExecutionPolicy Bypass -File connector\windows\register_task.ps1 -ConnectorDir C:\forex-connector
```

读取层（`mt5_reader.py`）已有 9 项 mock 单测（含空密码附着模式），`connector` 共 33 项测试通过；`windows/register_task.ps1` 计划任务注册已在 Windows 实机验证；**真实在线联调已通过**（2026-12-30，Exness-MT5Trial5 试玩账号：`history_deals_get` 实读 → 解析 → 推送主系统 → 幂等重推 → 自动计算周期）；**零配置全链路真机联调也通过**（2026-12-31：后台建接入实例签 Key → connector 只留终端路径与 `use_server_config` 拉配置 → 实读推送 → 幂等 → 自动算周期，隔离库验证后已清理）。无 MT5 环境时可用样例流水回放联调：`python -m mt5_connector push --config ... --input tests/fixtures/deals_sample.json --period 2026-11`。详见 `connector/README.md`。

## 二期（方案模块 9~11）：风控 / 月结全自动 / 全局报表

| 模块 | 能力 | 接口 |
|---|---|---|
| 11 风控·扫描 | 跨租户同源扫描：同一收款地址绑定多个节点/租户、同一 `(broker, account_no)` 挂在多个租户；命中即建旗标并标记 `suspect`（不计入活跃直推），幂等 | `POST /api/v1/platform/risk/scan` |
| 11 风控·处置 | `dismiss` 解除旗标（该节点无其他 open 旗标时取消 suspect）；`forfeit` 没收该节点指定周期的未打款佣金归平台：明细 `payable→forfeited`、月结单 `payable=0`、周期汇总 `payable_total` 扣减；已打款周期拒绝没收；没收后该周期不可重算、不再生成打款 | `PATCH /api/v1/platform/risk/flags/{id}` |
| 9/月结全自动 | 全部启用租户计算该周期佣金 + 生成平台 20% 结算单；无数据 / 已打款 / 已没收跳过；幂等可重复执行 | `POST /api/v1/platform/periods/{period}/close` |
| 9 全局报表 | 租户/节点/推广员规模、周期资金（池子/级差/匹配/应付/残差/没收）、平台结算、打款、风险 | `GET /api/v1/platform/reports/overview?period=` |
| 11 动态压缩 | 租户参数 `dynamic_compression=true` 时，无活跃直推的节点被跳过（已有开关，二期补测试） | `PUT /api/v1/tenants/{id}/rules` |
| 月结全自动（connector） | MT5 connector 推送入账成功后立即按最新数据计算该周期，结果放在推送响应 `compute` 字段（失败不影响推送；重复推送不重算） | `POST /api/v1/connector/settlements` |
| 月结 CLI（cron） | `python -m app.close --period 2026-11`（`--json` 输出完整结果） | `backend/app/close.py` |

前端：总端新增「全局报表」页；「跨租户风控」页加「重新扫描」与旗标「解除 / 没收」；「平台结算」页加「月结」按钮。

## 三期（方案模块 12~13）：PAMM API connector / 晋级机制 / 计费配额留位

| 模块 | 能力 | 接口 |
|---|---|---|
| PAMM API connector | 券商 PAMM 数据推入（`source=pamm_api`）：复用统一结算单 schema 与归属解析；未带 `external_ref` 时自动生成 `pamm:<broker>:<master>:<period>`；同一租户 PAMM 与 MT5 推送幂等键互不冲突；推送入账成功后自动计算周期 | `POST /api/v1/pamm/settlements`（`X-API-Key`）、`GET /api/v1/pamm/whoami` |
| 晋级机制 | `MemberNode.tier`（Regular / Silver / Gold）+ `tier_qualified_amount`（团队累计业绩费 = 自身 + 全部下级，全历史）；每次计算前按 `tier_enabled` + `tier_rules` 门槛自动评估（幂等，不因重算累计） | `PUT /api/v1/tenants/{id}/rules`（`tier_enabled` / `tier_rules` / `tier_extra_rates` / `tier_extra_gates`） |
| 晋级·解锁代数 | Silver 解锁额外 2 代（L11/L12）、Gold 解锁额外 5 代（L11~L15），费率取 `tier_extra_rates`（默认 L11/L12 = 2%，L13~L15 = 1%），门控取 `tier_extra_gates`；`rate_bonus` 可给该 tier 的节点加费率 | 计算时自动生效 |
| 晋级·领导奖池 | Gold 节点平分 `pool_total × leadership_pool_share`（默认 5%），台账 `kind=leadership`，月结单/周期汇总单独列 `leadership_total`，同样受 99% 总拨出封顶 | 计算时自动生效 |
| 晋级状态查询 | 租户内各节点 tier 与团队累计业绩 | `GET /api/v1/tenants/{id}/tiers` |
| 计费配额（留位） | `Tenant.billing_plan`（free / pro / enterprise）、`max_members`、`max_nodes`；新建成员超配额返回 402；用量统计 | `PATCH /api/v1/tenants/{id}`、`GET /api/v1/tenants/{id}/usage`、`GET /api/v1/platform/usage` |

`tier_enabled` 默认关闭：不开时晋级不评估、不产生领导奖池，行为与二期完全一致。开启示例（租户覆盖）：

```json
{"tier_enabled": true,
 "tier_rules": {"Silver": {"threshold": "50000", "extra_generations": 2},
                "Gold": {"threshold": "200000", "extra_generations": 5, "leadership_pool_share": "0.05"}}}
```

前端：租户管理加「套餐」「配额（推广员 / 节点）」列与「配额」弹窗；全局报表加「领导奖池」与「租户用量」表。

## 四期：运营加固（异常报警 / cascade 对账 / 聚类 / 晋级历史 / 审计 / 防爆破）

| 能力 | 说明 | 接口 / 位置 |
|---|---|---|
| 打款异常报警 | 建批次时检测三类异常并写 `RiskFlag`（**不置 suspect**，不影响活跃直推）：`payout_concentration` 单笔 > 批次 50%（≥2 笔）、`payout_address_reuse` 同批同地址多节点、`payout_amount_spike` 单笔 > 该成员历史最大单笔 3 倍；响应带 `anomalies` 提示；平台风控扫描会全量扫历史批次 | `POST /api/v1/payouts/batches`、`POST /api/v1/platform/risk/scan` |
| cascade 对账 | `route=cascade` 的租户由券商自动分成：`PlatformSettlement` 加 `reported_platform_share / reported_tenant_pool / reconcile_diff / reconciled_at / reconcile_note`；登记券商上报数，差额 0 → `reconciled`，有差额保持 `pending`；cascade 禁止直接标 `paid` | `POST /api/v1/platform/settlements/{id}/reconcile` |
| 同源聚类 | 按共用收款地址 / 跨租户同券商账户分组返回（租户、节点、是否 suspect） | `GET /api/v1/platform/risk/clusters` |
| 晋级历史 | tier 变化写 `TierHistory`（同节点同周期同结果不重复）；`GET /api/v1/tenants/{id}/tier-history`；成员列表/归属树带 `tier` 字段 | `app/engine/commission.py`、`tenants.py` |
| 审计日志查询 | 超管全量（按 tenant/action 前缀过滤）；团队长看本租户（RLS）；推广员 403 | `GET /api/v1/platform/audit-logs`、`GET /api/v1/audit-logs` |
| 登录防爆破 | 同一 (用户名, IP) 在 `LOGIN_LOCK_MINUTES` 内失败达 `LOGIN_MAX_FAILURES` 次锁定，返回 429；成功清零；登录/认证查询用超管会话（登录前未知租户） | `POST /api/v1/auth/login` |
| 密码管理 | 新密码规则：长度 ≥ 8 且同时含字母与数字（改密、重置密码、建租户/建成员的初始密码均按此校验）。登录用户自助改密码（校验原密码、写审计 `auth.change_password`）；超管可重置任意租户账号、团队长只能重置本租户推广员（跨租户 404、写审计 `user.reset_password`）；三端顶栏「修改密码」弹窗，归属树/租户用户列表带「重置密码」 | `POST /api/v1/auth/change-password`、`GET /api/v1/tenants/{id}/users`、`PUT /api/v1/tenants/{id}/users/{user_id}/reset-password` |
| 测试期 RLS 全覆盖 | `conftest.reset_db` 每次重建表后重放 `001_rls.sql`：全部业务测试在 `forex_app` + RLS 下运行；`SET LOCAL` 改为 session 级 `set_config` 在每个事务 `after_begin` 重放（commit 不丢上下文） | `backend/tests/conftest.py`、`app/database.py` |
| 部署产物 | 多阶段 `backend/Dockerfile`（Node 构建前端 + Python 运行时，内置 `/frontend/dist`）；`docker-entrypoint.sh`（seed → migrate_rls → uvicorn）；`scripts/backup.sh`（pg_dump -Fc + openssl AES-256 + 日7/周4/月6 保留）与 `restore.sh`；`docs/部署文档.md` | `docker-compose.yml`、`scripts/` |

前端：风控页加同源聚类表与异常类型中文名；平台结算页加券商上报/差额列与「对账」弹窗；归属树加「等级」列与晋级历史表；总端新增「审计日志」页；打款页生成批次时提示异常。

## 平台接入目录（券商 / 交易所，步骤 1）

- **券商库 / 交易所库**：平台超管后台「接入管理」（`/admin/catalog`）维护：名称、编码（唯一、自动小写）、logo、官网、对接方式（券商：`mt5` / `pamm_api` / `csv` / `manual`；交易所：打款链 `TRC20` / `ERC20` / `BEP20`）、排序、启停、简介。
- **三端可见**：团队长端 `/tenant/catalog`、会员端 `/member/catalog`「券商与交易所」只读页；`GET /api/v1/catalog/brokers`、`GET /api/v1/catalog/exchanges` 任何已登录用户可读，只返回启用项（停用即隐藏）。
- **管理接口**（超管）：`GET/POST /api/v1/platform/brokers`、`PATCH/DELETE /api/v1/platform/brokers/{id}`，交易所同构 `/api/v1/platform/exchanges`；每次增改删写审计 `catalog.broker.*` / `catalog.exchange.*`。
- **与历史数据兼容**：结算单/交易账户的 `broker` 仍是字符串，前端改为接入目录下拉（可手输），历史数据无需迁移。
- **数据库**：`brokers` / `exchanges` 为平台级公共目录表（无 `tenant_id`），RLS 对 `forex_app` 只开放 `SELECT`（写入仅超管走 superuser）；`python -m app.seed_catalog` 幂等写入首批条目（EC Markets、德普 Doo Prime、山海证券 ZFX；交易所 Binance 币安），容器入口自动执行。
- **首批券商**：EC Markets、德普（Doo Prime）、山海证券（ZFX）——官网/简介为初始默认值，超管可在后台随时修改。

## 信号源（步骤 2）

- **超管后台「信号源管理」**（`/admin/signals`）：新增/编辑/删除、一键上架/下线；字段含名称、编号（唯一、自动小写）、状态（草稿/募集中/运行中/暂停/已下线）、所属券商（来自接入目录）、master 账户、PAMM 分享链接、提供方、策略类型、交易品种、风险等级、运行起始日、最低跟随金额、费用说明、简介/详细介绍/公告、标签、排序；业绩区块支持人工录入兜底。
- **上架规则**：非草稿状态必须绑定存在的券商并填写合法 `http(s)` PAMM 分享链接（否则 400）；草稿 / 已下线仅后台可见，团队长与会员只看得到 `raising / running / paused`。
- **信号源广场**：团队长端 `/tenant/signals`、会员端 `/member/signals`——卡片列表 + 筛选（券商 / 风险等级 / 状态 / 关键词），显示状态、风险、券商、策略、简介与业绩摘要（涨红跌绿）；卡片上有「查看详情」与「选择该信号源 ↗」（新窗口跳转券商 PAMM 分享链接）。
- **信号源详情**（`/signals/:id`，三端可用）：头部（logo、名称、状态、风险、券商、标签）+「选择该信号源（前往券商 PAMM ↗）」按钮；基本情况描述表（编号/提供方/所属券商/master 账户/策略类型/交易品种/运行起始日/最低跟随金额/费用说明/风险等级/状态/详细介绍/公告）；业绩表现卡片（人工录入或后续自动计算的收益率区间、最大回撤、胜率、运行天数、跟单人数/规模；尚未录入时显示占位）。
- **接口**：读 `GET /api/v1/catalog/signals`（支持 `broker_id` / `risk_level` / `status` / `q` 筛选）、`GET /api/v1/catalog/signals/{id}`；管理 `GET/POST /api/v1/platform/signals`、`PATCH/DELETE /api/v1/platform/signals/{id}`（超管，审计 `signal.*`）。
- **数据库**：`signal_sources` 为平台级表（无 `tenant_id`），RLS 仅授 `forex_app` SELECT；删除券商前若有信号源引用返回 409（可改为停用）。
- **匹配口径**：结算单 `broker` 去首尾空格、忽略大小写后等于信号源所属券商的**名称或编码**（如 `EC Markets` / `ecmarkets` 都认），且 `master_account` 去空格后相等；跨租户聚合。
- **业绩口径（步骤 3）**：基准资金 `base_capital`（默认 10000）——每期盈亏 = 匹配明细 `net_profit` 合计；收益率 = 盈亏 ÷ 基准资金 × 100%；近 N 月 = 以最新数据周期为终点往前 N 个自然月（含最新周期）盈亏合计 ÷ 基准资金；净值曲线 = 1 + 累计盈亏 ÷ 基准资金（每期节点 `{period, pnl, nav, return_pct}`）；最大回撤 = 净值峰值到谷底最大跌幅；胜率 = 盈利明细数 ÷ 非零明细数；运行天数 = `start_date`（未填则最早周期 1 号）到今天；跟单人数 = distinct 投资者账户数。
- **业绩自动计算（步骤 3，已实现）**：导入结算单 / CSV / connector 推送 / PAMM 推送成功后自动按「券商名称 + master 账户」跨租户聚合匹配信号源的业绩（`stats_source=auto`）；超管也可在「信号源管理」点「重算业绩」/「全部重算业绩」（`POST /api/v1/platform/signals/{id}/recompute-stats`、`POST /api/v1/platform/signals/recompute-stats`，审计 `signal.recompute*`）。无匹配流水时重算返回 400 且不改动现有人工业绩（兜底保留）；`stat_aum`（跟单规模）不做自动估算，保留人工填写。

## 信号源分成（步骤 4）

- **口径**：信号源分成 = 平台 20% 服务费 × 信号源分成比例。平台服务费 = 匹配结算流水的客户利润 × 20%（与平台结算单 `platform_share` 同口径，按租户分别计算再汇总）；比例 `platform_share_pct`（0~100，默认 0 = 不分成）在「信号源管理」按信号源配置、可随时调整；平台留存 = 平台服务费 − 信号源分成。**不动 60/20/20 封版拆分、团队计酬池、99% 封顶与月结单**，分成只记在平台账上、**线下结算**（不自动进打款批次）。
- **生成**：月结（`POST /api/v1/platform/periods/{period}/close` 或 `python -m app.close`）同步生成；也可在超管「信号源分成」页点「生成 / 刷新分成」（`POST /api/v1/platform/signal-shares/generate`，body `{"period":"YYYY-MM"}`）。仅对「已上架（raising/running/paused）+ 已绑券商 + 有 master 账户 + 分成比例 > 0」的信号源生成；按「券商名称或编码 + master 账户」跨租户匹配（同业绩口径）；亏损月按同一公式为负数（冲减）。
- **幂等与状态机**：每个（信号源, 周期）一行（`signal_shares`，唯一约束）；已标记「已线下结算」(`settled`) 的行重新生成时跳过不改；未结算行按最新数据/比例刷新；不再匹配的未结算行自动清理。`PATCH /api/v1/platform/signal-shares/{id}` `{"status":"settled","note":"…"}` 标记线下已结算 / `{"status":"accrued"}` 恢复未结算。
- **查询**：`GET /api/v1/platform/signal-shares?period=&status=&signal_id=`（超管），返回租户级明细 `details`（tenant_code / customer_profit / platform_fee / share_amount）；页面 `/admin/signal-shares`「信号源分成」含汇总卡片、租户明细展开、结算备注；审计 `signal_share.generate/settle/unsettle`。
- **约束**：同一「券商 + master 账户」只能绑定一个信号源（`POST/PATCH /platform/signals` 冲突返回 409；数据库部分唯一索引 `uq_signal_sources_broker_master` 兜底并发）；`signal_shares` 为平台级表，RLS 仅授 `forex_app` SELECT。

## 接入实例（步骤 5）：凭证后台化，connector 零配置拉取

- **接入实例**（`broker_connections`，租户隔离）：每一路真实对接一条记录 = 租户 + 券商 + master 账户 + 对接类型（`mt5` MT5 只读 / `pamm_api` PAMM API 推送）+ MT5 服务器 + 费率 `fee_rate` + 业绩费注释正则 / 投资者账号正则 / `deal_types` / `hwm_flag` + 备注 + 启停；同一「租户 + 券商 + master 账户」唯一（409）。
- **后台管理**（超管「接入管理 → 接入实例」，`/admin/catalog`）：`GET/POST /api/v1/platform/connections`、`PATCH/DELETE /api/v1/platform/connections/{id}`、`POST /api/v1/platform/connections/{id}/rotate-key`；创建时可勾选「同时签发 API Key」，轮换密钥立即吊销旧 Key，两者明文只回一次；删除实例自动吊销绑定凭证；审计 `connection.create/update/delete/rotate_key`。
- **connector 零配置**：本机 `config.toml` 只留 `[mt5] terminal_path`、`password_env` 与 `[push] api_base_url / api_key_env / use_server_config = true`；启动时调 `GET /api/v1/connector/config`（`X-API-Key`）拉取券商名、master 账户（同时用于 MT5 登录号）、`mt5.server`、费率与识别规则。凭证未绑定实例返回 404，实例停用返回 403；旧配置（不写券商/master）保持兼容。
- **健康状态**：`broker_connections.last_seen_at`（connector `check` / `whoami` / `config` 访问即刷新）、`last_push_at` + `last_push_period`（成功推送非重复周期刷新）；`tenant_api_credentials.last_used_at` 同步记录最近使用；后台按「在线（24h 内）/ 离线 / 未连接 / 已停用」展示。
- **密钥安全**：API Key 只存 sha256 哈希与前缀；`PAMM API` 实例走同一套凭证鉴权（`whoami` 返回 `pamm_api` 来源）；`GET /api/v1/connector/config` 对 `pamm_api` 实例同样可用。
- **租户交易所配置巡检**：`GET /api/v1/platform/exchange-configs`（超管只读）列出各租户交易所提币配置，API Key 只显示掩码，不返回密文与明文。

## 前端三端（同一套 SPA，按角色自动切换菜单）

| 角色 | 登录后进入 | 页面 |
|---|---|---|
| 平台超管 | 总端 `/admin/tenants` | 租户管理（新建/停用）、全局台账、平台结算（含月结）、平台参数模板、跨租户风控（扫描/解除/没收）、全局报表 |
| 团队长 | 子端 `/tenant/overview` | 子端概览、归属树（发展成员）、交易账户、结算接入（明细/调整项/CSV/计算）、结算台账、USDT 打款（地址+批次+执行）、计酬参数 |
| 推广员 | 成员端 `/member/ledger` | 我的账单、我的团队（发展直推）、收款地址、我的账户 |

- 技术：Vue 3 + Vue Router + Element Plus + Axios，Vite 构建；生产包由 FastAPI 托管（SPA 兜底路由）。
- 权限：路由守卫按角色分流，菜单只显示本角色页面；后端仍按租户/角色二次校验。
- 金额展示统一走 `fmt()`，不出现科学计数法。

### 浏览器端到端验证记录（2026-12-28）

用内置浏览器实测：超管登录 → 新建租户「验收团队A / e2e-a」出现在列表 → 团队长登录看到生效参数表（L1~L10、匹配 10%、封顶 99%）→ 归属树发展成员 e2e_m1 → 结算接入用 CSV 导入业绩费 1000 → 点「计算本期佣金」显示「池子 1,000｜级差 180｜匹配 0｜应付 180｜残差 820」→ 台账出现月结单 → 打款页生成批次 #1（首笔试付 10）→ 确认执行 → 状态变「已执行」→ 推广员登录看到四个页面，控制台 0 报错。

## 测试

```
后端：140 passed  （规则引擎 16 + 隔离 3 + 验收 4 + connector 推送 4 + 打款三通道 7 + 二期 6 + RLS 隔离 6 + 三期 6 + 四期 9 + 审计修复回归 19 + 密码管理 17 + 打磨回归 13 + 上线加固 9 + 接入目录 3 + 信号源 3 + 信号源业绩 2 + 信号源分成 3 + 接入实例 3 + 信号源 RLS 写策略 7）
  └ 审计修复回归 19 = test_audit_fixes.py 6（F1–F5）+ test_audit_f6_f14.py 13（F6–F14）
connector：33 passed  （解析器 6 + 配置 8 + 客户端 6 + MT5 读取层 9 + CLI 4）
wallet_signer：4 passed  （calldata 编码 + 构造签名回验 + gas 估算兜底 + gasPrice 缓冲）
```

- `tests/test_phase2.py`：**二期**——跨租户账户扫描与解除、没收冻结周期并拦截重算、已打款周期拒绝没收、月结全自动与幂等、全局报表数字、动态压缩、connector 推送自动计算。
- `tests/test_phase3.py`：**三期**——PAMM connector 推送/幂等/与 MT5 源隔离、Silver 解锁第 11 代（费率 2%）、Gold 领导奖池（5% 平分、月结单与汇总单列）、默认关闭不产生领导奖池、租户配额超限 402、租户与全局用量。
- `tests/test_polish.py`：**打磨回归**（13 项）——cascade 对账差额回退 pending、热钱包批次被没收作废明细后的收口、取消批次与执行并发防丢失更新、CSV 导入 BOM、超长 broker/tx_ref 422、建租户/建成员初始密码强度校验；动态压缩重编号、并发 external_ref 幂等、并发建租户 409、TRC20 地址大小写敏感聚类、平台模板结构校验、登录失败计数容量上限、report/cancel 批次级锁。
- `tests/test_catalog.py`：**接入目录**（3 项）——超管增删改券商/交易所（编码自动小写、Duplicate 409）、启停后三端目录隐藏、团队长/推广员只读可见但管理接口 403、审计日志 `catalog.*` 留痕、参数校验（对接方式/打款链/官网/编码）、RLS 下 `forex_app` 对目录表只读（INSERT 被拒）。
- `tests/test_signals.py`：**信号源**（3 项）——超管建草稿（三端不可见）→ 上架要求（必须选券商 + PAMM 链接，校验 400）→ 上架后团队长/会员可见列表与详情、筛选（券商/风险/关键词/状态）、人工业绩（stats_source=manual）→ 下线隐藏、恢复可见；编号重复 409、非法 PAMM 链接/编码/风险/日期/胜率 422、券商下有信号源禁止删除 409；审计 `signal.*`；RLS 下 `forex_app` 对 `signal_sources` 只读。
- `tests/test_signal_stats.py`：**信号源业绩自动计算**（2 项）——纯函数口径（收益率/近 1/3/6/12 月/净值曲线/最大回撤/胜率/运行天数）；结算流水导入后自动刷新匹配信号源（券商名 + master 账户，跨租户）、不同 master/券商不影响；人工录入兜底（无流水时重算 400 且不改动）；单条/全量重算权限（超管 200、团队长/会员 403）与审计 `signal.recompute*`。
- `tests/test_signal_shares.py`：**信号源分成**（3 项）——生成/刷新（按租户明细、客户利润 × 20% × 分成比例）、幂等、比例可调后重算、已结算行跳过、恢复未结算、下线清理未结算行；月结 `periods/{period}/close` 联动生成且平台 20% 结算单口径不变；分成比例 0~100 校验、唯一绑定（同券商 + master 只能绑一个信号源 → 409）；审计 `signal_share.*`；RLS 下 `forex_app` 对 `signal_shares` 只读。
- `tests/test_launch_hardening.py`：**上线加固**（9 项）——非开发环境默认关闭 `/docs` `/openapi.json`（`DOCS_ENABLED=1` 可开）、生产必填合法 Fernet `PAYOUT_ENC_KEY` 与 `DATABASE_URL`/`DATABASE_APP_URL`/`JWT_SECRET`、安全响应头（nosniff/DENY/no-referrer/`/api/*` no-store）、请求体 5 MiB 上限（Content-Length 与 chunked 均 413）、输入长度/条数边界、未捕获异常通用 500、seed 生产环境不回落默认口令。
- `tests/test_phase4.py`：**四期**——异常检测纯函数（集中/复用/突增阈值）、批次异常落旗标且不置 suspect、风控扫描含打款异常、cascade 对账（差额/一致/禁用直接 paid/escrow 拒绝）、同源聚类、晋级历史与去重、审计日志（超管/团队长/推广员 403）、登录 5 次失败锁定 429 与清空、经 Cloudflare 隧道时锁定键取 `CF-Connecting-IP`（回环对端才采信，防伪造）。
- `tests/test_audit_fixes.py`：**审计 F1–F5 回归**——部分打款批次不可取消、failed 明细占额度并阻止重复建批、取消批次释放额度且不可重试、负调整重算幂等、平台规则模板对租户计算生效、未取消批次阻止重算。
- `tests/test_audit_f6_f14.py`：**审计 F6–F14 回归**——改回当前地址清 pending、租户覆盖高级字段校验、地址格式与链校验、forfeit 作废草稿批次并阻止执行、并发建批/执行/计算串行化、broker 维度标记 paid、非 dev 环境 JWT_SECRET 必填、同链同地址冲突识别、配额下限、重名并发 409。

- `tests/test_password_management.py`：**密码管理**——新密码规则（≥8 位且同时含字母与数字）、登录用户自助改密码（校验原密码、写审计 `auth.change_password`）、超管可重置任意租户账号 / 团队长仅能重置本租户推广员（跨租户 404、写审计 `user.reset_password`）、租户用户列表权限、归属树带 `user_id`。
- `tests/test_engine.py`：级差表合计 90%、门控（1 人 2 代 / 2 人 4 代 / 3 人 6 代）、亏损月、匹配 10% 且不递归、99% 封顶、回冲结转不为负、租户覆盖校验、深合并。
- `tests/test_isolation.py`：双租户互不可见、停用租户被拦、推广员只看自己。
- `tests/test_acceptance.py`：**一期验收**——两个测试租户各自录入结算单、各自算酬互不可见、打款批次（含首笔试付与余款）、总端全可见、平台结算；多券商合并 + 回冲结转；CSV 导入 + 租户覆盖；地址冷静期 + 同源识别。

## 已知说明

- PAMM API connector 是推送端点（`POST /api/v1/pamm/settlements`），尚未对接具体券商的 PAMM API（券商 PAMM 就绪后按其字段映射推入即可，复用同一套 schema）；晋级机制与计费配额默认关闭 / 仅留位（`tier_enabled=false`、`billing_plan` 仅记录与配额校验，不做实际扣费）。
- MT5 connector 的读取层（`mt5_reader.py`）已有 mock 单测（5 项）、`windows/register_task.ps1` 计划任务脚本已在 Windows 实机实测注册与卸载；真实在线联调已通过（2026-12-30，Exness-MT5Trial5 试玩账号 278173350）：`read_master_deals` 实读 `history_deals_get`（1 条余额类入账，`D-trial-USD-…` 演示入账 10000）→ 解析 → `push` 推送本机主系统（结算单 #4、明细 1 条、周期汇总 `pool_total=10000`）→ 重复推送幂等跳过；默认 `comment_regex` 不匹配该演示入账属预期（真实 PAMM 业绩费注释为 performance/profit fee/pamm/业绩费，按券商注释格式调 `comment_regex` / `investor_login_regex` 即可）。
- 租户隔离双保险：应用层每条查询带 `tenant_id` 过滤 + PostgreSQL RLS 行级安全（24 张表启用 RLS、共 26 条策略含 `rule_configs_platform_template_read`、`brokers_read_all`、`exchanges_read_all`、`signal_sources_read_all`、`signal_shares_read_all`、`broker_connections_isolation`，`forex_app` 角色受 RLS 策略约束，即使应用代码漏了 WHERE，数据库层也会拦截跨租户访问）；`cd backend && python -m app.migrate_rls` 启用；测试里全部在 RLS 生效下运行（此前默认只有 `test_rls.py` 生效，已修）。跨租户检测（同地址识别、用户名查重）显式走超管会话。
- 交易所通道目前只对接了 Binance（`EXCHANGE_BASE_URL` 可改指向测试网/网关），**Binance 经本机出口被地域限制（HTTP 451）且本机无 API Key，尚未对真实交易所验证**（2026-12-29 实测）；`wallet_signer` 的 EVM 签名已在假 RPC、本地真实 EVM（eth-tester/py-evm）与 **Sepolia 真实网络**验证，Sepolia 上完成过一笔真实 LINK 转账（`0x6acfdcda…e25d`，回执 status=1）。
- 部署前务必设置 `PAYOUT_ENC_KEY`（Fernet 密钥，生成：`python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"`）；它丢失后库里的交易所凭证无法解密，只能重新配置。
- 部署产物已在本地验证：`scripts/backup.sh`（备份自检 PGDMP、108KB 含全部表）→ 删表破坏 → `scripts/restore.sh` 恢复后 21 张表、20 条 RLS 策略（当时数值；接入目录/信号源/接入实例上线后现为 26 张表、26 条策略）、admin 均回来；`docker compose up --build` 部署演练已走通（192.7s 构建，seed → migrate_rls → uvicorn、`/health`、前端、最小闭环、RLS 直连、备份恢复均通过），`migrate_rls` 重复执行幂等（exit 0，20 条策略）。
- 登录防爆破计数是进程内内存计数（单 worker 够用；多 worker 时各自计数，重启清零）；计数表容量上限 10000（超限先清过期键再丢最早插入）。
- 生产环境（`APP_ENV=production`）默认关闭 API 文档 `/docs` `/redoc` `/openapi.json`，确需开启在 `backend/.env` 设 `DOCS_ENABLED=1`；启动强制校验 `DATABASE_URL` / `DATABASE_APP_URL`（缺了 RLS 会静默回落 superuser）/ `JWT_SECRET` / 合法 Fernet `PAYOUT_ENC_KEY`，`seed` 在非开发环境必须显式提供合规 `ADMIN_PASSWORD`。请求体上限默认 5 MiB（`MAX_BODY_BYTES` 可调）。
- 自动备份：本机计划任务 `ForexBackup`（每日 03:15，脚本 `scripts/local-backup.ps1`，口令在本机 `%USERPROFILE%\.capy\work\updusk_backup_pass.txt` 与用户环境变量 `BACKUP_PASSPHRASE`，备份在 `backups/`，已恢复演练）；R2 异地备份已打通（API token `updusk-r2-backup` + rclone remote `r2updusk`，加密备份自动上传 `updusk-backups/forex/`，见 `docs/Cloudflare部署方案.md` §8.3）。
- 上线检查清单见 [`docs/上线检查清单.md`](docs/上线检查清单.md)。
- 项目交接总览见 [`docs/交接文档.md`](docs/交接文档.md)（架构、部署发布、测试方法、密钥位置、操作手册、已知限制与接手清单）。
- 合规四条与《风险与边界》见方案文档第六、十章。
