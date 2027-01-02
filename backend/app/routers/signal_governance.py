"""信号广场治理（P1 第三批）：举报、评价、修订历史、平台参数。

接口：

| 方法 | 路径 | 角色 | 说明 |
|---|---|---|---|
| POST | `/catalog/signals/{id}/report` | 租户成员 | 举报（`spam/fraud/misleading/other`），同人同信号未处置不可重复提交（409）|
| POST | `/catalog/signals/{id}/rating` | 租户成员 | 评价 1~5 分（**只有本租户有该 master 结算流水**的成员可评，否则 403）|
| GET | `/catalog/signals/{id}/ratings` | 已登录 | 公开汇总（count / avg / 匿名条目，**不含 user_id**）|
| GET | `/my/signals/{id}/revisions` | 作者 | 我的修订历史（倒序）|
| GET | `/platform/signal-reports` | 超管 | 举报队列（`open/dismissed/actioned/all`）|
| POST | `/platform/signal-reports/{id}/handle` | 超管 | `dismiss` 忽略 / `warn` 警告（加 `flags`）/ `offline` 下架（写 `signal_reviews`）|
| GET | `/platform/signals/{id}/revisions` | 超管 | 任一信号的修订历史 |
| GET | `/platform/settings` | 超管 | 平台参数总览（含默认值）|
| PUT | `/platform/settings/{key}` | 超管 | 改参数（白名单 + 类型校验，见 `engine/platform_settings.py`）|

双保险：举报/评价走 `get_db_with_tenant`（forex_app + `app.tenant_id`），RLS 只允许同租户读写；
举报的处置状态（dismissed/actioned）**只由超管 superuser 写**（租户会话的 INSERT 被 RLS 限
`status='open'`，且没有 UPDATE 权限）。
"""
import json
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_admin_db
from ..deps import assert_signal_owner, audit, get_current_user, get_db_with_tenant, require_super_admin, require_tenant_member
from ..engine.funnel import funnel_out
from ..engine.platform_settings import list_settings, set_setting
from ..models import (
    Broker,
    Settlement,
    SettlementItem,
    SignalEvent,
    SignalImportStatement,
    SignalRating,
    SignalReport,
    SignalRevision,
    SignalReview,
    SignalSource,
    User,
    utcnow,
)
from ..schemas import (
    ImportVerifyIn,
    PERIOD_RE,
    PlatformSettingIn,
    SignalRatingIn,
    SignalReportHandleIn,
    SignalReportIn,
)
from .signals import PUBLIC_STATUSES, _snapshot

router = APIRouter(tags=["signal-governance"])


def _public_signal_or_404(db: Session, signal_id: int) -> SignalSource:
    s = db.get(SignalSource, signal_id)
    if s is None or s.status not in PUBLIC_STATUSES:
        raise HTTPException(status_code=404, detail="信号源不存在或未上架")
    return s


def has_matched_flow(db: Session, sig: SignalSource) -> bool:
    """本租户是否有该信号（券商名称或编码 + master 账户）的结算流水。

    口径与 `engine/signal_stats.py` 一致：`lower(trim(Settlement.broker)) in (broker.name, broker.code)`
    且 `trim(Settlement.master_account) == trim(sig.master_account)`，并且该结算单有结算明细。
    当前会话必须是**租户会话**（settlements / settlement_items 的 RLS 只放行本租户）——
    这样「本租户有没有跟单流水」就由数据库保证了，不用手写 tenant_id 过滤。
    """
    master = (sig.master_account or "").strip()
    if sig.broker_id is None or not master:
        return False
    broker = db.get(Broker, sig.broker_id)
    if broker is None:
        return False
    names = {n.strip().lower() for n in (broker.name, broker.code) if n and n.strip()}
    if not names:
        return False
    stmt = (
        select(Settlement.id)
        .join(SettlementItem, SettlementItem.settlement_id == Settlement.id)
        .where(
            func.lower(func.trim(Settlement.broker)).in_(names),
            func.trim(Settlement.master_account) == master,
        )
        .limit(1)
    )
    return db.scalar(stmt) is not None


# ============ 会员：举报 / 评价 ============


@router.post("/catalog/signals/{signal_id}/report")
def report_signal(
    signal_id: int,
    body: SignalReportIn,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    """举报信号（民法典 1197 通知-处置入口）。同一人对同一信号未处置的举报只能有一条。"""
    s = _public_signal_or_404(db, signal_id)
    if s.owner_user_id == user.id:
        raise HTTPException(status_code=400, detail="不能举报自己的信号")
    dup = db.scalar(
        select(SignalReport.id).where(
            SignalReport.signal_source_id == signal_id,
            SignalReport.reporter_user_id == user.id,
            SignalReport.status == "open",
        )
    )
    if dup is not None:
        raise HTTPException(status_code=409, detail="你已举报该信号，平台正在核实")
    row = SignalReport(
        tenant_id=user.tenant_id,
        signal_source_id=signal_id,
        reporter_user_id=user.id,
        kind=body.kind,
        detail=(body.detail or "").strip()[:1000],
        status="open",
    )
    db.add(row)
    db.flush()
    audit(db, user.tenant_id, user.id, "signal_report.submit", f"id={row.id} signal={signal_id} kind={body.kind}")
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "signal_source_id": row.signal_source_id,
        "kind": row.kind,
        "detail": row.detail,
        "status": row.status,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.post("/catalog/signals/{signal_id}/rating")
def rate_signal(
    signal_id: int,
    body: SignalRatingIn,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    """给信号评分（1~5）：只有本租户存在该 master 的结算流水才允许（防刷分）。

    同一人同一信号只有一条（重复提交 = 更新分值/评语）。
    """
    s = _public_signal_or_404(db, signal_id)
    if s.owner_user_id == user.id:
        raise HTTPException(status_code=400, detail="不能给自己的信号评分")
    if not has_matched_flow(db, s):
        raise HTTPException(status_code=403, detail="仅在本团队有该策略结算流水的成员可评价")
    row = db.scalar(
        select(SignalRating).where(SignalRating.signal_source_id == signal_id, SignalRating.user_id == user.id)
    )
    if row is None:
        row = SignalRating(
            tenant_id=user.tenant_id,
            signal_source_id=signal_id,
            user_id=user.id,
            score=body.score,
            comment=(body.comment or "").strip()[:500],
        )
        db.add(row)
    else:
        row.score = body.score
        row.comment = (body.comment or "").strip()[:500]
        row.updated_at = utcnow()
    db.flush()
    audit(db, user.tenant_id, user.id, "signal_rating.submit", f"signal={signal_id} score={body.score}")
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "signal_source_id": row.signal_source_id,
        "score": row.score,
        "comment": row.comment,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get("/catalog/signals/{signal_id}/ratings")
def catalog_signal_ratings(
    signal_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_admin_db),
):
    """公开评价汇总：count / avg / 匿名条目（**不含 user_id / tenant_id**，跨租户聚合）。"""
    s = _public_signal_or_404(db, signal_id)
    rows = db.scalars(
        select(SignalRating).where(SignalRating.signal_source_id == signal_id).order_by(SignalRating.id.desc())
    ).all()
    total = len(rows)
    avg = f"{sum(r.score for r in rows) / total:.2f}" if total else "0.00"
    return {
        "signal_source_id": signal_id,
        "signal_code": s.code,
        "count": total,
        "avg": avg,
        "items": [
            {
                "score": r.score,
                "comment": r.comment or "",
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows[:100]
        ],
    }


# ============ 修订历史 ============


def _rev_out(r: SignalRevision) -> dict:
    return {
        "id": r.id,
        "version": r.version,
        "changed_by": r.changed_by,
        "changed_fields": r.changed_fields or [],
        "diff": r.diff or {},
        "reason": r.reason or "",
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


@router.get("/my/signals/{signal_id}/revisions")
def my_signal_revisions(
    signal_id: int,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    """作者看自己信号的修订历史（倒序；越权一律 404）。"""
    row = assert_signal_owner(user, db.get(SignalSource, signal_id))
    rows = db.scalars(
        select(SignalRevision).where(SignalRevision.signal_source_id == row.id).order_by(SignalRevision.id.desc())
    ).all()
    return [_rev_out(r) for r in rows]


@router.get("/platform/signals/{signal_id}/revisions")
def admin_signal_revisions(
    signal_id: int,
    _admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    if db.get(SignalSource, signal_id) is None:
        raise HTTPException(status_code=404, detail="信号源不存在")
    rows = db.scalars(
        select(SignalRevision).where(SignalRevision.signal_source_id == signal_id).order_by(SignalRevision.id.desc())
    ).all()
    return [_rev_out(r) for r in rows]


# ============ 超管：举报队列与处置 ============


@router.get("/platform/signal-reports")
def list_signal_reports(
    status: str = "open",
    kind: str | None = None,
    _admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """举报队列（默认 `open`；`open/dismissed/actioned/all`）。"""
    if status not in ("open", "dismissed", "actioned", "all"):
        raise HTTPException(status_code=422, detail="status 只能是 open/dismissed/actioned/all")
    stmt = select(SignalReport).order_by(SignalReport.id.desc())
    if status != "all":
        stmt = stmt.where(SignalReport.status == status)
    if kind in ("spam", "fraud", "misleading", "other"):
        stmt = stmt.where(SignalReport.kind == kind)
    rows = db.scalars(stmt).all()
    sig_ids = {r.signal_source_id for r in rows}
    sigs = {s.id: s for s in db.scalars(select(SignalSource).where(SignalSource.id.in_(sig_ids))).all()} if sig_ids else {}
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_({r.reporter_user_id for r in rows if r.reporter_user_id}))).all()} if rows else {}
    out = []
    for r in rows:
        sig = sigs.get(r.signal_source_id)
        u = users.get(r.reporter_user_id) if r.reporter_user_id else None
        out.append(
            {
                "id": r.id,
                "tenant_id": r.tenant_id,
                "signal_source_id": r.signal_source_id,
                "signal_code": sig.code if sig else "",
                "signal_name": sig.name if sig else "",
                "signal_status": sig.status if sig else "",
                "reporter_user_id": r.reporter_user_id,
                "reporter_username": u.username if u else "",
                "kind": r.kind,
                "detail": r.detail or "",
                "status": r.status,
                "action": r.action or "",
                "note": r.note or "",
                "handled_by": r.handled_by,
                "handled_at": r.handled_at.isoformat() if r.handled_at else None,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
        )
    return out


@router.post("/platform/signal-reports/{report_id}/handle")
def handle_signal_report(
    report_id: int,
    body: SignalReportHandleIn,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """处置举报：`dismiss` 忽略 / `warn` 警告（打 `flags` 标签）/ `offline` 下架（写 signal_reviews 留证）。"""
    row = db.get(SignalReport, report_id)
    if row is None:
        raise HTTPException(status_code=404, detail="举报记录不存在")
    if row.status != "open":
        raise HTTPException(status_code=409, detail="该举报已处置")
    note = (body.note or "").strip()[:500]
    sig = db.get(SignalSource, row.signal_source_id)
    if body.action == "dismiss":
        row.status = "dismissed"
    else:
        row.status = "actioned"
        if sig is not None:
            if body.action == "offline":
                sig.status = "offline"
                sig.discoverable = False
                sig.version = (sig.version or 1) + 1
                db.add(
                    SignalReview(
                        signal_source_id=sig.id,
                        tenant_id=sig.tenant_id,
                        action="offline",
                        actor_user_id=admin.id,
                        reason=(f"举报处置下架（{row.kind}）：{note}" if note else f"举报处置下架（{row.kind}）")[:500],
                        snapshot=_snapshot(sig),
                    )
                )
            else:  # warn
                flags = list(sig.flags or [])
                if "举报警告" not in flags:
                    flags.append("举报警告")
                sig.flags = flags
    row.action = body.action
    row.note = note
    row.handled_by = admin.id
    row.handled_at = utcnow()
    audit(
        db,
        row.tenant_id,
        admin.id,
        f"signal_report.{body.action}",
        f"id={row.id} signal={row.signal_source_id} note={note[:80]}",
    )
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "status": row.status,
        "action": row.action,
        "note": row.note,
        "handled_by": row.handled_by,
        "handled_at": row.handled_at.isoformat() if row.handled_at else None,
    }


# ============ 超管：平台参数 ============


@router.get("/platform/settings")
def get_platform_settings(_admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    """平台参数总览（默认值 + 已覆盖值 + 说明）。"""
    return list_settings(db)


@router.put("/platform/settings/{key}")
def put_platform_setting(
    key: str,
    body: PlatformSettingIn,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """改平台参数（白名单 key + 类型校验；未知 key / 类型不符 → 422）。"""
    try:
        row = set_setting(db, key, body.value, note=body.note, updated_by=admin.id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit(db, None, admin.id, "setting.update", f"key={key} value={json.dumps(body.value, ensure_ascii=False, default=str)[:120]}")
    db.commit()
    db.refresh(row)
    return {
        "key": row.key,
        "value": row.value,
        "note": row.note or "",
        "updated_by": row.updated_by,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


# ============ 历史业绩导入核验（P2 导入认证） ============


def _stmt_admin_out(row: SignalImportStatement, sig: SignalSource | None = None) -> dict:
    return {
        "id": row.id,
        "tenant_id": row.tenant_id,
        "signal_source_id": row.signal_source_id,
        "signal_name": (sig.name if sig is not None else None),
        "signal_code": (sig.code if sig is not None else None),
        "signal_status": (sig.status if sig is not None else None),
        "uploader_user_id": row.uploader_user_id,
        "file_name": row.file_name,
        "file_type": row.file_type,
        "file_hash": row.file_hash,
        "file_size": row.file_size,
        "period_start": row.period_start,
        "period_end": row.period_end,
        "month_count": row.parsed.get("month_count") if row.parsed else None,
        "total_profit": row.parsed.get("total_profit") if row.parsed else None,
        "win_ratio": row.parsed.get("win_ratio") if row.parsed else None,
        "months": row.parsed.get("months", []) if row.parsed else [],
        "anomalies": row.anomalies or [],
        "status": row.status,
        "reject_reason": row.reject_reason or "",
        "verified_by": row.verified_by,
        "verified_at": row.verified_at.isoformat() if row.verified_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _recompute_history_source(db: Session, signal_id: int) -> str:
    """按留证行重算信号源的 history_source：有 verified → imported_verified；有行 → imported_unverified；无 → none。

    会话 autoflush=False：先把本事务内的待写改动（如刚置的 row.status）flush 进库，否则下面的 SELECT 读不到。
    """
    db.flush()
    has_verified = db.scalar(
        select(SignalImportStatement.id).where(
            SignalImportStatement.signal_source_id == signal_id,
            SignalImportStatement.status == "verified",
        )
    )
    if has_verified is not None:
        val = "imported_verified"
    else:
        has_any = db.scalar(select(SignalImportStatement.id).where(SignalImportStatement.signal_source_id == signal_id))
        val = "imported_unverified" if has_any is not None else "none"
    sig = db.get(SignalSource, signal_id)
    if sig is not None:
        sig.history_source = val
    return val


# ============ 转户转化漏斗（P2-1） ============


@router.get("/platform/funnels")
def platform_funnels(
    period: str | None = None,
    _admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """转户转化漏斗（超管）：square_view → detail_view → follow_click / cooperation_contact。

    - `period=YYYY-MM` 按自然月过滤；留空看全部（口径与立项一致：先自然月）；
    - 分组 = 绑定券商 is_partner（True=合作券商 / False|None=非合作或未绑券商）；
    - super_admin 产生的浏览不计入（上报端点直接跳过）。
    """
    if period and not PERIOD_RE.match(period):
        raise HTTPException(status_code=422, detail="period 格式必须为 YYYY-MM，或留空看全部")
    q = (
        select(SignalEvent.event_type, Broker.is_partner, func.count())
        .select_from(SignalEvent)
        .join(SignalSource, SignalSource.id == SignalEvent.signal_source_id)
        .join(Broker, Broker.id == SignalSource.broker_id, isouter=True)
        .group_by(SignalEvent.event_type, Broker.is_partner)
    )
    if period:
        start = date.fromisoformat(f"{period}-01")
        if start.month == 12:
            end = date(start.year + 1, 1, 1)
        else:
            end = date(start.year, start.month + 1, 1)
        q = q.where(SignalEvent.created_at >= start, SignalEvent.created_at < end)
    rows = db.execute(q).all()
    return funnel_out(period, [(t, ip, n) for t, ip, n in rows])


@router.get("/platform/import-statements")
def list_import_statements(
    status: str | None = None,
    signal_id: int | None = None,
    _admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """历史导入核验队列（超管）：status=pending/verified/rejected/all，可按信号源过滤。"""
    if status is not None and status not in ("pending", "verified", "rejected", "all"):
        raise HTTPException(status_code=422, detail="status 只能是 pending/verified/rejected/all")
    q = select(SignalImportStatement).order_by(SignalImportStatement.id.desc())
    if status and status != "all":
        q = q.where(SignalImportStatement.status == status)
    if signal_id is not None:
        q = q.where(SignalImportStatement.signal_source_id == signal_id)
    rows = db.scalars(q).all()
    sigmap = {}
    for r in rows:
        if r.signal_source_id not in sigmap:
            sigmap[r.signal_source_id] = db.get(SignalSource, r.signal_source_id)
    return [_stmt_admin_out(r, sigmap.get(r.signal_source_id)) for r in rows]


@router.post("/platform/import-statements/{statement_id}/verify")
def verify_import_statement(
    statement_id: int,
    body: ImportVerifyIn,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """核验历史导入：`verified`（徽章升 imported_verified）/ `rejected`（须给理由）。

    核验后按留证行重算 `signal_sources.history_source`；审计 `signal_import.verify|reject`。
    """
    row = db.get(SignalImportStatement, statement_id)
    if row is None:
        raise HTTPException(status_code=404, detail="留证不存在")
    if row.status != "pending":
        raise HTTPException(status_code=409, detail="该留证已核验过，不能重复处置")
    if body.decision == "rejected" and not body.reject_reason.strip():
        raise HTTPException(status_code=400, detail="驳回必须填写理由")
    row.status = body.decision
    row.reject_reason = body.reject_reason.strip() if body.decision == "rejected" else ""
    row.verified_by = admin.id
    row.verified_at = utcnow()
    history = _recompute_history_source(db, row.signal_source_id)
    audit(
        db,
        row.tenant_id,
        admin.id,
        "signal_import.verify" if body.decision == "verified" else "signal_import.reject",
        f"statement_id={row.id} signal_id={row.signal_source_id} decision={body.decision} history={history}",
    )
    db.commit()
    db.refresh(row)
    out = _stmt_admin_out(row, db.get(SignalSource, row.signal_source_id))
    out["history_source"] = history
    return out
