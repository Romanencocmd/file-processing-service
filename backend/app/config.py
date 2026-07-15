from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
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

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.env in {"staging", "production"}:
            if len(self.jwt_secret.encode()) < 32 or self.jwt_secret.startswith(("development-", "replace-")):
                raise ValueError("FILEFLOW_JWT_SECRET must be a unique secret with at least 32 bytes")
            if self.s3_secret_key in {"dev-minio-password", "replace-with-a-strong-minio-password"}:
                raise ValueError("FILEFLOW_S3_SECRET_KEY cannot use a development value")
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
