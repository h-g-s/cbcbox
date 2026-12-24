"""Build DEB and RPM packages from a tested standalone Linux archive."""

import argparse
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
from pathlib import Path

from package_standalone import smoke_test


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def check_linux_abi(bundle, variants):
    limits = {"GLIBC": (2, 17), "GLIBCXX": (3, 4, 19), "CXXABI": (1, 3, 7)}
    for variant in variants:
        for directory in ("bin", "lib"):
            for path in (bundle / variant / directory).iterdir():
                if not path.is_file():
                    continue
                with path.open("rb") as file:
                    if file.read(4) != b"\x7fELF":
                        continue
                versions = subprocess.check_output(
                    ["readelf", "--version-info", str(path)], text=True
                )
                for namespace, version in re.findall(
                    r"\b(GLIBC|GLIBCXX|CXXABI)_([0-9]+(?:\.[0-9]+)+)", versions
                ):
                    if tuple(map(int, version.split("."))) > limits[namespace]:
                        raise RuntimeError(f"{path} requires unsupported {namespace}_{version}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("arch", choices=("x86_64", "aarch64"))
    args = parser.parse_args()

    repo = Path(__file__).resolve().parents[2]
    with (repo / "pyproject.toml").open("rb") as f:
        version = tomllib.load(f)["project"]["version"]
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", version):
        parser.error(f"Unsupported package version: {version}")
    tag = os.environ.get("GITHUB_REF", "")
    release = tag == f"refs/tags/v{version}"
    if tag.startswith("refs/tags/") and not release:
        parser.error(f"Tag {tag} does not match v{version}")
    run_number = os.environ.get("GITHUB_RUN_NUMBER", "0")
    attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "1")
    if not run_number.isdigit() or not attempt.isdigit():
        parser.error("GITHUB_RUN_NUMBER and GITHUB_RUN_ATTEMPT must be numeric")
    suffix = f"{run_number}.{attempt}"
    deb_version = version if release else f"{version}~dev.{suffix}"
    rpm_release = "1" if release else f"0.dev.{suffix}"
    deb_arch = {"x86_64": "amd64", "aarch64": "arm64"}[args.arch]
    args.output.mkdir(parents=True, exist_ok=True)
    output = args.output.resolve()

    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        unpacked = work / "unpacked"
        unpacked.mkdir()
        with tarfile.open(args.archive, "r:gz") as tar:
            tar.extractall(unpacked, filter="data")
        bundle = unpacked / f"cbcbox-linux-{args.arch}"
        variants = ["generic"] + (["haswell"] if args.arch == "x86_64" else [])
        for variant in variants:
            if not (bundle / variant / "bin" / "cbc").is_file():
                raise RuntimeError(f"Missing {variant} binary in {args.archive}")
        if not (bundle / "generic/share/doc/cbcbox/cbc-parameters.pdf").is_file():
            raise RuntimeError(f"Missing CBC parameter reference in {args.archive}")
        check_linux_abi(bundle, variants)

        stage = work / "stage"
        lib = stage / "usr" / "lib" / "cbcbox"
        lib.parent.mkdir(parents=True)
        shutil.copytree(bundle, lib, symlinks=True)
        bin_dir = stage / "usr" / "bin"
        bin_dir.mkdir(parents=True)
        for variant in variants:
            (bin_dir / f"cbcbox-cbc-{variant}").symlink_to(
                f"../lib/cbcbox/{variant}/bin/cbc"
            )
        (bin_dir / "cbcbox-cbc").symlink_to("cbcbox-cbc-generic")
        applications = stage / "usr" / "share" / "applications"
        applications.mkdir(parents=True)
        (applications / "cbcbox.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=CBC Solver\n"
            "Comment=Interactive CBC optimization solver\nExec=cbcbox-cbc\n"
            "Icon=utilities-terminal\nTerminal=true\nCategories=Science;Math;\n",
            encoding="utf-8",
        )
        (applications / "cbcbox-reference.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=CBC Parameter Reference\n"
            "Comment=CBC solver parameter documentation\n"
            "Exec=xdg-open /usr/lib/cbcbox/generic/share/doc/cbcbox/cbc-parameters.pdf\n"
            "TryExec=xdg-open\nIcon=application-pdf\nTerminal=false\n"
            "Categories=Science;Math;Documentation;\n",
            encoding="utf-8",
        )

        control = stage / "DEBIAN"
        control.mkdir()
        (control / "control").write_text(
            f"Package: cbcbox\nVersion: {deb_version}\nArchitecture: {deb_arch}\n"
            "Maintainer: cbcbox contributors <noreply@github.com>\n"
            "Depends: libc6 (>= 2.17), libgcc-s1 | libgcc1, libstdc++6, zlib1g\n"
            "Section: math\nPriority: optional\n"
            "Homepage: https://github.com/h-g-s/cbcbox\n"
            "Description: CBC mixed-integer optimization solver\n"
            " Python-free CBC binaries, shared libraries and headers.\n",
            encoding="utf-8",
        )
        deb = output / f"cbcbox_{deb_version}_{deb_arch}.deb"
        run("dpkg-deb", "--root-owner-group", "-Zxz", "--build", str(stage), str(deb))
        shutil.rmtree(control)

        rpm_root = work / "rpmbuild"
        for directory in ("BUILD", "BUILDROOT", "RPMS", "SOURCES", "SPECS", "SRPMS"):
            (rpm_root / directory).mkdir(parents=True)
        spec = rpm_root / "SPECS" / "cbcbox.spec"
        spec.write_text(
            f"Name: cbcbox\nVersion: {version}\nRelease: {rpm_release}\n"
            "Summary: CBC mixed-integer optimization solver\n"
            "License: EPL-2.0 AND BSD-3-Clause AND LGPL-2.1-or-later AND "
            "(GPL-3.0-or-later WITH GCC-exception-3.1)\n"
            "URL: https://github.com/h-g-s/cbcbox\n"
            "AutoReqProv: no\nRequires: glibc >= 2.17, libgcc, libstdc++, zlib\n"
            "%global __os_install_post %{nil}\n"
            "%description\nPython-free CBC binaries, shared libraries and headers.\n"
            "%install\n"
            f"cp -a '{stage}/.' '%{{buildroot}}/'\n"
            "%files\n/usr/lib/cbcbox\n/usr/bin/cbcbox-cbc*\n"
            "/usr/share/applications/cbcbox*.desktop\n",
            encoding="utf-8",
        )
        run("rpmbuild", "-bb", "--define", f"_topdir {rpm_root}",
            "--define", "_binary_payload w6.xzdio", "--target", args.arch, str(spec))
        rpms = list((rpm_root / "RPMS").rglob("*.rpm"))
        if len(rpms) != 1:
            raise RuntimeError(f"Expected one RPM, found {len(rpms)}")
        rpm = output / rpms[0].name
        shutil.copy2(rpms[0], rpm)

        for kind, package in (("deb", deb), ("rpm", rpm)):
            extracted = work / f"test-{kind}"
            extracted.mkdir()
            if kind == "deb":
                run("dpkg-deb", "-x", str(package), str(extracted))
            else:
                with subprocess.Popen(["rpm2cpio", str(package)], stdout=subprocess.PIPE) as archive:
                    run("cpio", "-id", "--quiet", cwd=extracted, stdin=archive.stdout)
                    archive.stdout.close()
                    if archive.wait():
                        raise RuntimeError(f"rpm2cpio failed for {package}")
            installed = extracted / "usr" / "lib" / "cbcbox"
            smoke_test(installed, {v: v for v in variants}, False)
            for name in ("cbcbox.desktop", "cbcbox-reference.desktop"):
                if not (extracted / "usr/share/applications" / name).is_file():
                    raise RuntimeError(f"Missing {kind} application menu entry: {name}")
            for name in ["cbcbox-cbc"] + [f"cbcbox-cbc-{v}" for v in variants]:
                if not (extracted / "usr" / "bin" / name).resolve().is_file():
                    raise RuntimeError(f"Broken {kind} command: {name}")
            print(f"{kind}: extracted binaries and command links verified")


if __name__ == "__main__":
    main()
