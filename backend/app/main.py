import hashlib
import logging
import re
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from redis import Redis
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from starlette.middleware.base import BaseHTTPMiddleware

from .config import settings
from .db import Base, engine
from .dependencies import CurrentUser, DbSession
from .models import FileAsset, Notification, User
from .schemas import (
    DownloadLinkResponse,
    FileListResponse,
    FileResponse,
    HealthResponse,
    LoginRequest,
    NotificationResponse,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from .security import DUMMY_PASSWORD_HASH, create_access_token, hash_password, verify_password
from .storage import storage
from .tasks import process_file_task

logger = logging.getLogger(__name__)
ALLOWED_FILES = {
    ".jpg": ("image", "image/jpeg"),
    ".jpeg": ("image", "image/jpeg"),
    ".png": ("image", "image/png"),
    ".webp": ("image", "image/webp"),
    ".pdf": ("pdf", "application/pdf"),
    ".csv": ("csv", "text/csv"),
}
SAFE_FILENAME = re.compile(r"[^A-Za-z0-9._ -]+")


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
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
    await run_in_threadpool(storage.ensure_bucket)
    yield


app = FastAPI(
    title="FileFlow API",
    version="0.1.0",
    description="Authenticated asynchronous file validation and transformation.",
    lifespan=lifespan,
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
    return {"service": settings.app_name, "docs": "/docs", "health": "/health/ready"}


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


@app.post(f"{settings.api_prefix}/auth/register", response_model=TokenResponse, status_code=201)
def register(payload: RegisterRequest, db: DbSession) -> TokenResponse:
    email = payload.email.lower()
    try:
        password_hash = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    user = User(email=email, password_hash=password_hash)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists") from None
    db.refresh(user)
    token, expires_in = create_access_token(user.id)
    return TokenResponse(access_token=token, expires_in=expires_in, user=UserResponse.model_validate(user))


@app.post(f"{settings.api_prefix}/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: DbSession) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    password_matches = verify_password(payload.password, user.password_hash if user else DUMMY_PASSWORD_HASH)
    if user is None or not password_matches:
        raise HTTPException(
            status_code=401, detail="Invalid email or password", headers={"WWW-Authenticate": "Bearer"}
        )
    token, expires_in = create_access_token(user.id)
    return TokenResponse(access_token=token, expires_in=expires_in, user=UserResponse.model_validate(user))


@app.get(f"{settings.api_prefix}/auth/me", response_model=UserResponse)
def me(user: CurrentUser) -> User:
    return user


def _safe_original_name(filename: str | None) -> tuple[str, str, str]:
    raw = (filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    safe = SAFE_FILENAME.sub("_", raw)[:255]
    suffix = Path(safe).suffix.lower()
    if not safe or suffix not in ALLOWED_FILES:
        raise HTTPException(status_code=415, detail="Supported formats are JPEG, PNG, WebP, PDF, and CSV")
    kind, content_type = ALLOWED_FILES[suffix]
    return safe, kind, content_type


@app.post(f"{settings.api_prefix}/files", response_model=FileResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_file(
    user: CurrentUser,
    db: DbSession,
    file: Annotated[UploadFile, File(description="JPEG, PNG, WebP, PDF, or CSV")],
) -> FileAsset:
    original_name, kind, content_type = _safe_original_name(file.filename)
    digest = hashlib.sha256()
    size = 0
    while chunk := await file.read(1024 * 1024):
        size += len(chunk)
        if size > settings.max_upload_bytes:
            raise HTTPException(status_code=413, detail="File exceeds the configured upload limit")
        digest.update(chunk)
    if size == 0:
        raise HTTPException(status_code=422, detail="File cannot be empty")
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
        asset.error_message = "The processing queue is temporarily unavailable. Retry this file later."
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
        asset.error_message = "The processing queue is temporarily unavailable."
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
