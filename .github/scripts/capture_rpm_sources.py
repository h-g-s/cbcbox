"""Retain signed vendor source RPMs for bundled runtime libraries."""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path


PROFILES = {
    "centos7": {
        "key_url": "https://www.centos.org/keys/RPM-GPG-KEY-CentOS-7",
        "key_sha256": "8b48b04b336bd725b9e611c441c65456a4168083c4febc28e88828d8ec14827f",
        "source_url": "https://vault.centos.org/7.9.2009/os/Source/SPackages/",
    },
    "alma8": {
        "key_url": "https://repo.almalinux.org/almalinux/RPM-GPG-KEY-AlmaLinux",
        "key_sha256": "2cbe597b108cefbf571d8d430d238d0a7a6575eebf6c80649be5e10c323e7023",
        "source_url": "https://vault.almalinux.org/8.10/BaseOS/Source/Packages/",
    },
}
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


def capture(metadata_file, output, distribution):
    profile = PROFILES[distribution]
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
        key = work / "vendor-key"
        download(profile["key_url"], key)
        if sha256(key) != profile["key_sha256"]:
            raise RuntimeError(f"{distribution} signing key does not match the pinned checksum")
        rpm(db, "--initdb")
        rpm(db, "--import", key)
        manifest = []
        for filename, bundled in sorted(sources.items()):
            target = output / filename
            url = profile["source_url"] + filename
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
                "distribution": distribution,
                "bundled_libraries": bundled,
            })
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distribution", choices=sorted(PROFILES), required=True)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    capture(args.metadata, args.output, args.distribution)


if __name__ == "__main__":
    main()
