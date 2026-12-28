"""应用配置：从 backend/.env 与环境变量读取（环境变量优先）。"""
import os
from decimal import Decimal
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_env_file(BASE_DIR / ".env")


class Settings:
    def __init__(self) -> None:
        self.database_url = os.environ.get(
            "DATABASE_URL", "postgresql+psycopg2://forex:forex@127.0.0.1:55432/forex"
        )
        # RLS 加固后的应用连接（用 forex_app 角色，受 RLS 约束）
        # 生产环境设 DATABASE_APP_URL=postgresql+psycopg2://forex_app:<FOREX_APP_PASSWORD>@host/db
        # 测试环境不设（用 superuser 连库，绕过 RLS）
        self.database_app_url = os.environ.get("DATABASE_APP_URL", "")
        # 非开发环境必须显式配置 JWT_SECRET，禁止使用可预测的默认值（否则可离线伪造任意令牌）
        self.env = os.environ.get("APP_ENV", os.environ.get("ENV", "dev")).strip().lower()
        jwt_secret = os.environ.get("JWT_SECRET", "").strip()
        if not jwt_secret:
            if self.env not in ("dev", "development", "local", "test"):
                raise RuntimeError("非开发环境必须设置 JWT_SECRET（禁止使用可预测的默认密钥）")
            jwt_secret = "dev-secret-change-me"
        self.jwt_secret = jwt_secret
        self.jwt_expire_hours = int(os.environ.get("JWT_EXPIRE_HOURS", "24"))
        self.address_cooldown_hours = int(os.environ.get("ADDRESS_COOLDOWN_HOURS", "48"))
        self.first_payout_cap = Decimal(os.environ.get("FIRST_PAYOUT_CAP", "10"))
        # 交易所 API Key/Secret 加密用的 Fernet 密钥（只放环境变量/.env，不入库不入代码）
        self.payout_enc_key = os.environ.get("PAYOUT_ENC_KEY", "")
        self.exchange_base_url = os.environ.get("EXCHANGE_BASE_URL", "https://api.binance.com")
        self.exchange_timeout = int(os.environ.get("EXCHANGE_TIMEOUT", "20"))
        # 打款异常报警阈值：单笔 ≥ 批次总额×ratio 视为「打款集中」；单笔 > 历史最大单笔×multiple 视为「金额突增」
        self.payout_concentration_ratio = Decimal(os.environ.get("PAYOUT_CONCENTRATION_RATIO", "0.5"))
        self.payout_spike_multiple = Decimal(os.environ.get("PAYOUT_SPIKE_MULTIPLE", "3"))
        # 登录防爆破：同一 (用户名, IP) 失败次数达上限后锁定分钟数
        self.login_max_failures = int(os.environ.get("LOGIN_MAX_FAILURES", "5"))
        self.login_lock_minutes = int(os.environ.get("LOGIN_LOCK_MINUTES", "15"))


settings = Settings()
