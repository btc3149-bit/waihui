"""审计日志查询（团队长看本租户，RLS 约束）。超管全量查询在 platform.py 的 /platform/audit-logs。"""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_db_with_tenant, require_tenant_leader
from ..models import AuditLog, User

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("")
def tenant_audit_logs(
    action: str | None = None,
    limit: int = 200,
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    """本租户审计日志（RLS 保证只能看到自己租户）。"""
    q = select(AuditLog).where(AuditLog.tenant_id == user.tenant_id).order_by(AuditLog.id.desc())
    if action:
        q = q.where(AuditLog.action.like(f"{action}%"))
    limit = max(1, min(limit, 500))
    rows = db.scalars(q.limit(limit)).all()
    return [
        {
            "id": log.id,
            "actor_user_id": log.actor_user_id,
            "action": log.action,
            "detail": log.detail,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        }
        for log in rows
    ]
