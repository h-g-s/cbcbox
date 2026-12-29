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
They also contain self-extracting `.run` installers for both architectures.
The Windows artifact also contains an NSIS `.exe` installer.
The macOS artifacts also contain `.pkg` installers for Intel and Apple Silicon.
Development packages use a prerelease version derived from the workflow run;
packages built from a matching version tag use the release version.

Debug solver stacks are packaged as [separate downloads](debug.md), not
included in new wheels or normal installers. Full builds provide one
`debug-<platform>` artifact per target, and new releases attach the matching
archives with checksums.

For a macOS Intel wheel-only check, dispatch the build workflow with
`macos_intel_only=true` and `publish=none`. This skips other platforms and
standalone packaging. Intel compile jobs use the runner's `gfortran-15`, or
the prebuilt Homebrew `gcc@15` bottle if it is absent; packaging does not
reinstall the compiler.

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
The packages also add application-menu entries for the interactive generic
solver and the CBC parameter reference.

On Linux, the self-extracting installer also works without Python or a package
manager. Run `chmod +x cbcbox-setup-linux-*.run` and execute the file to choose
a user or system installation. User installations go under `~/.local`; system
installations go under `/usr/local` and offer `sudo` when needed. Both add
generic and, on x86_64, Haswell commands and application-menu entries. The
installer offers to add its `bin` directory to all detected shell configuration
files together; no library environment variable is needed. It refuses to
overwrite existing files.

To upgrade, run the new installer with `--upgrade` and select the original
scope and, if used, the same `--prefix`. To uninstall, run
`cbcbox-uninstall` from the installed `bin` directory, or run the installer
with `--uninstall` and the original scope and prefix. Both operations ask for
confirmation because shipped files are replaced or removed even if modified;
unrelated files are preserved. Installations made with an older installer
without a managed-file manifest require manual removal. Uninstall leaves
shell PATH blocks in place; remove the marked cbcbox blocks manually if desired.

For unattended installation, select `--user` or `--system` and `--yes`;
`--yes` alone does not change shell configurations. Add `--update-path` to
explicitly opt in, or `--no-path` to leave them untouched. `--prefix` selects
an absolute custom prefix, whose `bin` directory must be added manually.
System-wide unattended installation requires passwordless or cached `sudo`.
Run the installer with `--help` for options.

The macOS `.pkg` offers installation in the current user's home or
system-wide. It installs under `~/usr/local` or `/usr/local` respectively,
with solver and parameter-reference apps in the corresponding `Applications`
folder. It does not modify shell configuration; add the appropriate `bin`
directory to `PATH` manually. The package is unsigned and not notarized, so
macOS may block it or require explicit user approval. Existing installations
are not upgraded automatically.

The Windows installer offers current-user and system-wide installation;
system-wide installation requires administrator privileges. It displays the
bundled component licenses for acceptance and adds Start menu shortcuts for
the generic interactive solver, PDF reference and uninstaller. It does not
modify `PATH`. The installer requests the highest available privileges, so
Windows may display a UAC prompt even for a current-user install. Uninstall an
existing version in the same scope before updating, and choose a new
installation directory; the uninstaller leaves files it did not install.

For unattended installation, explicitly accept the licenses and select a scope:

```bat
cbcbox-setup.exe /S /CurrentUser /ACCEPTLICENSE
cbcbox-setup.exe /S /AllUsers /ACCEPTLICENSE
```

Replace `cbcbox-setup.exe` with the downloaded installer's actual filename.
Use `/D=C:\path\to\cbcbox` as the final argument to select a directory; NSIS
requires this argument to be unquoted, even if the path contains spaces.

## Documentation

The parameter-reference PDF is taken from `doc/cbc-parameters.pdf` in the
same CBC source checkout as the generic build. Upstream's pre-generated PDF
may lag its source changes; it is not regenerated during every wheel build.
To refresh it, run CBC's `doc/generate_docs.sh /path/to/cbc` using the intended
CBC binary and `pdflatex`, commit the updated PDF upstream, then rebuild
cbcbox from that revision. The source revision is recorded in
`generic/share/doc/cbcbox/sources.json` for fresh builds.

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

Portable archives and the Linux, macOS and Windows installers keep both
variants. Installers should
select the OS and architecture, not lock the install to a CPU feature set.

The current macOS Intel wheel and bundled compiler runtimes target macOS 15.
Linux release binaries retain the manylinux2014 glibc 2.17 baseline. Newer
manylinux images offer newer compilers, but raising the glibc baseline would
drop compatibility with older systems. Windows builds use MSYS2 UCRT64 and
require Windows 10 / Server 2016 or later. Native consumers must not pass CRT
objects across DLL boundaries between incompatible Windows runtimes.

## Prepare a draft release

Dispatch the full build on an existing `v<version>` tag matching
`pyproject.toml`, with `draft_release=true` and `publish=none`. After the wheel
tests and relocated archive smoke tests pass on all targets, the workflow
attaches the five archives, Windows, macOS and Linux installers and four Linux packages to a
draft release. The
Dependency revisions are pinned in `source-lock.json`. Review compatibility,
the exact toolchain source packages, and third-party
redistribution notices before publishing the draft. See `licenses/NOTICE.md`
in the distribution.
