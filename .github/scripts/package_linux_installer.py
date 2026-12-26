"""Build a self-extracting Linux installer from a standalone archive."""

import argparse
import re
import shutil
import tarfile
from pathlib import Path, PurePosixPath


def build(archive, output, arch):
    root = f"cbcbox-linux-{arch}"
    expected = {
        f"{root}/generic/bin/cbc",
        f"{root}/generic/share/doc/cbcbox/cbc-parameters.pdf",
        f"{root}/licenses/NOTICE.md",
    }
    if arch == "x86_64":
        expected.add(f"{root}/haswell/bin/cbc")

    seen = set()
    with tarfile.open(archive, "r:gz") as source:
        for member in source:
            path = PurePosixPath(member.name)
            if (not path.parts or path.parts[0] != root or path.is_absolute()
                    or ".." in path.parts or "\\" in member.name
                    or any(char in member.name for char in "\r\n\x00")
                    or not (member.isfile() or member.isdir())):
                raise ValueError(f"Unsafe installer archive member: {member.name!r}")
            name = str(path)
            if name in seen:
                raise ValueError(f"Duplicate installer archive member: {name}")
            if len(path.parts) > 1 and path.parts[1] in {
                ".cbcbox-manifest", ".cbcbox-uninstaller",
            }:
                raise ValueError(f"Reserved installer archive member: {name}")
            seen.add(name)
        if missing := expected - seen:
            raise ValueError(f"Missing installer payload: {sorted(missing)}")

    template = Path(__file__).with_name("linux-installer.sh").read_text(encoding="utf-8")
    if template.count("@ARCH@") != 1 or not template.endswith("# __CBCBOX_PAYLOAD_BELOW__\n"):
        raise ValueError("Invalid installer template")
    output.mkdir(parents=True, exist_ok=True)
    installer = output / f"cbcbox-setup-linux-{arch}.run"
    with installer.open("wb") as target, archive.open("rb") as source:
        target.write(template.replace("@ARCH@", arch).encode("utf-8"))
        shutil.copyfileobj(source, target)
    installer.chmod(0o755)
    print(installer)
    return installer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("arch", choices=("x86_64", "aarch64"))
    args = parser.parse_args()
    if not re.fullmatch(r"cbcbox-linux-(?:x86_64|aarch64)\.tar\.gz", args.archive.name):
        parser.error("Expected a cbcbox standalone Linux archive")
    build(args.archive, args.output, args.arch)


if __name__ == "__main__":
    main()
