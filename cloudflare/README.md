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

- `wrangler.toml` 里的 `[assets].directory = "../frontend/dist"` 相对本目录。
- `routes` 通过 zone `updusk.com` 的 Worker Routes 生效（无需单独改 DNS；A 记录保持开启代理即可）。
- 需要 token 具备：Workers Scripts Write、Workers Routes Write、Zone Read。
- 不设 `workers_dev`（不生成 `*.workers.dev` 默认域名）。
