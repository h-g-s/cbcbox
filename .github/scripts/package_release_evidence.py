"""Verify and package native source evidence for a draft release."""

import argparse
import hashlib
import json
import re
import tarfile
from pathlib import Path, PurePosixPath


ARTIFACTS = (
    "project-sources",
    "runtime-sources-linux-arm64-generic", "runtime-sources-linux-arm64-debug",
    "runtime-sources-linux-x64-generic", "runtime-sources-linux-x64-avx2",
    "runtime-sources-linux-x64-debug",
    "runtime-sources-macos-arm64-generic", "runtime-sources-macos-arm64-debug",
    "runtime-sources-macos-intel-generic", "runtime-sources-macos-intel-avx2",
    "runtime-sources-macos-intel-debug",
    "runtime-sources-windows-generic", "runtime-sources-windows-avx2",
    "runtime-sources-windows-debug",
)
SHA256 = re.compile(r"[0-9a-f]{64}")
BINARIES = (
    "cbcbox-linux-x86_64.tar.gz", "cbcbox-linux-aarch64.tar.gz",
    "cbcbox-macos-x86_64.tar.gz", "cbcbox-macos-arm64.tar.gz",
    "cbcbox-windows-x86_64.zip",
    "cbcbox-setup-linux-x86_64.run", "cbcbox-setup-linux-aarch64.run",
    "cbcbox-setup-macos-x86_64.pkg", "cbcbox-setup-macos-arm64.pkg",
    "cbcbox-debug-linux-x86_64.tar.gz", "cbcbox-debug-linux-aarch64.tar.gz",
    "cbcbox-debug-macos-x86_64.tar.gz", "cbcbox-debug-macos-arm64.tar.gz",
    "cbcbox-debug-windows-x86_64.zip",
)


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def verified_file(root, name, expected):
    parts = PurePosixPath(name).parts
    if (not parts or any(part in ("", ".", "..") for part in parts)
            or PurePosixPath(name).is_absolute() or not SHA256.fullmatch(expected)):
        raise ValueError(f"Invalid evidence path or checksum: {name!r}")
    path = root.joinpath(*parts)
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError as error:
        raise ValueError(f"Evidence path escapes its artifact: {name!r}") from error
    if not path.is_file() or path.is_symlink() or digest(path) != expected:
        raise ValueError(f"Evidence checksum mismatch: {path}")


def verify_project(root, manifest, lock, commit):
    expected = {**lock, "cbcbox": commit}
    if set(manifest) != set(expected):
        raise ValueError("Project source evidence is incomplete")
    for name, revision in expected.items():
        record = manifest[name]
        if record["revision"] != revision:
            raise ValueError(f"Project source revision mismatch: {name}")
        verified_file(root, record["archive"], record["sha256"])


def verify_packages(root, manifest, platform):
    if not isinstance(manifest, list) or not manifest:
        raise ValueError(f"Missing {platform} source packages")
    libraries = set()
    for package in manifest:
        verified_file(root, package["archive"], package["sha256"])
        if platform == "windows":
            groups = package["packages"]
            names = [name for files in groups.values() for name in files]
            hashes = [value for files in groups.values() for value in files.values()]
        else:
            groups = package["bundled_libraries"]
            names = list(groups)
            hashes = [record["sha256"] for record in groups.values()]
        if (not names or any(not SHA256.fullmatch(value) for value in hashes)
                or len(set(names)) != len(names) or libraries.intersection(names)):
            raise ValueError(f"Invalid {platform} runtime-to-source mapping")
        libraries.update(names)


def verify_homebrew(root, manifest):
    verified_file(root, "bottle.tar.gz", manifest["bottle_sha256"])
    verified_file(root, manifest["upstream_archive"], manifest["upstream_sha256"])
    verified_file(root, manifest["recipe"], manifest["recipe_sha256"])
    manifest_digest = manifest["bottle_manifest"]
    if not manifest_digest.startswith("sha256:"):
        raise ValueError("Invalid Homebrew bottle manifest digest")
    verified_file(root, "bottle-manifest.json", manifest_digest[7:])
    bottle_manifest = json.loads((root / "bottle-manifest.json").read_text(encoding="utf-8"))
    annotations = bottle_manifest["annotations"]
    revision = manifest["source_revision"]
    source = f'https://github.com/homebrew/homebrew-core/blob/{revision}/{manifest["recipe"]}'
    if (not re.fullmatch(r"[0-9a-f]{40}", revision)
            or annotations.get("org.opencontainers.image.revision") != revision
            or annotations.get("org.opencontainers.image.source") != source
            or annotations.get("org.opencontainers.image.ref.name") != manifest["bottle_ref"]
            or annotations.get("sh.brew.bottle.digest") != manifest["bottle_sha256"]
            or [item["digest"] for item in bottle_manifest["layers"]]
            != [f'sha256:{manifest["bottle_sha256"]}']):
        raise ValueError("Homebrew bottle is not linked to the retained recipe")
    for name, checksum in manifest["patches"].items():
        verified_file(root, name, checksum)
    libraries = manifest["installed_runtime_sha256"]
    if not libraries:
        raise ValueError("No verified Homebrew runtimes")
    packages = json.loads((root / "packages.json").read_text(encoding="utf-8"))
    if set(packages) != set(libraries):
        raise ValueError("Homebrew runtime mapping does not match the retained packages")
    receipt = json.loads((root / "reinstalled-receipt.json").read_text(encoding="utf-8"))
    if (not receipt["poured_from_bottle"] or receipt["source"]["tap"] != "homebrew/core"
            or receipt["source"]["versions"]["stable"] != manifest["version"]):
        raise ValueError("Homebrew reinstallation receipt does not match the bottle")
    for name, checksum in libraries.items():
        if packages[name]["sha256"] != checksum or packages[name]["package"]["formula"] != manifest["formula"]:
            raise ValueError(f"Homebrew package mapping mismatch: {name}")
        verified_file(root, f"installed/{name}", checksum)


def release_binaries(standalone):
    assets = [standalone / name for name in BINARIES]
    if any(not path.is_file() for path in assets):
        raise ValueError("Missing standalone release binaries")
    for pattern, count in (("*-setup-windows-x86_64.exe", 1), ("*.deb", 2), ("*.rpm", 2)):
        matches = sorted(standalone.glob(pattern))
        if len(matches) != count or any(not path.is_file() for path in matches):
            raise ValueError(f"Unexpected number of standalone assets: {pattern}")
        assets.extend(matches)
    return assets


def package(sources, output, lock, commit, standalone):
    binaries = release_binaries(standalone)
    output.mkdir(parents=True, exist_ok=False)
    assets = []
    for name in ARTIFACTS:
        root = sources / name
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        if name == "project-sources":
            verify_project(root, manifest, lock, commit)
        elif name.startswith("runtime-sources-macos-"):
            verify_homebrew(root, manifest)
        else:
            verify_packages(root, manifest, "windows" if "-windows-" in name else "linux")
        for path in root.rglob("*"):
            if path.is_symlink():
                raise ValueError(f"Unexpected symlink in source evidence: {path}")
        target = output / f"{name}.tar"
        with tarfile.open(target, "w") as archive:
            archive.add(root, arcname=name)
        if target.stat().st_size >= 2 * 1024 ** 3:
            raise ValueError(f"Release evidence exceeds GitHub's per-asset limit: {target}")
        assets.append(target)
    assets.extend(binaries)
    if len({path.name for path in assets}) != len(assets):
        raise ValueError("Release asset names must be unique")
    (output / "SHA256SUMS").write_text(
        "".join(f"{digest(path)}  {path.name}\n" for path in sorted(assets, key=lambda p: p.name)),
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("standalone", type=Path)
    parser.add_argument("--source-lock", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    lock = json.loads(args.source_lock.read_text(encoding="utf-8"))
    package(args.sources, args.output, lock, args.commit, args.standalone)


if __name__ == "__main__":
    main()
