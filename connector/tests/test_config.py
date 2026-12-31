"""配置加载测试。"""
import shutil
import tempfile
from decimal import Decimal
from pathlib import Path

import pytest

from mt5_connector.config import apply_server_config, load_config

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


def test_use_server_config_relaxes_broker_and_mt5_login(workdir):
    """步骤 5：use_server_config = true 时券商/master/登录号/服务器可由后台接入实例下发。"""
    text = (
        "[mt5]\nterminal_path = 'C:/MT5/terminal64.exe'\n\n"
        "[push]\napi_base_url = 'https://main.example.com'\nuse_server_config = true\n"
    )
    cfg = load_config(_write(workdir, text))
    assert cfg.push.use_server_config is True and cfg.push.broker == ""
    assert cfg.mt5.login == 0 and cfg.mt5.server == "" and cfg.push.master_account == ""


def test_apply_server_config_merges_remote_fields(workdir):
    text = (
        "[mt5]\nterminal_path = 'C:/MT5/terminal64.exe'\n\n"
        "[push]\napi_base_url = 'https://main.example.com'\nuse_server_config = true\n"
    )
    cfg = load_config(_write(workdir, text))
    remote = {
        "instance_name": "EC 主账户1",
        "broker": "EC Markets",
        "master_account": "88001234",
        "mt5_server": "ECMarkets-Live",
        "fee_rate": "0.2500",
        "comment_regex": "(?i)业绩费",
        "investor_login_regex": "(\\d{6,})",
        "deal_types": [2, 3],
        "hwm_flag": False,
    }
    merged = apply_server_config(cfg, remote)
    assert merged.push.broker == "EC Markets" and merged.push.master_account == "88001234"
    assert merged.push.fee_rate == Decimal("0.25") and merged.push.comment_regex == "(?i)业绩费"
    assert merged.push.deal_types == (2, 3) and merged.push.hwm_flag is False
    # [mt5] 缺省 login/server 由后台下发补齐；terminal_path 仍用本机
    assert merged.mt5.login == 88001234 and merged.mt5.server == "ECMarkets-Live"
    assert merged.mt5.terminal_path == "C:/MT5/terminal64.exe"
    # 后台配置非法（费率/正则）→ ValueError
    with pytest.raises(ValueError):
        apply_server_config(cfg, {**remote, "fee_rate": "0"})
    with pytest.raises(ValueError):
        apply_server_config(cfg, {**remote, "comment_regex": "("})
