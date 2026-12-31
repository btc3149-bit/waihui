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

## 本机联调（不连 MT5）

解析器和推送客户端不依赖 MT5，可直接测：

```bash
cd connector
python -m pytest -q
python -m mt5_connector push --config /path/config.toml --input tests/fixtures/deals_sample.json --period 2026-11 --dry-run
```
