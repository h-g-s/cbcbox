"""Capture package metadata for the libraries copied by the native build."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def linux_package(path):
    query = "%{NAME}\t%{EPOCHNUM}\t%{VERSION}\t%{RELEASE}\t%{ARCH}\t%{SOURCERPM}\n"
    result = subprocess.check_output(
        ["rpm", "-qf", "--qf", query, str(path)], text=True
    ).strip().split("\t")
    if len(result) != 6 or not result[-1].endswith(".src.rpm"):
        raise RuntimeError(f"No source RPM identified for {path}")
    return dict(zip(("name", "epoch", "version", "release", "arch", "source_rpm"), result))


def macos_package(path):
    for parent in path.parents:
        receipt = parent / "INSTALL_RECEIPT.json"
        if receipt.is_file():
            formula = parent.parent.name
            info = subprocess.check_output(
                ["brew", "info", "--json=v2", formula], text=True
            )
            recipe = subprocess.check_output(
                ["brew", "cat", "--formula", formula], text=True
            )
            return {
                "formula": formula,
                "receipt": json.loads(receipt.read_text(encoding="utf-8")),
                "brew_info": json.loads(info),
                "current_recipe": recipe,
            }
    raise RuntimeError(f"No Homebrew receipt found for {path}")


def capture(origins_file, platform):
    origins = json.loads(origins_file.read_text(encoding="utf-8"))
    packages = {}
    for name, origin in origins.items():
        path = Path(origin["path"])
        if digest(path) != origin["sha256"]:
            raise RuntimeError(f"Original runtime changed after bundling: {path}")
        package = linux_package(path) if platform == "linux" else macos_package(path)
        packages[name] = {**origin, "package": package}
    return packages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origins", type=Path)
    args = parser.parse_args()
    if sys.platform.startswith("linux"):
        platform = "linux"
    elif sys.platform == "darwin":
        platform = "macos"
    else:
        parser.error("Runtime package metadata capture requires Linux or macOS")
    output = args.origins.with_name(args.origins.stem + "-packages.json")
    output.write_text(
        json.dumps(capture(args.origins, platform), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
