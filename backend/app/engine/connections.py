"""接入实例辅助：API 凭证活跃时间与实例健康状态（last_seen / last_push）跟踪。

- connector / PAMM 入口鉴权后调用 touch_seen / touch_pushed（同一租户上下文会话）
- bound_connection：按 API 凭证找绑定的接入实例（RLS 下需先 set_tenant_context）
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import BrokerConnection, TenantApiCredential, utcnow


def bound_connection(db: Session, credential_id: int) -> BrokerConnection | None:
    return db.scalars(
        select(BrokerConnection)
        .where(BrokerConnection.credential_id == credential_id)
        .order_by(BrokerConnection.id)
    ).first()


def touch_seen(db: Session, cred: TenantApiCredential) -> None:
    """记录凭证被使用；若凭证绑定了接入实例，同时刷新实例的最近连接时间。"""
    now = utcnow()
    cred.last_used_at = now
    conn = bound_connection(db, cred.id)
    if conn is not None:
        conn.last_seen_at = now


def touch_pushed(db: Session, cred: TenantApiCredential, period: str) -> None:
    """记录一次成功推送：刷新凭证使用时间、实例最近连接与最近推送（周期）。"""
    now = utcnow()
    cred.last_used_at = now
    conn = bound_connection(db, cred.id)
    if conn is not None:
        conn.last_seen_at = now
        conn.last_push_at = now
        conn.last_push_period = period or ""
