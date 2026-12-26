"""Retain signed CentOS 7 source RPMs for bundled runtime libraries."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path


KEY_URL = "https://www.centos.org/keys/RPM-GPG-KEY-CentOS-7"
KEY_SHA256 = "8b48b04b336bd725b9e611c441c65456a4168083c4febc28e88828d8ec14827f"
SOURCE_URL = "https://vault.centos.org/7.9.2009/os/Source/SPackages/"
SOURCE_NAME = re.compile(r"[A-Za-z0-9._+~-]+\.src\.rpm")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url, target):
    with urllib.request.urlopen(url, timeout=120) as response, target.open("wb") as file:
        shutil.copyfileobj(response, file)


def rpm(db, *args):
    return subprocess.check_output(
        ["rpm", "--dbpath", str(db), *map(str, args)], text=True
    )


def capture(metadata_file, output):
    libraries = json.loads(metadata_file.read_text(encoding="utf-8"))
    sources = {}
    for name, library in libraries.items():
        filename = library["package"]["source_rpm"]
        if not SOURCE_NAME.fullmatch(filename):
            raise ValueError(f"Invalid source RPM name: {filename!r}")
        sources.setdefault(filename, {})[name] = library
    if not sources:
        raise RuntimeError("No packaged runtime sources to capture")

    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="cbcbox-rpm-") as work:
        work = Path(work)
        db = work / "rpmdb"
        db.mkdir()
        key = work / "centos7-key"
        download(KEY_URL, key)
        if sha256(key) != KEY_SHA256:
            raise RuntimeError("CentOS 7 signing key does not match the pinned checksum")
        rpm(db, "--initdb")
        rpm(db, "--import", key)
        manifest = []
        for filename, bundled in sorted(sources.items()):
            target = output / filename
            url = SOURCE_URL + filename
            download(url, target)
            signature = rpm(db, "-Kv", target)
            if not any("signature" in line.lower() and line.rstrip().endswith(": OK")
                       for line in signature.splitlines()):
                raise RuntimeError(f"No valid RPM signature for {filename}")
            identity = rpm(db, "-qp", "--qf", "%{NAME}-%{VERSION}-%{RELEASE}.src.rpm", target)
            if identity.strip() != filename:
                raise RuntimeError(f"Source RPM identity mismatch: {filename}")
            files = rpm(db, "-qpl", target).splitlines()
            if not any(name.endswith(".spec") for name in files):
                raise RuntimeError(f"Source RPM has no spec file: {filename}")
            if not any(re.fullmatch(r"gcc[^/]*\.tar\.(?:gz|bz2|xz|zst)", name) for name in files):
                raise RuntimeError(f"Source RPM has no GCC source archive: {filename}")
            manifest.append({
                "archive": filename,
                "sha256": sha256(target),
                "url": url,
                "bundled_libraries": bundled,
            })
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    capture(args.metadata, args.output)


if __name__ == "__main__":
    main()
