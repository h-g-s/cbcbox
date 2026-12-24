"""Tests for preparing the NSIS installer payload."""

import importlib.util
import os
import zipfile
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import pytest

spec = importlib.util.spec_from_file_location(
    "package_windows",
    Path(__file__).resolve().parents[1] / ".github/scripts/package_windows.py",
)
packaging = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packaging)


def create_archive(path, extra=None):
    files = {
        "generic/bin/cbc.exe": "generic",
        "haswell/bin/cbc.exe": "haswell",
        "licenses/NOTICE.md": "notice",
        "generic/share/doc/cbcbox/cbc-parameters.pdf": "PDF",
        "generic/lib/price$test.dll": "library",
    }
    if extra:
        files.update(extra)
    with ZipFile(path, "w") as archive:
        for name, value in files.items():
            raw_name = "cbcbox-windows-x86_64/" + name
            info = ZipInfo(raw_name)
            info.filename = raw_name
            archive.writestr(info, value)


def test_installer_uninstall_manifest_only_removes_shipped_files(tmp_path):
    archive = tmp_path / "bundle.zip"
    create_archive(archive)
    bundle = packaging.extract_bundle(archive, tmp_path / "extract")
    manifest = tmp_path / "uninstall.nsh"
    packaging.write_uninstall_list(bundle, manifest)
    lines = manifest.read_text().splitlines()
    assert '  Delete "$INSTDIR\\generic\\lib\\price$$test.dll"' in lines
    assert '  Delete "$INSTDIR\\generic\\bin\\cbc.exe"' in lines
    assert '  RMDir "$INSTDIR\\generic\\bin"' in lines
    assert all("/r" not in line for line in lines)


@pytest.mark.parametrize("name", ["../outside", "generic/../../outside", r"generic\outside"])
def test_installer_rejects_unsafe_archive_paths(tmp_path, name):
    archive = tmp_path / "bundle.zip"
    create_archive(archive, {name: "bad"})
    with pytest.raises(ValueError, match="Invalid archive member"):
        packaging.extract_bundle(archive, tmp_path / "extract")


def test_installer_rejects_backslashes_normalized_by_windows(tmp_path, monkeypatch):
    archive = tmp_path / "bundle.zip"
    create_archive(archive, {r"generic\outside": "bad"})
    with monkeypatch.context() as context:
        context.setattr(zipfile.os, "sep", "\\")
        with ZipFile(archive) as source:
            member = source.infolist()[-1]
            assert "\\" not in member.filename
            assert "\\" in member.orig_filename
        with pytest.raises(ValueError, match="Invalid archive member"):
            packaging.extract_bundle(archive, tmp_path / "extract")


def test_installer_requires_reference(tmp_path):
    archive = tmp_path / "bundle.zip"
    with ZipFile(archive, "w") as zipped:
        for name in ("generic/bin/cbc.exe", "haswell/bin/cbc.exe", "licenses/NOTICE.md"):
            zipped.writestr("cbcbox-windows-x86_64/" + name, "data")
    with pytest.raises(RuntimeError, match="parameter"):
        packaging.extract_bundle(archive, tmp_path / "extract")


def test_installer_passes_native_payload_glob_to_nsis(tmp_path, monkeypatch):
    archive = tmp_path / "bundle.zip"
    create_archive(archive)
    calls = []

    def run(command, *, check):
        assert check
        calls.append(command)
        output = next(arg.split("=", 1)[1] for arg in command
                      if arg.startswith("-DOUTPUT_FILE="))
        Path(output).touch()

    monkeypatch.setattr(packaging, "find_makensis", lambda: "makensis")
    monkeypatch.setattr(packaging.subprocess, "run", run)
    packaging.build(archive, tmp_path / "output")

    definition = next(arg for arg in calls[0] if arg.startswith("-DPAYLOAD_GLOB="))
    assert definition.endswith(f"cbcbox-windows-x86_64{os.sep}*")
    script = Path(calls[0][-1]).read_text()
    assert 'File /r "${PAYLOAD_GLOB}"' in script
