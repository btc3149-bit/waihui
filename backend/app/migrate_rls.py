"""执行 RLS 加固迁移。

用法：
    cd backend && python -m app.migrate_rls
    cd backend && python -m app.migrate_rls --revert   # 回滚（删除策略、禁用 RLS）

这个脚本用 superuser（.env 里的 DATABASE_URL）连库执行 SQL，
执行完毕后，应用运行时应使用 forex_app 角色连接（见 config.py 的 DATABASE_APP_URL）。
"""
import argparse
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

from .config import settings

MIGRATION_FILE = Path(__file__).resolve().parent.parent / "migrations" / "001_rls.sql"
REVERT_FILE = Path(__file__).resolve().parent.parent / "migrations" / "002_rls_revert.sql"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RLS 加固迁移")
    parser.add_argument("--revert", action="store_true", help="回滚 RLS（删除策略、禁用 RLS）")
    args = parser.parse_args(argv)

    sql_file = REVERT_FILE if args.revert else MIGRATION_FILE
    action = "回滚" if args.revert else "执行"

    if not sql_file.exists():
        print(f"[rls] 迁移文件不存在: {sql_file}", file=sys.stderr)
        return 1

    # 用 DATABASE_URL（superuser）通过 psycopg2 直接执行（支持 DO $$...$$ 和 CREATE FUNCTION）
    engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
    sql = sql_file.read_text(encoding="utf-8")

    print(f"[rls] {action} RLS 迁移: {sql_file.name}")
    import psycopg2

    raw_url = settings.database_url.replace("postgresql+psycopg2://", "postgresql://")
    conn = psycopg2.connect(raw_url)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            app_pw = os.environ.get("FOREX_APP_PASSWORD", "")
            if app_pw and not args.revert:
                # 角色密码从环境变量设置（迁移 SQL 里的初始密码只是占位，生产必须覆盖）
                cur.execute("ALTER ROLE forex_app WITH PASSWORD %s", (app_pw,))
    finally:
        conn.close()
    if os.environ.get("FOREX_APP_PASSWORD") and not args.revert:
        print("[rls] 已按 FOREX_APP_PASSWORD 设置 forex_app 角色密码")
    print(f"[rls] {action}完成")

    if not args.revert:
        # 验证：检查 RLS 是否启用
        with engine.connect() as conn:
            rls_tables = conn.execute(text("""
                SELECT tablename, rowsecurity
                FROM pg_tables
                WHERE schemaname='public' AND rowsecurity = true
                ORDER BY tablename
            """)).fetchall()
            print(f"[rls] 已启用 RLS 的表（{len(rls_tables)} 张）:")
            for t, _ in rls_tables:
                print(f"  ✓ {t}")

            policies = conn.execute(text("""
                SELECT tablename, policyname
                FROM pg_policies
                WHERE schemaname='public'
                ORDER BY tablename, policyname
            """)).fetchall()
            print(f"[rls] RLS 策略（{len(policies)} 条）:")
            for t, p in policies:
                print(f"  ✓ {t}.{p}")

            role = conn.execute(text("SELECT rolname, rolsuper, rolbypassrls FROM pg_roles WHERE rolname='forex_app'")).fetchone()
            if role:
                print(f"[rls] 应用角色: {role[0]}  superuser={role[1]}  bypassrls={role[2]}")
            else:
                print("[rls] 警告: forex_app 角色未创建", file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
