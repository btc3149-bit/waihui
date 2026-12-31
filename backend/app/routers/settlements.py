"""结算接入（模块 4）：统一结算单 + CSV 导入 + 触发计酬计算。

统一结算单 schema（核心系统只认这张单子，不关心来源）：
  周期 / tenant_id / master账户（券商+账户号）/ investor明细（账户号、归属成员、本期净利润、
  本期业绩费、HWM标记）/ 调整项（类型、金额、关联周期）
"""
import csv
import io
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..deps import get_db_with_tenant, audit, require_tenant_leader, require_tenant_member
from ..engine.commission import compute_period
from ..engine.signal_stats import refresh_signal_stats_for_master
from ..models import MemberNode, Settlement, SettlementAdjustment, SettlementItem, TradingAccount, User
from ..schemas import AdjustmentIn, ComputeIn, CsvImportIn, SettlementImportIn, SettlementItemIn

router = APIRouter(prefix="/settlements", tags=["settlements"])


def _node_by_username(db: Session, tenant_id: int, username: str) -> MemberNode:
    user = db.scalar(select(User).where(User.tenant_id == tenant_id, User.username == username))
    if user is None:
        raise HTTPException(status_code=400, detail=f"成员不存在：{username}")
    node = db.scalar(
        select(MemberNode).where(MemberNode.tenant_id == tenant_id, MemberNode.user_id == user.id)
    )
    if node is None:
        raise HTTPException(status_code=400, detail=f"成员没有推广节点：{username}")
    return node


def _duplicate_or_conflict(db: Session, tenant_id: int, external_ref: str | None) -> dict:
    """并发写入撞唯一约束：有 external_ref 且已有同键结算单 → 按幂等返回 duplicate；否则 409。"""
    if external_ref:
        existing = db.scalar(
            select(Settlement).where(Settlement.tenant_id == tenant_id, Settlement.external_ref == external_ref)
        )
        if existing is not None:
            return {
                "settlement_id": existing.id,
                "period": existing.period,
                "broker": existing.broker,
                "items": 0,
                "adjustments": 0,
                "duplicate": True,
            }
    raise HTTPException(status_code=409, detail="结算单并发写入冲突，请重试")


def _do_import(
    db: Session,
    tenant_id: int,
    actor_id: int | None,
    period: str,
    broker: str,
    master_account: str,
    source: str,
    items: list[SettlementItemIn],
    adjustments: list[AdjustmentIn],
    external_ref: str | None = None,
) -> dict:
    if not items and not adjustments:
        raise HTTPException(status_code=400, detail="结算单为空")
    if external_ref:
        existing = db.scalar(
            select(Settlement).where(
                Settlement.tenant_id == tenant_id, Settlement.external_ref == external_ref
            )
        )
        if existing is not None:
            return {
                "settlement_id": existing.id,
                "period": existing.period,
                "broker": existing.broker,
                "items": 0,
                "adjustments": 0,
                "duplicate": True,
            }
    try:
        st = Settlement(
            tenant_id=tenant_id,
            period=period,
            broker=broker,
            master_account=master_account,
            source=source,
            external_ref=external_ref,
            created_by=actor_id,
        )
        db.add(st)
        db.flush()
        for it in items:
            acct = db.scalar(
                select(TradingAccount).where(
                    TradingAccount.tenant_id == tenant_id,
                    TradingAccount.broker == broker,
                    TradingAccount.account_no == it.investor_account,
                )
            )
            if it.member_username:
                node = _node_by_username(db, tenant_id, it.member_username)
                if acct is None:
                    acct = TradingAccount(
                        tenant_id=tenant_id,
                        member_node_id=node.id,
                        broker=broker,
                        account_no=it.investor_account,
                        master_account=master_account,
                    )
                    db.add(acct)
                    db.flush()
                elif acct.member_node_id != node.id:
                    raise HTTPException(status_code=400, detail=f"账户 {it.investor_account} 已归属其他成员")
            else:
                # connector 推送：归属成员由已挂载账户决定，未挂载的账户拒绝入账
                if acct is None:
                    raise HTTPException(status_code=400, detail=f"账户未挂载成员：{it.investor_account}")
                node = db.get(MemberNode, acct.member_node_id)
                if node is None or node.tenant_id != tenant_id:
                    raise HTTPException(status_code=400, detail=f"账户归属异常：{it.investor_account}")
            db.add(
                SettlementItem(
                    settlement_id=st.id,
                    tenant_id=tenant_id,
                    period=period,
                    investor_account_no=it.investor_account,
                    member_node_id=node.id,
                    net_profit=it.net_profit,
                    performance_fee=it.performance_fee,
                    hwm_flag=it.hwm_flag,
                )
            )
        for a in adjustments:
            node = _node_by_username(db, tenant_id, a.member_username)
            db.add(
                SettlementAdjustment(
                    settlement_id=st.id,
                    tenant_id=tenant_id,
                    period=period,
                    member_node_id=node.id,
                    type=a.type,
                    amount=a.amount,
                    related_period=a.related_period,
                    note=a.note,
                )
            )
        audit(
            db,
            tenant_id,
            actor_id,
            "settlement.import",
            f"period={period} broker={broker} items={len(items)} adjustments={len(adjustments)}",
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        return _duplicate_or_conflict(db, tenant_id, external_ref)
    return {
        "settlement_id": st.id,
        "period": period,
        "broker": broker,
        "items": len(items),
        "adjustments": len(adjustments),
        "duplicate": False,
    }


@router.post("/import")
def import_settlement(
    body: SettlementImportIn,
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    out = _do_import(
        db,
        user.tenant_id,
        user.id,
        body.period,
        body.broker,
        body.master_account,
        body.source,
        body.items,
        body.adjustments,
    )
    if not out.get("duplicate"):
        # 信号源业绩自动计算：导入成功后按券商 + master 账户刷新匹配信号源（失败不影响导入）
        refresh_signal_stats_for_master(body.broker, body.master_account)
    return out


@router.post("/import-csv")
def import_csv(
    body: CsvImportIn,
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    """CSV 列：record_type(默认 item),investor_account,member_username,net_profit,performance_fee,
    hwm_flag,adjustment_type,adjustment_amount,related_period,note"""
    # Excel 导出的 UTF-8 CSV 首部带 BOM（\ufeff），不剥掉会让首列表头变成 "\ufeffinvestor_account" 导致解析失败
    reader = csv.DictReader(io.StringIO(body.csv.lstrip("\ufeff").strip()))
    items: list[SettlementItemIn] = []
    adjustments: list[AdjustmentIn] = []
    for i, row in enumerate(reader, start=2):
        try:
            record_type = (row.get("record_type") or "item").strip() or "item"
            if record_type == "item":
                items.append(
                    SettlementItemIn(
                        investor_account=(row.get("investor_account") or "").strip(),
                        member_username=(row.get("member_username") or "").strip(),
                        net_profit=Decimal((row.get("net_profit") or "0").strip() or "0"),
                        performance_fee=Decimal((row.get("performance_fee") or "0").strip() or "0"),
                        hwm_flag=(row.get("hwm_flag") or "").strip().lower() in ("1", "true", "yes"),
                    )
                )
            elif record_type == "adjustment":
                adjustments.append(
                    AdjustmentIn(
                        member_username=(row.get("member_username") or "").strip(),
                        type=(row.get("adjustment_type") or "correction").strip() or "correction",
                        amount=Decimal((row.get("adjustment_amount") or "0").strip() or "0"),
                        related_period=(row.get("related_period") or "").strip() or None,
                        note=(row.get("note") or "").strip() or None,
                    )
                )
            else:
                raise ValueError(f"未知 record_type: {record_type}")
        except (InvalidOperation, ValueError) as exc:
            raise HTTPException(status_code=400, detail=f"CSV 第 {i} 行解析失败：{exc}") from exc
    out = _do_import(
        db, user.tenant_id, user.id, body.period, body.broker, body.master_account, "csv", items, adjustments
    )
    if not out.get("duplicate"):
        refresh_signal_stats_for_master(body.broker, body.master_account)
    return out


@router.get("")
def list_settlements(
    period: str | None = None,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    if user.role != "tenant_leader":
        raise HTTPException(status_code=403, detail="无权限")
    q = select(Settlement).where(Settlement.tenant_id == user.tenant_id).order_by(Settlement.id.desc())
    if period:
        q = q.where(Settlement.period == period)
    return [
        {
            "id": s.id,
            "period": s.period,
            "broker": s.broker,
            "master_account": s.master_account,
            "source": s.source,
            "status": s.status,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in db.scalars(q).all()
    ]


@router.post("/compute")
def compute(
    body: ComputeIn,
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    try:
        summary = compute_period(db, user.tenant_id, body.period, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "tenant_id": summary.tenant_id,
        "period": summary.period,
        "pool_total": str(summary.pool_total),
        "grade_total": str(summary.grade_total),
        "matching_total": str(summary.matching_total),
        "leadership_total": str(summary.leadership_total),
        "adjustment_total": str(summary.adjustment_total),
        "offset_total": str(summary.offset_total),
        "payable_total": str(summary.payable_total),
        "residual_total": str(summary.residual_total),
    }
