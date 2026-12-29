import importlib.util
import os
import shutil
import sys
from pathlib import Path
from types import ModuleType

import pytest


spec = importlib.util.spec_from_file_location(
    "package_debug",
    Path(__file__).resolve().parents[1] / ".github/scripts/package_debug.py",
)
package = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package)


@pytest.mark.parametrize("platform,variant", [
    ("linux-x86_64", "cbc_dist_debug_avx2"),
    ("linux-aarch64", "cbc_dist_debug"),
    ("windows-x86_64", "cbc_dist_debug_avx2"),
    ("macos-arm64", "cbc_dist_debug"),
    ("macos-x86_64", "cbc_dist_debug_avx2"),
])
def test_packages_relocatable_debug_tree_with_notices(tmp_path, monkeypatch, platform, variant):
    source = tmp_path / "build" / variant
    (source / "bin").mkdir(parents=True)
    (source / "bin" / "cbc").write_bytes(b"debug executable")
    (source / "lib").mkdir()
    (source / "lib" / "libCbc.so.0").write_bytes(b"debug symbols")
    (source / "lib" / "unused.a").write_bytes(b"static")
    (source / "include").mkdir()
    inspected = []

    def smoke(root, variants, windows):
        assert variants == {variant: variant}
        assert windows == platform.startswith("windows-")
        assert (root / variant / "lib" / "libCbc.so.0").read_bytes() == b"debug symbols"
        assert not (root / variant / "lib" / "unused.a").exists()
        assert (root / "licenses" / "NOTICE.md").is_file()
        inspected.append(root)

    monkeypatch.setattr(package.standalone, "smoke_test", smoke)
    archive = package.package(source, tmp_path / "output", platform)
    assert len(inspected) == 2
    assert archive.name == f"cbcbox-debug-{platform}." + (
        "zip" if platform.startswith("windows-") else "tar.gz"
    )
    unpacked = tmp_path / "unpacked"
    shutil.unpack_archive(archive, unpacked, **({} if platform.startswith("windows-") else {"filter": "data"}))
    assert (unpacked / f"cbcbox-debug-{platform}" / variant / "bin" / "cbc").is_file()
    assert (source / "lib" / "unused.a").is_file()


def test_rejects_wrong_architecture_variant(tmp_path):
    with pytest.raises(ValueError, match="requires a cbc_dist_debug build"):
        package.package(tmp_path / "cbc_dist_debug_avx2", tmp_path / "output", "linux-aarch64")


def test_ci_diagnostics_find_external_debug_tree(tmp_path, monkeypatch):
    installed = tmp_path / "installed" / "cbcbox"
    fake_package = ModuleType("cbcbox")
    fake_package.__file__ = str(installed / "__init__.py")
    monkeypatch.setitem(sys.modules, "cbcbox", fake_package)
    spec = importlib.util.spec_from_file_location(
        "debug_test_hooks", Path(__file__).resolve().with_name("conftest.py")
    )
    hooks = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hooks)
    checkout = tmp_path / "checkout"
    monkeypatch.setattr(hooks, "__file__", str(checkout / "tests" / "conftest.py"))
    executable = "mip-debug-cuts.exe" if os.name == "nt" else "mip-debug-cuts"
    external = checkout / "cbc_dist_debug_avx2" / "bin" / executable
    external.parent.mkdir(parents=True)
    external.write_bytes(b"diagnostic tool")
    assert hooks._find_mip_debug_cuts_binary() == str(external)
    bundled = installed / "cbc_dist_debug_avx2" / "bin" / executable
    bundled.parent.mkdir(parents=True)
    bundled.write_bytes(b"legacy diagnostic tool")
    assert hooks._find_mip_debug_cuts_binary() == str(bundled)
