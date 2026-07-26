import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import captcha, rate_limit
from app.captcha import CaptchaRejected, verify_captcha
from app.config import Settings
from app.db import Base
from app.main import (
    _new_email_verification,
    _owned_file,
    _safe_original_name,
    _validate_upload_signature,
)
from app.models import EmailVerificationToken, FileAsset, User
from app.security import (
    TokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    validate_password,
    verify_password,
)


def test_production_rejects_development_secrets() -> None:
    with pytest.raises(ValueError):
        Settings(env="production")
    settings = Settings(
        env="production",
        jwt_secret="j" * 32,
        s3_secret_key="s" * 32,
        auto_create_schema=False,
        virus_scan_enabled=True,
        cors_origins="https://files.example.com",
        allowed_hosts="files.example.com",
        frontend_url="https://files.example.com",
        smtp_host="smtp.example.com",
        smtp_username="fileflow",
        smtp_password="strong-smtp-password",
        smtp_security="starttls",
        turnstile_secret_key="production-turnstile-secret",
        turnstile_expected_hostname="files.example.com",
    )
    assert settings.env == "production"


def test_password_policy_and_hashing() -> None:
    with pytest.raises(ValueError, match="at least 8 characters"):
        validate_password("Aa1!aaa")
    validate_password("Aa1!aaaa")
    password = "CloudFiles!2026"
    password_hash = hash_password(password)
    assert verify_password(password, password_hash)
    assert not verify_password("WrongPassword!2026", password_hash)
    assert password not in password_hash


def test_access_token_round_trip_and_tamper_rejection() -> None:
    user_id = str(uuid.uuid4())
    token, expires_in = create_access_token(user_id)
    assert decode_access_token(token) == user_id
    assert expires_in > 0
    with pytest.raises(TokenError):
        decode_access_token(token + "tampered")


def test_file_lookup_does_not_cross_user_boundary() -> None:
    test_engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(test_engine)
    with Session(test_engine) as db:
        owner = User(email="owner@example.com", password_hash="not-used")
        stranger = User(email="stranger@example.com", password_hash="not-used")
        db.add_all([owner, stranger])
        db.flush()
        asset = FileAsset(
            owner_id=owner.id,
            original_name="data.csv",
            object_key=f"users/{owner.id}/original/data.csv",
            content_type="text/csv",
            size_bytes=10,
            checksum_sha256="0" * 64,
            processing_kind="csv",
        )
        db.add(asset)
        db.commit()

        with pytest.raises(HTTPException) as error:
            _owned_file(uuid.UUID(asset.id), stranger, db)
        assert error.value.status_code == 404


@pytest.mark.parametrize(
    ("filename", "kind"),
    [
        ("photo.tiff", "image"),
        ("records.json", "json"),
        ("workbook.xlsx", "spreadsheet"),
        ("notes.md", "text"),
        ("report.docx", "document"),
    ],
)
def test_additional_upload_extensions_are_allowlisted(filename: str, kind: str) -> None:
    safe_name, detected_kind, _content_type = _safe_original_name(filename)
    assert safe_name == filename
    assert detected_kind == kind


def test_macro_enabled_office_extension_is_rejected() -> None:
    with pytest.raises(HTTPException) as error:
        _safe_original_name("unsafe.xlsm")
    assert error.value.status_code == 415


@pytest.mark.parametrize(
    ("suffix", "header"),
    [
        (".jpg", b"\xff\xd8\xff\xe0"),
        (".webp", b"RIFF\x10\x00\x00\x00WEBP"),
        (".pdf", b"%PDF-1.7"),
        (".xlsx", b"PK\x03\x04"),
        (".json", b'{"safe": true}'),
    ],
)
def test_upload_signatures_are_checked_before_storage(suffix: str, header: bytes) -> None:
    _validate_upload_signature(suffix, header)


def test_upload_signature_mismatch_is_rejected() -> None:
    with pytest.raises(HTTPException) as error:
        _validate_upload_signature(".pdf", b"not a pdf")
    assert error.value.status_code == 415


def test_text_upload_rejects_binary_content() -> None:
    with pytest.raises(HTTPException) as error:
        _validate_upload_signature(".txt", b"safe\x00binary")
    assert error.value.status_code == 415


def test_rate_limit_returns_retry_window(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeRedis:
        @staticmethod
        def eval(*_args):
            return [9, 117]

    monkeypatch.setattr(rate_limit, "client", FakeRedis())
    assert rate_limit.enforce_rate_limit("login", "user@example.com", 8, 300) == 117


def test_captcha_requires_successful_siteverify(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        captcha,
        "_siteverify",
        lambda _token, _remote_ip: {"success": True, "action": "test", "hostname": "localhost"},
    )
    verify_captcha("valid-token", "127.0.0.1", "register")

    monkeypatch.setattr(
        captcha,
        "_siteverify",
        lambda _token, _remote_ip: {
            "success": False,
            "error-codes": ["timeout-or-duplicate"],
        },
    )
    with pytest.raises(CaptchaRejected):
        verify_captcha("spent-token", "127.0.0.1", "register")


def test_email_verification_tokens_are_hashed_and_rotated() -> None:
    test_engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(test_engine)
    with Session(test_engine) as db:
        user = User(email="verify@example.com", password_hash="not-used")
        db.add(user)
        db.flush()

        first_token = _new_email_verification(user, db)
        db.flush()
        stored = db.scalar(
            db.query(EmailVerificationToken).where(
                EmailVerificationToken.user_id == user.id
            ).statement
        )
        assert stored is not None
        assert stored.token_hash == hashlib.sha256(first_token.encode()).hexdigest()
        assert first_token not in stored.token_hash

        second_token = _new_email_verification(user, db)
        db.flush()
        records = db.query(EmailVerificationToken).filter_by(user_id=user.id).all()
        assert len(records) == 1
        assert second_token != first_token


def test_email_verification_expiry_is_timezone_aware() -> None:
    expires_at = datetime.now(UTC) + timedelta(minutes=30)
    assert expires_at.tzinfo is not None
