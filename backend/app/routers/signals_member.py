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
- 本文件只有草稿创建/编辑/查看（P1 状态机 submit/approve/reject/offline 另做）。
"""
import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..deps import assert_signal_owner, audit, get_db_with_tenant, require_tenant_member
from ..models import Broker, BrokerConnection, SignalSource, User
from ..schemas import MemberSignalIn, MemberSignalPatch
from .signals import _brokers_map, _signal_out

router = APIRouter(tags=["member-signals"])


def _member_out(s: SignalSource, broker: Broker | None) -> dict:
    """会员视角输出：在公共投影上补归属字段（作者看自己的归属是合理的）。"""
    out = _signal_out(s, broker)
    out["tenant_id"] = s.tenant_id
    out["owner_user_id"] = s.owner_user_id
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
