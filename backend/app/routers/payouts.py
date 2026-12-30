"""USDT 打款（模块 7）：三条提款通道，团队长自选。

- manual      手动导出：导出 CSV → 团队长在交易所/钱包自转 → 确认 tx_ref
- exchange    交易所提币 API：平台不碰私钥；API Key/Secret 加密存储、只写不读
- hot_wallet  热钱包本地签名：私钥只在团队长本机（wallet_signer），系统只下发未签名转账单

地址白名单、改址冷静期、首笔小额试付、同源识别对三条通道一视同仁。
"""
import re
from datetime import timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..config import settings
from ..locks import advisory_xact_lock
from ..deps import (
    audit,
    get_db_with_tenant,
    get_tenant_node,
    own_node_id,
    require_tenant_leader,
    require_tenant_member,
)
from ..models import (
    CommissionEntry,
    MemberNode,
    PayoutAddress,
    PayoutBatch,
    PayoutItem,
    PeriodStatement,
    RiskFlag,
    TenantExchangeConfig,
    User,
    utcnow,
)
from ..payouts.anomaly import check_batch_anomalies
from ..payouts.chains import EVM_CHAINS, EXCHANGE_NETWORKS
from ..payouts.crypto import SecretBoxError, decrypt_secret, encrypt_secret, mask
from ..payouts.exchange import BinanceProvider, ExchangeError
from ..schemas import BatchCreateIn, ExecuteIn, ExchangeConfigIn, PayoutAddressIn, PayoutReportIn

router = APIRouter(prefix="/payouts", tags=["payouts"])

TX_HASH_RE = re.compile(r"^(0x)?[0-9a-fA-F]{64}$")
TRC20_ADDR_RE = re.compile(r"^T[1-9A-HJ-NP-Za-km-z]{33}$")
EVM_ADDR_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")


def _validate_address(chain: str, address: str) -> None:
    if chain == "TRC20":
        ok = bool(TRC20_ADDR_RE.match(address))
    elif chain in EVM_CHAINS:
        ok = bool(EVM_ADDR_RE.match(address))
    else:
        ok = False
    if not ok:
        raise HTTPException(status_code=400, detail=f"收款地址格式与链 {chain} 不匹配")


def _norm_address(chain: str, address: str) -> str:
    return address.lower() if chain in EVM_CHAINS else address


def _get_or_create_address(db: Session, tenant_id: int, node_id: int) -> PayoutAddress:
    pa = db.scalar(
        select(PayoutAddress).where(
            PayoutAddress.tenant_id == tenant_id, PayoutAddress.member_node_id == node_id
        )
    )
    if pa is None:
        pa = PayoutAddress(tenant_id=tenant_id, member_node_id=node_id)
        db.add(pa)
        db.flush()
    return pa


def _promote_pending(pa: PayoutAddress) -> None:
    if pa.pending_address and pa.pending_effective_at and pa.pending_effective_at <= utcnow():
        pa.active_address = pa.pending_address
        pa.chain = pa.pending_chain or pa.chain
        pa.pending_address = None
        pa.pending_chain = None
        pa.pending_effective_at = None


def _address_out(pa: PayoutAddress) -> dict:
    return {
        "member_node_id": pa.member_node_id,
        "chain": pa.chain,
        "active_address": pa.active_address,
        "pending_address": pa.pending_address,
        "pending_effective_at": pa.pending_effective_at.isoformat() if pa.pending_effective_at else None,
    }


def _address_conflicts(db: Session, tenant_id: int, node_id: int, address: str, chain: str) -> list[PayoutAddress]:
    """同链同地址冲突节点（EVM 地址小写归一化，TRC20 精确比较；跨租户检测见 _detect_shared_address）。"""
    target = _norm_address(chain, address)
    rows = db.scalars(select(PayoutAddress).where(PayoutAddress.member_node_id != node_id)).all()
    out = []
    for p in rows:
        if p.active_address and p.chain == chain and _norm_address(chain, p.active_address) == target:
            out.append(p)
            continue
        if (
            p.pending_address
            and (p.pending_chain or p.chain) == chain
            and _norm_address(chain, p.pending_address) == target
        ):
            out.append(p)
    return out


def _detect_shared_address(tenant_id: int, node_id: int, address: str, chain: str) -> int:
    """跨租户同地址检测与标记，返回冲突数。

    必须看所有租户的 PayoutAddress 并给别的租户的节点写 suspect / RiskFlag；
    应用会话受 RLS 约束只能看到本租户，所以用独立的超管会话完成检测与标记。
    """
    from ..database import AdminSessionLocal

    adb = AdminSessionLocal()
    try:
        conflicts = _address_conflicts(adb, tenant_id, node_id, address, chain)
        if not conflicts:
            return 0
        self_node = adb.get(MemberNode, node_id)
        if self_node is not None:
            self_node.suspect = True
        for other in conflicts:
            other_node = adb.get(MemberNode, other.member_node_id)
            if other_node is not None:
                other_node.suspect = True
            adb.add(
                RiskFlag(
                    tenant_id=other.tenant_id,
                    kind="shared_address",
                    member_node_id=other.member_node_id,
                    detail=f"address={address} 与节点 {node_id} 重复",
                )
            )
        adb.add(
            RiskFlag(
                tenant_id=tenant_id,
                kind="shared_address",
                member_node_id=node_id,
                detail=f"address={address} 与其他节点重复",
            )
        )
        adb.commit()
        return len(conflicts)
    finally:
        adb.close()


def _get_batch(db: Session, tenant_id: int, batch_id: int) -> PayoutBatch:
    batch = db.get(PayoutBatch, batch_id)
    if batch is None or batch.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="批次不存在")
    return batch


def _get_exchange_config(db: Session, tenant_id: int) -> TenantExchangeConfig | None:
    return db.scalar(select(TenantExchangeConfig).where(TenantExchangeConfig.tenant_id == tenant_id))


def _finalize_paid_entries(db: Session, batch: PayoutBatch) -> None:
    """月结单全部付清后，对应佣金明细才标记 paid（首笔小额试付时保持 payable）。"""
    items = db.scalars(select(PayoutItem).where(PayoutItem.batch_id == batch.id)).all()
    for stmt_id in {it.statement_id for it in items}:
        stmt = db.get(PeriodStatement, stmt_id)
        if stmt is None:
            continue
        paid_sum = db.scalar(
            select(func.coalesce(func.sum(PayoutItem.amount), 0)).where(
                PayoutItem.statement_id == stmt.id, PayoutItem.status == "paid"
            )
        )
        if Decimal(str(paid_sum or 0)) < stmt.payable:
            continue
        q = select(CommissionEntry).where(
            CommissionEntry.tenant_id == batch.tenant_id,
            CommissionEntry.period == stmt.period,
            CommissionEntry.status == "payable",
            CommissionEntry.beneficiary_node_id == stmt.member_node_id,
        )
        for e in db.scalars(q).all():
            e.status = "paid"
            e.payout_batch_id = batch.id


def _mark_batch_executed(db: Session, batch: PayoutBatch, user: User, tx_ref: str | None) -> None:
    batch.status = "executed"
    batch.executed_by = user.id
    batch.executed_at = utcnow()
    batch.tx_ref = tx_ref
    db.flush()
    _finalize_paid_entries(db, batch)


def _maybe_finish_batch(db: Session, batch: PayoutBatch, user: User) -> None:
    """草稿批次里已没有待打款/失败明细时收口：有已打款明细 → executed，否则 → cancelled。

    热钱包逐笔上报、平台没收作废明细后都走这里：例如没收把最后一笔 pending 明细作废、
    剩下的全是已打款明细时，批次必须收口为 executed，否则会永远卡在 draft 挡住该周期新建批次。
    """
    if batch.status != "draft":
        return
    items = db.scalars(select(PayoutItem).where(PayoutItem.batch_id == batch.id)).all()
    if any(it.status in ("pending", "failed") for it in items):
        return
    if any(it.status == "paid" for it in items):
        _mark_batch_executed(db, batch, user, None)
    else:
        batch.status = "cancelled"


@router.get("/address/{node_id}")
def get_address(
    node_id: int,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    node = get_tenant_node(db, user.tenant_id, node_id)
    if user.role == "promoter" and node.id != own_node_id(db, user):
        raise HTTPException(status_code=403, detail="只能查看自己的收款地址")
    pa = _get_or_create_address(db, user.tenant_id, node.id)
    _promote_pending(pa)
    db.commit()
    return _address_out(pa)


@router.put("/address/{node_id}")
def set_address(
    node_id: int,
    body: PayoutAddressIn,
    user: User = Depends(require_tenant_member),
    db: Session = Depends(get_db_with_tenant),
):
    node = get_tenant_node(db, user.tenant_id, node_id)
    if user.role == "promoter" and node.id != own_node_id(db, user):
        raise HTTPException(status_code=403, detail="只能绑定自己的收款地址")
    address = body.address.strip()
    _validate_address(body.chain, address)
    pa = _get_or_create_address(db, user.tenant_id, node.id)
    _promote_pending(pa)
    same_active = (
        pa.active_address is not None
        and pa.chain == body.chain
        and _norm_address(body.chain, pa.active_address) == _norm_address(body.chain, address)
    )
    if same_active:
        if pa.pending_address is not None:
            pa.pending_address = None
            pa.pending_chain = None
            pa.pending_effective_at = None
            audit(
                db,
                user.tenant_id,
                user.id,
                "payout.address.cancel_pending",
                f"node={node.id} address={address}",
            )
        db.commit()
        return _address_out(pa)

    if _detect_shared_address(user.tenant_id, node.id, address, body.chain):
        node.suspect = True
        audit(db, user.tenant_id, user.id, "payout.address.conflict", f"node={node.id} address={address}")

    if pa.active_address is None:
        # 首次绑定：立即生效并锁白名单
        pa.active_address = address
        pa.chain = body.chain
        pa.pending_address = None
        pa.pending_chain = None
        pa.pending_effective_at = None
    else:
        # 修改地址：冷静期
        pa.pending_address = address
        pa.pending_chain = body.chain
        pa.pending_effective_at = utcnow() + timedelta(hours=settings.address_cooldown_hours)
    audit(db, user.tenant_id, user.id, "payout.address.set", f"node={node.id} address={address}")
    db.commit()
    return _address_out(pa)


@router.get("/exchange-config")
def get_exchange_config(
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    cfg = _get_exchange_config(db, user.tenant_id)
    if cfg is None:
        return {"configured": False}
    try:
        key_masked = mask(decrypt_secret(cfg.api_key_enc))
    except SecretBoxError:
        key_masked = "（无法解密，请重新配置）"
    return {
        "configured": True,
        "exchange": cfg.exchange,
        "network": cfg.network,
        "enabled": cfg.enabled,
        "api_key_masked": key_masked,
    }


@router.put("/exchange-config")
def put_exchange_config(
    body: ExchangeConfigIn,
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    try:
        key_enc = encrypt_secret(body.api_key.strip())
        secret_enc = encrypt_secret(body.api_secret.strip())
    except SecretBoxError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    cfg = _get_exchange_config(db, user.tenant_id)
    if cfg is None:
        cfg = TenantExchangeConfig(tenant_id=user.tenant_id)
        db.add(cfg)
    cfg.exchange = body.exchange
    cfg.api_key_enc = key_enc
    cfg.api_secret_enc = secret_enc
    cfg.network = body.network
    cfg.enabled = body.enabled
    cfg.updated_by = user.id
    audit(db, user.tenant_id, user.id, "payout.exchange_config.set", f"exchange={body.exchange} network={body.network}")
    db.commit()
    return {
        "configured": True,
        "exchange": cfg.exchange,
        "network": cfg.network,
        "enabled": cfg.enabled,
        "api_key_masked": mask(body.api_key.strip()),
    }


@router.post("/batches")
def create_batch(
    body: BatchCreateIn,
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    if body.channel == "exchange":
        cfg = _get_exchange_config(db, user.tenant_id)
        if cfg is None or not cfg.enabled:
            raise HTTPException(status_code=400, detail="请先在「交易所提币」里配置 API 凭证")

    advisory_xact_lock(db, "payout_batch", user.tenant_id, body.period)
    open_batch = db.scalar(
        select(PayoutBatch).where(
            PayoutBatch.tenant_id == user.tenant_id,
            PayoutBatch.period == body.period,
            PayoutBatch.status == "draft",
        )
    )
    if open_batch is not None:
        raise HTTPException(
            status_code=400,
            detail=f"该周期存在未结束的草稿批次 {open_batch.id}，请先执行或取消后再生成新批次",
        )

    stmts = db.scalars(
        select(PeriodStatement).where(
            PeriodStatement.tenant_id == user.tenant_id,
            PeriodStatement.period == body.period,
            PeriodStatement.payable > 0,
        )
    ).all()
    batch = PayoutBatch(
        tenant_id=user.tenant_id,
        period=body.period,
        broker=body.broker,
        channel=body.channel,
        status="draft",
        created_by=user.id,
    )
    db.add(batch)
    db.flush()

    items: list[PayoutItem] = []
    skipped: list[dict] = []
    total = Decimal("0")
    for st in stmts:
        used = db.scalar(
            select(func.coalesce(func.sum(PayoutItem.amount), 0)).where(
                PayoutItem.statement_id == st.id,
                PayoutItem.status != "cancelled",
            )
        )
        available = st.payable - Decimal(str(used or 0))
        if available <= 0:
            continue
        pa = _get_or_create_address(db, user.tenant_id, st.member_node_id)
        _promote_pending(pa)
        if not pa.active_address:
            skipped.append({"member_node_id": st.member_node_id, "reason": "未绑定有效收款地址"})
            continue
        paid_before = db.scalar(
            select(func.count())
            .select_from(PayoutItem)
            .where(
                PayoutItem.tenant_id == user.tenant_id,
                PayoutItem.member_node_id == st.member_node_id,
                PayoutItem.status == "paid",
            )
        )
        is_first = not paid_before
        amount = available
        if is_first:
            amount = min(amount, settings.first_payout_cap)
        if amount <= 0:
            continue
        item = PayoutItem(
            batch_id=batch.id,
            tenant_id=user.tenant_id,
            statement_id=st.id,
            member_node_id=st.member_node_id,
            chain=pa.chain or "TRC20",
            address=pa.active_address,
            amount=amount,
            is_first_payout=is_first,
        )
        db.add(item)
        items.append(item)
        total += amount

    if not items:
        db.rollback()
        raise HTTPException(status_code=400, detail={"message": "没有可打款项目", "skipped": skipped})

    if body.channel == "hot_wallet":
        bad = sorted({it.chain for it in items if it.chain not in EVM_CHAINS})
        if bad:
            db.rollback()
            raise HTTPException(
                status_code=400,
                detail=f"热钱包通道目前只支持 ERC20/BEP20，本批含 {', '.join(bad)} 地址；请改用交易所通道或手动导出",
            )

    batch.total_amount = total
    # 打款异常模式报警（打款集中 / 地址复用 / 金额突增）：命中写 RiskFlag（不置 suspect）
    anomalies = check_batch_anomalies(
        db,
        user.tenant_id,
        batch.id,
        [{"member_node_id": it.member_node_id, "address": it.address, "amount": it.amount} for it in items],
    )
    audit(
        db,
        user.tenant_id,
        user.id,
        "payout.batch.create",
        f"batch={batch.id} period={body.period} channel={body.channel} items={len(items)} total={total} anomalies={len(anomalies)}",
    )
    db.commit()
    db.refresh(batch)
    return {
        "id": batch.id,
        "period": batch.period,
        "broker": batch.broker,
        "channel": batch.channel,
        "status": batch.status,
        "total_amount": str(batch.total_amount),
        "items": len(items),
        "skipped": skipped,
        "anomalies": anomalies,
    }


@router.get("/batches")
def list_batches(
    period: str | None = None,
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    q = select(PayoutBatch).where(PayoutBatch.tenant_id == user.tenant_id).order_by(PayoutBatch.id.desc())
    if period:
        q = q.where(PayoutBatch.period == period)
    return [
        {
            "id": b.id,
            "period": b.period,
            "broker": b.broker,
            "channel": b.channel,
            "status": b.status,
            "total_amount": str(b.total_amount),
            "created_at": b.created_at.isoformat() if b.created_at else None,
            "executed_at": b.executed_at.isoformat() if b.executed_at else None,
            "tx_ref": b.tx_ref,
        }
        for b in db.scalars(q).all()
    ]


@router.get("/batches/{batch_id}")
def get_batch(
    batch_id: int,
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    batch = _get_batch(db, user.tenant_id, batch_id)
    items = db.scalars(select(PayoutItem).where(PayoutItem.batch_id == batch.id)).all()
    return {
        "id": batch.id,
        "period": batch.period,
        "broker": batch.broker,
        "channel": batch.channel,
        "status": batch.status,
        "total_amount": str(batch.total_amount),
        "tx_ref": batch.tx_ref,
        "items": [
            {
                "id": it.id,
                "member_node_id": it.member_node_id,
                "statement_id": it.statement_id,
                "chain": it.chain,
                "address": it.address,
                "amount": str(it.amount),
                "status": it.status,
                "is_first_payout": it.is_first_payout,
                "tx_hash": it.tx_hash,
                "external_id": it.external_id,
                "error": it.error,
            }
            for it in items
        ],
    }


@router.get("/batches/{batch_id}/export.csv")
def export_batch_csv(
    batch_id: int,
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    """手动导出通道：把待打款明细导成 CSV，团队长照着在交易所/钱包自转。"""
    batch = _get_batch(db, user.tenant_id, batch_id)
    items = db.scalars(
        select(PayoutItem).where(
            PayoutItem.batch_id == batch.id, PayoutItem.status.in_(["pending", "failed"])
        )
    ).all()
    lines = ["item_id,member_node_id,chain,address,amount_usdt"]
    for it in items:
        lines.append(f"{it.id},{it.member_node_id},{it.chain},{it.address},{it.amount}")
    return Response(
        content="\n".join(lines) + "\n",
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="payout-batch-{batch.id}.csv"'},
    )


@router.get("/batches/{batch_id}/intents")
def batch_intents(
    batch_id: int,
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    """热钱包通道：下发未签名转账单（私钥永远不经过服务器）。"""
    batch = _get_batch(db, user.tenant_id, batch_id)
    if batch.channel != "hot_wallet":
        raise HTTPException(status_code=400, detail="只有热钱包批次才有未签名转账单")
    items = db.scalars(
        select(PayoutItem).where(
            PayoutItem.batch_id == batch.id, PayoutItem.status.in_(["pending", "failed"])
        )
    ).all()
    out = []
    for it in items:
        chain = EVM_CHAINS.get(it.chain)
        if chain is None:
            raise HTTPException(status_code=400, detail=f"明细 {it.id} 的链 {it.chain} 不支持本地签名（仅 ERC20/BEP20）")
        units = int(Decimal(it.amount) * (10 ** chain["decimals"]))
        out.append(
            {
                "item_id": it.id,
                "chain": it.chain,
                "chain_id": chain["chain_id"],
                "token": chain["usdt"],
                "decimals": chain["decimals"],
                "to": it.address,
                "amount": str(it.amount),
                "amount_units": str(units),
            }
        )
    return {"batch_id": batch.id, "period": batch.period, "channel": batch.channel, "items": out}


@router.post("/batches/{batch_id}/report")
def report_item(
    batch_id: int,
    body: PayoutReportIn,
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    """热钱包通道：本地签名器广播成功后，逐笔上报交易哈希。"""
    # 与 cancel_batch 同一把批次级事务锁：避免「取消先抢到、上报随后把批次改回 executed」的反向竞态
    advisory_xact_lock(db, "payout_batch_item", user.tenant_id, batch_id)
    batch = _get_batch(db, user.tenant_id, batch_id)
    if batch.channel != "hot_wallet":
        raise HTTPException(status_code=400, detail="只有热钱包批次支持逐笔上报")
    if not TX_HASH_RE.match(body.tx_hash):
        raise HTTPException(status_code=400, detail="交易哈希格式不正确（需 64 位十六进制，可带 0x）")
    it = db.get(PayoutItem, body.item_id)
    if it is None or it.batch_id != batch.id:
        raise HTTPException(status_code=404, detail="明细不存在")
    if it.status == "paid":
        return {"item_id": it.id, "status": it.status, "batch_status": batch.status, "duplicate": True}
    if batch.status != "draft":
        raise HTTPException(status_code=400, detail="批次已结束")
    if it.status not in ("pending", "failed"):
        raise HTTPException(status_code=400, detail="该明细不可上报")
    it.status = "paid"
    it.tx_hash = body.tx_hash
    it.error = None
    db.flush()
    _maybe_finish_batch(db, batch, user)
    audit(db, user.tenant_id, user.id, "payout.item.report", f"batch={batch.id} item={it.id} tx={body.tx_hash}")
    db.commit()
    return {"item_id": it.id, "status": it.status, "batch_status": batch.status}


@router.post("/batches/{batch_id}/execute")
def execute_batch(
    batch_id: int,
    body: ExecuteIn,
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    batch = _get_batch(db, user.tenant_id, batch_id)
    if batch.status != "draft":
        raise HTTPException(status_code=400, detail="只有草稿批次可以执行")
    items = db.scalars(select(PayoutItem).where(PayoutItem.batch_id == batch.id)).all()
    if not items:
        raise HTTPException(status_code=400, detail="批次为空")

    if batch.channel == "hot_wallet":
        raise HTTPException(
            status_code=400,
            detail="热钱包批次不走 execute：请用本地签名器 wallet_signer（取 intents → 本机签名广播 → 逐笔 report）",
        )

    pending = [it for it in items if it.status in ("pending", "failed")]
    for it in pending:
        st = db.get(PeriodStatement, it.statement_id)
        if st is None:
            continue
        forfeited = db.scalar(
            select(CommissionEntry.id)
            .where(
                CommissionEntry.tenant_id == batch.tenant_id,
                CommissionEntry.period == st.period,
                CommissionEntry.beneficiary_node_id == st.member_node_id,
                CommissionEntry.status == "forfeited",
            )
            .limit(1)
        )
        if forfeited is not None:
            raise HTTPException(status_code=400, detail="该周期佣金已被平台没收，不能执行打款")

    if batch.channel == "manual" and not pending:
        raise HTTPException(status_code=400, detail="没有待打款项目")

    cfg = None
    provider = None
    if batch.channel == "exchange":
        cfg = _get_exchange_config(db, user.tenant_id)
        if cfg is None or not cfg.enabled:
            raise HTTPException(status_code=400, detail="未配置交易所 API 凭证")
        try:
            provider = BinanceProvider(
                api_key=decrypt_secret(cfg.api_key_enc),
                api_secret=decrypt_secret(cfg.api_secret_enc),
                base_url=settings.exchange_base_url,
                timeout=settings.exchange_timeout,
            )
        except SecretBoxError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # 条件更新抢占草稿批次：并发的第二次执行会阻塞后得到 rowcount=0 被拒
    claimed = db.execute(
        update(PayoutBatch)
        .where(PayoutBatch.id == batch.id, PayoutBatch.status == "draft")
        .values(status="executing")
        .execution_options(synchronize_session=False)
    ).rowcount
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=400, detail="批次正在执行或已结束")
    db.refresh(batch)

    if batch.channel == "manual":
        for it in pending:
            it.status = "paid"
            it.tx_hash = body.tx_ref
            it.error = None
        _mark_batch_executed(db, batch, user, body.tx_ref)
        audit(db, user.tenant_id, user.id, "payout.batch.execute", f"batch={batch.id} channel=manual tx_ref={body.tx_ref}")
        db.commit()
        return {"id": batch.id, "status": batch.status, "total_amount": str(batch.total_amount), "tx_ref": batch.tx_ref}

    # exchange：逐笔调用交易所提币 API；失败的标 failed，可再次 execute 重试
    results = []
    for it in items:
        if it.status not in ("pending", "failed"):
            continue
        network = EXCHANGE_NETWORKS.get(it.chain, cfg.network)
        try:
            order = provider.submit_withdrawal(
                coin="USDT",
                network=network,
                address=it.address,
                amount=it.amount,
                client_order_id=f"fx-{batch.id}-{it.id}",
            )
        except ExchangeError as exc:
            it.status = "failed"
            it.error = str(exc)[:250]
            results.append({"item_id": it.id, "ok": False, "error": str(exc)[:200]})
            continue
        order_id = str(order.get("id", ""))
        it.status = "paid"
        it.external_id = order_id
        it.tx_hash = order_id or None
        it.error = None
        results.append({"item_id": it.id, "ok": True, "order_id": order_id})

    db.flush()
    all_settled = all(x.status in ("paid", "cancelled") for x in items)
    if all_settled:
        _mark_batch_executed(db, batch, user, body.tx_ref)
    else:
        batch.status = "draft"
        db.flush()
    audit(db, user.tenant_id, user.id, "payout.batch.execute", f"batch={batch.id} channel=exchange results={len(results)}")
    db.commit()
    return {
        "id": batch.id,
        "status": batch.status,
        "total_amount": str(batch.total_amount),
        "results": results,
    }


@router.post("/batches/{batch_id}/cancel")
def cancel_batch(
    batch_id: int,
    user: User = Depends(require_tenant_leader),
    db: Session = Depends(get_db_with_tenant),
):
    # 与 report_item 同一把批次级事务锁（先取锁再读，保证读到的是最新已提交状态）
    advisory_xact_lock(db, "payout_batch_item", user.tenant_id, batch_id)
    batch = _get_batch(db, user.tenant_id, batch_id)
    if batch.status != "draft":
        raise HTTPException(status_code=400, detail="只有草稿批次可以取消")
    items = db.scalars(select(PayoutItem).where(PayoutItem.batch_id == batch.id)).all()
    if any(it.status == "paid" for it in items):
        raise HTTPException(
            status_code=400,
            detail="批次中已有成功打款的明细，不能取消（已付金额不会被释放，请继续完成剩余明细）",
        )
    # 条件更新抢占草稿批次：并发 execute/report 已把批次推进时，第二次取消得到 rowcount=0 被拒，
    # 避免用无条件 UPDATE 把已执行的批次/明细改回 cancelled（丢失更新）
    claimed = db.execute(
        update(PayoutBatch)
        .where(PayoutBatch.id == batch.id, PayoutBatch.status == "draft")
        .values(status="cancelled")
        .execution_options(synchronize_session=False)
    ).rowcount
    if not claimed:
        db.rollback()
        raise HTTPException(status_code=400, detail="批次正在执行或已结束，不能取消")
    for it in items:
        if it.status in ("pending", "failed"):
            it.status = "cancelled"
    audit(db, user.tenant_id, user.id, "payout.batch.cancel", f"batch={batch.id}")
    db.commit()
    return {"id": batch.id, "status": "cancelled"}
