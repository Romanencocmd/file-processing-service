import logging
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import select

from .celery_app import celery_app
from .db import SessionLocal
from .models import FileAsset, Notification
from .processing import ProcessingError, process_file
from .storage import storage
from .virus import VirusDetectedError, scan_file

logger = logging.getLogger(__name__)


def _update(file_id: str, **values: object) -> None:
    with SessionLocal() as db:
        asset = db.get(FileAsset, file_id)
        if asset is None:
            return
        for name, value in values.items():
            setattr(asset, name, value)
        db.commit()


def _notify(file_id: str, level: str, message: str) -> None:
    with SessionLocal() as db:
        asset = db.get(FileAsset, file_id)
        if asset is None:
            return
        db.add(Notification(user_id=asset.owner_id, file_id=asset.id, level=level, message=message))
        db.commit()


@celery_app.task(bind=True, name="fileflow.process_file")
def process_file_task(self, file_id: str) -> dict:
    with SessionLocal() as db:
        asset = db.scalar(select(FileAsset).where(FileAsset.id == file_id).with_for_update())
        if asset is None:
            return {"status": "missing"}
        if asset.status != "queued":
            return {"status": asset.status}
        asset.status = "processing"
        asset.progress = 5
        asset.celery_task_id = self.request.id
        snapshot = {
            "object_key": asset.object_key,
            "owner_id": asset.owner_id,
            "kind": asset.processing_kind,
            "target_format": asset.target_format,
            "original_name": asset.original_name,
        }
        db.commit()

    try:
        with TemporaryDirectory(prefix="fileflow-") as directory:
            workdir = Path(directory)
            source = workdir / "source"
            storage.download_path(snapshot["object_key"], source)
            _update(file_id, progress=20)

            scan_status = scan_file(source)
            _update(file_id, virus_scan_status=scan_status, progress=40)

            artifact = process_file(
                snapshot["kind"],
                source,
                workdir,
                snapshot["original_name"],
                snapshot["target_format"],
            )
            _update(file_id, progress=80)

            result_key = f"users/{snapshot['owner_id']}/processed/{file_id}/{artifact.filename}"
            storage.upload_path(artifact.path, result_key, artifact.content_type)
            _update(
                file_id,
                status="completed",
                progress=100,
                result_object_key=result_key,
                result_name=artifact.filename,
                result_content_type=artifact.content_type,
                result_metadata=artifact.metadata,
                error_message=None,
                completed_at=datetime.now(UTC),
            )
        _notify(
            file_id,
            "success",
            f"Conversion to {artifact.metadata['target_format'].upper()} "
            f"finished for {snapshot['original_name']}",
        )
        return {"status": "completed", "file_id": file_id}
    except VirusDetectedError as exc:
        try:
            storage.delete(snapshot["object_key"])
        except Exception:
            logger.exception("Could not delete infected object for file %s", file_id)
        _update(
            file_id,
            status="failed",
            progress=100,
            virus_scan_status="infected",
            error_message=str(exc),
            completed_at=datetime.now(UTC),
        )
        _notify(
            file_id, "error", f"Upload blocked because malware was detected in {snapshot['original_name']}"
        )
        return {"status": "infected", "file_id": file_id}
    except ProcessingError as exc:
        _update(
            file_id,
            status="failed",
            progress=100,
            error_message=str(exc),
            completed_at=datetime.now(UTC),
        )
        _notify(file_id, "warning", f"Processing failed for {snapshot['original_name']}: {exc}")
        return {"status": "failed", "file_id": file_id}
    except Exception:
        logger.exception("Unexpected processing failure for file %s", file_id)
        _update(
            file_id,
            status="failed",
            progress=100,
            error_message="Processing failed unexpectedly, retry later or contact support",
            completed_at=datetime.now(UTC),
        )
        _notify(file_id, "error", f"Processing failed unexpectedly for {snapshot['original_name']}")
        raise
