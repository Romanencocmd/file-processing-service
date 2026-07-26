from functools import lru_cache
from typing import Literal

from pydantic import EmailStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FILEFLOW_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "FileFlow"
    api_prefix: str = "/api/v1"

    database_url: str = "postgresql+psycopg://fileflow:fileflow@127.0.0.1:5432/fileflow"
    redis_url: str = "redis://127.0.0.1:6379/0"

    jwt_secret: str = "development-only-jwt-secret-change-me-now"
    jwt_issuer: str = "fileflow-api"
    jwt_audience: str = "fileflow-client"
    jwt_ttl_minutes: int = 30

    frontend_url: str = "http://127.0.0.1:5173"
    email_verification_ttl_minutes: int = 30
    smtp_host: str | None = None
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_security: Literal["none", "starttls", "tls"] = "none"
    smtp_from_email: EmailStr = "no-reply@example.com"
    smtp_timeout_seconds: int = 10

    turnstile_secret_key: str = "1x0000000000000000000000000000000AA"
    turnstile_expected_hostname: str | None = None
    turnstile_timeout_seconds: int = 5

    s3_endpoint_url: str | None = "http://127.0.0.1:9000"
    s3_public_endpoint_url: str | None = "http://127.0.0.1:9000"
    s3_region: str = "us-east-1"
    s3_access_key: str = "fileflow"
    s3_secret_key: str = "dev-minio-password"
    s3_bucket: str = "fileflow-private"

    clamav_host: str = "127.0.0.1"
    clamav_port: int = 3310
    virus_scan_enabled: bool = False

    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    allowed_hosts: str = "127.0.0.1,localhost"
    max_upload_bytes: int = 25 * 1024 * 1024
    download_ttl_seconds: int = 900
    auto_create_schema: bool = True

    @field_validator("max_upload_bytes")
    @classmethod
    def validate_upload_size(cls, value: int) -> int:
        if value < 1 or value > 250 * 1024 * 1024:
            raise ValueError("max_upload_bytes must be between 1 byte and 250 MiB")
        return value

    @field_validator("jwt_ttl_minutes")
    @classmethod
    def validate_jwt_ttl(cls, value: int) -> int:
        if value < 5 or value > 24 * 60:
            raise ValueError("jwt_ttl_minutes must be between 5 and 1440")
        return value

    @field_validator("download_ttl_seconds")
    @classmethod
    def validate_download_ttl(cls, value: int) -> int:
        if value < 60 or value > 60 * 60:
            raise ValueError("download_ttl_seconds must be between 60 and 3600")
        return value

    @field_validator("email_verification_ttl_minutes")
    @classmethod
    def validate_email_verification_ttl(cls, value: int) -> int:
        if value < 10 or value > 24 * 60:
            raise ValueError("email_verification_ttl_minutes must be between 10 and 1440")
        return value

    @field_validator("smtp_port")
    @classmethod
    def validate_smtp_port(cls, value: int) -> int:
        if value < 1 or value > 65535:
            raise ValueError("smtp_port must be between 1 and 65535")
        return value

    @field_validator("smtp_timeout_seconds", "turnstile_timeout_seconds")
    @classmethod
    def validate_service_timeout(cls, value: int) -> int:
        if value < 1 or value > 30:
            raise ValueError("service timeouts must be between 1 and 30 seconds")
        return value

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.env in {"staging", "production"}:
            if len(self.jwt_secret.encode()) < 32 or self.jwt_secret.startswith(("development-", "replace-")):
                raise ValueError("FILEFLOW_JWT_SECRET must be a unique secret with at least 32 bytes")
            if self.s3_secret_key in {"dev-minio-password", "replace-with-a-strong-minio-password"}:
                raise ValueError("FILEFLOW_S3_SECRET_KEY cannot use a development value")
            if self.auto_create_schema:
                raise ValueError("FILEFLOW_AUTO_CREATE_SCHEMA must be disabled")
            if not self.virus_scan_enabled:
                raise ValueError("FILEFLOW_VIRUS_SCAN_ENABLED must be enabled")
            if "*" in self.allowed_host_list or "*" in self.cors_origin_list:
                raise ValueError("Wildcard hosts and CORS origins are not allowed")
            if any(not origin.startswith("https://") for origin in self.cors_origin_list):
                raise ValueError("Production CORS origins must use HTTPS")
            if not self.frontend_url.startswith("https://"):
                raise ValueError("FILEFLOW_FRONTEND_URL must use HTTPS")
            if not self.smtp_host or self.smtp_security == "none":
                raise ValueError("Production SMTP must use an encrypted connection")
            if not self.smtp_username or not self.smtp_password:
                raise ValueError("Production SMTP credentials are required")
            if self.turnstile_secret_key.startswith(("1x000000", "2x000000", "3x000000")):
                raise ValueError("Production cannot use a Turnstile test secret")
            if not self.turnstile_expected_hostname:
                raise ValueError("FILEFLOW_TURNSTILE_EXPECTED_HOSTNAME is required")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def allowed_host_list(self) -> list[str]:
        return [item.strip() for item in self.allowed_hosts.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
