import importlib.util
import json
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location(
    "capture_rpm_sources",
    Path(__file__).resolve().parents[1] / ".github/scripts/capture_rpm_sources.py",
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


@pytest.mark.parametrize("distribution", ["centos7", "alma8"])
def test_capture_records_verified_source(tmp_path, monkeypatch, distribution):
    profile = dict(capture.PROFILES[distribution], key_sha256=sha256_key())
    monkeypatch.setitem(capture.PROFILES, distribution, profile)

    def download(url, target):
        target.write_bytes(b"key" if url == profile["key_url"] else b"rpm")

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
    output = tmp_path / "output"
    capture.capture(metadata(tmp_path), output, distribution)
    item = json.loads((output / "manifest.json").read_text())[0]
    assert item["sha256"] == capture.hashlib.sha256(b"rpm").hexdigest()
    assert item["distribution"] == distribution
    assert "libquadmath.so.0" in item["bundled_libraries"]


def sha256_key():
    return capture.hashlib.sha256(b"key").hexdigest()


def test_capture_rejects_unsafe_source_name(tmp_path):
    with pytest.raises(ValueError, match="Invalid source RPM name"):
        capture.capture(metadata(tmp_path, "../../evil.src.rpm"), tmp_path / "output", "alma8")


def test_capture_rejects_untrusted_key(tmp_path, monkeypatch):
    monkeypatch.setattr(capture, "download", lambda url, target: target.write_bytes(b"bad"))
    with pytest.raises(RuntimeError, match="signing key"):
        capture.capture(metadata(tmp_path), tmp_path / "output", "centos7")


@pytest.mark.parametrize("signature", ["DIGESTS OK", "Header Signature: NOT OK"])
def test_capture_rejects_unsigned_source(tmp_path, monkeypatch, signature):
    monkeypatch.setattr(capture, "download", lambda url, target: target.write_bytes(b"key"))
    monkeypatch.setitem(capture.PROFILES, "centos7",
                        dict(capture.PROFILES["centos7"], key_sha256=sha256_key()))
    monkeypatch.setattr(capture, "rpm", lambda db, *args: signature)
    with pytest.raises(RuntimeError, match="No valid RPM signature"):
        capture.capture(metadata(tmp_path), tmp_path / "output", "centos7")
