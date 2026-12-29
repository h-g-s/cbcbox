"""Losslessly recompress oversized wheels before PyPI publication."""

import argparse
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


LIMIT = 200 * 1024 * 1024


def prepare_wheel(path, limit=LIMIT):
    before = path.stat().st_size
    if before <= limit:
        return
    with tempfile.TemporaryDirectory(dir=path.parent) as work:
        output = Path(work) / path.name
        with ZipFile(path) as source, ZipFile(
            output, "w", compression=ZIP_DEFLATED, compresslevel=9
        ) as target:
            target.comment = source.comment
            for member in source.infolist():
                target.writestr(
                    member, source.read(member),
                    compress_type=ZIP_DEFLATED, compresslevel=9,
                )
        with ZipFile(path) as source, ZipFile(output) as target:
            if source.namelist() != target.namelist():
                raise ValueError(f"Wheel members changed: {path}")
            for member in source.infolist():
                if source.read(member) != target.read(member.filename):
                    raise ValueError(f"Wheel member changed: {member.filename}")
        after = output.stat().st_size
        if after > limit:
            raise ValueError(
                f"{path.name} is still too large: {after} bytes; limit {limit}. "
                "Request a PyPI file-size limit increase or reduce the wheel contents."
            )
        output.replace(path)
    print(f"{path.name}: {before} -> {after} bytes (contents unchanged)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    wheels = sorted(args.directory.glob("*.whl"))
    if not wheels:
        raise ValueError(f"No wheels found in {args.directory}")
    for path in wheels:
        prepare_wheel(path)


if __name__ == "__main__":
    main()
