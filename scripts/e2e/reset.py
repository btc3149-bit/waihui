"""重置隔离库并重造 fixture：DROP DATABASE ... WITH (FORCE) → 建库 → bootstrap → fixtures。

用法：python scripts/e2e/reset.py   （e2e 服务可保持运行；DROP 会踢掉旧连接）
       python scripts/e2e/reset.py --no-fixtures   （只建库 + RLS + seed，fixtures 稍后单独跑）
环境变量：
    E2E_DB        隔离库名（默认 forex_ui_e2e_sig）
    FOREX_BACKEND backend 目录（默认按仓库相对路径推导）
连接参数复用 DATABASE_URL（环境变量优先，backend/.env 兜底），只把库名换成 postgres 做 DROP/CREATE；
不依赖 docker，本机与 CI 通用。
"""
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg2
from psycopg2 import sql

HERE = Path(__file__).resolve().parent
DB = os.environ.get("E2E_DB", "forex_ui_e2e_sig")
BACKEND = Path(os.environ.get("FOREX_BACKEND") or HERE.parents[1] / "backend")


def _database_url() -> str:
    env = dict(os.environ)
    env_file = BACKEND / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip())
    url = env.get("DATABASE_URL")
    if not url:
        raise SystemExit("[reset] 缺少 DATABASE_URL（环境变量或 backend/.env）")
    return url


def _admin_dsn() -> str:
    p = urlsplit(_database_url())
    return urlunsplit(("postgresql", p.netloc, "/postgres", "", ""))


def main() -> None:
    conn = psycopg2.connect(_admin_dsn())
    conn.autocommit = True  # DROP/CREATE DATABASE 不能在事务里
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (DB,))
            if cur.fetchone():
                cur.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(DB)))
                print("dropped", DB)
            cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DB)))
            print("created", DB)
    finally:
        conn.close()

    scripts = ["bootstrap.py"]
    if "--no-fixtures" not in sys.argv:
        scripts.append("fixtures.py")
    for script in scripts:
        r = subprocess.run([sys.executable, str(HERE / script)], capture_output=True, text=True)
        print(r.stdout.strip()[-400:] or r.stderr.strip()[-400:])
        if r.returncode:
            print(r.stderr.strip()[-2000:], file=sys.stderr)
            sys.exit(r.returncode)
    print("reset ok")


if __name__ == "__main__":
    main()
