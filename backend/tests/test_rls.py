"""RLS（行级安全）加固测试。

验证 PostgreSQL RLS 策略在数据库层强制租户隔离：
即使应用代码漏了 WHERE tenant_id = ?，数据库也会拦截跨租户访问。

这些测试需要 RLS 已启用（python -m app.migrate_rls）。
如果 RLS 未启用（测试环境用 superuser 连库），这些测试会跳过。
"""
import os
import pytest
from pathlib import Path
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import AdminSessionLocal, Base, engine_admin, rls_enabled
from app.models import MemberNode, Tenant, User
from app.security import hash_password


def _app_engine():
    """用 forex_app 角色创建引擎（受 RLS 约束）。"""
    app_url = settings.database_app_url
    return create_engine(app_url, pool_pre_ping=True, future=True)


def _setup_two_tenants():
    """用超管引擎建两个租户，各放一个成员节点。"""
    db = AdminSessionLocal()
    try:
        Base.metadata.drop_all(engine_admin)
        Base.metadata.create_all(engine_admin)
        # 超管
        db.add(User(id=1, role="super_admin", username="admin", password_hash=hash_password("x"), display_name="超管"))
        # 租户 A
        ta = Tenant(id=1, name="团队A", code="teamA", status="active", platform_route="escrow")
        tb = Tenant(id=2, name="团队B", code="teamB", status="active", platform_route="escrow")
        db.add_all([ta, tb])
        ua = User(id=10, tenant_id=1, role="tenant_leader", username="leaderA", password_hash=hash_password("x"))
        ub = User(id=20, tenant_id=2, role="tenant_leader", username="leaderB", password_hash=hash_password("x"))
        db.add_all([ua, ub])
        db.commit()
        na = MemberNode(id=100, tenant_id=1, user_id=10, status="active")
        nb = MemberNode(id=200, tenant_id=2, user_id=20, status="active")
        db.add_all([na, nb])
        db.commit()
    finally:
        db.close()


def _drop_all():
    db = AdminSessionLocal()
    try:
        Base.metadata.drop_all(engine_admin)
    finally:
        db.close()


@pytest.fixture(scope="module")
def rls_env():
    """如果 RLS 未启用，跳过整个模块。"""
    if not rls_enabled():
        pytest.skip("RLS 未启用（DATABASE_APP_URL 未配置），跳过 RLS 测试")
    _setup_two_tenants()
    # drop_all/create_all 会删掉 RLS 策略，需要重新执行迁移
    import psycopg2
    raw_url = settings.database_url.replace("postgresql+psycopg2://", "postgresql://")
    sql = (Path(__file__).resolve().parent.parent / "migrations" / "001_rls.sql").read_text(encoding="utf-8")
    conn = psycopg2.connect(raw_url)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
    finally:
        conn.close()
    yield
    _drop_all()


@pytest.mark.rls
def test_rls_blocks_cross_tenant_select(rls_env):
    """用 forex_app 角色，SET LOCAL app.tenant_id=1，只能看到租户 1 的行。"""
    eng = _app_engine()
    with Session(eng) as db:
        # 设租户上下文为 1
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        nodes = db.scalars(select(MemberNode)).all()
        tenant_ids = {n.tenant_id for n in nodes}
        assert tenant_ids == {1}, f"RLS 泄漏：看到了 {tenant_ids}"
        # 确认看不到租户 2 的节点
        assert all(n.id == 100 for n in nodes)


@pytest.mark.rls
def test_rls_blocks_cross_tenant_insert(rls_env):
    """用 forex_app 角色，SET LOCAL app.tenant_id=1，插入 tenant_id=2 的行应被拒绝。"""
    eng = _app_engine()
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        db.add(MemberNode(tenant_id=2, user_id=99, status="active"))
        with pytest.raises(Exception) as exc_info:
            db.commit()
        assert "policy" in str(exc_info.value).lower() or "rls" in str(exc_info.value).lower() or "violated" in str(exc_info.value).lower()


@pytest.mark.rls
def test_rls_super_admin_sees_null_tenant(rls_env):
    """超管（app.tenant_id 设为空）只能看到 tenant_id IS NULL 的行（超管自己）。"""
    eng = _app_engine()
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = ''"))
        users = db.scalars(select(User)).all()
        # 超管的 tenant_id IS NULL，应该能看到
        assert any(u.tenant_id is None for u in users)
        # 不应该看到租户 1 或 2 的用户
        tenant_user_ids = {u.id for u in users if u.tenant_id is not None}
        assert tenant_user_ids == set(), f"RLS 泄漏：超管看到了租户用户 {tenant_user_ids}"


@pytest.mark.rls
def test_rls_tenant_a_cannot_see_tenant_b(rls_env):
    """租户 A 的用户看不到租户 B 的任何数据。"""
    eng = _app_engine()
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        # 查 users
        users = db.scalars(select(User)).all()
        assert all(u.tenant_id == 1 for u in users), "租户 A 看到了租户 B 的用户"
        # 查 member_nodes
        nodes = db.scalars(select(MemberNode)).all()
        assert all(n.tenant_id == 1 for n in nodes), "租户 A 看到了租户 B 的节点"


@pytest.mark.rls
def test_rls_tenant_b_cannot_see_tenant_a(rls_env):
    """租户 B 的用户看不到租户 A 的任何数据。"""
    eng = _app_engine()
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '2'"))
        nodes = db.scalars(select(MemberNode)).all()
        assert all(n.tenant_id == 2 for n in nodes)
        assert all(n.id == 200 for n in nodes)


@pytest.mark.rls
def test_rls_tenant_reads_platform_rule_template(rls_env):
    """租户会话可读平台模板（tenant_id IS NULL），但只能改自己的覆盖行。"""
    from app.models import RuleConfig

    admin = AdminSessionLocal()
    try:
        admin.add(RuleConfig(tenant_id=None, config={"grade_rates": {"1": "0.15"}}))
        admin.add(RuleConfig(tenant_id=1, config={"matching_rate": "0.05"}))
        admin.add(RuleConfig(tenant_id=2, config={"matching_rate": "0.06"}))
        admin.commit()
    finally:
        admin.close()

    eng = _app_engine()
    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        template = db.scalar(select(RuleConfig).where(RuleConfig.tenant_id.is_(None)))
        assert template is not None and template.config["grade_rates"]["1"] == "0.15"
        assert db.scalar(select(RuleConfig).where(RuleConfig.tenant_id == 1)) is not None
        assert db.scalar(select(RuleConfig).where(RuleConfig.tenant_id == 2)) is None

        # 尝试篡改平台模板：UPDATE 策略只允许本租户行，模板保持不变
        db.execute(
            text("UPDATE rule_configs SET config = '{}'::json WHERE tenant_id IS NULL")
        )
        db.commit()

    with Session(eng) as db:
        db.execute(text("SET LOCAL app.tenant_id = '1'"))
        template = db.scalar(select(RuleConfig).where(RuleConfig.tenant_id.is_(None)))
        assert template.config["grade_rates"]["1"] == "0.15"

    admin = AdminSessionLocal()
    try:
        tpl = admin.scalar(select(RuleConfig).where(RuleConfig.tenant_id.is_(None)))
        assert tpl.config["grade_rates"]["1"] == "0.15"
    finally:
        admin.close()
