"""CLI：python -m mt5_connector push --config config.toml [--period 2026-12|auto] [--dry-run] [--input deals.json]"""
import argparse
import json
import os
import sys
from pathlib import Path

from .client import PushError, fetch_config, push_settlement, whoami
from .config import apply_server_config, load_config
from .mt5_reader import read_master_deals
from .parser import build_settlement, period_range, previous_period


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="mt5_connector",
        description="MT5 只读 connector：拉 master 账户流水 → 识别业绩费入账 → 推送统一结算单",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    pp = sub.add_parser("push", help="拉取某周期流水并推送（幂等）")
    pp.add_argument("--config", required=True)
    pp.add_argument("--period", default="auto", help="YYYY-MM；auto = 上一个自然月（默认）")
    pp.add_argument("--dry-run", action="store_true", help="只打印结算单，不推送")
    pp.add_argument("--input", help="从 JSON 文件读 deals（不连 MT5，用于本机联调/回放）")
    pp.add_argument("--external-ref", help="覆盖默认幂等键 mt5:<broker>:<master>:<period>")

    pc = sub.add_parser("check", help="检查 API 凭证与连通性（不连 MT5）")
    pc.add_argument("--config", required=True)
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        cfg = load_config(args.config)
    except (OSError, ValueError) as exc:
        print(f"[connector] 配置错误：{exc}", file=sys.stderr)
        return 2

    if cfg.push.use_server_config:
        # 步骤 5：后台接入实例下发券商/master/费率/正则等，本机只留 API Key 与终端路径
        key = os.environ.get(cfg.push.api_key_env)
        if not key:
            print(f"[connector] 环境变量 {cfg.push.api_key_env} 未设置（API Key）", file=sys.stderr)
            return 2
        try:
            remote = fetch_config(cfg.push.api_base_url, key, cfg.push.timeout_seconds)
        except PushError as exc:
            print(f"[connector] {exc}", file=sys.stderr)
            return 1
        try:
            cfg = apply_server_config(cfg, remote)
        except ValueError as exc:
            print(f"[connector] 后台配置无效：{exc}", file=sys.stderr)
            return 2
        print(
            f"[connector] 已加载后台接入实例：{remote.get('instance_name') or '(未命名)'} / {cfg.push.broker} / master {cfg.push.master_account}",
            file=sys.stderr,
        )

    if args.cmd == "check":
        key = os.environ.get(cfg.push.api_key_env)
        if not key:
            print(f"[connector] 环境变量 {cfg.push.api_key_env} 未设置（API Key）", file=sys.stderr)
            return 2
        try:
            info = whoami(cfg.push.api_base_url, key, cfg.push.timeout_seconds)
        except PushError as exc:
            print(f"[connector] {exc}", file=sys.stderr)
            return 1
        print(json.dumps(info, ensure_ascii=False))
        return 0

    period = previous_period() if args.period == "auto" else args.period
    try:
        start, end = period_range(period)
    except ValueError as exc:
        print(f"[connector] {exc}", file=sys.stderr)
        return 2

    if args.input:
        try:
            deals = json.loads(Path(args.input).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"[connector] 读取 deals 文件失败：{exc}", file=sys.stderr)
            return 2
    else:
        if cfg.mt5 is None:
            print("[connector] 配置缺少 [mt5] 段，且未提供 --input", file=sys.stderr)
            return 2
        if not cfg.mt5.login or not cfg.mt5.server:
            print("[connector] 无法确定 MT5 登录号/服务器（use_server_config 时需后台实例 master_account 为数字且填了 mt5_server）", file=sys.stderr)
            return 2
        # 未设置密码环境变量 = 使用 MT5 终端已保存的登录凭证（VPS 上终端勾选「保存密码」即可，不落密码到环境变量）
        password = os.environ.get(cfg.mt5.password_env)
        if password is None:
            print(
                f"[connector] 环境变量 {cfg.mt5.password_env} 未设置：将使用 MT5 终端已保存的登录凭证",
                file=sys.stderr,
            )
            password = ""
        try:
            deals = read_master_deals(
                terminal_path=cfg.mt5.terminal_path,
                login=cfg.mt5.login,
                password=password,
                server=cfg.mt5.server,
                date_from=start,
                date_to=end,
            )
        except RuntimeError as exc:
            print(f"[connector] {exc}", file=sys.stderr)
            return 1

    payload, report = build_settlement(
        deals,
        period=period,
        broker=cfg.push.broker,
        master_account=cfg.push.master_account,
        cfg=cfg.push,
        external_ref=args.external_ref,
    )
    print(
        f"[connector] 周期 {period} 券商 {cfg.push.broker} master {cfg.push.master_account}："
        f"扫描 {report['scanned_deals']} 条成交，识别 {report['matched_investors']} 位投资者，"
        f"业绩费合计 {report['total_fee']}",
        file=sys.stderr,
    )
    if report["skipped"]:
        print(f"[connector] 有 {len(report['skipped'])} 条疑似业绩费无法识别账号，已跳过", file=sys.stderr)
    if not payload["items"]:
        print("[connector] 本期没有业绩费入账，跳过推送")
        return 0
    if args.dry_run:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    key = os.environ.get(cfg.push.api_key_env)
    if not key:
        print(f"[connector] 环境变量 {cfg.push.api_key_env} 未设置（API Key）", file=sys.stderr)
        return 2
    try:
        result = push_settlement(cfg.push.api_base_url, key, payload, cfg.push.timeout_seconds)
    except PushError as exc:
        print(f"[connector] {exc}", file=sys.stderr)
        return 1
    if result.get("duplicate"):
        print(f"[connector] 该周期结算单已存在（#{result['settlement_id']}），幂等跳过")
    else:
        print(f"[connector] 已推送结算单 #{result['settlement_id']}：明细 {result['items']} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main())
