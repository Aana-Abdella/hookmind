from functools import lru_cache
from typing import Annotated, List

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Secrets that must never be used in production.
_KNOWN_WEAK_SECRETS: frozenset[str] = frozenset(
    {
        "",
        "change-me-to-a-random-64-char-string",
        "change-me-to-another-random-64-char-string",
        "change-me-super-secret-key-min-32-chars",
        "change-me-super-secret-refresh-key-32",
        "your-super-secret-jwt-key-min64-chars-long",
        "your-super-secret-refresh-jwt-key-min64-chars-long",
        "dev-only-secret",
        "dev-only-refresh-secret",
        "test-secret-key-12345678901234567890",
        "test-refresh-secret-123456789012345",
    }
)

_MIN_SECRET_LENGTH = 32

# Well-known admin passwords that must never reach production.
_KNOWN_WEAK_ADMIN_PASSWORDS: frozenset[str] = frozenset(
    {
        "",
        "Admin@12345",
        "admin",
        "password",
        "changeme",
        "admin123",
        "admin@12345",
    }
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False)

    app_name: str = "FlowForge FastAPI"
    env: str = Field(default="development", alias="ENV")
    api_v1_prefix: str = "/api"
    backend_public_url: str = Field(default="http://localhost:4000", alias="BACKEND_PUBLIC_URL")
    frontend_public_url: str = Field(default="http://localhost:3000", alias="FRONTEND_PUBLIC_URL")

    database_url: str = Field(alias="DATABASE_URL")
    redis_url: str = Field(alias="REDIS_URL")

    jwt_secret: str = Field(alias="JWT_SECRET")
    jwt_refresh_secret: str = Field(alias="JWT_REFRESH_SECRET")
    oauth_credentials: dict[str, dict[str, str]] = Field(default_factory=dict, alias="OAUTH_CREDENTIALS")
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = "gpt-4o-mini"

    cors_origins: Annotated[List[str], NoDecode] = Field(
        default=["http://localhost:3000"], alias="CORS_ORIGINS"
    )

    auth_rate_limit: str = "10/minute"
    webhook_rate_limit: str = "60/minute"
    webhook_workflow_rate_limit: str = "300/minute"
    api_rate_limit: str = "120/minute"
    webhook_timestamp_tolerance_seconds: int = 300
    webhook_max_body_bytes: int = 1_048_576
    require_webhook_event_id: bool = True

    free_plan_limit: int = 100
    admin_seed_email: str = "admin@example.com"
    # No default: operator must set ADMIN_SEED_PASSWORD explicitly.
    # Startup will crash with a clear message if it is blank or the well-known
    # placeholder, preventing a silently insecure bootstrap account.
    admin_seed_password: str = Field(alias="ADMIN_SEED_PASSWORD")
    # Encryption key for secret HTTP step header values stored at rest.
    # Required in non-test environments; header_crypto falls back to a fixed
    # test key when ENV=test so unit tests run without configuration.
    header_encryption_key: str = Field(default="", alias="HEADER_ENCRYPTION_KEY")

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | List[str]) -> List[str]:
        if isinstance(value, str):
            if not value:
                return []
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def reject_weak_jwt_secrets(self) -> "Settings":
        """Refuse to start in non-test environments with blank or placeholder secrets.

        This prevents silent token forgery that would occur if the app ran
        with an empty or well-known default signing key. Also rejects the
        well-known default admin password to prevent a silently insecure
        bootstrap account from reaching any shared or production deployment.
        """
        if self.env == "test":
            return self
        for name, value in (
            ("JWT_SECRET", self.jwt_secret),
            ("JWT_REFRESH_SECRET", self.jwt_refresh_secret),
        ):
            if value in _KNOWN_WEAK_SECRETS:
                raise ValueError(
                    f"{name} is blank or a placeholder. "
                    "Set a strong random value (>= 32 chars) before starting the server. "
                    "Generate one with: openssl rand -base64 48"
                )
            if len(value) < _MIN_SECRET_LENGTH:
                raise ValueError(
                    f"{name} is too short ({len(value)} chars). "
                    f"Minimum length is {_MIN_SECRET_LENGTH} characters."
                )
        if self.admin_seed_password in _KNOWN_WEAK_ADMIN_PASSWORDS:
            raise ValueError(
                "ADMIN_SEED_PASSWORD is blank or a well-known default. "
                "Set a strong unique password before starting the server."
            )
        if not self.header_encryption_key:
            raise ValueError(
                "HEADER_ENCRYPTION_KEY is not set. "
                "Set it to a strong random value (e.g. openssl rand -base64 32)."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
