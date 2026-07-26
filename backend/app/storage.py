from pathlib import Path
from typing import BinaryIO
from urllib.parse import quote

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from .config import settings


class ObjectStorage:
    def __init__(self) -> None:
        common = {
            "service_name": "s3",
            "aws_access_key_id": settings.s3_access_key,
            "aws_secret_access_key": settings.s3_secret_key,
            "region_name": settings.s3_region,
            "config": Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                connect_timeout=3,
                read_timeout=30,
                retries={"max_attempts": 3, "mode": "standard"},
            ),
        }
        self.client = boto3.client(endpoint_url=settings.s3_endpoint_url or None, **common)
        self.public_client = boto3.client(
            endpoint_url=settings.s3_public_endpoint_url or settings.s3_endpoint_url or None,
            **common,
        )
        self.bucket = settings.s3_bucket

    def ensure_bucket(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code not in {"404", "NoSuchBucket", "NotFound"}:
                raise
            args: dict = {"Bucket": self.bucket}
            if settings.s3_region != "us-east-1":
                args["CreateBucketConfiguration"] = {"LocationConstraint": settings.s3_region}
            self.client.create_bucket(**args)

    def upload_fileobj(self, source: BinaryIO, object_key: str, content_type: str) -> None:
        self.client.upload_fileobj(
            source,
            self.bucket,
            object_key,
            ExtraArgs={"ContentType": content_type, "CacheControl": "private, no-store"},
        )

    def upload_path(self, path: Path, object_key: str, content_type: str) -> None:
        self.client.upload_file(
            str(path),
            self.bucket,
            object_key,
            ExtraArgs={"ContentType": content_type, "CacheControl": "private, no-store"},
        )

    def download_path(self, object_key: str, path: Path) -> None:
        self.client.download_file(self.bucket, object_key, str(path))

    def delete(self, object_key: str | None) -> None:
        if object_key:
            self.client.delete_object(Bucket=self.bucket, Key=object_key)

    def presigned_download(self, object_key: str, filename: str) -> str:
        disposition = f"attachment; filename*=UTF-8''{quote(filename)}"
        return self.public_client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": object_key,
                "ResponseContentDisposition": disposition,
            },
            ExpiresIn=settings.download_ttl_seconds,
        )


storage = ObjectStorage()
