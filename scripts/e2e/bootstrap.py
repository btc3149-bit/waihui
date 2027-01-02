"""e2e 隔离库初始化：建表 + seed + 目录条目 + RLS 迁移（全部指向 E2E_DB 隔离库，不碰生产）。

用法（在仓库根）：
    E2E_DB=forex_ui_e2e_sig python scripts/e2e/bootstrap.py
环境变量：
    E2E_DB        隔离库名（默认 forex_ui_e2e_sig）
    FOREX_BACKEND backend 目录（默认按仓库相对路径推导）
"""
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

BACKEND = Path(os.environ.get("FOREX_BACKEND") or Path(__file__).resolve().parents[2] / "backend")
DB = os.environ.get("E2E_DB", "forex_ui_e2e_sig")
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
env["PYTHONUTF8"] = "1"
for _k in ENV_KEYS:
    if _k in env:
        os.environ[_k] = env[_k]
assert os.environ["DATABASE_URL"].endswith("/" + DB), os.environ["DATABASE_URL"]
assert os.environ["DATABASE_APP_URL"].endswith("/" + DB), os.environ["DATABASE_APP_URL"]

sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)
from app.database import Base, engine_admin  # noqa: E402
import app.models  # noqa: E402,F401
from app.seed import seed  # noqa: E402
from app.seed_catalog import seed_catalog  # noqa: E402

Base.metadata.create_all(engine_admin)
seed()
seed_catalog()
sub_env = {k: v for k, v in os.environ.items() if "proxy" not in k.lower()}
print("migrate_rls rc:", subprocess.call([sys.executable, "-m", "app.migrate_rls"], env=sub_env, cwd=str(BACKEND)))
