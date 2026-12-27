"""Tests for source-clone retries without importing the build driver."""

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location(
    "cbcbox_build", Path(__file__).resolve().parents[1] / "cbcbox_build.py"
)
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def test_clone_retries_failed_attempts_and_keeps_only_success(tmp_path, monkeypatch):
    calls = []
    delays = []

    def clone(cmd, check):
        assert check
        dest = Path(cmd[-1])
        dest.mkdir()
        (dest / "marker").write_text(str(len(calls)))
        calls.append(cmd)
        if len(calls) < 3:
            raise subprocess.CalledProcessError(128, cmd)

    monkeypatch.setattr(build.subprocess, "run", clone)
    monkeypatch.setattr(build.time, "sleep", delays.append)
    dest = tmp_path / "source"
    build.clone_source("https://example.invalid/repo", "master", dest)

    assert (dest / "marker").read_text() == "2"
    assert [cmd[1:6] for cmd in calls] == [
        ["clone", "--depth", "1", "--branch", "master"]
    ] * 3
    assert delays == [5, 10]
    assert list(tmp_path.iterdir()) == [dest]


def test_clone_gives_up_and_removes_partial_attempts(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(build.time, "sleep", lambda delay: None)

    def clone(cmd, check):
        calls.append(cmd)
        Path(cmd[-1]).mkdir()
        raise subprocess.CalledProcessError(128, cmd)

    monkeypatch.setattr(build.subprocess, "run", clone)
    with pytest.raises(subprocess.CalledProcessError):
        build.clone_source("https://example.invalid/repo", "master", tmp_path / "source")
    assert len(calls) == 3
    assert not list(tmp_path.iterdir())


def test_clone_never_overwrites_existing_destination(tmp_path):
    dest = tmp_path / "source"
    dest.mkdir()
    (dest / "marker").write_text("keep")
    with pytest.raises(FileExistsError):
        build.clone_source("https://example.invalid/repo", "master", dest)
    assert (dest / "marker").read_text() == "keep"


def test_clone_does_not_replace_destination_created_during_attempt(tmp_path, monkeypatch):
    dest = tmp_path / "source"

    def clone(cmd, check):
        Path(cmd[-1]).mkdir()
        dest.mkdir()
        (dest / "marker").write_text("keep")

    monkeypatch.setattr(build.subprocess, "run", clone)
    with pytest.raises(FileExistsError):
        build.clone_source("https://example.invalid/repo", "master", dest)
    assert (dest / "marker").read_text() == "keep"
    assert list(tmp_path.iterdir()) == [dest]


def test_tagged_checkout_is_reused_without_pull(tmp_path, monkeypatch):
    dest = tmp_path / "source"
    clones = []

    def clone(url, tag, directory):
        clones.append(tag)
        directory.mkdir()

    def git(args, *, text):
        assert text
        return "" if "status" in args else "revision\n"

    monkeypatch.setattr(build, "clone_source", clone)
    monkeypatch.setattr(build.subprocess, "check_output", git)
    assert build.clone_tagged_source("url", "v0.3.34", dest) == "revision"
    assert build.clone_tagged_source("url", "v0.3.34", dest) == "revision"
    assert clones == ["v0.3.34"]


@pytest.mark.parametrize("head,tag,changes", [
    ("wrong", "expected", ""),
    ("expected", "expected", " M source.c\n"),
])
def test_tagged_checkout_rejects_wrong_or_modified_source(tmp_path, monkeypatch, head, tag, changes):
    dest = tmp_path / "source"
    dest.mkdir()

    def git(args, *, text):
        if "status" in args:
            return changes
        return head if args[-1] == "HEAD" else tag

    monkeypatch.setattr(build.subprocess, "check_output", git)
    with pytest.raises(RuntimeError, match="refusing"):
        build.clone_tagged_source("url", "v0.3.34", dest)


def test_pinned_checkout_uses_locked_commit_and_preserves_existing_changes(tmp_path):
    repo = tmp_path / "upstream"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "master", str(repo)], check=True)
    def commit(contents):
        (repo / "source").write_text(contents)
        subprocess.run(["git", "-C", str(repo), "add", "source"], check=True)
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=Test",
                        "-c", "user.email=test@example.invalid", "commit", "-m", contents],
                       check=True, capture_output=True)
        return subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                       text=True).strip()

    locked = commit("first")
    newer = commit("second")
    dest = tmp_path / "checkout"
    assert build.clone_pinned_source(repo.as_uri(), "master", locked, dest) == locked
    assert (dest / "source").read_text() == "first"
    assert build.clone_pinned_source(repo.as_uri(), "master", locked, dest) == locked
    with pytest.raises(RuntimeError, match="refusing"):
        build.clone_pinned_source(repo.as_uri(), "master", newer, dest)
    (dest / "source").write_text("local work")
    with pytest.raises(RuntimeError, match="refusing"):
        build.clone_pinned_source(repo.as_uri(), "master", locked, dest)
    assert (dest / "source").read_text() == "local work"


def test_pinned_checkout_rejects_invalid_revision_without_cloning(tmp_path):
    with pytest.raises(ValueError, match="Invalid source revision"):
        build.clone_pinned_source("url", "master", "--upload-pack=bad", tmp_path / "source")
    assert not list(tmp_path.iterdir())


def test_prebuilt_manifest_must_match_every_locked_source(tmp_path):
    manifest = tmp_path / "sources.json"
    manifest.write_text(json.dumps({"Cbc": {"revision": "one"}, "Clp": {"revision": "two"}}))
    build.verify_source_manifest(manifest, {"Cbc": "one", "Clp": "two"})
    with pytest.raises(RuntimeError, match="Clp"):
        build.verify_source_manifest(manifest, {"Cbc": "one", "Clp": "different"})
    with pytest.raises(RuntimeError, match="Osi"):
        build.verify_source_manifest(manifest, {"Osi": "missing"})


def test_source_patches_apply_once_and_reject_unexpected_changes(tmp_path):
    repo = tmp_path / "source"
    repo.mkdir()
    git = ["git", "-C", str(repo)]
    subprocess.run([*git, "init", "-q"], check=True)
    (repo / "source.c").write_text("one\n")
    subprocess.run([*git, "add", "source.c"], check=True)
    subprocess.run([*git, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "base"], check=True)
    (repo / "source.c").write_text("two\n")
    patch = tmp_path / "fix.patch"
    patch.write_text("Description.\n\n" + subprocess.check_output([*git, "diff"], text=True))
    subprocess.run([*git, "checkout", "-q", "--", "source.c"], check=True)

    records = build.apply_source_patches(repo, [patch])
    assert (repo / "source.c").read_text() == "two\n"
    assert records == [{"name": "fix.patch", "sha256": build.hashlib.sha256(
        patch.read_bytes()).hexdigest()}]
    assert build.apply_source_patches(repo, [patch]) == records
    assert (repo / "source.c").read_text() == "two\n"

    (repo / "source.c").write_text("local work\n")
    with pytest.raises(RuntimeError, match="refusing"):
        build.apply_source_patches(repo, [patch])
    assert (repo / "source.c").read_text() == "local work\n"


def test_prebuilt_manifest_must_record_expected_patches(tmp_path):
    manifest = tmp_path / "sources.json"
    patches = {"OpenBLAS": [{"name": "fix.patch", "sha256": "a" * 64}]}
    manifest.write_text(json.dumps({"OpenBLAS": {"revision": "one"}}))
    with pytest.raises(RuntimeError, match="patches"):
        build.verify_source_manifest(manifest, {"OpenBLAS": "one"}, patches)
    manifest.write_text(json.dumps(
        {"OpenBLAS": {"revision": "one", "patches": patches["OpenBLAS"]}}))
    build.verify_source_manifest(manifest, {"OpenBLAS": "one"}, patches)
