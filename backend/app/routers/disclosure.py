"""风险揭示书确认（P1 第四批，合规缓解 G3）：登录后首次进广场前勾选，留痕可查。

接口：

| 方法 | 路径 | 角色 | 说明 |
|---|---|---|---|
| GET | `/my/risk-disclosure` | 租户成员 | 当前版本 + 条款文本 + 是否已确认（`acked` / `acked_at`）|
| POST | `/my/risk-disclosure/ack` | 租户成员 | 勾选确认（幂等；版本必须等于当前版本，否则 409）|
| GET | `/platform/risk-disclosure-acks` | 超管 | 确认留痕清单（合规取证：user_id / 版本 / 时间 / IP）|

会员接口走 `get_db_with_tenant`（forex_app + `app.tenant_id`）：RLS 只放行本租户行的
SELECT / INSERT，且不授 UPDATE / DELETE（留痕不可改）。
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_admin_db
from ..deps import audit, get_db_with_tenant, require_super_admin, require_tenant_member
from ..engine.risk_disclosure import (
    DISCLOSURE_VERSION,
    disclosure_state,
    record_ack,
)
from ..models import RiskDisclosureAck, User
from ..schemas import RiskDisclosureAckIn
from .auth import _client_ip

router = APIRouter(tags=["risk-disclosure"])


@router.get("/my/risk-disclosure")
def my_risk_disclosure(
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    """当前风险揭示书 + 我是否已确认（前端据 `acked` 决定是否弹全屏揭示页）。"""
    return disclosure_state(db, user)


@router.post("/my/risk-disclosure/ack")
def ack_risk_disclosure(
    body: RiskDisclosureAckIn,
    request: Request,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    """勾选确认（幂等）。版本号必须等于当前版本（旧页面提交旧版本 → 409，请重新阅读）。

    留痕：`user_id + 版本 + 时间 + IP`。已确认过同一版本时返回首次确认记录，不覆盖留痕。
    """
    if body.version != DISCLOSURE_VERSION:
        raise HTTPException(
            status_code=409,
            detail=f"风险揭示书已更新（当前版本 {DISCLOSURE_VERSION}），请重新阅读后确认",
        )
    ip = _client_ip(request)
    try:
        row = record_ack(db, user, ip=ip)
    except IntegrityError:
        # 并发重复提交：唯一约束 (user_id, version) 兜底，回滚后读取既有记录
        db.rollback()
        row = db.scalar(
            select(RiskDisclosureAck).where(
                RiskDisclosureAck.user_id == user.id, RiskDisclosureAck.version == DISCLOSURE_VERSION
            )
        )
        if row is None:  # pragma: no cover - 理论上不可达
            raise HTTPException(status_code=409, detail="确认失败，请重试")
    else:
        audit(db, user.tenant_id, user.id, "risk_disclosure.ack", f"version={DISCLOSURE_VERSION} ip={ip[:64]}")
        db.commit()
        db.refresh(row)
    return {
        "version": row.version,
        "acked": True,
        "acked_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("/platform/risk-disclosure-acks")
def list_risk_disclosure_acks(
    tenant_id: int | None = None,
    user_id: int | None = None,
    version: str | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    _admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """确认留痕清单（超管，合规取证；倒序，可按租户 / 用户 / 版本过滤）。"""
    stmt = select(RiskDisclosureAck).order_by(RiskDisclosureAck.id.desc()).limit(limit)
    if tenant_id is not None:
        stmt = stmt.where(RiskDisclosureAck.tenant_id == tenant_id)
    if user_id is not None:
        stmt = stmt.where(RiskDisclosureAck.user_id == user_id)
    if version:
        stmt = stmt.where(RiskDisclosureAck.version == version)
    rows = db.scalars(stmt).all()
    uids = {r.user_id for r in rows}
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(uids))).all()} if uids else {}
    return [
        {
            "id": r.id,
            "tenant_id": r.tenant_id,
            "user_id": r.user_id,
            "username": users[r.user_id].username if r.user_id in users else "",
            "version": r.version,
            "ip": r.ip or "",
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
