"""打款异常模式报警（方案文档 §5.1 风控兜底）。

三类信号（纯函数，便于单测）：
- payout_address_reuse   同一批次内同一收款地址出现 ≥2 次（多个节点共用一个地址）
- payout_concentration   单笔金额 ≥ 批次总额 × concentration_ratio（默认 50%）且批次 ≥ 2 笔
- payout_amount_spike    单笔金额 > 该成员历史已打款单笔最大值 × spike_multiple（默认 3 倍）

异常写入 RiskFlag（kind=payout_*），**不标记 suspect**：异常报警≠同源作弊，
不能影响活跃直推/门控计算（suspect 的语义见风控同源识别）。
"""
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import PayoutBatch, PayoutItem, RiskFlag

ANOMALY_KINDS = ("payout_address_reuse", "payout_concentration", "payout_amount_spike")

Q = Decimal("0.000001")


def _q(x: Decimal) -> Decimal:
    return Decimal(x).quantize(Q, rounding=ROUND_HALF_UP)


def detect_batch_anomalies(
    items: list[dict],
    history_max: dict[int, Decimal] | None = None,
    *,
    concentration_ratio: Decimal | None = None,
    spike_multiple: Decimal | None = None,
) -> list[dict]:
    """分析一个批次的打款明细，返回异常列表。

    items: [{"member_node_id": int, "address": str, "amount": Decimal}]
    history_max: 该成员历史已打款单笔最大值（不含本批）
    """
    ratio = Decimal(str(settings.payout_concentration_ratio if concentration_ratio is None else concentration_ratio))
    mult = Decimal(str(settings.payout_spike_multiple if spike_multiple is None else spike_multiple))
    out: list[dict] = []
    if not items:
        return out
    total = sum((Decimal(str(it["amount"])) for it in items), Decimal("0"))

    # 1) 地址复用：同一批次里同一地址出现多次
    by_addr: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        addr = str(it.get("address") or "").strip().lower()
        if addr:
            by_addr[addr].append(it)
    for addr, group in by_addr.items():
        if len(group) >= 2:
            nodes = [g["member_node_id"] for g in group]
            for g in group:
                out.append(
                    {
                        "kind": "payout_address_reuse",
                        "member_node_id": g["member_node_id"],
                        "detail": f"同一批次地址 {addr} 出现 {len(group)} 次（节点 {nodes}）",
                    }
                )

    # 2) 打款集中：≥2 笔时单笔占比超阈值
    if len(items) >= 2 and total > 0:
        for it in items:
            amt = Decimal(str(it["amount"]))
            share = amt / total
            if share > ratio:
                out.append(
                    {
                        "kind": "payout_concentration",
                        "member_node_id": it["member_node_id"],
                        "detail": f"单笔 {_q(amt)} 占批次总额 {_q(total)} 的 {_q(share * 100)}%（阈值 {_q(ratio * 100)}%）",
                    }
                )

    # 3) 金额突增：超过该成员历史最大单笔的 multiple 倍
    if history_max:
        for it in items:
            prev = history_max.get(it["member_node_id"])
            amt = Decimal(str(it["amount"]))
            if prev is not None and Decimal(str(prev)) > 0 and amt > Decimal(str(prev)) * mult:
                out.append(
                    {
                        "kind": "payout_amount_spike",
                        "member_node_id": it["member_node_id"],
                        "detail": f"单笔 {_q(amt)} 超过该成员历史最大单笔 {_q(Decimal(str(prev)))} 的 {mult} 倍",
                    }
                )
    return out


def history_max_paid(db: Session, tenant_id: int, *, exclude_batch_id: int | None = None) -> dict[int, Decimal]:
    """该租户各成员历史已打款（paid）单笔最大值。"""
    q = select(PayoutItem.member_node_id, func.max(PayoutItem.amount)).where(
        PayoutItem.tenant_id == tenant_id, PayoutItem.status == "paid"
    )
    if exclude_batch_id is not None:
        q = q.where(PayoutItem.batch_id != exclude_batch_id)
    rows = db.execute(q.group_by(PayoutItem.member_node_id)).all()
    return {nid: amt for nid, amt in rows if amt is not None}


def flag_payout_anomalies(db: Session, tenant_id: int, batch_id: int, anomalies: list[dict]) -> int:
    """把异常写成 RiskFlag（幂等：同租户同节点同类型已有 open 旗标则跳过；不置 suspect）。"""
    created = 0
    for a in anomalies:
        exists = db.scalar(
            select(RiskFlag.id).where(
                RiskFlag.tenant_id == tenant_id,
                RiskFlag.member_node_id == a["member_node_id"],
                RiskFlag.kind == a["kind"],
                RiskFlag.status == "open",
            )
        )
        if exists is not None:
            continue
        db.add(
            RiskFlag(
                tenant_id=tenant_id,
                kind=a["kind"],
                member_node_id=a["member_node_id"],
                detail=f"batch={batch_id} {a['detail']}",
            )
        )
        created += 1
    return created


def check_batch_anomalies(db: Session, tenant_id: int, batch_id: int, items: list[dict]) -> list[dict]:
    """建批次时调用：检测 + 写旗标，返回异常列表（放进响应让团队长看到）。"""
    anomalies = detect_batch_anomalies(items, history_max_paid(db, tenant_id))
    if anomalies:
        flag_payout_anomalies(db, tenant_id, batch_id, anomalies)
    return anomalies


def scan_payout_anomalies(db: Session) -> int:
    """平台风控扫描：扫全部租户的历史批次（供 /platform/risk/scan 调用）。返回新建旗标数。"""
    created = 0
    batches = db.scalars(select(PayoutBatch).order_by(PayoutBatch.id)).all()
    for b in batches:
        items = db.scalars(select(PayoutItem).where(PayoutItem.batch_id == b.id)).all()
        if not items:
            continue
        payload = [
            {"member_node_id": it.member_node_id, "address": it.address, "amount": it.amount} for it in items
        ]
        history = history_max_paid(db, b.tenant_id, exclude_batch_id=b.id)
        anomalies = detect_batch_anomalies(payload, history)
        if anomalies:
            created += flag_payout_anomalies(db, b.tenant_id, b.id, anomalies)
    return created
