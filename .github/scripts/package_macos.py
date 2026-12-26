"""Build a macOS installer from a tested standalone archive."""

import argparse
import os
import plistlib
import re
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
from pathlib import Path
from xml.sax.saxutils import escape


SOLVER_LAUNCHER = """\
#!/bin/sh
set -eu
root="$(CDPATH= cd -- "$(dirname "$0")/../../../../.." && pwd)"
solver="$root/usr/local/lib/cbcbox/generic/bin/cbc"
exec /usr/bin/osascript - "$solver" <<'APPLESCRIPT'
on run argv
    tell application "Terminal"
        activate
        do script quoted form of (item 1 of argv)
    end tell
end run
APPLESCRIPT
"""

REFERENCE_LAUNCHER = """\
#!/bin/sh
set -eu
root="$(CDPATH= cd -- "$(dirname "$0")/../../../../.." && pwd)"
exec /usr/bin/open "$root/usr/local/lib/cbcbox/generic/share/doc/cbcbox/cbc-parameters.pdf"
"""

PREINSTALL = """\
#!/bin/sh
set -eu
root="${3%/}"
for path in "$root/usr/local/lib/cbcbox" "$root/Applications/CBC Box" \\
            "$root/usr/local/bin/cbcbox-cbc" "$root/usr/local/bin/cbcbox-cbc-generic" \\
            "$root/usr/local/bin/cbcbox-cbc-haswell"; do
    if [ -e "$path" ] || [ -L "$path" ]; then
        echo "CBC Box refuses to overwrite an existing path: $path" >&2
        exit 1
    fi
done
"""


def application(parent, name, identifier, launcher, version):
    contents = parent / f"{name}.app" / "Contents"
    executable = contents / "MacOS" / "launcher"
    executable.parent.mkdir(parents=True)
    executable.write_text(launcher, encoding="utf-8")
    executable.chmod(0o755)
    with (contents / "Info.plist").open("wb") as file:
        plistlib.dump({
            "CFBundleName": name,
            "CFBundleIdentifier": identifier,
            "CFBundleExecutable": "launcher",
            "CFBundlePackageType": "APPL",
            "CFBundleVersion": version,
            "CFBundleShortVersionString": version,
        }, file)


def stage_bundle(bundle, stage, arch, version):
    dist = stage / "usr/local/lib/cbcbox"
    dist.parent.mkdir(parents=True)
    shutil.copytree(bundle, dist, symlinks=True)
    binaries = stage / "usr/local/bin"
    binaries.mkdir(parents=True)
    (binaries / "cbcbox-cbc-generic").symlink_to("../lib/cbcbox/generic/bin/cbc")
    (binaries / "cbcbox-cbc").symlink_to("cbcbox-cbc-generic")
    if arch == "x86_64":
        (binaries / "cbcbox-cbc-haswell").symlink_to("../lib/cbcbox/haswell/bin/cbc")
    apps = stage / "Applications/CBC Box"
    application(apps, "CBC Solver", "org.cbcbox.solver", SOLVER_LAUNCHER, version)
    application(apps, "CBC Parameter Reference", "org.cbcbox.reference", REFERENCE_LAUNCHER, version)


def build(archive, output, arch):
    repo = Path(__file__).resolve().parents[2]
    with (repo / "pyproject.toml").open("rb") as file:
        version = tomllib.load(file)["project"]["version"]
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", version):
        raise ValueError(f"Unsupported package version: {version}")
    output.mkdir(parents=True, exist_ok=True)
    installer = (output / f"cbcbox-setup-macos-{arch}.pkg").resolve()
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        unpacked = work / "unpacked"
        unpacked.mkdir()
        with tarfile.open(archive, "r:gz") as source:
            source.extractall(unpacked, filter="data")
        bundle = unpacked / f"cbcbox-macos-{arch}"
        required = ["generic/bin/cbc", "generic/share/doc/cbcbox/cbc-parameters.pdf",
                    "licenses/NOTICE.md"]
        if arch == "x86_64":
            required.append("haswell/bin/cbc")
        for path in required:
            if not (bundle / path).is_file():
                raise ValueError(f"Missing macOS installer payload: {path}")
        stage_bundle(bundle, work / "stage", arch, version)
        scripts = work / "scripts"
        scripts.mkdir()
        (scripts / "preinstall").write_text(PREINSTALL, encoding="utf-8")
        (scripts / "preinstall").chmod(0o755)
        resources = work / "resources"
        resources.mkdir()
        notices = [bundle / "licenses/NOTICE.md", *sorted((bundle / "licenses").glob("*.txt"))]
        (resources / "licenses.txt").write_text(
            "\n\n".join(f"===== {path.name} =====\n\n{path.read_text(encoding='utf-8')}"
                        for path in notices), encoding="utf-8"
        )
        distribution = work / "distribution.xml"
        distribution.write_text(
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<installer-gui-script minSpecVersion="1">\n'
            '<title>CBC Box</title>\n'
            '<license file="licenses.txt"/>\n'
            '<options customize="never"/>\n'
            '<domains enable_anywhere="false" enable_currentUserHome="true" '
            'enable_localSystem="true"/>\n'
            '<choices-outline><line choice="cbcbox"/></choices-outline>\n'
            '<choice id="cbcbox" visible="false"><pkg-ref id="org.cbcbox.package"/></choice>\n'
            f'<pkg-ref id="org.cbcbox.package" version="{escape(version)}" '
            'onConclusion="none">cbcbox-component.pkg</pkg-ref>\n'
            '</installer-gui-script>\n', encoding="utf-8"
        )
        subprocess.run(
            ["pkgbuild", "--root", str(work / "stage"), "--scripts", str(scripts),
             "--identifier", "org.cbcbox.package", "--version", version,
             "--install-location", "/", str(work / "cbcbox-component.pkg")], check=True
        )
        subprocess.run(
            ["productbuild", "--distribution", str(distribution), "--resources", str(resources),
             "--package-path", str(work), str(installer)], check=True
        )
    if not installer.is_file():
        raise RuntimeError(f"Installer was not created: {installer}")
    print(installer)
    return installer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("arch", choices=("x86_64", "arm64"))
    args = parser.parse_args()
    if os.uname().sysname != "Darwin":
        parser.error("Building a .pkg requires macOS")
    build(args.archive, args.output, args.arch)


if __name__ == "__main__":
    main()
