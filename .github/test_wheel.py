import ctypes
import importlib.metadata
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import highsbox


version = importlib.metadata.version("highsbox")
output = subprocess.check_output(
    [sys.executable, "-m", "highsbox", "--version"], text=True
)
assert output.startswith(f"HiGHS version {version} "), output
output = subprocess.check_output([highsbox.highs_bin_path(), "--version"], text=True)
assert output.startswith(f"HiGHS version {version} "), output
assert (Path(highsbox.highs_include_dir()) / "Highs.h").is_file()

if sys.platform == "win32":
    library_dir = Path(highsbox.highs_bin_path()).parent
    dll_directory = os.add_dll_directory(str(library_dir))
    library_path = library_dir / "highs.dll"
elif sys.platform == "darwin":
    library_path = Path(highsbox.highs_lib_dir()) / "libhighs.dylib"
else:
    library_path = Path(highsbox.highs_lib_dir()) / "libhighs.so"

library = ctypes.CDLL(str(library_path))
library.Highs_version.restype = ctypes.c_char_p
assert library.Highs_version().decode() == version

with tempfile.TemporaryDirectory() as directory:
    model = Path(directory) / "mip.lp"
    model.write_text(
        "Maximize\n obj: x + y\n"
        "Subject To\n limit: 2 x + 2 y <= 3\n"
        "Bounds\n 0 <= x <= 1\n 0 <= y <= 1\n"
        "Binary\n x y\nEnd\n",
        encoding="utf-8",
    )
    output = subprocess.check_output(
        [highsbox.highs_bin_path(), str(model), "--parallel", "on",
         "--threads", "2", "--presolve", "off"],
        text=True,
        cwd=directory,
    )
    assert "Optimal" in output and "Primal bound      1" in output, output

    model = Path(directory) / "linear.lp"
    model.write_text(
        "Maximize\n obj: x + y\n"
        "Subject To\n c1: 2 x + y <= 4\n c2: x + 2 y <= 4\n"
        "End\n",
        encoding="utf-8",
    )
    output = subprocess.check_output(
        [highsbox.highs_bin_path(), str(model), "--solver", "hipo",
         "--presolve", "off", "--threads", "2"],
        text=True,
        cwd=directory,
    )
    assert "Running HiPO" in output and "Optimal" in output, output
