import hashlib
import importlib.util
import os
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "cbcbox_build", Path(__file__).resolve().parents[1] / "cbcbox_build.py"
)
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def test_record_runtime_origin_resolves_link_and_hashes_original(tmp_path):
    source = tmp_path / "lib.so.1.2"
    source.write_bytes(b"runtime")
    link = tmp_path / "lib.so.1"
    try:
        link.symlink_to(source)
    except OSError:
        pytest.skip("symlinks are unavailable")
    origins = {}
    build.record_runtime_origin(origins, "lib.so.1", link)
    assert origins == {
        "lib.so.1": {
            "path": os.path.realpath(source),
            "sha256": hashlib.sha256(b"runtime").hexdigest(),
        }
    }


def test_record_runtime_origin_rejects_duplicate_name(tmp_path):
    source = tmp_path / "lib"
    source.write_bytes(b"runtime")
    origins = {}
    build.record_runtime_origin(origins, "lib.so", source)
    with pytest.raises(RuntimeError, match="Duplicate bundled runtime"):
        build.record_runtime_origin(origins, "lib.so", source)
