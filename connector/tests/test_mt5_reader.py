"""mt5_reader 单元测试：用假的 MetaTrader5 模块验证调用参数、错误路径与清理。"""
from datetime import datetime
from types import SimpleNamespace
import sys
import types

import pytest

from mt5_connector import mt5_reader


class FakeMT5(types.ModuleType):
    def __init__(self, *, init_ok=True, deals=(), deals_none=False, error=(0, "")):
        super().__init__("MetaTrader5")
        self.init_ok = init_ok
        self.deals = deals
        self.deals_none = deals_none
        self.error = error
        self.init_calls = []
        self.history_calls = []
        self.shutdown_calls = 0

    def initialize(self, **kwargs):
        self.init_calls.append(kwargs)
        return self.init_ok

    def history_deals_get(self, date_from, date_to):
        self.history_calls.append((date_from, date_to))
        if self.deals_none:
            return None
        return self.deals

    def shutdown(self):
        self.shutdown_calls += 1
        return True

    def last_error(self):
        return self.error


def _read(**kwargs):
    defaults = dict(
        terminal_path=r"C:\Program Files\MetaTrader 5\terminal64.exe",
        login=12345678,
        password="secret",
        server="Exness-MT5Real",
        date_from=datetime(2026, 11, 1),
        date_to=datetime(2026, 12, 1),
    )
    defaults.update(kwargs)
    return mt5_reader.read_master_deals(**defaults)


def _install(monkeypatch, fake):
    monkeypatch.setitem(sys.modules, "MetaTrader5", fake)
    return fake


def test_read_master_deals_passes_credentials_and_maps_deals(monkeypatch):
    deal = SimpleNamespace(
        ticket=11, order=22, time=1793400000, type=2, entry=0, magic=0, volume=0.0,
        price=0.0, profit=180.5, commission=-1.25, swap=0.0, fee=0.0,
        symbol="", comment="PAMM performance fee 70001", external_id=None,
    )
    fake = _install(monkeypatch, FakeMT5(deals=[deal]))

    result = _read()

    assert fake.init_calls == [{
        "path": r"C:\Program Files\MetaTrader 5\terminal64.exe",
        "login": 12345678,
        "password": "secret",
        "server": "Exness-MT5Real",
        "timeout": 60_000,
    }]
    assert fake.history_calls == [(datetime(2026, 11, 1), datetime(2026, 12, 1))]
    assert fake.shutdown_calls == 1
    assert result == [{
        "ticket": 11, "order": 22, "time": 1793400000, "type": 2, "entry": 0, "magic": 0,
        "volume": 0.0, "price": 0.0, "profit": 180.5, "commission": -1.25, "swap": 0.0,
        "fee": 0.0, "symbol": "", "comment": "PAMM performance fee 70001", "external_id": "",
    }]


def test_deal_to_dict_uses_defaults_for_missing_or_none_fields():
    deal = SimpleNamespace(type=2, profit=10, comment=None)
    d = mt5_reader._deal_to_dict(deal)
    assert d["ticket"] == 0
    assert d["type"] == 2
    assert d["profit"] == 10
    assert d["comment"] == ""
    assert d["external_id"] == ""


def test_initialize_failure_raises_and_still_shuts_down(monkeypatch):
    fake = _install(monkeypatch, FakeMT5(init_ok=False, error=(-6, "Terminal: Authorization failed")))
    with pytest.raises(RuntimeError, match="Terminal: Authorization failed"):
        _read()
    assert fake.history_calls == []
    assert fake.shutdown_calls == 1


def test_history_none_raises_and_still_shuts_down(monkeypatch):
    fake = _install(monkeypatch, FakeMT5(deals_none=True, error=(-10001, "Internal error")))
    with pytest.raises(RuntimeError, match="Internal error"):
        _read()
    assert fake.shutdown_calls == 1


def test_missing_package_raises_runtime_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "MetaTrader5", None)
    with pytest.raises(RuntimeError, match="MetaTrader5"):
        _read()
