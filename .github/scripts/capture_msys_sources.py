"""Retain MSYS2 source packages for DLLs bundled in a Windows distribution."""

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path


MSYS_ROOT = Path("C:/msys64")
SYSTEM_BIN = MSYS_ROOT / "ucrt64/bin"
MSYS_BASH = MSYS_ROOT / "usr/bin/bash.exe"
BUILT_DLL = re.compile(
    r"^(?:lib(?:Cbc|Cgl|Clp|CoinUtils|Osi(?:Cbc|Clp|CommonTest)?)"
    r"(?:-[0-9]+)?|libopenblas)\.dll$", re.IGNORECASE
)
PACKAGE_PART = re.compile(r"[A-Za-z0-9._+~-]+")


def parse_pacman_desc(text):
    fields = {}
    for group in text.split("\n\n"):
        lines = group.strip().splitlines()
        if lines and lines[0].startswith("%") and lines[0].endswith("%"):
            fields[lines[0][1:-1]] = lines[1:]
    return fields


def source_package(fields):
    try:
        base, = fields["BASE"]
        version, = fields["VERSION"]
    except (KeyError, ValueError) as error:
        raise ValueError("Missing or invalid pacman source package metadata") from error
    if not PACKAGE_PART.fullmatch(base) or not PACKAGE_PART.fullmatch(version):
        raise ValueError(f"Unsupported source package identity: {base!r}, {version!r}")
    return base, version


def validate_srcinfo(text, base, version, package):
    fields = {}
    for line in text.splitlines():
        key, sep, value = line.strip().partition(" = ")
        if sep:
            fields.setdefault(key, []).append(value)
    if (fields.get("pkgbase") != [base]
            or len(fields.get("pkgver", [])) != 1
            or len(fields.get("pkgrel", [])) != 1
            or f'{fields["pkgver"][0]}-{fields["pkgrel"][0]}' != version
            or package not in fields.get("pkgname", [])):
        raise ValueError(f"Source archive does not describe {package} {version}")


def msys(command, *args):
    return subprocess.check_output(
        [str(MSYS_BASH), "-lc", "export PATH=/ucrt64/bin:/usr/bin:$PATH; " + command,
         "cbcbox-capture", *args], text=True,
    )


def msys_path(path):
    path = Path(path).resolve()
    if not path.drive:
        raise ValueError(f"Expected an absolute Windows path: {path}")
    return "/" + path.drive[0].lower() + path.as_posix()[2:]


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def capture(dist, output):
    output.mkdir(parents=True, exist_ok=False)
    dlls = sorted((dist / "bin").glob("*.dll"))
    if not dlls:
        raise RuntimeError(f"No DLLs found in {dist / 'bin'}")
    packages = {}
    for dll in dlls:
        if BUILT_DLL.fullmatch(dll.name):
            continue
        installed = SYSTEM_BIN / dll.name
        if not installed.is_file():
            raise RuntimeError(f"Unknown bundled DLL: {dll.name}")
        digest = sha256(installed)
        if sha256(dll) != digest:
            raise RuntimeError(f"Bundled DLL differs from installed package: {dll.name}")
        package = msys('pacman -Qoq -- "$1"', f"/ucrt64/bin/{dll.name}").strip()
        if not PACKAGE_PART.fullmatch(package):
            raise RuntimeError(f"Invalid pacman owner for {dll.name}: {package!r}")
        query = msys('pacman -Q -- "$1"', package).strip().split()
        if len(query) != 2 or query[0] != package:
            raise RuntimeError(f"Could not identify installed package: {package}")
        version = query[1]
        desc = MSYS_ROOT / "var/lib/pacman/local" / f"{package}-{version}" / "desc"
        fields = parse_pacman_desc(desc.read_text(encoding="utf-8"))
        base, source_version = source_package(fields)
        if source_version != version:
            raise RuntimeError(f"Installed package version disagrees with metadata: {package}")
        key = (base, version)
        record = packages.setdefault(key, {"packages": {}, "base": base, "version": version})
        record["packages"].setdefault(package, {})[dll.name] = digest
    if not packages:
        raise RuntimeError("No packaged MSYS2 runtime DLLs were found")

    for (base, version), record in packages.items():
        filename = f"{base}-{version}.src.tar.zst"
        target = output / filename
        url = f"https://repo.msys2.org/mingw/sources/{filename}"
        subprocess.run(["curl", "--fail", "--location", "--retry", "5", "--retry-all-errors",
                        "--output", str(target), url], check=True)
        archive = msys_path(target)
        msys('zstd -t -- "$1"', archive)
        info = msys('tar --zstd -xOf "$1" "$2"', archive, f"{base}/.SRCINFO")
        for package in record["packages"]:
            validate_srcinfo(info, base, version, package)
        record.update({"archive": filename, "sha256": sha256(target), "url": url})
    (output / "manifest.json").write_text(
        json.dumps(sorted(packages.values(), key=lambda item: (item["base"], item["version"])),
                   indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("MSYS2 source capture requires Windows")
    capture(args.dist, args.output)


if __name__ == "__main__":
    main()
