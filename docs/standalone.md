# Standalone CBC packages

These packages run without Python. They include CBC, Clp (where available), and
the native libraries, headers and documentation from the tested cbcbox wheel.

| Target | Archive |
|---|---|
| Linux x86_64 | `cbcbox-linux-x86_64.tar.gz` |
| Linux aarch64 | `cbcbox-linux-aarch64.tar.gz` |
| macOS Intel | `cbcbox-macos-x86_64.tar.gz` |
| macOS Apple Silicon | `cbcbox-macos-arm64.tar.gz` |
| Windows x86_64 | `cbcbox-windows-x86_64.zip` |

For **snapshots**, open the latest successful full run of the
[build workflow](https://github.com/h-g-s/cbcbox/actions/workflows/wheel.yml)
and download the `standalone-*` artifact for your target. Open the artifact
ZIP to get the actual archive. CI artifacts expire. Published, versioned
downloads are kept on [GitHub Releases](https://github.com/h-g-s/cbcbox/releases).
Linux artifacts also contain `.deb` and `.rpm` packages for x86_64 and aarch64.
Development packages use a prerelease version derived from the workflow run;
packages built from a matching version tag use the release version.

## Run and switch builds

Extract the archive. From the extracted directory, run the generic binary or
add its `bin` directory to `PATH`:

```sh
./generic/bin/cbc model.mps -solve -quit
```

On Windows, use `.\generic\bin\cbc.exe model.mps -solve -quit`.

The Linux packages install the same trees under `/usr/lib/cbcbox/` and provide
`cbcbox-cbc` and `cbcbox-cbc-generic` commands. On x86_64, the explicit
`cbcbox-cbc-haswell` command selects the tuned build. The `cbcbox-cbc` command
always uses the portable build; it does not overwrite a system `cbc`.

x86_64 packages also contain `haswell/`. Substitute `haswell` for `generic`
to use the tuned stack **only** on a Haswell-compatible CPU and OS. AVX2
alone is not sufficient for every instruction enabled by `-march=haswell`.
If unsure, use `generic`. ARM64 packages contain only `generic/`.

For native clients, select the matching `include/` and `lib/` directories from
the same variant. On Windows, keep its `bin/` DLLs available to the loader as
well. Do not mix or flatten the two directory trees. `CBCBOX_BUILD` is a
Python wheel setting and does not change the standalone binary you invoke.

## Packaging decisions

Keep both x86_64 stacks installed and prefer **runtime detection** in a future
native CLI launcher: a copied install, VM, or emulated process may not have
the same ISA available as the installation host. Such a launcher should be
compiled for the baseline ISA, verify the tuned build's full feature
requirements and OS vector-state support, and fall back to `generic` when
support is unknown. A generic override is useful for comparisons and
debugging. Until then, the portable packages use explicit paths. Library
consumers should select a complete variant before loading or linking CBC.

Portable archives and Linux packages are the first step toward mipster-style
installers. macOS `.pkg` and Windows NSIS installers are not yet available.
The installer should select the OS and architecture, not lock the install to a
CPU feature set.

Linux release binaries retain the manylinux2014 glibc 2.17 baseline. Newer
manylinux images offer newer compilers, but raising the glibc baseline would
drop compatibility with older systems. Windows builds use MSYS2 UCRT64 and
require Windows 10 / Server 2016 or later. Native consumers must not pass CRT
objects across DLL boundaries between incompatible Windows runtimes.

## Prepare a draft release

Dispatch the full build on an existing `v<version>` tag matching
`pyproject.toml`, with `draft_release=true` and `publish=none`. After the wheel
tests and relocated archive smoke tests pass on all targets, the workflow
attaches the five archives and four Linux packages to a draft release. The
COIN-OR repositories are built from their moving `master` branches, so a
cbcbox tag alone does not pin the dependency commits. Review compatibility,
upstream source revisions, exact toolchain source packages, and third-party
redistribution notices before publishing the draft. See `licenses/NOTICE.md`
in the distribution.
