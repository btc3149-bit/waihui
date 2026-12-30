"""计酬规则引擎（模块 5）：级差 + 门控 + 匹配 + 回冲，全部参数化。

规则来源：方案文档 v2 第三章（封版）。
- 级差：占业绩费百分比，L1..L10 = 18/15/12/10/9/8/6/5/4/3%（合计 90%）
- 门控：受益节点当月活跃直推数达到该代门槛才能拿该代（1 人 2 代 / 2 人 4 代 / 3 人 6 代 / 4 人 8 代 / 5 人 10 代）
- 匹配：10% × 直推个人实收级差收入总和（不含匹配奖，防递归）
- 封顶：总拨出 <= payout_cap（默认 99%）× 业绩费池；残差归租户
- 活跃直推：名下 investor 账户当月有结算流水（与盈利脱钩），且未被同源识别标记
- 回冲：负调整净额结转，冲抵未来佣金，余额不为负，不追讨现金
"""
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..deps import audit
from ..locks import advisory_xact_lock
from ..models import (
    CarryForward,
    CommissionEntry,
    MemberNode,
    PayoutBatch,
    PayoutItem,
    PeriodStatement,
    PeriodSummary,
    RuleConfig,
    Settlement,
    SettlementAdjustment,
    SettlementItem,
    TierHistory,
)
from .params import effective_config

Q = Decimal("0.000001")
ZERO = Decimal("0")


def q(x: Decimal) -> Decimal:
    return Decimal(x).quantize(Q, rounding=ROUND_HALF_UP)


def load_effective_config(db: Session, tenant_id: int) -> dict:
    template = db.scalar(select(RuleConfig).where(RuleConfig.tenant_id.is_(None)))
    override = db.scalar(select(RuleConfig).where(RuleConfig.tenant_id == tenant_id))
    return effective_config(
        template.config if template else None,
        override.config if override else None,
    )


def ancestor_chain(nodes: dict[int, MemberNode], node_id: int, max_depth: int = 10) -> list[tuple[int, int]]:
    """返回 [(祖先节点, 代数)]，代数从 1 开始（L1 = 直接上线）。"""
    chain: list[tuple[int, int]] = []
    cur = nodes.get(node_id)
    while cur is not None and cur.parent_id is not None and len(chain) < max_depth:
        cur = nodes.get(cur.parent_id)
        if cur is None:
            break
        chain.append((cur.id, len(chain) + 1))
    return chain


def evaluate_tiers(
    db: Session, tenant_id: int, nodes: dict[int, MemberNode], cfg: dict, period: str | None = None
) -> None:
    """评估晋级：按团队累计业绩费（历史全部周期）判断各节点是否达到 Silver/Gold 门槛。

    团队累计业绩 = 该节点自身 + 全部下级节点产生的 performance_fee 合计。
    每次计算全量重算（幂等，不会因重算某周期而重复累计）。
    tier 发生变化时写 TierHistory（同节点同周期同结果已存在则不重复记）。
    """
    if not cfg.get("tier_enabled", False):
        return
    tier_rules = cfg.get("tier_rules", {})
    if not tier_rules:
        return

    # 全历史结算明细（只取有业绩费的）
    history = db.execute(
        select(SettlementItem.member_node_id, SettlementItem.performance_fee).where(
            SettlementItem.tenant_id == tenant_id,
            SettlementItem.performance_fee > 0,
        )
    ).all()
    team_fee: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for source_node_id, fee in history:
        team_fee[source_node_id] += fee
        for anc_id, _gen in ancestor_chain(nodes, source_node_id, max_depth=50):
            team_fee[anc_id] += fee

    sorted_tiers = sorted(
        ((name, rule) for name, rule in tier_rules.items()),
        key=lambda x: Decimal(str(x[1].get("threshold", "0"))),
        reverse=True,
    )
    for node in nodes.values():
        total = q(team_fee.get(node.id, ZERO))
        node.tier_qualified_amount = total
        new_tier = "Regular"
        for name, rule in sorted_tiers:
            if total >= Decimal(str(rule.get("threshold", "0"))):
                new_tier = name
                break
        if new_tier != node.tier:
            if period is not None:
                dup = db.scalar(
                    select(TierHistory.id).where(
                        TierHistory.tenant_id == tenant_id,
                        TierHistory.member_node_id == node.id,
                        TierHistory.period == period,
                        TierHistory.to_tier == new_tier,
                    )
                )
                if dup is None:
                    db.add(
                        TierHistory(
                            tenant_id=tenant_id,
                            member_node_id=node.id,
                            period=period,
                            from_tier=node.tier,
                            to_tier=new_tier,
                            qualified_amount=total,
                        )
                    )
            node.tier = new_tier


def compute_grade(
    fee: Decimal,
    ancestors: list[tuple[int, int]],
    active_directs: dict[int, int],
    cfg: dict,
) -> list[dict]:
    """单笔业绩费沿链分配级差；门控未达标的代数跳过（沉没归租户）。"""
    out: list[dict] = []
    if fee <= 0:
        return out
    gate_enabled = bool(cfg.get("active_gate_enabled", True))
    rates = cfg.get("grade_rates", {})
    gates = cfg.get("grade_gates", {})
    for node_id, gen in ancestors:
        if gate_enabled:
            need = int(gates.get(str(gen), 999))
            if int(active_directs.get(node_id, 0)) < need:
                continue
        rate = Decimal(str(rates.get(str(gen), "0")))
        if rate <= 0:
            continue
        out.append({"node_id": node_id, "generation": gen, "rate": rate, "amount": q(fee * rate)})
    return out


def compute_grade_with_tier(
    fee: Decimal,
    ancestors: list[tuple[int, int]],
    active_directs: dict[int, int],
    cfg: dict,
    nodes: dict[int, MemberNode],
    tier_extra_rates: dict,
    tier_extra_gates: dict,
    tier_rules: dict,
) -> list[dict]:
    """级差分配，考虑 tier 解锁的额外代数和费率加成。"""
    if fee <= 0:
        return []
    if not cfg.get("tier_enabled", False):
        return compute_grade(fee, ancestors, active_directs, cfg)

    out: list[dict] = []
    gate_enabled = bool(cfg.get("active_gate_enabled", True))
    base_rates = cfg.get("grade_rates", {})
    base_gates = cfg.get("grade_gates", {})

    for node_id, gen in ancestors:
        node = nodes.get(node_id)
        if node is None:
            continue
        tier = node.tier
        # 判断该 tier 是否解锁了当前代数
        max_gen = 10  # 默认只到 L10
        rate_bonus = Decimal("0")
        if tier in tier_rules:
            rule = tier_rules[tier]
            max_gen = 10 + int(rule.get("extra_generations", 0))
            rate_bonus = Decimal(str(rule.get("rate_bonus", "0")))

        if gen > max_gen:
            continue

        # 费率：前 10 代用 base_rates，超过 10 代用 tier_extra_rates
        if str(gen) in base_rates:
            rate = Decimal(str(base_rates[str(gen)]))
        elif str(gen) in tier_extra_rates:
            rate = Decimal(str(tier_extra_rates[str(gen)]))
        else:
            continue

        rate = rate + rate_bonus
        if rate <= 0:
            continue

        # 门控
        if gate_enabled:
            if str(gen) in base_gates:
                need = int(base_gates[str(gen)])
            elif str(gen) in tier_extra_gates:
                need = int(tier_extra_gates[str(gen)])
            else:
                need = 999
            if int(active_directs.get(node_id, 0)) < need:
                continue

        out.append({"node_id": node_id, "generation": gen, "rate": rate, "amount": q(fee * rate)})
    return out


def compute_matching(
    grade_by_node: dict[int, Decimal],
    direct_children: dict[int, list[MemberNode]],
    cfg: dict,
) -> list[dict]:
    """匹配奖 = matching_rate × 直推个人实收级差收入总和（不含匹配奖）。"""
    out: list[dict] = []
    if not cfg.get("matching_enabled", True):
        return out
    mr = Decimal(str(cfg.get("matching_rate", "0")))
    if mr <= 0:
        return out
    for node_id, children in direct_children.items():
        base = sum(
            (grade_by_node.get(c.id, ZERO) for c in children if c.status == "active" and not c.suspect),
            ZERO,
        )
        if base > 0:
            out.append({"node_id": node_id, "base": q(base), "rate": mr, "amount": q(base * mr)})
    return out


def apply_cap(
    grade_entries: list[dict],
    matching_entries: list[dict],
    pool_total: Decimal,
    cfg: dict,
) -> tuple[list[dict], list[dict], bool]:
    """总拨出封顶保护：总拨出 > payout_cap × 池子 时按比例缩放。"""
    cap = Decimal(str(cfg.get("payout_cap", "0.99"))) * pool_total
    total = sum((e["amount"] for e in grade_entries), ZERO) + sum((e["amount"] for e in matching_entries), ZERO)
    if total <= cap or total <= 0:
        return grade_entries, matching_entries, False
    factor = cap / total
    for e in grade_entries + matching_entries:
        e["amount"] = q(e["amount"] * factor)
    return grade_entries, matching_entries, True


def settle_balance(
    gross: Decimal,
    adjustment: Decimal,
    prior_debt: Decimal,
) -> dict:
    """回冲与结转：负调整先冲抵本期毛额，剩余结转未来；余额不为负。"""
    debt = max(prior_debt, ZERO) + max(-adjustment, ZERO)
    gross_after = gross + max(adjustment, ZERO)
    offset = min(debt, gross_after)
    payable = gross_after - offset
    debt_new = debt - offset
    return {
        "gross": q(gross_after),
        "offset": q(offset),
        "payable": q(payable),
        "debt_new": q(debt_new),
    }


def compute_period(db: Session, tenant_id: int, period: str, actor_user_id: int | None = None) -> PeriodSummary:
    """计算某租户某周期的全部佣金并落台账。重算会覆盖未打款周期的旧结果。"""
    advisory_xact_lock(db, "commission_compute", tenant_id, period)
    cfg = load_effective_config(db, tenant_id)

    settlements = {
        s.id: s
        for s in db.scalars(
            select(Settlement).where(Settlement.tenant_id == tenant_id, Settlement.period == period)
        ).all()
    }
    items = db.scalars(
        select(SettlementItem).where(SettlementItem.tenant_id == tenant_id, SettlementItem.period == period)
    ).all()
    adjustments = db.scalars(
        select(SettlementAdjustment).where(
            SettlementAdjustment.tenant_id == tenant_id, SettlementAdjustment.period == period
        )
    ).all()
    if not items and not adjustments:
        raise ValueError("该周期没有结算数据，无法计算")

    paid_count = db.scalar(
        select(func.count())
        .select_from(CommissionEntry)
        .where(
            CommissionEntry.tenant_id == tenant_id,
            CommissionEntry.period == period,
            CommissionEntry.status.in_(["paid", "forfeited"]),
        )
    )
    if paid_count:
        raise ValueError("该周期已有已打款或已没收的佣金，不能重算（历史周期按当时参数保留）")

    # 已存在已打款 PayoutItem（如首笔试付未付清、佣金明细仍为 payable）同样视为已打款周期
    paid_items = db.scalar(
        select(func.count())
        .select_from(PayoutItem)
        .join(PeriodStatement, PayoutItem.statement_id == PeriodStatement.id)
        .where(
            PeriodStatement.tenant_id == tenant_id,
            PeriodStatement.period == period,
            PayoutItem.status == "paid",
        )
    )
    if paid_items:
        raise ValueError("该周期已有已打款或已没收的佣金，不能重算（历史周期按当时参数保留）")

    # 未取消的批次/明细引用着旧的 PeriodStatement，重算会删重建结单并破坏外键，先拒绝
    open_batch = db.scalar(
        select(PayoutBatch.id)
        .where(
            PayoutBatch.tenant_id == tenant_id,
            PayoutBatch.period == period,
            PayoutBatch.status != "cancelled",
        )
        .limit(1)
    )
    open_item = db.scalar(
        select(PayoutItem.id)
        .join(PeriodStatement, PayoutItem.statement_id == PeriodStatement.id)
        .where(
            PeriodStatement.tenant_id == tenant_id,
            PeriodStatement.period == period,
            PayoutItem.status.in_(["pending", "failed", "paid"]),
        )
        .limit(1)
    )
    if open_batch is not None or open_item is not None:
        raise ValueError("该周期存在未取消的打款批次或未作废的打款明细，不能重算（请先执行或取消草稿批次）")

    nodes = {n.id: n for n in db.scalars(select(MemberNode).where(MemberNode.tenant_id == tenant_id)).all()}
    direct_children: dict[int, list[MemberNode]] = defaultdict(list)
    for n in nodes.values():
        if n.parent_id is not None:
            direct_children[n.parent_id].append(n)

    nodes_with_flow = {it.member_node_id for it in items}
    active_directs: dict[int, int] = {}
    for n in nodes.values():
        active_directs[n.id] = sum(
            1
            for c in direct_children[n.id]
            if c.status == "active" and not c.suspect and c.id in nodes_with_flow
        )

    # 根据 tier 解锁的额外代数，动态扩展 grade_rates/gates
    tier_extra_rates = cfg.get("tier_extra_rates", {})
    tier_extra_gates = cfg.get("tier_extra_gates", {})
    tier_rules = cfg.get("tier_rules", {})

    # 业绩合并：同一客户在多家券商有账户，业绩费合并口径沿同一棵推荐树分配；
    # 台账按券商维度留痕（同口径拆分，数学上等价于合并）。
    fee_groups: dict[tuple[int, str], Decimal] = defaultdict(lambda: ZERO)
    for it in items:
        st = settlements.get(it.settlement_id)
        if st is None or it.performance_fee <= 0:
            continue
        fee_groups[(it.member_node_id, st.broker)] += it.performance_fee
    pool_total = q(sum(fee_groups.values(), ZERO))

    # 晋级评估（三期模块 13）：按团队累计业绩（全历史）自动升 tier
    evaluate_tiers(db, tenant_id, nodes, cfg, period)

    tier_enabled = bool(cfg.get("tier_enabled", False))
    chain_depth = 15 if tier_enabled else 10
    grade_entries: list[dict] = []
    grade_by_node: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for (node_id, broker), fee in fee_groups.items():
        chain = ancestor_chain(nodes, node_id, max_depth=chain_depth)
        if cfg.get("dynamic_compression", False):
            # 动态压缩：不活跃（无活跃直推）的节点跳过，后面的节点顶上并重新编号（L1、L2… 连续），
            # 而不是保留原代数留下空档
            chain = [
                (nid, g)
                for nid, g in chain
                if nodes[nid].status == "active" and active_directs.get(nid, 0) > 0
            ][:chain_depth]
            chain = [(nid, i + 1) for i, (nid, _g) in enumerate(chain)]
        # 根据 tier 扩展 max_depth 和 rates
        for e in compute_grade_with_tier(fee, chain, active_directs, cfg, nodes, tier_extra_rates, tier_extra_gates, tier_rules):
            grade_entries.append(
                {
                    "tenant_id": tenant_id,
                    "period": period,
                    "broker": broker,
                    "kind": "grade",
                    "beneficiary_node_id": e["node_id"],
                    "source_node_id": node_id,
                    "generation": e["generation"],
                    "base_amount": q(fee),
                    "rate": e["rate"],
                    "amount": e["amount"],
                    "status": "payable",
                }
            )
            grade_by_node[e["node_id"]] += e["amount"]

    matching_entries: list[dict] = []
    matching_by_node: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for e in compute_matching(grade_by_node, direct_children, cfg):
        matching_entries.append(
            {
                "tenant_id": tenant_id,
                "period": period,
                "broker": None,
                "kind": "matching",
                "beneficiary_node_id": e["node_id"],
                "source_node_id": None,
                "generation": None,
                "base_amount": e["base"],
                "rate": e["rate"],
                "amount": e["amount"],
                "status": "payable",
            }
        )
        matching_by_node[e["node_id"]] += e["amount"]

    grade_entries, matching_entries, capped = apply_cap(grade_entries, matching_entries, pool_total, cfg)

    # 领导奖池（三期模块 13）：Gold 节点额外分配池子的 leadership_pool_share
    leadership_entries: list[dict] = []
    if cfg.get("tier_enabled", False):
        gold_rule = tier_rules.get("Gold", {})
        pool_share = Decimal(str(gold_rule.get("leadership_pool_share", "0")))
        if pool_share > 0:
            gold_nodes = [n for n in nodes.values() if n.tier == "Gold" and n.status == "active"]
            if gold_nodes:
                pool_amount = q(pool_total * pool_share)
                per_node = q(pool_amount / len(gold_nodes))
                for gn in gold_nodes:
                    leadership_entries.append({
                        "tenant_id": tenant_id,
                        "period": period,
                        "broker": None,
                        "kind": "leadership",
                        "beneficiary_node_id": gn.id,
                        "source_node_id": None,
                        "generation": None,
                        "base_amount": pool_amount,
                        "rate": pool_share,
                        "amount": per_node,
                        "status": "payable",
                    })
                # 领导奖池同样受 99% 总拨出封顶约束
                cap = Decimal(str(cfg.get("payout_cap", "0.99"))) * pool_total
                total = (
                    sum((e["amount"] for e in grade_entries), ZERO)
                    + sum((e["amount"] for e in matching_entries), ZERO)
                    + sum((e["amount"] for e in leadership_entries), ZERO)
                )
                if total > cap > 0:
                    factor = cap / total
                    for e in grade_entries + matching_entries + leadership_entries:
                        e["amount"] = q(e["amount"] * factor)
                    capped = True

    leadership_by_node: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for e in leadership_entries:
        leadership_by_node[e["beneficiary_node_id"]] += e["amount"]

    if capped:
        grade_by_node = defaultdict(lambda: ZERO)
        matching_by_node = defaultdict(lambda: ZERO)
        for e in grade_entries:
            grade_by_node[e["beneficiary_node_id"]] += e["amount"]
        for e in matching_entries:
            matching_by_node[e["beneficiary_node_id"]] += e["amount"]

    adj_by_node: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for a in adjustments:
        adj_by_node[a.member_node_id] += a.amount

    # 清理旧结果（未打款周期可重算）
    db.execute(
        delete(CommissionEntry).where(CommissionEntry.tenant_id == tenant_id, CommissionEntry.period == period)
    )
    # 月结单原地更新（保留 id，避免已作废的打款明细 statement_id 外键悬挂/删行报错）
    existing_stmts = {
        st.member_node_id: st
        for st in db.scalars(
            select(PeriodStatement).where(
                PeriodStatement.tenant_id == tenant_id, PeriodStatement.period == period
            )
        ).all()
    }
    db.execute(
        delete(PeriodSummary).where(
            PeriodSummary.tenant_id == tenant_id, PeriodSummary.period == period
        )
    )

    for e in grade_entries + matching_entries + leadership_entries:
        db.add(CommissionEntry(**e))
    for node_id, amt in adj_by_node.items():
        db.add(
            CommissionEntry(
                tenant_id=tenant_id,
                period=period,
                kind="adjustment",
                beneficiary_node_id=node_id,
                base_amount=q(abs(amt)),
                amount=q(amt),
                status="applied",
            )
        )

    # 结转基线按周期顺序重放：取本周期之前最后已算周期的 debt_balance 作为期初债务，
    # 重算本周期时不再把上次算出的债务余额重复叠加（幂等）。
    prior_debt: dict[int, Decimal] = {}
    prior_rows = db.execute(
        select(PeriodStatement.member_node_id, PeriodStatement.period, PeriodStatement.debt_balance)
        .where(PeriodStatement.tenant_id == tenant_id, PeriodStatement.period < period)
        .order_by(PeriodStatement.period)
    ).all()
    for nid, _p, debt in prior_rows:
        prior_debt[nid] = debt or ZERO

    cf_rows = {
        cf.member_node_id: cf
        for cf in db.scalars(select(CarryForward).where(CarryForward.tenant_id == tenant_id)).all()
    }
    affected = set(grade_by_node) | set(matching_by_node) | set(leadership_by_node) | set(adj_by_node) | {
        nid for nid, debt in prior_debt.items() if debt > 0
    } | {nid for nid, cf in cf_rows.items() if cf.debt > 0}

    grade_total = q(sum(grade_by_node.values(), ZERO))
    matching_total = q(sum(matching_by_node.values(), ZERO))
    leadership_total = q(sum(leadership_by_node.values(), ZERO))
    adjustment_total = q(sum(adj_by_node.values(), ZERO))
    offset_total = ZERO
    payable_total = ZERO

    debt_after: dict[int, Decimal] = {}
    for node_id in affected:
        gross = (
            grade_by_node.get(node_id, ZERO)
            + matching_by_node.get(node_id, ZERO)
            + leadership_by_node.get(node_id, ZERO)
        )
        res = settle_balance(gross, adj_by_node.get(node_id, ZERO), prior_debt.get(node_id, ZERO))
        st = existing_stmts.pop(node_id, None)
        if st is None:
            st = PeriodStatement(tenant_id=tenant_id, period=period, member_node_id=node_id)
            db.add(st)
        st.grade_total = q(grade_by_node.get(node_id, ZERO))
        st.matching_total = q(matching_by_node.get(node_id, ZERO))
        st.leadership_total = q(leadership_by_node.get(node_id, ZERO))
        st.adjustment_total = q(adj_by_node.get(node_id, ZERO))
        st.offset_total = res["offset"]
        st.payable = res["payable"]
        st.debt_balance = res["debt_new"]
        debt_after[node_id] = res["debt_new"]
        offset_total += res["offset"]
        payable_total += res["payable"]

    # 本次不再产生结单的旧行：仅当没有打款明细引用时删除
    for st in existing_stmts.values():
        referenced = db.scalar(select(PayoutItem.id).where(PayoutItem.statement_id == st.id).limit(1))
        if referenced is None:
            db.delete(st)

    # 后续已算周期的结转按时间顺序重放，使重算历史周期后各期结单与 CarryForward 保持一致
    final_debt = dict(debt_after)
    later_rows = db.scalars(
        select(PeriodStatement)
        .where(PeriodStatement.tenant_id == tenant_id, PeriodStatement.period > period)
        .order_by(PeriodStatement.period, PeriodStatement.id)
    ).all()
    for st in later_rows:
        gross = (
            (st.grade_total or ZERO) + (st.matching_total or ZERO) + (st.leadership_total or ZERO)
        )
        res = settle_balance(gross, st.adjustment_total or ZERO, final_debt.get(st.member_node_id, ZERO))
        if (
            res["offset"] != st.offset_total
            or res["payable"] != st.payable
            or res["debt_new"] != st.debt_balance
        ):
            later_paid = db.scalar(
                select(func.count())
                .select_from(CommissionEntry)
                .where(
                    CommissionEntry.tenant_id == tenant_id,
                    CommissionEntry.period == st.period,
                    CommissionEntry.status.in_(["paid", "forfeited"]),
                )
            )
            if later_paid:
                raise ValueError("重算会改变后续已打款或已没收周期的结转，不能重算该周期")
            st.offset_total = res["offset"]
            st.payable = res["payable"]
            st.debt_balance = res["debt_new"]
        final_debt[st.member_node_id] = res["debt_new"]

    for node_id, debt in final_debt.items():
        cf = cf_rows.get(node_id)
        if cf is None:
            db.add(CarryForward(tenant_id=tenant_id, member_node_id=node_id, debt=debt))
        else:
            cf.debt = debt

    summary = PeriodSummary(
        tenant_id=tenant_id,
        period=period,
        pool_total=pool_total,
        grade_total=grade_total,
        matching_total=matching_total,
        leadership_total=leadership_total,
        adjustment_total=adjustment_total,
        offset_total=q(offset_total),
        payable_total=q(payable_total),
        residual_total=q(pool_total - grade_total - matching_total - leadership_total),
        computed_by=actor_user_id,
    )
    db.add(summary)
    audit(
        db,
        tenant_id,
        actor_user_id,
        "commission.compute",
        f"period={period} pool={pool_total} grade={grade_total} matching={matching_total} "
        f"leadership={leadership_total} payable={payable_total}",
    )
    db.commit()
    db.refresh(summary)
    return summary
