"""信号源会员自助上架：RLS 写策略（P0 spike / 数据库层护栏）。

验证的是**数据库层**（forex_app 角色 + 不经服务层 owner 校验）：
1. 设了 app.tenant_id 的会话能 INSERT/UPDATE 自己租户的 signal_sources 行；
2. 写别的租户 / 写 tenant_id IS NULL 的平台自营行 / 未设租户上下文的会话写任何行 → 被 RLS 拒绝或 0 行；
3. `signal_sources_read_all` 仍然全表可见（广场不被收窄：别家租户与平台自营都看得见）；
4. forex_app 没有被授予 DELETE（作者不得自删，由数据库权限兜底）。
"""
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import AdminSessionLocal, Base, engine_admin, rls_enabled
from app.models import RiskDisclosureAck, SignalSource, Tenant, User
from app.security import hash_password

pytestmark = pytest.mark.rls


def _app_engine():
    return create_engine(settings.database_app_url, pool_pre_ping=True, future=True)


def _apply_sql_file():
    import psycopg2

    raw = settings.database_url.replace("postgresql+psycopg2://", "postgresql://")
    sql = (Path(__file__).resolve().parent.parent / "migrations" / "001_rls.sql").read_text(encoding="utf-8")
    conn = psycopg2.connect(raw)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
    finally:
        conn.close()


def _assert_rls_error(exc: Exception):
    msg = str(exc).lower()
    assert ("row-level security" in msg) or ("policy" in msg) or ("insufficientprivilege" in msg) or ("permission denied" in msg), msg


@pytest.fixture(scope="module")
def sig_env():
    if not rls_enabled():
        pytest.skip("RLS 未启用（DATABASE_APP_URL 未配置），跳过 RLS 写策略测试")
    db = AdminSessionLocal()
    try:
        Base.metadata.drop_all(engine_admin)
        Base.metadata.create_all(engine_admin)
        db.add_all([
            Tenant(id=1, name="团队A", code="teamA", status="active", platform_route="escrow"),
            Tenant(id=2, name="团队B", code="teamB", status="active", platform_route="escrow"),
        ])
        db.commit()
        db.add_all([
            User(id=10, tenant_id=1, role="promoter", username="promoA", password_hash=hash_password("x")),
            User(id=20, tenant_id=2, role="promoter", username="promoB", password_hash=hash_password("x")),
        ])
        db.commit()
        # 超管写三条基线：平台自营（tenant_id NULL）+ A 租户 + B 租户
        db.add_all([
            SignalSource(code="plat-1", name="平台自营", status="running", tenant_id=None),
            SignalSource(code="a-1", name="A 的信号", status="raising", tenant_id=1, owner_user_id=10),
            SignalSource(code="b-1", name="B 的信号", status="raising", tenant_id=2, owner_user_id=20),
        ])
        db.commit()
    finally:
        db.close()
    _apply_sql_file()  # drop_all/create_all 会删掉策略，重放整份迁移
    yield
    db2 = AdminSessionLocal()
    try:
        Base.metadata.drop_all(engine_admin)
    finally:
        db2.close()


def _codes(admin_codes=None):
    db = AdminSessionLocal()
    try:
        return {s.code for s in db.scalars(select(SignalSource)).all()}
    finally:
        db.close()


def test_tenant_can_insert_own_row(sig_env):
    """租户 1 的会话能插自己租户的行（数据库层放行，owner 校验是服务层第二道）。"""
    eng = _app_engine()
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        db.add(SignalSource(code="a-self", name="A 自己上架的", status="draft", tenant_id=1, owner_user_id=10))
        db.commit()
    assert "a-self" in _codes()


def test_tenant_cannot_insert_other_tenant(sig_env):
    eng = _app_engine()
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        db.add(SignalSource(code="a-hack", name="越权给 B", status="draft", tenant_id=2, owner_user_id=10))
        with pytest.raises(Exception) as ei:
            db.commit()
        _assert_rls_error(ei.value)
        db.rollback()
    assert "a-hack" not in _codes()


def test_tenant_cannot_insert_platform_row(sig_env):
    """tenant_id IS NULL（平台自营）不能由租户会话创建。"""
    eng = _app_engine()
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        db.add(SignalSource(code="a-plat", name="伪平台自营", status="draft", tenant_id=None))
        with pytest.raises(Exception) as ei:
            db.commit()
        _assert_rls_error(ei.value)
        db.rollback()
    assert "a-plat" not in _codes()


def test_tenant_update_only_own_row(sig_env):
    """UPDATE 自己租户 1 行；UPDATE 别家/平台自营 0 行（不报错、静默 0 行）。"""
    eng = _app_engine()
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        assert db.execute(text("UPDATE signal_sources SET name = '改自己' WHERE code = 'a-1'")).rowcount == 1
        assert db.execute(text("UPDATE signal_sources SET name = '改别人' WHERE code = 'b-1'")).rowcount == 0
        assert db.execute(text("UPDATE signal_sources SET name = '改平台' WHERE code = 'plat-1'")).rowcount == 0
        db.commit()
    db = AdminSessionLocal()
    try:
        b = db.scalar(select(SignalSource).where(SignalSource.code == "b-1"))
        p = db.scalar(select(SignalSource).where(SignalSource.code == "plat-1"))
        a = db.scalar(select(SignalSource).where(SignalSource.code == "a-1"))
        assert b.name == "B 的信号" and p.name == "平台自营" and a.name == "改自己"
    finally:
        db.close()


def test_read_all_still_visible_after_write_policy(sig_env):
    """read_all(FOR SELECT USING(true)) 与新写的 FOR ALL 策略是 OR 关系：广场不被收窄。"""
    eng = _app_engine()
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        codes = set(db.scalars(text("SELECT code FROM signal_sources")).all())
        assert {"plat-1", "a-1", "b-1"} <= codes, f"租户 1 看到的行：{codes}"
        # 未设租户上下文的会话同样全表可读
    with Session(eng) as db:
        codes = set(db.scalars(text("SELECT code FROM signal_sources")).all())
        assert {"plat-1", "a-1", "b-1"} <= codes


def test_no_tenant_context_cannot_write(sig_env):
    """忘了设租户上下文：UPDATE 任何行都是 0 行（tenant_id IS NOT NULL 挡住了 NULL 行），INSERT 被拒。"""
    eng = _app_engine()
    with Session(eng) as db:
        assert db.execute(text("UPDATE signal_sources SET name = 'x' WHERE code = 'plat-1'")).rowcount == 0
        assert db.execute(text("UPDATE signal_sources SET name = 'x' WHERE code = 'a-1'")).rowcount == 0
        db.commit()
    with Session(eng) as db:
        db.add(SignalSource(code="noctx", name="无上下文写入", status="draft", tenant_id=1))
        with pytest.raises(Exception) as ei:
            db.commit()
        _assert_rls_error(ei.value)
        db.rollback()
    assert "noctx" not in _codes()


def test_no_delete_grant_for_app_role(sig_env):
    """作者不得自删：forex_app 没有 DELETE 权限（超管走 superuser 删不受影响）。"""
    eng = _app_engine()
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        with pytest.raises(Exception) as ei:
            db.execute(text("DELETE FROM signal_sources WHERE code = 'a-1'"))
        assert "permission denied" in str(ei.value).lower(), str(ei.value)
        db.rollback()
    assert "a-1" in _codes()


def test_risk_disclosure_ack_append_only_and_tenant_isolated(sig_env):
    """风险揭示留痕（G3）：租户只能写自己租户的行、看不到别家行；append-only 不授 UPDATE / DELETE。"""
    eng = _app_engine()
    # 1) 本租户可写（INSERT WITH CHECK 同租户）
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        db.add(RiskDisclosureAck(tenant_id=1, user_id=10, version="v1", ip="127.0.0.1"))
        db.commit()
    # 2) 写别家租户 → RLS 拒绝
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        db.add(RiskDisclosureAck(tenant_id=2, user_id=20, version="v1", ip="127.0.0.1"))
        with pytest.raises(Exception) as ei:
            db.commit()
        _assert_rls_error(ei.value)
        db.rollback()
    # 3) 租户 2 的会话看不到租户 1 的留痕；租户 1 能看到自己那条
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '2'"))
        assert db.execute(text("SELECT id FROM risk_disclosure_acks")).all() == []
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        assert len(db.execute(text("SELECT id FROM risk_disclosure_acks")).all()) == 1
    # 4) 留痕不可改、不可删（forex_app 无 UPDATE / DELETE 权限）
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        with pytest.raises(Exception) as ei:
            db.execute(text("UPDATE risk_disclosure_acks SET version = 'v9'"))
        assert ("permission denied" in str(ei.value).lower()) or ("row-level security" in str(ei.value).lower())
        db.rollback()
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        with pytest.raises(Exception) as ei:
            db.execute(text("DELETE FROM risk_disclosure_acks"))
        assert "permission denied" in str(ei.value).lower()
        db.rollback()
