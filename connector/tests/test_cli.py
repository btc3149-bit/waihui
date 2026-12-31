"""CLI 主流程测试：use_server_config 拉配置 → 读 MT5（密码可留空用终端已保存凭证）→ 推送。"""
from pathlib import Path

from mt5_connector import __main__ as cli


SERVER_CFG = (
    "[mt5]\n"
    "terminal_path = 'C:/MT5/terminal64.exe'\n\n"
    "[push]\n"
    "api_base_url = 'https://main.example.com'\n"
    "use_server_config = true\n"
)

REMOTE = {
    "instance_id": 3,
    "instance_name": "Exness 试玩 master",
    "broker": "Exness",
    "master_account": "278173350",
    "mt5_server": "Exness-MT5Trial5",
    "fee_rate": "0.2000",
    "comment_regex": "(?i)D-trial",
    "investor_login_regex": r"([0-9a-f]{8,})",
    "deal_types": [2],
    "hwm_flag": True,
}

DEALS = [
    {
        "ticket": 2636985903, "order": 0, "time": 1798580768, "type": 2, "entry": 0,
        "magic": 0, "volume": 0.0, "price": 0.0, "profit": 10000.0, "commission": 0.0,
        "swap": 0.0, "fee": 0.0, "symbol": "", "comment": "D-trial-USD-81e369fd451b4f",
        "external_id": "",
    }
]


def _setup(tmp_path, monkeypatch, *, password_env=None):
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(SERVER_CFG, encoding="utf-8")
    calls = {"read": [], "push": []}

    monkeypatch.setenv("FOREX_CONNECTOR_API_KEY", "fx_test")
    if password_env is None:
        monkeypatch.delenv("MT5_MASTER_PASSWORD", raising=False)
    else:
        monkeypatch.setenv("MT5_MASTER_PASSWORD", password_env)

    monkeypatch.setattr(cli, "fetch_config", lambda base, key, timeout: dict(REMOTE))

    def fake_read(**kwargs):
        calls["read"].append(kwargs)
        return list(DEALS)

    def fake_push(base, key, payload, timeout):
        calls["push"].append(payload)
        return {"settlement_id": 9, "items": len(payload["items"]), "duplicate": False}

    monkeypatch.setattr(cli, "read_master_deals", fake_read)
    monkeypatch.setattr(cli, "push_settlement", fake_push)
    return str(cfg_path), calls


def test_missing_password_env_uses_terminal_saved_credentials(tmp_path, monkeypatch, capsys):
    cfg_path, calls = _setup(tmp_path, monkeypatch, password_env=None)

    rc = cli.main(["push", "--config", cfg_path, "--period", "2026-12"])

    assert rc == 0
    assert len(calls["read"]) == 1
    kw = calls["read"][0]
    assert kw["password"] == ""  # 留空 = 用终端已保存凭证
    assert kw["login"] == 278173350 and kw["server"] == "Exness-MT5Trial5"
    assert kw["terminal_path"] == "C:/MT5/terminal64.exe"
    # 推送体：券商/master/费率/正则来自后台接入实例
    payload = calls["push"][0]
    assert payload["broker"] == "Exness" and payload["master_account"] == "278173350"
    assert payload["period"] == "2026-12"
    assert payload["items"] == [{
        "investor_account": "81e369fd451b4f",
        "net_profit": "50000.000000",
        "performance_fee": "10000.000000",
        "hwm_flag": True,
    }]
    err = capsys.readouterr().err
    assert "MT5 终端已保存的登录凭证" in err


def test_password_env_is_passed_through(tmp_path, monkeypatch):
    cfg_path, calls = _setup(tmp_path, monkeypatch, password_env="s3cret")

    assert cli.main(["push", "--config", cfg_path, "--period", "2026-12"]) == 0
    assert calls["read"][0]["password"] == "s3cret"


def test_dry_run_does_not_push(tmp_path, monkeypatch, capsys):
    cfg_path, calls = _setup(tmp_path, monkeypatch, password_env="")

    assert cli.main(["push", "--config", cfg_path, "--period", "2026-12", "--dry-run"]) == 0
    assert calls["push"] == []
    out = capsys.readouterr().out
    assert '"investor_account": "81e369fd451b4f"' in out


def test_check_prints_whoami_without_mt5(tmp_path, monkeypatch, capsys):
    cfg_path, calls = _setup(tmp_path, monkeypatch, password_env=None)
    monkeypatch.setattr(cli, "whoami", lambda base, key, timeout: {"tenant_code": "e2e"})

    assert cli.main(["check", "--config", cfg_path]) == 0
    assert '"tenant_code": "e2e"' in capsys.readouterr().out
    assert calls["read"] == [] and calls["push"] == []
