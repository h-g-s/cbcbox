#!/usr/bin/env bash
# shellcheck disable=SC2016
set -euo pipefail

arch="@ARCH@"
scope=""
prefix=""
assume_yes=0
path_choice="ask"

usage() {
    cat <<'EOF'
Usage: ./cbcbox-setup-linux-ARCH.run [--user|--system] [--yes]
       [--update-path|--no-path] [--prefix ABSOLUTE_PATH]

Install for the current user or system-wide. Existing installations are not
overwritten. --yes accepts non-destructive prompts but does not edit shell
configuration; use --update-path to explicitly allow that change.
EOF
}

fail() { printf 'Error: %s\n' "$*" >&2; exit 1; }

while (($#)); do
    case "$1" in
        --user|--system)
            [[ -z "$scope" ]] || fail "Choose only one installation scope"
            scope="${1#--}"
            ;;
        --yes) assume_yes=1 ;;
        --update-path)
            [[ "$path_choice" == ask ]] || fail "Choose only one PATH option"
            path_choice=yes
            ;;
        --no-path)
            [[ "$path_choice" == ask ]] || fail "Choose only one PATH option"
            path_choice=no
            ;;
        --prefix)
            (($# >= 2)) || fail "--prefix requires a directory"
            prefix="$2"
            shift
            ;;
        --help|-h) usage; exit 0 ;;
        *) fail "Unknown option: $1" ;;
    esac
    shift
done

[[ "$(uname -s)" == Linux ]] || fail "This installer requires Linux"
[[ "${HOME:-}" == /* ]] || fail "HOME must be an absolute path"
machine="$(uname -m)"
[[ "$machine" == "$arch" || ( "$arch" == aarch64 && "$machine" == arm64 ) ]] ||
    fail "This installer is for $arch, not $machine"

if [[ -z "$scope" ]]; then
    ((assume_yes == 0)) || fail "Select --user or --system"
    printf 'Install for [u]ser or [s]ystem? [u] '
    read -r answer || fail "No installation scope selected"
    case "$answer" in
        ""|u|U|user) scope=user ;;
        s|S|system) scope=system ;;
        *) fail "Invalid installation scope" ;;
    esac
fi

custom_prefix=0
if [[ -n "$prefix" ]]; then
    custom_prefix=1
elif [[ "$scope" == user ]]; then
    [[ "${HOME:-}" == /* ]] || fail "HOME must be an absolute path"
    prefix="$HOME/.local"
else
    prefix=/usr/local
fi
prefix="${prefix%/}"
[[ "$prefix" == /* && "$prefix" != *$'\n'* && "$prefix" != *$'\r'* ]] ||
    fail "The prefix must be an absolute path without newlines"
case "/$prefix/" in */../*|*/./*) fail "The prefix cannot contain . or .. components" ;; esac
if ((custom_prefix)) && [[ "$path_choice" == yes ]]; then
    fail "Add a custom prefix to PATH manually"
fi

use_sudo=0
if [[ "$scope" == system && "$(id -u)" != 0 ]]; then
    command -v sudo >/dev/null || fail "System installation requires root or sudo"
    if ((assume_yes)); then
        sudo -n -v || fail "System installation requires non-interactive sudo authorization"
    else
        printf 'System installation requires administrator privileges via sudo.\n'
        sudo -v || fail "Could not obtain administrator privileges"
    fi
    use_sudo=1
fi
privileged() {
    if ((use_sudo)); then sudo -- "$@"; else "$@"; fi
}

target="$prefix/lib/cbcbox"
bindir="$prefix/bin"
applications="$prefix/share/applications"
names=(cbcbox-cbc cbcbox-cbc-generic)
[[ "$arch" != x86_64 ]] || names+=(cbcbox-cbc-haswell)
destinations=("$target" "$applications/cbcbox.desktop" "$applications/cbcbox-reference.desktop")
for name in "${names[@]}"; do destinations+=("$bindir/$name"); done
for path in "${destinations[@]}"; do
    if privileged test -e "$path" || privileged test -L "$path"; then
        fail "Refusing to overwrite existing path: $path"
    fi
done

work="$(mktemp -d "${TMPDIR:-/tmp}/cbcbox-installer.XXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT
line="$(awk '/^# __CBCBOX_PAYLOAD_BELOW__$/ {print NR + 1; exit}' "$0")"
[[ "$line" =~ ^[0-9]+$ ]] || fail "Installer payload not found"
tail -n +"$line" "$0" | tar -xz -C "$work"
bundle="$work/cbcbox-linux-$arch"
[[ -x "$bundle/generic/bin/cbc" && -f "$bundle/licenses/NOTICE.md" &&
   -f "$bundle/generic/share/doc/cbcbox/cbc-parameters.pdf" ]] ||
    fail "Installer payload is incomplete"
if [[ "$arch" == x86_64 ]]; then
    [[ -x "$bundle/haswell/bin/cbc" ]] || fail "Haswell payload is missing"
fi

desktop_escape() {
    printf '%s' "$1" | sed 's/\\/\\\\\\\\/g; s/"/\\"/g; s/\$/\\$/g; s/`/\\`/g; s/%/%%/g'
}
solver="$(desktop_escape "$bindir/cbcbox-cbc")"
reference="$(desktop_escape "$target/generic/share/doc/cbcbox/cbc-parameters.pdf")"
cat > "$work/cbcbox.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=CBC Solver
Comment=Interactive CBC optimization solver
Exec="$solver"
Icon=utilities-terminal
Terminal=true
Categories=Science;Math;
EOF
cat > "$work/cbcbox-reference.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=CBC Parameter Reference
Comment=CBC solver parameter documentation
Exec=xdg-open "$reference"
TryExec=xdg-open
Icon=application-pdf
Terminal=false
Categories=Science;Math;Documentation;
EOF

printf 'Installing CBC Box to %s\n' "$target"
privileged mkdir -p -- "$prefix/lib" "$bindir" "$applications"
privileged mkdir -- "$target" || fail "Could not create $target"
trap 'printf "Installation failed; inspect the incomplete installation at %s\n" "$target" >&2' ERR
if ! privileged cp -a --no-preserve=ownership -- "$bundle/." "$target/"; then
    fail "Copy failed; inspect the incomplete installation at $target"
fi
privileged ln -s -- ../lib/cbcbox/generic/bin/cbc "$bindir/cbcbox-cbc-generic"
privileged ln -s -- cbcbox-cbc-generic "$bindir/cbcbox-cbc"
if [[ "$arch" == x86_64 ]]; then
    privileged ln -s -- ../lib/cbcbox/haswell/bin/cbc "$bindir/cbcbox-cbc-haswell"
fi
privileged install -m 644 -- "$work/cbcbox.desktop" "$applications/cbcbox.desktop"
privileged install -m 644 -- "$work/cbcbox-reference.desktop" "$applications/cbcbox-reference.desktop"
trap - ERR

configs=()
for file in "$HOME/.profile" "$HOME/.bash_profile" "$HOME/.bashrc" \
            "$HOME/.zprofile" "$HOME/.zshrc" "$HOME/.config/fish/config.fish"; do
    [[ ! -f "$file" ]] || configs+=("$file")
done
if ((custom_prefix)); then
    printf 'Add %s to PATH manually if needed.\n' "$bindir"
elif ((${#configs[@]})); then
    if [[ "$path_choice" == ask && "$assume_yes" == 0 ]]; then
        printf 'Detected shell configurations:\n'
        printf '  %s\n' "${configs[@]}"
        printf 'Add %s to PATH in these files? [y/N] ' "$bindir"
        read -r answer || answer=""
        case "$answer" in y|Y|yes|YES) path_choice=yes ;; *) path_choice=no ;; esac
    fi
    if [[ "$path_choice" == yes ]]; then
        for file in "${configs[@]}"; do
            [[ -r "$file" && -w "$file" ]] ||
                fail "Installed, but cannot update shell configuration: $file"
        done
        if [[ "$scope" == user ]]; then
            shell_dir='$HOME/.local/bin'
        else
            shell_dir=/usr/local/bin
        fi
        for file in "${configs[@]}"; do
            if grep -Fqx "# >>> cbcbox $scope PATH >>>" "$file"; then
                printf 'Already configured: %s\n' "$file"
                continue
            fi
            if [[ "$file" == */fish/config.fish ]]; then
                printf '\n# >>> cbcbox %s PATH >>>\nif not contains -- "%s" $PATH\n    set -gx PATH "%s" $PATH\nend\n# <<< cbcbox %s PATH <<<\n' \
                    "$scope" "$shell_dir" "$shell_dir" "$scope" >> "$file"
            else
                printf '\n# >>> cbcbox %s PATH >>>\ncase ":$PATH:" in *:"%s":*) ;; *) export PATH="%s:$PATH" ;; esac\n# <<< cbcbox %s PATH <<<\n' \
                    "$scope" "$shell_dir" "$shell_dir" "$scope" >> "$file"
            fi
            printf 'Updated %s\n' "$file"
        done
    else
        printf 'Shell configurations were not changed. Add %s to PATH if needed.\n' "$bindir"
    fi
else
    printf 'No shell configurations found. Add %s to PATH if needed.\n' "$bindir"
fi
printf 'Installed. Run %s/cbcbox-cbc or use the application menu.\n' "$bindir"
exit 0
# __CBCBOX_PAYLOAD_BELOW__
