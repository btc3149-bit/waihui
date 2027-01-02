"""e2e 后端服务（隔离库 + 直接托管 frontend/dist）。

用法：python scripts/e2e/serve.py   （前台运行，E2E_PORT 默认 8010）
环境变量：E2E_DB（默认 forex_ui_e2e_sig）、E2E_PORT（默认 8010）、FOREX_BACKEND
"""
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

BACKEND = Path(os.environ.get("FOREX_BACKEND") or Path(__file__).resolve().parents[2] / "backend")
DB = os.environ.get("E2E_DB", "forex_ui_e2e_sig")
PORT = int(os.environ.get("E2E_PORT", "8010"))
ENV_KEYS = (
    "DATABASE_URL",
    "DATABASE_APP_URL",
    "APP_ENV",
    "PYTHONUTF8",
    "ADMIN_PASSWORD",
    "ADMIN_USERNAME",
    "FOREX_APP_PASSWORD",
    "JWT_SECRET",
    "PAYOUT_ENC_KEY",
)

for _k in list(os.environ):
    if "proxy" in _k.lower():
        os.environ.pop(_k, None)
env = dict(os.environ)
env_file = BACKEND / ".env"
if env_file.exists():  # CI 里没有 .env，全部走环境变量
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            env.setdefault(k.strip(), v.strip())


def swap(url: str) -> str:
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, "/" + DB, p.query, p.fragment))


env["DATABASE_URL"] = swap(env["DATABASE_URL"])
env["DATABASE_APP_URL"] = swap(env["DATABASE_APP_URL"])
env["APP_ENV"] = "test"
for _k in ENV_KEYS:
    if _k in env:
        os.environ[_k] = env[_k]
assert os.environ["DATABASE_URL"].endswith("/" + DB)
assert os.environ["DATABASE_APP_URL"].endswith("/" + DB)

os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))
import uvicorn  # noqa: E402

uvicorn.run("app.main:app", host="127.0.0.1", port=PORT, log_level="warning")
