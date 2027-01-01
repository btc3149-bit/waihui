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
"""
import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..deps import assert_signal_owner, audit, get_db_with_tenant, require_tenant_member
from ..models import Broker, BrokerConnection, SignalReview, SignalSource, User, utcnow
from ..schemas import MemberSignalIn, MemberSignalPatch, MemberSignalStatusIn
from .signals import _brokers_map, _signal_out, _snapshot

router = APIRouter(tags=["member-signals"])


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
    data = body.model_dump()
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
    row = assert_signal_owner(user, db.get(SignalSource, signal_id))
    if row.status != "draft":
        raise HTTPException(status_code=409, detail="只有草稿状态的信号可以编辑")
    if (row.review_status or "none") == "pending":
        raise HTTPException(status_code=409, detail="信号正在审核中，不可编辑")
    data = body.model_dump(exclude_unset=True)
    merged_broker = data.get("broker_id", row.broker_id)
    merged_master = data.get("master_account", row.master_account)
    _validate_binding(db, user.tenant_id, merged_broker, merged_master, exclude_id=signal_id)
    for k, v in data.items():
        setattr(row, k, v)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="该券商与 master 账户已被占用") from exc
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
