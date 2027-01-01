"""会员实名认证（P1 第三批，§8 第 4 项）：提交审核前必须 `status=verified`。

接口：

| 方法 | 路径 | 角色 | 说明 |
|---|---|---|---|
| GET | `/my/verification` | 租户成员 | 我的实名状态（`none/pending/verified/rejected` + 掩码）|
| POST | `/my/verification` | 租户成员 | 提交/重新提交（`pending`）；已 `pending`/`verified` → 409 |
| GET | `/platform/verifications?status=pending` | 超管 | 审核队列（`pending/verified/rejected/all`）|
| POST | `/platform/verifications/{id}/review` | 超管 | `approve` / `reject`（驳回必须写原因）|

安全口径：

- 姓名 / 证件号 Fernet 加密存（复用 `PAYOUT_ENC_KEY`，同 `tenant_exchange_configs.api_key_enc` 惯例），
  **接口只回掩码**（`张*` / `1101**********1234`），明文永不出接口。
- 双保险：路由走 `get_db_with_tenant`（forex_app + `app.tenant_id`），DB 层 RLS 只允许租户会话
  写 `status='pending'` —— **会员会话无法自己把状态改成 verified**（审核结论只由超管 superuser 写）。
- 越权：`/my/*` 只取登录态本人的记录，不接受 target user 参数。
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_admin_db
from ..deps import audit, get_db_with_tenant, require_super_admin, require_tenant_member
from ..models import MemberVerification, User, utcnow
from ..payouts.crypto import SecretBoxError, encrypt_secret
from ..schemas import VerificationIn, VerificationReviewIn

router = APIRouter(tags=["verification"])


def mask_name(name: str) -> str:
    """姓名掩码：`张三` → `张*`，`欧阳锋` → `欧*锋`。"""
    name = (name or "").strip()
    if not name:
        return ""
    if len(name) == 1:
        return "*"
    if len(name) == 2:
        return name[0] + "*"
    return name[0] + "*" * (len(name) - 2) + name[-1]


def mask_id_no(id_no: str) -> str:
    """证件号掩码：保留前 4 后 4，中间打星。"""
    id_no = (id_no or "").strip()
    if len(id_no) <= 8:
        return "*" * len(id_no)
    return id_no[:4] + "*" * (len(id_no) - 8) + id_no[-4:]


def verification_out(row: MemberVerification | None, user_id: int) -> dict:
    if row is None:
        return {
            "id": None,
            "user_id": user_id,
            "status": "none",
            "real_name_masked": "",
            "id_no_masked": "",
            "reject_reason": "",
            "submitted_at": None,
            "verified_at": None,
        }
    return {
        "id": row.id,
        "user_id": row.user_id,
        "tenant_id": row.tenant_id,
        "status": row.status,
        "real_name_masked": row.real_name_masked,
        "id_no_masked": row.id_no_masked,
        "reject_reason": row.reject_reason or "",
        "submitted_at": row.created_at.isoformat() if row.created_at else None,
        "verified_at": row.verified_at.isoformat() if row.verified_at else None,
    }


def _my_row(db: Session, user: User) -> MemberVerification | None:
    return db.scalar(
        select(MemberVerification).where(
            MemberVerification.tenant_id == user.tenant_id, MemberVerification.user_id == user.id
        )
    )


@router.get("/my/verification")
def get_my_verification(user: User = Depends(require_tenant_member), db: Session = Depends(get_db_with_tenant)):
    """我的实名状态（没有提交过 → `status=none`）。"""
    return verification_out(_my_row(db, user), user.id)


@router.post("/my/verification")
def submit_my_verification(
    body: VerificationIn,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    """提交/重新提交实名认证（状态一律 `pending`，等平台超管审核）。

    - 已 `pending` → 409（审核中，不重复受理）
    - 已 `verified` → 409（已完成，无需重复提交）
    - `rejected` → 允许改了重新提交（清空驳回原因，重新进队列）
    """
    row = _my_row(db, user)
    if row is not None:
        if row.status == "pending":
            raise HTTPException(status_code=409, detail="实名认证审核中，请等待平台处理")
        if row.status == "verified":
            raise HTTPException(status_code=409, detail="已完成实名认证，无需重复提交")
    try:
        name_enc = encrypt_secret(body.real_name)
        id_enc = encrypt_secret(body.id_no)
    except SecretBoxError as exc:
        raise HTTPException(status_code=500, detail="加密密钥未配置，暂无法提交实名认证") from exc
    masked_name = mask_name(body.real_name)
    masked_id = mask_id_no(body.id_no)
    if row is None:
        row = MemberVerification(
            tenant_id=user.tenant_id,
            user_id=user.id,
            real_name_enc=name_enc,
            id_no_enc=id_enc,
            real_name_masked=masked_name,
            id_no_masked=masked_id,
            status="pending",
        )
        db.add(row)
    else:
        row.real_name_enc = name_enc
        row.id_no_enc = id_enc
        row.real_name_masked = masked_name
        row.id_no_masked = masked_id
        row.status = "pending"
        row.reject_reason = ""
        row.verified_by = None
        row.verified_at = None
        row.updated_at = utcnow()
    audit(db, user.tenant_id, user.id, "member_verification.submit", f"user={user.id}")
    db.commit()
    db.refresh(row)
    return verification_out(row, user.id)


# ============ 超管审核 ============


@router.get("/platform/verifications")
def list_verifications(
    status: str = "pending",
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """实名审核队列（默认待审；`pending/verified/rejected/all`）。只回掩码，绝不回明文证件。"""
    if status not in ("pending", "verified", "rejected", "all"):
        raise HTTPException(status_code=422, detail="status 只能是 pending/verified/rejected/all")
    stmt = select(MemberVerification).order_by(MemberVerification.id.desc())
    if status != "all":
        stmt = stmt.where(MemberVerification.status == status)
    rows = db.scalars(stmt).all()
    out = []
    for r in rows:
        item = verification_out(r, r.user_id)
        u = db.get(User, r.user_id)
        item["username"] = u.username if u else ""
        item["display_name"] = (u.display_name if u else "") or ""
        out.append(item)
    return out


@router.post("/platform/verifications/{ver_id}/review")
def review_verification(
    ver_id: int,
    body: VerificationReviewIn,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """超管审核实名：只有 pending 可审（否则 409）；驳回必须写原因（否则 400）。"""
    row = db.get(MemberVerification, ver_id)
    if row is None:
        raise HTTPException(status_code=404, detail="实名申请不存在")
    if row.status != "pending":
        raise HTTPException(status_code=409, detail="该实名申请不在待审核状态")
    reason = (body.reason or "").strip()
    if body.action == "approve":
        row.status = "verified"
        row.reject_reason = ""
        audit(db, row.tenant_id, admin.id, "verification.approve", f"id={row.id} user={row.user_id}")
    else:
        if not reason:
            raise HTTPException(status_code=400, detail="驳回必须填写原因")
        row.status = "rejected"
        row.reject_reason = reason[:200]
        audit(db, row.tenant_id, admin.id, "verification.reject", f"id={row.id} user={row.user_id} reason={reason[:80]}")
    row.verified_by = admin.id
    row.verified_at = utcnow()
    db.commit()
    db.refresh(row)
    item = verification_out(row, row.user_id)
    u = db.get(User, row.user_id)
    item["username"] = u.username if u else ""
    item["display_name"] = (u.display_name if u else "") or ""
    return item
