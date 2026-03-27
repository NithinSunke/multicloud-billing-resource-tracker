import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
LOCAL_DEV_CORS_ORIGIN_REGEX = (
    r"^https?://("
    r"localhost|"
    r"127\.0\.0\.1|"
    r"10(?:\.\d{1,3}){3}|"
    r"192\.168(?:\.\d{1,3}){2}|"
    r"172\.(?:1[6-9]|2\d|3[0-1])(?:\.\d{1,3}){2}"
    r")(?::\d+)?$"
)


class Settings(BaseSettings):
    app_name: str = "Multi-Cloud Cost & Resource Tracker API"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"
    app_host: str = Field(default="0.0.0.0", alias="APP_HOST")
    app_port: int = Field(default=8001, alias="APP_PORT")

    oracle_user: str = Field(default="multicloud_app", alias="ORACLE_USER")
    oracle_password: str = Field(default="Welcome#123", alias="ORACLE_PASSWORD")
    oracle_dsn: str = Field(default="localhost:1521/FREEPDB1", alias="ORACLE_DSN")
    oracle_pool_min: int = Field(default=1, alias="ORACLE_POOL_MIN")
    oracle_pool_max: int = Field(default=5, alias="ORACLE_POOL_MAX")
    oracle_pool_increment: int = Field(default=1, alias="ORACLE_POOL_INCREMENT")

    jwt_secret_key: str = Field(
        default="change-me-for-production",
        alias="JWT_SECRET_KEY",
    )
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_expire_minutes: int = Field(default=60, alias="JWT_EXPIRE_MINUTES")
    credential_encryption_key: str = Field(
        default="",
        alias="CREDENTIAL_ENCRYPTION_KEY",
    )
    credential_encryption_key_id: str = Field(
        default="v1",
        alias="CREDENTIAL_ENCRYPTION_KEY_ID",
    )
    credential_encryption_previous_keys: Dict[str, str] = Field(
        default_factory=dict,
        alias="CREDENTIAL_ENCRYPTION_PREVIOUS_KEYS",
    )

    cors_origins: List[str] = Field(
        default_factory=lambda: ["http://localhost:4300", "http://127.0.0.1:4300"],
        alias="CORS_ORIGINS",
    )
    cors_origin_regex: Optional[str] = Field(
        default=LOCAL_DEV_CORS_ORIGIN_REGEX,
        alias="CORS_ORIGIN_REGEX",
    )

    redis_host: str = Field(default="localhost", alias="REDIS_HOST")
    redis_port: int = Field(default=6379, alias="REDIS_PORT")
    redis_db: int = Field(default=0, alias="REDIS_DB")
    redis_password: str = Field(default="", alias="REDIS_PASSWORD")
    resource_discovery_timeout_seconds: int = Field(
        default=30,
        alias="RESOURCE_DISCOVERY_TIMEOUT_SECONDS",
    )
    oci_region_discovery_timeout_seconds: int = Field(
        default=600,
        alias="OCI_REGION_DISCOVERY_TIMEOUT_SECONDS",
    )
    cost_discovery_timeout_seconds: int = Field(
        default=60,
        alias="COST_DISCOVERY_TIMEOUT_SECONDS",
    )
    dashboard_display_currency_code: str = Field(
        default="USD",
        alias="DASHBOARD_DISPLAY_CURRENCY_CODE",
    )
    currency_rates_to_usd: Dict[str, float] = Field(
        default_factory=lambda: {
            "USD": 1.0,
            "SGD": 0.7850,
            "EUR": 1.08,
            "GBP": 1.27,
            "INR": 0.012,
            "JPY": 0.0067,
            "AUD": 0.66,
            "CAD": 0.74,
            "CHF": 1.11,
            "CNY": 0.14,
            "AED": 0.2723,
            "SAR": 0.2666,
        },
        alias="CURRENCY_RATES_TO_USD",
    )
    exchange_rate_api_url: str = Field(
        default="https://api.frankfurter.app/latest",
        alias="EXCHANGE_RATE_API_URL",
    )
    exchange_rate_cache_ttl_seconds: int = Field(
        default=21600,
        alias="EXCHANGE_RATE_CACHE_TTL_SECONDS",
    )
    exchange_rate_timeout_seconds: int = Field(
        default=2,
        alias="EXCHANGE_RATE_TIMEOUT_SECONDS",
    )
    credential_expiry_warning_days: int = Field(
        default=30,
        alias="CREDENTIAL_EXPIRY_WARNING_DAYS",
    )
    compliance_allowed_regions: Dict[str, List[str]] = Field(
        default_factory=dict,
        alias="COMPLIANCE_ALLOWED_REGIONS",
    )

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> Any:
        if value is None or isinstance(value, list):
            return value
        if isinstance(value, str):
            stripped_value = value.strip()
            if not stripped_value:
                return []
            if stripped_value.startswith("["):
                return json.loads(stripped_value)
            return [origin.strip() for origin in stripped_value.split(",") if origin.strip()]
        return value

    @field_validator("cors_origin_regex", mode="before")
    @classmethod
    def normalize_cors_origin_regex(cls, value: Any) -> Optional[str]:
        if value is None:
            return None
        if isinstance(value, str):
            stripped_value = value.strip()
            return stripped_value or None
        return value

    @field_validator("compliance_allowed_regions", mode="before")
    @classmethod
    def parse_compliance_allowed_regions(cls, value: Any) -> Dict[str, List[str]]:
        if value is None:
            return {}
        if isinstance(value, dict):
            return {
                str(provider).strip().upper(): [str(region).strip() for region in regions if str(region).strip()]
                for provider, regions in value.items()
                if str(provider).strip()
            }
        if isinstance(value, str):
            stripped_value = value.strip()
            if not stripped_value:
                return {}
            parsed = json.loads(stripped_value)
            if isinstance(parsed, dict):
                return {
                    str(provider).strip().upper(): [str(region).strip() for region in regions if str(region).strip()]
                    for provider, regions in parsed.items()
                    if str(provider).strip()
                }
        return {}

    @field_validator("dashboard_display_currency_code", mode="before")
    @classmethod
    def normalize_dashboard_display_currency_code(cls, value: Any) -> str:
        if value is None:
            return "USD"
        if isinstance(value, str):
            stripped_value = value.strip().upper()
            return stripped_value or "USD"
        return "USD"

    @field_validator("currency_rates_to_usd", mode="before")
    @classmethod
    def parse_currency_rates_to_usd(cls, value: Any) -> Dict[str, float]:
        default_rates = {
            "USD": 1.0,
            "SGD": 0.7850,
            "EUR": 1.08,
            "GBP": 1.27,
            "INR": 0.012,
            "JPY": 0.0067,
            "AUD": 0.66,
            "CAD": 0.74,
            "CHF": 1.11,
            "CNY": 0.14,
            "AED": 0.2723,
            "SAR": 0.2666,
        }
        if value is None:
            return default_rates
        if isinstance(value, dict):
            parsed_items = {
                str(currency).strip().upper(): float(rate)
                for currency, rate in value.items()
                if str(currency).strip()
            }
            parsed_items.setdefault("USD", 1.0)
            return parsed_items
        if isinstance(value, str):
            stripped_value = value.strip()
            if not stripped_value:
                return default_rates
            parsed = json.loads(stripped_value)
            if isinstance(parsed, dict):
                parsed_items = {
                    str(currency).strip().upper(): float(rate)
                    for currency, rate in parsed.items()
                    if str(currency).strip()
                }
                parsed_items.setdefault("USD", 1.0)
                return parsed_items
        return default_rates

    @field_validator("credential_encryption_key_id", mode="before")
    @classmethod
    def normalize_credential_encryption_key_id(cls, value: Any) -> str:
        if value is None:
            return "v1"
        if isinstance(value, str):
            stripped_value = value.strip()
            return stripped_value or "v1"
        return "v1"

    @field_validator("credential_encryption_previous_keys", mode="before")
    @classmethod
    def parse_credential_encryption_previous_keys(cls, value: Any) -> Dict[str, str]:
        if value is None:
            return {}
        if isinstance(value, dict):
            return {
                str(key).strip(): str(secret).strip()
                for key, secret in value.items()
                if str(key).strip() and str(secret).strip()
            }
        if isinstance(value, str):
            stripped_value = value.strip()
            if not stripped_value:
                return {}
            parsed = json.loads(stripped_value)
            if isinstance(parsed, dict):
                return {
                    str(key).strip(): str(secret).strip()
                    for key, secret in parsed.items()
                    if str(key).strip() and str(secret).strip()
                }
        return {}


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
