# 浏览器端到端走查（会员自助上架信号）

隔离库 + 本机 uvicorn + Playwright 无头 Chromium，逐页真实点击；**不碰生产库**。

## 前置

- `forex-pg` 容器在跑（隔离库会在同一个 PG 实例上新建 `forex_ui_e2e_sig`，用完删）。
- `frontend/dist` 是最新构建（`cd frontend && npm run build`）。
- 本机有 Playwright（当前机器从 npm 缓存复用：`PW_NODE_MODULES` 默认
  `C:/Users/76953/AppData/Local/npm-cache/_npx/e41f203b7505f1fb/node_modules/`，版本 1.65.1；
  换机器装 `npm i -g playwright` 后把 `PW_NODE_MODULES` 指到它的 node_modules）。
- Python 3.12（`/c/Users/76953/AppData/Local/Programs/Python/Python312/python`）。
- 代理环境变量会拦 127.0.0.1，脚本自己已清 proxy；跑 node 前建议 `env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY`。

## 步骤

```bash
# 1) 起 e2e 后端（归属隔离库，前台运行；另开一个终端）
python scripts/e2e/serve.py

# 2) 建库 + RLS + seed + 基础数据（租户/团队长/两个会员/券商接入实例）
python scripts/e2e/reset.py

# 3) 跑走查（超管口令从 backend/.env 的 ADMIN_PASSWORD 传入，不落盘）
E2E_ADMIN_PASS="$(grep '^ADMIN_PASSWORD=' backend/.env | cut -d= -f2-)" \
E2E_SHOTS="C:/Users/76953/.capy/work/e2e-signal/shots-repo" \
  node scripts/e2e/signal_walk.mjs
```

输出：`$E2E_SHOTS/report.json`（55 步逐条结果 + pageErrors / net500 / consoleErrors）与 `*.png` 截图。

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

## 清理

```bash
docker exec forex-pg psql -U forex -d postgres -c 'DROP DATABASE IF EXISTS forex_ui_e2e_sig WITH (FORCE)'
```

（记得停掉 `serve.py`；生产库 `forex` 全程只读，走查前后行数可复核。）
