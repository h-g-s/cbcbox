import importlib.util
import json
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location(
    "capture_centos_sources",
    Path(__file__).resolve().parents[1] / ".github/scripts/capture_centos_sources.py",
)
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)


def metadata(tmp_path, filename="gcc-4.8.5-44.el7.src.rpm"):
    path = tmp_path / "packages.json"
    path.write_text(json.dumps({
        "libquadmath.so.0": {
            "sha256": "runtime-digest",
            "package": {"source_rpm": filename},
        }
    }))
    return path


def test_capture_records_verified_source(tmp_path, monkeypatch):
    def download(url, target):
        target.write_bytes(b"key" if url == capture.KEY_URL else b"rpm")

    def rpm(db, *args):
        if args[0] == "-Kv":
            return "Header V3 RSA/SHA256 Signature, key ID f4a80eb5: OK\n"
        if args[0] == "-qp":
            return "gcc-4.8.5-44.el7.src.rpm"
        if args[0] == "-qpl":
            return "gcc.spec\ngcc.tar.xz\n"
        return ""

    monkeypatch.setattr(capture, "download", download)
    monkeypatch.setattr(capture, "rpm", rpm)
    monkeypatch.setattr(capture, "KEY_SHA256", capture.hashlib.sha256(b"key").hexdigest())
    output = tmp_path / "output"
    capture.capture(metadata(tmp_path), output)
    item = json.loads((output / "manifest.json").read_text())[0]
    assert item["sha256"] == capture.hashlib.sha256(b"rpm").hexdigest()
    assert "libquadmath.so.0" in item["bundled_libraries"]


def test_capture_rejects_unsafe_source_name(tmp_path):
    with pytest.raises(ValueError, match="Invalid source RPM name"):
        capture.capture(metadata(tmp_path, "../../evil.src.rpm"), tmp_path / "output")


def test_capture_rejects_untrusted_key(tmp_path, monkeypatch):
    monkeypatch.setattr(capture, "download", lambda url, target: target.write_bytes(b"bad"))
    with pytest.raises(RuntimeError, match="signing key"):
        capture.capture(metadata(tmp_path), tmp_path / "output")


@pytest.mark.parametrize("signature", ["DIGESTS OK", "Header Signature: NOT OK"])
def test_capture_rejects_unsigned_source(tmp_path, monkeypatch, signature):
    monkeypatch.setattr(capture, "download", lambda url, target: target.write_bytes(b"key"))
    monkeypatch.setattr(capture, "KEY_SHA256", capture.hashlib.sha256(b"key").hexdigest())
    monkeypatch.setattr(capture, "rpm", lambda db, *args: signature)
    with pytest.raises(RuntimeError, match="No valid RPM signature"):
        capture.capture(metadata(tmp_path), tmp_path / "output")
