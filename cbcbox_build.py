"""Helpers used when building the native solver stack."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path


def stage_release_payload(source_root, staging_root, system):
    """Stage only release variants, even when debug build trees are present."""
    source_root = Path(source_root)
    staging_root = Path(staging_root)
    variants = ["cbc_dist"]
    if (source_root / "cbc_dist_avx2").is_dir():
        variants.append("cbc_dist_avx2")
    for variant in variants:
        target = staging_root / variant
        shutil.copytree(source_root / variant, target, dirs_exist_ok=True)
        if system == "Linux":
            prune_linux_wheel_payload(target)
    return variants


def prune_linux_wheel_payload(dist_dir):
    """Keep runtime/linker names, but omit redundant aliases and Osi test libraries."""
    root = Path(dist_dir)
    libraries = root / "lib"
    records = {}
    needed = set()
    for directory in (root / "bin", libraries):
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*")):
            if not path.is_file():
                continue
            with path.open("rb") as file:
                if file.read(4) != b"\x7fELF":
                    continue
            dynamic = subprocess.check_output(
                ["readelf", "--wide", "--dynamic", str(path)],
                text=True, env=dict(os.environ, LC_ALL="C"),
            )
            needed.update(re.findall(r"\(NEEDED\).*?\[(.*?)\]", dynamic))
            sonames = re.findall(r"\(SONAME\).*?\[(.*?)\]", dynamic)
            if path.parent == libraries and sonames:
                records[path] = sonames[0]

    remove = set()
    for path, soname in records.items():
        match = re.fullmatch(r"(.+\.so)(?:\.\d+)*", soname)
        if not match or path.name in (soname, match[1]) or path.name in needed:
            continue
        canonical = libraries / soname
        if (canonical in records and records[canonical] == soname
                and path.read_bytes() == canonical.read_bytes()):
            remove.add(path)

    test_libraries = [
        path for path in libraries.glob("libOsiCommonTest.so*") if path.is_file()
    ]
    if test_libraries and not any(
        path.name in needed or records.get(path) in needed for path in test_libraries
    ):
        remove.update(test_libraries)
        metadata = libraries / "pkgconfig" / "osi-unittests.pc"
        if metadata.is_file():
            remove.add(metadata)

    removed = sorted(str(path.relative_to(root)) for path in remove)
    for relative in removed:
        (root / relative).unlink()
    if removed:
        print(f"[cbcbox] pruned wheel payload {root.name}: {', '.join(removed)}")
    return removed


def record_runtime_origin(origins, name, source):
    """Record the original bytes and real path before a bundled library is patched."""
    digest = hashlib.sha256()
    with open(source, "rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    if name in origins:
        raise RuntimeError(f"Duplicate bundled runtime name: {name}")
    origins[name] = {"path": os.path.realpath(source), "sha256": digest.hexdigest()}


def clone_source(url, branch, dest):
    """Clone a source tree, retrying failed attempts without touching dest."""
    if os.path.lexists(dest):
        raise FileExistsError(f"Clone destination already exists: {dest}")

    parent = os.path.dirname(os.path.abspath(dest))
    with tempfile.TemporaryDirectory(prefix=".cbc-clone-", dir=parent) as work:
        for attempt in range(1, 4):
            candidate = os.path.join(work, f"attempt-{attempt}")
            cmd = ["git", "clone", "--depth", "1", "--branch", branch, url, candidate]
            print(f">>> git clone {url} (attempt {attempt}/3)", flush=True)
            try:
                subprocess.run(cmd, check=True)
            except subprocess.CalledProcessError:
                if attempt == 3:
                    raise
                delay = 5 * attempt
                print(f">>> clone failed; retrying in {delay}s", flush=True)
                time.sleep(delay)
                continue
            if os.path.lexists(dest):
                raise FileExistsError(f"Clone destination already exists: {dest}")
            os.rename(candidate, dest)
            return


def _git_tree(repo, *steps):
    """Write a tree from HEAD after running *steps* against a temporary index."""
    with tempfile.TemporaryDirectory(prefix=".cbc-index-") as work:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(work, "index"))
        subprocess.run(["git", "-C", repo, "read-tree", "HEAD"], check=True, env=env)
        for step in steps:
            subprocess.run(["git", "-C", repo, *step], check=True, env=env)
        return subprocess.check_output(
            ["git", "-C", repo, "write-tree"], text=True, env=env
        ).strip()


def apply_source_patches(repo, patches):
    """Patch a clean checkout, or verify that a reused one has exactly these patches.

    Returns name/SHA-256 records for the applied patch files.
    """
    patches = [os.path.abspath(p) for p in patches]
    expected = _git_tree(repo, ["apply", "--cached", *patches])
    worktree = ["add", "--update", "--", "."]
    actual = _git_tree(repo, worktree)
    if actual != expected:
        if actual != _git_tree(repo):
            raise RuntimeError(f"{repo} has unexpected local changes; refusing to patch it")
        # Patch the index, then check out the result so Git applies the
        # checkout's line-ending conversion (e.g. core.autocrlf on Windows).
        subprocess.run(["git", "-C", repo, "apply", "--cached", *patches], check=True)
        subprocess.run(["git", "-C", repo, "checkout", "--", "."], check=True)
        if _git_tree(repo, worktree) != expected:
            raise RuntimeError(f"{repo} does not match its expected patched source")
    return source_patch_records(patches)


def source_patch_records(patches):
    """Return name/SHA-256 records identifying *patches*."""
    records = []
    for patch in patches:
        with open(patch, "rb") as file:
            digest = hashlib.sha256(file.read()).hexdigest()
        records.append({"name": os.path.basename(patch), "sha256": digest})
    return records


def clone_tagged_source(url, tag, dest, *, allow_changes=False):
    """Clone or reuse a tag-specific checkout without modifying an existing tree.

    With *allow_changes*, local edits are left for the caller to verify.
    """
    if not os.path.lexists(dest):
        clone_source(url, tag, dest)
    head = subprocess.check_output(
        ["git", "-C", dest, "rev-parse", "HEAD"], text=True
    ).strip()
    tagged = subprocess.check_output(
        ["git", "-C", dest, "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}"],
        text=True,
    ).strip()
    if head != tagged:
        raise RuntimeError(f"{dest} is not checked out at {tag}; refusing to modify it")
    changes = subprocess.check_output(
        ["git", "-C", dest, "status", "--porcelain", "--untracked-files=no"],
        text=True,
    )
    if changes and not allow_changes:
        raise RuntimeError(f"{dest} has modified tracked files; refusing to build it as {tag}")
    return head


def clone_pinned_source(url, branch, revision, dest):
    """Clone a locked commit or safely reuse an unchanged matching checkout."""
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError(f"Invalid source revision: {revision!r}")
    if not os.path.lexists(dest):
        parent = os.path.dirname(os.path.abspath(dest))
        with tempfile.TemporaryDirectory(prefix=".cbc-pinned-", dir=parent) as work:
            candidate = os.path.join(work, "source")
            clone_source(url, branch, candidate)
            subprocess.run(
                ["git", "-C", candidate, "fetch", "--depth", "1", "origin", revision],
                check=True,
            )
            subprocess.run(
                ["git", "-C", candidate, "checkout", "--detach", revision], check=True
            )
            if os.path.lexists(dest):
                raise FileExistsError(f"Clone destination already exists: {dest}")
            os.rename(candidate, dest)
    head = subprocess.check_output(
        ["git", "-C", dest, "rev-parse", "HEAD"], text=True
    ).strip()
    changes = subprocess.check_output(
        ["git", "-C", dest, "status", "--porcelain", "--untracked-files=no"], text=True
    )
    if head != revision or changes:
        raise RuntimeError(f"{dest} is not clean at locked revision {revision}; refusing to modify it")
    return head


def verify_source_manifest(path, locked, patches=None):
    """Check recorded revisions and, for names in *patches*, the applied patch records."""
    with open(path, encoding="utf-8") as file:
        manifest = json.load(file)
    for name, revision in locked.items():
        if manifest.get(name, {}).get("revision") != revision:
            raise RuntimeError(f"{path}: {name} does not match the source lock")
    for name, records in (patches or {}).items():
        if manifest.get(name, {}).get("patches", []) != records:
            raise RuntimeError(f"{path}: {name} patches do not match this build")
