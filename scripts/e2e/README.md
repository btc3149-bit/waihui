# 浏览器端到端走查（会员自助上架信号）

隔离库 + 本机 uvicorn + Playwright 无头 Chromium，逐页真实点击；**不碰生产库**。
CI 已接入：`.github/workflows/ci.yml` 的 `e2e` job（push / PR 都跑，报告与截图作为 artifact）。

## 前置

- `forex-pg` 容器在跑（本机；隔离库 `forex_ui_e2e_sig` 会在同一个 PG 实例上新建，跑完可留可删）。
- `frontend/dist` 是最新构建（`cd frontend && npm run build`；CI 里 e2e job 自己构建）。
- Python 3.12（含 `backend/requirements.txt`，用 `psycopg2` 直接 DROP/CREATE 隔离库，不再依赖 docker 命令）。
- Node 20+；Playwright 是 `scripts/e2e/package.json` 的 devDependency（1.65.1）：

```bash
cd scripts/e2e && npm ci && npx playwright install chromium
```

（`PW_NODE_MODULES` 仍可覆盖到外部 node_modules，兼容老机器。）

## 一键跑（本机与 CI 同一入口）

```bash
# 仓库根；ADMIN_PASSWORD 会被自动用作走查口令（也可显式传 E2E_ADMIN_PASS）
env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY -u http_proxy -u https_proxy -u all_proxy \
  python scripts/e2e/run.py
```

`run.py` 的顺序：`reset.py --no-fixtures`（DROP/CREATE 隔离库 + 建表 + seed + seed_catalog + RLS 迁移）
→ 起 `serve.py`（8010，托管 `frontend/dist`）→ 等 `/health` → `fixtures.py`（真实 HTTP API 造租户/团队长/两个会员/接入实例）
→ `node signal_walk.mjs` 走查 → 收尾停服务。退出码：有 FAIL 步骤 / pageError / 5xx 非 0。

产物在 `scripts/e2e/.out/`（已 gitignore）：`shots/report.json`（55 步逐条结果 + pageErrors / net500 / consoleErrors）与 `*.png` 截图、`serve.log`。

环境变量：

| 变量 | 默认 | 说明 |
|---|---|---|
| `E2E_DB` | `forex_ui_e2e_sig` | 隔离库名（DROP/CREATE 只作用在它身上） |
| `E2E_PORT` | `8010` | e2e 服务端口 |
| `E2E_SITE` | `http://127.0.0.1:8010` | 走查目标 |
| `E2E_SHOTS` | `scripts/e2e/.out/shots` | 截图/报告目录 |
| `E2E_ADMIN_PASS` | 取 `ADMIN_PASSWORD` | 超管口令（不落盘） |
| `E2E_SKIP_RESET=1` | — | 复用已建好的隔离库，只起服务跑走查 |

## 分步跑（排查时用）

```bash
# 1) 建库 + RLS + seed（不需要服务在跑）
python scripts/e2e/reset.py --no-fixtures      # 或直接 reset.py（需先起服务，连 fixtures 一起跑）
# 2) 起 e2e 后端（前台；另开终端）
python scripts/e2e/serve.py
# 3) 造基础数据
python scripts/e2e/fixtures.py
# 4) 走查
cd scripts/e2e && E2E_ADMIN_PASS="$(grep '^ADMIN_PASSWORD=' ../../backend/.env | cut -d= -f2-)" node signal_walk.mjs
```

## 覆盖（55 步）

| 段 | 内容 |
|---|---|
| A | 超管登录 → 侧栏「信号治理」→ 5 个页签（上架审核 / 举报处置 / 实名审核 / 平台参数 / 风险揭示留痕） |
| B | 会员实名提交（状态变审核中、只回掩码）→ 向导 3 步（空名称 / 券商与 master 不成对 / 未勾合规承诺均被拦）→ 建草稿 → 未实名提交被后端 400 拦住 |
| C | 超管实名审核通过；核对平台参数 5 个白名单 key |
| D | 实名通过后提示条消失 → 提交审核成功 → 待审核且不可编辑 |
| E | 超管上架审核通过（列表可见 → 通过并上架） |
| F | 作者侧状态（运行中/已通过）→ 审核记录时间轴 → 分成弹窗（仅汇总无租户明细）→ 修订空态 → 暂停 → 恢复 |
| G | 广场锁定态（业绩隐藏、无 PAMM 按钮）→ 风险揭示书（未勾选按钮禁用）→ 签署回跳解锁 → 榜单页签 → 规则页签 → 详情页 |
| H | 另一会员在详情页举报（未签揭示书时仍有锁定提示条） |
| I | 超管举报处置「忽略」；风险揭示留痕页能看到签署记录（v1） |
| J | 团队长「团队信号」只读页（有本租户会员信号、无编辑/审核按钮、表格无分成列）；团队长广场也是锁定态 |
| K | 作者下架 → 状态已下线 → 广场不再展示 |

## CI

`.github/workflows/ci.yml` → `e2e` job：postgres:15 服务 + Python 3.12 + Node 20 + 构建 `frontend`
+ `scripts/e2e` `npm ci` + `npx playwright install --with-deps chromium` + `python scripts/e2e/run.py`；
`always()` 上传 `scripts/e2e/.out/`（`e2e-report`，保留 7 天）。CI 无 `backend/.env`，全部走 job env
（`DATABASE_URL` / `DATABASE_APP_URL` / `FOREX_APP_PASSWORD` / `ADMIN_PASSWORD` …，脚本已改成 `.env` 可选）。

## 清理

```bash
docker exec forex-pg psql -U forex -d postgres -c 'DROP DATABASE IF EXISTS forex_ui_e2e_sig WITH (FORCE)'
```

（生产库 `forex` 全程只读，走查前后行数可复核。）
