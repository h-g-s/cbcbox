#!/usr/bin/env bash
set -euo pipefail

if ! command -v gfortran-15 >/dev/null; then
    HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALL_UPGRADE=1 \
        brew install --force-bottle gcc@15
fi

compiler="$(command -v gfortran-15)"
"$compiler" --version
tool_dir="$RUNNER_TEMP/cbcbox-fortran"
mkdir -p "$tool_dir"
ln -s "$compiler" "$tool_dir/gfortran"
echo "$tool_dir" >> "$GITHUB_PATH"
echo "FC=$compiler" >> "$GITHUB_ENV"
echo "F77=$compiler" >> "$GITHUB_ENV"
