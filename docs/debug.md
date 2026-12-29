# Separate debug downloads

New builds keep debug binaries out of the PyPI wheel and normal installers.
The published 2.938 wheels still include their original debug builds.

For CI snapshots, download the `debug-<platform>` artifact from a successful
[full build](https://github.com/h-g-s/cbcbox/actions/workflows/wheel.yml).
Versioned releases from the new packaging pipeline also attach:

| Platform | Debug archive |
|---|---|
| Linux x86_64 | `cbcbox-debug-linux-x86_64.tar.gz` |
| Linux ARM64 | `cbcbox-debug-linux-aarch64.tar.gz` |
| macOS Intel | `cbcbox-debug-macos-x86_64.tar.gz` |
| macOS Apple Silicon | `cbcbox-debug-macos-arm64.tar.gz` |
| Windows x86_64 | `cbcbox-debug-windows-x86_64.zip` |

Extract the archive and keep its directory tree intact. It contains a complete
debug solver stack, native libraries, headers, source-revision metadata and
license notices; Python is not needed. Do not mix its libraries with a release
or another variant. Debug symbols are retained; the current CI debug builds
do not include sanitizer instrumentation.

From inside the extracted directory, run:

```sh
# x86_64 Linux or macOS; requires a Haswell-compatible CPU and OS
./cbc_dist_debug_avx2/bin/cbc model.mps -solve -quit
gdb --args ./cbc_dist_debug_avx2/bin/cbc model.mps -solve -quit

# ARM64 Linux or Apple Silicon
./cbc_dist_debug/bin/cbc model.mps -solve -quit
```

On macOS, use `lldb -- ./cbc_dist_debug/bin/cbc` (or the Intel path above).
On Windows, run `.\cbc_dist_debug_avx2\bin\cbc.exe`; these builds do not use
AddressSanitizer. Where available, `bin/mip-debug-cuts` in the same debug tree
provides additional cut diagnostics.

Linux debug binaries use the manylinux_2_28 baseline: **glibc 2.28 or newer**,
unlike the glibc 2.17 baseline of normal release binaries. macOS Intel requires
macOS 15 or newer; Apple Silicon requires macOS 11 or newer. Windows requires
Windows 10 / Server 2016 or newer.

`CBCBOX_BUILD=debug` does not download or select an external archive. Run the
extracted executable directly. It still works with older wheels or developer
installations that contain an embedded debug tree.
