"""请求依赖：认证、角色、租户作用域与审计。

RLS 加固：
- 超管路由用 get_admin_db（绕过 RLS，可跨租户）
- 团队长/推广员路由用 get_db_with_tenant（受 RLS 约束，自动 SET LOCAL app.tenant_id）
- connector 用独立鉴权（X-API-Key），在 connector.py 里手动 set_tenant_context
"""
from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import SessionLocal, get_admin_db, get_db, rls_enabled, set_tenant_context
from .models import AuditLog, MemberNode, SignalSource, Tenant, User
from .security import decode_access_token


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_admin_db),
) -> User:
    """解析 JWT 并取用户。

    用户目录（users）是全局表：登录前还不知道租户，无法设 app.tenant_id，
    所以认证查询用超管会话（绕过 RLS）；拿到 user 后，业务会话由
    get_db_with_tenant 按 user.tenant_id 设租户上下文。
    """
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="未登录")
    payload = decode_access_token(authorization.split(" ", 1)[1])
    if not payload:
        raise HTTPException(status_code=401, detail="令牌无效或已过期")
    user = db.get(User, int(payload["sub"]))
    if not user or user.status != "active":
        raise HTTPException(status_code=401, detail="账号不可用")
    if user.tenant_id is not None:
        tenant = db.get(Tenant, user.tenant_id)
        if not tenant or tenant.status != "active":
            raise HTTPException(status_code=403, detail="租户已停用")
    return user


def require_roles(*roles: str):
    def _dep(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="无权限")
        return user

    return _dep


require_super_admin = require_roles("super_admin")
require_tenant_leader = require_roles("tenant_leader")
require_tenant_member = require_roles("tenant_leader", "promoter")


def get_db_with_tenant(user: User = Depends(get_current_user)):
    """带租户上下文的应用会话（受 RLS 约束）。

    团队长/推广员路由用这个：在会话开始时 SET LOCAL app.tenant_id = 当前用户的 tenant_id。
    RLS 策略确保即使应用代码漏了 WHERE tenant_id = ?，数据库层也会拦截跨租户访问。

    超管路由不应用这个（超管需要跨租户），超管用 get_admin_db。
    """
    db = SessionLocal()
    try:
        if rls_enabled():
            set_tenant_context(db, user.tenant_id)
        yield db
    finally:
        db.close()


def own_node_id(db: Session, user: User) -> int:
    node = db.scalar(
        select(MemberNode).where(MemberNode.tenant_id == user.tenant_id, MemberNode.user_id == user.id)
    )
    if node is None:
        raise HTTPException(status_code=403, detail="推广节点不存在")
    return node.id


def get_tenant_node(db: Session, tenant_id: int, node_id: int) -> MemberNode:
    node = db.get(MemberNode, node_id)
    if node is None or node.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="成员不存在")
    return node


def assert_signal_owner(user: User, sig: SignalSource | None) -> SignalSource:
    """会员自助上架的服务层归属校验（第二道闸，第一道是 RLS 写策略）。

    归属 = 同一租户 **且** 同一作者用户：
      - sig 不存在 → 404
      - 平台自营（tenant_id IS NULL，无 owner）→ 404
      - 别的租户的信号 → 404
      - 同租户但别人的信号（例如团队长的信号）→ 404
    越权一律 404（不区分「不存在」和「无权」，不泄露目标是否存在）。
    """
    if sig is None or sig.tenant_id is None or sig.tenant_id != user.tenant_id or sig.owner_user_id != user.id:
        raise HTTPException(status_code=404, detail="信号源不存在")
    return sig


def audit(db: Session, tenant_id: int | None, actor_user_id: int | None, action: str, detail: str = "") -> None:
    db.add(AuditLog(tenant_id=tenant_id, actor_user_id=actor_user_id, action=action, detail=detail))
