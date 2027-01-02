"""信号源会员自助上架（P1）：作者端 `/my/signals*` 写接口。

双保险（两道闸，缺一不可）：
1. **数据库层**：走 `get_db_with_tenant`（forex_app 角色 + SET LOCAL app.tenant_id），
   RLS 写策略 `signal_sources_tenant_write` 要求 `tenant_id IS NOT NULL AND app_tenant_matches(tenant_id)`；
   forex_app 无 DELETE 权限（作者不得自删，只能下线）。
2. **服务层**：每个入口先 `assert_signal_owner(user, sig)` —— 同租户 + 同作者，越权一律 **404**。

约束：
- 入参用 `MemberSignalIn` / `MemberSignalPatch`（`extra="forbid"`）：白名单外字段（code / status /
  tenant_id / owner_user_id / platform_share_pct / stat_* / sort_order 等）直接 422。
- `code` 由服务端生成（`m{tenant_id}-{hex6}`），不暴露给作者；`owner_user_id`/`tenant_id` 由登录态写入。
- `provider` 固定 `other`（会员策略），不用它区分归属（归属看 `tenant_id/owner_user_id`）。
- 上架前提（§8 第 3 项）：`broker_id` 与 `master_account` 同时非空时，必须已存在本租户的
  `broker_connections` 接入实例（enabled）；且 `broker_id + master_account` 全局唯一（跨租户），
  冲突文案不泄露对方归属。
- 状态机（P1）：草稿（review_status=none/rejected）→ `POST /my/signals/{id}/submit` 提交 → pending
  （超管 `/platform/signal-applications` 队列 → `/platform/signals/{id}/review` approve/reject）；
  通过后作者可 `POST /my/signals/{id}/status`（pause / resume / offline，offline 后不可自行恢复）。
  每次动作写 `signal_reviews` 快照（RLS 只允许租户会话追加 submit/pause/resume/offline 四种动作）
  + 审计 `member_signal.*`。
- 作者只读明细（P1 第二批）：`GET /my/signals/{id}/reviews`（审核时间轴）、
  `GET /my/signals/{id}/shares`（**脱敏汇总**：totals + periods，不含跨租户 details）。
- 同租户团队长只读：`GET /tenant/signals`（`require_tenant_leader`，显式 tenant_id 过滤）。
- 违禁词机审（`engine/signal_guard.py`）：create / patch / submit 三处，命中即 400；
  词库 = 内置词表 + `platform_settings['signal_guard.extra_terms']`（运营追加）。
- P1 第三批：编辑草稿写 `signal_revisions`（旧值/新值 diff + 快照，`version` 递增）；
  提交审核前必须实名（`member_verifications.status='verified'`，受
  `platform_settings['member_signal.require_verification']` 控制）；
  总开关 `platform_settings['member_signal.enabled']` 关掉时 create/patch/submit/status 一律 403。
"""
import secrets
from decimal import Decimal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import AdminSessionLocal
from ..deps import assert_signal_owner, audit, get_db_with_tenant, require_tenant_leader, require_tenant_member
from ..engine.platform_settings import extra_banned_terms, setting_bool
from ..engine.signal_guard import find_banned_terms
from ..engine.signal_import import (
    IMPORT_MAX_BYTES,
    MAX_SINGLE_PERIOD_RETURN_PCT,
    ImportParseError,
    cross_check_overlap,
    file_digest,
    parse_statement_csv,
)
from ..engine.signal_stats import broker_aliases as _import_broker_aliases
from ..models import (
    Broker,
    BrokerConnection,
    MemberVerification,
    SignalImportStatement,
    SignalReview,
    SignalRevision,
    SignalShare,
    SignalSource,
    User,
    utcnow,
)
from ..schemas import MemberSignalIn, MemberSignalPatch, MemberSignalStatusIn
from .signals import _brokers_map, _signal_out, _snapshot

router = APIRouter(tags=["member-signals"])

ZERO = Decimal("0")
GUARD_FIELDS = ("name", "summary", "description", "notice", "fee_note", "strategy_type")


def _ensure_market_enabled(db: Session) -> None:
    """合规熔断 G1：会员自助上架总开关（`platform_settings['member_signal.enabled']`，默认开）。"""
    if not setting_bool(db, "member_signal.enabled"):
        raise HTTPException(status_code=403, detail="会员自助上架功能暂未开放")


def _require_verified(db: Session, user: User) -> None:
    """提交审核前必须实名（§8 第 4 项）；开关 `member_signal.require_verification` 默认开。"""
    if not setting_bool(db, "member_signal.require_verification"):
        return
    row = db.scalar(
        select(MemberVerification).where(
            MemberVerification.tenant_id == user.tenant_id, MemberVerification.user_id == user.id
        )
    )
    if row is None or row.status != "verified":
        raise HTTPException(status_code=400, detail="提交审核前需先完成实名认证（我的 → 实名认证）")


def _jsonable(v):
    """diff 落 JSON 用：Decimal → str，其余原样（非 JSON 类型退化为 str）。"""
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, (list, dict)):
        return v
    return str(v)


def _guard_terms(db: Session, *texts: str | None) -> None:
    """违禁词机审（§4.6）：命中即 400 并指出词，提示改写（人工审核仍是最终闸门）。"""
    hits = find_banned_terms(*texts, extra=extra_banned_terms(db))
    if hits:
        raise HTTPException(
            status_code=400,
            detail=f"文案包含违禁词「{hits[0]}」（命中：{'、'.join(hits[:3])}），请改写后再提交",
        )



def _member_out(s: SignalSource, broker: Broker | None) -> dict:
    """会员视角输出：公共投影 + 归属/审核/分成字段（不含别租户任何信息）。"""
    out = _signal_out(s, broker)
    out.update(
        {
            "tenant_id": s.tenant_id,
            "owner_user_id": s.owner_user_id,
            "owner_kind": s.owner_kind or "platform",
            "review_status": s.review_status or "none",
            "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
            "reviewed_at": s.reviewed_at.isoformat() if s.reviewed_at else None,
            "reject_reason": s.reject_reason or "",
            "version": s.version or 1,
            "platform_share_pct": str(s.platform_share_pct) if s.platform_share_pct is not None else "0",
        }
    )
    return out


def _leader_out(s: SignalSource, broker: Broker | None) -> dict:
    """同租户团队长只读视角：公共投影 + 审核进度，**不含** platform_share_pct 等平台商务字段。"""
    out = _signal_out(s, broker)
    out.update(
        {
            "tenant_id": s.tenant_id,
            "owner_user_id": s.owner_user_id,
            "owner_kind": s.owner_kind or "platform",
            "review_status": s.review_status or "none",
            "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
            "reviewed_at": s.reviewed_at.isoformat() if s.reviewed_at else None,
            "reject_reason": s.reject_reason or "",
            "version": s.version or 1,
        }
    )
    return out


def _gen_code(db: Session, tenant_id: int) -> str:
    """服务端生成信号编号（不暴露输入框，杜绝 code 冲突与「抢注好看编号」）。"""
    for _ in range(8):
        code = f"m{tenant_id}-{secrets.token_hex(3)}"
        if db.scalar(select(SignalSource.id).where(SignalSource.code == code)) is None:
            return code
    raise HTTPException(status_code=500, detail="信号编号生成失败，请重试")


def _validate_binding(db: Session, tenant_id: int, broker_id: int | None, master_account: str | None, exclude_id: int | None = None) -> None:
    """会员草稿的绑定校验：券商存在、有本租户接入实例、master 全局未被占用（文案不泄露对方）。"""
    master = (master_account or "").strip()
    if broker_id is not None and db.get(Broker, broker_id) is None:
        raise HTTPException(status_code=400, detail="所属券商不存在")
    if broker_id is None or not master:
        return
    conn_id = db.scalar(
        select(BrokerConnection.id).where(
            BrokerConnection.tenant_id == tenant_id,
            BrokerConnection.broker_id == broker_id,
            BrokerConnection.master_account == master,
            BrokerConnection.enabled.is_(True),
        )
    )
    if conn_id is None:
        raise HTTPException(status_code=400, detail="该券商与 master 账户尚未开通接入实例，请先在「接入实例」里开通")
    stmt = select(SignalSource.id).where(SignalSource.broker_id == broker_id, SignalSource.master_account == master)
    if exclude_id is not None:
        stmt = stmt.where(SignalSource.id != exclude_id)
    if db.scalar(stmt) is not None:
        raise HTTPException(status_code=409, detail="该券商与 master 账户已被占用")


@router.get("/my/signals")
def my_signals(user: User = Depends(require_tenant_member), db: Session = Depends(get_db_with_tenant)):
    """我（本人作者）名下本租户的信号列表（草稿也返回；RLS 下仍显式加归属过滤）。"""
    rows = db.scalars(
        select(SignalSource)
        .where(SignalSource.tenant_id == user.tenant_id, SignalSource.owner_user_id == user.id)
        .order_by(SignalSource.id.desc())
    ).all()
    bmap = _brokers_map(db, rows)
    return [_member_out(s, bmap.get(s.broker_id)) for s in rows]


@router.post("/my/signals")
def create_my_signal(
    body: MemberSignalIn,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    """创建信号草稿（归属/状态/编号由服务端定，作者只能填白名单字段）。"""
    _ensure_market_enabled(db)
    data = body.model_dump()
    _guard_terms(db, data["name"], data["summary"], data["description"], data["notice"], data["fee_note"], data["strategy_type"], *data["tags"])
    _validate_binding(db, user.tenant_id, data.get("broker_id"), data.get("master_account"))
    row = SignalSource(
        code=_gen_code(db, user.tenant_id),
        name=data["name"],
        status="draft",
        tenant_id=user.tenant_id,
        owner_user_id=user.id,
        owner_kind="member",
        review_status="none",
        verification_level="L0",
        discoverable=True,
        provider="other",
        provider_name="",
        broker_id=data.get("broker_id"),
        master_account=data["master_account"],
        pamm_url=data["pamm_url"],
        logo_url=data["logo_url"],
        strategy_type=data["strategy_type"],
        symbols=data["symbols"],
        risk_level=data["risk_level"],
        start_date=data["start_date"],
        min_follow_amount=data["min_follow_amount"],
        fee_note=data["fee_note"],
        summary=data["summary"],
        description=data["description"],
        notice=data["notice"],
        tags=data["tags"],
        base_capital=data["base_capital"],
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:  # 并发抢同一 broker+master：唯一索引兜底
        db.rollback()
        raise HTTPException(status_code=409, detail="该券商与 master 账户已被占用") from exc
    audit(db, user.tenant_id, user.id, "member_signal.create", f"id={row.id} code={row.code} name={row.name}")
    db.commit()
    db.refresh(row)
    broker = db.get(Broker, row.broker_id) if row.broker_id is not None else None
    return _member_out(row, broker)


@router.get("/my/signals/{signal_id}")
def my_signal_detail(
    signal_id: int,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    row = assert_signal_owner(user, db.get(SignalSource, signal_id))
    broker = db.get(Broker, row.broker_id) if row.broker_id is not None else None
    return _member_out(row, broker)


@router.patch("/my/signals/{signal_id}")
def update_my_signal(
    signal_id: int,
    body: MemberSignalPatch,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    """编辑草稿（只有 draft 可改；白名单字段；改绑定要重新过接入实例与唯一性校验）。"""
    _ensure_market_enabled(db)
    row = assert_signal_owner(user, db.get(SignalSource, signal_id))
    if row.status != "draft":
        raise HTTPException(status_code=409, detail="只有草稿状态的信号可以编辑")
    if (row.review_status or "none") == "pending":
        raise HTTPException(status_code=409, detail="信号正在审核中，不可编辑")
    data = body.model_dump(exclude_unset=True)
    _guard_terms(
        db,
        *(data.get(f) for f in GUARD_FIELDS if isinstance(data.get(f), str)),
        *(data.get("tags") or []),
    )
    merged_broker = data.get("broker_id", row.broker_id)
    merged_master = data.get("master_account", row.master_account)
    _validate_binding(db, user.tenant_id, merged_broker, merged_master, exclude_id=signal_id)
    old_vals = {k: getattr(row, k) for k in data}
    for k, v in data.items():
        setattr(row, k, v)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="该券商与 master 账户已被占用") from exc
    # 修订留证（P1 第三批）：只记真正变了的字段（旧值/新值）+ 快照，append-only
    diff: dict[str, dict] = {}
    for k, old in old_vals.items():
        new = getattr(row, k)
        if _jsonable(old) != _jsonable(new):
            diff[k] = {"old": _jsonable(old), "new": _jsonable(new)}
    if diff:
        row.version = (row.version or 1) + 1
        db.add(
            SignalRevision(
                signal_source_id=row.id,
                tenant_id=row.tenant_id,
                version=row.version,
                changed_by=user.id,
                changed_fields=sorted(diff),
                diff=diff,
                snapshot=_snapshot(row),
                reason="",
            )
        )
    changed = ",".join(sorted(data.keys())) or "-"
    audit(db, user.tenant_id, user.id, "member_signal.update", f"id={signal_id} code={row.code} fields={changed}")
    db.commit()
    db.refresh(row)
    broker = db.get(Broker, row.broker_id) if row.broker_id is not None else None
    return _member_out(row, broker)


# ============ 上架状态机（P1）：submit → pending → approve/reject → pause/resume/offline ============


@router.post("/my/signals/{signal_id}/submit")
def submit_my_signal(
    signal_id: int,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    """提交平台审核：草稿 → pending（写 signal_reviews 快照 + 审计 member_signal.submit）。

    被驳回（rejected）后可直接改草稿再提交；pending 期间不可编辑、不可重复提交。
    """
    _ensure_market_enabled(db)
    row = assert_signal_owner(user, db.get(SignalSource, signal_id))
    if row.status != "draft":
        raise HTTPException(status_code=409, detail="只有草稿状态的信号可以提交审核")
    rs = row.review_status or "none"
    if rs == "pending":
        raise HTTPException(status_code=409, detail="信号已提交，正在等待平台审核")
    if rs == "approved":
        raise HTTPException(status_code=409, detail="信号已通过审核，无需重复提交")
    if row.broker_id is None or not (row.master_account or "").strip():
        raise HTTPException(status_code=400, detail="提交审核前必须绑定券商与 master 账户")
    if not (row.pamm_url or "").strip():
        raise HTTPException(status_code=400, detail="提交审核前必须填写 PAMM 分享链接")
    if not (row.summary or "").strip():
        raise HTTPException(status_code=400, detail="提交审核前必须填写一句话简介")
    _guard_terms(
        db, row.name, row.summary, row.description, row.notice, row.fee_note, row.strategy_type, *(row.tags or [])
    )
    _require_verified(db, user)
    _validate_binding(db, user.tenant_id, row.broker_id, row.master_account, exclude_id=row.id)
    row.review_status = "pending"
    row.submitted_at = utcnow()
    row.reject_reason = ""
    row.version = (row.version or 1) + 1
    db.add(
        SignalReview(
            signal_source_id=row.id,
            tenant_id=row.tenant_id,
            action="submit",
            actor_user_id=user.id,
            reason="",
            snapshot=_snapshot(row),
        )
    )
    audit(db, user.tenant_id, user.id, "member_signal.submit", f"id={row.id} code={row.code}")
    db.commit()
    db.refresh(row)
    broker = db.get(Broker, row.broker_id) if row.broker_id is not None else None
    return _member_out(row, broker)


@router.post("/my/signals/{signal_id}/status")
def set_my_signal_status(
    signal_id: int,
    body: MemberSignalStatusIn,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    """作者自助状态动作（仅审核通过后可用）：pause 暂停 / resume 恢复 / offline 下架。

    - offline 后作者不能自行恢复上架（resume → 409），需重新走审核；
    - offline 同时置 discoverable=false（不进广场，直链也不可见：status 不在公开状态里）。
    """
    _ensure_market_enabled(db)
    row = assert_signal_owner(user, db.get(SignalSource, signal_id))
    if (row.review_status or "none") != "approved":
        raise HTTPException(status_code=409, detail="信号通过平台审核后才能操作上架状态")
    action = body.action
    if action == "pause":
        if row.status not in ("raising", "running"):
            raise HTTPException(status_code=409, detail="只有上架中的信号可以暂停")
        row.status = "paused"
    elif action == "resume":
        if row.status == "offline":
            raise HTTPException(status_code=409, detail="已下线的信号不能自行恢复上架，需重新提交平台审核")
        if row.status != "paused":
            raise HTTPException(status_code=409, detail="只有已暂停的信号可以恢复")
        row.status = "running"
    else:  # offline
        if row.status == "offline":
            raise HTTPException(status_code=409, detail="信号已处于下线状态")
        row.status = "offline"
    row.discoverable = row.status != "offline"
    row.version = (row.version or 1) + 1
    db.add(
        SignalReview(
            signal_source_id=row.id,
            tenant_id=row.tenant_id,
            action=action,
            actor_user_id=user.id,
            reason="",
            snapshot=_snapshot(row),
        )
    )
    audit(db, user.tenant_id, user.id, f"member_signal.{action}", f"id={row.id} code={row.code} status={row.status}")
    db.commit()
    db.refresh(row)
    broker = db.get(Broker, row.broker_id) if row.broker_id is not None else None
    return _member_out(row, broker)


# ============ 会员作者：审核记录 / 脱敏分成汇总（P1 第二批） ============


@router.get("/my/signals/{signal_id}/reviews")
def my_signal_reviews(
    signal_id: int,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    """作者看自己信号的审核时间轴（signal_reviews 快照，RLS 只放行本租户行）。"""
    row = assert_signal_owner(user, db.get(SignalSource, signal_id))
    rows = db.scalars(
        select(SignalReview).where(SignalReview.signal_source_id == row.id).order_by(SignalReview.id.desc())
    ).all()
    return [
        {
            "id": r.id,
            "action": r.action,
            "reason": r.reason or "",
            "actor_user_id": r.actor_user_id,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.get("/my/signals/{signal_id}/shares")
def my_signal_shares(
    signal_id: int,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    """作者自己的信号分成**脱敏汇总**：只给汇总 + 周期列表。

    绝不返回 `SignalShare.details`（含跨租户 tenant_id / tenant_code / 单租户客户利润）——
    与 docs §4.7「作者不可见其他租户明细」对齐。
    """
    row = assert_signal_owner(user, db.get(SignalSource, signal_id))
    shares = db.scalars(
        select(SignalShare).where(SignalShare.signal_source_id == row.id).order_by(SignalShare.period.desc())
    ).all()

    def _sum(attr: str, status: str | None = None) -> Decimal:
        total = ZERO
        for sh in shares:
            if status is not None and sh.status != status:
                continue
            total += Decimal(str(getattr(sh, attr) or 0))
        return total

    return {
        "signal_source_id": row.id,
        "signal_code": row.code,
        "signal_name": row.name,
        "platform_share_pct": str(row.platform_share_pct) if row.platform_share_pct is not None else "0",
        "period_count": len(shares),
        "totals": {
            "customer_profit": str(_sum("customer_profit")),
            "platform_fee": str(_sum("platform_fee")),
            "share_amount": str(_sum("share_amount")),
            "accrued_share": str(_sum("share_amount", "accrued")),
            "settled_share": str(_sum("share_amount", "settled")),
        },
        "periods": [
            {
                "period": sh.period,
                "share_pct": str(sh.share_pct),
                "customer_profit": str(sh.customer_profit),
                "platform_fee": str(sh.platform_fee),
                "share_amount": str(sh.share_amount),
                "status": sh.status,
                "settled_at": sh.settled_at.isoformat() if sh.settled_at else None,
            }
            for sh in shares
        ],
    }


# ============ 同租户团队长只读（不能改会员信号） ============


@router.get("/tenant/signals")
def tenant_member_signals(
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    """本租户会员提交的信号申请与状态（只读，团队长看团队；不含平台分成比例）。

    RLS 对 `signal_sources` 的 SELECT 是广场全量可读（`USING (true)`），
    所以这里**显式**按 tenant_id 过滤，不能只靠 RLS。
    """
    rows = db.scalars(
        select(SignalSource)
        .where(SignalSource.tenant_id == user.tenant_id, SignalSource.owner_kind == "member")
        .order_by(SignalSource.id.desc())
    ).all()
    bmap = _brokers_map(db, rows)
    return [_leader_out(s, bmap.get(s.broker_id)) for s in rows]


# ============ 历史业绩导入（P2 导入认证） ============


def _import_stmt_out(row: SignalImportStatement, detailed: bool) -> dict:
    out = {
        "id": row.id,
        "signal_source_id": row.signal_source_id,
        "file_name": row.file_name,
        "file_type": row.file_type,
        "file_size": row.file_size,
        "period_start": row.period_start,
        "period_end": row.period_end,
        "month_count": row.parsed.get("month_count") if row.parsed else None,
        "total_profit": row.parsed.get("total_profit") if row.parsed else None,
        "anomalies": row.anomalies or [],
        "status": row.status,
        "reject_reason": row.reject_reason or "",
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "verified_at": row.verified_at.isoformat() if row.verified_at else None,
    }
    if detailed:
        out["parsed"] = row.parsed or {}
    return out


@router.get("/my/signals/{signal_id}/import-statements")
def my_import_statements(
    signal_id: int,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    """作者查看自己信号的历史导入留证清单（含解析摘要与异常提示）。"""
    sig = assert_signal_owner(user, db.get(SignalSource, signal_id))
    rows = db.scalars(
        select(SignalImportStatement)
        .where(SignalImportStatement.signal_source_id == sig.id)
        .order_by(SignalImportStatement.id.desc())
    ).all()
    return [_import_stmt_out(r, detailed=True) for r in rows]


@router.post("/my/signals/{signal_id}/import-statements")
async def upload_import_statement(
    signal_id: int,
    file: UploadFile,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    """上传历史对账单 CSV（≤2MB）→ SHA256 留证 + 解析 + 防伪检测 → pending（等待超管核验）。

    - 不进 settlements、不产生分成；徽章 = `signal_sources.history_source`（上传即 imported_unverified）。
    - 防伪：同信号同文件哈希去重（409）；与平台已有流水重叠月交叉比对；异常检测（单月 >15%、断档、出金提示）。
    """
    _ensure_market_enabled(db)
    sig = assert_signal_owner(user, db.get(SignalSource, signal_id))
    if sig.status == "offline":
        raise HTTPException(status_code=400, detail="信号已下线，不能导入历史业绩")
    if not sig.broker_id or not (sig.master_account or "").strip():
        raise HTTPException(status_code=400, detail="请先绑定所属券商与 master 账户，再导入历史业绩")
    if (sig.review_status or "") == "rejected":
        raise HTTPException(status_code=400, detail="信号已被退回，暂不能导入历史业绩")

    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="文件为空")
    if len(content) > IMPORT_MAX_BYTES:
        raise HTTPException(status_code=400, detail="文件超过 2MB 上限")

    digest = file_digest(content)
    dup = db.scalar(
        select(SignalImportStatement.id).where(
            SignalImportStatement.signal_source_id == sig.id, SignalImportStatement.file_hash == digest
        )
    )
    if dup is not None:
        raise HTTPException(status_code=409, detail="同一文件已上传过（哈希相同），请勿重复提交")

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="文件需为 UTF-8 编码的 CSV") from exc
    try:
        parsed = parse_statement_csv(text, base_capital=sig.base_capital or None)
    except ImportParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    anomalies = []
    if parsed.get("anomaly_months"):
        anomalies.append(f"single_period_return_above_{MAX_SINGLE_PERIOD_RETURN_PCT}%:{','.join(parsed['anomaly_months'])}")
    if parsed.get("gaps"):
        anomalies.append(f"month_gaps:{','.join(parsed['gaps'])}")

    # 防伪第二道：与平台已有结算流水重叠月交叉比对（admin 会话跨租户读流水）
    admin = AdminSessionLocal()
    try:
        broker = admin.get(Broker, sig.broker_id)
        aliases = _import_broker_aliases(broker) if broker is not None else []
        anomalies.extend(cross_check_overlap(admin, aliases, sig.master_account.strip(), parsed))
    finally:
        admin.close()

    row = SignalImportStatement(
        tenant_id=sig.tenant_id,
        signal_source_id=sig.id,
        uploader_user_id=user.id,
        file_name=(file.filename or "statement.csv")[:200],
        file_type="csv",
        file_hash=digest,
        file_size=len(content),
        period_start=parsed["period_start"],
        period_end=parsed["period_end"],
        parsed=parsed,
        anomalies=anomalies,
        status="pending",
    )
    db.add(row)
    if (sig.history_source or "none") == "none":
        sig.history_source = "imported_unverified"
    audit(
        db,
        sig.tenant_id,
        user.id,
        "signal_import.upload",
        f"signal_id={sig.id} file={row.file_name} hash={digest[:12]} periods={parsed['period_start']}..{parsed['period_end']}",
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="同一文件已上传过（哈希相同）") from exc
    db.refresh(row)
    return _import_stmt_out(row, detailed=True)
