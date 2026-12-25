"""Tests for source-clone retries without importing the build driver."""

import importlib.util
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
