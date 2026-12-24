"""Helpers used when building the native solver stack."""

import os
import subprocess
import tempfile
import time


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
