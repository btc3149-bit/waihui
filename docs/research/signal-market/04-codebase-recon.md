# 04 · 代码基现状勘察（会员自助上架信号 · 只读盘点）

> 目标：为「会员自助上架信号源」做现状与约束盘点。
> 代码版本：`D:/WorkBuddy/外汇会员系统`，main，截止 2026-12-31（`ae2f5c1`）。
> 全部结论来自实际读文件，行号均为当前文件行号。**未修改任何文件。**

---

## 1. 现状功能清单（signal_sources 全量）

### 1.1 数据模型 `backend/app/models.py:402-449`

`SignalSource` 是**平台级表（无 `tenant_id`）**，注释即写明"仅平台超管上架/维护"（`models.py:403`）。

| 字段 | 行 | 类型 | 说明 |
|---|---|---|---|
| `id` | 411 | Integer PK | |
| `code` | 412 | String(40) **unique=True, nullable=False** | 全局唯一编号，`schemas.py:377` 正则 `^[a-z0-9][a-z0-9_-]*$`，`_v_sig_code` 强制 `strip().lower()`（`schemas.py:410-413`） |
| `name` | 413 | String(80) | |
| `status` | 414 | String(16) default `draft` | `draft｜raising｜running｜paused｜offline` |
| `broker_id` | 415 | FK `brokers.id` nullable, index | |
| `master_account` | 416 | String(64) default `""` | 业绩聚合键（步骤 3） |
| `pamm_url` | 417 | String(500) | 会员"选择"时外链跳转；`_check_url` 只允许 `http://`/`https://`（`schemas.py:228-231`） |
| `logo_url` | 418 | String(500) | 同上校验；**系统无任何上传接口**（全局 grep `UploadFile/File(` 为 0 命中） |
| `provider` | 419 | String(16) default `platform` | 枚举 `platform｜third_party｜other`（`schemas.py:383`）——**纯描述性字符串，无 FK** |
| `provider_name` | 420 | String(80) | 自由文本，无 FK |
| `strategy_type` | 421 | String(40) | |
| `symbols` | 422 | JSON list | ≤20 项（`schemas.py:428-431`） |
| `risk_level` | 423 | String(8) default `medium` | `low｜medium｜high` |
| `start_date` | 424 | String(10) | `YYYY-MM-DD` 文本，非 Date 列 |
| `min_follow_amount` | 425 | MONEY(NUMERIC(20,8)) | 0~1e9 |
| `fee_note` / `summary` | 426-427 | String(300) | |
| `description` / `notice` | 428-429 | Text | ≤4000 |
| `tags` | 430 | JSON list | ≤10 项 |
| `sort_order` | 431 | Integer | 列表权重 |
| `base_capital` | 432 | MONEY default 10000 | 业绩计算基准资金 |
| `platform_share_pct` | 433 | Numeric(8,4) default 0 | **占平台 20% 服务费的百分比**，0~100（`schemas.py:397`） |
| `stat_return_total/1m/3m/6m/12m` | 435-439 | Numeric(14,4) nullable | 收益率 % |
| `stat_max_drawdown` | 440 | Numeric(14,4) | 0~100 |
| `stat_win_rate` | 441 | Numeric(14,4) | 0~100 |
| `stat_running_days` | 442 | Integer | |
| `stat_followers` | 443 | Integer | 自动算 = distinct investor_account_no |
| `stat_aum` | 444 | MONEY | **永不自动估算**（`signal_stats.py:200`） |
| `stats_source` | 445 | String(16) default `none` | `none｜manual｜auto` |
| `stats_updated_at` | 446 | timestamptz | |
| `equity_curve` | 447 | JSON list | 净值曲线点数组 |
| `created_at` / `updated_at` | 448-449 | timestamptz | |

**没有的字段（关键）**：`tenant_id`、`owner_user_id`、`created_by`、`approved_by`、`approved_at`、`review_status`、`submitted_at`、`reject_reason`、`version`。

### 1.2 状态机

- 枚举定义：`schemas.py:355` `SIGNAL_STATUSES = ("draft","raising","running","paused","offline")`；`models.py:414` 注释。
- **公开可见集合**：`routers/signals.py:27` `PUBLIC_STATUSES = ("raising","running","paused")`。draft / offline 仅超管可见（`signals.py:3-4`、`154`、`184`）。
- 迁移规则（都在 `signals.py` 内，**没有独立状态机模块，没有 allowed-transitions 校验**）：
  - `draft → 任意非 draft` 要求：必须绑存在的券商 + 非空 `pamm_url` —— `_validate_signal_state`（`signals.py:114-126`），PATCH 时用"合并后状态"校验（`signals.py:241-246`）。
  - 任意状态 ↔ 任意状态都能 PATCH（含 `running → draft`、`offline → raising`），无审计之外的守卫。
- **不存在"审核状态"**：没有 `pending_review/approved/rejected`，`status` 是上架状态不是审核状态。

### 1.3 接口与权限（全部在 `backend/app/routers/signals.py`；路由前缀 `/api/v1`，注册见 `main.py:145`）

| 方法 | 路径 | 依赖 | 会话 | 行 |
|---|---|---|---|---|
| GET | `/catalog/signals` | `get_current_user`（**任意已登录**） | `get_admin_db`（**绕过 RLS**） | 145-174 |
| GET | `/catalog/signals/{id}` | `get_current_user` | `get_admin_db` | 177-187 |
| GET | `/platform/signals` | `require_super_admin` | `get_admin_db` | 193-197 |
| POST | `/platform/signals` | `require_super_admin` | `get_admin_db` | 200-221 |
| PATCH | `/platform/signals/{id}` | `require_super_admin` | `get_admin_db` | 224-265 |
| DELETE | `/platform/signals/{id}` | `require_super_admin` | `get_admin_db` | 268-280 |
| POST | `/platform/signals/recompute-stats` | `require_super_admin` | `get_admin_db` | 286-299 |
| POST | `/platform/signals/{id}/recompute-stats` | `require_super_admin` | `get_admin_db` | 302-318 |
| GET | `/platform/signal-shares` | `require_super_admin` | `get_admin_db` | 324-339 |
| POST | `/platform/signal-shares/generate` | `require_super_admin` | `get_admin_db` | 342-352 |
| PATCH | `/platform/signal-shares/{id}` | `require_super_admin` | `get_admin_db` | 355-379 |

要点：
- 读接口用 `get_admin_db` 是**刻意的**（平台级表无 tenant_id，注释 `signals.py:7`），但 note：`deps.py:63` 的注释说"超管路由不应用 get_db_with_tenant"，而 `/catalog/signals` 是**非超管的会员路由也用 placements 超管会话**——这是既有事实，新增自助写路径时容易照抄。
- 写操作全走"整行 `setattr`"（`signals.py:250-251`），无字段白名单二次校验（靠 `SignalPatch` 的类型注解）。
- 唯一性/冲突校验：`create` 先查 `code` 再 `_check_unique_binding`，flush 时 `IntegrityError` 兜底成**通用 409 文案**（`signals.py:216` 与 `259`：「信号源编号已存在，或该券商与 master 账户已绑定其他信号源」）——不区分具体撞了哪个约束。
- `_check_unique_binding`（`signals.py:129-139`）：只对 `broker_id is not None and master != ""` 生效，比对 `(broker_id, master_account)`，**不含租户/作者维度**。
- 删除保护：只有"存在分成台账"才 409（`signals.py:274-275`），没有"被会员上架申请引用"的保护。
- 券商删除保护：券商下有信号源禁止删除（`catalog.py:131-132`，409）。

### 1.4 业绩计算口径 `backend/app/engine/signal_stats.py`

**匹配规则（`_period_rows`，130-156）**：
```
func.lower(func.trim(Settlement.broker)).in_(broker_aliases(broker))
AND func.trim(Settlement.master_account) == master
```
- `broker_aliases`（120-127）= 券商 `name` 与 `code` 都小写 strip 后的集合（容忍"名称 or 编码"两种填法）。
- **跨租户聚合，无 tenant_id 过滤**（`AdminSessionLocal`，218）。
- **无 period 过滤** → 取该 master 的**全部历史周期**。

**指标公式（纯函数 `compute_signal_stats`，40-117）**：
| 指标 | 公式 | 行 |
|---|---|---|
| 每期盈亏 `pnl` | `Σ SettlementItem.net_profit`（group by period） | 134, 150 |
| 收益率 | `period_pnl / base_capital × 100` | 77, 108-112 |
| 近 N 月 | 以**最新有数据周期**为终点回溯 N 个自然月（含），`Σ pnl / base × 100` | 81-88 |
| 净值 `nav` | `1 + 累计盈亏 / base_capital` | 65 |
| 最大回撤 | 净值从峰值到谷底最大跌幅 % | 67-71 |
| 胜率 | `count(net_profit>0) / count(net_profit≠0) × 100` | 136-137, 92 |
| 运行天数 | 有 `start_date` 则 `start_date→today`；否则最早有流水周期的 1 号 | 94-105 |
| 跟单人数 | `count(distinct SettlementItem.investor_account_no)`（`_followers`） | 159-168 |
| AUM | **不自动算**，保留人工值（注释 201-202） | 200 |

- 精度：`PCT_Q=0.0001`、`NAV_Q=0.00000001`、`ROUND_HALF_UP`（27-32）；全程 `Decimal`。
- 写回：`recompute_signal_stats`（171-209）按顺序赋值 10 个 stat 字段 + `equity_curve` + `stats_source="auto"` + `stats_updated_at`；**无匹配流水时返回 `{"computed": False, "reason": ...}` 且完全不改现场**（177-187）。
- 无匹配时 API 单条重算会 `db.rollback()` + `400`（`signals.py:310-313`）；批量重算静默跳过（`signals.py:289-299`）。
- 触发点（grep 确认）：`settlements.py:191`（JSON 导入）、`settlements.py:238`（CSV 导入）、`connector.py:169`（MT5 推送）、`pamm_connector.py:131`（PAMM 推送）。包装函数 `refresh_signal_stats_for_master`（212-246）**自带 `AdminSessionLocal` + 全异常吞掉只打日志**（241-244），失败不影响导入。

**净值曲线来源**：唯一来源是 `equity_curve` JSON（`models.py:447`），由 `compute_signal_stats` 生成（72-79，每点 `{period, pnl, nav, return_pct}`）；前端 `SignalDetail.vue:85-134` 用手写 `<svg>` + `<polyline>` 画（`curve-svg` / `curve-base` 虚线 1.0 基准），**少于 2 个周期不画曲线**（`SignalDetail.vue:86`, `134`）。人工录的业绩**没有曲线**（`equity_curve` 默认为 `[]`）。

### 1.5 分成口径 `backend/app/engine/signal_shares.py`

- `SignalShare` 模型：`models.py:452-480`，平台级台账、**无 `tenant_id`**，唯一约束 `uq_signal_share_signal_period (signal_source_id, period)`（`models.py:461`）。
- 字段：`signal_code/signal_name`（冗余快照 465-466）、`broker_name`、`master_account`、`customer_profit`、`platform_fee`、`share_pct`、`share_amount`、`platform_retained`、`details`（按租户 JSON 明细）、`status`（`accrued｜settled`，476）、`settled_at`、`settled_note`。
- **公式**（`PLATFORM_RATE = Decimal("0.20")`，21 行；`_calc_details` 74-93）：
  ```
  per 租户: profit = q(Σ net_profit)              # q 到 6 位
            fee    = q(profit * 0.20)
            share  = q(fee * share_pct / 100)
  汇总:     customer_profit / platform_fee / share_amount = 各租户求和
            platform_retained = q(fee - share)
  ```
- **生成条件**（101-108）：`status in PUBLIC_STATUSES AND broker_id IS NOT NULL AND master_account != "" AND platform_share_pct > 0`。→ 草稿/下线/未绑券商/比例 0 都不生成。
- **幂等策略**（129-157）：`settled` 行跳过不动（`skipped: 已结算`）；未结算行刷新重写；**失配的未结算行直接 `db.delete`**（152-157）。
- 亏损月为负（模块 docstring 第 8 行），与平台结算口径一致。
- 触发点：`engine/close.py:92`（月结 `close_period` 同步生成）+ `signals.py:342-352`（手工生成）。
- **不进打款系统**：状态只有 `accrued→settled`（线下打款，`signals.py:355-379` 的 `PATCH` 只改状态+备注，不动金额）；`SignalShare` **没有收款人/payee 字段、没有地址、没有 `payout_batch_id`**。

### 1.6 RLS 策略（`backend/migrations/001_rls.sql`）

| 位置 | 内容 |
|---|---|
| 55-58 | `ALTER TABLE signal_sources / signal_shares ENABLE ROW LEVEL SECURITY` |
| 236-239 | `CREATE POLICY signal_sources_read_all ON signal_sources FOR SELECT TO forex_app USING (true)` |
| 241-244 | `CREATE POLICY signal_shares_read_all ON signal_shares FOR SELECT TO forex_app USING (true)` |
| 265-268 | `REVOKE INSERT, UPDATE, DELETE ON signal_sources / signal_shares FROM forex_app; GRANT SELECT ...`（双保险：REVOKE + 只有 SELECT 策略） |
| 271-272 | 旧库增量列 `ALTER TABLE signal_sources ADD COLUMN IF NOT EXISTS base_capital / platform_share_pct` |
| 274-275 | `CREATE UNIQUE INDEX uq_signal_sources_broker_master ON signal_sources (broker_id, master_account) WHERE broker_id IS NOT NULL AND master_account <> ''` |
| 已有 RLS 计数 | 24 张表 / 25 条策略（`交接文档.md:213-216`、`AGENTS.md:77`） |

**结论**：`forex_app` 对 `signal_sources` / `signal_shares` **只能 SELECT，写不进去**。所有写入必须走 superuser（`engine_admin` / `get_admin_db`）。测试已锁死这一事实：`tests/test_signals.py:170-186` 直接 `db.add(SignalSource(...))` + `pytest.raises(SQLAlchemyError)`。

### 1.7 前端页面

| 文件 | 行数 | 路由（`router.js`） | 角色 |
|---|---|---|---|
| `frontend/src/views/SignalSquare.vue` | 384 | `tenant/signals`（24）、`member/signals`（33） | `tenant_leader` / `promoter` |
| `frontend/src/views/SignalDetail.vue` | 574 | `signals/:id`（34） | 三角色通用 |
| `frontend/src/views/admin/Signals.vue` | 769 | `admin/signals`（14） | `super_admin` |
| `frontend/src/views/admin/SignalShares.vue` | 358 | `admin/signal-shares`（15） | `super_admin` |
| （对照）`admin/Catalog.vue` | 1108 | `admin/catalog`（13） | `super_admin`，`el-tabs`：券商 / 交易所 / 接入实例 |

- 广场：`SignalSquare.vue` 一次拉 `/catalog/signals` + `/catalog/brokers`（183），**前端本地过滤**券商/风险/状态/关键词（135-147），没有服务端分页（后端也无分页参数，`signals.py:145-153`）。卡片有「查看详情」+ 「选择该信号源 ↗」外链 `<a :href="s.pamm_url" target="_blank" rel="noopener noreferrer">`（95-105）。
- 详情：`SignalDetail.vue` 三端共用；净值曲线 SVG（85-134）；无"订阅/跟随"按钮，无作者信息区块（"提供方"就是 `provider_name` 纯文本）。
- 管理页 `admin/Signals.vue`：4 个 `StatTile`（20-52）、筛选条、`el-table` + 弹窗表单（`openForm()`）、「全部重算业绩」「重算业绩」按钮。**没有"待审核"队列 UI，没有作者列**。
- 菜单：`AppLayout.vue:130-158` 三套硬编码菜单数组（`MENUS`），`admin/signals`（132）、`admin/signal-shares`（133）、`tenant/signals`（144）、`member/signals`（155）。角色首页 `store.js:38` `ROLE_HOME`。

---

## 2. 角色与权限模型

### 2.1 角色枚举

`models.py:47` `User.role: String(20)` 注释 `super_admin | tenant_leader | promoter` —— **只有 3 种，没有"信号源作者/审核员/运营"等第四种角色**。
- `User.tenant_id` **可空**（`models.py:46`）：`super_admin` 为 NULL，`tenant_leader`/`promoter` 必填。
- `User.status`（51）`active` 在用；`Tenant.status`（33）`active|disabled`。`deps.py:33-38` 会同时校验 user.status 和 tenant.status。
- 密码强度 `validate_password_strength`（`members.py:56`）；用户名**全局唯一**（`users.username unique`，`models.py:48`，跨租户查重必须用 `AdminSessionLocal`，见 `members.py:69-76`）。

### 2.2 权限原语 `backend/app/deps.py`

| 符号 | 行 | 含义 |
|---|---|---|
| `get_current_user` | 17-39 | JWT → `User`，**用 `get_admin_db`**（登录前不知道租户）；校验 user.status + tenant.status |
| `require_roles(*roles)` | 42-48 | 简单 `user.role not in roles → 403 无权限` |
| `require_super_admin` | 51 | 只 `super_admin` |
| `require_tenant_leader` | 52 | 只 `tenant_leader` |
| `require_tenant_member` | 53 | `tenant_leader` + `promoter` |
| `get_db_with_tenant` | 56-70 | **受 RLS 约束**的会话，`set_tenant_context(db, user.tenant_id)` |
| `own_node_id` | 73-79 | 取 `MemberNode`（按 tenant_id + user_id），不存在 403 |
| `get_tenant_node` | 82-86 | 同租户校验，否则 404 |
| `audit` | 89-90 | 写 `AuditLog(tenant_id, actor_user_id, action, detail)` |

**没有任何细粒度权限（owner check / 资源级鉴权）原语**。现在的模式只有"角色 in 白名单"这一层；agent 需要 `can_edit_signal(user, signal)` 之类的检查时要从零写。

### 2.3 各角色当前能做什么（与信号相关的部分）

| 角色 | 能做 | 不能做 |
|---|---|---|
| `super_admin` | 信号源全 CRUD（`/platform/signals*`）、券商/交易所/接入实例 CRUD（`/platform/brokers*`, `/platform/connections*`）、分成台账读写（`/platform/signal-shares*`）、跨租户风控与报表、全量审计（`/platform/audit-logs`） | — |
| `tenant_leader` | 读广场 + 详情（`/catalog/signals*`）；本租户成员/账户/结算导入/台账/打款/参数（`members.py` 等）；本租户审计 `GET /audit-logs`（`routers/audit.py:11-12`，RLS 约束 + 显式 `tenant_id == user.tenant_id`） | 任何 `/platform/*`（403） |
| `promoter`（会员） | 读广场 + 详情；在自己的节点下发展直推（`members.py:59-63`，`parent_node_id != own` → 403）；读自己的账单/团队/地址/账户 | 任何写类业务接口；`/platform/*` 一律 403 |

### 2.4 MemberNode ↔ User 关系

- `MemberNode`（`models.py:55-69`）：`UNIQUE(tenant_id, user_id)`（59 行）→ **一人一节点**；`parent_id` 自引用 FK（64），注释明确"父节点注册时锁定不可变"（`deps.py`/`AGENTS.md` 硬约束 6，**没有改 parent 的接口**）；`suspect`（66，同源识别标记）、`tier`（67，Regular/Silver/Gold）、`tier_qualified_amount`（68）。
- `TradingAccount.member_node_id` → `MemberNode`（78）；`SettlementItem.member_node_id`（112）；`CommissionEntry.beneficiary_node_id` / `source_node_id`（155-156）。
- **`promoter` 是有真实 node 的**（`members.py:98` 建 user + node），超管的 node 不存在。

### 2.5 「会员即信号源作者」的身份关联字段 —— **明确没有**

逐条否证：
- `signal_sources` 无 `tenant_id`（`models.py:409-449` 全字段已列）。
- `signal_sources` 无 `owner_user_id` / `created_by` / `user_id` / `member_node_id`。
- `provider` 只是 3 值枚举字符串、`provider_name` 只是自由文本（`models.py:419-420`），**无 FK、无唯一性、可指向任何人**。
- `users` 无 `signal_source_id`（`models.py:42-52`）。
- `member_nodes` 无信号相关列（`models.py:55-69`）。
- `signal_shares` 无 payee/收款人（`models.py:463-480`）。
- 无 `signal_authors` / `signal_owners` / `signal_applications` / `signal_follows` / `signal_subscriptions` / `signal_ratings` 等任何关联表 —— **26 张表清单可核**（`models.py` 26 个 `__tablename__`；`交接文档.md:212` 同数）。
- `audit_logs.actor_user_id` 能回答"谁操作过"，但它不是归属关系，且 signals 路由全部写 `tenant_id=None`（`signals.py:217,261,278,297,314,350,376`）。

→ **结论：会员自助上架需要从零建"作者归属"这一层，现有模型是"平台目录 + 一个装饰性 provider 字符串"。**

---

## 3. 数据模型缺口与建议新增

### 3.1 缺口逐条

| # | 缺口 | 现状证据 | 建议新增 |
|---|---|---|---|
| G1 | 作者归属（会员 ↔ 信号源） | 无任何字段/表（§2.5） | `signal_sources.tenant_id INT NULL` + `owner_user_id INT NULL`（`owner_kind: platform｜member`），并加 FK `users.id`；或独立 `signal_ownership` 表 |
| G2 | 审核流 | 只有上架状态，无 review 状态 | `signal_applications`（申请）+ `signal_sources.review_status` 或 `signal_reviews`（审核动作记录） |
| G3 | 资质 / KYC | 无。风控只有 `risk_flags`（`models.py:311-320`，租户级、member_node 维度）和 `MemberNode.suspect`（66） | `member_verifications`（或 `signal_kyc`）：`tenant_id, user_id, real_name_enc, id_no_enc, broker_proof_url, status(none/pending/verified/rejected), verified_by, verified_at, expires_at`。加密方式沿用 `PAYOUT_ENC_KEY` Fernet 惯例（`tenant_exchange_configs.api_key_enc`，`models.py:279-280`） |
| G4 | 订阅 / 跟随关系 | 无 | `signal_follows`：`tenant_id, signal_source_id, follower_node_id, follower_user_id, status(pending/active/cancelled), subscribed_at, cancelled_at, external_account_no`，`UNIQUE(signal_source_id, follower_user_id) WHERE status='active'` |
| G5 | 收费方案（订阅费/盈利分成） | 只有 `fee_note` 自由文本（`models.py:426`）+ `platform_share_pct`（平台侧分成，不是向跟单者收费） | `signal_fee_plans`：`signal_source_id, kind(free/monthly/quarterly/perf_fee/hybrid), price NUMERIC(20,8), currency, perf_fee_pct NUMERIC(8,4), min_amount, effective_from, effective_to` |
| G6 | 费用台账 / 结算 | `signal_shares` 只有"平台→信号源"方向，且是平台级、无 payee、无 tenant_id | `signal_fee_entries`（会员 ↔ 跟单者）：`tenant_id, signal_source_id, period, payer_node_id, payee_user_id, kind(subscription/perf_fee), base_amount, rate, amount, status(accrued/paid/cancelled/failed), payout_batch_id, created_at` + `UNIQUE(signal_source_id, period, payer_node_id, kind)` 做幂等 |
| G7 | 分成负值处理 | `signal_shares.py` 注释 8 行"亏损月按同一公式为负数"，但会员分成无法向会员追讨现金（`AGENTS.md` 硬约束 7） | 复用/新增 `signal_carry_forwards`（仿 `carry_forwards`，`models.py:166-176`，`debt >= 0` 语义） |
| G8 | 评级 / 榜单 | `stat_*` 只有券商流水派生的指标，无用户评分/收藏/热度；`sort_order` 是人工排的（`models.py:431`） | `signal_ratings`：`signal_source_id, tenant_id, user_id, score(1-5), comment, created_at`，`UNIQUE(signal_source_id, user_id)`；榜单可先做成 `signal_sources` 的冗余列（`rating_avg/rating_count`）或视图 |
| G9 | 举报 / 违规处置 | 无。`RiskFlag.kind` 现只 `shared_address` 等（`models.py:316`），且维度是 `member_node_id` 非信号源 | `signal_reports`：`tenant_id, signal_source_id, reporter_user_id, kind(spam/fraud/misleading/other), detail, evidence_url, status(open/processing/dismissed/actioned), handled_by, handled_at, action(warn/offline/ban)`。**不要**塞进 `risk_flags`（维度不对，且风控页语义是打款风控） |
| G10 | 版本 / 变更记录 | 只有 `audit_logs.detail` 自由文本（`signals.py:260-261` `fields=code,name,status...` 只记字段名**不记旧值新值**） | `signal_revisions`：`signal_source_id, version INT, changed_by, diff JSON, snapshot JSON, reason, created_at`。或先给 audit detail 加结构化 JSON（但 `AuditLog.detail` 是 Text，`models.py:358`，要查询就得解析字符串） |
| G11 | 附件 / 材料上传 | 全后端无 `UploadFile`；`logo_url` 只能填外链（`schemas.py:415-418`） | 短期只允许 URL（现状即可）；如要上传需新增存储（当前只有本地磁盘 + dist，无对象存储 SDK） |
| G12 | 运行期统计（展示用） | `stat_followers` 是"匹配流水的 distinct 投资人账号"（`signal_stats.py:159-168`），**不是本系统的订阅数** | 榜单/订阅数单独计数，别覆盖 `stat_followers` |
| G13 | 平台策略参数 | `platform_share_pct` 上限硬编码 100（`schemas.py:397`），无"会员最大分成比例/最低运行月数/是否需人工审核"配置表 | 新 `platform_settings`（key/JSON）或复用 `rule_configs`（`tenant_id IS NULL` = 平台模板，`models.py:139`）——但 `rule_configs` 是封版计酬参数，建议另起 |
| G14 | 通知 | 无任何通知表/邮件通道 | 可选：`notifications`（`user_id, kind, payload, read_at`） |

### 3.2 与现有唯一约束的冲突点

**冲突 A：`signal_sources.code` 全局唯一**（`models.py:412` `unique=True`；API 侧 `signals.py:203-204` 409「信号源编号已存在」）
- 现在是超管手工想的短码。会员自助填 `code` 时**跨租户必然撞**（几十个会员都会想填 `gold-1`），且 `code` 会出现在 `/catalog/signals` 公开结果里（`signals.py:63`），撞了还 409 暴露"存在同码信号源"。
- 建议：(a) 会员上架时 `code` 由后端生成 `m{tenant_id}-{seq}` 或 `ms-{uuid8}`，不暴露给用户填；或 (b) 把 `unique` 改成 `UNIQUE(tenant_id, code)` + 广场展示用 `id`。**注意：改现有约束需要改 `models.py` + `001_rls.sql` 的 `ALTER`/`DROP CONSTRAINT` 段，且生产库已有表要走裸 SQL（`交接文档.md:187-192`）。**

**冲突 B：部分唯一索引 `uq_signal_sources_broker_master`**（`001_rls.sql:274-275`，`WHERE broker_id IS NOT NULL AND master_account <> ''`）
- 整个平台只有这一个 `(broker_id, master_account)` 名额。会员的 master 账户若已被平台自营信号源/别的会员/别的租户占用 → **直接 409，且文案不说是哪一条**（`signals.py:216`/`259` 通用文案）。
- 更根本的：该索引**没有租户维度**。两个不同租户的会员各自用不同的 master 没事，但只要 master 相同（同券商的账户号空间是全局的，理论上不该相同，但用户手填容易撞）就互斥。
- 建议：会员上架必须**先校验归属**（`broker_connections` 里 `(tenant_id, broker_id, master_account)` 唯一，`models.py:492`；即"谁的 connector 在跑这个 master"）——现有 `broker_connections` 天然是"归属证明"，可以直接作为会员上架的前置条件，避免凭空占坑。

**冲突 C：`SignalShare` 的 `UNIQUE(signal_source_id, period)`**（`models.py:461`）
- 现在一个信号源一个周期一行、跨租户汇总进 `details` JSON。若会员信号源只在**某一个租户**内生效（会员属于租户），这一行会混进别的租户数据（见 §6 风险 4）。若要做"每租户一行"，需要把唯一键改成 `(signal_source_id, period, tenant_id)` 并给表加 `tenant_id` —— 这会改动 `generate_signal_shares`（`signal_shares.py:96-159`）与 `close_period`（`close.py:92`）以及现有 3 个测试（`tests/test_signal_shares.py`）。

**冲突 D：`broker_connections` 的 `UNIQUE(tenant_id, broker_id, master_account)`**（`models.py:492`）
- 会员想上架一个还没接入的 master → 必须先有 `broker_connections` 行（超管建，`connections.py:132-166`）→ 会员自助流程里的"绑定 master"实际等于"平台给这个租户开一路接入实例"，**不是自助能做到的**。这是流程上的硬阻塞，不解决它"会员自助上架"就只能上架一个没有业绩数据的空壳。

**冲突 E：`brokers` 目录只有超管写**（`catalog.py:81-95`，`001_rls.sql:262` REVOKE）
- 会员的交易券商若不在目录（目前就 3 家：`AGENTS.md:90` EC Markets / 德普 Doo Prime / 山海 ZFX），`broker_id` FK 无从填起 → 会员上架会大面积卡在"券商不存在"（`signals.py:120-121` 400）。

### 3.3 与 RLS「平台级 SELECT-only」策略的冲突点

- `001_rls.sql:236-239` + `265-266`：`forex_app` 对 `signal_sources` 只有 SELECT，**写全被拒**。
- 会员自助 = 会员角色写 `signal_sources`。两条路，都有代价：
  1. **继续走 superuser 会话**（`get_admin_db`）：等于 `signals.py` 现有写法。代价是**数据库层护栏彻底失效**（硬约束 2「租户隔离是资金级安全要求，双保险」被降级为单靠应用层 `if`）。任何漏掉的 owner 校验 = 跨租户改别人的信号源。而且 `/catalog/signals` 已经开了这个先例（`signals.py:152`），容易被照抄。
  2. **给表加 `tenant_id` + 加 tenant 写策略**：需要 `GRANT INSERT,UPDATE ON signal_sources TO forex_app`（撤销 265 行的 REVOKE 一部分）+ 新增策略如
     ```
     CREATE POLICY signal_sources_member_write ON signal_sources
       FOR ALL TO forex_app
       USING (app_tenant_matches(tenant_id)) WITH CHECK (app_tenant_matches(tenant_id) AND status IN ('draft',...));
     ```
     **但 RLS 的 permissive 策略是 OR 关系**：只要保留 `signal_sources_read_all USING(true)`，租户会话 select 仍能看到全部行（这是广场需要的）；而 UPDATE 时同时命中 `read_all`(SELECT only) 与 `member_write`(ALL) —— **PostgreSQL 里 ALL 策略的 USING 也作用于 SELECT**，会把广场直接限制成"只看自己租户"，把公开广场搞坏。**正确的做法是拆成 `FOR SELECT`（read_all，USING true）+ `FOR INSERT/UPDATE/DELETE`（tenant 策略）**，且 SELECT 策略必须保留 `USING (true)` 才不会收敛。这是一个必须提前验证的坑（现网无任何类似用例：`rule_configs` 的双策略 `001_rls.sql:128-137` 是 SELECT-only 补充，不是写策略）。
- **另一冲突**：硬约束 2 说"所有业务表带 tenant_id"（`AGENTS.md:8`）。`signal_sources/signal_shares/brokers/exchanges` 四张平台表都**没有**（`001_rls.sql:52-58`、`models.py:369,387,409,460`）。会员自助会让 `signal_sources` 从"平台目录"变成"平台目录 + 会员资产"，一张表两种归属语义 + 空 tenant_id → 现有 `app_tenant_matches` 语义（`001_rls.sql:74-80`：设了 tenant 就只看该 tenant，没设只看 NULL）会导致**会员看广场时看不到任何平台信号源**（因为那些行 tenant_id 是 NULL 而会话已设 app.tenant_id）。**必须显式设计**：要么保留"信号源一律平台级 + 另建 tenant 级申请表"，要么在 SELECT 策略里写成 `USING (tenant_id IS NULL OR app_tenant_matches(tenant_id))`。
- `002_rls_revert.sql` 需要同步（新增策略回滚）；文档计数需更新（`交接文档.md:212-216`：26 表 / 24 RLS / 25 策略；`AGENTS.md:77`）。

---

## 4. 计费 / 分账约束

### 4.1 现有平台 20% 口径（两处独立实现，口径一致但没共享函数）

| 位置 | 代码 | 说明 |
|---|---|---|
| `engine/close.py:34-36` | `profit = Σ SettlementItem.net_profit`；`pool = Σ performance_fee`；`share = q(profit * Decimal("0.20"))` | 写 `PlatformSettlement.platform_share`（`models.py:298`）；`tenant_pool` = 业绩费合计（299） |
| `engine/signal_shares.py:21, 79` | `PLATFORM_RATE = Decimal("0.20")`；`fee = _q(profit * PLATFORM_RATE)` | 分成的**基数**就是这 20%，不是客户利润 |

- `PlatformSettlement` 唯一键 `(tenant_id, period)`（`models.py:291`）；`paid` 的行会被跳过不刷新（`close.py:42-44`）。
- 20% 之外，团队侧 60/20/20 的分配（级差 90% 合计、匹配 10%、99% 封顶）在 `engine/commission.py` + `engine/params.py:6-40`；`payout_cap` 默认 `0.99`（`params.py:17`），`apply_cap` 在 `commission.py:240-251`，领导奖池二次封顶在 `commission.py:461-471`。
- **信号源分成不参与上述任何一条**：docstring 明确"不影响团队计酬池 / 99% 封顶 / 月结单；分成记在平台账上"（`signal_shares.py:9`）。它是**加法之外的单列台账**，从平台的 20% 里切。

### 4.2 如果新增「会员向跟单者收订阅费 / 盈利分成」，会牵动的账本

| 牵动项 | 现状代码 | 影响 |
|---|---|---|
| **20% 基数是否含新费用** | `close.py:36` 只算 `net_profit × 0.20` | 订阅费**不是**客户利润，直接并进去会**改平台收入口径**（属于硬约束 3「不得擅自改费率表」的范畴）。建议：订阅费独立账本，不进 `PlatformSettlement`，否则 `platform_share` 与实际券商结算对不上（`route=cascade` 还有 `reconcile_diff` 对账逻辑，`models.py:302-306`、`AGENTS.md:50`） |
| **`performance_fee` 是外部输入** | `settlement_items.performance_fee`（`models.py:114`）由券商/connector 上报（`connector` 解析 deal comment，`broker_connections.comment_regex` `models.py:502`） | 平台**不能单方面**把"会员盈利分成"塞进 `performance_fee`，它是券商给的数。若会员要再向跟单者收一层，只能走平台代收代付 → 又是新的资金流 + 合规边界问题（方案文档 §合规边界） |
| **`pool_total` / 99% 封顶** | `commission.py:247` `cap = payout_cap * pool_total`；`pool_total = Σ performance_fee` | 若会员分成做成"从池子里出"，`pool_total` 变小 → 级差/匹配全部重算 → 触发「历史周期不重发」约束（硬约束 4）。**结论：会员分成只能出平台侧（20% 或平台自有资金），不能动池子** |
| **`platform_share_pct` 上限** | `schemas.py:397` `ge=0, le=100`；无租户级上限参数 | 会员自填比例 → 平台留存可被压到 0。需要服务端上限（如平台全局 cap + 租户/单源 cap），并像 `params.py:131-144` 那样做覆盖校验（`payout_cap`/`matching_rate` 都有"不得高于平台值/下限约束"的先例，`params.py:132-135, 140-144`） |
| **负值（亏损月）** | `signal_shares.py:8` + `signal_shares.py:90-93` 允许 `share_amount` 为负 | 会员可直接消失。`AGENTS.md` 硬约束 7「负调整不追讨现金」+ `carry_forwards`（`models.py:166-176`）的结转机制是现成范式 → 会员分成要配 `debt` 结转，不能出负的应付款 |
| **打款通道** | `payout_batches/payout_items`（`models.py:236-268`）是**租户级 + 强绑 `statement_id`（NOT NULL，259）**，channel = manual/exchange/hot_wallet；护栏：地址白名单、改址冷静期（`payout_addresses` 220-233）、首笔小额（`FIRST_PAYOUT_CAP`）、批次状态机（F1-F14） | 平台给会员付信号分成**没法复用**：`statement_id` 不可空、`payout_batches.tenant_id` 维度是"团队长付给下线"，而这里付款方是**平台**。要么新表（`signal_payout_batches/items`），要么改 `statement_id` 可空（会牵动 `test_audit_fixes.py` 6 项 + `test_audit_f6_f14.py` 13 项打款护栏回归，`交接文档.md:254`） |
| **线下结算现状** | `PATCH /platform/signal-shares/{id}` 只改 `status=settled`+`settled_note`（`signals.py:355-379`），无收款人/无凭证/无金额校验 | 要给会员真打款，必须补：收款人（user_id → `payout_addresses`? 那是 tenant+node 维度 `models.py:222` 唯一 `(tenant_id, member_node_id)`，**会员有 node，可复用**）、凭证号、tx_hash、对账 |
| **月结耦合** | `close_period` 里 `generate_signal_shares`（`close.py:92`）是月结的一部分，且 `audit` 文案里带 `signal_shares=N`（`close.py:98`） | 新增会员分成台账如果要月结同步生成，要接进 `close_period`，否则月结漏计提；而 `close_period` 也是 cron/connector 自动触发的（`AGENTS.md:43`），异常会打断月结（现在 `generate_signal_shares` 无 try/except，`close.py:92` —— 一处报错整月结 rollback，注意 `close_period:76-80` 只 catch 租户侧的 `ValueError`） |
| **报表** | `GET /platform/reports/overview` 未单列信号源分成（`交接文档.md:334`「已知限制 3」） | 新增会员分成后报表口径要一起补，否则平台收入对不上 |

---

## 5. 技术栈与工程约定

### 5.1 后端

- **FastAPI ≥0.115 + SQLAlchemy ≥2.0 + PostgreSQL 15 + psycopg2-binary + PyJWT + cryptography(Fernet)**（`backend/requirements.txt`）。无 Alembic（**没有迁移框架**）。
- **迁移方式 = 裸 SQL 幂等脚本**：`backend/migrations/001_rls.sql`（每条策略 `DROP POLICY IF EXISTS` 后重建；末尾 `ADD COLUMN IF NOT EXISTS` 补旧库增量列，`001_rls.sql:270-276`；`CREATE UNIQUE INDEX IF NOT EXISTS`）。执行入口 `python -m app.migrate_rls`（`migrate_rls.py`，psycopg2 直连 + autocommit，可选 `ALTER ROLE forex_app PASSWORD`）；回滚 `--revert` → `002_rls_revert.sql`。
- **建表不走迁移**：`Base.metadata.create_all(engine_admin)`（`main.py:23` lifespan 每次启动都调；生产手工 `python -c "...create_all(engine_admin)"`，`交接文档.md:190-192`）。`001_rls.sql` **不建基表**（`交接文档.md:340` 已知限制 9）。
- 新增表/列的三件事（`交接文档.md:221`）：① `models.py` ② `001_rls.sql`（策略 + 旧库 ALTER）③ `002_rls_revert.sql` + 更新文档计数。
- **双引擎 / RLS**：`database.py:24-27` `engine_admin`（superuser，绕 RLS）+ `engine`（`forex_app`，受 RLS）；`SessionLocal`/`AdminSessionLocal`；`after_begin` 事件自动重放 `set_config('app.tenant_id',...,true)`（`database.py:40-52`）。`deps.py:56-70 get_db_with_tenant`。
- **金额**：`MONEY = Numeric(20,8)`（`models.py:20`）；Python `Decimal`；`ROUND_HALF_UP`；量化常量各引擎自定（`signal_stats.py:27-28`、`signal_shares.py:22-23`、`commission.py:36`）。**JSON 出参一律 `str(decimal)`**（`signals.py:43-44 _dec_str`、`signal_shares.py:35-55 share_out`）——前端 `fmt()` 是字符串千分位（`store.js:52-66`）。
- **认证**：JWT（`security.py` `decode_access_token` / `hash_password` bcrypt）+ `Authorization: Bearer`；登录防爆破内存计数（`auth.py` `reset_login_limits`）。
- **审计**：`deps.audit()`（`deps.py:89-90`）直接 `db.add(AuditLog(...))`，调用方 commit；action 命名 `<域>.<动词>`（`signal.create/update/delete/recompute/recompute_all/signal_share.generate/settle/unsettle`、`catalog.broker.*`、`connection.*`）。
- **风控钩子模式**：`AdminSessionLocal()` 独立会话 + `try/except 只打日志`（`signal_stats.py:212-246`）——"失败不影响主流程"的标准写法。
- 路由注册集中在 `main.py:142-157`（13 个 router，按字母序插入）；新增 router 要加进这个 tuple。

### 5.2 测试

- 位置：`backend/tests/`，19 个测试文件 + `conftest.py`；**133 passed**（`交接文档.md:24`；实际统计一致：129 个 `def test_` + 1 处 `@pytest.mark.parametrize` 5 参数 → `-1+5 = 133`）。
- **conftest 约定（`tests/conftest.py`）**：
  - `reset_db`（54-77）**autouse**：跳过 `rls` marker → `drop_all(engine_admin)` + `create_all` + `apply_rls()`（把 `001_rls.sql` 整份重放到测试库，35-51）+ `reset_login_limits()` + 建 `admin` 超管（`ADMIN_USERNAME="admin"`, `ADMIN_PASSWORD="admin-test-pass"`, 29-30）。
  - `client` fixture（80-83）`TestClient(app)`。
  - 辅助函数（86-118）：`login(client, u, p)`、`admin_headers(client)`、`create_tenant(client, headers, code, leader, password="leader-pass1", route="escrow")`、`create_member(client, headers, username, parent_node_id=None)`（成员口令固定 `member-pass1`）。
  - RLS 断言：`from app.database import SessionLocal, rls_enabled` → `if not rls_enabled(): pytest.skip("RLS 未启用")`（范式见 `test_signals.py:170-186`）。
- **现有信号相关测试**：
  - `tests/test_signals.py`（3 项）：`test_signal_lifecycle_visibility_and_pamm_jump`（45-139，全生命周期+三端可见性+筛选+人工业绩+审计+券商删除保护）、`test_signal_validation_and_conflicts`（142-167）、`test_signal_table_rls_readonly_for_app_role`（170-186）。
  - `tests/test_signal_stats.py`（2 项）。
  - `tests/test_signal_shares.py`（3 项，含跨租户明细与 20% 内单列断言，头部 `_signal/_import/_setup` 可抄，1-60）。
- **新增测试放哪**：新建 `backend/tests/test_signal_self_service.py`（或 `test_signal_applications.py`），放在 `backend/tests/`；命名沿用"一个功能域一个文件"，并在 `交接文档.md:254` / `AGENTS.md:45` 的测试计数清单里加一项。回归保护优先补：上架审核流、越权改他人信号（403/404）、`uq_signal_sources_broker_master` 撞车、RLS 下会员写路径、会员分成幂等与负值结转、脱敏（`details` 不得带跨租户 `tenant_code`）。
- **跑法**（必须只打 `forex_test`）：`交接文档.md:231-251` 的 python 脚本注入 env（覆盖 `DATABASE_URL`/`DATABASE_APP_URL` 尾段 `/forex_test` + `APP_ENV=test`）→ `python -m pytest -q`。`reset_db` 是 autouse 的 `drop_all`，**打生产库 = 清库**。

### 5.3 前端

- Vue 3.5 + vue-router 4 + Element Plus 2.9 + axios；Vite 6 构建（`frontend/package.json`）。**没有 Pinia/Vuex**（`store.js` 是 `reactive` 对象 + localStorage `fx_auth`）、**没有 TypeScript**、**没有 ESLint/测试**（`package.json` 只有 dev/build/preview 三个 script）。
- 请求层 `api.js`：`baseURL='/api/v1'`，请求拦截加 Bearer，响应拦截 401 自动清 auth 跳 `/login`（21-24）；`errMsg(e)`（29-45）把 FastAPI 的 `detail`（字符串/数组）与常见状态码翻成中文。新增页面统一用 `errMsg` + `ElMessage.error`。
- 路由：`router.js` 单一文件，`meta.roles` 三端角色守卫（43-55），角色首页 `store.js:38 ROLE_HOME`；新增路由必须给 `meta.roles` + 在 `AppLayout.vue:130-158` 的 `MENUS` 里加条目，否则菜单看不到（有 `GROUP_ORDER` 分组，`AppLayout.vue:211`）。
- **可复用组件（`frontend/src/components/`）**：`AppIcon.vue`（133 行，`name` + `size`，图标名如 `search/refresh/plus/link`）、`EmptyState.vue`（65 行，`title`/`desc`）、`SectionCard.vue`（21 行，`title`/`desc` + `#actions` 插槽 + 默认插槽）、`StatTile.vue`（40 行，`label`/`value`/`hint`/`tone`(`brand|gold|warn|`)/`loading`）。
- **可复用样式类（`frontend/src/styles.css`，1100 行）**：`.page`(250)、`.page-head`(264)、`.page-title`(272)、`.page-desc`(280)、`.page-actions`(287)、`.period-bar`(310，筛选条)、`.stat-grid`(324，配合 `StatTile`)、`.table-wrap`(452)、`.chip`(466) + `.is-ok/.is-warn/.is-danger/.is-info/.is-brand/.is-gold`(482-517)、`.muted`(432)、`.num`(437)/`.num-lg`(444)、`.btn-label`、骨架屏 `.sk`/`.sk-line`（`SignalSquare.vue:32-42` 用法）。
- **设计 token**（`styles.css:11-79`）：色板 `--brand-700/600/500/050`、`--gold-600/500/050`、`--surface`/`--surface-2`/`--paper`、`--line`/`--line-strong`、文字 `--text-1/2/3`、语义 `--ok/--warn/--danger/--info`；字体 `--font-sans`/`--font-mono`；字号 `--fs-xs~3xl`；间距 `--sp-1~12`；圆角 `--r-sm/md/lg`；阴影 `--sh-1/2`；动效 `--ease-out`。Element Plus 变量被覆写到 `--el-color-primary*`（85-101+）。
- 约定：页面用 `<style scoped>`；涨红跌绿（`SignalSquare.vue:166-168` `.ret-up/.ret-dn`）；金额展示走 `fmt()` 不经过 `Number`（`store.js:50-66` 注释说明原因）；时间走 `fmtTime()`。
- 现有可抄的复杂交互：`admin/Signals.vue`（表格 + 弹窗表单 + 重算按钮 + 4 个 `StatTile`）、`admin/Catalog.vue`（`el-tabs` 多 Tab，16 行，可作为"信号源审核 / 我的信号源"页签范式）、`SignalDetail.vue`（手写 SVG 折线 + 表格）。

---

## 6. 风险点与建议（会员自助上架最容易出事的 5 个点）

### 风险 1 — 唯一约束撞车，且错误不可诊断
`signal_sources.code` 全局唯一（`models.py:412`）+ 部分唯一索引 `uq_signal_sources_broker_master`（`001_rls.sql:274-275`）+ `IntegrityError` 被统一成一句通用 409「信号源编号已存在，或该券商与 master 账户已绑定其他信号源」（`signals.py:216`, `259`）。
- 会员自助时两个约束都会高频撞：`code` 撞（用户都想填 `gold-1`）、`broker_id+master` 撞（master 已被平台自营或别租户占用）。
- 后果：用户看到"编号已存在"但其实是 master 撞了；或反过来。无法自助解决 → 全部涌到客服。
- **建议**：① 会员上架时 `code` 由后端派生（`m{tenant_id}-{slug}-{short}`），不暴露给用户；② 拆开两条校验各自的 409 文案，并把占用方信息（只给 id/是否自己）写进 detail（**不能泄露别租户名称**，给"该 master 已被占用"即可）；③ 前置校验改为"必须有 `broker_connections(tenant_id, broker_id, master_account)`"（`models.py:492` 已有唯一键，天然是归属证明），把冲突从"神秘 409"变成"请先联系平台接入"。

### 风险 2 — 越权改他人信号（DB 层 RLS 帮不上忙）
`/platform/signals/{id}` 现在只判 `require_super_admin`（`signals.py:228`），**没有任何 owner 校验逻辑**；`signal_sources` 无 `tenant_id`/`owner_user_id`（`models.py:409-449`），且 RLS read_all 让全平台可见可读（`001_rls.sql:236-239`）。
- 一旦把 `/platform/signals/{id}` 放开给会员（或者新开一个 `/my/signals/{id}`），写作法极容易只是"把 require_super_admin 换成 require_tenant_member" —— 这样任何会员能改**任何**信号源（包括别租户的、平台自营的）。
- **建议**：新增统一的 `assert_signal_owner(user, sig)`（新辅助函数，放 `deps.py` 或 `engine/`）：`sig.owner_user_id == user.id and sig.tenant_id == user.tenant_id`，不满足一律 **404**（不是 403，避免存在性探测；硬约束 2 精神）。会员路由必须走 `get_db_with_tenant` 而不是 `get_admin_db`。同时新增测试用例：会员 A 改会员 B 的信号 → 404、改平台信号 → 404、改自己 → 200。

### 风险 3 — RLS 只读 + 写入走 superuser，护栏被静默降级
`001_rls.sql:236-239` + `265-266` 让 `forex_app` 对 `signal_sources` 只能 SELECT；所以任何会员写路径**必然**用 `get_admin_db`（跨租户、绕 RLS）或改策略。
- 用 `get_admin_db`：硬约束 2「租户隔离双保险」变成单保险，一个 `where` 写漏就是跨租户写。现有唯一的安全测试 `test_signals.py:170-186` 只验了"INSERT 被拒"，**没有验"会员角色能写自己的行、写不了别人的行"**（因为现在没有会员写）。
- 改策略（给表加 `tenant_id` + 写策略）：`signal_sources_read_all USING(true)` 是 permissive 的，与新的 `FOR ALL` 策略 **OR 叠加后会把广场 SELECT 收紧成"只看自己租户"**（`models.py:409` 的 SELECT 是给三端广场用的）——必须把新策略限定为 `FOR INSERT / UPDATE / DELETE` 并单独保留一个 `FOR SELECT USING (true)` 的只读策略，且要回答"`tenant_id IS NULL` 的平台自营信号源在租户会话里是否可见"（`app_tenant_matches` 语义：设了 tenant 就只看该 tenant，`001_rls.sql:74-80` → 肉眼可见会全部消失）。
- **建议**：先写一个**最小 RLS 验证实验/测试**（新建一张带 tenant_id 的营销表或直接在测试库上试 `signal_sources` 加列）确认三件事：租户会话能 SELECT 全表广场、能 INSERT 自己行、不能 UPDATE 别人行。再决定走哪条路。**不要**先写业务代码。

### 风险 4 — 归因与跨租户数据泄露
业绩与分成都是按 `lower(trim(broker)) + master_account` **跨租户聚合**（`signal_stats.py:130-156` 无 tenant 过滤、用 `AdminSessionLocal`；`signal_shares.py:58-71` 同样跨租户）。
- `SignalShare.details` 里带 `tenant_id / tenant_code / customer_profit / platform_fee`，`share_out()` 原样返回（`signal_shares.py:49`）。会员/团队长若能看到自己信号源的台账 → **直接看到别的租户的客户利润和租户编码**。
- `stat_followers` 也是跨租户 `distinct investor_account_no`（`signal_stats.py:159-168`）；`stat_aum` 虽然不自动算，但 `equity_curve` 与 `return_*` 是全平台合计 → **作者能反推其他租户的业绩**。
- 归因错位：`refresh_signal_stats_for_master`（`signal_stats.py:212-246`）拿到一个 `(broker, master)` 就刷**所有**匹配的信号源，不区分租户 → A 租户导入流水，会给 B 租户会员的信号源加业绩。
- **建议**：① 会员可见版本必须脱敏（新增 `_signal_out_public()`，去掉 `details`、`platform_retained`、`share_pct`、租户信息）；② 会员信号源的业绩/分成匹配**必须加租户或作者维度**（例如限定 `SettlementItem.tenant_id == sig.tenant_id`，或按 `broker_connections` 归属），这是对现有 `broker_aliases` 匹配口径的实质修改，会波及 `test_signal_stats.py` / `test_signal_shares.py`；③ 分成 `details` 在会员接口里只回"本租户那一行"。

### 风险 5 — 审计缺失 + 无版本记录，处置无法追溯
`audit()` 在 signals 路由**全部传 `tenant_id=None`**（`signals.py:217, 261, 278, 297, 314, 350, 376`），`detail` 只记 `fields=code,name,status` **字段名不记值**（`signals.py:260-261`）。
- 后果 1：会员上架动作在团队长自己的 `/api/v1/audit-logs`（`routers/audit.py:20` 显式 `AuditLog.tenant_id == user.tenant_id`，且 RLS `audit_logs_isolation` 只让租户看本租户）**看不见** → 团队长无法管自己的会员。
- 后果 2：无 `signal_revisions` 表（§3.1 G10），信号源被改了什么无法还原（改了 `pamm_url` / `platform_share_pct` 这种资金相关字段没有旧值）。`PATCH` 是整行 `setattr`（`signals.py:250-251`），无乐观锁（`updated_at` 不参与校验）→ 并发覆盖。
- 后果 3：`SignalShare` 已结算行永不可改（`signal_shares.py:129-132`）是好护栏，但 `generate_signal_shares` 会 **`db.delete` 失配的未结算行**（`signal_shares.py:152-157`）→ 会员一下线/改比例，历史计提被静默抹掉（`交接文档.md:334` 已知限制 3 也承认了）。会员场景这等于"会员一关店，平台欠的钱消失"。
- **建议**：会员自助写操作的 `audit()` 必须传 `tenant_id=user.tenant_id` + `actor_user_id=user.id`，action 用独立前缀（如 `member_signal.submit/update/withdraw`）；新增 `signal_revisions` 记快照 + diff；`SignalShare` 失配改为 **status='voided' 软删**而不是 `db.delete`（注意这需要改唯一键策略，否则同 `(signal_source_id, period)` 下软删行会占位挡住新行，可加 `WHERE status <> 'voided'` 的部分唯一索引）。

### 附加提醒（第 6~8 项，非"最容易出事"但会卡住需求）

6. **会员自助上架在流程上是伪命题（暂时）**：会员绑定不了券商（`brokers` 只有超管写，`catalog.py:81-95`）、绑不了 master（要平台建 `broker_connections`，`connections.py:132-166`）。所以"会员自助"第一步实际是"会员提交申请 → 超管补目录/建实例 → 审核通过"。**先做 `signal_applications`（提交 + 审核队列）比直接开 `/platform/signals` 的写权限安全得多，也符合现有架构**。
7. **`provider` 字段语义会被污染**：`provider` 只有 `platform｜third_party｜other`（`schemas.py:383`），会员自营该填什么？建议新增 `provider="member"` 或干脆用新字段 `owner_kind`（`platform｜member`），不要复用 `provider`（会影响 `/catalog/signals` 的既有回显与 `admin/Signals.vue` 的下拉）。
8. **配额/计费留位未接**：`Tenant.billing_plan / max_members / max_nodes`（`models.py:35-37`）只做 402 校验不留扣费（`交接文档.md:335`），会员可上架的信号源数量**没有配额概念**，需要新增（建议 `max_signals` 或按 plan 硬编码）。
9. **前端无作者维度入口**：`SignalSquare.vue` 被 `tenant/signals` 与 `member/signals` 两个路由复用（`router.js:24, 33`），广场**没有分页**（后端也无分页，`signals.py:145-153`，全量返回 + 前端过滤）→ 信号源一多必卡；会员自助是一人一条量级，先做分页再开放。
10. **`/catalog/signals` 用 `get_admin_db`**（`signals.py:152`）作为"会员路由用超管会话"的先例存在，容易被照抄到写路径 —— 建议在 review 时盯死：会员写路由**一律** `get_db_with_tenant`。

---

## 附录 A · 新增表 / 字段建议速查（按优先级）

| 优先级 | 对象 | 要点 |
|---|---|---|
| P0 | `signal_sources` 加 `tenant_id INT NULL`、`owner_user_id INT NULL`、`owner_kind VARCHAR(16)`、`review_status VARCHAR(16)` | 需配套 RLS 写策略 + 广场 SELECT 保持 `USING(true)` |
| P0 | 新表 `signal_applications` | 审核流；`tenant_id` 非空，走常规 `app_tenant_matches` 策略；RLS 无坑 |
| P0 | 会员接口 `/my/signals*` + `assert_signal_owner` 辅助函数 | 不要改 `/platform/signals` 的权限语义 |
| P1 | `signal_fee_plans`、`signal_follows`、`signal_fee_entries` | 独立的会员↔跟单者资金流；不要塞进 `PlatformSettlement` |
| P1 | `member_verifications`（KYC） | Fernet 加密敏感列，沿用 `PAYOUT_ENC_KEY` |
| P1 | `signal_carry_forwards`（负分成结转） | 仿 `carry_forwards`，`AGENTS.md` 硬约束 7 |
| P2 | `signal_revisions`、`signal_ratings`、`signal_reports` | 版本/榜单/举报 |
| P2 | `platform_settings`（会员分成比例上限、是否强制人工审核、最低运行月数） | 或放进新的平台策略表，别动 `rule_configs`（封版） |

## 附录 B · 关键文件 / 行号索引

| 主题 | 位置 |
|---|---|
| SignalSource 模型 | `backend/app/models.py:402-449` |
| SignalShare 模型 | `backend/app/models.py:452-480` |
| BrokerConnection 模型 | `backend/app/models.py:483-513` |
| AuditLog 模型 | `backend/app/models.py:351-359` |
| User.role 三值 | `backend/app/models.py:47` |
| MemberNode 一人一节点 | `backend/app/models.py:55-69`（唯一约束 59） |
| 20% 平台服务费 | `backend/app/engine/close.py:36` |
| 分成公式 | `backend/app/engine/signal_shares.py:21, 74-93` |
| 分成生成幂等/清理 | `backend/app/engine/signal_shares.py:101-108, 129-157` |
| 业绩匹配 SQL | `backend/app/engine/signal_stats.py:130-156` |
| 业绩公式 | `backend/app/engine/signal_stats.py:40-117` |
| 自动刷新（admin 会话 + 吞异常） | `backend/app/engine/signal_stats.py:212-246` |
| 99% 封顶 / 60-20-20 | `backend/app/engine/commission.py:240-251, 436-475`；默认值 `engine/params.py:6-40` |
| 信号源全部接口 | `backend/app/routers/signals.py:145-379` |
| 唯一绑定校验 | `backend/app/routers/signals.py:129-139` |
| 上架前置校验 | `backend/app/routers/signals.py:114-126` |
| 入参校验（code/PAMM/STAT） | `backend/app/schemas.py:355-522` |
| RLS 策略 | `backend/migrations/001_rls.sql:236-250, 265-268, 270-276` |
| 租户匹配函数 | `backend/migrations/001_rls.sql:74-80` |
| 双引擎 / 租户上下文 | `backend/app/database.py:24-52`；`backend/app/deps.py:56-70` |
| 权限原语 | `backend/app/deps.py:17-53` |
| 路由注册 | `backend/app/main.py:142-157` |
| 月结联动分成 | `backend/app/engine/close.py:69-101`（92 行） |
| 广场页 | `frontend/src/views/SignalSquare.vue`（全 384 行） |
| 详情页 + SVG 曲线 | `frontend/src/views/SignalDetail.vue:85-134` |
| 管理页 | `frontend/src/views/admin/Signals.vue` |
| 分成页 | `frontend/src/views/admin/SignalShares.vue` |
| 多 Tab 范式 | `frontend/src/views/admin/Catalog.vue:16-18` |
| 前端路由/菜单 | `frontend/src/router.js:12-37`；`frontend/src/views/AppLayout.vue:130-158` |
| 设计 token | `frontend/src/styles.css:11-79`；通用类 `250-517` |
| 测试脚手架 | `backend/tests/conftest.py:54-118` |
| 信号源测试 | `backend/tests/test_signals.py:45-186` |
| 测试计数（133）来源 | `docs/交接文档.md:254`；`AGENTS.md:45` |
