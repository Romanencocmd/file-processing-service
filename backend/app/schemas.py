from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RegisterRequest(StrictModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    captcha_token: str = Field(min_length=1, max_length=2048)


class LoginRequest(StrictModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    captcha_token: str = Field(min_length=1, max_length=2048)


class ResendVerificationRequest(StrictModel):
    email: EmailStr
    captcha_token: str = Field(min_length=1, max_length=2048)


class VerifyEmailRequest(StrictModel):
    token: str = Field(min_length=32, max_length=2048)


class MessageResponse(StrictModel):
    message: str


class RegistrationResponse(MessageResponse):
    email: EmailStr


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: EmailStr
    email_verified_at: datetime | None
    created_at: datetime


class TokenResponse(StrictModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserResponse


class FileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    original_name: str
    content_type: str
    size_bytes: int
    checksum_sha256: str
    processing_kind: str
    target_format: str
    status: str
    progress: int
    virus_scan_status: str
    result_name: str | None
    result_content_type: str | None
    result_metadata: dict | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class FileListResponse(StrictModel):
    items: list[FileResponse]
    total: int
    limit: int
    offset: int


class DownloadLinkResponse(StrictModel):
    url: str
    expires_in: int
    filename: str


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    file_id: UUID | None
    level: str
    message: str
    created_at: datetime
    read_at: datetime | None


class HealthResponse(StrictModel):
    status: str
