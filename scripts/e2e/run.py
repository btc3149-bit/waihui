"""e2e 一键跑：起隔离库服务 → reset（建库 + RLS + seed + fixtures）→ Playwright 走查 → 收尾。

用法（仓库根）：
    python scripts/e2e/run.py
环境变量：
    E2E_DB           隔离库名（默认 forex_ui_e2e_sig）
    E2E_PORT         e2e 服务端口（默认 8010）
    E2E_SITE         走查目标（默认 http://127.0.0.1:<E2E_PORT>）
    E2E_SHOTS        截图/报告目录（默认 scripts/e2e/.out/shots）
    E2E_ADMIN_PASS   超管口令（默认取 ADMIN_PASSWORD，环境变量或 backend/.env）
    E2E_SKIP_RESET=1 跳过 reset（复用已建好的隔离库，只跑走查）
退出码：走查失败（有 FAIL 步骤 / pageError / 5xx）非 0。
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = Path(os.environ.get("FOREX_BACKEND") or HERE.parents[1] / "backend")
OUT = HERE / ".out"
DB = os.environ.get("E2E_DB", "forex_ui_e2e_sig")
PORT = os.environ.get("E2E_PORT", "8010")
SITE = os.environ.get("E2E_SITE", f"http://127.0.0.1:{PORT}")
SHOTS = os.environ.get("E2E_SHOTS", str(OUT / "shots"))

for _k in list(os.environ):
    if "proxy" in _k.lower():
        os.environ.pop(_k, None)


def _read_env_file(key: str) -> str | None:
    f = BACKEND / ".env"
    if not f.exists():
        return None
    for line in f.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            if k.strip() == key:
                return v.strip()
    return None


def _wait_health(url: str, proc: subprocess.Popen, timeout: float = 90.0) -> None:
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        if proc.poll() is not None:
            raise SystemExit(f"[e2e] 服务提前退出 rc={proc.returncode}，见 {OUT / 'serve.log'}")
        try:
            with urllib.request.urlopen(url + "/health", timeout=2) as r:
                if r.status == 200:
                    return
        except Exception as e:  # noqa: BLE001 — 还没起来
            last = str(e)
        time.sleep(0.5)
    raise SystemExit(f"[e2e] 服务 {timeout}s 未就绪（{url}/health: {last}），见 {OUT / 'serve.log'}")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["E2E_DB"] = DB
    env["E2E_PORT"] = PORT
    env["E2E_SITE"] = SITE
    env["E2E_SHOTS"] = SHOTS
    if not env.get("E2E_ADMIN_PASS"):
        pw = env.get("ADMIN_PASSWORD") or _read_env_file("ADMIN_PASSWORD") or ""
        if not pw:
            raise SystemExit("[e2e] 缺少 ADMIN_PASSWORD / E2E_ADMIN_PASS")
        env["E2E_ADMIN_PASS"] = pw
    Path(SHOTS).mkdir(parents=True, exist_ok=True)

    node = shutil.which("node")
    if not node:
        raise SystemExit("[e2e] 找不到 node")

    # 1) 先把隔离库建起来（DROP/CREATE + 建表 + seed + RLS）；服务启动时会连库，库必须先存在
    if env.get("E2E_SKIP_RESET") != "1":
        rc = subprocess.call([sys.executable, str(HERE / "reset.py"), "--no-fixtures"], env=env)
        if rc:
            return rc

    # 2) 起隔离库服务
    serve_log = open(OUT / "serve.log", "w", encoding="utf-8")
    server = subprocess.Popen(
        [sys.executable, str(HERE / "serve.py")],
        cwd=str(HERE),
        env=env,
        stdout=serve_log,
        stderr=subprocess.STDOUT,
    )
    try:
        _wait_health(SITE, server)
        print(f"[e2e] 服务就绪 {SITE}（隔离库 {DB}）")

        # 3) 走真实 HTTP API 造基础数据（租户/团队长/会员/接入实例）
        if env.get("E2E_SKIP_RESET") != "1":
            rc = subprocess.call([sys.executable, str(HERE / "fixtures.py")], env=env)
            if rc:
                return rc

        # 4) Playwright 走查
        walk = subprocess.call([node, str(HERE / "signal_walk.mjs")], cwd=str(HERE), env=env)
        report = Path(SHOTS) / "report.json"
        if report.exists():
            r = json.loads(report.read_text(encoding="utf-8"))
            print(f"[e2e] report: steps={r['total']} passed={r['passed']} failed={r['failed']} "
                  f"pageErrors={len(r.get('pageErrors', []))} net500={len(r.get('net500', []))} "
                  f"-> {report}")
        return walk
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=10)
        serve_log.close()


if __name__ == "__main__":
    sys.exit(main())
