#!/usr/bin/env bash
# shellcheck disable=SC2016
set -Eeuo pipefail

arch="@ARCH@"
scope=""
prefix=""
assume_yes=0
path_choice="ask"
action=install

usage() {
    cat <<'EOF'
Usage: ./cbcbox-setup-linux-ARCH.run [--upgrade|--uninstall] [--user|--system] [--yes]
       [--update-path|--no-path] [--prefix ABSOLUTE_PATH]

Install, upgrade or uninstall for the current user or system-wide. Upgrades
and removal replace or remove shipped files, including locally modified ones;
unrelated files are preserved. --yes confirms the selected operation but does
not edit shell configuration; use --update-path to explicitly allow that change.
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
        --upgrade|--uninstall)
            [[ "$action" == install ]] || fail "Choose only one operation"
            action="${1#--}"
            ;;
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
names+=(cbcbox-uninstall)
destinations=("$target" "$applications/cbcbox.desktop" "$applications/cbcbox-reference.desktop")
for name in "${names[@]}"; do destinations+=("$bindir/$name"); done
manifest="$target/.cbcbox-manifest"
safe_file() {
    local rel="$1" parent
    [[ -n "$rel" && "$rel" != /* && "$rel" != *$'\r'* && "$rel" != *$'\n'* ]] ||
        fail "Invalid installation manifest entry"
    case "/$rel/" in */../*|*/./*|*//* ) fail "Unsafe installation manifest entry: $rel" ;; esac
    case "$rel" in .cbcbox-manifest|.cbcbox-uninstaller) fail "Reserved manifest entry: $rel" ;; esac
    parent="${rel%/*}"
    while [[ "$parent" != "$rel" && "$parent" != . ]]; do
        [[ ! -L "$target/$parent" ]] || fail "Refusing to follow a replaced directory: $target/$parent"
        rel="$parent"
        parent="${rel%/*}"
    done
}
if [[ "$action" == install ]]; then
    for path in "${destinations[@]}"; do
        if privileged test -e "$path" || privileged test -L "$path"; then
            fail "Refusing to overwrite existing path: $path"
        fi
    done
else
    [[ ! -L "$target" && -f "$manifest" && ! -L "$manifest" ]] ||
        fail "No managed installation found at $target (older installers require manual removal)"
    while IFS= read -r rel || [[ -n "$rel" ]]; do
        safe_file "$rel"
        [[ ! -d "$target/$rel" || -L "$target/$rel" ]] ||
            fail "A managed file was replaced by a directory: $target/$rel"
    done < "$manifest"
    if ((assume_yes == 0)); then
        printf '%s managed files at %s? Modified shipped files may be replaced or removed; other files are preserved. [y/N] ' \
            "$action" "$target"
        read -r answer || answer=""
        case "$answer" in y|Y|yes|YES) ;; *) fail "Operation cancelled" ;; esac
    fi
fi

work="$(mktemp -d "${TMPDIR:-/tmp}/cbcbox-installer.XXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT

if [[ "$action" == uninstall ]]; then
    for path in "$bindir/cbcbox-uninstall" "$applications/cbcbox.desktop" \
                "$applications/cbcbox-reference.desktop"; do
        [[ ! -L "$path" && ! -d "$path" ]] ||
            fail "Managed entry was replaced by a symlink or directory: $path"
    done
    while IFS= read -r rel || [[ -n "$rel" ]]; do
        privileged rm -f -- "$target/$rel"
        parent="${rel%/*}"
        while [[ "$parent" != "$rel" && "$parent" != . ]]; do
            if [[ -d "$target/$parent" && ! -L "$target/$parent" ]]; then
                privileged rmdir --ignore-fail-on-non-empty -- "$target/$parent"
            fi
            rel="$parent"
            parent="${rel%/*}"
        done
    done < "$manifest"
    for name in "${names[@]}"; do
        case "$name" in
            cbcbox-cbc) expected=cbcbox-cbc-generic ;;
            cbcbox-cbc-generic) expected=../lib/cbcbox/generic/bin/cbc ;;
            cbcbox-cbc-haswell) expected=../lib/cbcbox/haswell/bin/cbc ;;
            cbcbox-uninstall)
                privileged rm -f -- "$bindir/$name"
                continue
                ;;
        esac
        if [[ -L "$bindir/$name" && "$(readlink "$bindir/$name")" == "$expected" ]]; then
            privileged rm -f -- "$bindir/$name"
        elif [[ -e "$bindir/$name" || -L "$bindir/$name" ]]; then
            printf 'Preserving changed command: %s\n' "$bindir/$name" >&2
        fi
    done
    for path in "$applications/cbcbox.desktop" "$applications/cbcbox-reference.desktop"; do
        privileged rm -f -- "$path"
    done
    privileged rm -f -- "$manifest" "$target/.cbcbox-uninstaller"
    privileged rmdir --ignore-fail-on-non-empty -- "$target"
    printf 'Uninstalled. Shell PATH entries were left unchanged; remove the cbcbox markers manually if desired.\n'
    exit 0
fi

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
(cd "$bundle" && find . -type f -printf '%P\n' | LC_ALL=C sort) > "$work/new-manifest"
while IFS= read -r rel || [[ -n "$rel" ]]; do
    safe_file "$rel"
    if [[ "$action" == upgrade ]] && ! grep -Fxq -- "$rel" "$manifest" &&
       { [[ -e "$target/$rel" ]] || [[ -L "$target/$rel" ]]; }; then
        fail "New payload would overwrite an unrelated file: $target/$rel"
    fi
done < "$work/new-manifest"
awk '/^# __CBCBOX_PAYLOAD_BELOW__$/ {exit} {print}' "$0" > "$work/uninstaller"
printf '#!/usr/bin/env bash\nexec %q --uninstall --%s --prefix %q "$@"\n' \
    "$target/.cbcbox-uninstaller" "$scope" "$prefix" > "$work/uninstall-command"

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

printf '%s CBC Box at %s\n' "$action" "$target"
if [[ "$action" == upgrade ]]; then
    cp -- "$manifest" "$work/old-manifest"
    : > "$work/backup-list"
    while IFS= read -r rel || [[ -n "$rel" ]]; do
        if [[ -e "$target/$rel" || -L "$target/$rel" ]]; then
            printf '%s\0' "$rel" >> "$work/backup-list"
        fi
    done < "$work/old-manifest"
    printf '%s\0' .cbcbox-manifest .cbcbox-uninstaller >> "$work/backup-list"
    privileged tar -C "$target" --null --no-recursion -T "$work/backup-list" -cf "$work/backup.tar"
    # shellcheck disable=SC2317,SC2329
    rollback() {
        trap - ERR
        set +e
        local rollback_failed=0
        while IFS= read -r rel || [[ -n "$rel" ]]; do
            if ! grep -Fxq -- "$rel" "$work/old-manifest"; then
                privileged rm -f -- "$target/$rel" || rollback_failed=1
            fi
        done < "$work/new-manifest"
        privileged tar -C "$target" --unlink-first -xf "$work/backup.tar" || rollback_failed=1
        if ((rollback_failed)); then
            trap - EXIT
            printf 'Rollback failed; backup retained at %s\n' "$work/backup.tar" >&2
        else
            printf 'Upgrade failed; original managed files restored.\n' >&2
        fi
        exit 1
    }
    trap rollback ERR
    while IFS= read -r rel || [[ -n "$rel" ]]; do
        if ! grep -Fxq -- "$rel" "$work/new-manifest"; then
            privileged rm -f -- "$target/$rel"
        fi
    done < "$work/old-manifest"
else
    privileged mkdir -p -- "$prefix/lib" "$bindir" "$applications"
    privileged mkdir -- "$target" || fail "Could not create $target"
    trap 'printf "Installation failed; inspect the incomplete installation at %s\n" "$target" >&2' ERR
fi
privileged cp -a --remove-destination --no-preserve=ownership -- "$bundle/." "$target/"
privileged install -m 755 -- "$work/uninstaller" "$target/.cbcbox-uninstaller"
privileged install -m 644 -- "$work/new-manifest" "$manifest"
if [[ "$action" == install ]]; then
    privileged ln -s -- ../lib/cbcbox/generic/bin/cbc "$bindir/cbcbox-cbc-generic"
    privileged ln -s -- cbcbox-cbc-generic "$bindir/cbcbox-cbc"
    if [[ "$arch" == x86_64 ]]; then
        privileged ln -s -- ../lib/cbcbox/haswell/bin/cbc "$bindir/cbcbox-cbc-haswell"
    fi
    privileged install -m 755 -- "$work/uninstall-command" "$bindir/cbcbox-uninstall"
    privileged install -m 644 -- "$work/cbcbox.desktop" "$applications/cbcbox.desktop"
    privileged install -m 644 -- "$work/cbcbox-reference.desktop" "$applications/cbcbox-reference.desktop"
fi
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
