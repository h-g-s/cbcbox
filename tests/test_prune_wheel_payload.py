import importlib.util
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location(
    "cbcbox_build", Path(__file__).resolve().parents[1] / "cbcbox_build.py"
)
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def make_payload(tmp_path, monkeypatch, needed=()):
    lib = tmp_path / "lib"
    lib.mkdir()
    binary = tmp_path / "bin" / "cbc"
    binary.parent.mkdir()
    binary.write_bytes(b"\x7fELFsolver")
    dynamic = {binary: list(needed)}
    for stem in ("libCbc", "libOsiCommonTest", "libopenblas"):
        for suffix in (".so", ".so.0", ".so.0.0.0"):
            (lib / (stem + suffix)).write_bytes(b"\x7fELF" + stem.encode())
    (lib / "libopenblasp-r0.3.34.so").write_bytes(b"\x7fELFlibopenblas")
    metadata = lib / "pkgconfig" / "osi-unittests.pc"
    metadata.parent.mkdir()
    metadata.write_text("test library metadata")
    (lib / "pkgconfig" / "cbc.pc").write_text("CBC metadata")

    def readelf(command, **kwargs):
        path = Path(command[-1])
        if path in dynamic:
            return "\n".join(f"(NEEDED) Shared library: [{name}]" for name in dynamic[path])
        name = "libopenblas" if path.name.startswith("libopenblas") else path.name.split(".so")[0]
        return f"(SONAME) Library soname: [{name}.so.0]"

    monkeypatch.setattr(build.subprocess, "check_output", readelf)
    return lib


def test_removes_only_redundant_aliases_and_unused_test_payload(tmp_path, monkeypatch):
    lib = make_payload(tmp_path, monkeypatch, needed=("libCbc.so.0", "libopenblas.so.0"))
    removed = build.prune_linux_wheel_payload(tmp_path)
    assert {Path(path).as_posix() for path in removed} == {
        "lib/libCbc.so.0.0.0", "lib/libopenblas.so.0.0.0",
        "lib/libopenblasp-r0.3.34.so",
        "lib/libOsiCommonTest.so", "lib/libOsiCommonTest.so.0",
        "lib/libOsiCommonTest.so.0.0.0", "lib/pkgconfig/osi-unittests.pc",
    }
    for name in ("libCbc.so", "libCbc.so.0", "libopenblas.so", "libopenblas.so.0"):
        assert (lib / name).is_file()
    assert (lib / "pkgconfig" / "cbc.pc").is_file()
    assert build.prune_linux_wheel_payload(tmp_path) == []


def test_keeps_different_bytes_missing_canonical_and_needed_alias(tmp_path, monkeypatch):
    lib = make_payload(tmp_path, monkeypatch, needed=("libopenblasp-r0.3.34.so",))
    (lib / "libCbc.so.0.0.0").write_bytes(b"\x7fELFdifferent")
    (lib / "libopenblas.so.0").unlink()
    build.prune_linux_wheel_payload(tmp_path)
    assert (lib / "libCbc.so.0.0.0").read_bytes() == b"\x7fELFdifferent"
    assert (lib / "libopenblas.so.0.0.0").is_file()
    assert (lib / "libopenblasp-r0.3.34.so").is_file()


@pytest.mark.parametrize("dependency", ["libOsiCommonTest.so.0", "libOsiCommonTest.so.0.0.0"])
def test_keeps_test_library_and_metadata_when_referenced(tmp_path, monkeypatch, dependency):
    lib = make_payload(tmp_path, monkeypatch, needed=(dependency,))
    build.prune_linux_wheel_payload(tmp_path)
    assert (lib / dependency).is_file()
    assert (lib / "libOsiCommonTest.so.0").is_file()
    assert (lib / "pkgconfig" / "osi-unittests.pc").is_file()


def test_inspection_failure_does_not_remove_files(tmp_path, monkeypatch):
    make_payload(tmp_path, monkeypatch)
    before = sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*"))

    def fail(*args, **kwargs):
        raise build.subprocess.CalledProcessError(1, args[0])

    monkeypatch.setattr(build.subprocess, "check_output", fail)
    with pytest.raises(build.subprocess.CalledProcessError):
        build.prune_linux_wheel_payload(tmp_path)
    assert sorted(path.relative_to(tmp_path) for path in tmp_path.rglob("*")) == before


def test_dependency_from_a_shared_library_is_preserved(tmp_path, monkeypatch):
    lib = make_payload(tmp_path, monkeypatch)
    inspect = build.subprocess.check_output

    def readelf(command, **kwargs):
        result = inspect(command, **kwargs)
        if Path(command[-1]).name == "libCbc.so.0":
            result += "\n(NEEDED) Shared library: [libOsiCommonTest.so.0]"
        return result

    monkeypatch.setattr(build.subprocess, "check_output", readelf)
    build.prune_linux_wheel_payload(tmp_path)
    assert (lib / "libOsiCommonTest.so.0").is_file()
    assert (lib / "pkgconfig" / "osi-unittests.pc").is_file()


@pytest.mark.parametrize("system", ["Linux", "Darwin", "Windows"])
def test_stages_release_variants_without_debug_or_modifying_original(tmp_path, monkeypatch, system):
    source = tmp_path / "source"
    for variant in ("cbc_dist", "cbc_dist_avx2", "cbc_dist_debug", "cbc_dist_debug_avx2"):
        (source / variant / "bin").mkdir(parents=True)
        (source / variant / "bin" / "cbc").write_bytes(variant.encode())
    pruned = []
    monkeypatch.setattr(build, "prune_linux_wheel_payload", lambda path: pruned.append(path.name))
    staging = tmp_path / "staging"
    assert build.stage_release_payload(source, staging, system) == ["cbc_dist", "cbc_dist_avx2"]
    assert sorted(path.name for path in staging.iterdir()) == ["cbc_dist", "cbc_dist_avx2"]
    assert len(list(source.iterdir())) == 4
    assert pruned == (["cbc_dist", "cbc_dist_avx2"] if system == "Linux" else [])


def test_stages_generic_only_on_arm(tmp_path):
    source = tmp_path / "source"
    (source / "cbc_dist").mkdir(parents=True)
    (source / "cbc_dist_debug").mkdir()
    assert build.stage_release_payload(source, tmp_path / "staging", "Darwin") == ["cbc_dist"]
