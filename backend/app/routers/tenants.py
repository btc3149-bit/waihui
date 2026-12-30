"""租户管理（平台超管）与租户参数覆盖。"""
import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_admin_db
from ..deps import audit, get_current_user, require_super_admin, require_tenant_leader
from ..engine.params import effective_config, validate_tenant_override
from ..models import MemberNode, RuleConfig, Tenant, TenantApiCredential, TierHistory, User
from ..schemas import ResetPasswordIn, RuleConfigIn, TenantCreate, TenantPatch
from ..security import hash_password, validate_password_strength

router = APIRouter(prefix="/tenants", tags=["tenants"])


def _tenant_out(t: Tenant) -> dict:
    return {
        "id": t.id,
        "name": t.name,
        "code": t.code,
        "status": t.status,
        "platform_route": t.platform_route,
        "billing_plan": t.billing_plan,
        "max_members": t.max_members,
        "max_nodes": t.max_nodes,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


def _get_tenant(db: Session, tenant_id: int) -> Tenant:
    t = db.get(Tenant, tenant_id)
    if t is None:
        raise HTTPException(status_code=404, detail="租户不存在")
    return t


@router.post("")
def create_tenant(body: TenantCreate, admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    if db.scalar(select(Tenant).where(Tenant.code == body.code)):
        raise HTTPException(status_code=409, detail="租户编码已存在")
    if db.scalar(select(User).where(User.username == body.leader_username)):
        raise HTTPException(status_code=409, detail="团队长用户名已存在")
    try:
        validate_password_strength(body.leader_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        tenant = Tenant(name=body.name, code=body.code, platform_route=body.platform_route)
        db.add(tenant)
        db.flush()
        leader = User(
            tenant_id=tenant.id,
            role="tenant_leader",
            username=body.leader_username,
            password_hash=hash_password(body.leader_password),
            display_name=body.leader_display_name or body.leader_username,
        )
        db.add(leader)
        db.flush()
        root = MemberNode(tenant_id=tenant.id, user_id=leader.id, parent_id=None)
        db.add(root)
        audit(db, tenant.id, admin.id, "tenant.create", f"code={body.code} leader={leader.username}")
        db.commit()
    except IntegrityError as exc:
        # 并发下两个请求同时通过前置查重：由唯一约束兜底，返回 409 而不是 500
        db.rollback()
        raise HTTPException(status_code=409, detail="租户编码或团队长用户名已存在") from exc
    out = _tenant_out(tenant)
    out.update({"leader_user_id": leader.id, "leader_node_id": root.id, "leader_username": leader.username})
    return out


@router.get("")
def list_tenants(admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    return [_tenant_out(t) for t in db.scalars(select(Tenant).order_by(Tenant.id)).all()]


@router.get("/{tenant_id}")
def get_tenant(tenant_id: int, admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    return _tenant_out(_get_tenant(db, tenant_id))


@router.patch("/{tenant_id}")
def patch_tenant(
    tenant_id: int,
    body: TenantPatch,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    tenant = _get_tenant(db, tenant_id)
    if body.status is not None:
        tenant.status = body.status
    if body.platform_route is not None:
        tenant.platform_route = body.platform_route
    if body.billing_plan is not None:
        tenant.billing_plan = body.billing_plan
    if body.max_members is not None:
        tenant.max_members = body.max_members
    if body.max_nodes is not None:
        tenant.max_nodes = body.max_nodes
    audit(db, tenant.id, admin.id, "tenant.patch", str(body.model_dump(exclude_none=True)))
    db.commit()
    return _tenant_out(tenant)


@router.put("/{tenant_id}/rules")
def put_tenant_rules(
    tenant_id: int,
    body: RuleConfigIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_admin_db),
):
    """租户覆盖参数：团队长只能改自己的；超管可改任意租户。必须在平台约束内。"""
    if user.role == "super_admin":
        pass
    elif user.role == "tenant_leader" and user.tenant_id == tenant_id:
        pass
    else:
        raise HTTPException(status_code=403, detail="无权限")
    _get_tenant(db, tenant_id)
    template = db.scalar(select(RuleConfig).where(RuleConfig.tenant_id.is_(None)))
    try:
        validate_tenant_override(body.config, template.config if template else None)
    except (ValueError, ArithmeticError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    override = db.scalar(select(RuleConfig).where(RuleConfig.tenant_id == tenant_id))
    if override is None:
        override = RuleConfig(tenant_id=tenant_id, config=body.config, updated_by=user.id)
        db.add(override)
    else:
        override.config = body.config
        override.updated_by = user.id
    audit(db, tenant_id, user.id, "tenant.rules.update", str(body.config))
    db.commit()
    return {"tenant_id": tenant_id, "config": body.config}


@router.get("/{tenant_id}/rules")
def get_tenant_rules(
    tenant_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_admin_db),
):
    if user.role == "super_admin":
        pass
    elif user.role == "tenant_leader" and user.tenant_id == tenant_id:
        pass
    else:
        raise HTTPException(status_code=403, detail="无权限")
    _get_tenant(db, tenant_id)
    template = db.scalar(select(RuleConfig).where(RuleConfig.tenant_id.is_(None)))
    override = db.scalar(select(RuleConfig).where(RuleConfig.tenant_id == tenant_id))
    return {
        "tenant_id": tenant_id,
        "override": override.config if override else None,
        "effective": effective_config(template.config if template else None, override.config if override else None),
    }


@router.post("/{tenant_id}/api-credentials")
def issue_api_credential(
    tenant_id: int,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """子端 API 凭证由平台签发、可随时吊销（明文只返回一次）。"""
    _get_tenant(db, tenant_id)
    key = "fx_" + secrets.token_urlsafe(24)
    cred = TenantApiCredential(
        tenant_id=tenant_id,
        key_prefix=key[:10],
        key_hash=hashlib.sha256(key.encode()).hexdigest(),
    )
    db.add(cred)
    audit(db, tenant_id, admin.id, "tenant.api_credential.issue", cred.key_prefix)
    db.commit()
    db.refresh(cred)
    return {"id": cred.id, "key": key, "key_prefix": cred.key_prefix, "note": "明文只显示一次"}


@router.delete("/{tenant_id}/api-credentials/{cred_id}")
def revoke_api_credential(
    tenant_id: int,
    cred_id: int,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    cred = db.get(TenantApiCredential, cred_id)
    if cred is None or cred.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="凭证不存在")
    cred.status = "revoked"
    from datetime import datetime, timezone

    cred.revoked_at = datetime.now(timezone.utc)
    audit(db, tenant_id, admin.id, "tenant.api_credential.revoke", cred.key_prefix)
    db.commit()
    return {"id": cred.id, "status": cred.status}


def _users_out(users: list[User]) -> list[dict]:
    return [
        {
            "id": u.id,
            "username": u.username,
            "display_name": u.display_name,
            "role": u.role,
            "status": u.status,
        }
        for u in users
    ]


def _require_tenant_user_manager(user: User, tenant_id: int) -> None:
    """超管可管理任意租户；团队长只能管理本租户；跨租户按 404 隐藏。"""
    if user.role == "super_admin":
        return
    if user.role == "tenant_leader":
        if user.tenant_id != tenant_id:
            raise HTTPException(status_code=404, detail="租户不存在")
        return
    raise HTTPException(status_code=403, detail="无权限")


@router.get("/{tenant_id}/users")
def list_tenant_users(
    tenant_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_admin_db),
):
    _require_tenant_user_manager(user, tenant_id)
    _get_tenant(db, tenant_id)
    users = db.scalars(
        select(User).where(User.tenant_id == tenant_id, User.role != "super_admin").order_by(User.id)
    ).all()
    return _users_out(users)


@router.put("/{tenant_id}/users/{user_id}/reset-password")
def reset_user_password(
    tenant_id: int,
    user_id: int,
    body: ResetPasswordIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_admin_db),
):
    """超管重置任意租户账号密码；团队长重置本租户推广员密码。跨租户 404。"""
    _require_tenant_user_manager(user, tenant_id)
    _get_tenant(db, tenant_id)
    target = db.get(User, user_id)
    if target is None or target.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="用户不存在")
    if user.role == "tenant_leader" and target.role != "promoter":
        raise HTTPException(status_code=403, detail="团队长只能重置本租户推广员密码")
    try:
        validate_password_strength(body.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    target.password_hash = hash_password(body.new_password)
    audit(db, tenant_id, user.id, "user.reset_password", f"user_id={target.id} username={target.username}")
    db.commit()
    return {"status": "ok", "user_id": target.id, "username": target.username}


@router.get("/{tenant_id}/tiers")
def get_tenant_tiers(
    tenant_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_admin_db),
):
    """查看租户内各节点的晋级状态。"""
    if user.role == "super_admin":
        pass
    elif user.role == "tenant_leader" and user.tenant_id == tenant_id:
        pass
    else:
        raise HTTPException(status_code=403, detail="无权限")
    _get_tenant(db, tenant_id)
    nodes = db.scalars(select(MemberNode).where(MemberNode.tenant_id == tenant_id).order_by(MemberNode.id)).all()
    return [
        {
            "node_id": n.id,
            "tier": n.tier,
            "qualified_amount": str(n.tier_qualified_amount),
        }
        for n in nodes
    ]


@router.get("/{tenant_id}/usage")
def get_tenant_usage(
    tenant_id: int,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """租户用量统计（计费模块留位）。"""
    _get_tenant(db, tenant_id)
    member_count = db.scalar(
        select(func.count()).select_from(User).where(User.tenant_id == tenant_id, User.role == "promoter")
    ) or 0
    node_count = db.scalar(
        select(func.count()).select_from(MemberNode).where(MemberNode.tenant_id == tenant_id)
    ) or 0
    leader_count = db.scalar(
        select(func.count()).select_from(User).where(User.tenant_id == tenant_id, User.role == "tenant_leader")
    ) or 0
    tenant = db.get(Tenant, tenant_id)
    return {
        "tenant_id": tenant_id,
        "billing_plan": tenant.billing_plan,
        "members": {"used": member_count, "quota": tenant.max_members},
        "nodes": {"used": node_count, "quota": tenant.max_nodes},
        "leaders": leader_count,
    }


@router.get("/{tenant_id}/tier-history")
def get_tier_history(
    tenant_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_admin_db),
):
    """晋级历史（tier 变化留痕，最新在前）。"""
    if user.role == "super_admin":
        pass
    elif user.role == "tenant_leader" and user.tenant_id == tenant_id:
        pass
    else:
        raise HTTPException(status_code=403, detail="无权限")
    _get_tenant(db, tenant_id)
    rows = db.execute(
        select(TierHistory, User.username)
        .join(MemberNode, MemberNode.id == TierHistory.member_node_id)
        .join(User, User.id == MemberNode.user_id)
        .where(TierHistory.tenant_id == tenant_id)
        .order_by(TierHistory.id.desc())
    ).all()
    return [
        {
            "id": h.id,
            "member_node_id": h.member_node_id,
            "username": username,
            "period": h.period,
            "from_tier": h.from_tier,
            "to_tier": h.to_tier,
            "qualified_amount": str(h.qualified_amount),
            "created_at": h.created_at.isoformat() if h.created_at else None,
        }
        for h, username in rows
    ]
