"""Helpers used when building the native solver stack."""

import hashlib
import json
import os
import re
import subprocess
import tempfile
import time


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


def clone_tagged_source(url, tag, dest):
    """Clone or reuse a tag-specific checkout without modifying an existing tree."""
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
    if changes:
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


def verify_source_manifest(path, locked):
    with open(path, encoding="utf-8") as file:
        manifest = json.load(file)
    for name, revision in locked.items():
        if manifest.get(name, {}).get("revision") != revision:
            raise RuntimeError(f"{path}: {name} does not match the source lock")
