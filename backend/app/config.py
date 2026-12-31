"""应用配置：从 backend/.env 与环境变量读取（环境变量优先）。"""
import os
from decimal import Decimal
from pathlib import Path

from cryptography.fernet import Fernet

BASE_DIR = Path(__file__).resolve().parent.parent

# 视为「开发/测试」的环境名：这些环境允许默认口令/默认密钥、默认开启 API 文档
_DEV_ENVS = ("dev", "development", "local", "test")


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
        # 先确定环境：非开发环境做启动自检（缺关键配置直接启动失败，不带着隐患上线）
        self.env = os.environ.get("APP_ENV", os.environ.get("ENV", "dev")).strip().lower()
        is_dev = self.env in _DEV_ENVS

        database_url = os.environ.get("DATABASE_URL", "").strip()
        if not database_url:
            if not is_dev:
                raise RuntimeError("非开发环境必须设置 DATABASE_URL")
            database_url = "postgresql+psycopg2://forex:forex@127.0.0.1:55432/forex"
        self.database_url = database_url
        # RLS 加固后的应用连接（用 forex_app 角色，受 RLS 约束）
        # 生产环境设 DATABASE_APP_URL=postgresql+psycopg2://forex_app:<FOREX_APP_PASSWORD>@host/db
        # 测试环境不设（用 superuser 连库，绕过 RLS）
        self.database_app_url = os.environ.get("DATABASE_APP_URL", "").strip()
        if not is_dev and not self.database_app_url:
            # 未配应用连接时两个引擎都会回落 superuser，等于让数据库层 RLS 租户隔离静默失效
            raise RuntimeError("非开发环境必须设置 DATABASE_APP_URL（forex_app 角色，受 RLS 约束）")
        # 非开发环境必须显式配置 JWT_SECRET，禁止使用可预测的默认值（否则可离线伪造任意令牌）
        jwt_secret = os.environ.get("JWT_SECRET", "").strip()
        if not jwt_secret:
            if not is_dev:
                raise RuntimeError("非开发环境必须设置 JWT_SECRET（禁止使用可预测的默认密钥）")
            jwt_secret = "dev-secret-change-me"
        self.jwt_secret = jwt_secret
        self.jwt_expire_hours = int(os.environ.get("JWT_EXPIRE_HOURS", "24"))
        self.address_cooldown_hours = int(os.environ.get("ADDRESS_COOLDOWN_HOURS", "48"))
        self.first_payout_cap = Decimal(os.environ.get("FIRST_PAYOUT_CAP", "10"))
        # 交易所 API Key/Secret 加密用的 Fernet 密钥（只放环境变量/.env，不入库不入代码）
        self.payout_enc_key = os.environ.get("PAYOUT_ENC_KEY", "").strip()
        if not is_dev:
            # 生产环境必须配置且必须是合法 Fernet 密钥，否则保存/读取交易所密钥时才会失败（太晚）
            if not self.payout_enc_key:
                raise RuntimeError("非开发环境必须设置 PAYOUT_ENC_KEY（交易所密钥加密用 Fernet 密钥）")
            try:
                Fernet(self.payout_enc_key.encode())
            except Exception as exc:
                raise RuntimeError("PAYOUT_ENC_KEY 不是合法的 Fernet 密钥") from exc
        self.exchange_base_url = os.environ.get("EXCHANGE_BASE_URL", "https://api.binance.com")
        self.exchange_timeout = int(os.environ.get("EXCHANGE_TIMEOUT", "20"))
        # 打款异常报警阈值：单笔 ≥ 批次总额×ratio 视为「打款集中」；单笔 > 历史最大单笔×multiple 视为「金额突增」
        self.payout_concentration_ratio = Decimal(os.environ.get("PAYOUT_CONCENTRATION_RATIO", "0.5"))
        self.payout_spike_multiple = Decimal(os.environ.get("PAYOUT_SPIKE_MULTIPLE", "3"))
        # 登录防爆破：同一 (用户名, IP) 失败次数达上限后锁定分钟数
        self.login_max_failures = int(os.environ.get("LOGIN_MAX_FAILURES", "5"))
        self.login_lock_minutes = int(os.environ.get("LOGIN_LOCK_MINUTES", "15"))
        # API 文档开关：非开发环境默认关闭 /docs /redoc /openapi.json（不公开暴露接口清单），显式 DOCS_ENABLED=1 才开启
        docs_flag = os.environ.get("DOCS_ENABLED", "").strip().lower()
        if docs_flag in ("1", "true", "yes", "on"):
            self.docs_enabled = True
        elif docs_flag in ("0", "false", "no", "off"):
            self.docs_enabled = False
        else:
            self.docs_enabled = is_dev
        # 请求体大小上限（字节），默认 5 MiB；超限由 BodySizeLimitMiddleware 返回 413，防大包打爆内存
        try:
            self.max_body_bytes = int(os.environ.get("MAX_BODY_BYTES", str(5 * 1024 * 1024)))
        except ValueError as exc:
            raise RuntimeError("MAX_BODY_BYTES 必须是整数（字节数）") from exc


settings = Settings()
