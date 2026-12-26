"""Tests for MSYS2 source package identity checks."""

import importlib.util
import json
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location(
    "capture_msys_sources",
    Path(__file__).resolve().parents[1] / ".github/scripts/capture_msys_sources.py",
)
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)


def test_source_package_identity_and_archive_metadata():
    desc = "%NAME%\nmingw-w64-ucrt-x86_64-libquadmath\n\n%BASE%\nmingw-w64-gcc\n\n%VERSION%\n16.2.0-8\n"
    base, version = capture.source_package(capture.parse_pacman_desc(desc))
    info = ("pkgbase = mingw-w64-gcc\n\tpkgver = 16.2.0\n\tpkgrel = 8\n"
            "pkgname = mingw-w64-ucrt-x86_64-libquadmath\n")
    capture.validate_srcinfo(info, base, version, "mingw-w64-ucrt-x86_64-libquadmath")
    with pytest.raises(ValueError, match="does not describe"):
        capture.validate_srcinfo(info, base, "16.2.0-9", "mingw-w64-ucrt-x86_64-libquadmath")
    with pytest.raises(ValueError, match="does not describe"):
        capture.validate_srcinfo(info, base, version, "another-package")


@pytest.mark.parametrize("fields", [
    {},
    {"BASE": ["../unsafe"], "VERSION": ["1-1"]},
    {"BASE": ["safe"], "VERSION": ["1-1", "2-1"]},
])
def test_rejects_missing_or_unsafe_source_package_identity(fields):
    with pytest.raises(ValueError):
        capture.source_package(fields)


def test_capture_maps_runtime_to_verified_source(tmp_path, monkeypatch):
    root = tmp_path / "msys"
    system_bin = root / "ucrt64/bin"
    system_bin.mkdir(parents=True)
    (system_bin / "libquadmath-0.dll").write_bytes(b"runtime")
    dist = tmp_path / "dist/bin"
    dist.mkdir(parents=True)
    (dist / "libquadmath-0.dll").write_bytes(b"runtime")
    (dist / "libCbc-0.dll").write_bytes(b"cbc")
    package = "mingw-w64-ucrt-x86_64-libquadmath"
    desc = root / "var/lib/pacman/local" / f"{package}-16.2.0-8/desc"
    desc.parent.mkdir(parents=True)
    desc.write_text("%BASE%\nmingw-w64-gcc\n\n%VERSION%\n16.2.0-8\n")
    info = ("pkgbase = mingw-w64-gcc\n\tpkgver = 16.2.0\n\tpkgrel = 8\n"
            f"pkgname = {package}\n")

    def fake_msys(command, *args):
        if command.startswith("pacman -Qoq"):
            return package
        if command.startswith("pacman -Q "):
            return f"{package} 16.2.0-8"
        if command.startswith("tar "):
            return info
        return ""

    def fake_download(args, *, check):
        assert check
        Path(args[args.index("--output") + 1]).write_bytes(b"archive")

    monkeypatch.setattr(capture, "MSYS_ROOT", root)
    monkeypatch.setattr(capture, "SYSTEM_BIN", system_bin)
    monkeypatch.setattr(capture, "msys", fake_msys)
    monkeypatch.setattr(capture, "msys_path", str)
    monkeypatch.setattr(capture.subprocess, "run", fake_download)
    output = tmp_path / "sources"
    capture.capture(dist.parent, output)
    result = json.loads((output / "manifest.json").read_text())
    assert result[0]["archive"] == "mingw-w64-gcc-16.2.0-8.src.tar.zst"
    assert "libquadmath-0.dll" in result[0]["packages"][package]


def test_capture_rejects_unknown_bundled_dll(tmp_path, monkeypatch):
    dist = tmp_path / "dist/bin"
    dist.mkdir(parents=True)
    (dist / "unknown.dll").write_bytes(b"unknown")
    monkeypatch.setattr(capture, "SYSTEM_BIN", tmp_path / "system")
    with pytest.raises(RuntimeError, match="Unknown bundled DLL"):
        capture.capture(dist.parent, tmp_path / "sources")


def test_capture_rejects_a_runtime_different_from_the_installed_package(tmp_path, monkeypatch):
    dist = tmp_path / "dist/bin"
    dist.mkdir(parents=True)
    (dist / "libquadmath-0.dll").write_bytes(b"bundled")
    system_bin = tmp_path / "system"
    system_bin.mkdir()
    (system_bin / "libquadmath-0.dll").write_bytes(b"installed")
    monkeypatch.setattr(capture, "SYSTEM_BIN", system_bin)
    with pytest.raises(RuntimeError, match="differs"):
        capture.capture(dist.parent, tmp_path / "sources")
