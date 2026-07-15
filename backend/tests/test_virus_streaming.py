from pathlib import Path

from app import virus


def test_clamav_receives_stream_instead_of_worker_path(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "upload.bin"
    source.write_bytes(b"safe file contents")
    captured: dict[str, bytes] = {}

    class FakeScanner:
        def ping(self) -> str:
            return "PONG"

        def instream(self, stream):
            captured["contents"] = stream.read()
            return None

    monkeypatch.setattr(virus.settings, "virus_scan_enabled", True)
    monkeypatch.setattr(virus.clamd, "ClamdNetworkSocket", lambda **_kwargs: FakeScanner())

    assert virus.scan_file(source) == "clean"
    assert captured["contents"] == b"safe file contents"
