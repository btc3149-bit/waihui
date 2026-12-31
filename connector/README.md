# MT5 只读 connector（Windows VPS 专用）

把 master 账户的 PAMM 业绩费入账流水识别出来，转成统一结算单，**推**到主系统。
只读（`history_deals_get`），不交易、不转账、不需要主系统对公网开任何入站端口。

```
Windows VPS（1C2G）
  MT5 客户端（多券商 = 多个终端/多个配置）
    └─ python -m mt5_connector push  ──HTTPS + X-API-Key──▶  主 VPS  /api/v1/connector/settlements
                                                              （幂等：external_ref = mt5:<broker>:<master>:<period>）
```

## 1. 在 Windows VPS 上安装

```powershell
# Python 3.11+，然后：
cd C:\forex-connector
pip install -r requirements.txt     # 只会装 MetaTrader5（仅 Windows）
```

把 `mt5_connector/` 整个目录拷过去（或直接拷整个 `connector/`）。

## 2. 拿 API 凭证（平台签发，可随时吊销）

1. 超管登录总端 → 租户管理 → 该团队长 → 「签发 API 凭证」，**明文只显示一次**，立即保存。
2. 凭证丢了就重新签发，旧的可吊销。

## 3. 配置

推荐**后台接入实例模式**（步骤 5）：超管在总端「接入管理 → 接入实例」登记券商 / master 账户 / 服务器 / 费率 / 正则并签发 API Key，connector 本机只配终端路径与 `use_server_config = true`，启动时调 `GET /api/v1/connector/config` 自动拉取，换券商/改费率不必再改 VPS 上的配置：

```toml
[mt5]
terminal_path = 'C:\Program Files\MetaTrader 5\terminal64.exe'
password_env = 'MT5_MASTER_PASSWORD'

[push]
api_base_url = 'https://updusk.com'
api_key_env = 'FOREX_CONNECTOR_API_KEY'
use_server_config = true
```

也可以继续用传统本地配置（不写 `use_server_config`，则在 `config.toml` 里填 `broker` / `master_account` / 正则）。**密码和 API Key 不写进文件**，只放环境变量：

```powershell
setx MT5_MASTER_PASSWORD "master账户密码"
setx FOREX_CONNECTOR_API_KEY "fx_xxxxx"
```

> **密码环境变量可以省略**：`MT5_MASTER_PASSWORD` 未设置时，connector 不传任何凭据，只**附着**到终端里当前已登录的账户（MT5 终端勾选「保存密码」并人工登录好即可），并校验终端登录号 / 服务器与后台实例一致（不一致直接报错退出，不会读错账户）。这样 VPS 上连密码环境变量都不需要落盘；适合 7×24 在线、终端常驻登录的机器。
> 注意：给了密码就会按 login/password/server 走正式登录，密码错误会打断终端当前会话——**不要在已登录终端上试错密码**；密码不对时请清空该环境变量改用附着模式。

## 4. 先自检再推送

```powershell
# 1) 凭证与连通性（不连 MT5）
python -m mt5_connector check --config config.toml

# 2) 只看结算单，不推送
python -m mt5_connector push --config config.toml --period 2026-11 --dry-run

# 3) 正式推送（auto = 上一个自然月）
python -m mt5_connector push --config config.toml --period auto

# 4) 重复推送同一周期：幂等，返回"已存在，跳过"
```

前提：投资者账户已在子端「交易账户」挂到成员名下（`broker + 账户号`）。connector 只带账户号，
主系统按挂载关系解析归属；有未挂载账户时整单拒绝（400，不会把钱记错人）。

## 5. 定时任务（每日 02:00 跑上月）

`--period auto` 取上一个自然月，每日运行靠幂等跳过已推送的周期；券商晚入账时后续日期会自动补上。

```powershell
powershell -ExecutionPolicy Bypass -File windows\register_task.ps1 -ConnectorDir C:\forex-connector
```

脚本要求 `ConnectorDir` 下已有 `mt5_connector\` 和 `config.toml`，注册前用 `Get-Command` 解析 Python 绝对路径
（计划任务不继承当前终端的 PATH）。注册任务的账户需要有创建计划任务的权限（通常为管理员 PowerShell）。
`setx` 设置的环境变量对已缓存的计划任务进程不一定立即生效，首次运行前请重新登录或重启 Task Scheduler 服务。
默认注册为当前用户的交互式登录（Interactive）任务，VPS 需保持该用户已登录；需要注销后仍运行时，请在管理员 PowerShell 中用 `-User` / `-RunLevel` 另行注册。

## 6. 识别规则（可调，不必改代码）

- `deal_types = [2]`：只认 `DEAL_TYPE_BALANCE`（余额类操作）
- `comment_regex`：成交注释/外部单号里必须出现业绩费关键词（默认 performance / profit fee / pamm / 业绩费）
- `investor_login_regex`：从注释/外部单号里提取投资者账号（默认连续 5 位以上数字）
- `fee_rate`：业绩费率，`净利润 = 业绩费 / fee_rate`（默认 0.20）
- 负数/零金额、非余额类成交、识别不出账号的入账一律跳过并在日志里报告

不同券商注释格式不一样时，只改 `config.toml` 的正则即可，核心系统不动。

> 时区提示：MT5 的 `history_deals_get` 起止时间按券商服务器时间解释（多数券商为 UTC+2/+3），
> 与本机时区可能相差数小时，月初/月末边界附近的入账可能落入相邻周期的查询窗口；
> 若对账出现跨月差异，请核对券商服务器时区偏移。

## 真实在线联调（2026-12-30，Windows 实机）

- 账号：Exness 试玩（`Exness-MT5Trial5`）；`MetaTrader5` 5.0.6231；`terminal_path` 指向已登录的 MT5 终端。
- 链路：`read_master_deals` 实读 `history_deals_get`（1 条余额类入账）→ `build_settlement` 解析 → `push` 推送主系统（结算单入库）→ 重复推送幂等跳过；未挂载账户整单 400 拒绝。
- 说明：试玩账号只有开户赠金入账（注释 `D-trial-USD-…`），默认 `comment_regex` 不匹配属预期；真实 PAMM 业绩费注释才入账。

## 零配置真机联调（2026-12-31，Windows 实机）

「建实例 → `use_server_config` 拉配置 → 真机推送」全链路走过一遍（隔离库 `forex_e2e`，用完已删除，生产库未写入）：

1. 超管 API：建券商 `Exness` → 建租户/团队长 → 建会员并挂交易账户 → `POST /platform/connections` 建接入实例并 `issue_key`（拿一次性 `fx_…` Key）。
2. connector 本地只剩 `terminal_path` + `use_server_config = true`（`broker` / `master` / 费率 / 正则 / 服务器都不在本地）：`check` 拉 `/connector/config` 得到实例名 `Exness 试玩 master 278173354` 并 `whoami` 正常。
3. `push --dry-run`：实读 `history_deals_get` 扫 55 条成交，识别 1 条业绩费入账（试玩赠金 `D-trial-USD-cbb7c1a8e86041`，10000 USD），`net_profit = 10000 / 0.2 = 50000`。
4. `push`：结算单入库（`source=mt5`，`external_ref=mt5:Exness:278173354:2026-12`），明细 1 条；自动算周期池子 10000 → 级差 1800 → 残差 8200。
5. 重推同一周期：`该周期结算单已存在（#1），幂等跳过`。
6. 健康字段：`broker_connections.last_seen_at` / `last_push_at` / `last_push_period=2026-12` 均已刷新。

要点：试玩号只有赠金入账，联调时接入实例的 `comment_regex = (?i)D-trial`、`investor_login_regex = ([0-9a-f]{8,})` 把赠金流水映射成「投资者账户」；真实 PAMM 业绩费注释按券商实际格式配正则即可。
本次用的是终端**附着模式**（不设 `MT5_MASTER_PASSWORD`，终端已人工登录，附后校验 login/server 一致），见 §3 说明。

## 生产边缘实机联调（2026-12-31，Claude Code）

在**线上主系统 https://updusk.com** 上用真实试玩账号（`Exness-MT5Trial5` / `278173354`，终端 `C:\Program Files\MetaTrader 5b`，已登录，附着模式不设密码）复验零配置全链路，联调数据用完已精确清理（生产库恢复基线）：

1. 线上后台 API：临时券商 `Exness`（code `exness`）→ 临时租户 `mt5e2e` + 团队长 `mt5e2e_leader` → 会员 `mt5e2e_u1` → `POST /platform/connections` 建实例 `MT5E2E-Exness-278173354`（`mt5_server=Exness-MT5Trial5`、费率 0.20、`comment_regex=(?i)D-trial`、`investor_login_regex=([0-9a-f]{8,})`）并 `issue_key`。
2. connector 本机配置只留 `terminal_path` + `api_base_url=https://updusk.com` + `use_server_config = true`，API Key 只经环境变量传入：`check` 返回 `whoami`（租户 `mt5e2e`），并打印「已加载后台接入实例」。
3. `push --period 2026-12 --dry-run`：附着终端实读 55 条成交 → 识别 1 位投资者 `cbb7c1a8e86041`（赠金 `D-trial-USD-cbb7c1a8e86041`）→ 业绩费 10000、`net_profit=50000`。
4. 团队长 `POST /accounts` 挂载 `Exness / cbb7c1a8e86041` → 真实 `push` 成功：线上结算单 `#6`（`source=mt5`、`external_ref=mt5:Exness:278173354:2026-12`），自动算周期：池 10000 → 级差 1800 → 残差 8200，月结单 payable 1800。
5. 重推同周期返回「该周期结算单已存在（#6），幂等跳过」；`GET /platform/connections` 看到 `last_seen_at`、`last_push_at`、`last_push_period=2026-12` 均已刷新。
6. 清理：删除临时结算单/明细/计酬/结转/月结单/周期汇总、挂载账户、会员/团队长、接入实例（凭证吊销）、临时租户与券商、9 条审计；逐表核对生产库计数与最大 id 与联调前完全一致。

## 本机联调（不连 MT5）

解析器和推送客户端不依赖 MT5，可直接测：

```bash
cd connector
python -m pytest -q
python -m mt5_connector push --config /path/config.toml --input tests/fixtures/deals_sample.json --period 2026-11 --dry-run
```
