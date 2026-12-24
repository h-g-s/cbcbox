# cbcbox

[![PyPI version](https://img.shields.io/pypi/v/cbcbox.svg?color=brightgreen)](https://pypi.org/project/cbcbox/)
[![PyPI downloads](https://img.shields.io/pypi/dm/cbcbox.svg?color=blue)](https://pypi.org/project/cbcbox/)
[![CI](https://github.com/h-g-s/cbcbox/actions/workflows/wheel.yml/badge.svg)](https://github.com/h-g-s/cbcbox/actions/workflows/wheel.yml)
[![Platforms](https://img.shields.io/badge/platforms-Linux%20%7C%20macOS%20%7C%20Windows-informational)](https://pypi.org/project/cbcbox/)
[![License](https://img.shields.io/badge/license-EPL--2.0-blue.svg)](https://opensource.org/licenses/EPL-2.0)

<p align="center">
  <img src="docs/cbcbox.png" alt="CBC Box: optimized CBC binaries" width="300">
</p>

**cbcbox** is a high-performance, self-contained Python distribution of the
[CBC](https://github.com/coin-or/Cbc) MILP solver (COIN-OR Branch and Cut),
built from the latest COIN-OR `master` branch.

On x86_64 (Linux, macOS, Windows) the wheel ships both a **[Haswell](https://en.wikipedia.org/wiki/Haswell_(microarchitecture))-optimised** binary
([AVX2](https://en.wikipedia.org/wiki/Advanced_Vector_Extensions)/[FMA](https://en.wikipedia.org/wiki/FMA_instruction_set)) for maximum speed and a **generic** build with
runtime CPU dispatch for compatibility with any x86_64 machine — selected automatically.
All dynamic dependencies ([OpenBLAS](https://github.com/OpenMathLib/OpenBLAS), libgfortran, etc.) are bundled; no system libraries
or separate installation steps are needed.

### Highlights

- **Haswell-optimised & generic builds** — on x86_64 Linux, macOS, and Windows the wheel
  ships two complete solver stacks: a *Haswell* build (OpenBLAS AVX2/FMA kernel) for
  maximum throughput, and a *generic* build (`DYNAMIC_ARCH` runtime dispatch) for
  compatibility with any x86_64 CPU. The best available variant is selected
  automatically at import time (see [Build variants](#build-variants)).

- **Parallel branch-and-cut** — built with `--enable-cbc-parallel`. Use `-threads=N` to
  distribute the search tree across N threads, giving significant speedups on multi-core
  machines for hard MIP instances.

- **AMD fill-reducing ordering** — [SuiteSparse AMD](https://github.com/DrTimothyAldenDavis/SuiteSparse) is compiled in, enabling the
  high-quality `UniversityOfFlorida` Cholesky factorization for Clp's barrier (interior
  point) solver. AMD reordering produces much less fill-in on large sparse problems than
  the built-in native Cholesky, making barrier substantially faster.
  Activate with `-cholesky UniversityOfFlorida -barrier` (see [barrier usage](#barrier-interior-point-solver)).

## Performance (x86\_64)

> *Auto-updated by CI after each successful [workflow run](../../actions/workflows/wheel.yml).
> Single-threaded solve time — lower is better.*

<!-- PERF_SPEEDUP_START -->

The AVX2/Haswell build is **~3.2×** faster than the generic build on average (geometric mean across 30 instances, 3 x86_64 platforms: Darwin x86_64, Linux x86_64, Windows AMD64).

<!-- PERF_SPEEDUP_END -->

<!-- PERF_PLOT_START -->

![CBC solve time — generic vs AVX2/Haswell (Linux x86_64)](https://raw.githubusercontent.com/h-g-s/cbcbox/master/docs/perf_avx2_speedup.png)

*Single-threaded solve time across benchmark instances on Linux x86_64, sorted by solve time. Speedup factor shown above each pair. Lower is better.*

See also: [Windows AMD64 + macOS x86_64 summary](https://raw.githubusercontent.com/h-g-s/cbcbox/master/docs/perf_avx2_other.png)

<!-- PERF_PLOT_END -->

## Build variants

On **x86_64 Linux, macOS, and Windows**, the wheel ships three complete sets of binaries:

| Variant | OpenBLAS kernel | Clp SIMD | Flags | Minimum CPU |
|---|---|---|---|---|
| `generic` | `DYNAMIC_ARCH=1` (runtime dispatch, Nehalem–Zen targets) | standard | `-O3` | any x86_64 |
| `avx2` | `DYNAMIC_ARCH=1` + `DYNAMIC_LIST=HASWELL SKYLAKEX` | `-march=haswell -DCOIN_AVX2=4` | `-O3 -march=haswell` | Haswell (2013+) |
| `debug` | same as `avx2` on x86_64, `generic` elsewhere | same as `avx2` on x86_64 | `-O1 -g -fno-omit-frame-pointer` | same as `avx2` |

**Non-x86_64 platforms** (Linux aarch64, macOS arm64) ship `generic` and `debug` only.

At import time `cbcbox` automatically selects `avx2` when available **and** the running CPU supports AVX2; otherwise it falls back to `generic`.

You can override the selection with the `CBCBOX_BUILD` environment variable:

```bash
# Force generic (portable) build
CBCBOX_BUILD=generic cbc mymodel.mps -solve -quit

# Force AVX2-optimised build (raises an error if not available on this platform/CPU)
CBCBOX_BUILD=avx2 cbc mymodel.mps -solve -quit

# Force debug build (full symbols, no optimisation — useful for bug reports and GDB/LLDB)
CBCBOX_BUILD=debug cbc mymodel.mps -solve -quit
```

When `CBCBOX_BUILD` is set, a short summary of the selected build is printed to
stdout on every call — useful for tagging experiment results:

```
[cbcbox] CBCBOX_BUILD=avx2
[cbcbox]   binary  : .../cbcbox/cbc_dist_avx2/bin/cbc
[cbcbox]   lib dir : .../cbcbox/cbc_dist_avx2/lib
[cbcbox]   libs    : libCbc.so.3, libClp.so.3, libopenblas.so.0
```

Set `CBCBOX_VERBOSE=1` to always print this dispatch summary regardless of whether
`CBCBOX_BUILD` is set — useful to confirm which binary is actually being invoked.

## Supported platforms

| Platform | Wheel tag |
|---|---|
| Linux x86\_64 | `manylinux2014_x86_64` |
| Linux aarch64 | `manylinux2014_aarch64` |
| macOS arm64 (Apple Silicon) | `macosx_11_0_arm64` |
| macOS x86\_64 | `macosx_10_9_x86_64` |
| Windows AMD64 | `win_amd64` |

## Installation

```bash
pip install cbcbox
```

For Python-free downloads, see [standalone packages](docs/standalone.md) for
CI snapshots, versioned release downloads, and how to switch between the
generic and Haswell builds.

## Usage

### Command line

After installation, CBC is available directly as the `cbc` command (pip installs
the entry point into the environment's `bin/` on Linux/macOS or `Scripts/` on Windows,
which is already on PATH):

```bash
cbc mymodel.lp -solve -quit
cbc mymodel.mps.gz -solve -quit
cbc mymodel.mps -seconds 60 -timem elapsed -solve -quit
cbc mymodel.mps -dualp pesteep -solve -quit
```

Alternatively, invoke via the Python module entry point:

```bash
python -m cbcbox mymodel.lp -solve -quit
```

CBC accepts LP, MPS and compressed MPS (`.mps.gz`) files. Pass `-help` for the
full list of options, or `-quit` to exit after solving.

#### Parallel branch-and-cut

This build includes parallel branch-and-cut (`--enable-cbc-parallel`).
Use `-threads=N` to distribute the search tree across N threads:

```bash
cbc mymodel.mps -threads=4 -solve -quit
```

#### Barrier (interior-point) solver

Clp's barrier solver can be faster than simplex for large LP relaxations.
This build includes SuiteSparse AMD, which enables the high-quality
`UniversityOfFlorida` Cholesky factorization — significantly reducing fill-in
compared to the built-in native Cholesky:

```bash
# Solve LP relaxation with barrier + AMD Cholesky, then crossover to simplex basis
cbc mymodel.mps -cholesky UniversityOfFlorida -barrier -solve -quit

# Useful as a root-node strategy inside MIP (let CBC use simplex for B&B):
cbc mymodel.mps -cholesky UniversityOfFlorida -barrier -solve -quit
```

Without AMD, only `-cholesky native` (less efficient) is available.

### Python API

The package exposes helpers to locate the installed files:

```python
import cbcbox
import subprocess

# Path to the cbc binary (cbc.exe on Windows).
cbcbox.cbc_bin_path()
# e.g. '/home/user/.venv/lib/python3.13/site-packages/cbcbox/cbc_dist/bin/cbc'

# Directory containing the shared libraries.
cbcbox.cbc_lib_dir()
# e.g. '.../cbcbox/cbc_dist/lib'

# Directory containing the COIN-OR C/C++ headers.
cbcbox.cbc_include_dir()
# e.g. '.../cbcbox/cbc_dist/include/coin'

# Run CBC programmatically.
result = subprocess.run(
    [cbcbox.cbc_bin_path(), "mymodel.mps", "-solve", "-quit"],
    capture_output=True, text=True,
)
print(result.stdout)
```

## What is built

The build pipeline compiles all components from source inside the CI runner,
in the following order:

| Component | Version / branch | Purpose |
|---|---|---|
| **Cbc** | master | Branch-and-cut MIP solver |
| **Cgl** | master | Cut generation library |
| **Clp** | master | Simplex LP solver (used as the MIP node relaxation) |
| **Osi** | master | Open Solver Interface |
| **CoinUtils** | master | Utility library (shared by all COIN-OR packages) |
| **[AMD](https://github.com/DrTimothyAldenDavis/SuiteSparse)** (SuiteSparse v7.12.2) | v7.12.2 | Sparse matrix fill-reducing ordering |
| **[OpenBLAS](https://github.com/OpenMathLib/OpenBLAS)** | v0.3.31 | Optimised BLAS/LAPACK for LP basis factorisation |

On x86_64 Linux, macOS, and Windows the entire stack is compiled **twice**: once for the
`generic` variant (OpenBLAS `DYNAMIC_ARCH=1` with a broad set of x86_64 targets for
runtime dispatch) and once for the `avx2` variant (OpenBLAS `DYNAMIC_ARCH=1` restricted
to Haswell/Skylake targets via `DYNAMIC_LIST`, COIN-OR compiled with
`-march=haswell -DCOIN_AVX2=4`). Both variants use `NO_CBLAS=1` (COIN-OR only calls
the Fortran BLAS interface). AMD is built only once (it is pure
combinatorial code with no BLAS dependency) and reused by both COIN-OR variants.

The COIN-OR stack (CoinUtils, Osi, Clp, Cgl, Cbc) is always compiled with
`-ffp-contract=off`, which prevents the compiler from fusing separate
multiply/add operations into FMA instructions. FMA computes with extra
intermediate precision, which can introduce tiny (last-bit) numerical
differences that make CBC's branch-and-cut behave inconsistently across
toolchains/architectures; disabling contraction keeps results reproducible.
This flag is not applied to OpenBLAS or AMD, whose own numerics are
unaffected by this concern.

Symmetry detection via Nauty is currently disabled (`--without-nauty`) and
is not part of this build.

All COIN-OR components are built as **shared** (`.so` / `.dylib` / `.dll`)
libraries. The shared libraries are patched with
self-relative RPATHs and bundled inside the wheel, making them directly usable
via `cffi` or `ctypes` without any system installation.

## Wheel contents

The wheel installs under `cbcbox/` inside the site-packages directory.
On x86_64 Linux, macOS, and Windows it contains **two** dist trees; other platforms
contain only `cbc_dist/`:

```
cbc_dist/           ← generic build (all platforms)
cbc_dist_avx2/      ← AVX2-optimised build (x86_64 Linux/macOS/Windows)
├── bin/
│   ├── cbc           # CBC MIP solver binary  (cbc.exe on Windows)
│   └── clp           # Clp LP solver binary   (clp.exe on Windows)
├── lib/
│   ├── libCbc.so / libCbc.dylib / libCbc.dll  # CBC solver
│   ├── libCbcSolver.so ...
│   ├── libClp.so ...                          # Clp LP solver
│   ├── libCgl.so ...                          # Cut generation
│   ├── libOsi.so ...                          # Solver interface
│   ├── libOsiClp.so ...                       # Clp OSI binding
│   ├── libOsiCbc.so ...                       # CBC OSI binding (where available)
│   ├── libCoinUtils.so ...
│   ├── libopenblas.so / .dylib / .dll         # OpenBLAS BLAS/LAPACK
│   ├── pkgconfig/                             # .pc files for all libraries
│   └── <bundled runtime shared libs>          # Platform-specific — see below
└── include/
    ├── coin/      # COIN-OR headers (CoinUtils, Osi, Clp, Cgl, Cbc)
    └── *.h        # SuiteSparse / AMD headers
```

### Bundled dynamic libraries

Because OpenBLAS links to the Fortran runtime, the following shared libraries are bundled inside the wheel
and their paths are rewritten so no system installation is required.

#### Linux (`lib/` directory, RPATH set to `$ORIGIN`)

| Library | Description |
|---|---|
| `libopenblas.so.0` | OpenBLAS BLAS/LAPACK |
| `libgfortran.so.5` | GNU Fortran runtime |
| `libquadmath.so.0` | Quad-precision math (dependency of libgfortran) |

#### macOS (`lib/` directory, install names rewritten to `@rpath/`)

| Library | Description |
|---|---|
| `libopenblas.dylib` | OpenBLAS BLAS/LAPACK |
| `libgfortran.5.dylib` | GNU Fortran runtime |
| `libgcc_s.1.1.dylib` | GCC runtime |
| `libquadmath.0.dylib` | Quad-precision math |

#### Windows (`bin/` directory, DLLs placed next to the executable)

| Library | Description |
|---|---|
| `libopenblas.dll` | OpenBLAS BLAS/LAPACK |
| `libgfortran-5.dll` | GNU Fortran runtime |
| `libgcc_s_seh-1.dll` | GCC SEH runtime |
| `libquadmath-0.dll` | Quad-precision math |
| `libstdc++-6.dll` | C++ standard library (MinGW64) |
| `libwinpthread-1.dll` | POSIX thread emulation |

## CI / build pipeline

Wheels are built and tested automatically via GitHub Actions using
[cibuildwheel](https://cibuildwheel.pypa.io).  The workflow
(`.github/workflows/wheel.yml`) runs independent compile jobs in parallel,
then packages each platform:

| Compile jobs | Runner | Produces |
|---|---|---|
| `compile-linux-x64-generic` + `compile-linux-x64-avx2` | `ubuntu-latest` | `manylinux2014_x86_64` wheel |
| `compile-linux-arm64-generic` | `ubuntu-24.04-arm` | `manylinux2014_aarch64` wheel |
| `compile-macos-arm64-generic` | `macos-15` | `macosx_11_0_arm64` wheel |
| `compile-macos-intel-generic` + `compile-macos-intel-avx2` | `macos-15-intel` | `macosx_15_0_x86_64` wheel |
| `compile-windows-generic` + `compile-windows-avx2` | `windows-latest` | `win_amd64` wheel |

Each platform's compile jobs run in parallel. Once all compile jobs for a
platform finish, the corresponding `package-*` job assembles the wheel via
cibuildwheel and runs the test suite against the installed wheel.

A final `combine_reports` job collects per-platform performance results and
commits the updated `README.md` to the repository.

### Integration tests

The test suite (`pytest`) solves 24 MIP instances and checks the optimal
objective values, in both single-threaded and parallel (3-thread) modes.
On x86_64 Linux, macOS, and Windows **each test is run twice** — once against
the `generic` binary and once against the `avx2` binary — and a side-by-side
performance comparison is recorded:

| Instance | Expected optimal | Time limit |
|---|---|---|
| `pp08a` | 7 350 | 2000 s |
| `sprint_hidden06_j` | 130 | 2000 s |
| `air03` | 340 160 | 2000 s |
| `air04` | 56 137 | 2000 s |
| `air05` | 26 374 | 2000 s |
| `nw04` | 16 862 | 2000 s |
| `mzzv11` | −21 718 | 2000 s |
| `trd445c` | −153 419.078836 | 2000 s |
| `nursesched-sprint02` | 58 | 2000 s |
| `stein45` | 30 | 2000 s |
| `neos-810286` | 2 877 | 2000 s |
| `neos-1281048` | 601 | 2000 s |
| `j3050_8` | 1 | 2000 s |
| `qiu` | −132.873136947 | 2000 s |
| `gesa2-o` | 25 779 856.3717 | 2000 s |
| `pk1` | 11 | 2000 s |
| `mas76` | 40 005.054142 | 2000 s |
| `app1-1` | −3 | 2000 s |
| `eil33-2` | 934.007916 | 2000 s |
| `fiber` | 405 935.18 | 2000 s |
| `neos-2987310-joes` | −607 702 988.291 | 2000 s |
| `neos-827175` | 112.00152 | 2000 s |
| `neos-3083819-nubu` | 6307996 | 2000 s |
| `markshare_4_0` | 1 | 2000 s |

Time limits are generous to avoid false failures on slow CI runners.

## Performance results

> *Auto-updated by CI after each successful
> [workflow run](../../actions/workflows/wheel.yml).*

<!-- PERF_RESULTS_START -->

## Summary

Geometric mean solve time (seconds) across all test instances.

### 1 thread

| Platform | generic (s) | avx2 (s) | avx2 speedup |
|---|---|---|---|
| Linux aarch64 | 57.92 | — | — |
| Darwin x86_64 | 83.65 | 26.63 | 3.14× |
| Darwin arm64 | 65.39 | — | — |
| Linux x86_64 | 41.72 | 14.58 | 2.86× |
| Windows AMD64 | 55.84 | 16.00 | 3.49× |

### 3 threads

| Platform | generic (s) | avx2 (s) | avx2 speedup |
|---|---|---|---|
| Linux aarch64 | 34.91 | — | — |
| Darwin x86_64 | 43.89 | 13.43 | 3.27× |
| Darwin arm64 | 36.44 | — | — |
| Linux x86_64 | 26.92 | 8.95 | 3.01× |
| Windows AMD64 | 34.55 | 9.96 | 3.47× |

## Per-instance results

### `pp08a`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 30.32 | 16.42 | 1.85× |
| Darwin x86_64 | avx2 | 14.60 | 7.61 | 1.92× |
| Darwin x86_64 | generic | 40.11 | 16.89 | 2.37× |
| Darwin arm64 | generic | 30.10 | 17.12 | 1.76× |
| Linux x86_64 | avx2 | 8.71 | 4.76 | 1.83× |
| Linux x86_64 | generic | 23.09 | 12.74 | 1.81× |
| Windows AMD64 | avx2 | 9.71 | 5.47 | 1.78× |
| Windows AMD64 | generic | 19.24 | 20.87 | 0.92× |

### `sprint_hidden06_j`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 186.72 | 188.32 | 0.99× |
| Darwin x86_64 | avx2 | 87.97 | 71.70 | 1.23× |
| Darwin x86_64 | generic | 224.57 | 212.05 | 1.06× |
| Darwin arm64 | generic | 219.12 | 213.59 | 1.03× |
| Linux x86_64 | avx2 | 45.56 | 46.73 | 0.98× |
| Linux x86_64 | generic | 133.40 | 133.61 | 1.00× |
| Windows AMD64 | avx2 | 53.88 | 54.38 | 0.99× |
| Windows AMD64 | generic | 180.93 | 184.09 | 0.98× |

### `air03`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 48.80 | 48.97 | 1.00× |
| Darwin x86_64 | avx2 | 11.17 | 10.45 | 1.07× |
| Darwin x86_64 | generic | 62.89 | 63.53 | 0.99× |
| Darwin arm64 | generic | 45.27 | 47.48 | 0.95× |
| Linux x86_64 | avx2 | 8.29 | 8.49 | 0.98× |
| Linux x86_64 | generic | 41.19 | 40.84 | 1.01× |
| Windows AMD64 | avx2 | 7.15 | 7.23 | 0.99× |
| Windows AMD64 | generic | 65.81 | 64.93 | 1.01× |

### `air04`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 210.97 | 173.19 | 1.22× |
| Darwin x86_64 | avx2 | 68.42 | 47.37 | 1.44× |
| Darwin x86_64 | generic | 269.10 | 212.27 | 1.27× |
| Darwin arm64 | generic | 185.22 | 171.08 | 1.08× |
| Linux x86_64 | avx2 | 42.00 | 37.77 | 1.11× |
| Linux x86_64 | generic | 171.72 | 133.68 | 1.28× |
| Windows AMD64 | avx2 | 40.40 | 36.17 | 1.12× |
| Windows AMD64 | generic | 250.89 | 186.85 | 1.34× |

### `air05`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 83.99 | 69.31 | 1.21× |
| Darwin x86_64 | avx2 | 41.46 | 34.93 | 1.19× |
| Darwin x86_64 | generic | 178.81 | 147.62 | 1.21× |
| Darwin arm64 | generic | 128.77 | 122.10 | 1.05× |
| Linux x86_64 | avx2 | 20.18 | 15.96 | 1.26× |
| Linux x86_64 | generic | 67.27 | 57.17 | 1.18× |
| Windows AMD64 | avx2 | 21.49 | 15.82 | 1.36× |
| Windows AMD64 | generic | 92.23 | 80.15 | 1.15× |

### `nw04`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 79.85 | 81.01 | 0.99× |
| Darwin x86_64 | avx2 | 24.12 | 16.74 | 1.44× |
| Darwin x86_64 | generic | 132.57 | 102.22 | 1.30× |
| Darwin arm64 | generic | 95.79 | 96.13 | 1.00× |
| Linux x86_64 | avx2 | 13.41 | 13.90 | 0.96× |
| Linux x86_64 | generic | 66.22 | 67.07 | 0.99× |
| Windows AMD64 | avx2 | 12.43 | 12.32 | 1.01× |
| Windows AMD64 | generic | 100.38 | 100.48 | 1.00× |

### `mzzv11`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 320.74 | 396.97 | 0.81× |
| Darwin x86_64 | avx2 | 324.91 | 171.89 | 1.89× |
| Darwin x86_64 | generic | 805.38 | 479.27 | 1.68× |
| Darwin arm64 | generic | 560.71 | 382.95 | 1.46× |
| Linux x86_64 | avx2 | 102.11 | 131.28 | 0.78× |
| Linux x86_64 | generic | 227.11 | 286.74 | 0.79× |
| Windows AMD64 | avx2 | 107.21 | 131.34 | 0.82× |
| Windows AMD64 | generic | 304.35 | 231.33 | 1.32× |

### `trd445c`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 2.08 | 2.11 | 0.99× |
| Darwin x86_64 | avx2 | 0.92 | 0.84 | 1.10× |
| Darwin x86_64 | generic | 1.99 | 1.95 | 1.02× |
| Darwin arm64 | generic | 1.54 | 1.37 | 1.13× |
| Linux x86_64 | avx2 | 0.59 | 0.64 | 0.92× |
| Linux x86_64 | generic | 1.56 | 1.60 | 0.97× |
| Windows AMD64 | avx2 | 0.71 | 0.71 | 1.01× |
| Windows AMD64 | generic | 1.63 | 1.65 | 0.99× |

### `nursesched-sprint02`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 159.69 | 161.82 | 0.99× |
| Darwin x86_64 | avx2 | 63.60 | 53.24 | 1.19× |
| Darwin x86_64 | generic | 199.20 | 192.79 | 1.03× |
| Darwin arm64 | generic | 154.72 | 176.43 | 0.88× |
| Linux x86_64 | avx2 | 36.43 | 37.69 | 0.97× |
| Linux x86_64 | generic | 110.56 | 113.54 | 0.97× |
| Windows AMD64 | avx2 | 43.09 | 42.58 | 1.01× |
| Windows AMD64 | generic | 179.36 | 164.86 | 1.09× |

### `stein45`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 36.58 | 153.16 | 0.24× |
| Darwin x86_64 | avx2 | 15.38 | 69.70 | 0.22× |
| Darwin x86_64 | generic | 40.68 | 243.76 | 0.17× |
| Darwin arm64 | generic | 30.38 | 153.37 | 0.20× |
| Linux x86_64 | avx2 | 10.12 | 37.19 | 0.27× |
| Linux x86_64 | generic | 26.65 | 138.43 | 0.19× |
| Windows AMD64 | avx2 | 11.36 | 67.57 | 0.17× |
| Windows AMD64 | generic | 32.09 | 183.63 | 0.17× |

### `neos-810286`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 35.19 | 35.27 | 1.00× |
| Darwin x86_64 | avx2 | 15.36 | 14.67 | 1.05× |
| Darwin x86_64 | generic | 46.61 | 45.19 | 1.03× |
| Darwin arm64 | generic | 42.80 | 40.59 | 1.05× |
| Linux x86_64 | avx2 | 9.07 | 9.57 | 0.95× |
| Linux x86_64 | generic | 24.11 | 25.44 | 0.95× |
| Windows AMD64 | avx2 | 9.82 | 10.28 | 0.96× |
| Windows AMD64 | generic | 29.87 | 31.44 | 0.95× |

### `neos-1281048`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 32.30 | 20.60 | 1.57× |
| Darwin x86_64 | avx2 | 13.12 | 8.53 | 1.54× |
| Darwin x86_64 | generic | 34.97 | 34.08 | 1.03× |
| Darwin arm64 | generic | 28.23 | 23.00 | 1.23× |
| Linux x86_64 | avx2 | 9.44 | 5.71 | 1.65× |
| Linux x86_64 | generic | 23.81 | 16.91 | 1.41× |
| Windows AMD64 | avx2 | 10.24 | 6.41 | 1.60× |
| Windows AMD64 | generic | 31.10 | 35.06 | 0.89× |

### `j3050_8`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 6.19 | 7.45 | 0.83× |
| Darwin x86_64 | avx2 | 3.41 | 4.83 | 0.71× |
| Darwin x86_64 | generic | 8.30 | 14.13 | 0.59× |
| Darwin arm64 | generic | 7.19 | 12.12 | 0.59× |
| Linux x86_64 | avx2 | 1.64 | 2.01 | 0.82× |
| Linux x86_64 | generic | 4.64 | 6.05 | 0.77× |
| Windows AMD64 | avx2 | 2.00 | 2.46 | 0.81× |
| Windows AMD64 | generic | 5.44 | 7.00 | 0.78× |

### `qiu`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 477.13 | 36.62 | 13.03× |
| Darwin x86_64 | avx2 | 120.21 | 13.69 | 8.78× |
| Darwin x86_64 | generic | 307.18 | 39.55 | 7.77× |
| Darwin arm64 | generic | 259.12 | 34.29 | 7.56× |
| Linux x86_64 | avx2 | 140.75 | 10.61 | 13.27× |
| Linux x86_64 | generic | 334.91 | 26.33 | 12.72× |
| Windows AMD64 | avx2 | 141.48 | 11.89 | 11.90× |
| Windows AMD64 | generic | 347.80 | 27.99 | 12.43× |

### `gesa2-o`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 7.77 | 9.48 | 0.82× |
| Darwin x86_64 | avx2 | 3.78 | 3.43 | 1.10× |
| Darwin x86_64 | generic | 10.73 | 11.75 | 0.91× |
| Darwin arm64 | generic | 9.52 | 7.71 | 1.23× |
| Linux x86_64 | avx2 | 2.01 | 2.54 | 0.79× |
| Linux x86_64 | generic | 5.61 | 7.28 | 0.77× |
| Windows AMD64 | avx2 | 2.39 | 2.99 | 0.80× |
| Windows AMD64 | generic | 7.27 | 7.33 | 0.99× |

### `pk1`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 113.39 | 5.27 | 21.53× |
| Darwin x86_64 | avx2 | 45.84 | 3.21 | 14.26× |
| Darwin x86_64 | generic | 109.26 | 7.84 | 13.94× |
| Darwin arm64 | generic | 87.39 | 4.25 | 20.55× |
| Linux x86_64 | avx2 | 30.06 | 1.65 | 18.27× |
| Linux x86_64 | generic | 86.10 | 4.88 | 17.64× |
| Windows AMD64 | avx2 | 33.92 | 2.10 | 16.19× |
| Windows AMD64 | generic | 89.63 | 5.17 | 17.34× |

### `mas76`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 97.60 | 3.72 | 26.23× |
| Darwin x86_64 | avx2 | 38.25 | 2.10 | 18.18× |
| Darwin x86_64 | generic | 103.21 | 5.39 | 19.14× |
| Darwin arm64 | generic | 79.04 | 3.74 | 21.12× |
| Linux x86_64 | avx2 | 25.55 | 0.85 | 30.09× |
| Linux x86_64 | generic | 69.68 | 3.13 | 22.23× |
| Windows AMD64 | avx2 | 28.86 | 0.99 | 29.29× |
| Windows AMD64 | generic | 74.09 | 3.93 | 18.86× |

### `app1-1`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 15.41 | 13.51 | 1.14× |
| Darwin x86_64 | avx2 | 10.24 | 8.10 | 1.26× |
| Darwin x86_64 | generic | 38.48 | 25.30 | 1.52× |
| Darwin arm64 | generic | 24.60 | 19.73 | 1.25× |
| Linux x86_64 | avx2 | 3.38 | 2.96 | 1.14× |
| Linux x86_64 | generic | 9.16 | 8.09 | 1.13× |
| Windows AMD64 | avx2 | 3.78 | 3.30 | 1.15× |
| Windows AMD64 | generic | 11.94 | 10.49 | 1.14× |

### `eil33-2`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 274.25 | 399.92 | 0.69× |
| Darwin x86_64 | avx2 | 84.11 | 51.77 | 1.62× |
| Darwin x86_64 | generic | 286.04 | 198.97 | 1.44× |
| Darwin arm64 | generic | 233.38 | 168.45 | 1.39× |
| Linux x86_64 | avx2 | 66.05 | 91.01 | 0.73× |
| Linux x86_64 | generic | 196.76 | 326.94 | 0.60× |
| Windows AMD64 | avx2 | 75.61 | 118.74 | 0.64× |
| Windows AMD64 | generic | 253.79 | 428.76 | 0.59× |

### `fiber`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 7.92 | 12.30 | 0.64× |
| Darwin x86_64 | avx2 | 3.97 | 5.02 | 0.79× |
| Darwin x86_64 | generic | 12.02 | 14.54 | 0.83× |
| Darwin arm64 | generic | 8.45 | 13.71 | 0.62× |
| Linux x86_64 | avx2 | 1.81 | 2.87 | 0.63× |
| Linux x86_64 | generic | 5.99 | 9.96 | 0.60× |
| Windows AMD64 | avx2 | 2.12 | 2.97 | 0.71× |
| Windows AMD64 | generic | 7.90 | 11.15 | 0.71× |

### `neos-2987310-joes`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 40.60 | 40.16 | 1.01× |
| Darwin x86_64 | avx2 | 15.77 | 15.91 | 0.99× |
| Darwin x86_64 | generic | 49.03 | 42.94 | 1.14× |
| Darwin arm64 | generic | 33.78 | 38.88 | 0.87× |
| Linux x86_64 | avx2 | 9.07 | 9.44 | 0.96× |
| Linux x86_64 | generic | 25.77 | 26.34 | 0.98× |
| Windows AMD64 | avx2 | 11.87 | 11.52 | 1.03× |
| Windows AMD64 | generic | 33.96 | 33.86 | 1.00× |

### `neos-827175`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 11.74 | 11.97 | 0.98× |
| Darwin x86_64 | avx2 | — | 4.55 | — |
| Darwin x86_64 | generic | — | 10.74 | — |
| Darwin arm64 | generic | — | 10.62 | — |
| Linux x86_64 | avx2 | 3.40 | 3.57 | 0.95× |
| Linux x86_64 | generic | 7.87 | 8.19 | 0.96× |
| Windows AMD64 | avx2 | 3.54 | 3.62 | 0.98× |
| Windows AMD64 | generic | 9.31 | 9.14 | 1.02× |

### `neos-3083819-nubu`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 38.66 | 15.77 | 2.45× |
| Darwin x86_64 | avx2 | 22.20 | 7.83 | 2.83× |
| Darwin x86_64 | generic | 65.87 | 17.43 | 3.78× |
| Darwin arm64 | generic | 61.36 | 18.05 | 3.40× |
| Linux x86_64 | avx2 | 11.13 | 4.99 | 2.23× |
| Linux x86_64 | generic | 27.61 | 11.95 | 2.31× |
| Windows AMD64 | avx2 | 12.39 | 4.96 | 2.50× |
| Windows AMD64 | generic | 34.58 | 13.39 | 2.58× |

### `markshare_4_0`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 122.22 | 2.59 | 47.20× |
| Darwin x86_64 | avx2 | 54.26 | 2.46 | 22.05× |
| Darwin x86_64 | generic | 149.87 | 5.64 | 26.58× |
| Darwin arm64 | generic | 81.95 | 4.06 | 20.20× |
| Linux x86_64 | avx2 | 26.92 | 0.61 | 43.85× |
| Linux x86_64 | generic | 73.92 | 2.04 | 36.17× |
| Windows AMD64 | avx2 | 29.67 | 0.77 | 38.35× |
| Windows AMD64 | generic | 77.25 | 2.41 | 32.03× |

### `irp`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 24.24 | 24.68 | 0.98× |
| Darwin x86_64 | avx2 | 11.22 | 11.02 | 1.02× |
| Darwin x86_64 | generic | 64.17 | 60.28 | 1.06× |
| Darwin arm64 | generic | 51.10 | 62.54 | 0.82× |
| Linux x86_64 | avx2 | 4.27 | 4.44 | 0.96× |
| Linux x86_64 | generic | 19.60 | 19.96 | 0.98× |
| Windows AMD64 | avx2 | 3.97 | 4.13 | 0.96× |
| Windows AMD64 | generic | 30.36 | 30.79 | 0.99× |

### `qap10`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 164.55 | 138.56 | 1.19× |
| Darwin x86_64 | avx2 | 77.00 | 52.39 | 1.47× |
| Darwin x86_64 | generic | 169.52 | 137.02 | 1.24× |
| Darwin arm64 | generic | 163.23 | 148.25 | 1.10× |
| Linux x86_64 | avx2 | 57.98 | 56.95 | 1.02× |
| Linux x86_64 | generic | 131.34 | 128.44 | 1.02× |
| Windows AMD64 | avx2 | 62.30 | 61.09 | 1.02× |
| Windows AMD64 | generic | 154.01 | 150.72 | 1.02× |

### `swath1`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 325.55 | 41.11 | 7.92× |
| Darwin x86_64 | avx2 | 524.87 | 14.30 | 36.70× |
| Darwin x86_64 | generic | 1443.83 | 51.75 | 27.90× |
| Darwin arm64 | generic | 1240.00 | 44.69 | 27.75× |
| Linux x86_64 | avx2 | 73.42 | 8.20 | 8.96× |
| Linux x86_64 | generic | 215.96 | 32.73 | 6.60× |
| Windows AMD64 | avx2 | 77.31 | 10.08 | 7.67× |
| Windows AMD64 | generic | 1554.10 | 44.43 | 34.98× |

### `physiciansched6-2`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 47.77 | 46.93 | 1.02× |
| Darwin x86_64 | avx2 | 12.87 | 12.59 | 1.02× |
| Darwin x86_64 | generic | 79.14 | 79.58 | 0.99× |
| Darwin arm64 | generic | 59.94 | 62.09 | 0.97× |
| Linux x86_64 | avx2 | 16.88 | 17.24 | 0.98× |
| Linux x86_64 | generic | 33.15 | 33.36 | 0.99× |
| Windows AMD64 | avx2 | 18.22 | 18.09 | 1.01× |
| Windows AMD64 | generic | 73.40 | 72.68 | 1.01× |

### `mzzv42z`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 281.30 | 217.88 | 1.29× |
| Darwin x86_64 | avx2 | 102.22 | 95.65 | 1.07× |
| Darwin x86_64 | generic | 256.33 | 257.24 | 1.00× |
| Darwin arm64 | generic | 191.48 | 180.93 | 1.06× |
| Linux x86_64 | avx2 | 84.20 | 65.92 | 1.28× |
| Linux x86_64 | generic | 195.51 | 157.90 | 1.24× |
| Windows AMD64 | avx2 | 89.40 | 71.21 | 1.26× |
| Windows AMD64 | generic | 153.71 | 151.57 | 1.01× |

### `neos-860300`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 132.76 | 92.09 | 1.44× |
| Darwin x86_64 | avx2 | 35.52 | 14.84 | 2.39× |
| Darwin x86_64 | generic | 117.09 | 46.95 | 2.49× |
| Darwin arm64 | generic | 111.28 | 46.53 | 2.39× |
| Linux x86_64 | avx2 | 33.44 | 24.34 | 1.37× |
| Linux x86_64 | generic | 83.62 | 66.14 | 1.26× |
| Windows AMD64 | avx2 | 44.96 | 29.77 | 1.51× |
| Windows AMD64 | generic | 119.87 | 89.43 | 1.34× |


<!-- PERF_RESULTS_END -->

## NAQ — Never Asked Questions

### Why not benchmark on the full [MIPLIB 2017](https://miplib.zib.de/) library?

Several practical constraints shape the benchmark set:

1. **CI time limits.**  GitHub Actions enforces a 6-hour wall-clock limit per
   job.  The full MIPLIB 2017 collection contains ~240 instances, many of
   which take hours even on fast hardware.  Including all of them would make
   every CI run time out before producing any useful measurements.

2. **Comparing apples to apples requires instances solved to optimality.**  If
   some instances are only solved within a time limit (i.e., a gap > 0 %), a
   meaningful performance comparison must account for both solve time *and*
   solution quality simultaneously.  This greatly complicates analysis and
   makes plots harder to interpret.  Restricting to instances that CBC reliably
   solves to proven optimality keeps the comparison clean: a single elapsed-time
   number per instance is all that is needed.

3. **The instance set is intentionally biased toward set packing / covering /
   partitioning structure.**  Most instances in the benchmark (`pp08a`,
   `sprint_hidden06_j`, `nw04`, `mzzv11`, `nursesched-sprint02`, `air0x`,
   `trd445c`) contain large blocks of set packing, covering, or partitioning
   constraints.  This structure arises naturally in applications such as crew
   scheduling, nurse scheduling, vehicle routing, and cutting stock —
   exactly the domain where [column generation](https://en.wikipedia.org/wiki/Column_generation)
   is most valuable.  Since the benchmark focuses on this problem class rather
   than providing a general-purpose solver survey, it is a specially interesting use case.

## Local debug builds

The released wheels include an optimised build and a **debug build** (see
[Build variants](#build-variants)).  For most debugging needs, `CBCBOX_BUILD=debug`
is all you need.  If you want to rebuild with a sanitizer or need exact parity
with the CI container, use the scripts in `scripts/`.

| Script | Platform | Environment | Output directory |
|---|---|---|---|
| `scripts/build_debug.sh` | Linux, macOS | native (host compiler) | `cbc_dist_debug_avx2/` (x86_64) or `cbc_dist_debug/` (ARM64) |
| `scripts/build_debug_manylinux.sh` | Linux | Docker — manylinux_2_28 container (exact CI parity) | same as above |
| `scripts/build_debug_windows.ps1` | Windows | MSYS2 / MinGW64 | `cbc_dist_debug_avx2\` |

### Quick start

**Linux / macOS (native build):**

```bash
# x86_64 → debug + AVX2 → cbc_dist_debug_avx2/bin/cbc
# ARM64  → debug only  → cbc_dist_debug/bin/cbc
./scripts/build_debug.sh

# With AddressSanitizer (Linux/macOS only):
./scripts/build_debug.sh --asan

# With ThreadSanitizer:
./scripts/build_debug.sh --tsan

# Force a clean rebuild from scratch (required when switching sanitizers):
./scripts/build_debug.sh --asan --clean
```

**Linux (manylinux_2_28 container — matches CI exactly):**

```bash
# Requires Docker; the script prints install instructions if it is missing.
./scripts/build_debug_manylinux.sh
./scripts/build_debug_manylinux.sh --asan
./scripts/build_debug_manylinux.sh --tsan
```

**Windows (PowerShell):**

```powershell
# Requires MSYS2 at C:\msys64.  Note: sanitizers are not supported on Windows/MinGW.
.\scripts\build_debug_windows.ps1
.\scripts\build_debug_windows.ps1 -Clean   # force full rebuild
```

### Debugging

```bash
# GDB (Linux):
gdb cbc_dist_debug_avx2/bin/cbc
(gdb) run mymodel.mps -solve -quit

# LLDB (macOS):
lldb cbc_dist_debug/bin/cbc
(lldb) run mymodel.mps -solve -quit
```

### Sanitizer tips

> **Note:** The debug build shipped in the wheel does **not** include a sanitizer.
> Use the local build scripts above (`--asan` / `--tsan`) on your development
> machine to enable sanitizer instrumentation.

| Sanitizer | Flag | What it catches | Runtime env var |
|---|---|---|---|
| AddressSanitizer | `--asan` | heap/stack buffer overflows, use-after-free, memory leaks | `ASAN_OPTIONS=detect_leaks=0` to suppress system-lib false positives |
| ThreadSanitizer  | `--tsan` | data races between threads | `TSAN_OPTIONS=halt_on_error=0` to log races without aborting |

ASan and TSan are mutually exclusive.  Neither is available on Windows/MinGW.
Always pass `--clean` when switching from one sanitizer to another to avoid
linking mismatched object files.

OpenBLAS is always built **without** sanitizer flags to avoid false positives
from hand-optimised BLAS assembly; only the COIN-OR stack is instrumented.

## License

CBC and all COIN-OR components are distributed under the
[Eclipse Public License 2.0](https://opensource.org/licenses/EPL-2.0).
OpenBLAS is distributed under the BSD 3-Clause licence.
SuiteSparse AMD is distributed under the BSD 3-Clause licence.
