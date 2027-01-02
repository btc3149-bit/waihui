"""e2e 基础数据：超管登录 → 建租户/团队长 + 两个会员 + 券商接入实例（都走真实 HTTP API）。

用法（先起 scripts/e2e/serve.py）：python scripts/e2e/fixtures.py
环境变量：E2E_SITE（默认 http://127.0.0.1:8010）、FOREX_BACKEND（读 ADMIN_* 口令）
"""
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

BACKEND = Path(os.environ.get("FOREX_BACKEND") or Path(__file__).resolve().parents[2] / "backend")
BASE = os.environ.get("E2E_SITE", "http://127.0.0.1:8010").rstrip("/") + "/api/v1"

for _k in list(os.environ):
    if "proxy" in _k.lower():
        os.environ.pop(_k, None)

ENV = dict(os.environ)
_env_file = BACKEND / ".env"
if _env_file.exists():  # CI 里没有 .env，全部走环境变量
    for line in _env_file.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            ENV.setdefault(k.strip(), v.strip())


def call(path, method="GET", payload=None, token=None):
    data = json.dumps(payload).encode() if payload is not None else None
    hdr = {"Content-Type": "application/json"} if data else {}
    if token:
        hdr["Authorization"] = "Bearer " + token
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=hdr)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read().decode("utf-8", "replace")
            return r.status, (json.loads(body) if body.strip() else None)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def login(u, p):
    st, r = call("/auth/login", "POST", {"username": u, "password": p})
    assert st == 200, (st, r)
    return r["access_token"]


adm = login(ENV["ADMIN_USERNAME"], ENV["ADMIN_PASSWORD"])
print("admin ok")
st, t = call(
    "/tenants",
    "POST",
    {
        "name": "E2E 团队",
        "code": "e2esignal",
        "leader_username": "e2e_leader",
        "leader_password": "leader-pass1",
        "platform_route": "escrow",
    },
    adm,
)
assert st == 200, (st, t)
tid = t["id"]
print("tenant:", tid)
lead = login("e2e_leader", "leader-pass1")
for uname in ("e2e_m1", "e2e_m2"):
    st, r = call("/members", "POST", {"username": uname, "password": "member-pass1"}, lead)
    assert st == 200, (uname, st, r)
    print("member", uname, r.get("user_id"))

brokers = call("/platform/brokers", token=adm)[1]
ec = [b for b in brokers if b["code"] == "ecmarkets"][0]
st, r = call(
    "/platform/connections",
    "POST",
    {
        "name": "实例 E2EMASTER01",
        "kind": "mt5",
        "tenant_id": tid,
        "broker_id": ec["id"],
        "master_account": "E2EMASTER01",
        "mt5_server": "ECMarkets-Live",
        "fee_rate": "0.20",
        "deal_types": [2],
        "hwm_flag": True,
        "issue_key": False,
    },
    adm,
)
assert st == 200, (st, r)
print("connection:", r.get("id"))
print("fixtures ok")
