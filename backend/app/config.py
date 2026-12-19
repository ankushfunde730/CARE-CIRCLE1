import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    APP_NAME: str = os.getenv("APP_NAME", "The Care Circle")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")

    _raw_db_url: str = os.getenv(
        "DATABASE_URL",
        "sqlite:////tmp/care_circle.db"
        if os.getenv("VERCEL")
        else f"sqlite:///{(BASE_DIR / 'care_circle.db').as_posix()}",
    )
    if _raw_db_url.startswith("sqlite:///./"):
        if os.getenv("VERCEL"):
            DATABASE_URL: str = "sqlite:////tmp/care_circle.db"
        else:
            DATABASE_URL: str = f"sqlite:///{(BASE_DIR / _raw_db_url[len('sqlite:///./'):]).as_posix()}"
    else:
        DATABASE_URL: str = _raw_db_url

    SECRET_KEY: str = os.getenv(
        "SECRET_KEY", "care-circle-dev-secret-key-change-in-production-9f8e7d6c5b"
    )
    OTP_SECRET_KEY: str = os.getenv(
        "OTP_SECRET_KEY", "care-circle-otp-hmac-secret-change-in-prod-1a2b3c4d"
    )
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
        os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "720")
    )

    # OTP security configuration
    OTP_LENGTH: int = 6
    OTP_EXPIRY_MINUTES: int = int(os.getenv("OTP_EXPIRY_MINUTES", "5"))
    OTP_MAX_ATTEMPTS: int = int(os.getenv("OTP_MAX_ATTEMPTS", "5"))
    OTP_RESEND_COOLDOWN_SECONDS: int = int(
        os.getenv("OTP_RESEND_COOLDOWN_SECONDS", "30")
    )
    OTP_MAX_RESENDS: int = int(os.getenv("OTP_MAX_RESENDS", "5"))

    # Optional LLM configuration
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "").strip()
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()

    # Olostep web research API (backend-only — never expose to frontend!)
    OLOSTEP_API_KEY: str = os.getenv("OLOSTEP_API_KEY", "").strip()
    OLOSTEP_TIMEOUT_SECONDS: int = int(os.getenv("OLOSTEP_TIMEOUT_SECONDS", "20"))
    OLOSTEP_CACHE_TTL_HOURS: int = int(os.getenv("OLOSTEP_CACHE_TTL_HOURS", "24"))

    # Notifications / SMS (Twilio, MSG91, or simulated Demo Mode in development)
    SMS_PROVIDER: str = os.getenv("SMS_PROVIDER", "simulated").strip().lower()
    TWILIO_ACCOUNT_SID: str = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    TWILIO_AUTH_TOKEN: str = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    TWILIO_FROM_NUMBER: str = os.getenv("TWILIO_FROM_NUMBER", "").strip()
    MSG91_AUTH_KEY: str = os.getenv("MSG91_AUTH_KEY", "").strip()
    MSG91_TEMPLATE_ID: str = os.getenv("MSG91_TEMPLATE_ID", "").strip()
    MSG91_SENDER_ID: str = os.getenv("MSG91_SENDER_ID", "").strip()
    DEFAULT_CITY: str = os.getenv("DEFAULT_CITY", "Nagpur").strip()

    _env_cors: str = os.getenv("CORS_ORIGINS", "").strip()
    CORS_ORIGINS: list[str] = (
        [o.strip() for o in _env_cors.split(",") if o.strip()]
        if _env_cors
        else [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
            "http://localhost:3000",
        ]
    )


settings = Settings()
