"""Build an NSIS installer from the tested Windows standalone archive."""

import argparse
import os
import re
import shutil
import stat
import subprocess
import tempfile
import tomllib
from pathlib import Path, PurePosixPath
from zipfile import ZipFile


def extract_bundle(archive, directory):
    root = "cbcbox-windows-x86_64"
    with ZipFile(archive) as source:
        for item in source.infolist():
            path = PurePosixPath(item.orig_filename)
            if (not path.parts or path.parts[0] != root or ".." in path.parts
                    or "\\" in item.orig_filename or "\x00" in item.orig_filename
                    or stat.S_ISLNK(item.external_attr >> 16)):
                raise ValueError(f"Invalid archive member: {item.orig_filename!r}")
        source.extractall(directory)
    bundle = directory / root
    for path in ("generic/bin/cbc.exe", "haswell/bin/cbc.exe", "licenses/NOTICE.md",
                 "generic/share/doc/cbcbox/cbc-parameters.pdf"):
        if not (bundle / path).is_file():
            raise RuntimeError(f"Missing installer payload: {path}")
    return bundle


def nsis_literal(path):
    text = str(path).replace("/", "\\")
    if any(char in text for char in '\r\n"'):
        raise ValueError(f"Unsupported installer payload path: {path}")
    return text.replace("$", "$$")


def write_uninstall_list(bundle, target):
    files = sorted(path for path in bundle.rglob("*") if path.is_file())
    directories = sorted(
        (path for path in bundle.rglob("*") if path.is_dir()),
        key=lambda path: len(path.parts), reverse=True,
    )
    lines = [f'  Delete "$INSTDIR\\{nsis_literal(path.relative_to(bundle))}"'
             for path in files]
    lines += [f'  RMDir "$INSTDIR\\{nsis_literal(path.relative_to(bundle))}"'
              for path in directories]
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")


def find_makensis():
    compiler = os.environ.get("NSIS_COMPILER") or shutil.which("makensis")
    if not compiler and os.name == "nt":
        compiler = str(Path(os.environ["ProgramFiles(x86)"]) / "NSIS" / "makensis.exe")
    if not compiler or not Path(compiler).is_file():
        raise RuntimeError("NSIS makensis not found; install NSIS or set NSIS_COMPILER")
    return compiler


def package_version(repo):
    with (repo / "pyproject.toml").open("rb") as source:
        version = tomllib.load(source)["project"]["version"]
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", version):
        raise ValueError(f"Unsupported package version: {version}")
    ref = os.environ.get("GITHUB_REF", "")
    if ref.startswith("refs/tags/") and ref != f"refs/tags/v{version}":
        raise ValueError(f"Tag {ref} does not match v{version}")
    if ref != f"refs/tags/v{version}":
        run = os.environ.get("GITHUB_RUN_NUMBER", "0")
        attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "1")
        if not run.isdigit() or not attempt.isdigit():
            raise ValueError("GITHUB_RUN_NUMBER and GITHUB_RUN_ATTEMPT must be numeric")
        version += f"-dev.{run}.{attempt}"
    return version


def build(archive, output):
    repo = Path(__file__).resolve().parents[2]
    version = package_version(repo)
    output.mkdir(parents=True, exist_ok=True)
    installer = (output / f"cbcbox-{version}-setup-windows-x86_64.exe").resolve()
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        bundle = extract_bundle(archive, work)
        license_file = work / "licenses.txt"
        notice_paths = [bundle / "licenses/NOTICE.md", *sorted((bundle / "licenses").glob("*.txt"))]
        license_file.write_text(
            "\n\n".join(f"===== {path.name} =====\n\n{path.read_text(encoding='utf-8')}"
                        for path in notice_paths),
            encoding="utf-8-sig",
        )
        uninstall_list = work / "uninstall.nsh"
        write_uninstall_list(bundle, uninstall_list)
        definitions = {
            "APP_VERSION": version,
            "OUTPUT_FILE": installer,
            "PAYLOAD_GLOB": bundle / "*",
            "LICENSE_FILE": license_file,
            "UNINSTALL_LIST": uninstall_list,
        }
        subprocess.run(
            [find_makensis(), *(f"-D{key}={value}" for key, value in definitions.items()),
             str(repo / ".github/scripts/cbcbox-installer.nsi")],
            check=True,
        )
    if not installer.is_file():
        raise RuntimeError(f"Installer was not created: {installer}")
    print(installer)
    return installer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.archive, args.output)


if __name__ == "__main__":
    main()
