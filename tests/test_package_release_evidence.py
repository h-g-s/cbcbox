import hashlib
import importlib.util
import json
import tarfile
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location(
    "package_release_evidence",
    Path(__file__).resolve().parents[1] / ".github/scripts/package_release_evidence.py",
)
package = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package)


def sha(content):
    return hashlib.sha256(content).hexdigest()


def test_verifies_source_archive_and_rejects_tampering(tmp_path):
    archive = tmp_path / "source.rpm"
    archive.write_bytes(b"source")
    records = [{
        "archive": archive.name,
        "sha256": sha(b"source"),
        "bundled_libraries": {"libgfortran.so.5": {"sha256": sha(b"runtime")}},
    }]
    package.verify_packages(tmp_path, records, "linux")
    archive.write_bytes(b"modified")
    with pytest.raises(ValueError, match="checksum mismatch"):
        package.verify_packages(tmp_path, records, "linux")


def test_rejects_duplicate_runtime_mapping(tmp_path):
    (tmp_path / "source.rpm").write_bytes(b"source")
    record = {
        "archive": "source.rpm", "sha256": sha(b"source"),
        "bundled_libraries": {"libgfortran.so.5": {"sha256": sha(b"runtime")}},
    }
    with pytest.raises(ValueError, match="runtime-to-source"):
        package.verify_packages(tmp_path, [record, record], "linux")


def test_rejects_evidence_path_escape(tmp_path):
    with pytest.raises(ValueError, match="Invalid evidence path"):
        package.verified_file(tmp_path, "../source.rpm", sha(b"source"))


def test_rejects_missing_standalone_assets(tmp_path):
    with pytest.raises(ValueError, match="Missing standalone"):
        package.release_binaries(tmp_path)


def test_homebrew_bottle_must_identify_the_retained_recipe(tmp_path):
    revision = "a" * 40
    bottle = b"bottle"
    recipe = b"recipe"
    source = b"source"
    runtime = b"runtime"
    recipe_path = "Formula/g/gcc.rb"
    bottle_manifest = json.dumps({
        "annotations": {
            "org.opencontainers.image.revision": revision,
            "org.opencontainers.image.source":
                f"https://github.com/homebrew/homebrew-core/blob/{revision}/{recipe_path}",
            "org.opencontainers.image.ref.name": "16.2.0.arm64_sequoia.1",
            "sh.brew.bottle.digest": sha(bottle),
        },
        "layers": [{"digest": "sha256:" + sha(bottle)}],
    }).encode()
    (tmp_path / "Formula/g").mkdir(parents=True)
    (tmp_path / "installed").mkdir()
    (tmp_path / "bottle.tar.gz").write_bytes(bottle)
    (tmp_path / "source.tar.xz").write_bytes(source)
    (tmp_path / recipe_path).write_bytes(recipe)
    (tmp_path / "bottle-manifest.json").write_bytes(bottle_manifest)
    (tmp_path / "installed/lib.dylib").write_bytes(runtime)
    (tmp_path / "packages.json").write_text(json.dumps({
        "lib.dylib": {"sha256": sha(runtime), "package": {"formula": "gcc"}}
    }))
    (tmp_path / "reinstalled-receipt.json").write_text(json.dumps({
        "poured_from_bottle": True,
        "source": {"tap": "homebrew/core", "versions": {"stable": "16.2.0"}},
    }))
    manifest = {
        "formula": "gcc", "version": "16.2.0", "bottle_sha256": sha(bottle),
        "upstream_archive": "source.tar.xz", "upstream_sha256": sha(source),
        "recipe": recipe_path, "recipe_sha256": sha(recipe), "source_revision": revision,
        "bottle_manifest": "sha256:" + sha(bottle_manifest),
        "bottle_ref": "16.2.0.arm64_sequoia.1", "patches": {},
        "installed_runtime_sha256": {"lib.dylib": sha(runtime)},
    }
    package.verify_homebrew(tmp_path, manifest)
    manifest["source_revision"] = "b" * 40
    with pytest.raises(ValueError, match="not linked"):
        package.verify_homebrew(tmp_path, manifest)


def test_packages_checked_evidence_and_binary_checksums(tmp_path, monkeypatch):
    monkeypatch.setattr(package, "ARTIFACTS", ("project-sources", "runtime-sources-linux-test"))
    monkeypatch.setattr(
        package, "BINARIES",
        ("cbcbox-linux-x86_64.tar.gz", "cbcbox-debug-linux-x86_64.tar.gz"),
    )
    source = tmp_path / "sources"
    project = source / "project-sources"
    linux = source / "runtime-sources-linux-test"
    project.mkdir(parents=True)
    linux.mkdir()
    (project / "project.tar.gz").write_bytes(b"project")
    (project / "manifest.json").write_text(json.dumps({
        "cbcbox": {"archive": "project.tar.gz", "revision": "a" * 40, "sha256": sha(b"project")}
    }))
    (linux / "source.rpm").write_bytes(b"rpm")
    (linux / "manifest.json").write_text(json.dumps([{
        "archive": "source.rpm", "sha256": sha(b"rpm"),
        "bundled_libraries": {"libgfortran.so.5": {"sha256": sha(b"runtime")}},
    }]))
    standalone = tmp_path / "standalone"
    standalone.mkdir()
    for name in ("cbcbox-linux-x86_64.tar.gz", "cbcbox-debug-linux-x86_64.tar.gz",
                 "cbcbox-1-setup-windows-x86_64.exe",
                 "a.deb", "b.deb", "a.rpm", "b.rpm"):
        (standalone / name).write_bytes(b"binary")
    output = tmp_path / "release"
    package.package(source, output, {}, "a" * 40, standalone)
    with tarfile.open(output / "project-sources.tar") as archive:
        assert archive.extractfile("project-sources/project.tar.gz").read() == b"project"
    sums = (output / "SHA256SUMS").read_text()
    assert f'{sha(b"binary")}  cbcbox-linux-x86_64.tar.gz\n' in sums
    assert f'{sha(b"binary")}  cbcbox-debug-linux-x86_64.tar.gz\n' in sums
