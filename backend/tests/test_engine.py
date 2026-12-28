"""规则引擎纯函数单元测试：级差 / 门控 / 匹配 / 封顶 / 回冲 / 参数校验。"""
from decimal import Decimal

import pytest

from app.engine.commission import (
    apply_cap,
    compute_grade,
    compute_matching,
    settle_balance,
)
from app.engine.params import DEFAULT_CONFIG, effective_config, validate_tenant_override
from app.models import MemberNode


def cfg() -> dict:
    return effective_config(None, None)


def test_grade_table_full_chain_sums_to_90_percent():
    ancestors = [(i, i) for i in range(1, 11)]
    active = {i: 5 for i in range(1, 11)}
    out = compute_grade(Decimal("1000"), ancestors, active, cfg())
    assert [e["generation"] for e in out] == list(range(1, 11))
    assert [e["amount"] for e in out] == [
        Decimal(x) for x in ["180", "150", "120", "100", "90", "80", "60", "50", "40", "30"]
    ]
    assert sum(e["amount"] for e in out) == Decimal("900")


def test_gate_one_direct_unlocks_two_generations():
    ancestors = [(1, 1), (2, 2), (3, 3)]
    active = {1: 1, 2: 1, 3: 1}
    out = compute_grade(Decimal("1000"), ancestors, active, cfg())
    assert [e["generation"] for e in out] == [1, 2]
    assert [e["amount"] for e in out] == [Decimal("180"), Decimal("150")]


def test_gate_two_directs_unlock_four_generations():
    ancestors = [(i, i) for i in range(1, 11)]
    active = {i: 2 for i in range(1, 11)}
    out = compute_grade(Decimal("1000"), ancestors, active, cfg())
    assert [e["generation"] for e in out] == [1, 2, 3, 4]


def test_gate_three_directs_unlock_six_generations():
    ancestors = [(i, i) for i in range(1, 11)]
    active = {i: 3 for i in range(1, 11)}
    out = compute_grade(Decimal("1000"), ancestors, active, cfg())
    assert [e["generation"] for e in out] == [1, 2, 3, 4, 5, 6]


def test_loss_month_pays_nothing():
    assert compute_grade(Decimal("0"), [(1, 1)], {1: 5}, cfg()) == []
    assert compute_grade(Decimal("-50"), [(1, 1)], {1: 5}, cfg()) == []


def test_matching_is_ten_percent_of_direct_grade_income_excluding_suspect():
    children = [
        MemberNode(id=10, tenant_id=1, user_id=10, parent_id=1, status="active"),
        MemberNode(id=11, tenant_id=1, user_id=11, parent_id=1, status="active", suspect=True),
    ]
    grade_by_node = {10: Decimal("180"), 11: Decimal("100")}
    out = compute_matching(grade_by_node, {1: children}, cfg())
    assert out == [
        {"node_id": 1, "base": Decimal("180.000000"), "rate": Decimal("0.10"), "amount": Decimal("18.000000")}
    ]


def test_matching_does_not_chain():
    # 匹配奖基数只含级差收入，不含匹配奖本身
    children = [MemberNode(id=10, tenant_id=1, user_id=10, parent_id=1, status="active")]
    out = compute_matching({10: Decimal("0")}, {1: children}, cfg())
    assert out == []


def test_total_payout_capped_at_99_percent():
    grade = [{"amount": Decimal("600")}]
    matching = [{"amount": Decimal("400")}]
    g, m, capped = apply_cap(grade, matching, Decimal("1000"), cfg())
    assert capped is True
    assert sum(e["amount"] for e in g + m) == Decimal("990")


def test_normal_case_not_scaled():
    grade = [{"amount": Decimal("180")}]
    matching = [{"amount": Decimal("18")}]
    g, m, capped = apply_cap(grade, matching, Decimal("1000"), cfg())
    assert capped is False
    assert sum(e["amount"] for e in g + m) == Decimal("198")


def test_clawback_carries_forward_and_never_negative():
    r = settle_balance(Decimal("180"), Decimal("-200"), Decimal("0"))
    assert r["payable"] == Decimal("0")
    assert r["debt_new"] == Decimal("20")

    r2 = settle_balance(Decimal("180"), Decimal("0"), Decimal("20"))
    assert r2["offset"] == Decimal("20")
    assert r2["payable"] == Decimal("160")
    assert r2["debt_new"] == Decimal("0")


def test_positive_adjustment_adds_income():
    r = settle_balance(Decimal("180"), Decimal("20"), Decimal("0"))
    assert r["payable"] == Decimal("200")
    assert r["debt_new"] == Decimal("0")


def test_tenant_override_cannot_lower_l1_below_floor():
    with pytest.raises(ValueError):
        validate_tenant_override({"grade_rates": {"1": "0.10"}}, None)


def test_tenant_override_cannot_lower_gates():
    with pytest.raises(ValueError):
        validate_tenant_override({"grade_gates": {"1": 0}}, None)


def test_tenant_override_cannot_raise_payout_cap():
    with pytest.raises(ValueError):
        validate_tenant_override({"payout_cap": "1.0"}, None)


def test_tenant_override_cannot_set_min_rates():
    with pytest.raises(ValueError):
        validate_tenant_override({"min_rates": {"1": "0.01"}}, None)


def test_valid_tenant_override_merges():
    eff = effective_config(None, {"grade_rates": {"1": "0.16"}})
    assert eff["grade_rates"]["1"] == "0.16"
    assert eff["grade_rates"]["2"] == DEFAULT_CONFIG["grade_rates"]["2"]
