from pathlib import Path

import clamd

from .config import settings


class VirusDetectedError(ValueError):
    pass


def scan_file(path: Path) -> str:
    if not settings.virus_scan_enabled:
        return "skipped"
    scanner = clamd.ClamdNetworkSocket(
        host=settings.clamav_host,
        port=settings.clamav_port,
        timeout=30,
    )
    scanner.ping()
    with path.open("rb") as source:
        result = scanner.instream(source)
    if not result:
        return "clean"
    status, signature = next(iter(result.values()))
    if status == "FOUND":
        raise VirusDetectedError(f"Malware detected: {signature}")
    if status != "OK":
        raise RuntimeError("Virus scanner returned an unexpected result")
    return "clean"
