# Windows 开发环境（另一台 Windows 电脑接管本项目）

> 目标：在 Windows 上把仓库跑起来（后端 + 测试 + 前端），并能跑 `connector` / `wallet_signer` 的测试。
> 部署到服务器看 `docs/部署文档.md`，这里只讲本机开发。

## 1. 装工具

| 工具 | 版本 | 说明 |
|---|---|---|
| Git for Windows | 最新 | 装完 `git --version` 可用 |
| Python | 3.12（64 位） | 安装时勾选 **Add python.exe to PATH**；用 `py -3.12` 或 `python` |
| Node.js | 22 LTS | `node -v` / `npm -v` |
| PostgreSQL 15 | 15.x | 本机装 PostgreSQL 15（或用 Docker Desktop 起 postgres:15-alpine，二选一） |

## 2. 克隆代码

```powershell
cd D:\projects
git clone https://github.com/<你的 GitHub 用户名>/waihui.git
cd waihui
```

> 仓库是 private 的话，第一次 clone 会弹 GitHub 登录（或 `git config --global credential.helper manager`）。

## 3. 数据库（本机 PostgreSQL）

用 `psql`（PostgreSQL 自带）建账号和库——`forex` 要能**建角色**（RLS 迁移要 `CREATE ROLE forex_app`）：

```sql
CREATE USER forex WITH PASSWORD '换成你的密码' CREATEDB CREATEROLE;
CREATE DATABASE forex OWNER forex;
```

或者用 Docker：

```powershell
docker run -d --name forex-pg -e POSTGRES_USER=forex -e POSTGRES_PASSWORD=换成你的密码 -e POSTGRES_DB=forex -p 127.0.0.1:55432:5432 postgres:15-alpine
# 注意：docker 的 postgres 超级用户是 forex，建角色没问题
```

- 直接装 PostgreSQL 15 → 端口 5432；
- Docker 跑 → 端口按上面 `-p 127.0.0.1:55432:5432`；
- 下文以 55432 为例，按你的实际端口改 `DATABASE_URL`。

## 4. 后端

```powershell
# 仓库根目录建虚拟环境
python -m venv .venv
.\.venv\Scripts\activate
pip install -r backend\requirements.txt

# 复制 .env（.env 不入库，需要本地重建）
copy .env.example backend\.env
```

编辑 `backend\.env`（至少这些）：

```ini
DATABASE_URL=postgresql+psycopg2://forex:<你的数据库密码>@127.0.0.1:55432/forex
JWT_SECRET=随机长串（非 dev 环境必须配置，否则启动失败）
PAYOUT_ENC_KEY=用下面的命令生成

# 可选：RLS（应用连接用 forex_app 角色，受 RLS 约束）
# DATABASE_APP_URL=postgresql+psycopg2://forex_app:<FOREX_APP_PASSWORD>@127.0.0.1:55432/forex
```

生成 Fernet 密钥（给 `PAYOUT_ENC_KEY`）：

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

初始化 + RLS 迁移 + 跑测试：

```powershell
cd backend
$env:ADMIN_USERNAME="admin"; $env:ADMIN_PASSWORD="你的超管密码"
python -m app.seed            # 建表 + 创建平台超管
python -m app.migrate_rls     # 建 forex_app 角色 + 24 张表 RLS 策略（共 26 条策略，可重复执行）
python -m app.seed_catalog    # 接入目录初始条目（券商/交易所，幂等）

# 测试只允许打 *_test 库：conftest 会拒绝 DATABASE_URL 非 *_test，并把 DATABASE_APP_URL 改写到测试库
$env:DATABASE_URL="postgresql+psycopg2://forex:你的超管密码@127.0.0.1:55432/forex_test"
python -m pytest -q           # 期望 140 passed
```

> 如果 `FOREX_APP_PASSWORD` 设置了，`migrate_rls` 会用它设置 `forex_app` 的密码：
> `$env:FOREX_APP_PASSWORD="..."; python -m app.migrate_rls`；之后把 `DATABASE_APP_URL` 配上，测试就会在 RLS 生效下跑（`test_rls.py` 等 6 项）。
> 不配 `DATABASE_APP_URL` 时两个连接都用 superuser，业务功能照常，但 RLS 相关测试会自动跳过。

启动 API：

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000
# 打开 http://127.0.0.1:8000/docs （Swagger；仅 APP_ENV=dev 或 DOCS_ENABLED=1 时开启，生产默认关闭）或 /login（前端已构建时）
```

## 5. 前端

```powershell
cd frontend
npm install
npm run dev      # http://127.0.0.1:5173 ，/api 自动代理到 8000
npm run build    # 产出 dist/，后端（uvicorn）会直接托管：http://127.0.0.1:8000
```

> 历史说明：早期 macOS 机器上 `frontend/node_modules` 是指到外置盘的软链（不入库）；Windows 上正常 `npm install` 即可。

## 6. 子项目测试

```powershell
# connector（Windows 上可以真机跑 MT5 reader；纯测试不需要 MT5 包）
cd connector
pip install -r requirements.txt   # MetaTrader5 仅 win32 会装
python -m pytest -q               # 期望 25 passed（含 MT5 读取层 mock 5 项）

# 热钱包签名器
cd ..\wallet_signer
pip install -r requirements.txt   # eth-account / eth-utils
python -m pytest -q               # 期望 4 passed
```

## 7. 需要注意的点

- **`.env` 不入库**：Windows 上自己新建 `backend\.env`；不要 `git add -f`。
- 换行：仓库带 `.gitattributes`（`* text=auto eol=lf`，`*.sh` 强制 LF），`scripts/*.sh` 在 Git Bash / WSL 里跑。
- 端口冲突：本机 PostgreSQL 如果 5432 被占，用 55432（Docker 映射）或改 `DATABASE_URL`。
- 跑测试会**清空测试库**（`drop_all/create_all`），不要对生产库跑 pytest。
- 钱包助记词/私钥只放环境变量或交互输入（`wallet_signer` CLI 用 `getpass` / 环境变量），不要写进文件。
- 更多项目规则见根目录 `AGENTS.md`、`README.md`。
