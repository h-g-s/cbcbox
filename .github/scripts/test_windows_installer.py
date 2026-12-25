"""Exercise both NSIS installation scopes on a disposable Windows CI runner."""

import json
import os
import subprocess
import sys
import tempfile
import winreg
from pathlib import Path

from package_standalone import smoke_test

APPKEY = r"Software\cbcbox"
UNINSTALLKEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\cbcbox"


def registry_value(hive, key, name):
    try:
        with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as handle:
            return winreg.QueryValueEx(handle, name)[0]
    except FileNotFoundError:
        return None


def run_installer(executable, options, install_dir, timeout=300):
    # NSIS requires /D to be last and unquoted, including when the path has spaces.
    command = f'"{executable}" {options} /D={install_dir}'
    return subprocess.run(command, timeout=timeout)


def shortcut(path):
    env = dict(os.environ, CBCBOX_SHORTCUT=str(path))
    result = subprocess.check_output([
        "powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:CBCBOX_SHORTCUT); "
        "@{target=$s.TargetPath; arguments=$s.Arguments} | ConvertTo-Json -Compress",
    ], text=True, env=env)
    return json.loads(result)


def main(installer):
    scopes = [
        ("CurrentUser", winreg.HKEY_CURRENT_USER, Path(os.environ["APPDATA"])),
        ("AllUsers", winreg.HKEY_LOCAL_MACHINE, Path(os.environ["PROGRAMDATA"])),
    ]
    for _, hive, _ in scopes:
        if (registry_value(hive, APPKEY, "InstallDir") is not None
                or registry_value(hive, UNINSTALLKEY, "DisplayName") is not None):
            raise RuntimeError("Refusing to overwrite an existing CBC Box installation")

    with tempfile.TemporaryDirectory(prefix="cbcbox installer test ") as work:
        work = Path(work)
        refused = work / "refused"
        result = run_installer(installer, "/S /CurrentUser", refused)
        if result.returncode == 0 or refused.exists():
            raise RuntimeError("Silent installation must require explicit license acceptance")

        existing = work / "existing"
        existing.mkdir()
        marker = existing / "user-data.txt"
        marker.write_text("keep", encoding="utf-8")
        result = run_installer(installer, "/S /CurrentUser /ACCEPTLICENSE", existing, timeout=30)
        if result.returncode == 0 or marker.read_text(encoding="utf-8") != "keep":
            raise RuntimeError("Silent installation must not overwrite an existing directory")

        installed = []
        try:
            for mode, hive, appdata in scopes:
                root = work / mode
                result = run_installer(installer, f"/S /{mode} /ACCEPTLICENSE", root)
                if result.returncode:
                    raise RuntimeError(f"{mode} installation failed: {result.returncode}")
                installed.append((mode, hive, root))
                registered_dir = registry_value(hive, APPKEY, "InstallDir")
                if registered_dir != str(root):
                    raise RuntimeError(
                        f"{mode} installation directory: expected {str(root)!r}, got {registered_dir!r}"
                    )
                if registry_value(hive, UNINSTALLKEY, "UninstallString") is None:
                    raise RuntimeError(f"{mode} uninstall registration is missing")
                smoke_test(root, {"cbc_dist": "generic", "cbc_dist_avx2": "haswell"}, True)
                menu = appdata / "Microsoft/Windows/Start Menu/Programs/CBC Box"
                solver = shortcut(menu / "CBC Solver.lnk")
                if (Path(solver["target"]).name.lower() != "cmd.exe"
                        or str(root / "generic/bin/cbc.exe").lower() not in solver["arguments"].lower()):
                    raise RuntimeError(f"{mode} solver shortcut is incorrect: {solver}")
                reference = shortcut(menu / "CBC Parameter Reference.lnk")
                expected_reference = root / "generic/share/doc/cbcbox/cbc-parameters.pdf"
                if Path(reference["target"]).resolve() != expected_reference.resolve():
                    raise RuntimeError(f"{mode} reference shortcut is incorrect: {reference}")
                if not (menu / "Uninstall CBC Box.lnk").is_file():
                    raise RuntimeError(f"{mode} uninstall shortcut is missing")
                (root / "generic/user-data.txt").write_text("keep", encoding="utf-8")
                duplicate = work / f"{mode}-duplicate"
                if run_installer(installer, f"/S /{mode} /ACCEPTLICENSE", duplicate, timeout=30).returncode == 0:
                    raise RuntimeError(f"{mode} installation overwrote an existing registration")
            for mode, hive, root in reversed(installed):
                command = f'"{root / "uninstall.exe"}" /S /{mode} _?={root}'
                subprocess.run(command, check=True, timeout=300)
                if registry_value(hive, APPKEY, "InstallDir") is not None:
                    raise RuntimeError(f"{mode} registration was not removed")
                if registry_value(hive, UNINSTALLKEY, "DisplayName") is not None:
                    raise RuntimeError(f"{mode} uninstall registration was not removed")
                if (root / "generic/bin/cbc.exe").exists():
                    raise RuntimeError(f"{mode} solver was not removed")
                if not (root / "generic/user-data.txt").is_file():
                    raise RuntimeError(f"{mode} uninstaller removed user data")
                installed.remove((mode, hive, root))
        finally:
            for mode, _, root in reversed(installed):
                uninstaller = root / "uninstall.exe"
                if not uninstaller.is_file():
                    print(f"Cleanup failed: {uninstaller} is missing", file=sys.stderr)
                    continue
                try:
                    result = subprocess.run(f'"{uninstaller}" /S /{mode} _?={root}', timeout=300)
                    if result.returncode:
                        print(f"Cleanup failed: {mode} returned {result.returncode}", file=sys.stderr)
                except (OSError, subprocess.TimeoutExpired) as exc:
                    print(f"Cleanup failed: {exc}", file=sys.stderr)
    print("Both installer scopes, shortcuts, solver variants and uninstall verified")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
