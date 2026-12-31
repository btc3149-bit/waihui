# Cloudflare 优先部署方案（updusk.com）

> 把能放 Cloudflare 的都放 Cloudflare：前端静态、DNS/TLS/CDN、反向代理入口、限流。
> VPS 上只留 PostgreSQL + FastAPI + cloudflared（纯出站隧道），**不需要公网 IP、不开 80/443、不装 Nginx/Caddy/证书**。
> 备选方案（有公网 IP + Caddy 反代）见 [`部署文档.md`](部署文档.md)。
> 本机 Windows 直接跑（不上公网）见 [`本机服务器.md`](本机服务器.md)。

## 1. 现状与目标

- 原方案（`部署文档.md`）：一台有公网 IP 的 VPS（文档按 4C8G 写），Caddy/Nginx 反代 80/443，`api` 容器同时托管前端 `dist`。
- 目标（本方案）：把前端静态、DNS/TLS/CDN、公网入口、限流这些「边缘活」全部交给 Cloudflare Free 套餐；
  VPS 只跑数据与逻辑（Postgres + uvicorn），配置要求降到 **1C2G 起步**、可以没有公网 IP（NAT VPS 即可），从而少花钱。
- 硬要求：**整个项目的性能不能降低**（见 §4 逐项分析）。
- **当前状态（2026-12-30，2026-12-31 上线前加固）**：已按本方案上线 `https://updusk.com`；origin 暂为本机 Windows（登录自启任务 `ForexDockerPg` → `ForexLocalServer` → `ForexCloudflared`），VPS 到位后按 §7 用 `docker compose` 接管，Cloudflare 侧无需改动。
  2026-12-31 加固：Worker 部署安全响应头（静态资源 4 项安全头 + API 路径 5 项安全头）、zone 开启 HSTS、本机每日自动加密备份 `ForexBackup` 落地并完成恢复演练（见 §8）；**R2 异地备份已打通**：API token `updusk-r2-backup`（仅 R2 Bucket Item 读/写）已建，本机 rclone remote `r2updusk` 已配置并实测上传（见 §8.3）。

## 2. 架构

```
                    ┌──────────────────── Cloudflare 边缘（Free，0 元）────────────────────┐
  浏览器 ──HTTPS──▶ │  updusk.com / www.updusk.com                                        │
                    │   ├─ /api/*  /health  /docs  /openapi.json                          │
                    │   │     → Worker「waihui-web」同路径代理到 api.updusk.com            │
                    │   ├─ 其余路径 → Worker Static Assets（Vue3 构建产物，边缘直出）        │
                    │   ├─ TLS 终止 / HTTP/3 / TLS 1.3 / Brotli                          │
                    │   ├─ WAF + 限流规则（POST /api/v1/auth/login 按 IP）                 │
                    │   └─ 缓存：静态资源长缓存；/api/* 不缓存                              │
                    │                                                                     │
                    │  api.updusk.com → Cloudflare Tunnel「waihui-vps」（远端管理 ingress）  │
                    └───────────────────────────────┬─────────────────────────────────────┘
                                                    │ 隧道 = cloudflared 主动出站连 Cloudflare
                                                    │ （VPS 不需要入站端口 / 公网 IP / 证书）
┌──────────────────────────── VPS（1C2G 起，可不带公网 IP）────────────────────────────┐
│  docker compose                                                                       │
│   ├─ cloudflared（network_mode: host）→ 转发到 http://localhost:8000                    │
│   ├─ api   FastAPI uvicorn，只绑 127.0.0.1:8000                                         │
│   └─ db    postgres:15-alpine，数据卷 pgdata                                            │
│  备份：scripts/backup.sh → 本地目录 + （可选）R2 桶 updusk-backups                       │
└───────────────────────────────────────────────────────────────────────────────────────┘
Windows VPS（MT5 connector）──HTTPS + X-API-Key──▶ https://api.updusk.com/api/v1/connector/settlements
```

请求路径（浏览器）：`updusk.com/`（静态，边缘直出）；`updusk.com/api/v1/...` → CF 边缘 Worker → 同区
`api.updusk.com`（CNAME → 隧道）→ cloudflared（与 uvicorn 同机回环）→ uvicorn → 本机 Postgres。
前端 `frontend/src/api.js` 的 `baseURL` 就是相对路径 `/api/v1`，所以浏览器看到的是**同一个源**
（updusk.com），不需要改前端、不需要 CORS、没有跨域预检（OPTIONS）。

## 3. 组件归属：谁放哪

| 组件 | 放哪 | 说明 |
|---|---|---|
| 前端静态（Vue3 构建产物 `frontend/dist`） | **Cloudflare** Workers Static Assets（worker `waihui-web`） | 边缘直出，免费不限量；SPA 回退 `index.html` |
| `/api/*`、`/health`、`/docs`、`/openapi.json`（同源） | **Cloudflare** Worker `waihui-web` 代理 → `api.updusk.com` | 同源，免得改前端 / 加 CORS |
| DNS / TLS 证书 / HTTP3 / TLS1.3 / Brotli | **Cloudflare** 区域 `updusk.com` | 自动证书续期，零维护 |
| WAF / 登录限流 | **Cloudflare** 规则 | 边缘先挡一层，和应用的登录防爆破互补 |
| 公网入口 | **Cloudflare Tunnel** `waihui-vps`（hostname `api.updusk.com` → `http://localhost:8000`） | cloudflared 纯出站，VPS 无入站端口 |
| API 进程 | **VPS** `api` 容器（uvicorn） | FastAPI + SQLAlchemy，只绑 `127.0.0.1:8000` |
| 数据库 | **VPS** `db` 容器（postgres:15-alpine，卷 `pgdata`） | 数据唯一真源；RLS 生效（forex_app） |
| 隧道连接器 | **VPS** `cloudflared` 容器（`network_mode: host`） | 用 `CLOUDFLARE_TUNNEL_TOKEN` 连接 |
| 备份存储 | **Cloudflare R2** 桶 `updusk-backups`（+ VPS 本地目录） | `scripts/backup.sh` 加密备份后 rclone 上传 |
| MT5 connector | Windows VPS（不变） | 推送到 `https://api.updusk.com`，走隧道 |
| wallet_signer | 团队长本机（不变） | 私钥不出本机 |

> 为什么 API/DB 不搬 Cloudflare：FastAPI 依赖 PostgreSQL（RLS、事务、咨询锁）+ psycopg2/SQLAlchemy，
> 不是 Workers 能直接跑的形态（D1 是 SQLite，没有 RLS/咨询锁；改写成 Worker+D1 等于重写并降低正确性）。
> 所以「能放 Cloudflare 的都放，放不了（数据 + 业务 API）留在最小的 VPS 上」。

## 4. 性能不降（逐项）

| 项 | 原方案 | 本方案 | 结论 |
|---|---|---|---|
| 静态资源（JS/CSS/字体/图片） | VPS 上 uvicorn 托管 `dist`（单点、受 VPS 带宽/CPU 限制） | Cloudflare 边缘节点直出（就近返回，长缓存） | **更快**（首包 RTT 更低） |
| API 请求 | 浏览器 → CF 代理 → VPS 公网 → Caddy TLS → 127.0.0.1:8000 → uvicorn | 浏览器 → CF 边缘（TLS 终止）→ 同区 Worker（<1~3ms）→ Tunnel → 同机 cloudflared 回环 → uvicorn | 基本持平（多一跳边缘内部 Worker，少了 VPS 侧 TLS 握手） |
| 数据库 | VPS 本机回环 | VPS 本机回环 | 不变 |
| 跨域 | — | 同源 `/api/*` 经 Worker 代理，无 OPTIONS 预检 | 无额外开销 |
| 连接复用 | — | 浏览器到边缘单条 HTTP/2（或 HTTP/3）连接复用 | 不降 |
| VPS 出口带宽 | 前端资源消耗 VPS 流量 | 静态流量不经过 VPS，JSON 很小 | 更省 |
| 应用代码 | — | 完全不变（uvicorn 单 worker、连接池、查询都一样） | 不变 |

其他默认开启的边缘加速：HTTP/3、TLS 1.3、Brotli、Early Hints（免费套餐可用时）。
Worker 代理是流式透传（不缓冲重写 body），不会把响应变慢；`/api/*` 明确不缓存。

## 5. Cloudflare 侧配置清单（本次部署已落地）

> 账号：Spacex3149 的 Cloudflare 账号（Free 套餐）；区域 `updusk.com`（zone id `8cd294f1c5cf5ab490b47b6ce19dc13e`）。
> 内容以实际部署为准；以下是落地清单，供核对。

| 项 | 配置 |
|---|---|
| 区域 | `updusk.com`，状态 active，Free Website；NS `betty/damian.ns.cloudflare.com` |
| DNS | `updusk.com`、`www.updusk.com` 橙云（走 Worker）；`api.updusk.com` CNAME → `<tunnel-id>.cfargotunnel.com`（橙云，走隧道） |
| Worker | `waihui-web`：Workers Static Assets（`frontend/dist`）+ `/api/*`、`/health`、`/docs`、`/openapi.json` 代理到 `https://api.updusk.com`；路由 `updusk.com/*` 与 `www.updusk.com/*`；`/api/*` 不缓存。`run_worker_first` 只列 API/文档路径（静态资源由资产层直出、不占 Worker 请求额度），所以安全头分两层：**静态响应**由 `frontend/public/_headers` 下发 `X-Content-Type-Options: nosniff` / `X-Frame-Options: DENY` / `Referrer-Policy: strict-origin-when-cross-origin` / `Permissions-Policy`；**Worker 处理的路径**（API、/health、/docs、/openapi.json）由 `cloudflare/worker.js` 的 `harden()` 追加同样 4 项 + `Cross-Origin-Opener-Policy: same-origin`（其中 `text/html` 响应再追加 `Content-Security-Policy`，目前只命中 `/docs` 文档页） |
| 隧道 | `waihui-vps`（远端管理配置）：ingress `api.updusk.com` → `http://localhost:8000`，兜底 `http_status:404`；VPS 用 `CLOUDFLARE_TUNNEL_TOKEN` 连接 |
| 区域设置 | Always Use HTTPS = on；Min TLS = 1.2；SSL/TLS 模式 = Full (strict)；Brotli / HTTP3 / TLS1.3 已开；**Browser Integrity Check = off**（它按浏览器签名拦 `Python-urllib` 默认 UA：MT5 connector / wallet_signer 会收到 403 error 1010，已实测并关闭）；**HSTS = on**（`security_header.strict_transport_security`：`max_age=15552000`（180 天）、`include_subdomains=true`、`preload=false`、`nosniff=true` → 响应带 `Strict-Transport-Security: max-age=15552000; includeSubDomains`） |
| 限流 | 规则 `waihui-login-rate-limit`（phase `http_ratelimit`，kind zone，enabled）：`POST /api/v1/auth/login` 每 **10 秒 5 次** → block 10 秒（Free 套餐只允许 period=10 / mitigation=10；characteristics 为 `ip.src` + `cf.colo.id`——Free 套餐要求带 colo 维度，效果仍是按客户端 IP）；与应用的用户名锁定互补。实测同一 IP 连续第 6 次起返回 429 |
| API 文档 | 生产环境（`APP_ENV=production` 且未设 `DOCS_ENABLED=1`）后端默认关闭 `/docs`、`/redoc`、`/openapi.json`（返回 404）；Worker 仍保留这三条代理路由，后端 404 原样透传。临时需要 Swagger 时在 `backend/.env` 设 `DOCS_ENABLED=1` 并重启服务（用完去掉） |
| R2 | 桶 `updusk-backups` 已存在（2026-12-30 建）；API token `updusk-r2-backup` + 本机 rclone remote `r2updusk` 已配置，备份自动上传至 `updusk-backups/forex/`（见 §8.3）；旧 `r2:` remote 属另一账号不可复用 |

> 管理工作 token 只存本机，不入库；所有改动都可以用 Cloudflare API 复现（控制台同样可改）。
>
> **安全头说明（实测 2026-12-31）**：`https://updusk.com/`、`/assets/*`、SPA 深链返回 `X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy`、`Permissions-Policy` 与 `Strict-Transport-Security`（来自 `_headers` + zone HSTS）；`/health`、`/api/*` 另带 `Cross-Origin-Opener-Policy: same-origin` 和 `Permissions-Policy: ..., payment=()`（来自 Worker）。`frontend/public/_headers` 在 Workers Static Assets 下**对静态资源生效**（需随 `wrangler deploy` 一起上传 `dist/_headers`），但对 Worker 代理路径不生效——两边都配，互为兜底。
> **可选 CSP**：SPA 的 `index.html` 由资产层直出、不经 Worker，目前没有 CSP。要加的话在 `frontend/public/_headers` 的 `/*` 块补 `Cross-Origin-Opener-Policy: same-origin` 与 `Content-Security-Policy`（值可直接用 `cloudflare/worker.js` 里 `HTML_CSP`），然后 `npm run build` + `wrangler deploy`，并用真浏览器回归登录页（Vue/Element Plus 需要 `style-src 'unsafe-inline'`）。

## 6. VPS 要求

- **最低 1 vCPU / 2 GB 内存 / 20 GB 盘**（Postgres ~300MB + uvicorn ~200MB + cloudflared ~50MB，外加系统与页面缓存）。
  1C1G 配 2GB swap 也能跑，但推荐老实 2G。
- **可以不买公网 IP**：NAT VPS / 内网机都行；只需要能**出站**访问 Cloudflare（HTTPS 443）。
- 不需要开任何入站端口（80/443/22 都不用对外；SSH 走厂商控制台/内网）。
- 系统：Ubuntu 22.04/24.04 或任意装得动 Docker 的 Linux。
- 对比原方案（4C8G + 公网 IP + 自管证书/反代）：配置要求与费用明显下降，性能不降（§4）。

## 7. VPS 首次部署步骤

```bash
# 1) 装 Docker（Ubuntu）
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker "$USER" && newgrp docker   # 重新登录生效

# 2) 拉代码
sudo mkdir -p /opt/forex && sudo chown "$USER" /opt/forex
git clone https://github.com/btc3149-bit/waihui.git /opt/forex
cd /opt/forex

# 3) 配置 .env（不入库；chmod 600）
cp .env.example .env
chmod 600 .env
# 必填：
#   POSTGRES_PASSWORD / FOREX_APP_PASSWORD / JWT_SECRET / ADMIN_USERNAME / ADMIN_PASSWORD / PAYOUT_ENC_KEY
#   CLOUDFLARE_TUNNEL_TOKEN   （Cloudflare 后台 Zero Trust → Networks → Tunnels → waihui-vps 里复制）
vi .env

# 4) 构建并启动（首次 3~5 分钟：前端构建 + 后端依赖）
docker compose up -d --build

# 5) 看日志
docker compose logs -f api          # 应见 seed → RLS 迁移 → uvicorn 启动
docker compose logs -f cloudflared  # 应见 "Registered tunnel connection"

# 6) 本机验证（回环）
curl -s http://127.0.0.1:8000/health          # {"status":"ok"}

# 7) 公网验证（走 Cloudflare：Worker 静态 + Worker 代理 + 隧道）
curl -s https://updusk.com/health             # {"status":"ok"}
curl -sI https://updusk.com/ | head -5        # 200 text/html（index.html）
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://updusk.com/api/v1/auth/login \
  -H 'Content-Type: application/json' -d '{"username":"nobody","password":"x"}'   # 401/422 都说明 API 通了
curl -s https://api.updusk.com/health         # 直连 API 子域（MT5 connector 用这个）
```

验证 RLS 已生效（与原部署文档一致）：

```bash
docker exec forex-db psql -U forex -d forex -tAc "select count(*) from pg_policies where schemaname='public'"   # 20
docker exec forex-db psql -U forex -d forex -tAc "select rolname, rolsuper, rolbypassrls from pg_roles where rolname='forex_app'"  # f | f
```

常用运维：

```bash
docker compose ps                 # db / api / cloudflared 三容器
docker compose restart api        # 只重启 API
docker compose up -d --build      # 升级（git pull 后）
docker compose logs -f cloudflared
```

## 8. 备份（本机自动备份 + R2 异地备份均已落地）

### 8.1 当前 origin = 本机 Windows（已落地，2026-12-31）

- 脚本 [`scripts/local-backup.ps1`](../scripts/local-backup.ps1)（复用 `scripts/backup.sh`：`docker exec forex-pg pg_dump -Fc` → openssl AES-256-CBC/PBKDF2 加密 → `<repo>/backups/forex-YYYYMMDD-HHMMSS.dump.enc` → 保留策略 日 7 / 周 4 / 月 6）：
  - `run` 立即备份（默认）
  - `status` 查看备份文件、计划任务、口令来源、日志位置
  - `install-task` / `remove-task` 注册/删除计划任务 `ForexBackup`
  - `restore-test` 恢复演练：把最新备份（或 `-BackupFile` 指定）恢复到临时库 `forex_restore_test`，与生产库逐项核对行数后**自动删除临时库**（绝不碰生产库 `forex`）
- 计划任务 `ForexBackup`：每日 **03:15**，`StartWhenAvailable`（关机/睡眠错过则下次开机或登录后补跑），限时 15 分钟，隐藏窗口。
- 备份口令：用户环境变量 `BACKUP_PASSPHRASE` 优先，其次 `%USERPROFILE%\.capy\work\updusk_backup_pass.txt`（仅当前用户可读，不入库）。**丢失口令即备份无法解密——请另外抄一份到密码管理器。**
- 日志：`%USERPROFILE%\.capy\work\updusk_backup.log`（超过 1MB 自动轮转为 `.old`）。
- 2026-12-31 实测：手动 `run` 成功（`backups/forex-20261231-091502.dump.enc`，108 KB）；`Start-ScheduledTask -TaskName ForexBackup` 触发成功（`LastTaskResult=0`）；恢复演练 9 项计数全部一致（public 表 21 / tenants 1 / users 5 / member_nodes 4 / settlements 1 / settlement_items 3 / commission_entries 5 / period_summaries 1 / audit_logs 19）后临时库已删除（残留 0）。
- VPS 接管后：按 §8.2 用 cron；本机任务可 `local-backup.ps1 remove-task` 停用。

### 8.2 VPS（docker compose）备份与 R2

- R2 桶：`updusk-backups`（Cloudflare 账号内；加密文件放 `updusk-backups/forex/`）。
- 上传用 rclone（S3 API）。先在 Cloudflare 后台 R2 → Manage R2 API Tokens 建一个 Object Read & Write
  token（得到 Access Key ID / Secret Access Key，只存 VPS 的 rclone 配置，不入库），然后：

```bash
# VPS 上装 rclone 并配置 remote（名称示例：r2updusk，与 Windows 本机约定同名）
rclone config        # New remote → s3 → provider Cloudflare → 填 access_key_id / secret_access_key
                     # endpoint = https://<account_id>.r2.cloudflarestorage.com

# 手动跑一遍（R2_REMOTE 非空且装了 rclone 时，backup.sh 在自检通过后自动上传）
BACKUP_PASSPHRASE='<备份口令>' PG_CONTAINER=forex-db BACKUP_DIR=/var/backups/forex \
  R2_REMOTE=r2updusk:updusk-backups/forex scripts/backup.sh

# cron（每天 03:15；口令放密码管理器，别和备份放一起）
15 3 * * * cd /opt/forex && BACKUP_PASSPHRASE='<口令>' PG_CONTAINER=forex-db BACKUP_DIR=/var/backups/forex R2_REMOTE=r2updusk:updusk-backups/forex scripts/backup.sh >> /var/log/forex-backup.log 2>&1
```

- 恢复步骤同 `部署文档.md` §4（`scripts/restore.sh`），下载 R2 里的 `.dump.enc` 再恢复。
- 不设 `R2_REMOTE` 或没装 rclone 时脚本会跳过上传，只做本地备份。

### 8.3 R2 异地备份现状（已打通，2026-12-31）

- 桶 `updusk-backups` 已存在（2026-12-30 建）。
- **已配置（2026-12-31）**：用账号用户的原始 API token 经 `POST /user/tokens` 创建了 `updusk-r2-backup`（权限组仅 `Workers R2 Storage Bucket Item Read` + `Write`，作用域账号 a99e…）；R2 的 S3 凭证 = `Access Key ID: token id`、`Secret Access Key: sha256(token value)`，已写入仅本机文件 `C:/Users/76953/.capy/work/updusk_r2_token.json` 与 rclone remote **`r2updusk`**（`C:/Users/76953/AppData/Roaming/rclone/rclone.conf`，含 `no_check_bucket = true`——不加的话 rclone 上传前会尝试 CreateBucket 被 403 拒绝）。旧 `r2:` remote 属另一账号不可复用。
- 若日后要重配：Cloudflare 后台 → **R2 → Manage R2 API Tokens** 或再走 `POST /user/tokens`（permission_groups 同上）→ 把 id 与 sha256(value) 填入 `r2updusk` remote。
- 配好后**无需改任何东西**：`scripts/local-backup.ps1 run` 发现 rclone 里存在名为 `r2updusk` 的 remote 时，自动以 `R2_REMOTE=r2updusk:updusk-backups/forex` 调 `backup.sh` 上传（也可用 `-R2Remote` 或环境变量 `FOREX_R2_REMOTE` 显式指定）；上传失败只告警，不影响本地备份判成功。
- 验证（已实测 2026-12-31）：`scripts/local-backup.ps1 run` 输出「已上传 R2：r2updusk:updusk-backups/forex/forex-20261231-100756.dump.enc」，`rclone ls r2updusk:updusk-backups/forex` 可见 108.2 KB 加密备份。

## 9. 费用（估算）

| 项 | 费用 |
|---|---|
| Cloudflare Free：DNS / CDN / TLS / HTTP3 / Brotli / 无限静态资源请求 / Workers 每天 10 万请求 | **0 元** |
| Cloudflare Tunnel（远程管理） | **0 元** |
| R2：10 GB 存储 + 每月 100 万次 A 类操作免费（加密备份每份百 KB ~ 几 MB） | **0 元** |
| VPS 1C2G（NAT/内网机，无公网 IP 也可） | 约 ¥15~40/月（看服务商；有公网 IP 的 1C2G 也够用） |

合计：Cloudflare 侧 0 元；VPS 从原方案的 4C8G 降到 1C2G，省下的就是主机费。

## 10. 限制与注意

- **Workers 免费额度 10 万请求/天**：只有走 Worker 的请求计数——同源 `/api/*`、`/health`、`/docs`、`/openapi.json`
  以及 `www` 跳转/静态资源之外的请求。**静态资源请求（Static Assets）免费且不限量**。
  超限当天同源 API 会失败；届时升级 Workers Paid（$5/月）即可，或让前端改用 `https://api.updusk.com` 直连（需要加 CORS）。
  MT5 connector / PAMM 直接打 `api.updusk.com`（CNAME → 隧道），**不经 Worker，不占额度**。
- **登录防爆破的 IP 维度**：走隧道后 uvicorn 看到的 TCP 对端是 cloudflared 的 `127.0.0.1`。
  `auth.py` 的 `_client_ip()` 在对端为回环地址时采信 Cloudflare 写入的 `CF-Connecting-IP`（同机 Caddy 反代则取 `X-Forwarded-For` 第一跳），
  所以「同一 (用户名, IP) 5 次失败锁 15 分钟」仍按真实客户端 IP 生效；直连（非回环对端）不采信这些头，防伪造。
  另外 Cloudflare 边缘限流（按真实客户端 IP）先挡一层。
- **Cloudflare Free 的限流规则条数有限**（Free 套餐 1 条）——只给 `POST /api/v1/auth/login` 用。
- **Cloudflare 卡住时全站不可用**：这是把入口交给边缘的代价；Cloudflare 免费套餐自带 DDoS 防护，SLA 高于自建。
- 便宜 VPS 通常无快照：备份（本地 + R2）是唯一兜底。
- 数据库仍是唯一真源，在 VPS 的 `pgdata` 卷里，不要随手 `docker compose down -v`。
- 管理用的 Cloudflare API token 只在本机（不入库、不进仓库）；轮换时同步更新 `CLOUDFLARE_TUNNEL_TOKEN` 以外的东西即可（隧道 token 与 API token 是两回事）。

## 11. 回滚

| 回滚到 | 做法 |
|---|---|
| 只停隧道（保留 Worker 静态） | `docker compose stop cloudflared`；同源 `/api/*` 会 502（静态还在） |
| 回到「有公网 IP + Caddy 反代」原方案 | 1) Cloudflare 后台删掉 Worker 路由 `updusk.com/*`、`www.updusk.com/*`；2) 把 `updusk.com` / `www` 的 DNS 指向 VPS 公网 IP（橙云，或灰云让 Caddy 直接签证书）；3) 按 `部署文档.md` §3 上 Caddy，反代 `127.0.0.1:8000`；4) `docker compose stop cloudflared`（或删 `cloudflared` 服务）。数据不受影响（卷 `pgdata` + R2 备份） |
| 回到「单机自托管静态」 | 同上，且删 `api.updusk.com` 的 CNAME（api 改由 Caddy 域名进入） |

## 12. 相关文档

- [`部署文档.md`](部署文档.md)（备选：公网 IP + Caddy 反代；含备份/升级/排错/环境变量全表）
- [`本机服务器.md`](本机服务器.md)（本机 Windows 直接跑）
- `connector/README.md`（Windows VPS 的 MT5 connector，推送到 `https://api.updusk.com`）
- `wallet_signer/README.md`（团队长本机签名器，不部署）
