"""密码哈希（PBKDF2-SHA256）与 JWT 令牌。"""
import hashlib
import hmac
import os
import time

import jwt

from .config import settings


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return f"pbkdf2_sha256$200000${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iters, salt_hex, hash_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


PASSWORD_MIN_LENGTH = 8


def validate_password_strength(password: str) -> None:
    """新密码强度：长度 >= 8，且至少含一个字母与一个数字。不合规抛 ValueError。"""
    if len(password or "") < PASSWORD_MIN_LENGTH:
        raise ValueError(f"密码长度至少 {PASSWORD_MIN_LENGTH} 位")
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        raise ValueError("密码必须同时包含字母与数字")


def create_access_token(user) -> str:
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "tenant_id": user.tenant_id,
        "exp": int(time.time()) + settings.jwt_expire_hours * 3600,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except Exception:
        return None
