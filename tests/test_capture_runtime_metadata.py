import importlib.util
import json
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location(
    "capture_runtime_metadata",
    Path(__file__).resolve().parents[1] / ".github/scripts/capture_runtime_metadata.py",
)
capture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capture)


def test_capture_maps_original_runtime_to_source_rpm(tmp_path, monkeypatch):
    runtime = tmp_path / "libgfortran.so"
    runtime.write_bytes(b"runtime")
    origins = tmp_path / "origins.json"
    origins.write_text(json.dumps({
        runtime.name: {"path": str(runtime), "sha256": capture.digest(runtime)}
    }))
    monkeypatch.setattr(
        capture.subprocess, "check_output",
        lambda *args, **kwargs: "libgfortran\t0\t10.2.1\t11.el7\tx86_64\tgcc-10.2.1-11.el7.src.rpm\n",
    )
    result = capture.capture(origins, "linux")
    assert result[runtime.name]["package"]["source_rpm"] == "gcc-10.2.1-11.el7.src.rpm"
    runtime.write_bytes(b"changed")
    with pytest.raises(RuntimeError, match="changed after bundling"):
        capture.capture(origins, "linux")


def test_macos_package_collects_receipt_and_formula_metadata(tmp_path, monkeypatch):
    keg = tmp_path / "Cellar" / "gcc@15" / "15.3.0"
    library = keg / "lib" / "libgfortran.dylib"
    library.parent.mkdir(parents=True)
    library.write_bytes(b"runtime")
    (keg / "INSTALL_RECEIPT.json").write_text('{"poured_from_bottle": true}')

    def brew(command, *, text):
        assert text
        assert command == ["brew", "info", "--json=v2", "gcc@15"]
        return '{"formulae": []}'

    monkeypatch.setattr(capture.subprocess, "check_output", brew)
    package = capture.macos_package(library)
    assert package["formula"] == "gcc@15"
    assert package["receipt"]["poured_from_bottle"]
    assert package["brew_info"] == {"formulae": []}
