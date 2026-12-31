"""上线前加固回归：API 文档开关、安全响应头、请求体上限、生产配置自检、seed 口令强度、500 不泄露细节。"""
import os

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import main as main_mod
from app import seed as seed_mod
from app.config import Settings, settings
from app.schemas import CsvImportIn, LoginIn, SettlementImportIn


def _prod_env(monkeypatch):
    """构造一套满足生产启动自检的环境变量（其余环境变量保持不变）。"""
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("ENV", raising=False)
    monkeypatch.setenv("DATABASE_URL", os.environ.get("DATABASE_URL") or "postgresql+psycopg2://u:p@h/db")
    monkeypatch.setenv("DATABASE_APP_URL", os.environ.get("DATABASE_APP_URL") or "postgresql+psycopg2://u:p@h/db")
    monkeypatch.setenv("JWT_SECRET", "s" * 48)
    monkeypatch.setenv("PAYOUT_ENC_KEY", Fernet.generate_key().decode())
    monkeypatch.delenv("DOCS_ENABLED", raising=False)


def test_docs_enabled_follows_env_and_explicit_flag(monkeypatch):
    _prod_env(monkeypatch)
    # 生产环境默认关闭 API 文档
    assert Settings().docs_enabled is False
    # 显式 DOCS_ENABLED=1 才开启
    monkeypatch.setenv("DOCS_ENABLED", "1")
    assert Settings().docs_enabled is True
    # 开发环境默认开启；显式 DOCS_ENABLED=0 可关闭
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("DOCS_ENABLED", "0")
    assert Settings().docs_enabled is False
    monkeypatch.delenv("DOCS_ENABLED", raising=False)
    assert Settings().docs_enabled is True
    monkeypatch.setenv("APP_ENV", "test")
    assert Settings().docs_enabled is True


def test_production_requires_valid_payout_enc_key(monkeypatch):
    _prod_env(monkeypatch)
    monkeypatch.delenv("PAYOUT_ENC_KEY", raising=False)
    with pytest.raises(RuntimeError, match="PAYOUT_ENC_KEY"):
        Settings()
    monkeypatch.setenv("PAYOUT_ENC_KEY", "not-a-fernet-key")
    with pytest.raises(RuntimeError, match="Fernet"):
        Settings()
    monkeypatch.setenv("PAYOUT_ENC_KEY", Fernet.generate_key().decode())
    assert Settings().payout_enc_key


def test_production_requires_database_urls_and_jwt(monkeypatch):
    _prod_env(monkeypatch)
    db_url = os.environ["DATABASE_URL"]
    app_url = os.environ["DATABASE_APP_URL"]
    # 缺 DATABASE_URL
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        Settings()
    monkeypatch.setenv("DATABASE_URL", db_url)
    # 缺 DATABASE_APP_URL（不配则回落 superuser，RLS 隔离静默失效）
    monkeypatch.delenv("DATABASE_APP_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_APP_URL"):
        Settings()
    monkeypatch.setenv("DATABASE_APP_URL", app_url)
    # 缺 JWT_SECRET
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        Settings()
    # 都齐了才允许启动
    monkeypatch.setenv("JWT_SECRET", "s" * 48)
    assert Settings().database_app_url == app_url
    # 开发环境允许缺省（保持原有开发体验）
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_APP_URL", raising=False)
    monkeypatch.delenv("PAYOUT_ENC_KEY", raising=False)
    monkeypatch.delenv("JWT_SECRET", raising=False)
    assert Settings().env == "dev"


def test_docs_routes_hidden_when_disabled(monkeypatch):
    monkeypatch.setattr(settings, "docs_enabled", False)
    with TestClient(main_mod.build_app()) as c:
        for path in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
            r = c.get(path)
            assert r.status_code == 404, (path, r.status_code)
            assert "swagger" not in r.text.lower()
        assert c.get("/health").status_code == 200
    monkeypatch.setattr(settings, "docs_enabled", True)
    with TestClient(main_mod.build_app()) as c:
        assert c.get("/docs").status_code == 200
        spec = c.get("/openapi.json")
        assert spec.status_code == 200
        assert spec.json()["info"]["title"].startswith("EA 盈利分成")


def test_security_headers_on_api_and_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert "permissions-policy" in r.headers
    # 明文 http 不发 HSTS；经反代/Cloudflare（https）才发
    assert "strict-transport-security" not in r.headers
    r_https = client.get("/health", headers={"x-forwarded-proto": "https"})
    assert r_https.headers["strict-transport-security"].startswith("max-age=31536000")
    # API 响应禁止缓存（含令牌/资金数据）
    r_api = client.get("/api/v1/auth/me")
    assert r_api.status_code == 401
    assert r_api.headers["cache-control"] == "no-store"
    assert r_api.headers["x-content-type-options"] == "nosniff"
    assert r_api.headers["x-frame-options"] == "DENY"


def test_oversized_body_rejected_413(monkeypatch):
    monkeypatch.setattr(settings, "max_body_bytes", 512)
    with TestClient(main_mod.build_app()) as c:
        # 带 Content-Length：看头即拒
        big = b'{"username":"' + b"a" * 600 + b'","password":"x"}'
        r = c.post("/api/v1/auth/login", content=big, headers={"content-type": "application/json"})
        assert r.status_code == 413
        assert r.json()["detail"] == "请求体过大"
        assert r.headers["x-content-type-options"] == "nosniff"

        # 不带 Content-Length（chunked）：边读边计数同样拦截
        def gen():
            yield b'{"username":"' + b"a" * 300
            yield b"b" * 300 + b'","password":"x"}'

        r_chunked = c.post("/api/v1/auth/login", content=gen(), headers={"content-type": "application/json"})
        assert r_chunked.status_code == 413
        assert r_chunked.json()["detail"] == "请求体过大"

        # 上限以内的正常请求不受影响
        r_ok = c.post("/api/v1/auth/login", json={"username": "nobody", "password": "whatever1"})
        assert r_ok.status_code == 401


def test_input_schema_limits():
    # CSV 上限 200 万字符
    with pytest.raises(ValidationError):
        CsvImportIn(period="2026-11", broker="ICMarkets", csv="x" * 2_000_001)
    assert CsvImportIn(period="2026-11", broker="ICMarkets", csv="record_type,investor_account\n").csv
    # 结算明细条数上限 5000
    item = {"investor_account": "880001", "member_username": "m1", "net_profit": "1", "performance_fee": "0.2"}
    with pytest.raises(ValidationError):
        SettlementImportIn(period="2026-11", broker="ICMarkets", items=[item] * 5001)
    assert len(SettlementImportIn(period="2026-11", broker="ICMarkets", items=[item] * 5000).items) == 5000
    # 登录字段限长（防超长用户名撑大防爆破计数表、避免超长口令空跑 PBKDF2）
    with pytest.raises(ValidationError):
        LoginIn(username="a" * 65, password="x1")
    with pytest.raises(ValidationError):
        LoginIn(username="a", password="x" * 129)
    with pytest.raises(ValidationError):
        LoginIn(username="", password="x1")
    assert LoginIn(username="admin", password="Admin12345").username == "admin"


def test_unhandled_exception_returns_generic_500(monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("internal-detail-secret-xyz")

    monkeypatch.setattr("app.routers.auth.verify_password", boom)
    with TestClient(main_mod.app, raise_server_exceptions=False) as c:
        r = c.post("/api/v1/auth/login", json={"username": "admin", "password": "whatever1"})
        assert r.status_code == 500
        assert r.json() == {"detail": "服务器内部错误"}
        assert "internal-detail-secret-xyz" not in r.text
        assert "Traceback" not in r.text
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["cache-control"] == "no-store"


def test_seed_production_requires_strong_explicit_password(monkeypatch):
    from app.database import AdminSessionLocal
    from app.models import User
    from app.security import verify_password

    monkeypatch.setattr(seed_mod.settings, "env", "production")
    monkeypatch.setenv("ADMIN_USERNAME", "seed_prod_admin")
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("ADMIN_RESET_PASSWORD", raising=False)

    # 生产环境未设 ADMIN_PASSWORD：首次创建失败，不会用默认口令建号
    with pytest.raises(SystemExit):
        seed_mod.seed()
    db = AdminSessionLocal()
    try:
        assert db.query(User).filter_by(username="seed_prod_admin").count() == 0
    finally:
        db.close()

    # 显式弱口令（仅字母/不足 8 位）：拒绝
    monkeypatch.setenv("ADMIN_PASSWORD", "abcdefgh")
    with pytest.raises(SystemExit):
        seed_mod.seed()
    monkeypatch.setenv("ADMIN_PASSWORD", "Ab1")
    with pytest.raises(SystemExit):
        seed_mod.seed()

    # 强口令：创建成功
    monkeypatch.setenv("ADMIN_PASSWORD", "StrongPass123")
    seed_mod.seed()
    db = AdminSessionLocal()
    try:
        u = db.query(User).filter_by(username="seed_prod_admin").one()
        assert verify_password("StrongPass123", u.password_hash)
    finally:
        db.close()

    # 已存在时默认不改口令
    monkeypatch.setenv("ADMIN_PASSWORD", "OtherStrong456")
    seed_mod.seed()
    db = AdminSessionLocal()
    try:
        u = db.query(User).filter_by(username="seed_prod_admin").one()
        assert verify_password("StrongPass123", u.password_hash)
    finally:
        db.close()

    # 设了 ADMIN_RESET_PASSWORD=1 但没给 ADMIN_PASSWORD：拒绝（不会静默重置成默认口令）
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.setenv("ADMIN_RESET_PASSWORD", "1")
    with pytest.raises(SystemExit):
        seed_mod.seed()
    db = AdminSessionLocal()
    try:
        u = db.query(User).filter_by(username="seed_prod_admin").one()
        assert verify_password("StrongPass123", u.password_hash)
    finally:
        db.close()

    # 重置 + 强口令：生效
    monkeypatch.setenv("ADMIN_PASSWORD", "NewStrong456")
    seed_mod.seed()
    db = AdminSessionLocal()
    try:
        u = db.query(User).filter_by(username="seed_prod_admin").one()
        assert verify_password("NewStrong456", u.password_hash)
    finally:
        db.close()
