#!/usr/bin/env bash

# Installation records contain paths only and are never evaluated as shell code.
source "$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")/install.sh" || exit 1
OPERATION=Uninstallation

remove_managed_link() {
    local destination=$1 target=$2
    if [[ -L "$destination" && "$(readlink -- "$destination")" == "$target" ]]; then
        rm -- "$destination"
        printf 'Removed %s\n' "$destination"
    fi
}

remove_profile_setup() {
    python3 - "$PATH_SETUP_LINE" "$@" <<'PYTHON'
from pathlib import Path
import sys

block = b"\n# Added by the BNF Workbench installer.\n" + sys.argv[1].encode() + b"\n"
updates: list[tuple[Path, bytes]] = []
try:
    for name in dict.fromkeys(sys.argv[2:]):
        profile = Path(name)
        if not profile.exists():
            continue
        original = profile.read_bytes()
        if block in original:
            updates.append((profile, original.replace(block, b"")))
    for profile, content in updates:
        profile.write_bytes(content)
        print(f"Removed installer PATH setup from {profile}")
except OSError as error:
    print(f"Uninstallation failed: {error}", file=sys.stderr)
    sys.exit(1)
PYTHON
}

main() {
    set -euo pipefail
    if [[ $# == 1 && ( "$1" == --help || "$1" == -h ) ]]; then
        printf '%s\n' 'Usage: ./uninstall.sh' \
            "Remove this user's installer-managed BNF Workbench files and PATH setup." \
            'Preserve unrelated files, edited PATH blocks, and plugin-manager installations.'
        return 0
    fi
    [[ $# == 0 ]] || fail 'Unknown arguments. Use ./uninstall.sh --help.'
    (( BASH_VERSINFO[0] > 4 || (BASH_VERSINFO[0] == 4 && BASH_VERSINFO[1] >= 4) )) ||
        fail 'Uninstallation requires Bash 4.4+.'
    local user_home data_directory root current command_path directory site profile index
    local has_legacy=false fallback_site name previous
    local -a installations=() sites=() profiles=()
    locate_installation
    command -v python3 >/dev/null || fail 'Required command not found: python3'
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' ||
        fail 'Uninstallation requires Python 3.11+.'
    previous=$(previous_installation "$current")
    for directory in "$root"/installation-*; do
        if ! is_owned_installation "$directory" "$root"; then
            continue
        fi
        installations+=("$directory")
        if [[ -f "$directory/managed-sites" && -f "$directory/managed-profiles" ]]; then
            while IFS= read -r -d '' site; do
                [[ "$site" == /* ]] || fail "Invalid recorded Neovim directory: $site"
                sites+=("$site")
            done < "$directory/managed-sites"
            while IFS= read -r -d '' profile; do
                [[ "$profile" == /* ]] || fail "Invalid recorded shell startup file: $profile"
                profiles+=("$profile")
            done < "$directory/managed-profiles"
        elif [[ -z "$previous" || "$directory" == "$previous" ]]; then
            has_legacy=true
        fi
    done
    if (( ${#installations[@]} == 0 )); then
        printf 'BNF Workbench is not installed by this installer.\n'
        return 0
    fi
    if [[ "$has_legacy" == true ]]; then
        fallback_site=${data_directory%/}/${NVIM_APPNAME:-nvim}/site
        if command -v nvim >/dev/null && site=$(nvim --headless -u NONE -i NONE -n \
            --cmd "lua io.write(vim.fn.stdpath('data'))" -c 'qa!' 2>/dev/null); then
            fallback_site=$site/site
        fi
        [[ "$fallback_site" == /* && "$fallback_site" != *$'\n'* ]] ||
            fail 'Neovim must report an absolute data directory without line breaks.'
        sites+=("$fallback_site")
        for name in .bashrc .profile .bash_login .bash_profile .zshrc .zprofile; do
            profiles+=("$user_home/$name")
        done
        if [[ -n "${ZDOTDIR:-}" ]]; then
            [[ "$ZDOTDIR" == /* ]] || fail 'ZDOTDIR must be an absolute path.'
            profiles+=("$ZDOTDIR/.zshrc" "$ZDOTDIR/.zprofile")
        fi
    fi
    remove_profile_setup "${profiles[@]}"
    remove_managed_link "$command_path" "$current/venv/bin/bnf"
    for site in "${sites[@]}"; do
        set_installation_links "$current" "$command_path" "$site"
        for index in "${!link_paths[@]}"; do
            remove_managed_link "${link_paths[$index]}" "${link_targets[$index]}"
        done
        remove_managed_link "$site/plugin/bnf_workbench.lua" "$current/editor/bootstrap.lua"
        remove_legacy_package "$current" "$site"
    done
    # Remove the pointer first so an interrupted uninstall can be rerun.
    if [[ -L "$current" ]]; then
        rm -- "$current"
    fi
    for directory in "${installations[@]}"; do
        rm -rf -- "$directory"
    done
    rmdir -- "$root" 2>/dev/null || true
    printf 'Uninstalled BNF Workbench. Restart Neovim and open a new terminal.\n'
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
