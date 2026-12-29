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
built from the COIN-OR revisions in `source-lock.json`.
To update dependencies, change the lock to tested commits. Existing source
checkouts must be clean and at those commits; the build will not modify them.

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

The AVX2/Haswell build is **~3.2×** faster than the generic build on average (geometric mean across 30 instances, 2 x86_64 platforms: Darwin x86_64, Linux x86_64).

<!-- PERF_SPEEDUP_END -->

<!-- PERF_PLOT_START -->

![CBC solve time — generic vs AVX2/Haswell (Linux x86_64)](https://raw.githubusercontent.com/h-g-s/cbcbox/master/docs/perf_avx2_speedup.png)

*Single-threaded solve time across benchmark instances on Linux x86_64, sorted by solve time. Speedup factor shown above each pair. Lower is better.*

See also: [Windows AMD64 + macOS x86_64 summary](https://raw.githubusercontent.com/h-g-s/cbcbox/master/docs/perf_avx2_other.png)

<!-- PERF_PLOT_END -->

## Build variants

On **x86_64 Linux, macOS, and Windows**, new wheels ship two complete release
stacks. Debug builds are available as [separate downloads](docs/debug.md).

| Variant | OpenBLAS kernel | Clp SIMD | Flags | Minimum CPU |
|---|---|---|---|---|
| `generic` | `DYNAMIC_ARCH=1` (runtime dispatch, Nehalem–Zen targets) | standard | `-O3` | any x86_64 |
| `avx2` | `DYNAMIC_ARCH=1` + `DYNAMIC_LIST=HASWELL SKYLAKEX` | `-march=haswell -DCOIN_AVX2=4` | `-O3 -march=haswell` | Haswell (2013+) |
| `debug` (separate download) | same as `avx2` on x86_64, `generic` elsewhere | same as `avx2` on x86_64 | `-O1 -g -fno-omit-frame-pointer` | same as `avx2` |

**Non-x86_64 platforms** (Linux aarch64, macOS arm64) ship `generic` in the
wheel and a separate debug archive. The already-published 2.938 wheels retain
their bundled debug builds; this separation applies to subsequent builds.

At import time `cbcbox` automatically selects `avx2` when available **and** the running CPU supports AVX2; otherwise it falls back to `generic`.

You can override the selection with the `CBCBOX_BUILD` environment variable:

```bash
# Force generic (portable) build
CBCBOX_BUILD=generic cbc mymodel.mps -solve -quit

# Force AVX2-optimised build (raises an error if not available on this platform/CPU)
CBCBOX_BUILD=avx2 cbc mymodel.mps -solve -quit

```

For debugging, extract the platform's [debug archive](docs/debug.md) and run
its executable directly. `CBCBOX_BUILD=debug` remains supported for older
wheels or developer installations containing a debug tree.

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

New Linux wheels retain runtime and native-linker library names, but omit
redundant byte-identical versioned aliases and unused Osi unit-test libraries.
Generic and Haswell (on x86_64) release builds remain included; debug builds
are [separate downloads](docs/debug.md).

Platform-specific download links and installation instructions are also
available on the [CBC Box website](https://h-g-s.github.io/cbcbox/).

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
| **Cbc** | locked commit | Branch-and-cut MIP solver |
| **Cgl** | locked commit | Cut generation library |
| **Clp** | locked commit | Simplex LP solver (used as the MIP node relaxation) |
| **Osi** | locked commit | Open Solver Interface |
| **CoinUtils** | locked commit | Utility library (shared by all COIN-OR packages) |
| **[AMD](https://github.com/DrTimothyAldenDavis/SuiteSparse)** (SuiteSparse v7.12.2) | v7.12.2 | Sparse matrix fill-reducing ordering |
| **[OpenBLAS](https://github.com/OpenMathLib/OpenBLAS)** | v0.3.34 + [patches](patches/openblas/) | Optimised BLAS/LAPACK for LP basis factorisation |

OpenBLAS v0.3.34 is built with a backport of upstream
[OpenMathLib/OpenBLAS#6027](https://github.com/OpenMathLib/OpenBLAS/pull/6027), which fixes
DGEMM crashes on AMD Zen 4/5 CPUs (OpenMathLib/OpenBLAS#6026). Applied patches are
recorded in each build's `sources.json`. On Linux ARM64, OpenBLAS is built with
`DYNAMIC_ARCH=1 TARGET=ARMV8`, so its common code targets ARMv8.0 (e.g. Raspberry Pi 3/4/5
with a 64-bit OS, Neoverse N1) while optimised kernels are still selected at runtime.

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
| Linux aarch64 | 58.64 | — | — |
| Darwin x86_64 | 87.19 | 28.95 | 3.01× |
| Darwin arm64 | 66.22 | — | — |
| Linux x86_64 | 62.80 | 18.94 | 3.31× |

### 3 threads

| Platform | generic (s) | avx2 (s) | avx2 speedup |
|---|---|---|---|
| Linux aarch64 | 35.55 | — | — |
| Darwin x86_64 | 46.21 | 15.73 | 2.94× |
| Darwin arm64 | 35.30 | — | — |
| Linux x86_64 | 40.40 | 11.11 | 3.64× |

## Per-instance results

### `pp08a`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 31.63 | 16.63 | 1.90× |
| Darwin x86_64 | avx2 | 14.43 | 7.23 | 2.00× |
| Darwin x86_64 | generic | 39.47 | 21.03 | 1.88× |
| Darwin arm64 | generic | 36.48 | 17.57 | 2.08× |
| Linux x86_64 | avx2 | 10.93 | 5.67 | 1.93× |
| Linux x86_64 | generic | 33.63 | 18.90 | 1.78× |

### `sprint_hidden06_j`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 191.74 | 190.28 | 1.01× |
| Darwin x86_64 | avx2 | 87.95 | 82.20 | 1.07× |
| Darwin x86_64 | generic | 254.35 | 212.08 | 1.20× |
| Darwin arm64 | generic | 238.75 | 199.69 | 1.20× |
| Linux x86_64 | avx2 | 56.86 | 56.99 | 1.00× |
| Linux x86_64 | generic | 218.26 | 219.92 | 0.99× |

### `air03`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 48.71 | 48.75 | 1.00× |
| Darwin x86_64 | avx2 | 12.04 | 12.31 | 0.98× |
| Darwin x86_64 | generic | 66.55 | 63.53 | 1.05× |
| Darwin arm64 | generic | 48.63 | 47.14 | 1.03× |
| Linux x86_64 | avx2 | 12.30 | 12.40 | 0.99× |
| Linux x86_64 | generic | 57.88 | 58.57 | 0.99× |

### `air04`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 212.78 | 172.52 | 1.23× |
| Darwin x86_64 | avx2 | 72.99 | 57.27 | 1.27× |
| Darwin x86_64 | generic | 259.97 | 242.78 | 1.07× |
| Darwin arm64 | generic | 206.21 | 169.67 | 1.22× |
| Linux x86_64 | avx2 | 54.32 | 50.17 | 1.08× |
| Linux x86_64 | generic | 253.53 | 200.19 | 1.27× |

### `air05`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 84.68 | 69.90 | 1.21× |
| Darwin x86_64 | avx2 | 46.80 | 36.05 | 1.30× |
| Darwin x86_64 | generic | 180.67 | 149.38 | 1.21× |
| Darwin arm64 | generic | 126.28 | 115.58 | 1.09× |
| Linux x86_64 | avx2 | 25.95 | 20.70 | 1.25× |
| Linux x86_64 | generic | 98.30 | 84.59 | 1.16× |

### `nw04`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 80.64 | 81.36 | 0.99× |
| Darwin x86_64 | avx2 | 23.94 | 19.97 | 1.20× |
| Darwin x86_64 | generic | 138.62 | 98.07 | 1.41× |
| Darwin arm64 | generic | 93.11 | 79.42 | 1.17× |
| Linux x86_64 | avx2 | 19.08 | 19.27 | 0.99× |
| Linux x86_64 | generic | 91.95 | 93.09 | 0.99× |

### `mzzv11`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 328.87 | 405.90 | 0.81× |
| Darwin x86_64 | avx2 | 340.11 | 211.30 | 1.61× |
| Darwin x86_64 | generic | 806.75 | 448.55 | 1.80× |
| Darwin arm64 | generic | 570.56 | 390.73 | 1.46× |
| Linux x86_64 | avx2 | 122.16 | 154.50 | 0.79× |
| Linux x86_64 | generic | 332.14 | 422.38 | 0.79× |

### `trd445c`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 2.11 | 2.13 | 0.99× |
| Darwin x86_64 | avx2 | 0.85 | 0.74 | 1.15× |
| Darwin x86_64 | generic | 2.23 | 2.27 | 0.98× |
| Darwin arm64 | generic | 1.53 | 1.44 | 1.07× |
| Linux x86_64 | avx2 | 0.77 | 0.79 | 0.98× |
| Linux x86_64 | generic | 2.33 | 2.39 | 0.98× |

### `nursesched-sprint02`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 160.36 | 162.02 | 0.99× |
| Darwin x86_64 | avx2 | 69.22 | 57.10 | 1.21× |
| Darwin x86_64 | generic | 195.75 | 197.18 | 0.99× |
| Darwin arm64 | generic | 167.81 | 167.80 | 1.00× |
| Linux x86_64 | avx2 | 45.99 | 46.60 | 0.99× |
| Linux x86_64 | generic | 182.90 | 186.46 | 0.98× |

### `stein45`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 36.71 | 156.90 | 0.23× |
| Darwin x86_64 | avx2 | 17.72 | 77.96 | 0.23× |
| Darwin x86_64 | generic | 41.53 | 255.99 | 0.16× |
| Darwin arm64 | generic | 29.90 | 152.55 | 0.20× |
| Linux x86_64 | avx2 | 12.99 | 44.73 | 0.29× |
| Linux x86_64 | generic | 38.75 | 192.24 | 0.20× |

### `neos-810286`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 35.20 | 36.16 | 0.97× |
| Darwin x86_64 | avx2 | 18.95 | 17.22 | 1.10× |
| Darwin x86_64 | generic | 45.06 | 41.42 | 1.09× |
| Darwin arm64 | generic | 38.74 | 38.54 | 1.01× |
| Linux x86_64 | avx2 | 11.66 | 12.27 | 0.95× |
| Linux x86_64 | generic | 37.58 | 39.66 | 0.95× |

### `neos-1281048`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 32.35 | 20.64 | 1.57× |
| Darwin x86_64 | avx2 | 14.55 | 10.98 | 1.32× |
| Darwin x86_64 | generic | 34.00 | 31.48 | 1.08× |
| Darwin arm64 | generic | 29.43 | 24.45 | 1.20× |
| Linux x86_64 | avx2 | 11.62 | 6.83 | 1.70× |
| Linux x86_64 | generic | 34.46 | 24.61 | 1.40× |

### `j3050_8`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 6.31 | 7.62 | 0.83× |
| Darwin x86_64 | avx2 | 3.87 | 5.10 | 0.76× |
| Darwin x86_64 | generic | 9.06 | 14.94 | 0.61× |
| Darwin arm64 | generic | 7.09 | 10.93 | 0.65× |
| Linux x86_64 | avx2 | 2.03 | 2.41 | 0.84× |
| Linux x86_64 | generic | 6.90 | 8.85 | 0.78× |

### `qiu`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 479.58 | 39.75 | 12.06× |
| Darwin x86_64 | avx2 | 139.75 | 15.81 | 8.84× |
| Darwin x86_64 | generic | 326.40 | 36.11 | 9.04× |
| Darwin arm64 | generic | 267.15 | 29.19 | 9.15× |
| Linux x86_64 | avx2 | 176.51 | 11.30 | 15.62× |
| Linux x86_64 | generic | 502.56 | 43.97 | 11.43× |

### `gesa2-o`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 7.91 | 9.69 | 0.82× |
| Darwin x86_64 | avx2 | 4.76 | 4.07 | 1.17× |
| Darwin x86_64 | generic | 12.57 | 10.57 | 1.19× |
| Darwin arm64 | generic | 8.50 | 7.90 | 1.08× |
| Linux x86_64 | avx2 | 2.53 | 3.09 | 0.82× |
| Linux x86_64 | generic | 8.35 | 10.60 | 0.79× |

### `pk1`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 112.89 | 5.38 | 21.00× |
| Darwin x86_64 | avx2 | 55.58 | 3.42 | 16.28× |
| Darwin x86_64 | generic | 135.09 | 6.67 | 20.26× |
| Darwin arm64 | generic | 86.48 | 4.71 | 18.34× |
| Linux x86_64 | avx2 | 41.29 | 2.14 | 19.25× |
| Linux x86_64 | generic | 123.38 | 6.88 | 17.93× |

### `mas76`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 97.42 | 3.84 | 25.36× |
| Darwin x86_64 | avx2 | 48.56 | 3.12 | 15.55× |
| Darwin x86_64 | generic | 116.64 | 4.98 | 23.41× |
| Darwin arm64 | generic | 67.32 | 4.41 | 15.25× |
| Linux x86_64 | avx2 | 39.44 | 1.00 | 39.46× |
| Linux x86_64 | generic | 107.28 | 4.74 | 22.63× |

### `app1-1`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 15.55 | 13.58 | 1.14× |
| Darwin x86_64 | avx2 | 12.66 | 9.69 | 1.31× |
| Darwin x86_64 | generic | 37.31 | 26.85 | 1.39× |
| Darwin arm64 | generic | 26.87 | 19.86 | 1.35× |
| Linux x86_64 | avx2 | 4.53 | 3.90 | 1.16× |
| Linux x86_64 | generic | 14.98 | 13.36 | 1.12× |

### `eil33-2`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 279.86 | 401.10 | 0.70× |
| Darwin x86_64 | avx2 | 93.75 | 63.28 | 1.48× |
| Darwin x86_64 | generic | 266.93 | 193.73 | 1.38× |
| Darwin arm64 | generic | 245.96 | 160.10 | 1.54× |
| Linux x86_64 | avx2 | 85.34 | 110.28 | 0.77× |
| Linux x86_64 | generic | 292.20 | 483.25 | 0.60× |

### `fiber`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 8.02 | 12.56 | 0.64× |
| Darwin x86_64 | avx2 | 4.53 | 5.72 | 0.79× |
| Darwin x86_64 | generic | 11.25 | 16.51 | 0.68× |
| Darwin arm64 | generic | 9.68 | 12.11 | 0.80× |
| Linux x86_64 | avx2 | 2.30 | 3.66 | 0.63× |
| Linux x86_64 | generic | 8.93 | 14.81 | 0.60× |

### `neos-2987310-joes`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 41.07 | 41.35 | 0.99× |
| Darwin x86_64 | avx2 | 16.78 | 19.29 | 0.87× |
| Darwin x86_64 | generic | 40.49 | 44.76 | 0.90× |
| Darwin arm64 | generic | 37.61 | 34.25 | 1.10× |
| Linux x86_64 | avx2 | 11.56 | 12.23 | 0.95× |
| Linux x86_64 | generic | 41.49 | 41.86 | 0.99× |

### `neos-827175`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 12.04 | 12.45 | 0.97× |
| Darwin x86_64 | avx2 | — | 6.02 | — |
| Darwin x86_64 | generic | — | 12.97 | — |
| Darwin arm64 | generic | — | 10.06 | — |
| Linux x86_64 | avx2 | 4.14 | 4.42 | 0.94× |
| Linux x86_64 | generic | 11.40 | 11.80 | 0.97× |

### `neos-3083819-nubu`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 39.85 | 16.15 | 2.47× |
| Darwin x86_64 | avx2 | 22.83 | 10.25 | 2.23× |
| Darwin x86_64 | generic | 69.55 | 21.39 | 3.25× |
| Darwin arm64 | generic | 59.79 | 18.73 | 3.19× |
| Linux x86_64 | avx2 | 13.55 | 5.33 | 2.54× |
| Linux x86_64 | generic | 41.68 | 18.75 | 2.22× |

### `markshare_4_0`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 124.69 | 2.70 | 46.17× |
| Darwin x86_64 | avx2 | 56.90 | 2.85 | 19.97× |
| Darwin x86_64 | generic | 145.09 | 6.73 | 21.56× |
| Darwin arm64 | generic | 82.76 | 4.01 | 20.65× |
| Linux x86_64 | avx2 | 45.59 | 0.74 | 61.20× |
| Linux x86_64 | generic | 121.73 | 2.95 | 41.32× |

### `irp`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 24.33 | 24.63 | 0.99× |
| Darwin x86_64 | avx2 | 11.95 | 12.89 | 0.93× |
| Darwin x86_64 | generic | 66.09 | 71.78 | 0.92× |
| Darwin arm64 | generic | 53.16 | 53.43 | 1.00× |
| Linux x86_64 | avx2 | 6.09 | 6.32 | 0.96× |
| Linux x86_64 | generic | 26.95 | 27.58 | 0.98× |

### `qap10`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 164.63 | 139.24 | 1.18× |
| Darwin x86_64 | avx2 | 69.04 | 63.59 | 1.09× |
| Darwin x86_64 | generic | 199.44 | 163.36 | 1.22× |
| Darwin arm64 | generic | 162.04 | 136.17 | 1.19× |
| Linux x86_64 | avx2 | 73.66 | 72.58 | 1.01× |
| Linux x86_64 | generic | 201.14 | 198.07 | 1.02× |

### `swath1`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 328.73 | 41.45 | 7.93× |
| Darwin x86_64 | avx2 | 469.78 | 17.19 | 27.33× |
| Darwin x86_64 | generic | 1579.26 | 63.31 | 24.95× |
| Darwin arm64 | generic | 1192.39 | 38.95 | 30.61× |
| Linux x86_64 | avx2 | 93.48 | 10.40 | 8.98× |
| Linux x86_64 | generic | 342.46 | 50.91 | 6.73× |

### `physiciansched6-2`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 48.44 | 49.07 | 0.99× |
| Darwin x86_64 | avx2 | 12.50 | 15.22 | 0.82× |
| Darwin x86_64 | generic | 95.16 | 92.89 | 1.02× |
| Darwin arm64 | generic | 58.77 | 60.26 | 0.98× |
| Linux x86_64 | avx2 | 19.54 | 19.60 | 1.00× |
| Linux x86_64 | generic | 49.20 | 49.58 | 0.99× |

### `mzzv42z`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 288.81 | 225.54 | 1.28× |
| Darwin x86_64 | avx2 | 116.33 | 121.35 | 0.96× |
| Darwin x86_64 | generic | 306.85 | 288.96 | 1.06× |
| Darwin arm64 | generic | 186.78 | 196.52 | 0.95× |
| Linux x86_64 | avx2 | 97.46 | 77.23 | 1.26× |
| Linux x86_64 | generic | 284.45 | 226.87 | 1.25× |

### `neos-860300`

| Platform | Build | 1 thread (s) | 3 threads (s) | parallel speedup |
|---|---|---|---|---|
| Linux aarch64 | generic | 133.79 | 92.45 | 1.45× |
| Darwin x86_64 | avx2 | 43.53 | 18.51 | 2.35× |
| Darwin x86_64 | generic | 118.33 | 47.86 | 2.47× |
| Darwin arm64 | generic | 100.05 | 44.38 | 2.25× |
| Linux x86_64 | avx2 | 43.54 | 31.03 | 1.40× |
| Linux x86_64 | generic | 134.18 | 104.28 | 1.29× |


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

New wheels include only optimised release builds. For debugging, use the
[separate debug downloads](docs/debug.md), or rebuild locally using the
scripts in `scripts/`. Published 2.938 wheels still support their original
bundled debug build through `CBCBOX_BUILD=debug`.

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

> Separate CI debug downloads retain symbols but do not include sanitizers.
> Use the local scripts with `--asan` or `--tsan` for sanitizer instrumentation;
> Windows/MinGW debug builds do not support these sanitizers.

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
