"""Repackage a tested cbcbox wheel as a relocatable, Python-free bundle."""

import argparse
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path, PurePosixPath
from zipfile import ZipFile


def relocate_pkg_config(path):
    text = path.read_text(encoding="utf-8")
    assignment = re.search(r"^prefix=(.+)$", text, re.MULTILINE)
    if assignment:
        prefix = assignment[1]
    else:
        libdir = re.search(r"^libdir=(.+)[/\\]lib$", text, re.MULTILINE)
        if not libdir:
            return
        prefix = libdir[1]
    if PurePosixPath(prefix).is_absolute() or re.match(r"^[A-Za-z]:[/\\]", prefix):
        path.write_text(text.replace(prefix, "${pcfiledir}/../.."), encoding="utf-8")


def stage_wheel(wheel, root, variants, windows):
    with ZipFile(wheel) as source:
        for entry in source.infolist():
            parts = PurePosixPath(entry.orig_filename).parts
            if len(parts) >= 2 and parts[0].endswith(".data") and parts[1] in {"purelib", "platlib"}:
                parts = parts[2:]
            if entry.is_dir() or len(parts) < 3 or parts[0] != "cbcbox":
                continue
            _, variant, *relative = parts
            if ".." in relative or "\\" in entry.orig_filename or "\x00" in entry.orig_filename:
                raise ValueError(f"Invalid wheel member: {entry.orig_filename!r}")
            if variant == "licenses":
                target = root.joinpath("licenses", *relative)
            elif variant in variants and relative[0] in {"bin", "include", "lib", "share"}:
                if relative[:2] == ["lib", "cmake"]:
                    continue  # Wheel CMake exports embed build-host paths.
                target = root.joinpath(variants[variant], *relative)
            else:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with source.open(entry) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            if not windows:
                target.chmod((entry.external_attr >> 16) & 0o777)
            if relative[:2] == ["lib", "pkgconfig"] and target.suffix == ".pc":
                relocate_pkg_config(target)


def smoke_test(root, variants, windows, model_dir=None):
    model = (model_dir if model_dir is not None else root.parent) / "smoke test.lp"
    model.write_text(
        "Maximize\n obj: x + y\nSubject To\n limit: 2 x + 2 y <= 3\n"
        "Binary\n x y\nEnd\n",
        encoding="ascii",
    )
    executable = "cbc.exe" if windows else "cbc"
    for variant in variants.values():
        dist = root / variant
        binary = dist / "bin" / executable
        if not binary.is_file() or not (dist / "lib").is_dir() or not (dist / "include").is_dir():
            raise RuntimeError(f"Incomplete standalone payload: {dist}")
        solved = subprocess.run(
            [str(binary), str(model), "-solve", "-quit"],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        output = solved.stdout + solved.stderr
        objective = re.search(r"^Objective value:\s+(\S+)", output, re.MULTILINE)
        if (solved.returncode or "Result - Optimal solution found" not in output
                or not objective or float(objective[1]) != 1.0):
            raise RuntimeError(f"{variant} failed smoke test ({solved.returncode}):\n{output}")
        print(f"{variant}: smoke test objective {objective[1]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel_dir", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("platform", choices=[
        "linux-x86_64", "linux-aarch64", "macos-x86_64", "macos-arm64", "windows-x86_64",
    ])
    args = parser.parse_args()

    wheels = list(args.wheel_dir.glob("*.whl"))
    if len(wheels) != 1:
        parser.error(f"Expected one wheel in {args.wheel_dir}, found {len(wheels)}")
    repo = Path(__file__).resolve().parents[2]
    windows = args.platform.startswith("windows-")
    archive_name = f"cbcbox-{args.platform}"
    variants = {"cbc_dist": "generic"}
    if args.platform.endswith("-x86_64"):
        variants["cbc_dist_avx2"] = "haswell"

    args.output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        root = work / archive_name
        root.mkdir()
        stage_wheel(wheels[0], root, variants, windows)
        if not (root / "licenses" / "NOTICE.md").is_file():
            raise RuntimeError(f"No third-party notices found in {wheels[0]}")
        if not (root / "generic/share/doc/cbcbox/cbc-parameters.pdf").is_file():
            raise RuntimeError(f"No CBC parameter reference found in {wheels[0]}")
        shutil.copyfile(repo / "docs" / "standalone.md", root / "README.md")
        build_info = [f"Source wheel: {wheels[0].name}"]
        for key in ("GITHUB_SHA", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT"):
            if key in os.environ:
                build_info.append(f"{key}: {os.environ[key]}")
        (root / "BUILD.txt").write_text("\n".join(build_info) + "\n", encoding="utf-8")
        archive = shutil.make_archive(
            str(work / archive_name), "zip" if windows else "gztar",
            root_dir=work, base_dir=archive_name,
        )
        unpacked = work / "relocated bundle"
        shutil.unpack_archive(archive, unpacked, **({} if windows else {"filter": "data"}))
        smoke_test(unpacked / archive_name, variants, windows)
        print(shutil.move(archive, args.output_dir / Path(archive).name))


if __name__ == "__main__":
    main()
