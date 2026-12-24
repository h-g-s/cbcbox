"""Verify selection of the prebuilt macOS Intel Fortran compiler."""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".github/scripts/setup_macos_intel_fortran.sh"
pytestmark = pytest.mark.skipif(os.name == "nt", reason="requires a POSIX shell")


@pytest.mark.parametrize("preinstalled", [True, False])
def test_selects_versioned_compiler_and_exposes_unversioned_name(tmp_path, preinstalled):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("mkdir", "ln"):
        (bin_dir / name).symlink_to(Path("/bin") / name)
    template = tmp_path / "compiler"
    template.write_text('#!/bin/sh\nprintf "test compiler\\n"\n')
    template.chmod(0o755)
    compiler = bin_dir / "gfortran-15"
    brew_log = tmp_path / "brew.log"
    if preinstalled:
        compiler.symlink_to(template)
    else:
        brew = bin_dir / "brew"
        brew.write_text(
            '#!/bin/sh\nprintf "%s\\n" "$*" > "$BREW_LOG"\n'
            '/bin/cp "$FIXTURE_COMPILER" "$FIXTURE_BIN/gfortran-15"\n'
        )
        brew.chmod(0o755)

    env_file = tmp_path / "env"
    path_file = tmp_path / "path"
    env = dict(os.environ, PATH=str(bin_dir), RUNNER_TEMP=str(tmp_path),
               GITHUB_ENV=str(env_file), GITHUB_PATH=str(path_file),
               BREW_LOG=str(brew_log), FIXTURE_COMPILER=str(template),
               FIXTURE_BIN=str(bin_dir))
    subprocess.run(["/bin/bash", str(SCRIPT)], env=env, check=True)

    alias = tmp_path / "cbcbox-fortran/gfortran"
    assert subprocess.check_output([alias, "--version"], text=True) == "test compiler\n"
    assert path_file.read_text().strip() == str(alias.parent)
    assert env_file.read_text().splitlines() == [f"FC={compiler}", f"F77={compiler}"]
    if preinstalled:
        assert not brew_log.exists()
    else:
        assert brew_log.read_text().strip() == "install --force-bottle gcc@15"
