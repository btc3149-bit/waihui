"""流水解析器单元测试（纯函数，不需要 Windows / MT5）。"""
import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from mt5_connector.config import PushConfig
from mt5_connector.parser import build_settlement, default_external_ref, period_range, previous_period

FIXTURE = Path(__file__).parent / "fixtures" / "deals_sample.json"


def _cfg(**over):
    base = dict(
        api_base_url="https://example.test",
        broker="Exness",
        master_account="123456",
        fee_rate=Decimal("0.20"),
    )
    base.update(over)
    return PushConfig(**base)


def _deals():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_period_range_and_previous_period():
    assert period_range("2026-11") == (datetime(2026, 11, 1), datetime(2026, 12, 1))
    assert period_range("2026-12") == (datetime(2026, 12, 1), datetime(2027, 1, 1))
    with pytest.raises(ValueError):
        period_range("2026-13")
    with pytest.raises(ValueError):
        period_range("202611")
    assert previous_period(date(2026, 1, 15)) == "2025-12"
    assert previous_period(date(2026, 12, 1)) == "2026-11"


def test_external_ref_format():
    assert default_external_ref("Exness", "123456", "2026-11") == "mt5:Exness:123456:2026-11"
    assert default_external_ref("Exness", "", "2026-11") == "mt5:Exness:default:2026-11"


def test_build_settlement_from_fixture():
    payload, report = build_settlement(
        _deals(), period="2026-11", broker="Exness", master_account="123456", cfg=_cfg()
    )
    assert payload["period"] == "2026-11"
    assert payload["broker"] == "Exness"
    assert payload["master_account"] == "123456"
    assert payload["external_ref"] == "mt5:Exness:123456:2026-11"
    assert payload["adjustments"] == []

    items = {i["investor_account"]: i for i in payload["items"]}
    assert set(items) == {"70001", "70002"}
    # 70001：180 + 20 两条业绩费入账合并
    assert Decimal(items["70001"]["performance_fee"]) == Decimal("200")
    assert Decimal(items["70001"]["net_profit"]) == Decimal("1000")
    # 70002：从 external_id 识别账号
    assert Decimal(items["70002"]["performance_fee"]) == Decimal("90")
    assert Decimal(items["70002"]["net_profit"]) == Decimal("450")
    assert items["70001"]["hwm_flag"] is True

    assert report["scanned_deals"] == 7
    assert report["matched_investors"] == 2
    assert Decimal(report["total_fee"]) == Decimal("290")
    assert len(report["skipped"]) == 1  # "performance bonus" 无账号


def test_non_matching_and_non_positive_deals_ignored():
    deals = [
        {"ticket": 1, "type": 0, "profit": 100, "comment": "performance fee 70001"},
        {"ticket": 2, "type": 2, "profit": -5, "comment": "performance fee 70001"},
        {"ticket": 3, "type": 2, "profit": 100, "comment": "deposit 70001"},
    ]
    payload, report = build_settlement(deals, period="2026-11", broker="Exness", master_account="1", cfg=_cfg())
    assert payload["items"] == []
    assert report["matched_investors"] == 0


def test_zero_fee_rate_rejected():
    with pytest.raises(ValueError):
        build_settlement(_deals(), period="2026-11", broker="Exness", master_account="1", cfg=_cfg(fee_rate=Decimal("0")))


def test_external_ref_override():
    payload, _ = build_settlement(
        _deals(), period="2026-11", broker="Exness", master_account="123456", cfg=_cfg(), external_ref="custom-ref"
    )
    assert payload["external_ref"] == "custom-ref"
