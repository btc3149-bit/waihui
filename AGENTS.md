# AGENTS.md · 外汇会员系统（EA 盈利分成 · 团队计酬 SaaS）

开工前先读 `docs/方案文档-v2.md`（封版拍板稿）与 `README.md`。

## 不可违反的硬约束

1. **金额全程 Decimal**：数据库 NUMERIC(20,8)，Python `decimal.Decimal`，禁用 float。
2. **租户隔离是资金级安全要求**：所有业务表带 `tenant_id`，任何查询必须带租户过滤；跨租户只能返回 404。隔离测试是一期验收硬性项。
3. **方案封版**：计酬参数（级差/门控/匹配/封顶）改动必须同步 `docs/` 并过单元测试；不得擅自改费率表。
4. **历史周期不重发**：已打款周期禁止重算；参数调整只影响新周期。
5. **无密钥入库**：任何 API Key、私钥、助记词不写进代码、文档、记忆。
6. **父节点锁定**：归属树不提供修改父节点的接口。
7. **打款护栏**：地址白名单、改址冷静期、首笔小额试付、负调整不追讨现金。
8. 结构性/治理性改动（改规则文档、部门、流程）先经糯糯同意。

## 开发约定

- 后端：`backend/app`（FastAPI + SQLAlchemy 2 + PostgreSQL）。
- 测试：`cd backend && DATABASE_URL=postgresql+psycopg2://forex:<pw>@127.0.0.1:55432/forex_test python -m pytest -q`（需要本地 PostgreSQL，见 README；`tests/conftest.py` 拒绝非 `*_test` 库并把 `DATABASE_APP_URL` 改写到测试库）。
- 测试租户/示例数据只在测试里建，不写生产库。
- 一次只做一件事：先跑测试再汇报，禁止「未验证说成已验证」。

## 目录

- `docs/` 方案文档（v1 历史、v2 拍板稿）
- `backend/app/` 应用代码
- `backend/migrations/` SQL 迁移（RLS）
- `backend/tests/` 测试（170 项）
- `scripts/` 备份/恢复脚本（backup.sh / restore.sh / local-backup.ps1）与 `scripts/e2e/` 浏览器端到端走查脚手架（隔离库 + Playwright）；部署说明在 `docs/部署文档.md`；上线检查清单 `docs/上线检查清单.md`
- `frontend/` 前端（Vue3 + Element Plus + Vite；三端按角色切换）
- `connector/` MT5 只读 connector（Windows VPS 专用；解析器与推送客户端跨平台可测）
- `wallet_signer/` 热钱包本地签名器（团队长本机运行；私钥只从环境变量/终端读，永不进服务器、不进文件）

## 打款三通道约定

- `manual` 导出 CSV + 确认单号；`exchange` 交易所提币 API（Binance，API Key/Secret 用 Fernet `PAYOUT_ENC_KEY` 加密存库、只写不读）；`hot_wallet` 本地签名（系统只下发未签名转账单 `intents`，签名与广播都在团队长本机）。
- 热钱包只支持 ERC20/BEP20，含 TRC20 的批次直接拒绝；`wallet_signer` 测试：`cd wallet_signer && python -m pytest -q`。

## 二期约定（模块 9~11）

- 风控：`POST /api/v1/platform/risk/scan` 跨租户扫描（同地址、同券商账户）；`PATCH /api/v1/platform/risk/flags/{id}` 处置（`dismiss` 解除嫌疑 / `forfeit` 没收该节点指定周期未打款佣金）。
- 没收：佣金明细 `status=forfeited`、月结单 `payable=0`、周期汇总 `payable_total` 扣减；已打款周期不可没收；含 forfeited 的周期禁止重算。
- 月结全自动：`POST /api/v1/platform/periods/{period}/close` 或 `cd backend && python -m app.close --period YYYY-MM`（供 cron）；connector 推送成功后自动计算该周期。
- 全局报表：`GET /api/v1/platform/reports/overview?period=YYYY-MM`；前端 `/admin/reports`。
- 测试：`cd backend && DATABASE_URL=.../forex_test python -m pytest -q`（179 项，含 RLS 6 项、三期 6 项、四期 9 项、审计修复回归 19 项、密码管理 17 项、打磨回归 13 项、上线加固 9 项、接入目录 3 项、信号源 3 项、信号源业绩 2 项、信号源分成 3 项、接入实例 3 项、信号源 RLS 写策略 8 项、会员自助上架 5 项、会员上架审核 7 项、信号广场 v1 6 项、信号广场治理 6 项、风险揭示与分成上限 5 项、历史业绩导入 8 项）。

## 多券商接入约定（采集开放、跟单收口，2027-01-02 拍板）

- 拍板稿：`docs/信号源-多券商接入-采集开放跟单收口-方案.md`（三口径：收入公式不变、比例不分档、榜单与分成解耦）。
- P2 立项（扩展采集面与转化）：`docs/P2-扩展采集面与转化-立项.md`（P2-1 漏斗埋点 → P2-2 cTrader → P2-3 MT4/MetaApi 等预算 → P2-4 Myfxbook 快照；外部依赖决策清单见立项 §8）。
- P2-1 已上线（2027-01-02，commit `49c13cf`）：`signal_events` append-only 埋点表（RLS 仅 SELECT+INSERT；唯一约束 signal+event+session_hash+day 幂等去重）；`POST /catalog/signals/events` 批量上报（≤50 条，session_id 只留 sha256 前 16 位，super_admin 直接跳过不落库）；`GET /platform/funnels?period=YYYY-MM` 漏斗（groups=partner/non_partner + totals，比率分母 0 取 0，纯函数 `engine/funnel.py`）；前端 `tracking.js` fire-and-forget（sendBeacon 语义用 fetch keepalive），广场曝光/详情访问/PAMM 跟单点击/非合作「合作开户咨询」点击四类事件；全局报表新增「转化漏斗」区块。super_admin 浏览永不计入漏斗。
- `Broker.is_partner`（默认 False）：合作券商才参与跟单分成；首批三家（ecmarkets/dooprime/zfx）为合作券商，新登记券商默认「仅业绩采集」。生产库已 ALTER 加列（后续新环境靠 create_all）。
- `generate_signal_shares` 跳过非合作券商（未结算行清理；is_partner 改回 true 后重新生成）；月结同步遵守。
- 目录投影：`_broker_brief` 带 `is_partner`；`_signal_out` 带 `followable`（绑定券商 is_partner）。前端：超管目录页合作/仅采集标记、广场「仅业绩展示」徽章、详情页非合作券商警示条 + PAMM 跟单按钮收口。
- 揭示书 `DISCLOSURE_VERSION="v2"`：增补第 6 条（业绩来源差异 / 导入采集业绩不构成平台认证 / 跟单以合作券商实时对账为准）；改文本必须升版本。
- 合规红线不做：按导入量收费、券商开户返佣、托管对赌；订阅费进法务意见书清单暂不做。

## 历史业绩导入认证约定（P2 批次 2，2027-01-02 上线）

- 留证表 `signal_import_statements`（append-only：RLS 对 forex_app 仅 SELECT+INSERT，REVOKE UPDATE/DELETE；唯一约束 signal_source_id+file_hash）。作者上传 CSV（表头必须 `period,net_profit`，可选 `deposit,withdrawal`，≤2MB）→ SHA256 留证 + 解析 + 防伪 → pending。
- 防伪三道：同信号同哈希 409 去重；重叠月与平台流水交叉比对（复用 signal_stats 口径，mismatch/ok/no_overlap/skipped 记入 anomalies）；异常检测（单月相对 base_capital >15%、月份断档、含出金提示）。
- 核验状态机（仅超管）：`POST /platform/import-statements/{id}/verify`（verified/rejected，驳回必填理由，重复处置 409）；核验后按留证行重算 `signal_sources.history_source`（none | imported_unverified | imported_verified）。**注意 `_recompute_history_source` 开头必须 `db.flush()`**（会话 autoflush=False，否则 SELECT 读不到同事务改动——曾致核验后徽章不变的真 bug）。
- 导入业绩永不进 settlements、不产生分成，只做展示徽章。`GET /my/signals/{id}/import-statements`（作者清单）、`GET /platform/import-statements?status=&signal_id=`（超管队列，带 signal_name/code/status）。
- 新秀榜豁免：board=new 且 history_source=imported_verified → `eligible(s, waive_periods_days=True)` 只豁免「≥2 期/≥60 天」；L2、stats_source=auto、回撤、stale 底线不豁免；规则页 `thresholds.new_show_waiver` 公示。
- 生产迁移已做：`signal_sources.history_source` ALTER + `signal_import_statements` create_all + migrate_rls（两策略）；后续新环境靠 create_all + migrate_rls。
- 测试：`tests/test_signal_import.py` 8 项（解析纯函数 3 + 上传/去重/校验 + 交叉比对 + 核验状态机 + 新秀榜豁免 + RLS append-only 5 项语义：无租户上下文 0 行 / 带上下文可读 / UPDATE 被拒）；全量 179 项。
- 前端：MySignals「历史业绩」弹窗（上传 + 清单 + 异常 chip）、广场/详情「历史导入 · 已核验/待核验」徽章、详情未核验警示条、治理页新页签「历史导入核验」（队列 + 通过/驳回）。e2e A2 断言 6 页签。

## 四期约定（运营加固）

- 打款异常报警：`app/payouts/anomaly.py`（纯函数 + 落旗标）。`POST /payouts/batches` 响应带 `anomalies`；`kind = payout_concentration / payout_address_reuse / payout_amount_spike`；**只建 RiskFlag，不置 suspect**（不影响活跃直推/门控）。阈值 `PAYOUT_CONCENTRATION_RATIO`(0.5)、`PAYOUT_SPIKE_MULTIPLE`(3)。`POST /platform/risk/scan` 会全量扫历史批次。
- cascade 对账：`POST /platform/settlements/{id}/reconcile` 登记券商上报；差额 0 → `reconciled`，有差额保持 `pending`；`route=cascade` 禁止 PATCH 为 `paid`。
- 同源聚类：`GET /platform/risk/clusters`（shared_address / cross_tenant_account 成组）。
- 晋级历史：`TierHistory` 表（在 RLS 迁移里）；`GET /tenants/{id}/tier-history`；tier 变化才记，同周期同结果不重复。
- 审计日志：`GET /platform/audit-logs`（超管，tenant_id/action 过滤）、`GET /audit-logs`（团队长本租户，RLS）。
- 登录防爆破：`auth.py` 内存计数（username+IP），`LOGIN_MAX_FAILURES`(5) / `LOGIN_LOCK_MINUTES`(15)；`reset_login_limits()` 清空（测试用）。
- 测试期 RLS：`conftest.reset_db` 每次 `create_all` 后重放 `001_rls.sql`，全部测试在 RLS 下跑；跨租户操作（同地址识别、用户名查重、登录/认证查用户）显式用 `AdminSessionLocal`/`get_admin_db`。
- 租户上下文：`set_tenant_context` 写 `session.info`，`after_begin` 事件在每个事务重放 `set_config('app.tenant_id', ..., true)`（commit 后不丢）。
- 部署：`backend/Dockerfile`（context 为仓库根，多阶段构建前端到 `/frontend/dist`）+ `docker-entrypoint.sh`（seed → migrate_rls → uvicorn）；`FOREX_APP_PASSWORD` 设 forex_app 角色密码；`seed` 已存在不改密码（`ADMIN_RESET_PASSWORD=1` 强制重置）。

## 三期约定（模块 12~13）

- PAMM API connector：`POST /api/v1/pamm/settlements`（`X-API-Key`，`source=pamm_api`，未带 `external_ref` 自动生成 `pamm:<broker>:<master>:<period>`）；`GET /api/v1/pamm/whoami`；入账后自动计算周期（同 MT5 connector）。
- 晋级机制：`MemberNode.tier`（Regular/Silver/Gold）+ `tier_qualified_amount`；`tier_enabled` 默认关闭。开启后按团队累计业绩（全历史、含自身与下线）自动评估，Silver/Gold 解锁 `tier_extra_rates` 的额外代数（L11~L15），`rate_bonus` 可选加成。
- 领导奖池：Gold 节点平分 `pool_total × leadership_pool_share`，台账 `kind=leadership`；月结单/周期汇总/全局报表单列 `leadership_total`；计入 99% 封顶。`tier_enabled=false` 时行为与二期一致。
- 计费留位：`Tenant.billing_plan`（free/pro/enterprise）、`max_members`、`max_nodes`；新建成员超配额 402；`GET /api/v1/tenants/{id}/usage`、`GET /api/v1/platform/usage`；`PATCH /api/v1/tenants/{id}` 可改配额。

## 审计修复约定（F1–F14）

- 并发锁：`app/locks.py` 的 `advisory_xact_lock` 按 `(租户, 周期)` 串行化批次创建/执行与周期计算；批次执行用条件更新抢占草稿状态。
- 打款状态机：同周期存在草稿批次时禁止新建；`failed` 明细仍占用可打款额度；批次含 `paid` 明细时禁止取消；取消批次释放 `pending`/`failed` 额度。
- 重算前置：周期有已打款/已没收佣金、未取消批次或未作废打款明细时拒绝重算；结转按周期顺序重放，重算幂等；若会改动后续已打款周期则拒绝。
- forfeit 没收：同时作废该周期关联的草稿打款批次与明细，并阻止后续执行。
- 校验与启动：地址按链校验格式（TRC20 / EVM，EVM 小写归一化判冲突）；租户覆盖扩展校验 tier 相关字段、`matching_rate` 与配额下限；非 dev 环境缺 `JWT_SECRET` 启动失败。

## RLS 加固约定

- 双引擎：`engine_admin`（superuser，DDL/迁移/超管路由，绕过 RLS）+ `engine`（`forex_app` 角色，团队长/推广员/connector，受 RLS 约束）。
- 迁移：`cd backend && python -m app.migrate_rls`（创建 `forex_app` 角色 + 24 张表 RLS 策略，共 26 条，含 tier_histories、`rule_configs_platform_template_read` 与 `broker_connections_isolation`；`001_rls.sql` 自带 `DROP POLICY IF EXISTS`，可重复执行）；回滚 `--revert`；设 `FOREX_APP_PASSWORD` 时会 `ALTER ROLE forex_app` 设密码。
- 应用连接配 `DATABASE_APP_URL=postgresql+psycopg2://forex_app:<FOREX_APP_PASSWORD>@host/db`（本机 `backend/.env` 已配）；未配时两个引擎都用 superuser，RLS 测试自动跳过。
- `get_db_with_tenant`（deps.py）在每条请求开始时 `SET LOCAL app.tenant_id`；超管路由用 `get_admin_db`（不设 tenant_id，绕过 RLS）。
- `tenant_api_credentials` 不启用 RLS（connector 认证表，查询时还没设租户上下文）。

## 上线加固约定

- 生产启动自检（`config.py`）：非开发环境必须显式 `DATABASE_URL`、`DATABASE_APP_URL`（缺了 RLS 静默失效）、`JWT_SECRET`、合法 Fernet `PAYOUT_ENC_KEY`；不满足直接 `RuntimeError` 启动失败。
- API 文档：`APP_ENV` 非 dev/development/local/test 时默认关闭 `/docs` `/redoc` `/openapi.json`（SPA fallback 对其 404），显式 `DOCS_ENABLED=1` 才开。
- 请求体上限 `MAX_BODY_BYTES`（默认 5 MiB）：`Content-Length` 超限或 chunked 实际字节超限 → 413 `{"detail":"请求体过大"}`。
- 安全响应头：`X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy`、`Permissions-Policy`；`/api/*` 加 `Cache-Control: no-store`；HTTPS（含 `X-Forwarded-Proto=https`）加 HSTS；未捕获异常只回 `{"detail":"服务器内部错误"}`，堆栈只写服务端日志。
- 输入边界：登录用户名 ≤64、口令 ≤128；CSV 导入 ≤2MB；结算单/connector 推送 `items`/`adjustments` ≤5000 条。
- `seed`：显式 `ADMIN_PASSWORD` 一律校验强度（≥8 且字母+数字）；非开发环境不回落默认口令。
- 接入目录（步骤 1）：`brokers` / `exchanges` 为平台级目录（无 `tenant_id`），RLS 仅 `SELECT` 给 `forex_app`（写入超管走 superuser）；读接口 `GET /catalog/brokers|exchanges`（已登录可见，只返回 `enabled`），管理接口 `/platform/brokers|exchanges`（超管，写审计 `catalog.broker.*` / `catalog.exchange.*`）；`python -m app.seed_catalog` 幂等写入首批条目（EC Markets / 德普 Doo Prime / 山海证券 ZFX；Binance）；结算/账户的 `broker` 仍是字符串，前端用目录 name 做下拉建议（可手输，兼容历史）。
- 信号源（步骤 2）：`signal_sources` 平台级表（无 `tenant_id`），RLS 仅 `SELECT` 给 `forex_app`；读接口 `GET /catalog/signals`（已登录可见，只暴露 `raising/running/paused`，支持 broker_id/risk_level/status/q 筛选）、`GET /catalog/signals/{id}`；管理接口 `/platform/signals`（超管 CRUD，审计 `signal.create/update/delete`）；非草稿必须绑定存在券商 + 合法 `http(s)` PAMM 链接；`master_account` 留给步骤 3 业绩聚合；`stat_*` / `stats_source`(none|manual|auto) / `equity_curve` 字段已预留，人工业绩录入即 `manual`；券商下有信号源时禁止删除券商（409）。
- 信号源业绩自动计算（步骤 3）：`app/engine/signal_stats.py`（纯函数 `compute_signal_stats` + `recompute_signal_stats` + `refresh_signal_stats_for_master`）；匹配口径 `lower(trim(Settlement.broker)) in (broker.name, broker.code) 且 trim(master_account) 相等`（跨租户，admin 会话）；导入成功后自动刷新（settlements import / import-csv / connector / pamm，失败只记日志不影响导入）；`POST /platform/signals/{id}/recompute-stats`、`POST /platform/signals/recompute-stats`（超管，审计 `signal.recompute*`）；无匹配流水返回 400、不改动人工业绩；`base_capital` 默认 10000（生产库已 ALTER 加列）；`stat_aum` 不自动估算。
- 信号源分成（步骤 4）：`app/engine/signal_shares.py`（`generate_signal_shares`）；`signal_shares` 平台级表（唯一约束 signal_source_id+period），RLS 仅 `forex_app` SELECT；`SignalSource.platform_share_pct`（0~100，生产库已 ALTER 加列）；口径 = 匹配流水客户利润 × 20% × 分成比例%（按租户分别算再汇总，亏损月为负；券商匹配同业绩：名称或编码）；仅「已上架 + 已绑券商 + 有 master + 比例>0」生成；已 `settled` 行跳过不改、未结算行刷新、失配未结算行清理；月结 `close_period` 同步生成；接口 `GET/POST /platform/signal-shares*`、`PATCH /platform/signal-shares/{id}`（超管，审计 `signal_share.*`）；同一「券商 + master」只能绑一个信号源（API 409 + 部分唯一索引 `uq_signal_sources_broker_master` 兜底）；`001_rls.sql` 末尾含旧库增量列 ALTER（`base_capital` / `platform_share_pct`，`ADD COLUMN IF NOT EXISTS` 幂等）。
- 接入实例（步骤 5）：`app/routers/connections.py` + `app/engine/connections.py`；`broker_connections` 租户隔离表（RLS `broker_connections_isolation`，唯一 `tenant_id+broker_id+master_account` 名为 `uq_conn_tenant_broker_master`）；超管接口 `GET/POST /platform/connections`、`PATCH/DELETE /platform/connections/{id}`、`POST /platform/connections/{id}/rotate-key`（审计 `connection.*`），创建可 `issue_key` 同时签发凭证（`fx_` 前缀，只存 sha256 + 前缀，明文只回一次），轮换/删除立即吊销旧凭证；`GET /platform/exchange-configs` 超管只读巡检租户交易所配置（只回掩码，不返回密钥）；connector 入口 `GET /connector/config`（`X-API-Key`，返回实例名/券商/master/`mt5_server`/费率/正则/deal_types/hwm_flag；未绑定 404、停用 403）；`whoami`/`config`/`check` 刷新 `broker_connections.last_seen_at` 与 `tenant_api_credentials.last_used_at`，非重复推送刷新 `last_push_at`/`last_push_period`；`001_rls.sql` 末尾 `ALTER TABLE tenant_api_credentials ADD COLUMN IF NOT EXISTS last_used_at TIMESTAMPTZ`；connector `use_server_config = true` 时从 `/connector/config` 合并券商/master/费率/正则并回填 MT5 登录号与服务器。
- 本机备份：`scripts/local-backup.ps1`（每日计划任务 `ForexBackup`；口令只在 `C:/Users/<user>/.capy/work/updusk_backup_pass.txt` 与用户环境变量 `BACKUP_PASSPHRASE`，不入库不打印；rclone remote `r2updusk` 存在时自动上传 R2）。

## 信号源会员自助上架（2027-01 起步 · P0 完成，P1 数据模型/审核状态机/广场 v1/治理表已落地）

- 归属列：`signal_sources.tenant_id`（NULL = 平台自营，仅超管维护）、`owner_user_id`。
- RLS 写策略：`signal_sources_tenant_write`（FOR ALL，`tenant_id IS NOT NULL AND app_tenant_matches(tenant_id)`）与 `signal_sources_read_all`（FOR SELECT USING(true)）**OR 叠加**：广场仍全表可见；租户会话只能写自己租户的行。`GRANT INSERT, UPDATE`，**故意不授 DELETE**（作者不得自删，只能下线/归档）。策略计数 25→**26 条**。
- 服务层第二道：会员写路由走 `get_db_with_tenant` + `assert_signal_owner`（越权一律 **404**）；`platform_share_pct` 等费率字段在会员写白名单外（平台审批设定）。
- 坑：`app_tenant_matches(NULL)` 在未设租户上下文时返回 true → 写策略必须显式写 `tenant_id IS NOT NULL`，否则忘了上下文的会话能改平台自营信号源。
- 会员端接口（P1 第一批，`app/routers/signals_member.py`）：`GET/POST /my/signals`、`GET/PATCH /my/signals/{id}`（仅团队长/推广员，走 `get_db_with_tenant`）。`code` 服务端生成 `m{tenant_id}-{hex6}`；`provider` 固定 `other`；`status` 一律 `draft`；输出在公共投影上补 `tenant_id/owner_user_id`。
- 会员入参白名单：`MemberSignalIn` / `MemberSignalPatch`（`extra="forbid"`）——传 `code/status/tenant_id/owner_user_id/platform_share_pct/stat_*/sort_order` → 422。只有 `status='draft'` 可编辑（上架后改 → 409）。
- 上架前提（§8 第 3 项）：`broker_id` 与 `master_account` 同时非空时必须有本租户 enabled 的 `broker_connections`，否则 400；`broker_id+master_account` 全局唯一，冲突 409 且文案不泄露对方编号/归属。
- 审核状态机（P1 第一批，`/my/signals/{id}/submit` + `/my/signals/{id}/status` + `/platform/signal-applications` + `/platform/signals/{id}/review|offline|restore`）：草稿（`review_status=none/rejected`）→ submit → `pending`（pending 期间不可编辑/不可重复提交）→ 超管 approve（`review_status=approved` + `status=running` + 广场可见）或 reject（必须写原因，仍是 draft 可改再提）；通过后作者可 pause / resume / offline，offline 后**不可自行恢复**（resume → 409，需重新提交审核）。未过审时 pause/resume/offline 一律 409。
- `signal_sources` 新列（全部带默认，存量平台信号自动落 `owner_kind=platform` / `review_status=approved` / `verification_level=L2` / `discoverable=true`）：`owner_kind`、`review_status`、`submitted_at`、`reviewed_at`、`reviewed_by`、`reject_reason`、`verification_level`、`discoverable`、`ea_declared`、`version`（每次动作 +1）、`stale_at`、`flags`。会员建草稿时写死 `owner_kind=member` / `review_status=none` / `verification_level=L0`。
- 新表 `signal_reviews`（append-only 留证）：`id/signal_source_id/tenant_id/action/actor_user_id/reason/snapshot JSON/created_at`。RLS 两条策略：`signal_reviews_isolation`（SELECT，`tenant_id IS NOT NULL AND app_tenant_matches(tenant_id)`）+ `signal_reviews_member_insert`（INSERT，`WITH CHECK` 限定 `action IN ('submit','pause','resume','offline')`）——租户会话**无法伪造 approve/reject/restore 记录**；`REVOKE UPDATE, DELETE`（超管审核动作走 superuser）。策略计数 26→**28 条**，RLS 表 24→**25 张**。
- 广场可见性：`/catalog/signals` 只列 `status IN (raising,running,paused) AND discoverable=true`；`discoverable=false` 为软隐藏（不进广场/榜单，直链仍可 200）。`_signal_out`（公共投影）**不再返回 `platform_share_pct`**，该字段只在 `_member_out`（作者本人）与 `_admin_out`（超管）里。
- 超管 `PATCH /platform/signals/{id}` 新增可改字段：`discoverable` / `verification_level`(L0~L3) / `ea_declared`(ea|manual|mixed) / `flags`；`review_status` 不走 PATCH（必须走 `/review` 状态机）。
- 广场 v1（P1 第二批，`routers/signals.py` + `engine/signal_board.py` + `engine/signal_guard.py`）：
  - `GET /catalog/signals`：新增 `verification_level` / `ea_declared` / `min_running_days` / `max_drawdown` 筛选；`sort=default|score|return|drawdown|new|running_days|followers`；`paged=true` → `{items,total,page,size}`（`page>=1`、`1<=size<=100`），**不传 paged 仍返回 list（旧前端兼容）**；非法 sort/页码 422。信号源是平台级小数据集，筛选走 SQL、排序与分页在内存完成。
  - `GET /catalog/signals/leaderboard?board=score|return|drawdown|new|profit&limit=20`：硬门槛（`verification_level>=L2` + `stats_source=auto` + `equity_curve` 期数>=2 + `stat_running_days>=60` + `stat_max_drawdown<=30` + 未 stale）+ status 公开 + discoverable=true 才进榜；综合分五因子（收益稳定性 .30 / 回撤控制 .25 / 成熟度 .15 / 验证等级 .15 / 跟单热度 .15）→ 0~100，任一期 `return_pct>15%` 判异常 → 分数 ×0.5；`new` 榜限运行 <180 天；`profit` 榜按 `SignalShare.customer_profit` 平台级聚合（不给 details）。返回值 `{board, board_label, rules_version, count, items:[…_signal_out + rank/score/abnormal/factors(+profit_total)]}`。
  - `GET /catalog/signals/rules`：公开规则 JSON（门槛/权重/验证等级/榜单/免责声明），**不含词库**。榜单与规则路由必须声明在 `/catalog/signals/{signal_id}` 之前。
  - `GET /my/signals/{id}/reviews`（作者审核时间轴，倒序）与 `GET /my/signals/{id}/shares`（**脱敏汇总**：totals + periods，**不含 `details`/`tenant_id`/`tenant_code`**）；两者先 `assert_signal_owner`，越权 404。
  - `GET /tenant/signals`（`require_tenant_leader`，本租户 `owner_kind=member` 只读；RLS 对 signal_sources 的 SELECT 是全表 `USING(true)`，**所以必须显式 `tenant_id == user.tenant_id` 过滤**；输出不含 `platform_share_pct`）。
  - 违禁词机审 `engine/signal_guard.py`（`find_banned_terms`，归一化=转小写+去空白，防「保 本」绕过）：会员 create / patch / submit 三处拦截 → 400 指出词；**词表不收「承诺收益/保证盈利」这类可否定表述的词**（合规文案「不承诺收益」不能误杀）。
- 治理表（P1 第三批起，6 张新表 → 全库 **33 表 / 31 RLS / 39 策略**）：
  - `member_verifications`（实名，§8 第 4 项）：`real_name_enc`/`id_no_enc` Fernet 加密（复用 `PAYOUT_ENC_KEY`，接口只回 `*_masked`：`张*` / `1101**********1234`）；`GET/POST /my/verification`、`GET /platform/verifications`、`POST /platform/verifications/{id}/review`。**提交审核前必须 `status='verified'`**（否则 400，受 `member_signal.require_verification` 开关控制）。RLS 只让租户会话写 `status='pending'` → **会员无法自我认证**（verified/rejected 只由超管 superuser 写）。
  - `signal_revisions`（append-only 留证）：草稿 patch 时写 `changed_fields` + `diff{old,new}` + 快照，`version` 递增；无变化不写。`GET /my/signals/{id}/revisions`、`GET /platform/signals/{id}/revisions`。RLS `REVOKE UPDATE, DELETE`。
  - `signal_reports`（举报，民法典 1197）：`POST /catalog/signals/{id}/report`（同人同信号未处置只能一条 → 409；不能举报自己的信号 → 400）；超管 `GET /platform/signal-reports`、`POST /platform/signal-reports/{id}/handle`（`dismiss` / `warn` 打 `flags=举报警告` / `offline` 下架 + `signal_reviews` 留证）。RLS 会员只能建 `status='open'`、无 UPDATE → 处置只走超管。
  - `signal_ratings`（评价）：`POST /catalog/signals/{id}/rating`（1~5 分）；**只有本租户有该 master 结算流水的成员可评**（`has_matched_flow` 用租户会话查 `settlements+settlement_items`，口径同 signal_stats）→ 否则 403；每人每信号一条（重复=更新）；公开 `GET /catalog/signals/{id}/ratings` 只回 `count/avg/匿名 items`（不含 user_id/tenant_id），广场列表/详情带 `rating`。
  - `platform_settings`（key/value JSON，白名单见 `engine/platform_settings.py`）：`member_signal.enabled`（会员上架总开关 = 合规熔断 G1，关掉后会员写接口全 403）、`member_signal.require_verification`、`member_signal.max_share_pct`（默认 50）、`member_signal.require_risk_ack`（默认开，G3）、`signal_guard.extra_terms`（机审追加词）；`GET /platform/settings`、`PUT /platform/settings/{key}`（超管，审计 `setting.update`）；RLS 全租户只读、`REVOKE INSERT/UPDATE/DELETE`。
  - `risk_disclosure_acks`（P1 第四批，合规缓解 G3）：`tenant_id/user_id/version(16)/ip(64)/created_at`，唯一 `(user_id, version)`，append-only（RLS 同租户 SELECT+INSERT，`REVOKE UPDATE, DELETE`）。文本与版本在 `engine/risk_disclosure.py`（`DISCLOSURE_VERSION="v1"`，改文本就升版本 → 旧确认失效）。
  - G3 闸门：`stats_unlocked(db, user)`（超管/无租户/开关关 → 放行；其余必须已确认当前版本）。`_signal_out(s, broker, unlocked=…)` 锁定态：`stats_locked=true`、`stats` 全 None、`has_stats=false`、`equity_curve=[]`、`pamm_url=""`、`stats_source="none"`；榜单锁定态只留 `rank`（`score/abnormal/factors/profit_total` 置 None/空），响应带 `stats_locked`。作用于 `/catalog/signals`（列表+详情）、`/catalog/signals/leaderboard`；`/my/signals*`（作者自己的）与 `/tenant/signals`（本租户团队长）不受限。前端进广场前必须先调 `POST /my/risk-disclosure/ack`。
  - 接口：`GET /my/risk-disclosure`（版本/条款/`acked`/`acked_at`/`required`）、`POST /my/risk-disclosure/ack {version}`（版本不符 409；幂等，保留首次时间与 IP；审计 `risk_disclosure.ack`）、`GET /platform/risk-disclosure-acks`（超管，`tenant_id/user_id/version` 过滤，合规取证）。
  - 分成上限（§8 第 6 项）：超管 PATCH 会员信号 `platform_share_pct` 超过 `member_signal.max_share_pct` → 422；平台自营信号不受限。
  - **生产库状态（2027-01-01 P1 第六批）**：`forex` 已 `create_all` + `python -m app.migrate_rls` → **33 表 / 31 RLS / 39 策略**；`signal_sources` P1 12 列齐全；实测 forex_app 角色（`current_user=forex_app`）可 SELECT、`UPDATE signal_reviews` 报 permission denied；迁移前备份 `backups/forex-20270101-162557.dump.enc`。
- **浏览器 E2E 回归（P1 第七批，2027-01-02 固化进 CI）**：`scripts/e2e/`（`run.py` 一键：`reset.py --no-fixtures` 建隔离库 → `serve.py` 8010 托管 `frontend/dist` → 等 `/health` → `fixtures.py` → `signal_walk.mjs` 55 步走查；`README.md`）；只对隔离库 `forex_ui_e2e_sig`；Playwright 1.65.1 是 `scripts/e2e/package.json` 的 devDependency（`npm ci` + `npx playwright install chromium`，`PW_NODE_MODULES` 仅作覆盖兜底）；`reset.py` 改用 psycopg2 直连 `DATABASE_URL` 的 `postgres` 库做 DROP/CREATE（不依赖 docker），`.env` 可选（CI 全走环境变量）；`.github/workflows/ci.yml` 新增 `e2e` job（postgres:15 服务 + 构建前端 + 装 Playwright + `python scripts/e2e/run.py`，`always()` 上传 `scripts/e2e/out/` 作 `e2e-report` artifact）；本机实测 55/55 通过、0 pageError、0 5xx、控制台仅 1 条预期 400（未实名提交）。产物目录 `scripts/e2e/out/` 已 gitignore。
- 前端（P1 第五批，`frontend/src`）：
  - **风险揭示全屏页** `/risk-disclosure`（`RiskDisclosure.vue`，不进侧栏布局；未 `acked` 时勾选后 `POST /my/risk-disclosure/ack`，带 `?redirect=` 回原页）。广场/详情未签时显示 `.lock-bar` 提示 + `stats_locked` 锁定态。
  - **广场** `/tenant/signals`、`/member/signals`（`SignalSquare.vue`）：三个页签「全部信号 / 榜单 / 规则」；列表走 `paged=true` 服务端分页（`size=12`）+ 券商/风险/状态/验证等级/排序/关键词筛选；榜单切 `board=score|return|drawdown|new|profit`；规则页渲染 `thresholds/score_weights/verification_levels/disclaimer`。
  - **我的信号** `/member/my-signals`（`views/member/MySignals.vue`，团队长/推广员）：实名提示条 · 新建/编辑草稿（白名单字段，不显示 code/分成比例）· 提交审核 · 暂停/恢复/下架 · 审核时间轴 · 脱敏分成汇总 · 修订 diff。**实名认证** `/member/verification`（`views/member/MyVerification.vue`）。
  - **详情页** `/signals/:id`（`SignalDetail.vue`）：锁定提示条 · 评价区（平均分/条目/1~5 星提交，仅非超管）· 举报弹窗（`spam/fraud/misleading/other`）。
  - **超管信号治理** `/admin/signal-governance`（`views/admin/SignalGovernance.vue`）：五个页签「上架审核 / 举报处置 / 实名审核 / 平台参数 / 风险揭示留痕」（`/platform/signal-applications` `/platform/signal-reports` `/platform/verifications` `/platform/settings` `/platform/risk-disclosure-acks`）。侧栏菜单已接（超管「运营」组；推广员/团队长「我的信号」「实名认证」）。
  - 验证只到 `npm run build` 通过（前端无单测）。
  - **P1 第六批补齐**：① 分步上架向导 —— `member/MySignals.vue` 新建/编辑改成 `el-steps` 三步「基础与绑定 → 展示与文案 → 规则与确认」，逐步校验（名称必填 / PAMM 必须 http(s) / 券商与 master 成对）、保存前全量校验回到第一个失败步骤、合规承诺勾选 + 汇总预览；② 团队长只读页 `/tenant/team-signals`（`views/tenant/TenantSignals.vue`，调 `GET /tenant/signals` + `GET /members` 映射作者名，4 个统计卡 + 审核/上架筛选 + 关键词 + 业绩列，**无任何写入口**）；侧栏团队长「总览与接入 → 团队信号」。
- 测试：`backend/tests/test_rls_signal_write.py`（8 项，DB 层）+ `backend/tests/test_signal_member.py`（5 项）+ `backend/tests/test_signal_review.py`（7 项，状态机+留痕+RLS）+ `backend/tests/test_signal_square.py`（6 项，分页/榜单/规则/脱敏分成/团队长只读/违禁词）+ `backend/tests/test_signal_governance.py`（6 项，实名/修订/举报/评价/平台参数）+ `backend/tests/test_risk_disclosure.py`（5 项，G3 锁定/勾选留痕/榜单脱敏/开关/分成上限）；后端合计 **170 项**。注意：广场相关测试的 `_setup` 要 `ack_disclosure(client, headers)`（conftest 助手），否则业绩数字是锁定态。
