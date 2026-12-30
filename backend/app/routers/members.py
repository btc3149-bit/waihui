"""归属树（模块 3）与交易账户挂载。

- 一人一节点（tenant_id + user_id 唯一）
- 父节点注册时锁定，系统不提供修改父节点的接口
- 交易账户挂在节点下，不占树位
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import AdminSessionLocal
from ..deps import (
    audit,
    get_db_with_tenant,
    get_tenant_node,
    own_node_id,
    require_tenant_leader,
    require_tenant_member,
)
from ..models import MemberNode, Tenant, TradingAccount, User
from ..schemas import AccountCreate, MemberCreate
from ..security import hash_password, validate_password_strength

router = APIRouter(tags=["members"])


def _root_node(db: Session, tenant_id: int) -> MemberNode:
    root = db.scalar(
        select(MemberNode).where(MemberNode.tenant_id == tenant_id, MemberNode.parent_id.is_(None))
    )
    if root is None:
        raise HTTPException(status_code=500, detail="租户根节点缺失")
    return root


def _member_out(node: MemberNode, user: User) -> dict:
    return {
        "node_id": node.id,
        "user_id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "role": user.role,
        "parent_node_id": node.parent_id,
        "status": node.status,
        "suspect": node.suspect,
        "tier": node.tier,
        "created_at": node.created_at.isoformat() if node.created_at else None,
    }


@router.post("/members")
def create_member(body: MemberCreate, user: User = Depends(require_tenant_member), db: Session = Depends(get_db_with_tenant)):
    tenant_id = user.tenant_id
    try:
        validate_password_strength(body.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if user.role == "promoter":
        own = own_node_id(db, user)
        if body.parent_node_id is not None and body.parent_node_id != own:
            raise HTTPException(status_code=403, detail="推广员只能在自己的节点下发展直推")
        parent_id = own
    else:
        parent_id = body.parent_node_id if body.parent_node_id is not None else _root_node(db, tenant_id).id
    parent = get_tenant_node(db, tenant_id, parent_id)
    if parent.status != "active":
        raise HTTPException(status_code=400, detail="上级节点不可用")
    # 用户名全局唯一（users 表受 RLS 限制，本租户会话看不到别租户用户，需用超管会话查）
    adb = AdminSessionLocal()
    try:
        exists = adb.scalar(select(User.id).where(User.username == body.username)) is not None
    finally:
        adb.close()
    if exists:
        raise HTTPException(status_code=409, detail="用户名已存在")
    # 配额检查（计费模块留位）
    tenant = db.get(Tenant, tenant_id)
    if tenant is not None:
        node_count = db.scalar(select(func.count()).select_from(MemberNode).where(MemberNode.tenant_id == tenant_id)) or 0
        if node_count >= tenant.max_nodes:
            raise HTTPException(status_code=402, detail=f"节点数已达配额上限（{tenant.max_nodes}），请联系平台升级")
        member_count = db.scalar(
            select(func.count()).select_from(User).where(User.tenant_id == tenant_id, User.role == "promoter")
        ) or 0
        if member_count >= tenant.max_members:
            raise HTTPException(status_code=402, detail=f"推广员数已达配额上限（{tenant.max_members}），请联系平台升级")
    new_user = User(
        tenant_id=tenant_id,
        role="promoter",
        username=body.username,
        password_hash=hash_password(body.password),
        display_name=body.display_name or body.username,
    )
    db.add(new_user)
    try:
        db.flush()
        node = MemberNode(tenant_id=tenant_id, user_id=new_user.id, parent_id=parent.id)
        db.add(node)
        audit(db, tenant_id, user.id, "member.create", f"username={new_user.username} parent={parent.id}")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="用户名已存在") from exc
    db.refresh(node)
    return _member_out(node, new_user)


@router.get("/members")
def list_members(user: User = Depends(require_tenant_member), db: Session = Depends(get_db_with_tenant)):
    rows = db.execute(
        select(MemberNode, User)
        .join(User, User.id == MemberNode.user_id)
        .where(MemberNode.tenant_id == user.tenant_id)
        .order_by(MemberNode.id)
    ).all()
    if user.role == "promoter":
        own = own_node_id(db, user)
        rows = [r for r in rows if r[0].id == own]
    return [_member_out(n, u) for n, u in rows]


@router.get("/members/tree")
def member_tree(user: User = Depends(require_tenant_member), db: Session = Depends(get_db_with_tenant)):
    rows = db.execute(
        select(MemberNode, User)
        .join(User, User.id == MemberNode.user_id)
        .where(MemberNode.tenant_id == user.tenant_id)
        .order_by(MemberNode.id)
    ).all()
    by_id = {
        n.id: {
            "node_id": n.id,
            "user_id": u.id,
            "parent_node_id": n.parent_id,
            "username": u.username,
            "display_name": u.display_name,
            "role": u.role,
            "status": n.status,
            "suspect": n.suspect,
            "tier": n.tier,
            "children": [],
        }
        for n, u in rows
    }
    roots = []
    for node_id, item in by_id.items():
        parent = item["parent_node_id"]
        if parent is not None and parent in by_id:
            by_id[parent]["children"].append(item)
        else:
            roots.append(item)
    if user.role == "promoter":
        own = own_node_id(db, user)
        roots = [by_id[own]] if own in by_id else []
    return roots


@router.post("/accounts")
def create_account(body: AccountCreate, user: User = Depends(require_tenant_leader), db: Session = Depends(get_db_with_tenant)):
    node = get_tenant_node(db, user.tenant_id, body.member_node_id)
    dup = db.scalar(
        select(TradingAccount).where(
            TradingAccount.tenant_id == user.tenant_id,
            TradingAccount.broker == body.broker,
            TradingAccount.account_no == body.account_no,
        )
    )
    if dup is not None:
        raise HTTPException(status_code=409, detail="该券商账户已存在")
    acct = TradingAccount(
        tenant_id=user.tenant_id,
        member_node_id=node.id,
        broker=body.broker,
        account_no=body.account_no,
        master_account=body.master_account,
    )
    db.add(acct)
    audit(db, user.tenant_id, user.id, "account.create", f"broker={body.broker} no={body.account_no} node={node.id}")
    db.commit()
    db.refresh(acct)
    return {
        "id": acct.id,
        "member_node_id": acct.member_node_id,
        "broker": acct.broker,
        "account_no": acct.account_no,
        "master_account": acct.master_account,
    }


@router.get("/accounts")
def list_accounts(user: User = Depends(require_tenant_member), db: Session = Depends(get_db_with_tenant)):
    q = select(TradingAccount).where(TradingAccount.tenant_id == user.tenant_id).order_by(TradingAccount.id)
    if user.role == "promoter":
        q = q.where(TradingAccount.member_node_id == own_node_id(db, user))
    return [
        {
            "id": a.id,
            "member_node_id": a.member_node_id,
            "broker": a.broker,
            "account_no": a.account_no,
            "master_account": a.master_account,
        }
        for a in db.scalars(q).all()
    ]
