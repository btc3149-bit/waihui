"""信号源（步骤 2）：平台超管上架/维护，全平台成员（团队长/推广员）在信号源广场浏览与查看详情。

- 读接口 `/catalog/signals`、`/catalog/signals/{id}`：已登录用户可见；只暴露上架状态
  （raising / running / paused），草稿（draft）与已下线（offline）仅超管后台可见。
- 管理接口 `/platform/signals`：仅平台超管（get_admin_db 绕过 RLS），写审计 `signal.*`。
- 会员「选择信号源」= 跳转信号源绑定的券商 PAMM 分享链接（pamm_url），本模块只负责展示与校验。
- 数据库层 RLS 对 forex_app 只开放 SELECT（见 migrations/001_rls.sql）。
"""
from decimal import Decimal
from datetime import datetime, timezone
import hashlib

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_admin_db
from ..deps import audit, get_current_user, get_db_with_tenant, require_super_admin
from ..engine.platform_settings import get_setting
from ..engine.risk_disclosure import STAT_KEYS, stats_unlocked
from ..engine.signal_board import BOARDS, NEW_SIGNAL_DAYS, board_rules, compute_score, eligible
from ..engine.signal_shares import generate_signal_shares, share_out
from ..engine.signal_stats import recompute_signal_stats
from ..models import Broker, SignalEvent, SignalRating, SignalReview, SignalShare, SignalSource, User, utcnow
from ..schemas import PlatformSettlementIn, SignalEventBatchIn, SignalIn, SignalPatch, SignalReviewIn, SignalSharePatch

router = APIRouter(tags=["signals"])

# 三端可见状态（草稿、已下线不对成员展示）
PUBLIC_STATUSES = ("raising", "running", "paused")

STAT_FIELDS = (
    "stat_return_total",
    "stat_return_1m",
    "stat_return_3m",
    "stat_return_6m",
    "stat_return_12m",
    "stat_max_drawdown",
    "stat_win_rate",
    "stat_running_days",
    "stat_followers",
    "stat_aum",
)


def _dec_str(v: Decimal | None) -> str | None:
    return None if v is None else str(v)


def _broker_brief(b: Broker | None) -> dict | None:
    if b is None:
        return None
    return {
        "id": b.id,
        "name": b.name,
        "code": b.code,
        "logo_url": b.logo_url or "",
        "website": b.website or "",
        "access_modes": b.access_modes or [],
        "is_partner": bool(b.is_partner),
    }


def _signal_out(s: SignalSource, broker: Broker | None, unlocked: bool = True) -> dict:
    """公共投影（三端广场 / 直链详情）。

    `unlocked=False` → G3 锁定态（未勾选风险揭示书）：只给目录级信息（名称/策略类型/风险等级/徽章），
    业绩数字、净值曲线、PAMM 链接、业绩来源一律抹掉；`stats_locked=true` 提示前端先走揭示书。
    """
    stats = {
        "return_total": _dec_str(s.stat_return_total),
        "return_1m": _dec_str(s.stat_return_1m),
        "return_3m": _dec_str(s.stat_return_3m),
        "return_6m": _dec_str(s.stat_return_6m),
        "return_12m": _dec_str(s.stat_return_12m),
        "max_drawdown": _dec_str(s.stat_max_drawdown),
        "win_rate": _dec_str(s.stat_win_rate),
        "running_days": s.stat_running_days,
        "followers": s.stat_followers,
        "aum": _dec_str(s.stat_aum),
    }
    if not unlocked:
        stats = {k: None for k in STAT_KEYS}
    out = {
        "id": s.id,
        "code": s.code,
        "name": s.name,
        "status": s.status,
        "broker_id": s.broker_id,
        "broker": _broker_brief(broker),
        # 采集开放、跟单收口：False = 非合作券商信号，仅业绩展示，跟单入口换成合作券商引导
        "followable": bool(broker is not None and broker.is_partner),
        # 历史业绩导入（P2）：none | imported_unverified | imported_verified
        "history_source": s.history_source or "none",
        "master_account": s.master_account or "",
        "pamm_url": (s.pamm_url or "") if unlocked else "",
        "logo_url": s.logo_url or "",
        "provider": s.provider,
        "provider_name": s.provider_name or "",
        "strategy_type": s.strategy_type or "",
        "symbols": s.symbols or [],
        "risk_level": s.risk_level,
        "start_date": s.start_date or "",
        "min_follow_amount": _dec_str(s.min_follow_amount) if s.min_follow_amount is not None else "0",
        "fee_note": s.fee_note or "",
        "summary": s.summary or "",
        "description": s.description or "",
        "notice": s.notice or "",
        "tags": s.tags or [],
        "sort_order": s.sort_order,
        "base_capital": _dec_str(s.base_capital) if s.base_capital is not None else "10000",
        "stats_source": (s.stats_source or "none") if unlocked else "none",
        "verification_level": s.verification_level or "L2",
        "ea_declared": s.ea_declared or "",
        "discoverable": bool(s.discoverable),
        "flags": s.flags or [],
        "stats_updated_at": s.stats_updated_at.isoformat() if (unlocked and s.stats_updated_at) else None,
        "stats": stats,
        "has_stats": unlocked and any(getattr(s, f) is not None for f in STAT_FIELDS),
        "stats_locked": not unlocked,
        "equity_curve": (s.equity_curve or []) if unlocked else [],
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }
    return out


def _admin_out(s: SignalSource, broker: Broker | None) -> dict:
    """超管视角输出：公共投影 + 归属/审核/分成字段（这些字段不对成员暴露）。"""
    out = _signal_out(s, broker)
    out.update(
        {
            "tenant_id": s.tenant_id,
            "owner_user_id": s.owner_user_id,
            "owner_kind": s.owner_kind or "platform",
            "review_status": s.review_status or "approved",
            "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
            "reviewed_at": s.reviewed_at.isoformat() if s.reviewed_at else None,
            "reviewed_by": s.reviewed_by,
            "reject_reason": s.reject_reason or "",
            "version": s.version or 1,
            "stale_at": s.stale_at.isoformat() if s.stale_at else None,
            "platform_share_pct": _dec_str(s.platform_share_pct) if s.platform_share_pct is not None else "0",
        }
    )
    return out


def _snapshot(s: SignalSource) -> dict:
    """审核留证快照（signal_reviews.snapshot）：关键字段当时的取值。"""
    return {
        "code": s.code,
        "name": s.name,
        "status": s.status,
        "review_status": s.review_status,
        "tenant_id": s.tenant_id,
        "owner_user_id": s.owner_user_id,
        "broker_id": s.broker_id,
        "master_account": s.master_account,
        "pamm_url": s.pamm_url,
        "risk_level": s.risk_level,
        "summary": s.summary,
        "version": s.version,
    }


def _brokers_map(db: Session, items: list[SignalSource]) -> dict[int, Broker]:
    ids = {s.broker_id for s in items if s.broker_id is not None}
    if not ids:
        return {}
    return {b.id: b for b in db.scalars(select(Broker).where(Broker.id.in_(ids))).all()}


def _rating_map(db: Session, ids: list[int]) -> dict[int, dict]:
    """评价汇总 `{signal_id: {"count": n, "avg": "4.50"}}`（跨租户聚合，不含任何身份）。"""
    if not ids:
        return {}
    rows = db.execute(
        select(SignalRating.signal_source_id, func.count(SignalRating.id), func.avg(SignalRating.score))
        .where(SignalRating.signal_source_id.in_(ids))
        .group_by(SignalRating.signal_source_id)
    ).all()
    return {sid: {"count": int(cnt), "avg": f"{float(avg or 0):.2f}"} for sid, cnt, avg in rows}


def _validate_signal_state(db: Session, data: dict) -> None:
    """上架（非草稿）前的基本要求：必须绑定存在的券商 + 合法的 PAMM 分享链接。"""
    status = data.get("status", "draft")
    broker_id = data.get("broker_id")
    pamm_url = (data.get("pamm_url") or "").strip()
    if broker_id is not None:
        if db.get(Broker, broker_id) is None:
            raise HTTPException(status_code=400, detail="所属券商不存在")
    if status != "draft":
        if broker_id is None:
            raise HTTPException(status_code=400, detail="上架前必须选择所属券商")
        if not pamm_url:
            raise HTTPException(status_code=400, detail="上架前必须填写 PAMM 分享链接")


def _check_unique_binding(db: Session, broker_id: int | None, master_account: str | None, exclude_id: int | None = None) -> None:
    """同一「券商 + master 账户」只能绑定一个信号源（否则业绩与分成归因会重复计算）。"""
    master = (master_account or "").strip()
    if broker_id is None or not master:
        return
    stmt = select(SignalSource).where(SignalSource.broker_id == broker_id, SignalSource.master_account == master)
    if exclude_id is not None:
        stmt = stmt.where(SignalSource.id != exclude_id)
    dup = db.scalars(stmt).first()
    if dup is not None:
        raise HTTPException(status_code=409, detail=f"该券商与 master 账户已绑定其他信号源（{dup.code}）")


def _check_share_pct(db: Session, owner_kind: str | None, pct: Decimal | None) -> None:
    """会员信号分成比例上限：`platform_settings['member_signal.max_share_pct']`（默认 50）。

    平台自营信号不受限；会员信号的 `platform_share_pct` 只由超管审批设定（§8 第 6 项），
    设定值超过上限 → 422（运营在 /platform/settings 调上限即可，无需发版）。
    """
    if pct is None or (owner_kind or "platform") != "member":
        return
    cap = get_setting(db, "member_signal.max_share_pct")
    if cap is not None and Decimal(str(pct)) > Decimal(str(cap)):
        raise HTTPException(status_code=422, detail=f"会员信号分成比例不得超过平台上限 {cap}%（当前 {pct}）")


# ============ 三端只读（已登录即可） ============


SORT_KEYS = ("default", "score", "return", "drawdown", "new", "running_days", "followers")


@router.get("/catalog/signals")
def catalog_signals(
    broker_id: int | None = None,
    risk_level: str | None = None,
    status: str | None = None,
    q: str | None = None,
    verification_level: str | None = None,
    ea_declared: str | None = None,
    min_running_days: int | None = Query(default=None, ge=0),
    max_drawdown: Decimal | None = Query(default=None, ge=0),
    sort: str = "default",
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    paged: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_admin_db),
):
    """信号源广场（分页/排序/筛选；默认行为向后兼容 = 返回完整列表）。

    - `paged=true` → 返回 `{items, total, page, size}`；不传 `paged` 仍返回列表（前端旧版兼容）。
    - `sort`：default（运营位 sort_order）| score（综合分，同榜单口径）| return | drawdown | new | running_days | followers
    - 信号源是平台级小数据集（几十条），筛选走 SQL、排序/分页在内存完成（综合分需按 Python 算）。
    """
    if sort not in SORT_KEYS:
        raise HTTPException(status_code=422, detail=f"sort 只能是 {'/'.join(SORT_KEYS)}")
    # 广场只列「已上架 + 可发现」：discoverable=false 为软隐藏（直链仍可用），不进广场/榜单
    stmt = select(SignalSource).where(SignalSource.status.in_(PUBLIC_STATUSES), SignalSource.discoverable.is_(True))
    if broker_id is not None:
        stmt = stmt.where(SignalSource.broker_id == broker_id)
    if risk_level in ("low", "medium", "high"):
        stmt = stmt.where(SignalSource.risk_level == risk_level)
    if status in PUBLIC_STATUSES:
        stmt = stmt.where(SignalSource.status == status)
    if verification_level in ("L0", "L1", "L2", "L3"):
        stmt = stmt.where(SignalSource.verification_level == verification_level)
    if ea_declared in ("ea", "manual", "mixed"):
        stmt = stmt.where(SignalSource.ea_declared == ea_declared)
    if min_running_days is not None:
        stmt = stmt.where(SignalSource.stat_running_days.is_not(None), SignalSource.stat_running_days >= min_running_days)
    if max_drawdown is not None:
        stmt = stmt.where(SignalSource.stat_max_drawdown.is_not(None), SignalSource.stat_max_drawdown <= max_drawdown)
    if q and q.strip():
        kw = f"%{q.strip()[:40]}%"
        stmt = stmt.where(
            or_(
                SignalSource.name.ilike(kw),
                SignalSource.code.ilike(kw),
                SignalSource.strategy_type.ilike(kw),
                SignalSource.summary.ilike(kw),
            )
        )
    stmt = stmt.order_by(SignalSource.sort_order, SignalSource.id)
    rows = list(db.scalars(stmt).all())

    if sort == "score":
        rows.sort(key=lambda s: (-compute_score(s)["score"], -(s.stat_return_total or 0), s.id))
    elif sort == "return":
        rows.sort(key=lambda s: (s.stat_return_total is None, -(s.stat_return_total or 0), s.id))
    elif sort == "drawdown":
        rows.sort(key=lambda s: (s.stat_max_drawdown is None, s.stat_max_drawdown or 0, s.id))
    elif sort == "new":
        rows.sort(key=lambda s: (-(s.created_at.timestamp() if s.created_at else 0), s.id))
    elif sort == "running_days":
        rows.sort(key=lambda s: (s.stat_running_days is None, -(s.stat_running_days or 0), s.id))
    elif sort == "followers":
        rows.sort(key=lambda s: (s.stat_followers is None, -(s.stat_followers or 0), s.id))

    total = len(rows)
    if paged:
        start = (page - 1) * size
        rows = rows[start : start + size]
    bmap = _brokers_map(db, rows)
    rmap = _rating_map(db, [s.id for s in rows])
    unlocked = stats_unlocked(db, _user)  # G3：未勾选风险揭示书 → 只给目录级信息
    items = []
    for s in rows:
        out = _signal_out(s, bmap.get(s.broker_id), unlocked=unlocked)
        out["rating"] = rmap.get(s.id, {"count": 0, "avg": "0.00"})
        items.append(out)
    if paged:
        return {"items": items, "total": total, "page": page, "size": size}
    return items


# 榜单/规则路由必须在 `/catalog/signals/{signal_id}` 之前声明（否则 "leaderboard" 会被当成 id）


@router.post("/catalog/signals/events")
def report_signal_events(
    body: SignalEventBatchIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db_with_tenant),
):
    """漏斗埋点批量上报（P2-1，前端 fire-and-forget）。

    - super_admin 的浏览不计入（保持漏斗口径只算真实租户用户）；
    - 同 (signal, event, session_hash, day) 唯一索引幂等去重，撞索引静默跳过；
    - 信号不存在 / 未上架 / 不可发现的项静默跳过（批量不因单条非法失败）；
    - append-only：RLS 对 forex_app 仅 SELECT+INSERT（迁移 §10）。
    """
    if user.role == "super_admin":
        return {"recorded": 0}
    session_hash = hashlib.sha256(body.session_id.encode("utf-8")).hexdigest()[:16]
    day = utcnow().date()
    recorded = 0
    for it in body.items:
        sig = db.get(SignalSource, it.signal_id)
        if sig is None or sig.status not in PUBLIC_STATUSES or not sig.discoverable:
            continue
        row = SignalEvent(
            tenant_id=user.tenant_id,
            signal_source_id=sig.id,
            user_id=user.id,
            event_type=it.event_type,
            session_hash=session_hash,
            day=day,
        )
        try:
            with db.begin_nested():
                db.add(row)
                db.flush()
            recorded += 1
        except IntegrityError:
            # savepoint 已回滚：该条为重复事件，跳过，外层事务不受影响
            continue
    db.commit()
    return {"recorded": recorded}


@router.get("/catalog/signals/rules")
def catalog_signal_rules(_user: User = Depends(get_current_user)):
    """公开规则页数据（门槛 / 权重 / 验证等级 / 免责声明），不含内部词库。"""
    return board_rules()


@router.get("/catalog/signals/leaderboard")
def catalog_signal_leaderboard(
    board: str = "score",
    limit: int = Query(default=20, ge=1, le=100),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_admin_db),
):
    """信号源榜单 v1（硬门槛过滤 + 五因子综合分；只列已上架且可发现、通过门槛的信号源）。

    - `board`：score（综合）| return（收益）| drawdown（回撤）| new（新秀 <180 天）| profit（为客户创造利润）
    - 门槛不达标不进榜（`eligibility` 原因不在榜单返回；超管可在 `/platform/signals` 看全部）
    """
    if board not in BOARDS:
        raise HTTPException(status_code=422, detail=f"board 只能是 {'/'.join(BOARDS)}")
    rows = db.scalars(
        select(SignalSource).where(SignalSource.status.in_(PUBLIC_STATUSES), SignalSource.discoverable.is_(True))
    ).all()

    scored: list[tuple[SignalSource, dict]] = []
    for s in rows:
        waive = board == "new" and (s.history_source or "none") == "imported_verified"
        if eligible(s, waive_periods_days=waive):
            continue
        if board == "new" and (s.stat_running_days or 0) >= NEW_SIGNAL_DAYS:
            continue
        scored.append((s, compute_score(s)))

    profit_map: dict[int, Decimal] = {}
    if board == "profit":
        # 只取平台级聚合（Σ customer_profit / Σ share_amount）；不下发任何租户明细
        for sh in db.scalars(select(SignalShare).where(SignalShare.signal_source_id.in_([s.id for s, _ in scored]))).all():
            profit_map[sh.signal_source_id] = profit_map.get(sh.signal_source_id, Decimal("0")) + Decimal(str(sh.customer_profit or 0))

    if board == "return":
        scored.sort(key=lambda x: (-(x[0].stat_return_total or 0), x[0].id))
    elif board == "drawdown":
        scored.sort(key=lambda x: (x[0].stat_max_drawdown if x[0].stat_max_drawdown is not None else Decimal("999"), x[0].id))
    elif board == "profit":
        scored.sort(key=lambda x: (-profit_map.get(x[0].id, Decimal("0")), -x[1]["score"], x[0].id))
    else:  # score / new
        scored.sort(key=lambda x: (-x[1]["score"], -(x[0].stat_return_total or 0), x[0].id))

    scored = scored[:limit]
    bmap = _brokers_map(db, [s for s, _ in scored])
    unlocked = stats_unlocked(db, _user)  # G3：未勾选揭示书 → 榜单只给榜单位次与目录级信息
    items = []
    for idx, (s, sc) in enumerate(scored, start=1):
        out = _signal_out(s, bmap.get(s.broker_id), unlocked=unlocked)
        out["rank"] = idx
        out["score"] = str(sc["score"]) if unlocked else None
        out["abnormal"] = sc["abnormal"] if unlocked else None
        out["factors"] = {k: str(v) for k, v in sc["factors"].items()} if unlocked else {}
        if board == "profit":
            out["profit_total"] = str(profit_map.get(s.id, Decimal("0"))) if unlocked else None
        items.append(out)
    return {"board": board, "board_label": BOARDS[board], "rules_version": "v1", "count": len(items), "items": items, "stats_locked": not unlocked}



@router.get("/catalog/signals/{signal_id}")
def catalog_signal_detail(
    signal_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_admin_db),
):
    s = db.get(SignalSource, signal_id)
    if s is None or s.status not in PUBLIC_STATUSES:
        raise HTTPException(status_code=404, detail="信号源不存在或未上架")
    broker = db.get(Broker, s.broker_id) if s.broker_id is not None else None
    out = _signal_out(s, broker, unlocked=stats_unlocked(db, _user))
    out["rating"] = _rating_map(db, [s.id]).get(s.id, {"count": 0, "avg": "0.00"})
    return out


# ============ 超管管理 ============


@router.get("/platform/signals")
def platform_signals(_admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    rows = db.scalars(select(SignalSource).order_by(SignalSource.sort_order, SignalSource.id)).all()
    bmap = _brokers_map(db, rows)
    return [_admin_out(s, bmap.get(s.broker_id)) for s in rows]


@router.post("/platform/signals")
def create_signal(body: SignalIn, admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    data = body.model_dump()
    if db.scalar(select(SignalSource.id).where(SignalSource.code == data["code"])) is not None:
        raise HTTPException(status_code=409, detail="信号源编号已存在")
    _validate_signal_state(db, data)
    _check_unique_binding(db, data.get("broker_id"), data.get("master_account"))
    row = SignalSource(**data)
    has_stat = any(data.get(f) is not None for f in STAT_FIELDS)
    row.stats_source = "manual" if has_stat else "none"
    row.stats_updated_at = datetime.now(timezone.utc) if has_stat else None
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:  # 并发同编号：唯一约束兜底
        db.rollback()
        raise HTTPException(status_code=409, detail="信号源编号已存在，或该券商与 master 账户已绑定其他信号源") from exc
    audit(db, None, admin.id, "signal.create", f"code={row.code} name={row.name} status={row.status}")
    db.commit()
    db.refresh(row)
    broker = db.get(Broker, row.broker_id) if row.broker_id is not None else None
    return _admin_out(row, broker)


@router.patch("/platform/signals/{signal_id}")
def update_signal(
    signal_id: int,
    body: SignalPatch,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    row = db.get(SignalSource, signal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="信号源不存在")
    data = body.model_dump(exclude_unset=True)
    if "code" in data and data["code"] != row.code:
        if db.scalar(
            select(SignalSource.id).where(SignalSource.code == data["code"], SignalSource.id != signal_id)
        ) is not None:
            raise HTTPException(status_code=409, detail="信号源编号已存在")
    # 用合并后的状态校验上架要求（例如单独 PATCH status=running 时也要有券商和 PAMM 链接）
    merged = {
        "status": data.get("status", row.status),
        "broker_id": data.get("broker_id", row.broker_id),
        "pamm_url": data.get("pamm_url", row.pamm_url),
    }
    _validate_signal_state(db, merged)
    _check_unique_binding(
        db, merged.get("broker_id"), data.get("master_account", row.master_account), exclude_id=signal_id
    )
    if "platform_share_pct" in data:
        _check_share_pct(db, row.owner_kind, data["platform_share_pct"])
    for k, v in data.items():
        setattr(row, k, v)
    if any(f in data for f in STAT_FIELDS):
        row.stats_source = "manual" if any(getattr(row, f) is not None for f in STAT_FIELDS) else "none"
        row.stats_updated_at = datetime.now(timezone.utc) if row.stats_source == "manual" else None
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="信号源编号已存在，或该券商与 master 账户已绑定其他信号源") from exc
    changed = ",".join(sorted(data.keys()))
    audit(db, None, admin.id, "signal.update", f"id={signal_id} code={row.code} status={row.status} fields={changed}")
    db.commit()
    db.refresh(row)
    broker = db.get(Broker, row.broker_id) if row.broker_id is not None else None
    return _admin_out(row, broker)


@router.delete("/platform/signals/{signal_id}")
def delete_signal(signal_id: int, admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    row = db.get(SignalSource, signal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="信号源不存在")
    # 分成台账引用信号源（FK）：有台账记录时禁止删除，保留审计痕迹（可改为下线）
    if db.scalar(select(SignalShare.id).where(SignalShare.signal_source_id == signal_id).limit(1)) is not None:
        raise HTTPException(status_code=409, detail="该信号源存在分成台账记录，不能删除（可改为下线）")
    code, name = row.code, row.name
    db.delete(row)
    audit(db, None, admin.id, "signal.delete", f"id={signal_id} code={code} name={name}")
    db.commit()
    return {"deleted": signal_id}


# ============ 会员上架审核（P1 状态机：submit → pending → approve/reject → pause/resume/offline） ============


@router.get("/platform/signal-applications")
def list_signal_applications(
    review_status: str = "pending",
    _admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """会员上架审核队列（默认待审核；可按 none/pending/approved/rejected 过滤；all 看全部会员信号）。"""
    stmt = select(SignalSource).where(SignalSource.owner_kind == "member")
    if review_status != "all":
        if review_status not in ("none", "pending", "approved", "rejected"):
            raise HTTPException(status_code=422, detail="review_status 只能是 none/pending/approved/rejected/all")
        stmt = stmt.where(SignalSource.review_status == review_status)
    stmt = stmt.order_by(SignalSource.submitted_at.desc().nullslast(), SignalSource.id.desc())
    rows = db.scalars(stmt).all()
    bmap = _brokers_map(db, rows)
    return [_admin_out(s, bmap.get(s.broker_id)) for s in rows]


@router.post("/platform/signals/{signal_id}/review")
def review_signal(
    signal_id: int,
    body: SignalReviewIn,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """超管审核：approve（通过并上架 running）/ reject（要求修改，必须写原因）。

    只有 review_status=pending 才能审；每次动作写 signal_reviews 快照 + 审计 signal.review.*。
    """
    row = db.get(SignalSource, signal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="信号源不存在")
    if (row.review_status or "none") != "pending":
        raise HTTPException(status_code=409, detail="该信号当前不在待审核状态")
    reason = (body.reason or "").strip()
    now = utcnow()
    if body.action == "approve":
        _validate_signal_state(db, {"status": "running", "broker_id": row.broker_id, "pamm_url": row.pamm_url})
        _check_unique_binding(db, row.broker_id, row.master_account, exclude_id=row.id)
        row.review_status = "approved"
        row.reject_reason = ""
        if row.status == "draft":
            row.status = "running"
        row.discoverable = True
        review_action, audit_action = "approve", "signal.review.approve"
    else:
        if not reason:
            raise HTTPException(status_code=400, detail="要求修改/驳回必须填写原因")
        row.review_status = "rejected"
        row.reject_reason = reason[:500]
        review_action, audit_action = "reject", "signal.review.reject"
    row.reviewed_at = now
    row.reviewed_by = admin.id
    row.version = (row.version or 1) + 1
    db.add(
        SignalReview(
            signal_source_id=row.id,
            tenant_id=row.tenant_id,
            action=review_action,
            actor_user_id=admin.id,
            reason=reason[:500],
            snapshot=_snapshot(row),
        )
    )
    audit(db, row.tenant_id, admin.id, audit_action, f"id={row.id} code={row.code} reason={reason[:80]}")
    db.commit()
    db.refresh(row)
    broker = db.get(Broker, row.broker_id) if row.broker_id is not None else None
    return _admin_out(row, broker)


@router.post("/platform/signals/{signal_id}/offline")
def force_offline_signal(signal_id: int, admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    """超管强制下架（不进广场；作者不能自行恢复，只能重新提交审核）。"""
    row = db.get(SignalSource, signal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="信号源不存在")
    row.status = "offline"
    row.discoverable = False
    row.version = (row.version or 1) + 1
    db.add(
        SignalReview(
            signal_source_id=row.id,
            tenant_id=row.tenant_id,
            action="offline",
            actor_user_id=admin.id,
            reason="超管强制下架",
            snapshot=_snapshot(row),
        )
    )
    audit(db, row.tenant_id, admin.id, "signal.review.offline", f"id={row.id} code={row.code}")
    db.commit()
    db.refresh(row)
    broker = db.get(Broker, row.broker_id) if row.broker_id is not None else None
    return _admin_out(row, broker)


@router.post("/platform/signals/{signal_id}/restore")
def restore_signal(signal_id: int, admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    """超管恢复上架（下架/暂停 → 运行中，并恢复广场可见）。"""
    row = db.get(SignalSource, signal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="信号源不存在")
    _validate_signal_state(db, {"status": "running", "broker_id": row.broker_id, "pamm_url": row.pamm_url})
    row.status = "running"
    row.discoverable = True
    row.version = (row.version or 1) + 1
    db.add(
        SignalReview(
            signal_source_id=row.id,
            tenant_id=row.tenant_id,
            action="restore",
            actor_user_id=admin.id,
            reason="超管恢复上架",
            snapshot=_snapshot(row),
        )
    )
    audit(db, row.tenant_id, admin.id, "signal.review.restore", f"id={row.id} code={row.code}")
    db.commit()
    db.refresh(row)
    broker = db.get(Broker, row.broker_id) if row.broker_id is not None else None
    return _admin_out(row, broker)


# ============ 业绩重算（步骤 3） ============


@router.post("/platform/signals/recompute-stats")
def recompute_all_signal_stats(admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    """按结算流水重算全部信号源业绩（无匹配流水的信号源跳过、不改动其现有业绩）。"""
    rows = db.scalars(select(SignalSource).order_by(SignalSource.sort_order, SignalSource.id)).all()
    results = []
    computed = 0
    for sig in rows:
        res = recompute_signal_stats(db, sig)
        if res.get("computed"):
            computed += 1
        results.append({"id": sig.id, "code": sig.code, "name": sig.name, **res})
    audit(db, None, admin.id, "signal.recompute_all", f"total={len(rows)} computed={computed}")
    db.commit()
    return {"total": len(rows), "computed": computed, "results": results}


@router.post("/platform/signals/{signal_id}/recompute-stats")
def recompute_one_signal_stats(
    signal_id: int, admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)
):
    """按结算流水重算单个信号源业绩；无匹配数据时返回 400 并保持原业绩不变。"""
    row = db.get(SignalSource, signal_id)
    if row is None:
        raise HTTPException(status_code=404, detail="信号源不存在")
    res = recompute_signal_stats(db, row)
    if not res.get("computed"):
        db.rollback()
        raise HTTPException(status_code=400, detail=res.get("reason") or "无法自动计算业绩")
    audit(db, None, admin.id, "signal.recompute", f"id={signal_id} code={row.code} periods={res['periods']}")
    db.commit()
    db.refresh(row)
    broker = db.get(Broker, row.broker_id) if row.broker_id is not None else None
    return _signal_out(row, broker)


# ============ 信号源分成（步骤 4：平台 20% 服务费中单列，平台账、线下结算） ============


@router.get("/platform/signal-shares")
def list_signal_shares(
    period: str | None = None,
    status: str | None = None,
    signal_id: int | None = None,
    _admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    stmt = select(SignalShare).order_by(SignalShare.period.desc(), SignalShare.id)
    if period:
        stmt = stmt.where(SignalShare.period == period)
    if status in ("accrued", "settled"):
        stmt = stmt.where(SignalShare.status == status)
    if signal_id is not None:
        stmt = stmt.where(SignalShare.signal_source_id == signal_id)
    return [share_out(r) for r in db.scalars(stmt).all()]


@router.post("/platform/signal-shares/generate")
def generate_signal_shares_api(
    body: PlatformSettlementIn,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """按周期生成/刷新信号源分成台账（幂等；已标记线下结算的行跳过不改）。"""
    out = generate_signal_shares(db, body.period)
    audit(db, None, admin.id, "signal_share.generate", f"period={body.period} rows={len(out)}")
    db.commit()
    return out


@router.patch("/platform/signal-shares/{share_id}")
def patch_signal_share(
    share_id: int,
    body: SignalSharePatch,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    """标记线下已结算 / 恢复未结算（不影响金额；金额调整请改信号源分成比例后重新生成未结算行）。"""
    row = db.get(SignalShare, share_id)
    if row is None:
        raise HTTPException(status_code=404, detail="分成记录不存在")
    if body.status == "settled":
        row.status = "settled"
        row.settled_at = utcnow()
        row.settled_note = (body.note or "").strip()[:200]
        action = "signal_share.settle"
    else:
        row.status = "accrued"
        row.settled_at = None
        row.settled_note = ""
        action = "signal_share.unsettle"
    audit(db, None, admin.id, action, f"id={share_id} signal={row.signal_code} period={row.period} amount={row.share_amount}")
    db.commit()
    db.refresh(row)
    return share_out(row)
