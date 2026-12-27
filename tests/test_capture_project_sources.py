import importlib.util
import json
import subprocess
import tarfile
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location(
    "capture_project_sources",
    Path(__file__).resolve().parents[1] / ".github/scripts/capture_project_sources.py",
)
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)


def test_archives_only_the_verified_commit(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.invalid"], check=True)
    (repo / "source.txt").write_text("committed")
    subprocess.run(["git", "-C", str(repo), "add", "source.txt"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "source"], check=True)
    revision = capture.git(repo, "rev-parse", "HEAD")
    (repo / "source.txt").write_text("modified")
    output = tmp_path / "output"
    output.mkdir()
    record = capture.archive_component(repo, "Example", revision, output)
    with tarfile.open(output / record["archive"]) as archive:
        assert archive.extractfile("Example/source.txt").read() == b"committed"
    assert record["sha256"] == capture.sha256(output / record["archive"])
    with pytest.raises(ValueError, match="does not match"):
        capture.archive_component(repo, "Example", "0" * 40, output)


def test_captures_project_and_locked_dependencies(tmp_path):
    def init(repo):
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.invalid"], check=True)

    def commit(repo, filename):
        subprocess.run(["git", "-C", str(repo), "add", filename], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-qm", "source"], check=True)
        return capture.git(repo, "rev-parse", "HEAD")

    root = tmp_path / "project"
    init(root)
    lock = {}
    for name, dirname in (("Cbc", "Cbc"), ("OpenBLAS", "OpenBLAS-v1")):
        repo = root / dirname
        init(repo)
        (repo / "source.txt").write_text(name)
        lock[name] = commit(repo, "source.txt")
    (root / "source-lock.json").write_text(json.dumps(lock))
    patch = root / "patches/openblas/fix.patch"
    patch.parent.mkdir(parents=True)
    patch.write_bytes(b"fix\n")
    subprocess.run(["git", "-C", str(root), "add", "patches"], check=True)
    project_revision = commit(root, "source-lock.json")
    patches = [{"name": "fix.patch", "sha256": capture.sha256(patch)}]
    dist = root / "dist"
    manifest = dist / "share/doc/cbcbox/sources.json"
    manifest.parent.mkdir(parents=True)
    sources = {
        name: {"revision": revision, "url": "https://example.invalid/repo"}
        for name, revision in lock.items()
    }
    sources["OpenBLAS"]["patches"] = patches
    manifest.write_text(json.dumps(sources))
    output = root / "evidence"
    capture.capture(root, dist, output, project_revision)
    result = json.loads((output / "manifest.json").read_text())
    assert set(result) == {"cbcbox", "Cbc", "OpenBLAS"}
    assert result["Cbc"]["revision"] == lock["Cbc"]
    assert result["OpenBLAS"]["patches"] == patches
    assert all((output / item["archive"]).is_file() for item in result.values())

    sources["OpenBLAS"]["patches"] = [{"name": "fix.patch", "sha256": "0" * 64}]
    manifest.write_text(json.dumps(sources))
    with pytest.raises(ValueError, match="patch fix.patch"):
        capture.capture(root, dist, root / "evidence-bad", project_revision)
