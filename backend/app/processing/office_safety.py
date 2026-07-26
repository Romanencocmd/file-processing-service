from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile, is_zipfile

MAX_ARCHIVE_ENTRIES = 5_000
MAX_ARCHIVE_MEMBER_BYTES = 25 * 1024 * 1024
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_COMPRESSION_RATIO = 200


def validate_office_archive(source: Path, required_member: str) -> dict:
    """Reject malformed, encrypted, macro-enabled, or suspicious Office archives."""
    if not is_zipfile(source):
        raise ValueError("Office file is not a valid ZIP-based document")

    try:
        with ZipFile(source) as archive:
            members = archive.infolist()
            if not members or len(members) > MAX_ARCHIVE_ENTRIES:
                raise ValueError("Office file contains an unsafe number of archive entries")

            names: set[str] = set()
            total_uncompressed = 0
            for member in members:
                normalized_name = member.filename.replace("\\", "/")
                path = PurePosixPath(normalized_name)
                if path.is_absolute() or ".." in path.parts:
                    raise ValueError("Office file contains an unsafe archive path")
                if member.flag_bits & 0x1:
                    raise ValueError("Encrypted Office files are not supported")
                if normalized_name.casefold().endswith("vbaproject.bin"):
                    raise ValueError("Macro-enabled Office files are not supported")
                if member.file_size > MAX_ARCHIVE_MEMBER_BYTES:
                    raise ValueError("Office file contains an oversized archive entry")
                if (
                    member.compress_size > 0
                    and member.file_size / member.compress_size > MAX_COMPRESSION_RATIO
                ):
                    raise ValueError("Office file contains a suspicious compression ratio")
                total_uncompressed += member.file_size
                if total_uncompressed > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                    raise ValueError("Office file expands beyond the safe processing limit")
                names.add(normalized_name)

            required = {"[Content_Types].xml", required_member}
            if not required.issubset(names):
                raise ValueError("Office file is missing required document data")
    except BadZipFile as exc:
        raise ValueError("Office file is not a valid ZIP-based document") from exc

    return {
        "archive_entries": len(members),
        "uncompressed_bytes": total_uncompressed,
    }
