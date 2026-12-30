"""平台侧（超管）：全局参数模板、全局台账、平台↔团队长 20% 结算、月结、跨租户风控、全局报表。"""
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_admin_db
from ..deps import audit, require_super_admin
from ..engine.close import close_period, generate_platform_settlements
from ..engine.params import platform_default_config, validate_platform_template
from ..payouts.anomaly import scan_payout_anomalies
from .payouts import _norm_address
from ..models import (
    AuditLog,
    CommissionEntry,
    MemberNode,
    PayoutAddress,
    PayoutBatch,
    PayoutItem,
    PeriodStatement,
    PeriodSummary,
    PlatformSettlement,
    RiskFlag,
    RuleConfig,
    SettlementItem,
    Tenant,
    TradingAccount,
    User,
    utcnow,
)
from ..schemas import CascadeReconcileIn, PlatformSettlementIn, PlatformSettlementPatch, RiskResolveIn, RuleConfigIn

router = APIRouter(prefix="/platform", tags=["platform"])

Q = Decimal("0.000001")


def q(x: Decimal) -> Decimal:
    return Decimal(x).quantize(Q, rounding=ROUND_HALF_UP)


@router.get("/rules")
def get_platform_rules(admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    row = db.scalar(select(RuleConfig).where(RuleConfig.tenant_id.is_(None)))
    return {"config": row.config if row else platform_default_config()}


@router.put("/rules")
def put_platform_rules(
    body: RuleConfigIn,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    try:
        validate_platform_template(body.config)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    row = db.scalar(select(RuleConfig).where(RuleConfig.tenant_id.is_(None)))
    if row is None:
        row = RuleConfig(tenant_id=None, config=body.config, updated_by=admin.id)
        db.add(row)
    else:
        row.config = body.config
        row.updated_by = admin.id
    audit(db, None, admin.id, "platform.rules.update", str(body.config))
    db.commit()
    return {"config": row.config}


@router.get("/ledger")
def platform_ledger(
    period: str | None = None,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    tenants = {t.id: t for t in db.scalars(select(Tenant)).all()}
    q = select(PeriodSummary).order_by(PeriodSummary.period.desc(), PeriodSummary.tenant_id)
    if period:
        q = q.where(PeriodSummary.period == period)
    out = []
    for s in db.scalars(q).all():
        t = tenants.get(s.tenant_id)
        out.append(
            {
                "tenant_id": s.tenant_id,
                "tenant_code": t.code if t else None,
                "tenant_name": t.name if t else None,
                "period": s.period,
                "pool_total": str(s.pool_total),
                "grade_total": str(s.grade_total),
                "matching_total": str(s.matching_total),
                "leadership_total": str(s.leadership_total),
                "offset_total": str(s.offset_total),
                "payable_total": str(s.payable_total),
                "residual_total": str(s.residual_total),
            }
        )
    return out


@router.get("/statements")
def platform_statements(
    period: str | None = None,
    tenant_id: int | None = None,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    q = (
        select(PeriodStatement, User.username, Tenant.code)
        .join(MemberNode, MemberNode.id == PeriodStatement.member_node_id)
        .join(User, User.id == MemberNode.user_id)
        .join(Tenant, Tenant.id == PeriodStatement.tenant_id)
    )
    if period:
        q = q.where(PeriodStatement.period == period)
    if tenant_id:
        q = q.where(PeriodStatement.tenant_id == tenant_id)
    rows = db.execute(q.order_by(PeriodStatement.tenant_id, PeriodStatement.period.desc(), PeriodStatement.id)).all()
    return [
        {
            "tenant_id": st.tenant_id,
            "tenant_code": code,
            "period": st.period,
            "member_node_id": st.member_node_id,
            "username": username,
            "grade_total": str(st.grade_total),
            "matching_total": str(st.matching_total),
            "leadership_total": str(st.leadership_total),
            "adjustment_total": str(st.adjustment_total),
            "offset_total": str(st.offset_total),
            "payable": str(st.payable),
            "debt_balance": str(st.debt_balance),
        }
        for st, username, code in rows
    ]


@router.post("/settlements/generate")
def generate_platform_settlements_api(
    body: PlatformSettlementIn,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """平台↔团队长的 20% 结算：客户利润 20% 为平台收入；团队计酬池 = 结算单业绩费合计。"""
    out = generate_platform_settlements(db, body.period)
    if not out:
        raise HTTPException(status_code=400, detail="该周期没有可结算的租户")
    audit(db, None, admin.id, "platform.settlement.generate", f"period={body.period}")
    db.commit()
    return out


@router.post("/periods/{period}/close")
def close_period_api(
    period: str,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """月结全自动：对全部启用租户计算该周期佣金，并生成平台 20% 结算单（幂等，可重复执行）。"""
    try:
        return close_period(db, period, admin.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/settlements")
def list_platform_settlements(
    period: str | None = None,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    tenants = {t.id: t for t in db.scalars(select(Tenant)).all()}
    q = select(PlatformSettlement).order_by(PlatformSettlement.period.desc(), PlatformSettlement.id)
    if period:
        q = q.where(PlatformSettlement.period == period)
    return [
        {
            "id": r.id,
            "tenant_id": r.tenant_id,
            "tenant_code": tenants[r.tenant_id].code if r.tenant_id in tenants else None,
            "period": r.period,
            "route": r.route,
            "customer_profit": str(r.customer_profit),
            "platform_share": str(r.platform_share),
            "tenant_pool": str(r.tenant_pool),
            "status": r.status,
            "reported_platform_share": str(r.reported_platform_share) if r.reported_platform_share is not None else None,
            "reported_tenant_pool": str(r.reported_tenant_pool) if r.reported_tenant_pool is not None else None,
            "reconcile_diff": str(r.reconcile_diff) if r.reconcile_diff is not None else None,
            "reconciled_at": r.reconciled_at.isoformat() if r.reconciled_at else None,
            "reconcile_note": r.reconcile_note,
        }
        for r in db.scalars(q).all()
    ]


@router.patch("/settlements/{settlement_id}")
def patch_platform_settlement(
    settlement_id: int,
    body: PlatformSettlementPatch,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    row = db.get(PlatformSettlement, settlement_id)
    if row is None:
        raise HTTPException(status_code=404, detail="平台结算记录不存在")
    if row.route == "cascade" and body.status == "paid":
        raise HTTPException(status_code=400, detail="cascade 路线由券商自动分成，平台只对账，不标记已打款（请用对账接口）")
    row.status = body.status
    if body.status == "paid":
        row.settled_at = utcnow()
    audit(db, row.tenant_id, admin.id, "platform.settlement.status", f"id={row.id} status={body.status}")
    db.commit()
    return {"id": row.id, "status": row.status}


@router.post("/settlements/{settlement_id}/reconcile")
def reconcile_platform_settlement(
    settlement_id: int,
    body: CascadeReconcileIn,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """cascade 路线对账：登记券商侧上报的分成，与本系统算出数对比。

    差额 = 本系统 platform_share − 券商上报；差额为 0 → 自动置 reconciled；
    有差额保持 pending 待查（可重新对账），差额记在 reconcile_diff 并写审计。
    """
    row = db.get(PlatformSettlement, settlement_id)
    if row is None:
        raise HTTPException(status_code=404, detail="平台结算记录不存在")
    if row.route != "cascade":
        raise HTTPException(status_code=400, detail="只有 cascade（券商自动分成）路线需要券商对账")
    if row.status == "paid":
        raise HTTPException(status_code=400, detail="该结算已标记已结算，不能再对账")
    reported = q(body.reported_platform_share)
    row.reported_platform_share = reported
    if body.reported_tenant_pool is not None:
        row.reported_tenant_pool = q(body.reported_tenant_pool)
    diff = q(row.platform_share - reported)
    row.reconcile_diff = diff
    row.reconciled_at = utcnow()
    row.reconcile_note = body.note
    matched = diff == 0
    # 差额 0 → reconciled；有差额 → 回到 pending 待查（已对账后券商更正上报数也要回退，不能停在 reconciled）
    row.status = "reconciled" if matched else "pending"
    audit(
        db,
        row.tenant_id,
        admin.id,
        "platform.settlement.reconcile",
        f"id={row.id} expected={row.platform_share} reported={reported} diff={diff} matched={matched} {body.note or ''}",
    )
    db.commit()
    return {
        "id": row.id,
        "status": row.status,
        "expected_platform_share": str(row.platform_share),
        "reported_platform_share": str(row.reported_platform_share),
        "diff": str(row.reconcile_diff),
        "matched": matched,
    }


@router.get("/risk/cross-tenant-scan")
def cross_tenant_scan(admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    tenants = {t.id: t for t in db.scalars(select(Tenant)).all()}
    users = {u.id: u for u in db.scalars(select(User)).all()}
    nodes = {n.id: n for n in db.scalars(select(MemberNode)).all()}
    flags = db.scalars(select(RiskFlag).order_by(RiskFlag.id.desc())).all()
    out = []
    for f in flags:
        node = nodes.get(f.member_node_id)
        u = users.get(node.user_id) if node else None
        out.append(
            {
                "id": f.id,
                "tenant_id": f.tenant_id,
                "tenant_code": tenants[f.tenant_id].code if f.tenant_id in tenants else None,
                "kind": f.kind,
                "member_node_id": f.member_node_id,
                "username": u.username if u else None,
                "detail": f.detail,
                "status": f.status,
            }
        )
    suspect = [
        {
            "tenant_id": n.tenant_id,
            "member_node_id": n.id,
            "username": users[n.user_id].username if n.user_id in users else None,
        }
        for n in nodes.values()
        if n.suspect
    ]
    return {"flags": out, "suspect_nodes": suspect}


def _new_flag(db: Session, tenant_id: int, node_id: int, kind: str, detail: str) -> int:
    """幂等建旗标：同一节点同类型已有 open 旗标则不重复；命中即把节点标记 suspect。"""
    exists = db.scalar(
        select(RiskFlag).where(
            RiskFlag.tenant_id == tenant_id,
            RiskFlag.member_node_id == node_id,
            RiskFlag.kind == kind,
            RiskFlag.status == "open",
        )
    )
    if exists is not None:
        return 0
    db.add(RiskFlag(tenant_id=tenant_id, member_node_id=node_id, kind=kind, detail=detail))
    node = db.get(MemberNode, node_id)
    if node is not None:
        node.suspect = True
    return 1


@router.get("/risk/clusters")
def risk_clusters(admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    """同源聚类视图：把共用收款地址 / 共用券商账户的节点成组展示。"""
    tenants = {t.id: t for t in db.scalars(select(Tenant)).all()}
    users = {u.id: u for u in db.scalars(select(User)).all()}
    nodes = {n.id: n for n in db.scalars(select(MemberNode)).all()}

    def _node_out(node_id: int) -> dict:
        n = nodes.get(node_id)
        u = users.get(n.user_id) if n else None
        t = tenants.get(n.tenant_id) if n else None
        return {
            "tenant_id": n.tenant_id if n else None,
            "tenant_code": t.code if t else None,
            "member_node_id": node_id,
            "username": u.username if u else None,
            "suspect": bool(n.suspect) if n else None,
        }

    clusters: list[dict] = []
    pas = db.scalars(select(PayoutAddress).where(PayoutAddress.active_address.isnot(None))).all()
    by_addr: dict[str, list[PayoutAddress]] = defaultdict(list)
    for pa in pas:
        by_addr[_norm_address(pa.chain, pa.active_address.strip())].append(pa)
    for addr, group in by_addr.items():
        if len(group) < 2:
            continue
        clusters.append(
            {
                "kind": "shared_address",
                "key": addr,
                "size": len(group),
                "tenants": sorted({p.tenant_id for p in group}),
                "nodes": [_node_out(p.member_node_id) for p in group],
            }
        )

    accts = db.scalars(select(TradingAccount)).all()
    by_acct: dict[tuple[str, str], list[TradingAccount]] = defaultdict(list)
    for a in accts:
        by_acct[(a.broker, a.account_no)].append(a)
    for (broker, no), group in by_acct.items():
        if len({a.tenant_id for a in group}) < 2:
            continue
        clusters.append(
            {
                "kind": "cross_tenant_account",
                "key": f"{broker}/{no}",
                "size": len(group),
                "tenants": sorted({a.tenant_id for a in group}),
                "nodes": [_node_out(a.member_node_id) for a in group],
            }
        )

    return {"count": len(clusters), "clusters": clusters}


@router.post("/risk/scan")
def scan_risk(admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    """跨租户同源扫描：同收款地址绑定多个节点/租户、同一 (broker, account_no) 挂在多个租户；
    同时扫打款异常模式（打款集中 / 地址复用 / 金额突增）。"""
    created = 0

    pas = db.scalars(select(PayoutAddress).where(PayoutAddress.active_address.isnot(None))).all()
    by_addr: dict[str, list[PayoutAddress]] = defaultdict(list)
    for pa in pas:
        by_addr[_norm_address(pa.chain, pa.active_address.strip())].append(pa)
    for group in by_addr.values():
        if len(group) < 2:
            continue
        for pa in group:
            others = ", ".join(f"t{p.tenant_id}/n{p.member_node_id}" for p in group if p.id != pa.id)
            created += _new_flag(
                db, pa.tenant_id, pa.member_node_id, "shared_address", f"address={pa.active_address} 同时绑定在 {others}"
            )

    accts = db.scalars(select(TradingAccount)).all()
    by_acct: dict[tuple[str, str], list[TradingAccount]] = defaultdict(list)
    for a in accts:
        by_acct[(a.broker, a.account_no)].append(a)
    for (broker, no), group in by_acct.items():
        if len({a.tenant_id for a in group}) < 2:
            continue
        for a in group:
            others = ", ".join(f"t{x.tenant_id}/n{x.member_node_id}" for x in group if x.id != a.id)
            created += _new_flag(
                db, a.tenant_id, a.member_node_id, "cross_tenant_account", f"{broker}/{no} 同时挂在 {others}"
            )

    # 打款异常模式：打款集中 / 地址复用 / 金额突增（历史批次全量扫）
    created += scan_payout_anomalies(db)

    audit(db, None, admin.id, "platform.risk.scan", f"created={created}")
    db.commit()
    out = cross_tenant_scan(admin, db)
    return {"created": created, **out}


@router.patch("/risk/flags/{flag_id}")
def resolve_flag(
    flag_id: int,
    body: RiskResolveIn,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """旗标处置：dismiss 解除嫌疑（节点无其他 open 旗标时取消 suspect）；
    forfeit 没收该节点指定周期的未打款佣金归平台（明细→forfeited、月结单 payable=0、周期汇总扣减）。"""
    flag = db.get(RiskFlag, flag_id)
    if flag is None:
        raise HTTPException(status_code=404, detail="旗标不存在")
    if flag.status != "open":
        raise HTTPException(status_code=400, detail=f"该旗标已处理（{flag.status}）")
    node = db.get(MemberNode, flag.member_node_id)

    if body.action == "dismiss":
        flag.status = "dismissed"
        if node is not None:
            other_open = db.scalar(
                select(func.count())
                .select_from(RiskFlag)
                .where(RiskFlag.member_node_id == node.id, RiskFlag.status == "open", RiskFlag.id != flag.id)
            )
            if not other_open:
                node.suspect = False
        audit(db, flag.tenant_id, admin.id, "risk.flag.dismiss", f"flag={flag.id} node={flag.member_node_id} {body.note or ''}")
        db.commit()
        return {"id": flag.id, "status": flag.status, "action": "dismiss"}

    # forfeit
    if not body.period:
        raise HTTPException(status_code=400, detail="没收需要指定周期 period")
    if node is None or node.tenant_id != flag.tenant_id:
        raise HTTPException(status_code=404, detail="旗标对应的成员节点不存在")
    entries = db.scalars(
        select(CommissionEntry).where(
            CommissionEntry.tenant_id == flag.tenant_id,
            CommissionEntry.period == body.period,
            CommissionEntry.beneficiary_node_id == node.id,
        )
    ).all()
    if any(e.status == "paid" for e in entries):
        raise HTTPException(status_code=400, detail="该周期已有已打款佣金，不能没收")
    payable = [e for e in entries if e.status == "payable"]
    if not payable:
        raise HTTPException(status_code=400, detail="该节点该周期没有可没收的佣金")
    stmt = db.scalar(
        select(PeriodStatement).where(
            PeriodStatement.tenant_id == flag.tenant_id,
            PeriodStatement.period == body.period,
            PeriodStatement.member_node_id == node.id,
        )
    )
    related_items = db.scalars(
        select(PayoutItem)
        .join(PeriodStatement, PayoutItem.statement_id == PeriodStatement.id)
        .where(
            PeriodStatement.tenant_id == flag.tenant_id,
            PeriodStatement.period == body.period,
            PeriodStatement.member_node_id == node.id,
        )
    ).all()
    if any(it.status == "paid" for it in related_items):
        raise HTTPException(status_code=400, detail="该周期已有已打款佣金，不能没收")
    forfeited_amount = q(stmt.payable) if stmt is not None else q(sum((e.amount for e in payable), Decimal("0")))
    for e in payable:
        e.status = "forfeited"
    if stmt is not None:
        stmt.payable = Decimal("0")
    # 作废该节点该周期已生成的待打款明细，避免团队长继续执行草稿批次把被没收的佣金付出去
    affected_batches: set[int] = set()
    for it in related_items:
        if it.status in ("pending", "failed"):
            it.status = "cancelled"
            affected_batches.add(it.batch_id)
    db.flush()
    # 延迟导入：payouts 路由与 platform 路由互不导入，避免循环依赖
    from .payouts import _maybe_finish_batch

    for batch_id in affected_batches:
        batch = db.get(PayoutBatch, batch_id)
        if batch is not None:
            # 明细被作废后：没有待打款/失败明细了 → 有已打款则 executed，否则 cancelled（不能卡在 draft）
            _maybe_finish_batch(db, batch, admin)
    summary = db.scalar(
        select(PeriodSummary).where(PeriodSummary.tenant_id == flag.tenant_id, PeriodSummary.period == body.period)
    )
    if summary is not None:
        summary.payable_total = q(summary.payable_total - forfeited_amount)
    flag.status = "forfeited"
    node.suspect = True
    audit(
        db,
        flag.tenant_id,
        admin.id,
        "risk.flag.forfeit",
        f"flag={flag.id} node={node.id} period={body.period} amount={forfeited_amount} {body.note or ''}",
    )
    db.commit()
    return {
        "id": flag.id,
        "status": flag.status,
        "action": "forfeit",
        "period": body.period,
        "forfeited_amount": str(forfeited_amount),
    }


@router.get("/reports/overview")
def reports_overview(
    period: str | None = None,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """全局报表：租户/节点规模、周期资金（池子/拨出/残差/没收）、平台结算、打款、风险。"""
    tenants = db.scalars(select(Tenant)).all()
    node_count = db.scalar(select(func.count()).select_from(MemberNode)) or 0
    member_count = db.scalar(select(func.count()).select_from(User).where(User.role == "promoter")) or 0

    sq = select(PeriodSummary)
    if period:
        sq = sq.where(PeriodSummary.period == period)
    summaries = db.scalars(sq).all()
    pool = sum((s.pool_total for s in summaries), Decimal("0"))
    grade = sum((s.grade_total for s in summaries), Decimal("0"))
    matching = sum((s.matching_total for s in summaries), Decimal("0"))
    leadership = sum((s.leadership_total for s in summaries), Decimal("0"))
    payable = sum((s.payable_total for s in summaries), Decimal("0"))
    residual = sum((s.residual_total for s in summaries), Decimal("0"))

    fq = select(CommissionEntry).where(CommissionEntry.status == "forfeited")
    if period:
        fq = fq.where(CommissionEntry.period == period)
    forfeited = sum((e.amount for e in db.scalars(fq).all()), Decimal("0"))

    pq = select(PlatformSettlement)
    if period:
        pq = pq.where(PlatformSettlement.period == period)
    psettle = db.scalars(pq).all()
    by_status = {"pending": 0, "reconciled": 0, "paid": 0}
    for r in psettle:
        by_status[r.status] = by_status.get(r.status, 0) + 1

    bq = select(PayoutBatch)
    if period:
        bq = bq.where(PayoutBatch.period == period)
    batches = db.scalars(bq).all()
    batch_status: dict[str, int] = defaultdict(int)
    for b in batches:
        batch_status[b.status] += 1

    iq = (
        select(PayoutItem)
        .join(PayoutBatch, PayoutBatch.id == PayoutItem.batch_id)
        .where(PayoutItem.status == "paid")
    )
    if period:
        iq = iq.where(PayoutBatch.period == period)
    paid_items = db.scalars(iq).all()

    open_flags = db.scalar(select(func.count()).select_from(RiskFlag).where(RiskFlag.status == "open")) or 0
    suspect_nodes = db.scalar(select(func.count()).select_from(MemberNode).where(MemberNode.suspect.is_(True))) or 0

    return {
        "period": period,
        "tenants": {"total": len(tenants), "active": sum(1 for t in tenants if t.status == "active")},
        "nodes": node_count,
        "members": member_count,
        "funds": {
            "pool_total": str(q(pool)),
            "grade_total": str(q(grade)),
            "matching_total": str(q(matching)),
            "leadership_total": str(q(leadership)),
            "payable_total": str(q(payable)),
            "residual_total": str(q(residual)),
            "forfeited_total": str(q(forfeited)),
        },
        "platform": {
            "customer_profit": str(q(sum((r.customer_profit for r in psettle), Decimal("0")))),
            "platform_share": str(q(sum((r.platform_share for r in psettle), Decimal("0")))),
            "tenant_pool": str(q(sum((r.tenant_pool for r in psettle), Decimal("0")))),
            "by_status": by_status,
        },
        "payouts": {
            "batches": len(batches),
            "by_status": dict(batch_status),
            "paid_items": len(paid_items),
            "paid_amount": str(q(sum((i.amount for i in paid_items), Decimal("0")))),
        },
        "risk": {"open_flags": open_flags, "suspect_nodes": suspect_nodes},
    }


@router.get("/usage")
def platform_usage(admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    """全局用量报表（计费模块留位）：各租户的成员数/节点数/配额使用率。"""
    tenants = db.scalars(select(Tenant).order_by(Tenant.id)).all()
    out = []
    for t in tenants:
        member_count = db.scalar(
            select(func.count()).select_from(User).where(User.tenant_id == t.id, User.role == "promoter")
        ) or 0
        node_count = db.scalar(
            select(func.count()).select_from(MemberNode).where(MemberNode.tenant_id == t.id)
        ) or 0
        out.append({
            "tenant_id": t.id,
            "tenant_code": t.code,
            "tenant_name": t.name,
            "billing_plan": t.billing_plan,
            "members": {"used": member_count, "quota": t.max_members},
            "nodes": {"used": node_count, "quota": t.max_nodes},
        })
    return out


@router.get("/audit-logs")
def platform_audit_logs(
    tenant_id: int | None = None,
    action: str | None = None,
    limit: int = 200,
    offset: int = 0,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """审计日志查询（超管）：可按租户、动作前缀筛选，最新在前。"""
    q = (
        select(AuditLog, User.username)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .order_by(AuditLog.id.desc())
    )
    if tenant_id is not None:
        q = q.where(AuditLog.tenant_id == tenant_id)
    if action:
        q = q.where(AuditLog.action.like(f"{action}%"))
    limit = max(1, min(limit, 500))
    rows = db.execute(q.limit(limit).offset(max(0, offset))).all()
    return [
        {
            "id": log.id,
            "tenant_id": log.tenant_id,
            "actor_user_id": log.actor_user_id,
            "actor_username": uname,
            "action": log.action,
            "detail": log.detail,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        }
        for log, uname in rows
    ]
