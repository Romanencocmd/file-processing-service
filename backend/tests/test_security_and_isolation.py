import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import Base
from app.main import _owned_file
from app.models import FileAsset, User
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
    settings = Settings(env="production", jwt_secret="j" * 32, s3_secret_key="s" * 32)
    assert settings.env == "production"


def test_password_policy_and_hashing() -> None:
    with pytest.raises(ValueError):
        validate_password("too-short")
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
