# cloudflare — 前端 Worker（Workers Static Assets）

`waihui-web`：用 Cloudflare Workers Static Assets 托管 `frontend/dist`（SPA），挂在
`updusk.com` 与 `www.updusk.com`；`/api/*`、`/health`、`/docs`、`/openapi.json`
由 Worker 反代到 `api.updusk.com`（Cloudflare Tunnel 入口，见 `docs/Cloudflare部署方案.md`）。

## 部署

```bash
cd frontend && npm run build          # 先在仓库根目录构建前端（public/_headers 会被拷进 dist）
cd ../cloudflare
CLOUDFLARE_API_TOKEN=... CLOUDFLARE_ACCOUNT_ID=... npx wrangler deploy
```

- `wrangler.toml` 里的 `[assets].directory = "../frontend/dist"` 相对本目录；**`wrangler deploy` 会把当前 `frontend/dist` 全量上传**——改了前端务必先 `npm run build` 再 deploy，部署后用无头浏览器回归登录页。
- `routes` 通过 zone `updusk.com` 的 Worker Routes 生效（无需单独改 DNS；A 记录保持开启代理即可）。
- 需要 token 具备：Workers Scripts Write、Workers Routes Write、Zone Read。
- 不设 `workers_dev`（不生成 `*.workers.dev` 默认域名）。

## 安全响应头

- `run_worker_first` 只列了 `/api/*`、`/health`、`/docs`、`/openapi.json`，所以静态资源由资产层直出（不占 Worker 请求额度），Worker 的 `fetch` 只处理这些路径。
- 两层都下发安全头，互为兜底：
  - 静态资源：`frontend/public/_headers`（随 `dist/_headers` 一起上传）→ `X-Content-Type-Options` / `X-Frame-Options` / `Referrer-Policy` / `Permissions-Policy`；
  - Worker 路径：`worker.js` 的 `harden()` → 同样 4 项 + `Cross-Origin-Opener-Policy: same-origin`，`text/html` 响应再加 `Content-Security-Policy`（`HTML_CSP`）。
- HSTS 在 zone 设置里开（`security_header.strict_transport_security`，max_age 180 天，includeSubdomains），不在 Worker 里重复设。
- 实测（2026-12-31）：`https://updusk.com/` 200 + 4 项安全头 + HSTS；`/health` 200 + 5 项 + HSTS；`POST /api/v1/auth/login` 错密码 401 正常透传。
