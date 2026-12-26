import hashlib
import os

import pytest

from cbcbox_build import record_runtime_origin


def test_record_runtime_origin_resolves_link_and_hashes_original(tmp_path):
    source = tmp_path / "lib.so.1.2"
    source.write_bytes(b"runtime")
    link = tmp_path / "lib.so.1"
    try:
        link.symlink_to(source)
    except OSError:
        pytest.skip("symlinks are unavailable")
    origins = {}
    record_runtime_origin(origins, "lib.so.1", link)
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
    record_runtime_origin(origins, "lib.so", source)
    with pytest.raises(RuntimeError, match="Duplicate bundled runtime"):
        record_runtime_origin(origins, "lib.so", source)
