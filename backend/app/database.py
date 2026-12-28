"""数据库连接与会话。金额全程 Decimal（NUMERIC），禁用 float。

RLS 加固（双引擎设计）：
- engine_admin：用 superuser 连库，绕过 RLS（超管路由和平台运维用）
- engine：用 forex_app 角色连库，受 RLS 约束（团队长/推广员/connector 用）

生产环境配：
  DATABASE_URL=postgresql+psycopg2://forex:superuser_pw@host/db       （DDL/迁移/超管）
  DATABASE_APP_URL=postgresql+psycopg2://forex_app:<FOREX_APP_PASSWORD>@host/db （应用，受 RLS）

测试环境不配 DATABASE_APP_URL 时两个引擎都用 superuser（绕过 RLS）。

租户上下文：set_tenant_context(db, tenant_id) 记在 session.info 上，
由 after_begin 事件在**每个事务开始时**自动 set_config('app.tenant_id', ..., true)。
这样一次请求里多次 db.commit() 之后的新事务仍然带着租户上下文
（单纯 SET LOCAL 只在当前事务有效，commit 之后就丢了）。
"""
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

# 超管引擎（DDL/迁移/超管路由）：绕过 RLS
engine_admin = create_engine(settings.database_url, pool_pre_ping=True, future=True)

# 应用引擎（团队长/推广员/connector）：受 RLS 约束
_app_url = settings.database_app_url or settings.database_url
engine = create_engine(_app_url, pool_pre_ping=True, future=True)


class Base(DeclarativeBase):
    pass


# 应用会话工厂（受 RLS 约束）
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

# 超管会话工厂（绕过 RLS）
AdminSessionLocal = sessionmaker(bind=engine_admin, autoflush=False, expire_on_commit=False)


@event.listens_for(SessionLocal, "after_begin")
def _apply_tenant_context(session: Session, transaction, connection) -> None:
    """每次事务开始时重放 app.tenant_id（值来自 session.info，由 set_tenant_context 写入）。"""
    tid = session.info.get("tenant_id")
    if tid is not None:
        connection.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(tid)})


def get_db():
    """应用会话（受 RLS 约束）。

    团队长/推广员路由用这个。
    get_db_with_tenant 会调用 set_tenant_context。
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_admin_db():
    """超管会话（绕过 RLS）。

    超管路由（platform/tenants）和迁移脚本用这个。
    """
    db = AdminSessionLocal()
    try:
        yield db
    finally:
        db.close()


def set_tenant_context(db, tenant_id: int | None) -> None:
    """设置会话的租户上下文（对之后该会话的每一个事务生效）。

    - tenant_id 为整数：app.tenant_id = N（RLS 只允许看该租户的行）
    - tenant_id 为 None：app.tenant_id = ''（RLS 只允许看 tenant_id IS NULL 的行）

    如果当前已有事务在进行，立即执行一次 set_config；后续事务由 after_begin 重放。
    """
    tid = "" if tenant_id is None else str(tenant_id)
    db.info["tenant_id"] = tid
    if db.in_transaction():
        db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": tid})


def rls_enabled() -> bool:
    """检查当前应用连接是否受 RLS 约束（是否使用 forex_app 角色）。"""
    return bool(settings.database_app_url)
