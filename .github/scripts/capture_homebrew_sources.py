"""Verify a Homebrew runtime against its bottle and retain its source evidence."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath


SHA256 = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
REPOSITORY = re.compile(r"homebrew/core/gcc(?:/[0-9]+)?")
OCI_INDEX = "application/vnd.oci.image.index.v1+json"
OCI_MANIFEST = "application/vnd.oci.image.manifest.v1+json"


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def fetch(url, headers=None):
    request = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def download(url, target):
    with urllib.request.urlopen(url, timeout=120) as response, target.open("wb") as file:
        shutil.copyfileobj(response, file)


def brew(*args):
    env = dict(os.environ, HOMEBREW_NO_AUTO_UPDATE="1", HOMEBREW_NO_INSTALL_UPGRADE="1",
               HOMEBREW_NO_INSTALL_CLEANUP="1", HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK="1")
    return subprocess.check_output(["brew", *map(str, args)], text=True, env=env).strip()


def bottle_identity(formula):
    stable = formula["bottle"]["stable"]
    files = stable["files"]
    if len(files) != 1 or formula["revision"] != 0:
        raise ValueError("Unsupported Homebrew bottle selection")
    tag, bottle = next(iter(files.items()))
    sha = bottle["sha256"]
    parsed = urllib.parse.urlsplit(bottle["url"])
    match = re.fullmatch(r"/v2/(.+)/blobs/sha256:([0-9a-f]{64})", parsed.path)
    if (parsed.scheme != "https" or parsed.netloc != "ghcr.io" or not match
            or not REPOSITORY.fullmatch(match.group(1))
            or not SHA256.fullmatch(sha) or match.group(2) != sha):
        raise ValueError("Unsupported Homebrew bottle URL")
    rebuild = stable["rebuild"]
    if not isinstance(rebuild, int) or rebuild < 0:
        raise ValueError("Invalid Homebrew bottle rebuild")
    version = formula["versions"]["stable"]
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", version):
        raise ValueError("Unsupported Homebrew version")
    registry_tag = version + (f"-{rebuild}" if rebuild else "")
    ref = f"{version}.{tag}" + (f".{rebuild}" if rebuild else "")
    return match.group(1), sha, registry_tag, ref


def registry_manifest(formula):
    repo, bottle_sha, registry_tag, ref = bottle_identity(formula)
    token_url = "https://ghcr.io/token?" + urllib.parse.urlencode(
        {"scope": f"repository:{repo}:pull"}
    )
    token = json.loads(fetch(token_url))["token"]
    headers = {"Authorization": f"Bearer {token}"}
    base = f"https://ghcr.io/v2/{repo}/manifests/"
    index = json.loads(fetch(base + registry_tag, {**headers, "Accept": OCI_INDEX}))
    matches = [
        item for item in index["manifests"]
        if item.get("annotations", {}).get("org.opencontainers.image.ref.name") == ref
    ]
    if len(matches) != 1:
        raise ValueError(f"Cannot identify bottle manifest: {ref}")
    manifest_digest = matches[0]["digest"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", manifest_digest):
        raise ValueError("Invalid bottle manifest digest")
    raw = fetch(base + manifest_digest, {**headers, "Accept": OCI_MANIFEST})
    if hashlib.sha256(raw).hexdigest() != manifest_digest[7:]:
        raise ValueError("Homebrew bottle manifest digest mismatch")
    manifest = json.loads(raw)
    annotations = manifest["annotations"]
    if (annotations.get("org.opencontainers.image.ref.name") != ref
            or annotations.get("sh.brew.bottle.digest") != bottle_sha
            or [layer["digest"] for layer in manifest["layers"]] != [f"sha256:{bottle_sha}"]):
        raise ValueError("Homebrew bottle manifest does not match the selected bottle")
    revision = annotations.get("org.opencontainers.image.revision", "")
    source = annotations.get("org.opencontainers.image.source", "")
    if not COMMIT.fullmatch(revision):
        raise ValueError("Missing Homebrew bottle source revision")
    prefix = f"https://github.com/homebrew/homebrew-core/blob/{revision}/"
    if not source.startswith(prefix):
        raise ValueError("Unexpected Homebrew bottle source URL")
    recipe_path = safe_source_path(source[len(prefix):], "Formula")
    return raw, manifest_digest, revision, recipe_path


def safe_source_path(path, root):
    parts = PurePosixPath(path).parts
    if not parts or parts[0] != root or any(part in ("", ".", "..") for part in parts):
        raise ValueError(f"Invalid Homebrew source path: {path!r}")
    if not re.fullmatch(r"[A-Za-z0-9@._+/-]+", path):
        raise ValueError(f"Invalid Homebrew source path: {path!r}")
    return path


def save_source(output, revision, path):
    target = output / path
    target.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://raw.githubusercontent.com/Homebrew/homebrew-core/{revision}/{path}"
    target.write_bytes(fetch(url))
    return target


def installed_receipt(path):
    for parent in path.parents:
        receipt = parent / "INSTALL_RECEIPT.json"
        if receipt.is_file():
            return json.loads(receipt.read_text(encoding="utf-8"))
    raise ValueError(f"No Homebrew receipt found for reinstalled runtime: {path}")


def capture(metadata_file, output):
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError("Bottle reinstallation is restricted to GitHub-hosted CI runners")
    libraries = json.loads(metadata_file.read_text(encoding="utf-8"))
    if not libraries:
        raise ValueError("No Homebrew runtimes to verify")
    records = list(libraries.values())
    package = records[0]["package"]
    name = package["formula"]
    if not re.fullmatch(r"gcc(?:@[0-9]+)?", name):
        raise ValueError(f"Unsupported Homebrew formula: {name}")
    formulae = package["brew_info"]["formulae"]
    if len(formulae) != 1 or formulae[0]["name"] != name:
        raise ValueError("Homebrew formula metadata does not match the runtime")
    formula = formulae[0]
    repo, bottle_sha, registry_tag, ref = bottle_identity(formula)
    for record in records:
        pkg = record["package"]
        if (pkg["formula"] != name or pkg["brew_info"]["formulae"] != formulae
                or not pkg["receipt"]["poured_from_bottle"]
                or pkg["receipt"]["source"]["tap"] != "homebrew/core"
                or pkg["receipt"]["source"]["versions"]["stable"] != formula["versions"]["stable"]):
            raise ValueError("Bundled runtimes do not share the selected Homebrew bottle")

    manifest, manifest_digest, revision, recipe_path = registry_manifest(formula)
    output.mkdir(parents=True, exist_ok=False)
    (output / "bottle-manifest.json").write_bytes(manifest)
    (output / "packages.json").write_bytes(metadata_file.read_bytes())
    recipe = save_source(output, revision, recipe_path)
    recipe_text = recipe.read_text(encoding="utf-8")
    checksums = formula["local_patch_checksums"]
    patches = re.findall(r'^\s*file\s+"(Patches/[^"]+)"', recipe_text, re.MULTILINE)
    declarations = re.findall(r"^[ \t]*patch\b[^\n]*", recipe_text, re.MULTILINE)
    if (sorted(patches) != sorted(checksums)
            or any(line.strip() != "patch do" for line in declarations)
            or len(declarations) != len(patches)):
        raise ValueError("Bottle recipe contains unsupported or changed patches")
    for patch in patches:
        patch = safe_source_path(patch, "Patches")
        if digest(save_source(output, revision, patch)) != checksums[patch]:
            raise ValueError(f"Homebrew patch checksum mismatch: {patch}")
    upstream = formula["urls"]["stable"]
    source_sha = upstream["checksum"]
    source_url = upstream["url"]
    if (not SHA256.fullmatch(source_sha)
            or not re.search(r'^\s*sha256\s+"' + source_sha + r'"\s*$', recipe_text, re.MULTILINE)
            or urllib.parse.urlsplit(source_url).scheme != "https"):
        raise ValueError("Bottle recipe does not match the selected upstream source")
    filename = PurePosixPath(urllib.parse.urlsplit(source_url).path).name
    if not re.fullmatch(r"gcc-[A-Za-z0-9._+-]+\.tar\.(?:xz|gz|bz2)", filename):
        raise ValueError("Unsupported upstream GCC source archive")
    source_file = output / filename
    download(source_url, source_file)
    if digest(source_file) != source_sha:
        raise ValueError("Upstream GCC source checksum mismatch")

    brew("fetch", "--force-bottle", "--retry", name)
    bottle = Path(brew("--cache", "--force-bottle", name))
    if digest(bottle) != bottle_sha:
        raise ValueError("Cached Homebrew bottle checksum mismatch")
    saved_bottle = output / "bottle.tar.gz"
    shutil.copyfile(bottle, saved_bottle)
    if digest(saved_bottle) != bottle_sha:
        raise ValueError("Retained Homebrew bottle checksum mismatch")
    originals = output / "installed"
    originals.mkdir()
    for lib, record in libraries.items():
        if Path(lib).name != lib:
            raise ValueError(f"Invalid runtime name: {lib}")
        source = Path(record["path"])
        if digest(source) != record["sha256"]:
            raise ValueError(f"Homebrew runtime changed after bundling: {source}")
        shutil.copyfile(source, originals / lib)
        if digest(originals / lib) != record["sha256"]:
            raise ValueError(f"Retained Homebrew runtime checksum mismatch: {lib}")

    brew("reinstall", "--force-bottle", name)
    if digest(bottle) != bottle_sha:
        raise ValueError("Homebrew bottle changed during reinstallation")
    receipts = []
    for lib, record in libraries.items():
        if digest(Path(record["path"])) != record["sha256"]:
            raise ValueError(f"Reinstalled Homebrew runtime differs: {lib}")
        receipt = installed_receipt(Path(record["path"]))
        if (not receipt["poured_from_bottle"] or receipt["source"]["tap"] != "homebrew/core"
                or receipt["source"]["versions"]["stable"] != formula["versions"]["stable"]):
            raise ValueError(f"Reinstalled runtime has an unexpected receipt: {lib}")
        receipts.append(receipt)
    if any(receipt != receipts[0] for receipt in receipts[1:]):
        raise ValueError("Reinstalled runtimes have different Homebrew receipts")
    (output / "reinstalled-receipt.json").write_text(
        json.dumps(receipts[0], indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    result = {
        "formula": name, "version": formula["versions"]["stable"], "registry_repository": repo,
        "registry_tag": registry_tag, "bottle_ref": ref, "bottle_sha256": bottle_sha,
        "bottle_manifest": manifest_digest, "source_revision": revision,
        "recipe": recipe_path, "recipe_sha256": digest(recipe),
        "patches": checksums, "upstream_archive": filename, "upstream_sha256": source_sha,
        "installed_runtime_sha256": {name: item["sha256"] for name, item in libraries.items()},
    }
    (output / "manifest.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    capture(args.metadata, args.output)


if __name__ == "__main__":
    main()
