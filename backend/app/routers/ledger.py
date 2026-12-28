"""结算台账（模块 6）：月结单、佣金明细、周期汇总。团队长看全租户，推广员只看自己。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_db_with_tenant, own_node_id, require_tenant_leader, require_tenant_member
from ..models import CommissionEntry, MemberNode, PeriodStatement, PeriodSummary, User

router = APIRouter(prefix="/ledger", tags=["ledger"])


@router.get("/statements")
def statements(
    period: str | None = None,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    q = (
        select(PeriodStatement, User.username, User.display_name)
        .join(MemberNode, MemberNode.id == PeriodStatement.member_node_id)
        .join(User, User.id == MemberNode.user_id)
        .where(PeriodStatement.tenant_id == user.tenant_id)
    )
    if period:
        q = q.where(PeriodStatement.period == period)
    if user.role == "promoter":
        q = q.where(PeriodStatement.member_node_id == own_node_id(db, user))
    rows = db.execute(q.order_by(PeriodStatement.period.desc(), PeriodStatement.id)).all()
    return [
        {
            "id": st.id,
            "period": st.period,
            "member_node_id": st.member_node_id,
            "username": username,
            "display_name": display_name,
            "grade_total": str(st.grade_total),
            "matching_total": str(st.matching_total),
            "leadership_total": str(st.leadership_total),
            "adjustment_total": str(st.adjustment_total),
            "offset_total": str(st.offset_total),
            "payable": str(st.payable),
            "debt_balance": str(st.debt_balance),
        }
        for st, username, display_name in rows
    ]


@router.get("/entries")
def entries(
    period: str | None = None,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    q = (
        select(CommissionEntry, User.username)
        .join(MemberNode, MemberNode.id == CommissionEntry.beneficiary_node_id)
        .join(User, User.id == MemberNode.user_id)
        .where(CommissionEntry.tenant_id == user.tenant_id)
    )
    if period:
        q = q.where(CommissionEntry.period == period)
    if user.role == "promoter":
        q = q.where(CommissionEntry.beneficiary_node_id == own_node_id(db, user))
    rows = db.execute(q.order_by(CommissionEntry.period.desc(), CommissionEntry.id)).all()
    return [
        {
            "id": e.id,
            "period": e.period,
            "broker": e.broker,
            "kind": e.kind,
            "beneficiary_node_id": e.beneficiary_node_id,
            "beneficiary_username": username,
            "source_node_id": e.source_node_id,
            "generation": e.generation,
            "base_amount": str(e.base_amount),
            "rate": str(e.rate) if e.rate is not None else None,
            "amount": str(e.amount),
            "status": e.status,
        }
        for e, username in rows
    ]


@router.get("/summary")
def summary(
    period: str | None = None,
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    q = select(PeriodSummary).where(PeriodSummary.tenant_id == user.tenant_id)
    if period:
        q = q.where(PeriodSummary.period == period)
    rows = db.scalars(q.order_by(PeriodSummary.period.desc())).all()
    return [
        {
            "period": s.period,
            "pool_total": str(s.pool_total),
            "grade_total": str(s.grade_total),
            "matching_total": str(s.matching_total),
            "leadership_total": str(s.leadership_total),
            "adjustment_total": str(s.adjustment_total),
            "offset_total": str(s.offset_total),
            "payable_total": str(s.payable_total),
            "residual_total": str(s.residual_total),
        }
        for s in rows
    ]
