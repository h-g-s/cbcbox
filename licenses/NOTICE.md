# Third-party notices

The binary distribution contains components under several licenses. Selected
texts and copyright notices are included in this directory and in each
variant's `share/doc/coin-or-*` directories.

| Component | License and notice |
|---|---|
| Cbc, Cgl, Clp, Osi, CoinUtils and cbcbox | EPL-2.0: `EPL-2.0.txt` |
| OpenBLAS | BSD-3-Clause: `OpenBLAS-v0.3.34.txt` |
| Reference LAPACK included in OpenBLAS | BSD-3-Clause: `LAPACK-v0.3.34.txt`, `LAPACKE-v0.3.34.txt` |
| SuiteSparse AMD | BSD-3-Clause: `SuiteSparse-AMD-v7.12.2.txt` |
| SuiteSparse_config | BSD-3-Clause: `SuiteSparse-config-v7.12.2.txt` |
| GCC runtime libraries, including libgfortran and, where bundled, libgcc and libstdc++ | GPL-3.0-or-later with the GCC Runtime Library Exception: `GCC-GPL-3.0.txt`, `GCC-runtime-exception.txt` |
| libquadmath | LGPL-2.1-or-later: `GCC-quadmath-LGPL-2.1.txt` |
| MinGW-w64 winpthreads, when bundled on Windows | MIT and BSD-3-Clause: `MinGW-winpthreads-v14.0.0.txt` |
| zlib, when bundled on Windows | zlib license: `zlib-v1.4.txt` |

This list includes notices that may apply only to some platforms. Operating
system libraries used but not distributed with the package are not included
in the inventory. Check the actual binary dependencies and vendor package
licenses for each release; toolchain packages and their licenses may change.
In particular, audit the exact libquadmath sources for additional third-party
copyright and license notices.

The COIN-OR source is available under EPL-2.0 from
<https://github.com/coin-or/Cbc>, <https://github.com/coin-or/Cgl>,
<https://github.com/coin-or/Clp>, <https://github.com/coin-or/Osi>, and
<https://github.com/coin-or/CoinUtils>. OpenBLAS and SuiteSparse sources are
available from <https://github.com/OpenMathLib/OpenBLAS> and
<https://github.com/DrTimothyAldenDavis/SuiteSparse>. GCC runtime sources
are available from <https://gcc.gnu.org/git.html>; the MinGW-w64 and zlib
sources are at <https://github.com/mingw-w64/mingw-w64> and
<https://github.com/madler/zlib>.

Before distributing a release, retain the exact corresponding source,
build instructions, any changes and the toolchain-vendor source packages
needed for the shipped runtime libraries. In particular, review the LGPL
requirements for libquadmath and preserve recipients' ability to replace
the shared library. These notices do not by themselves establish compliance.
Each newly built variant records source commits cloned during that build in
`share/doc/cbcbox/sources.json`. Reused prebuilt dependencies may be absent.
The file does not record the compiler vendor's exact binary and source
packages; retain those separately.
