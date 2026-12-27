"""Archive the exact project and dependency revisions used for the build."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path


REVISION = re.compile(r"[0-9a-f]{40}")
OMITTED_SUBMODULES = {
    ("Cbc", "test/mip-sanity-data"): "82ef3107342a09648e34c2ac5db36f9d83ef2c01",
}


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


def sha256(path):
    result = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def archive_component(repo, name, revision, output):
    if not REVISION.fullmatch(revision) or git(repo, "rev-parse", "HEAD") != revision:
        raise ValueError(f"{name} checkout does not match the recorded revision")
    omitted = {}
    for line in git(repo, "ls-tree", "-r", "--full-tree", revision).splitlines():
        metadata, path = line.split("\t", 1)
        mode, _, commit = metadata.split()
        if mode == "160000":
            if OMITTED_SUBMODULES.get((name, path)) != commit:
                raise ValueError(f"Unverified submodule in {name}: {path}")
            omitted[path] = commit
    filename = f"{name}-{revision}.tar.gz"
    target = output / filename
    subprocess.run(
        ["git", "-C", str(repo), "archive", "--format=tar.gz", f"--prefix={name}/",
         f"--output={target}", revision],
        check=True,
    )
    return {"revision": revision, "archive": filename, "sha256": sha256(target),
            "omitted_test_submodules": omitted}


def capture(root, dist, output, commit):
    root = root.resolve()
    if not REVISION.fullmatch(commit):
        raise ValueError("Invalid project revision")
    lock = json.loads((root / "source-lock.json").read_text(encoding="utf-8"))
    committed_lock = json.loads(git(root, "show", f"{commit}:source-lock.json"))
    if lock != committed_lock:
        raise ValueError("Source lock differs from the checked-out project revision")
    sources = json.loads((dist / "share/doc/cbcbox/sources.json").read_text(encoding="utf-8"))
    for name, revision in lock.items():
        if sources.get(name, {}).get("revision") != revision:
            raise ValueError(f"{name} build manifest does not match the source lock")
    openblas = [path for path in root.glob("OpenBLAS-*") if (path / ".git").exists()]
    if len(openblas) != 1:
        raise ValueError("Cannot identify the OpenBLAS checkout")

    output.mkdir(parents=True, exist_ok=False)
    records = {"cbcbox": archive_component(root, "cbcbox", commit, output)}
    for name, revision in sorted(lock.items()):
        repo = openblas[0] if name == "OpenBLAS" else root / name
        records[name] = archive_component(repo, name, revision, output)
        records[name]["url"] = sources[name]["url"]
        patches = sources[name].get("patches", [])
        for patch in patches:
            committed = subprocess.check_output(
                ["git", "-C", str(root), "show",
                 f"{commit}:patches/{name.lower()}/{patch['name']}"]
            )
            if hashlib.sha256(committed).hexdigest() != patch["sha256"]:
                raise ValueError(f"{name} patch {patch['name']} does not match the project revision")
        records[name]["patches"] = patches
    (output / "manifest.json").write_text(
        json.dumps(records, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    capture(Path.cwd(), args.dist, args.output.resolve(), args.commit)


if __name__ == "__main__":
    main()
