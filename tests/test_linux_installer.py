"""Exercise the self-extracting Linux installer without changing the host."""

import importlib.util
import os
import platform
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "package_linux_installer", ROOT / ".github/scripts/package_linux_installer.py"
)
packaging = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packaging)


def fixture_archive(tmp_path, arch, extra=None):
    root = tmp_path / f"cbcbox-linux-{arch}"
    variants = ["generic"] + (["haswell"] if arch == "x86_64" else [])
    for variant in variants:
        binary = root / variant / "bin/cbc"
        binary.parent.mkdir(parents=True)
        binary.write_text("#!/bin/sh\necho 'fixture solver'\n")
        binary.chmod(0o755)
        (root / variant / "lib").mkdir()
        (root / variant / "include").mkdir()
    pdf = root / "generic/share/doc/cbcbox/cbc-parameters.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_text("PDF")
    (root / "licenses").mkdir()
    (root / "licenses/NOTICE.md").write_text("notices")
    for path, content in (extra or {}).items():
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content)
    archive = tmp_path / f"{root.name}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(root, arcname=root.name)
    return archive


@pytest.fixture
def installer(tmp_path):
    if platform.system() != "Linux":
        pytest.skip("Linux installer execution requires Linux")
    arch = platform.machine()
    if arch not in {"x86_64", "aarch64"}:
        pytest.skip("Installer targets Linux x86_64 and aarch64")
    return packaging.build(fixture_archive(tmp_path, arch), tmp_path / "out", arch)


def run(installer, home, *args, input=None, env=None):
    variables = dict(os.environ, HOME=str(home), **(env or {}))
    return subprocess.run(
        [str(installer), *args], env=variables, input=input,
        text=True, capture_output=True, timeout=120,
    )


def test_user_install_updates_detected_shells_only_with_consent(installer, tmp_path):
    home = tmp_path / "home with spaces"
    (home / ".config/fish").mkdir(parents=True)
    configs = [home / ".bashrc", home / ".zshrc", home / ".config/fish/config.fish"]
    for config in configs:
        config.write_text("# existing\n")

    result = run(installer, home, input="u\ny\n")
    assert result.returncode == 0, result.stderr
    prefix = home / ".local"
    assert (prefix / "bin/cbcbox-cbc").resolve() == prefix / "lib/cbcbox/generic/bin/cbc"
    assert subprocess.check_output([str(prefix / "bin/cbcbox-cbc")], text=True) == "fixture solver\n"
    assert (prefix / "share/applications/cbcbox.desktop").is_file()
    desktop = (prefix / "share/applications/cbcbox-reference.desktop").read_text()
    assert str(prefix / "lib/cbcbox/generic/share/doc/cbcbox/cbc-parameters.pdf") in desktop
    for config in configs:
        assert "# existing\n" in config.read_text()
        assert "# >>> cbcbox user PATH >>>" in config.read_text()
    assert not (home / ".profile").exists()

    environment = dict(os.environ, HOME=str(home), PATH="/usr/bin:/bin")
    result = subprocess.run(
        ["bash", "-c", '. "$HOME/.bashrc"; . "$HOME/.bashrc"; printf "%s" "$PATH"'],
        env=environment, text=True, capture_output=True, check=True,
    )
    assert result.stdout.split(":").count(str(prefix / "bin")) == 1

    duplicate = run(installer, home, "--user", "--yes", "--no-path")
    assert duplicate.returncode != 0
    assert "Refusing to overwrite" in duplicate.stderr
    assert (prefix / "bin/cbcbox-cbc").is_file()


def test_unattended_install_does_not_change_shell_files(installer, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    config = home / ".bashrc"
    config.write_text("# unchanged\n")
    result = run(installer, home, "--user", "--yes")
    assert result.returncode == 0, result.stderr
    assert config.read_text() == "# unchanged\n"


def test_upgrade_and_uninstall_preserve_unmanaged_files(installer, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    config = home / ".bashrc"
    config.write_text("# existing\n")
    result = run(installer, home, "--user", "--yes", "--update-path")
    assert result.returncode == 0, result.stderr
    target = home / ".local/lib/cbcbox"
    binary = target / "generic/bin/cbc"
    binary.write_text("modified shipped file")
    extra = target / "generic/lib/my-data"
    extra.write_text("keep")

    cancelled = run(installer, home, "--upgrade", "--user", input="n\n")
    assert cancelled.returncode != 0
    assert binary.read_text() == "modified shipped file"
    upgraded = run(installer, home, "--upgrade", "--user", "--yes", "--no-path")
    assert upgraded.returncode == 0, upgraded.stderr
    assert "fixture solver" in binary.read_text()
    assert extra.read_text() == "keep"

    uninstaller = home / ".local/bin/cbcbox-uninstall"
    removed = run(uninstaller, home, "--yes")
    assert removed.returncode == 0, removed.stderr
    assert extra.read_text() == "keep"
    assert not binary.exists()
    assert not uninstaller.exists()
    assert not (home / ".local/share/applications/cbcbox.desktop").exists()
    assert "# >>> cbcbox user PATH >>>" in config.read_text()


def test_uninstall_refuses_replaced_parent_symlinks(installer, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    result = run(installer, home, "--user", "--yes", "--no-path")
    assert result.returncode == 0, result.stderr
    target = home / ".local/lib/cbcbox"
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "cbc").write_text("keep")
    (target / "generic/bin").rename(target / "generic/old-bin")
    (target / "generic/bin").symlink_to(outside, target_is_directory=True)
    removed = run(installer, home, "--uninstall", "--user", "--yes")
    assert removed.returncode != 0
    assert "replaced directory" in removed.stderr
    assert (outside / "cbc").read_text() == "keep"


def test_upgrade_failure_restores_old_files(installer, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    result = run(installer, home, "--user", "--yes", "--no-path")
    assert result.returncode == 0, result.stderr
    binary = home / ".local/lib/cbcbox/generic/bin/cbc"
    binary.write_text("modified original")
    tools = tmp_path / "tools"
    tools.mkdir()
    cp = tools / "cp"
    cp.write_text("#!/bin/sh\ncase \" $* \" in *' --remove-destination '*) "
                  "for arg do target=$arg; done; printf damaged > \"$target/generic/bin/cbc\"; "
                  "exit 1;; esac\n"
                  "exec /bin/cp \"$@\"\n")
    cp.chmod(0o755)
    result = run(installer, home, "--upgrade", "--user", "--yes", "--no-path",
                 env={"PATH": f"{tools}:{os.environ['PATH']}"})
    assert result.returncode != 0
    assert "original managed files restored" in result.stderr
    assert binary.read_text() == "modified original"


def test_upgrade_refuses_new_payload_collision(installer, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    result = run(installer, home, "--user", "--yes", "--no-path")
    assert result.returncode == 0, result.stderr
    extra = home / ".local/lib/cbcbox/generic/lib/user-data"
    extra.write_text("keep")
    new = tmp_path / "new"
    new.mkdir()
    arch = platform.machine()
    updated = packaging.build(
        fixture_archive(new, arch, {"generic/lib/user-data": "new package file"}),
        new / "out", arch,
    )
    result = run(updated, home, "--upgrade", "--user", "--yes", "--no-path")
    assert result.returncode != 0
    assert "unrelated file" in result.stderr
    assert extra.read_text() == "keep"


def test_uninstall_preflights_external_entries(installer, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    result = run(installer, home, "--user", "--yes", "--no-path")
    assert result.returncode == 0, result.stderr
    prefix = home / ".local"
    entry = prefix / "share/applications/cbcbox.desktop"
    entry.unlink()
    outside = tmp_path / "outside"
    outside.write_text("keep")
    entry.symlink_to(outside)
    result = run(prefix / "bin/cbcbox-uninstall", home, "--yes")
    assert result.returncode != 0
    assert (prefix / "lib/cbcbox/generic/bin/cbc").is_file()
    assert outside.read_text() == "keep"


def test_desktop_entries_accept_special_characters_in_home(installer, tmp_path):
    home = tmp_path / 'home $cash 50% "quoted"'
    home.mkdir()
    result = run(installer, home, "--user", "--yes", "--no-path")
    assert result.returncode == 0, result.stderr
    validator = shutil.which("desktop-file-validate")
    if validator:
        for desktop in (home / ".local/share/applications").glob("*.desktop"):
            subprocess.run([validator, str(desktop)], check=True)
    assert (home / ".local/bin/cbcbox-cbc").is_file()


def test_system_install_offers_sudo_without_editing_shells(installer, tmp_path):
    if os.getuid() == 0:
        pytest.skip("This test simulates an unprivileged user")
    home = tmp_path / "home"
    home.mkdir()
    config = home / ".bashrc"
    config.write_text("# unchanged\n")
    tools = tmp_path / "tools"
    tools.mkdir()
    sudo = tools / "sudo"
    sudo.write_text("#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"$SUDO_LOG\"\n"
                    "if [ \"$1\" = -n ]; then exit 0; fi\n"
                    "if [ \"$1\" = -- ]; then shift; fi\nexec \"$@\"\n")
    sudo.chmod(0o755)
    prefix = tmp_path / "system prefix"
    log = tmp_path / "sudo.log"
    env = {"PATH": f"{tools}:{os.environ['PATH']}", "SUDO_LOG": str(log)}
    result = run(installer, home, "--system", "--yes", "--no-path",
                 "--prefix", str(prefix), env=env)
    assert result.returncode == 0, result.stderr
    assert (prefix / "bin/cbcbox-cbc").is_file()
    assert (prefix / "share/applications/cbcbox-reference.desktop").is_file()
    assert "-n -v" in log.read_text()
    assert config.read_text() == "# unchanged\n"


def test_rejects_archive_symlinks(tmp_path):
    arch = "x86_64"
    root = tmp_path / f"cbcbox-linux-{arch}"
    root.mkdir()
    (root / "link").symlink_to("/etc/passwd")
    archive = tmp_path / "unsafe.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(root, arcname=root.name)
    with pytest.raises(ValueError, match="Unsafe installer archive"):
        packaging.build(archive, tmp_path / "out", arch)


def test_real_installer_from_ci(tmp_path):
    source = os.environ.get("CBCBOX_TEST_INSTALLER")
    if not source:
        pytest.skip("No tested Linux installer provided")
    home = tmp_path / "home"
    home.mkdir()
    installer = Path(source).resolve()
    result = run(installer, home, "--user", "--yes", "--no-path")
    assert result.returncode == 0, result.stderr
    installed = home / ".local/lib/cbcbox"
    spec = importlib.util.spec_from_file_location(
        "package_standalone", ROOT / ".github/scripts/package_standalone.py"
    )
    standalone = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(standalone)
    variants = {"generic": "generic"}
    if platform.machine() == "x86_64":
        variants["haswell"] = "haswell"
    standalone.smoke_test(installed, variants, False)
    result = run(installer, home, "--upgrade", "--user", "--yes", "--no-path")
    assert result.returncode == 0, result.stderr
    standalone.smoke_test(installed, variants, False)
    assert (home / ".local/share/applications/cbcbox.desktop").is_file()
    assert (home / ".local/share/applications/cbcbox-reference.desktop").is_file()

    if os.environ.get("CBCBOX_TEST_SUDO") != "1":
        return
    assert shutil.which("sudo"), "sudo is required for the system-install CI test"
    prefix = tmp_path / "system"
    try:
        result = run(installer, home, "--system", "--yes", "--no-path",
                     "--prefix", str(prefix))
        assert result.returncode == 0, result.stderr
        assert (prefix / "lib/cbcbox/generic/bin/cbc").stat().st_uid == 0
        assert (prefix / "share/applications/cbcbox.desktop").stat().st_uid == 0
        standalone.smoke_test(prefix / "lib/cbcbox", variants, False, model_dir=tmp_path)
        assert (prefix / "share/applications/cbcbox.desktop").is_file()
        assert (prefix / "share/applications/cbcbox-reference.desktop").is_file()
        result = run(installer, home, "--upgrade", "--system", "--yes", "--no-path",
                     "--prefix", str(prefix))
        assert result.returncode == 0, result.stderr
        result = run(prefix / "bin/cbcbox-uninstall", home, "--yes")
        assert result.returncode == 0, result.stderr
        assert not (prefix / "lib/cbcbox/generic/bin/cbc").exists()
    finally:
        subprocess.run(["sudo", "-n", "chown", "-R", f"{os.getuid()}:{os.getgid()}",
                        str(tmp_path)], check=True)
