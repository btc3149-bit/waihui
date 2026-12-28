"""租户交易所 API 密钥的加密存储（Fernet，密钥来自环境变量 PAYOUT_ENC_KEY）。"""
from cryptography.fernet import Fernet, InvalidToken

from ..config import settings


class SecretBoxError(RuntimeError):
    pass


def _box() -> Fernet:
    key = settings.payout_enc_key
    if not key:
        raise SecretBoxError("PAYOUT_ENC_KEY 未配置，无法保存/读取交易所密钥")
    try:
        return Fernet(key.encode())
    except Exception as exc:
        raise SecretBoxError("PAYOUT_ENC_KEY 不是合法的 Fernet 密钥") from exc


def encrypt_secret(value: str) -> str:
    return _box().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_secret(token: str) -> str:
    try:
        return _box().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise SecretBoxError("交易所密钥解密失败（PAYOUT_ENC_KEY 可能已更换，请重新配置）") from exc


def mask(value: str) -> str:
    if len(value) <= 8:
        return "*" * len(value)
    return value[:4] + "…" + value[-4:]
