import codecs
import hashlib
import logging
import re
import secrets
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from redis import Redis
from sqlalchemy import delete, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from starlette.middleware.base import BaseHTTPMiddleware

from .captcha import CaptchaRejected, CaptchaUnavailable, verify_captcha
from .config import settings
from .db import Base, engine
from .dependencies import CurrentUser, DbSession
from .email_service import EmailDeliveryError, send_verification_email
from .models import EmailVerificationToken, FileAsset, Notification, User
from .processing import ProcessingError, normalize_target_format
from .rate_limit import RateLimitUnavailable, enforce_rate_limit
from .schemas import (
    DownloadLinkResponse,
    FileListResponse,
    FileResponse,
    HealthResponse,
    LoginRequest,
    MessageResponse,
    NotificationResponse,
    RegisterRequest,
    RegistrationResponse,
    ResendVerificationRequest,
    TokenResponse,
    UserResponse,
    VerifyEmailRequest,
)
from .security import (
    DUMMY_PASSWORD_HASH,
    create_access_token,
    hash_password,
    password_needs_rehash,
    verify_password,
)
from .storage import storage
from .tasks import process_file_task

logger = logging.getLogger(__name__)
ALLOWED_FILES = {
    ".jpg": ("image", "image/jpeg"),
    ".jpeg": ("image", "image/jpeg"),
    ".png": ("image", "image/png"),
    ".webp": ("image", "image/webp"),
    ".gif": ("image", "image/gif"),
    ".bmp": ("image", "image/bmp"),
    ".tif": ("image", "image/tiff"),
    ".tiff": ("image", "image/tiff"),
    ".pdf": ("pdf", "application/pdf"),
    ".csv": ("csv", "text/csv"),
    ".json": ("json", "application/json"),
    ".xlsx": (
        "spreadsheet",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ),
    ".txt": ("text", "text/plain"),
    ".md": ("text", "text/markdown"),
    ".docx": (
        "document",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
}
SUPPORTED_FILE_MESSAGE = (
    "Supported formats are JPEG, PNG, WebP, GIF, BMP, TIFF, PDF, CSV, JSON, "
    "XLSX, TXT, Markdown, and DOCX"
)
SAFE_FILENAME = re.compile(r"[^A-Za-z0-9._ -]+")
ZIP_SIGNATURES = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
FILE_SIGNATURES = {
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".gif": (b"GIF87a", b"GIF89a"),
    ".bmp": (b"BM",),
    ".tif": (b"II*\x00", b"MM\x00*"),
    ".tiff": (b"II*\x00", b"MM\x00*"),
    ".pdf": (b"%PDF-",),
    ".xlsx": ZIP_SIGNATURES,
    ".docx": ZIP_SIGNATURES,
}
TEXT_EXTENSIONS = {".csv", ".json", ".txt", ".md"}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
        if settings.env in {"staging", "production"}:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["X-Request-Id"] = request.state.request_id
        return response


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        supplied = request.headers.get("X-Request-Id", "")
        request.state.request_id = (
            supplied if re.fullmatch(r"[A-Za-z0-9._-]{8,64}", supplied) else str(uuid.uuid4())
        )
        return await call_next(request)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.auto_create_schema:
        await run_in_threadpool(Base.metadata.create_all, engine)
        user_columns = await run_in_threadpool(
            lambda: {item["name"] for item in inspect(engine).get_columns("users")}
        )
        if "email_verified_at" not in user_columns:
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "ALTER TABLE users ADD COLUMN email_verified_at "
                        "TIMESTAMP WITH TIME ZONE"
                    )
                )
                connection.execute(
                    text(
                        "UPDATE users SET email_verified_at = CURRENT_TIMESTAMP "
                        "WHERE email_verified_at IS NULL"
                    )
                )
        columns = await run_in_threadpool(
            lambda: {item["name"] for item in inspect(engine).get_columns("file_assets")}
        )
        if "target_format" not in columns:
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "ALTER TABLE file_assets ADD COLUMN target_format "
                        "VARCHAR(16) NOT NULL DEFAULT 'auto'"
                    )
                )
    await run_in_threadpool(storage.ensure_bucket)
    yield


app = FastAPI(
    title="FileFlow API",
    version="0.1.0",
    description="Authenticated asynchronous file validation and transformation",
    lifespan=lifespan,
    docs_url=None if settings.env == "production" else "/docs",
    redoc_url=None,
)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestIdMiddleware)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_host_list)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Request-Id"],
)


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    logger.exception("Unhandled API error request_id=%s", request.state.request_id, exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected error occurred", "request_id": request.state.request_id},
    )


@app.get("/", include_in_schema=False)
def root() -> dict:
    return {
        "service": settings.app_name,
        "docs": None if settings.env == "production" else "/docs",
        "health": "/health/ready",
    }


@app.get("/health/live", response_model=HealthResponse)
def liveness() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get("/health/ready", response_model=HealthResponse)
def readiness(db: DbSession) -> HealthResponse:
    try:
        db.execute(text("SELECT 1"))
        storage.client.head_bucket(Bucket=settings.s3_bucket)
        Redis.from_url(settings.redis_url, socket_timeout=2).ping()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="A required service is unavailable") from exc
    return HealthResponse(status="ready")


def _rate_limit(scope: str, identity: str, limit: int, window_seconds: int) -> None:
    try:
        retry_after = enforce_rate_limit(scope, identity, limit, window_seconds)
    except RateLimitUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail="The security service is temporarily unavailable",
        ) from exc
    if retry_after is not None:
        raise HTTPException(
            status_code=429,
            detail="Too many requests, try again later",
            headers={"Retry-After": str(retry_after)},
        )


def _request_identity(request: Request, email: str) -> str:
    peer = request.client.host if request.client else "unknown"
    return f"{peer}|{email.casefold()}"


def _verify_captcha(payload_token: str, request: Request, action: str) -> None:
    remote_ip = request.client.host if request.client else None
    try:
        verify_captcha(payload_token, remote_ip, action)
    except CaptchaRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except CaptchaUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail="The security check is temporarily unavailable",
        ) from exc


def _new_email_verification(user: User, db: DbSession) -> str:
    db.execute(
        delete(EmailVerificationToken).where(EmailVerificationToken.user_id == user.id)
    )
    raw_token = secrets.token_urlsafe(32)
    db.add(
        EmailVerificationToken(
            user_id=user.id,
            token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
            expires_at=datetime.now(UTC)
            + timedelta(minutes=settings.email_verification_ttl_minutes),
        )
    )
    return raw_token


@app.post(
    f"{settings.api_prefix}/auth/register",
    response_model=RegistrationResponse,
    status_code=201,
)
def register(
    payload: RegisterRequest, request: Request, db: DbSession
) -> RegistrationResponse:
    email = payload.email.lower()
    _rate_limit("register", _request_identity(request, email), 5, 60 * 60)
    _verify_captcha(payload.captcha_token, request, "register")
    try:
        password_hash = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    user = User(email=email, password_hash=password_hash)
    db.add(user)
    try:
        db.flush()
        verification_token = _new_email_verification(user, db)
        db.flush()
        send_verification_email(email, verification_token)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists") from None
    except EmailDeliveryError as exc:
        db.rollback()
        logger.warning("Verification email delivery failed during registration")
        raise HTTPException(
            status_code=503,
            detail="The verification email could not be sent, try again later",
        ) from exc
    return RegistrationResponse(
        email=email,
        message="Check your inbox and verify your email before signing in",
    )


@app.post(f"{settings.api_prefix}/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: DbSession) -> TokenResponse:
    email = payload.email.lower()
    _rate_limit("login", _request_identity(request, email), 8, 5 * 60)
    _verify_captcha(payload.captcha_token, request, "login")
    user = db.scalar(select(User).where(User.email == email))
    password_matches = verify_password(payload.password, user.password_hash if user else DUMMY_PASSWORD_HASH)
    if user is None or not password_matches:
        raise HTTPException(
            status_code=401, detail="Invalid email or password", headers={"WWW-Authenticate": "Bearer"}
        )
    if user.email_verified_at is None:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "email_verification_required",
                "message": "Verify your email before signing in",
            },
        )
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)
        db.commit()
    token, expires_in = create_access_token(user.id)
    return TokenResponse(access_token=token, expires_in=expires_in, user=UserResponse.model_validate(user))


@app.post(
    f"{settings.api_prefix}/auth/verify-email",
    response_model=MessageResponse,
)
def verify_email(payload: VerifyEmailRequest, request: Request, db: DbSession) -> MessageResponse:
    peer = request.client.host if request.client else "unknown"
    token_hash = hashlib.sha256(payload.token.encode()).hexdigest()
    _rate_limit("verify_email", f"{peer}|{token_hash[:16]}", 5, 10 * 60)
    verification = db.scalar(
        select(EmailVerificationToken).where(
            EmailVerificationToken.token_hash == token_hash,
            EmailVerificationToken.used_at.is_(None),
        )
    )
    now = datetime.now(UTC)
    expires_at = verification.expires_at if verification else None
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if verification is None or expires_at is None or expires_at <= now:
        raise HTTPException(
            status_code=400,
            detail="This verification link is invalid or has expired",
        )
    verification.used_at = now
    verification.user.email_verified_at = now
    db.commit()
    return MessageResponse(message="Your email is verified, sign in to continue")


@app.post(
    f"{settings.api_prefix}/auth/resend-verification",
    response_model=MessageResponse,
)
def resend_verification(
    payload: ResendVerificationRequest, request: Request, db: DbSession
) -> MessageResponse:
    email = payload.email.lower()
    _rate_limit("resend_verification", _request_identity(request, email), 3, 15 * 60)
    _verify_captcha(payload.captcha_token, request, "resend")
    user = db.scalar(select(User).where(User.email == email))
    response = MessageResponse(
        message="If the account is awaiting verification, a new link has been sent"
    )
    if user is None or user.email_verified_at is not None:
        return response
    verification_token = _new_email_verification(user, db)
    try:
        db.flush()
        send_verification_email(email, verification_token)
        db.commit()
    except EmailDeliveryError as exc:
        db.rollback()
        logger.warning("Verification email delivery failed during resend")
        raise HTTPException(
            status_code=503,
            detail="The verification email could not be sent, try again later",
        ) from exc
    return response


@app.get(f"{settings.api_prefix}/auth/me", response_model=UserResponse)
def me(user: CurrentUser) -> User:
    return user


def _safe_original_name(filename: str | None) -> tuple[str, str, str]:
    raw = (filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    safe = SAFE_FILENAME.sub("_", raw)[:255]
    suffix = Path(safe).suffix.lower()
    if not safe or suffix not in ALLOWED_FILES:
        raise HTTPException(status_code=415, detail=SUPPORTED_FILE_MESSAGE)
    kind, content_type = ALLOWED_FILES[suffix]
    return safe, kind, content_type


def _validate_upload_signature(suffix: str, header: bytes) -> None:
    if suffix == ".webp":
        valid = len(header) >= 12 and header.startswith(b"RIFF") and header[8:12] == b"WEBP"
    elif suffix in TEXT_EXTENSIONS:
        if b"\x00" in header:
            valid = False
        else:
            try:
                decoder = codecs.getincrementaldecoder("utf-8-sig")(errors="strict")
                decoder.decode(header, final=False)
                valid = True
            except UnicodeDecodeError:
                valid = False
    else:
        valid = any(header.startswith(signature) for signature in FILE_SIGNATURES[suffix])
    if not valid:
        raise HTTPException(
            status_code=415,
            detail="File content does not match its extension",
        )


def _validate_content_length(request: Request) -> None:
    supplied = request.headers.get("content-length")
    if not supplied:
        return
    try:
        content_length = int(supplied)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid Content-Length header") from exc
    if content_length > settings.max_upload_bytes + 1024 * 1024:
        raise HTTPException(status_code=413, detail="Request exceeds the configured upload limit")


@app.post(f"{settings.api_prefix}/files", response_model=FileResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_file(
    request: Request,
    user: CurrentUser,
    db: DbSession,
    file: Annotated[
        UploadFile,
        File(
            description=(
                "JPEG, PNG, WebP, GIF, BMP, TIFF, PDF, CSV, JSON, XLSX, "
                "TXT, Markdown, or DOCX"
            )
        ),
    ],
    target_format: Annotated[
        Literal[
            "webp",
            "png",
            "jpeg",
            "gif",
            "bmp",
            "tiff",
            "pdf",
            "txt",
            "csv",
            "json",
            "xlsx",
            "docx",
        ]
        | None,
        Form(description="Requested conversion output"),
    ] = None,
) -> FileAsset:
    original_name, kind, content_type = _safe_original_name(file.filename)
    _rate_limit("upload", str(user.id), 30, 10 * 60)
    _validate_content_length(request)
    try:
        normalized_target = normalize_target_format(kind, target_format)
    except ProcessingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    digest = hashlib.sha256()
    size = 0
    header = bytearray()
    while chunk := await file.read(1024 * 1024):
        size += len(chunk)
        if size > settings.max_upload_bytes:
            raise HTTPException(status_code=413, detail="File exceeds the configured upload limit")
        digest.update(chunk)
        if len(header) < 8192:
            header.extend(chunk[: 8192 - len(header)])
    if size == 0:
        raise HTTPException(status_code=422, detail="File cannot be empty")
    _validate_upload_signature(Path(original_name).suffix.lower(), bytes(header))
    await file.seek(0)

    file_id = str(uuid.uuid4())
    suffix = Path(original_name).suffix.lower()
    object_key = f"users/{user.id}/original/{file_id}{suffix}"
    await run_in_threadpool(storage.upload_fileobj, file.file, object_key, content_type)

    asset = FileAsset(
        id=file_id,
        owner_id=user.id,
        original_name=original_name,
        object_key=object_key,
        content_type=content_type,
        size_bytes=size,
        checksum_sha256=digest.hexdigest(),
        processing_kind=kind,
        target_format=normalized_target,
        virus_scan_status="pending" if settings.virus_scan_enabled else "skipped",
    )
    db.add(asset)
    db.commit()
    try:
        task = process_file_task.delay(asset.id)
        asset.celery_task_id = task.id
        db.commit()
    except Exception as exc:
        asset.status = "failed"
        asset.error_message = "The processing queue is temporarily unavailable, retry this file later"
        db.add(Notification(user_id=user.id, file_id=asset.id, level="error", message=asset.error_message))
        db.commit()
        logger.exception("Could not enqueue file %s", asset.id)
        raise HTTPException(status_code=503, detail="Processing queue unavailable") from exc
    db.refresh(asset)
    return asset


@app.get(f"{settings.api_prefix}/files", response_model=FileListResponse)
def list_files(
    user: CurrentUser,
    db: DbSession,
    status_filter: Annotated[
        Literal["queued", "processing", "completed", "failed"] | None, Query(alias="status")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> FileListResponse:
    filters = [FileAsset.owner_id == user.id]
    if status_filter:
        filters.append(FileAsset.status == status_filter)
    total = db.scalar(select(func.count()).select_from(FileAsset).where(*filters)) or 0
    items = db.scalars(
        select(FileAsset).where(*filters).order_by(FileAsset.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return FileListResponse(
        items=[FileResponse.model_validate(item) for item in items], total=total, limit=limit, offset=offset
    )


def _owned_file(file_id: uuid.UUID, user: User, db) -> FileAsset:
    asset = db.scalar(select(FileAsset).where(FileAsset.id == str(file_id), FileAsset.owner_id == user.id))
    if asset is None:
        raise HTTPException(status_code=404, detail="File not found")
    return asset


@app.get(f"{settings.api_prefix}/files/{{file_id}}", response_model=FileResponse)
def get_file(file_id: uuid.UUID, user: CurrentUser, db: DbSession) -> FileAsset:
    return _owned_file(file_id, user, db)


@app.post(f"{settings.api_prefix}/files/{{file_id}}/retry", response_model=FileResponse, status_code=202)
def retry_file(file_id: uuid.UUID, user: CurrentUser, db: DbSession) -> FileAsset:
    _rate_limit("retry", str(user.id), 10, 10 * 60)
    asset = _owned_file(file_id, user, db)
    if asset.status != "failed" or asset.virus_scan_status == "infected":
        raise HTTPException(status_code=409, detail="Only non-infected failed files can be retried")
    asset.status = "queued"
    asset.progress = 0
    asset.error_message = None
    asset.completed_at = None
    db.commit()
    try:
        task = process_file_task.delay(asset.id)
    except Exception as exc:
        asset.status = "failed"
        asset.error_message = "The processing queue is temporarily unavailable"
        db.commit()
        raise HTTPException(status_code=503, detail="Processing queue unavailable") from exc
    asset.celery_task_id = task.id
    db.commit()
    db.refresh(asset)
    return asset


@app.get(f"{settings.api_prefix}/files/{{file_id}}/download", response_model=DownloadLinkResponse)
def create_download_link(
    file_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    variant: Annotated[Literal["original", "processed"], Query()] = "processed",
) -> DownloadLinkResponse:
    _rate_limit("download", str(user.id), 120, 60)
    asset = _owned_file(file_id, user, db)
    if asset.virus_scan_status not in {"clean", "skipped"}:
        raise HTTPException(status_code=409, detail="The file is not cleared for download")
    if variant == "processed":
        if asset.status != "completed" or not asset.result_object_key or not asset.result_name:
            raise HTTPException(status_code=409, detail="The processed file is not ready")
        key, filename = asset.result_object_key, asset.result_name
    else:
        key, filename = asset.object_key, asset.original_name
    url = storage.presigned_download(key, filename)
    return DownloadLinkResponse(url=url, expires_in=settings.download_ttl_seconds, filename=filename)


@app.delete(f"{settings.api_prefix}/files/{{file_id}}", status_code=204)
async def delete_file(file_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    _rate_limit("delete", str(user.id), 60, 10 * 60)
    asset = _owned_file(file_id, user, db)
    if asset.status == "processing":
        raise HTTPException(status_code=409, detail="A processing file cannot be deleted")
    await run_in_threadpool(storage.delete, asset.object_key)
    await run_in_threadpool(storage.delete, asset.result_object_key)
    db.delete(asset)
    db.commit()


@app.get(f"{settings.api_prefix}/notifications", response_model=list[NotificationResponse])
def list_notifications(
    user: CurrentUser,
    db: DbSession,
    unread_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> list[Notification]:
    filters = [Notification.user_id == user.id]
    if unread_only:
        filters.append(Notification.read_at.is_(None))
    return list(
        db.scalars(
            select(Notification).where(*filters).order_by(Notification.created_at.desc()).limit(limit)
        ).all()
    )


@app.post(
    f"{settings.api_prefix}/notifications/{{notification_id}}/read", response_model=NotificationResponse
)
def mark_notification_read(notification_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Notification:
    notification = db.scalar(
        select(Notification).where(Notification.id == str(notification_id), Notification.user_id == user.id)
    )
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    notification.read_at = notification.read_at or datetime.now(UTC)
    db.commit()
    db.refresh(notification)
    return notification
