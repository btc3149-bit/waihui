"""重置隔离库并重造 fixture：DROP DATABASE ... WITH (FORCE) → 建库 → bootstrap → fixtures。

用法：python scripts/e2e/reset.py   （需要 forex-pg 容器在跑；e2e 服务可保持运行）
环境变量：E2E_DB、E2E_PG_CONTAINER（默认 forex-pg）、E2E_PG_USER（默认 forex）
"""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = os.environ.get("E2E_DB", "forex_ui_e2e_sig")
PG = os.environ.get("E2E_PG_CONTAINER", "forex-pg")
PGUSER = os.environ.get("E2E_PG_USER", "forex")
psql = ["docker", "exec", PG, "psql", "-U", PGUSER, "-d", "postgres", "-c"]
print(subprocess.run(psql + [f'DROP DATABASE IF EXISTS "{DB}" WITH (FORCE)'], capture_output=True, text=True).stdout.strip())
print(subprocess.run(psql + [f'CREATE DATABASE "{DB}" OWNER {PGUSER}'], capture_output=True, text=True).stdout.strip())
for script in ("bootstrap.py", "fixtures.py"):
    r = subprocess.run([sys.executable, str(HERE / script)], capture_output=True, text=True)
    print(r.stdout.strip()[-400:] or r.stderr.strip()[-400:])
    if r.returncode:
        sys.exit(r.returncode)
