"""Tests for preparing the macOS installer."""

import importlib.util
import os
import platform
import plistlib
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "package_macos", ROOT / ".github/scripts/package_macos.py"
)
packaging = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packaging)


def test_stages_independent_variants_and_applications(tmp_path):
    bundle = tmp_path / "bundle"
    for variant in ("generic", "haswell"):
        binary = bundle / variant / "bin/cbc"
        binary.parent.mkdir(parents=True)
        binary.write_text("binary")
    stage = tmp_path / "stage"
    packaging.stage_bundle(bundle, stage, "x86_64", "2.937")
    assert (stage / "usr/local/bin/cbcbox-cbc").resolve() == (
        stage / "usr/local/lib/cbcbox/generic/bin/cbc"
    )
    assert (stage / "usr/local/bin/cbcbox-cbc-haswell").resolve() == (
        stage / "usr/local/lib/cbcbox/haswell/bin/cbc"
    )
    apps = stage / "Applications/CBC Box"
    for name in ("CBC Solver", "CBC Parameter Reference"):
        contents = apps / f"{name}.app/Contents"
        with (contents / "Info.plist").open("rb") as file:
            info = plistlib.load(file)
        assert info["CFBundleExecutable"] == "launcher"
        launcher = contents / "MacOS/launcher"
        assert launcher.is_file()
        if platform.system() != "Windows":
            assert launcher.stat().st_mode & 0o111


@pytest.mark.skipif(platform.system() == "Windows", reason="preinstall is a POSIX shell script")
def test_preinstall_refuses_existing_paths(tmp_path):
    script = tmp_path / "preinstall"
    script.write_text(packaging.PREINSTALL)
    args = ["/bin/sh", str(script), "package", "destination", str(tmp_path / "root")]
    assert subprocess.run(args, capture_output=True).returncode == 0
    existing = tmp_path / "root/usr/local/bin/cbcbox-cbc"
    existing.parent.mkdir(parents=True)
    existing.write_text("keep")
    assert subprocess.run(args, capture_output=True).returncode != 0
    assert existing.read_text() == "keep"


def test_real_macos_package(tmp_path):
    installer = os.environ.get("CBCBOX_TEST_MACOS_INSTALLER")
    if not installer:
        pytest.skip("No macOS installer provided")
    if platform.system() != "Darwin":
        pytest.fail("The macOS package must be tested on macOS")
    package = str(Path(installer).resolve())
    arch = platform.machine()
    variants = {"generic": "generic"}
    if arch == "x86_64":
        variants["haswell"] = "haswell"
    spec = importlib.util.spec_from_file_location(
        "package_standalone", ROOT / ".github/scripts/package_standalone.py"
    )
    standalone = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(standalone)
    domains = subprocess.check_output(["installer", "-dominfo", "-pkg", package], text=True)
    assert "CurrentUserHomeDirectory" in domains
    assert "LocalSystem" in domains
    home = Path.home()
    relative = [
        "usr/local/lib/cbcbox",
        "usr/local/bin/cbcbox-cbc",
        "usr/local/bin/cbcbox-cbc-generic",
        "usr/local/bin/cbcbox-cbc-haswell",
        "Applications/CBC Box",
    ]
    for root in (home, Path("/")):
        for name in relative:
            path = root / name
            assert not path.exists() and not path.is_symlink(), f"Refusing to overwrite {path}"

    def verify(root):
        prefix = root / "usr/local"
        standalone.smoke_test(prefix / "lib/cbcbox", variants, False, model_dir=tmp_path)
        assert (prefix / "bin/cbcbox-cbc").is_file()
        apps = root / "Applications/CBC Box"
        for name in ("CBC Solver", "CBC Parameter Reference"):
            assert (apps / f"{name}.app/Contents/MacOS/launcher").is_file()

    try:
        subprocess.run(["installer", "-pkg", package, "-target", "CurrentUserHomeDirectory"],
                       check=True, timeout=300)
        verify(home)
        subprocess.run(["sudo", "-n", "installer", "-pkg", package, "-target", "/"],
                       check=True, timeout=300)
        verify(Path("/"))
    finally:
        for root, elevated in ((home, False), (Path("/"), True)):
            for name in relative:
                path = root / name
                if elevated:
                    subprocess.run(["sudo", "-n", "rm", "-rf", "--", str(path)], check=True)
                elif path.is_symlink() or path.is_file():
                    path.unlink()
                elif path.is_dir():
                    shutil.rmtree(path)
