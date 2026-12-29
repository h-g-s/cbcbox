import importlib.util
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

import pytest


spec = importlib.util.spec_from_file_location(
    "prepare_pypi_wheels",
    Path(__file__).resolve().parents[1] / ".github/scripts/prepare_pypi_wheels.py",
)
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)


def make_wheel(path):
    with ZipFile(path, "w", compression=ZIP_STORED) as wheel:
        wheel.comment = b"archive comment"
        member = ZipInfo("package/bin/cbc", date_time=(2026, 1, 1, 0, 0, 0))
        member.external_attr = 0o100755 << 16
        wheel.writestr(member, b"solver contents\n" * 1000)
        wheel.writestr("package.dist-info/RECORD", b"original record")


def test_recompress_preserves_contents_record_and_permissions(tmp_path):
    path = tmp_path / "package.whl"
    make_wheel(path)
    with ZipFile(path) as source:
        contents = {name: source.read(name) for name in source.namelist()}
        permissions = source.getinfo("package/bin/cbc").external_attr
    prepare.prepare_wheel(path, limit=2000)
    assert path.stat().st_size < 2000
    with ZipFile(path) as result:
        assert {name: result.read(name) for name in result.namelist()} == contents
        assert result.getinfo("package/bin/cbc").external_attr == permissions
        assert result.getinfo("package/bin/cbc").compress_type == ZIP_DEFLATED
        assert result.comment == b"archive comment"


def test_small_wheel_is_not_modified(tmp_path):
    path = tmp_path / "package.whl"
    make_wheel(path)
    original = path.read_bytes()
    prepare.prepare_wheel(path)
    assert path.read_bytes() == original


def test_still_oversized_preserves_original(tmp_path):
    path = tmp_path / "package.whl"
    make_wheel(path)
    original = path.read_bytes()
    with pytest.raises(ValueError, match="still too large"):
        prepare.prepare_wheel(path, limit=1)
    assert path.read_bytes() == original
