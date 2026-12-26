import hashlib
import importlib.util
import json
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location(
    "capture_homebrew_sources",
    Path(__file__).resolve().parents[1] / ".github/scripts/capture_homebrew_sources.py",
)
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def formula():
    return {
        "name": "gcc",
        "revision": 0,
        "versions": {"stable": "16.2.0"},
        "bottle": {"stable": {"rebuild": 1, "files": {"arm64_sequoia": {
            "sha256": sha(b"bottle"),
            "url": "https://ghcr.io/v2/homebrew/core/gcc/blobs/sha256:" + sha(b"bottle"),
        }}}},
        "local_patch_checksums": {"Patches/gcc/fix.diff": sha(b"patch")},
        "urls": {"stable": {
            "url": "https://example.test/gcc-16.2.0.tar.xz", "checksum": sha(b"source"),
        }},
    }


def test_registry_manifest_identifies_recipe_and_verifies_digest(monkeypatch):
    f = formula()
    revision = "a" * 40
    ref = "16.2.0.arm64_sequoia.1"
    data = json.dumps({
        "annotations": {
            "org.opencontainers.image.ref.name": ref,
            "sh.brew.bottle.digest": sha(b"bottle"),
            "org.opencontainers.image.revision": revision,
            "org.opencontainers.image.source":
                f"https://github.com/homebrew/homebrew-core/blob/{revision}/Formula/g/gcc.rb",
        },
        "layers": [{"digest": "sha256:" + sha(b"bottle")}],
    }).encode()
    index = json.dumps({"manifests": [{
        "digest": "sha256:" + sha(data),
        "annotations": {"org.opencontainers.image.ref.name": ref},
    }]}).encode()

    def fetch(url, headers=None):
        if "/token?" in url:
            return b'{"token": "token"}'
        if url.endswith("/16.2.0-1"):
            return index
        return data

    monkeypatch.setattr(capture, "fetch", fetch)
    raw, manifest, commit, recipe = capture.registry_manifest(f)
    assert raw == data
    assert manifest == "sha256:" + sha(data)
    assert commit == revision
    assert recipe == "Formula/g/gcc.rb"
    monkeypatch.setattr(capture, "fetch", lambda url, headers=None:
                        b'{"token": "token"}' if "/token?" in url else
                        index if url.endswith("/16.2.0-1") else b"tampered")
    with pytest.raises(ValueError, match="manifest digest mismatch"):
        capture.registry_manifest(f)


@pytest.mark.parametrize("failure", [None, "changed", "unsupported_patch"])
def test_capture_checks_reinstalled_runtime(tmp_path, monkeypatch, failure):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("RUNNER_ENVIRONMENT", "github-hosted")
    f = formula()
    library = tmp_path / "libgfortran.dylib"
    library.write_bytes(b"installed")
    bottle = tmp_path / "cache.tar.gz"
    bottle.write_bytes(b"bottle")
    metadata = tmp_path / "metadata.json"
    receipt = {"poured_from_bottle": True,
               "source": {"tap": "homebrew/core", "versions": {"stable": "16.2.0"}}}
    (tmp_path / "INSTALL_RECEIPT.json").write_text(json.dumps(receipt))
    metadata.write_text(json.dumps({
        library.name: {
            "path": str(library),
            "sha256": sha(b"installed"),
            "package": {
                "formula": "gcc",
                "brew_info": {"formulae": [f]},
                "receipt": receipt,
            },
        }
    }))
    recipe = ('stable do\n  sha256 "' + sha(b"source") + '"\n'
              '  patch do\n    file "Patches/gcc/fix.diff"\n  end\nend\n').encode()
    if failure == "unsupported_patch":
        recipe += b"patch :DATA\n"
    monkeypatch.setattr(capture, "registry_manifest",
                        lambda f: (b"{}", "sha256:" + "b" * 64, "a" * 40, "Formula/g/gcc.rb"))
    monkeypatch.setattr(capture, "fetch",
                        lambda url, headers=None: recipe if url.endswith("gcc.rb") else b"patch")
    monkeypatch.setattr(capture, "download", lambda url, target: target.write_bytes(b"source"))

    def brew(*args):
        if args[0] == "--cache":
            return str(bottle)
        if args[0] == "reinstall" and failure == "changed":
            library.write_bytes(b"changed")
        return ""

    monkeypatch.setattr(capture, "brew", brew)
    output = tmp_path / "out"
    if failure:
        message = ("Reinstalled Homebrew runtime differs" if failure == "changed"
                   else "unsupported or changed patches")
        with pytest.raises(ValueError, match=message):
            capture.capture(metadata, output)
        assert not (output / "manifest.json").exists()
    else:
        capture.capture(metadata, output)
        result = json.loads((output / "manifest.json").read_text())
        assert result["bottle_sha256"] == sha(b"bottle")
        assert result["source_revision"] == "a" * 40
        assert (output / "installed" / library.name).read_bytes() == b"installed"


def test_refuses_to_reinstall_outside_hosted_ci(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    with pytest.raises(RuntimeError, match="restricted"):
        capture.capture(tmp_path / "metadata.json", tmp_path / "out")
