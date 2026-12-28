"""月结全自动 CLI（供 cron / 手工）：python -m app.close --period 2026-11

对所有启用租户计算该周期佣金并生成平台 20% 结算单；
已打款 / 已没收 / 无数据的租户跳过。可重复执行（幂等）。
退出码：0 正常；2 参数错误。
"""
import argparse
import json
import sys

from .database import AdminSessionLocal
from .engine.close import close_period
from .schemas import check_period


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.close", description="月结全自动：计算全部启用租户 + 生成平台结算单")
    parser.add_argument("--period", required=True, help="周期 YYYY-MM")
    parser.add_argument("--json", action="store_true", help="输出完整 JSON")
    args = parser.parse_args(argv)
    try:
        period = check_period(args.period)
    except ValueError as exc:
        print(f"[close] 参数错误：{exc}", file=sys.stderr)
        return 2

    db = AdminSessionLocal()
    try:
        out = close_period(db, period, None)
    finally:
        db.close()

    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"[close] 周期 {period}：计算 {len(out['computed'])} 个租户，跳过 {len(out['skipped'])} 个")
        for c in out["computed"]:
            print(f"  ✓ {c['tenant_code']}: 池子 {c['pool_total']} 应付 {c['payable_total']} 残差 {c['residual_total']}")
        for s in out["skipped"]:
            print(f"  - {s['tenant_code']}: {s['reason']}")
        print(f"[close] 平台结算单 {len(out['platform_settlements'])} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main())
