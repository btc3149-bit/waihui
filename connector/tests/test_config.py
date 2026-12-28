"""配置加载测试。"""
import shutil
import tempfile
from decimal import Decimal
from pathlib import Path

import pytest

from mt5_connector.config import load_config

BASE = """
[mt5]
terminal_path = 'C:/MT5/terminal64.exe'
login = 123456
server = 'Exness-MT5Real'

[push]
api_base_url = 'https://main.example.com'
broker = 'Exness'
"""


@pytest.fixture
def workdir():
    d = Path(tempfile.mkdtemp(prefix="connector-test-"))
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _write(d: Path, text: str) -> Path:
    p = d / "config.toml"
    p.write_text(text, encoding="utf-8")
    return p


def test_load_defaults(workdir):
    cfg = load_config(_write(workdir, BASE))
    assert cfg.mt5.login == 123456
    assert cfg.mt5.password_env == "MT5_MASTER_PASSWORD"
    assert cfg.push.fee_rate == Decimal("0.20")
    assert cfg.push.master_account == "123456"  # 默认取 mt5.login
    assert cfg.push.deal_types == (2,)
    assert cfg.push.hwm_flag is True
    assert cfg.push.api_key_env == "FOREX_CONNECTOR_API_KEY"


def test_requires_https_unless_allow_http(workdir):
    with pytest.raises(ValueError):
        load_config(_write(workdir, BASE.replace("https://", "http://")))
    cfg = load_config(_write(workdir, BASE.replace("https://", "http://") + "allow_http = true\n"))
    assert cfg.push.api_base_url == "http://main.example.com"


def test_missing_broker_rejected(workdir):
    with pytest.raises(ValueError):
        load_config(_write(workdir, BASE.replace("broker = 'Exness'", "")))


def test_bad_fee_rate_rejected(workdir):
    with pytest.raises(ValueError):
        load_config(_write(workdir, BASE + "fee_rate = '0'\n"))
    with pytest.raises(ValueError):
        load_config(_write(workdir, BASE + "fee_rate = '1.5'\n"))


def test_bad_regex_rejected(workdir):
    with pytest.raises(ValueError):
        load_config(_write(workdir, BASE + "comment_regex = '('\n"))


def test_mt5_section_optional(workdir):
    text = "[push]\napi_base_url = 'https://main.example.com'\nbroker = 'Exness'\n"
    cfg = load_config(_write(workdir, text))
    assert cfg.mt5 is None and cfg.push.master_account == ""
