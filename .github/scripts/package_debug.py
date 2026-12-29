"""Package a native debug build as a separate, self-contained download."""

import argparse
import importlib.util
import shutil
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("cbcbox_build", ROOT / "cbcbox_build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
spec = importlib.util.spec_from_file_location(
    "package_standalone", ROOT / ".github/scripts/package_standalone.py"
)
standalone = importlib.util.module_from_spec(spec)
spec.loader.exec_module(standalone)

PLATFORMS = (
    "linux-x86_64", "linux-aarch64", "macos-x86_64", "macos-arm64", "windows-x86_64",
)


def package(source, output, platform):
    windows = platform.startswith("windows-")
    variant = "cbc_dist_debug_avx2" if platform.endswith("-x86_64") else "cbc_dist_debug"
    if source.name != variant:
        raise ValueError(f"{platform} requires a {variant} build directory")
    output.mkdir(parents=True, exist_ok=True)
    name = f"cbcbox-debug-{platform}"
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        root = work / name
        target = root / variant
        shutil.copytree(source, target)
        for pattern in ("*.a", "*.la"):
            for path in (target / "lib").glob(pattern):
                path.unlink()
        if platform.startswith("linux-"):
            build.prune_linux_wheel_payload(target)
        shutil.copytree(ROOT / "licenses", root / "licenses")
        shutil.copyfile(ROOT / "docs/debug.md", root / "README.md")
        variants = {variant: variant}
        standalone.smoke_test(root, variants, windows)
        archive = shutil.make_archive(
            str(work / name), "zip" if windows else "gztar",
            root_dir=work, base_dir=name,
        )
        relocated = work / "relocated"
        shutil.unpack_archive(
            archive, relocated, **({} if windows else {"filter": "data"})
        )
        standalone.smoke_test(relocated / name, variants, windows)
        result = Path(shutil.move(archive, output / Path(archive).name))
    print(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("platform", choices=PLATFORMS)
    args = parser.parse_args()
    package(args.source, args.output, args.platform)


if __name__ == "__main__":
    main()
