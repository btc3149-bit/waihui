import os
from pathlib import Path

import pytest

pytest_plugins = []


def pytest_configure(config):
    config.addinivalue_line("markers", "rls: RLS 数据库层隔离测试（跳过常规 reset_db）")


BACKEND_DIR = Path(__file__).resolve().parent.parent
_env = BACKEND_DIR / ".env"
if _env.exists():
    for raw in _env.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

from fastapi.testclient import TestClient  # noqa: E402

from app.database import AdminSessionLocal, Base, engine_admin  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.security import hash_password  # noqa: E402

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin-test-pass"

_RLS_SQL = (BACKEND_DIR / "migrations" / "001_rls.sql").read_text(encoding="utf-8")


def apply_rls():
    """把 RLS 策略重新施加到当前测试库（drop_all/create_all 会把策略一起删掉）。

    这样所有业务测试都在 RLS 生效（forex_app 角色）下运行，能抓到“漏了 tenant 过滤”的回归。
    """
    import psycopg2

    from app.config import settings

    raw = settings.database_url.replace("postgresql+psycopg2://", "postgresql://")
    conn = psycopg2.connect(raw)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(_RLS_SQL)
    finally:
        conn.close()


@pytest.fixture(autouse=True)
def reset_db(request):
    # RLS 测试有自己的 fixture（rls_env），跳过常规重置
    if "rls" in request.node.keywords:
        yield
        return
    Base.metadata.drop_all(engine_admin)
    Base.metadata.create_all(engine_admin)
    apply_rls()
    from app.routers.auth import reset_login_limits

    reset_login_limits()
    db = AdminSessionLocal()
    db.add(
        User(
            role="super_admin",
            username=ADMIN_USERNAME,
            password_hash=hash_password(ADMIN_PASSWORD),
            display_name="平台超管",
        )
    )
    db.commit()
    db.close()
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def login(client: TestClient, username: str, password: str) -> dict:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def admin_headers(client: TestClient) -> dict:
    return login(client, ADMIN_USERNAME, ADMIN_PASSWORD)


def create_tenant(client: TestClient, headers: dict, code: str, leader: str, password: str = "leader-pass1", route: str = "escrow") -> dict:
    r = client.post(
        "/api/v1/tenants",
        json={
            "name": f"团队 {code}",
            "code": code,
            "leader_username": leader,
            "leader_password": password,
            "platform_route": route,
        },
        headers=headers,
    )
    assert r.status_code == 200, r.text
    return r.json()


def create_member(client: TestClient, headers: dict, username: str, parent_node_id: int | None = None) -> dict:
    body = {"username": username, "password": "member-pass1"}
    if parent_node_id is not None:
        body["parent_node_id"] = parent_node_id
    r = client.post("/api/v1/members", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()
