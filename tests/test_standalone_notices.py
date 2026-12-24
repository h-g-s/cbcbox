"""Verify that standalone bundles retain the wheel's license notices."""

import importlib.util
import sys
import zipfile
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import pytest


spec = importlib.util.spec_from_file_location(
    "package_standalone",
    Path(__file__).resolve().parents[1] / ".github/scripts/package_standalone.py",
)
packaging = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packaging)


@pytest.mark.parametrize("prefix", ["", "cbcbox-1.data/purelib/"])
def test_standalone_keeps_license_notices(tmp_path, prefix):
    wheel = tmp_path / "cbcbox.whl"
    with ZipFile(wheel, "w") as archive:
        archive.writestr(prefix + "cbcbox/licenses/NOTICE.md", "third-party notices")
        archive.writestr(prefix + "cbcbox/licenses/GCC-runtime-exception.txt", "exception")
        archive.writestr(prefix + "cbcbox/cbc_dist/bin/cbc", "generic")
        archive.writestr(prefix + "cbcbox/cbc_dist/share/doc/cbcbox/sources.json", "{}")
        archive.writestr(prefix + "cbcbox/cbc_dist_debug/bin/cbc", "debug")
    root = tmp_path / "bundle"
    packaging.stage_wheel(wheel, root, {"cbc_dist": "generic"}, windows=True)

    assert (root / "licenses/NOTICE.md").read_text() == "third-party notices"
    assert (root / "licenses/GCC-runtime-exception.txt").read_text() == "exception"
    assert (root / "generic/bin/cbc").read_text() == "generic"
    assert (root / "generic/share/doc/cbcbox/sources.json").read_text() == "{}"
    assert not (root / "cbc_dist_debug").exists()


def test_standalone_rejects_notice_path_traversal(tmp_path):
    wheel = tmp_path / "cbcbox.whl"
    with ZipFile(wheel, "w") as archive:
        archive.writestr("cbcbox/licenses/../../outside", "bad")
    with pytest.raises(ValueError, match="Invalid wheel member"):
        packaging.stage_wheel(wheel, tmp_path / "bundle", {"cbc_dist": "generic"}, windows=True)
    assert not (tmp_path / "outside").exists()


def test_standalone_rejects_backslashes_normalized_by_windows(tmp_path, monkeypatch):
    wheel = tmp_path / "cbcbox.whl"
    name = r"cbcbox/licenses/hidden\outside"
    info = ZipInfo(name)
    info.filename = name
    with ZipFile(wheel, "w") as archive:
        archive.writestr(info, "bad")
    with monkeypatch.context() as context:
        context.setattr(zipfile.os, "sep", "\\")
        with ZipFile(wheel) as source:
            member = source.infolist()[0]
            assert "\\" not in member.filename
            assert "\\" in member.orig_filename
        with pytest.raises(ValueError, match="Invalid wheel member"):
            packaging.stage_wheel(wheel, tmp_path / "bundle", {"cbc_dist": "generic"}, windows=True)


def test_standalone_requires_notices(tmp_path, monkeypatch):
    wheel = tmp_path / "cbcbox.whl"
    with ZipFile(wheel, "w") as archive:
        archive.writestr("cbcbox/cbc_dist/bin/cbc", "generic")
    monkeypatch.setattr(
        sys, "argv",
        ["package_standalone.py", str(tmp_path), str(tmp_path / "output"), "linux-aarch64"],
    )
    with pytest.raises(RuntimeError, match="No third-party notices"):
        packaging.main()
