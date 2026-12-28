"""初始化：建表并创建平台超管。用法：python -m app.seed（在 backend 目录下）。

- 超管不存在时用 ADMIN_PASSWORD 创建（未设则 admin-change-me，生产必须显式设置）
- 已存在时默认不动密码（容器重启安全）；只有显式 ADMIN_RESET_PASSWORD=1 才重置
"""
import os

from sqlalchemy import select

from .database import AdminSessionLocal, Base, engine_admin
from .models import User
from .security import hash_password


def seed() -> None:
    Base.metadata.create_all(engine_admin)
    username = os.environ.get("ADMIN_USERNAME", "admin")
    explicit_password = os.environ.get("ADMIN_PASSWORD")
    reset_password = os.environ.get("ADMIN_RESET_PASSWORD") == "1"
    password = explicit_password or "admin-change-me"
    db = AdminSessionLocal()
    try:
        existing = db.scalar(select(User).where(User.username == username))
        if existing is None:
            db.add(
                User(
                    role="super_admin",
                    username=username,
                    password_hash=hash_password(password),
                    display_name="平台超管",
                )
            )
            db.commit()
            print(f"已创建平台超管：{username}")
        elif explicit_password and reset_password:
            existing.password_hash = hash_password(password)
            db.commit()
            print(f"已重置平台超管密码：{username}")
        else:
            print(f"平台超管已存在：{username}")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
