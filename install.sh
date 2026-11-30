#!/usr/bin/env bash

INSTALLATION_MARKER=.bnf-workbench-install
MARKER_CONTENT='bnf-workbench installer'
OPERATION=Installation
# HOME and PATH expand when the user's shell reads the startup file.
# shellcheck disable=SC2016
PATH_SETUP_LINE='case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) export PATH="$HOME/.local/bin:$PATH" ;; esac'

installation=
current=
created_links=()
modified_profiles=()
profile_files=()
link_paths=()
link_targets=()
replaced_links=()
replaced_targets=()
EDITOR_RUNTIME_FILES=(
    plugin/bnf_workbench.lua
    lua/bnf_workbench.lua
    ftplugin/bnf_workbench.lua
    parser/bnf_workbench.so
    queries/bnf_workbench
)

fail() {
    printf '%s failed: %s\n' "$OPERATION" "$*" >&2
    exit 1
}

locate_installation() {
    user_home=${HOME:?HOME must be set}
    [[ "$user_home" == /* && "$user_home" != *:* && "$user_home" != *$'\n'* ]] ||
        fail 'HOME must be an absolute path without colons or line breaks.'
    data_directory=${XDG_DATA_HOME:-$user_home/.local/share}
    [[ "$data_directory" == /* && "$data_directory" != *$'\n'* ]] ||
        fail 'XDG_DATA_HOME must be an absolute path without line breaks.'
    root=$(readlink -m -- "$data_directory/bnf-workbench")
    current=$root/current
    command_path=$user_home/.local/bin/bnf
}

is_owned_installation() {
    local directory=$1 root=$2
    [[ "${directory%/*}" == "$root" && "${directory##*/}" == installation-* &&
       ! -L "$directory" && -f "$directory/$INSTALLATION_MARKER" ]] &&
        cmp -s -- "$directory/$INSTALLATION_MARKER" <(printf '%s\n' "$MARKER_CONTENT")
}

validate_link() {
    local destination=$1 target=$2 previous_target=${3:-} actual_target
    if [[ -L "$destination" ]]; then
        actual_target=$(readlink -- "$destination")
        [[ "$actual_target" == "$target" ||
           ( -n "$previous_target" && "$actual_target" == "$previous_target" ) ]] && return 0
    elif [[ ! -e "$destination" ]]; then
        return 0
    fi
    fail "Refusing to replace an existing file or package: $destination"
}

previous_installation() {
    local pointer=$1 root=${1%/*} previous
    if [[ ! -L "$pointer" ]]; then
        [[ ! -e "$pointer" ]] || fail "Refusing to replace an existing path: $pointer"
        return 0
    fi
    previous=$(readlink -- "$pointer")
    if ! is_owned_installation "$previous" "$root"; then
        fail "Unrecognized installation target: $pointer"
    fi
    printf '%s\n' "$previous"
}

select_profiles() {
    local user_home=$1 login_shell=${SHELL:-/bin/bash} login_profile zsh_directory
    case "${login_shell##*/}" in
        bash)
            login_profile=$user_home/.profile
            if [[ -e "$user_home/.bash_profile" || -L "$user_home/.bash_profile" ]]; then
                login_profile=$user_home/.bash_profile
            elif [[ -e "$user_home/.bash_login" || -L "$user_home/.bash_login" ]]; then
                login_profile=$user_home/.bash_login
            fi
            profile_files=("$user_home/.bashrc" "$login_profile")
            ;;
        zsh)
            zsh_directory=${ZDOTDIR:-$user_home}
            [[ "$zsh_directory" == /* && "$zsh_directory" != *$'\n'* ]] ||
                fail 'ZDOTDIR must be an absolute path without line breaks.'
            profile_files=("$zsh_directory/.zshrc" "$zsh_directory/.zprofile")
            ;;
        *) fail "Automatic PATH setup requires Bash or Zsh (SHELL=$login_shell)." ;;
    esac
    local profile
    for profile in "${profile_files[@]}"; do
        if [[ -e "$profile" || -L "$profile" ]]; then
            [[ -f "$profile" && -r "$profile" && -w "$profile" ]] ||
                fail "Shell startup file must be readable and writable: $profile"
        fi
    done
}

configure_path() {
    local profile backup
    mkdir -p -- "$installation/profile-backups"
    for profile in "${profile_files[@]}"; do
        if [[ -f "$profile" ]] && grep -Fqx -- "$PATH_SETUP_LINE" "$profile"; then
            if grep -Fqx -- '# Added by the BNF Workbench installer.' "$profile"; then
                record_path "$installation/managed-profiles" "$profile"
            fi
            continue
        fi
        backup=$installation/profile-backups/${#modified_profiles[@]}
        if [[ -e "$profile" ]]; then
            cp -p -- "$profile" "$backup"
        fi
        mkdir -p -- "${profile%/*}"
        modified_profiles+=("$profile")
        printf '\n# Added by the BNF Workbench installer.\n%s\n' "$PATH_SETUP_LINE" >> "$profile"
        record_path "$installation/managed-profiles" "$profile"
        printf 'Configured PATH in %s\n' "$profile"
    done
}

record_path() {
    local record=$1 path=$2
    if [[ ! -f "$record" ]] || ! grep -Fzxq -- "$path" "$record"; then
        printf '%s\0' "$path" >> "$record"
    fi
}

set_installation_links() {
    local pointer=$1 command_path=$2 site_directory=$3 relative_path
    link_paths=("$command_path")
    link_targets=("$pointer/venv/bin/bnf")
    for relative_path in "${EDITOR_RUNTIME_FILES[@]}"; do
        link_paths+=("$site_directory/$relative_path")
        link_targets+=("$pointer/editor/$relative_path")
    done
}

prepare_installation_links() {
    local pointer=$1 command_path=$2 site_directory=$3 index previous_target
    set_installation_links "$pointer" "$command_path" "$site_directory"
    for index in "${!link_paths[@]}"; do
        previous_target=
        if (( index == 1 )); then
            previous_target=$pointer/editor/bootstrap.lua
        fi
        validate_link "${link_paths[$index]}" "${link_targets[$index]}" "$previous_target"
    done
}

activate_installation() {
    local candidate=$1 pointer=$2 command_path=$3 site_directory=$4 index destination target
    previous_installation "$pointer" >/dev/null
    prepare_installation_links "$pointer" "$command_path" "$site_directory"
    for index in "${!link_paths[@]}"; do
        destination=${link_paths[$index]}
        target=${link_targets[$index]}
        if [[ ! -L "$destination" ]]; then
            mkdir -p -- "${destination%/*}"
            ln -s -- "$target" "$destination"
            created_links+=("$destination")
        elif [[ "$(readlink -- "$destination")" != "$target" ]]; then
            replaced_links+=("$destination")
            replaced_targets+=("$(readlink -- "$destination")")
            ln -s -- "$target" "$candidate/link-$index"
            mv -Tf -- "$candidate/link-$index" "$destination"
        fi
    done
    ln -s -- "$candidate" "$candidate/activate"
    # -T replaces the pointer instead of moving into its existing directory target.
    mv -Tf -- "$candidate/activate" "$pointer"
}

remove_legacy_package() {
    local pointer=$1 package_path=$2/pack/bnf-workbench/start/bnf-workbench
    if [[ -L "$package_path" && "$(readlink -- "$package_path")" == "$pointer/editor" ]]; then
        rm -- "$package_path"
    fi
}

component_fingerprint() {
    python3 - "$1" "$2" <<'PYTHON'
import hashlib
import os
from pathlib import Path
import platform
import sys

repository = Path(sys.argv[1])
component = sys.argv[2]
digest = hashlib.sha256()
if component == "python":
    base = repository
    entries = ("src/bnf_workbench", "pyproject.toml", "README.md")
    identity = (sys.version, str(Path(sys.executable).resolve()), sys.base_prefix)
else:
    base = repository / "editors/tree-sitter-bnf-workbench"
    entries = ("src", "Makefile")
    if component == "editor":
        entries += ("lua", "plugin", "ftplugin", "queries", "README.md")
    identity = (platform.system(), platform.machine(), os.getenv("CC"), os.getenv("CFLAGS"))
digest.update(repr(identity).encode())
for entry in entries:
    path = base / entry
    paths = sorted(path.rglob("*")) if path.is_dir() else [path]
    for source in paths:
        if source.is_file() and "__pycache__" not in source.parts and source.suffix != ".pyc":
            digest.update(str(source.relative_to(base)).encode() + b"\0")
            digest.update(source.read_bytes())
            digest.update(b"\0")
print(digest.hexdigest())
PYTHON
}

fingerprint_matches() {
    local previous=$1 component=$2 fingerprint=$3
    [[ -n "$previous" && -f "$previous/$component-fingerprint" ]] &&
        cmp -s -- "$previous/$component-fingerprint" <(printf '%s\n' "$fingerprint")
}

owned_component() {
    local previous=$1 component=$2 resolved
    [[ -n "$previous" && -d "$previous/$component" ]] || return 1
    resolved=$(readlink -f -- "$previous/$component")
    [[ "${resolved##*/}" == "$component" ]] &&
        is_owned_installation "${resolved%/*}" "${previous%/*}" || return 1
    printf '%s\n' "$resolved"
}

check_editor() {
    BNF_WORKBENCH_RUNTIME=$1 BNF_WORKBENCH_EXAMPLE=$2 \
    nvim --headless -u NONE -i NONE -n -c \
        "lua local success, failure = pcall(function()
            vim.opt.runtimepath:prepend(vim.env.BNF_WORKBENCH_RUNTIME)
            vim.cmd('runtime plugin/bnf_workbench.lua')
            vim.cmd('filetype plugin on')
            vim.cmd.edit(vim.env.BNF_WORKBENCH_EXAMPLE)
            assert(vim.bo.filetype == 'bnf_workbench', 'BNF filetype was not detected')
            assert(not vim.treesitter.get_parser():parse()[1]:root():has_error(), 'Parser check failed')
            assert(vim.fn.maparg('gd', 'n') ~= '', 'Definition navigation was not registered')
        end)
        if not success then io.stderr:write(tostring(failure)..'\\n'); vim.cmd('cquit 1') end" \
        -c 'qa!'
}

links_are_current() {
    local index
    for index in "${!link_paths[@]}"; do
        [[ -L "${link_paths[$index]}" &&
           "$(readlink -- "${link_paths[$index]}")" == "${link_targets[$index]}" ]] || return 1
    done
}

remove_unused_installations() {
    local root=$1 active=$2 directory python_directory editor_directory
    python_directory=$(readlink -f -- "$active/venv")
    editor_directory=$(readlink -f -- "$active/editor")
    for directory in "$root"/installation-*; do
        if [[ "$directory" != "$active" && "$directory" != "${python_directory%/*}" &&
              "$directory" != "${editor_directory%/*}" &&
              ! -e "$directory/profile-backups" ]] && is_owned_installation "$directory" "$root"; then
            rm -rf -- "$directory" || printf 'Could not remove unused installation: %s\n' "$directory" >&2
        fi
    done
}

cleanup() {
    local status=$? destination index backup has_restore_failure=false
    trap - EXIT HUP INT TERM
    set +e
    if [[ -n "$installation" ]] &&
       { [[ ! -L "$current" ]] || [[ "$(readlink -- "$current")" != "$installation" ]]; }; then
        for destination in "${created_links[@]}"; do
            rm -f -- "$destination" || has_restore_failure=true
        done
        for index in "${!replaced_links[@]}"; do
            if ! ln -s -- "${replaced_targets[$index]}" "$installation/restore-$index" ||
               ! mv -Tf -- "$installation/restore-$index" "${replaced_links[$index]}"; then
                has_restore_failure=true
            fi
        done
        for index in "${!modified_profiles[@]}"; do
            backup=$installation/profile-backups/$index
            if [[ -f "$backup" ]]; then
                cp -p -- "$backup" "${modified_profiles[$index]}" || has_restore_failure=true
            else
                rm -f -- "${modified_profiles[$index]}" || has_restore_failure=true
            fi
        done
        if [[ "$has_restore_failure" == false ]]; then
            rm -rf -- "$installation" || printf 'Could not remove %s\n' "$installation" >&2
        else
            printf 'Rollback needs attention. Backups retained in %s\n' "$installation" >&2
        fi
    fi
    if (( status != 0 )); then
        printf 'Installation stopped with exit status %s.\n' "$status" >&2
    fi
    exit "$status"
}

main() {
    set -euo pipefail
    if [[ $# == 1 && ( "$1" == --help || "$1" == -h ) ]]; then
        printf '%s\n' 'Usage: ./install.sh' \
            'Install or update BNF Workbench from this checkout for the current user.' \
            'Reuse unchanged Python and Neovim components and repair missing links.' \
            'Add ~/.local/bin to PATH in Bash or Zsh startup files.'
        return 0
    fi
    [[ $# == 0 ]] || fail 'Unknown arguments. Use ./install.sh --help.'
    (( BASH_VERSINFO[0] > 4 || (BASH_VERSINFO[0] == 4 && BASH_VERSINFO[1] >= 4) )) ||
        fail 'Installation requires Bash 4.4+.'
    local command user_home data_directory repository root
    local command_path site_directory neovim_directory previous entry source_directory
    local python_fingerprint editor_fingerprint parser_fingerprint previous_python previous_editor
    local reuse_python=false reuse_editor=false record has_changes=false
    locate_installation
    for command in python3 nvim readlink mktemp cp rm ln mv cmp grep dirname mkdir find; do
        command -v "$command" >/dev/null || fail "Required command not found: $command"
    done
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' ||
        fail 'Installation requires Python 3.11+.'
    select_profiles "$user_home"
    neovim_directory=$(nvim --headless -u NONE -i NONE -n --cmd \
        "lua if vim.fn.has('nvim-0.11') == 0 then io.stderr:write('Neovim 0.11+ is required\\n'); vim.cmd('cquit 1') else io.write(vim.fn.stdpath('data')) end" \
        -c 'qa!')
    [[ "$neovim_directory" == /* && "$neovim_directory" != *$'\n'* ]] ||
        fail 'Neovim must report an absolute data directory without line breaks.'
    repository=$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")
    site_directory=$neovim_directory/site
    previous=$(previous_installation "$current")
    prepare_installation_links "$current" "$command_path" "$site_directory"
    python_fingerprint=$(component_fingerprint "$repository" python)
    editor_fingerprint=$(component_fingerprint "$repository" editor)
    parser_fingerprint=$(component_fingerprint "$repository" parser)
    previous_python=$(owned_component "$previous" venv) || previous_python=
    previous_editor=$(owned_component "$previous" editor) || previous_editor=
    if fingerprint_matches "$previous" python "$python_fingerprint" &&
       [[ -n "$previous_python" ]] &&
       "$previous_python/bin/python" -m pip check >/dev/null 2>&1 &&
       "$previous_python/bin/bnf" check "$repository/examples/arithmetic.bnf" >/dev/null 2>&1; then
        reuse_python=true
    fi
    if fingerprint_matches "$previous" editor "$editor_fingerprint" &&
       [[ -n "$previous_editor" ]] &&
       check_editor "$previous_editor" "$repository/examples/arithmetic.bnf" >/dev/null 2>&1; then
        reuse_editor=true
    fi
    trap cleanup EXIT
    trap 'exit 129' HUP
    trap 'exit 130' INT
    trap 'exit 143' TERM
    mkdir -p -- "$root"
    installation=$(mktemp -d "$root/installation-XXXXXXXX")
    for record in managed-profiles managed-sites; do
        if [[ -n "$previous" && -f "$previous/$record" ]]; then
            cp -- "$previous/$record" "$installation/$record"
        else
            : > "$installation/$record"
        fi
    done
    record_path "$installation/managed-sites" "$site_directory"
    if [[ "$reuse_editor" == true ]]; then
        printf 'Reusing the unchanged Neovim runtime and parser.\n'
        ln -s -- "$previous_editor" "$installation/editor"
    else
        has_changes=true
        mkdir -- "$installation/editor"
        for entry in src lua plugin ftplugin queries Makefile README.md; do
            cp -R -- "$repository/editors/tree-sitter-bnf-workbench/$entry" "$installation/editor/"
        done
        if fingerprint_matches "$previous" parser "$parser_fingerprint" &&
           [[ -n "$previous_editor" && -f "$previous_editor/parser/bnf_workbench.so" ]] &&
           check_editor "$previous_editor" "$repository/examples/arithmetic.bnf" >/dev/null 2>&1; then
            mkdir -- "$installation/editor/parser"
            cp -- "$previous_editor/parser/bnf_workbench.so" "$installation/editor/parser/"
            printf 'Reusing the unchanged Tree-sitter parser.\n'
        else
            command -v make >/dev/null || fail 'Required command not found: make'
            printf 'Building the Neovim Tree-sitter parser...\n'
            make -C "$installation/editor"
        fi
        check_editor "$installation/editor" "$repository/examples/arithmetic.bnf"
    fi
    if [[ "$reuse_python" == true ]]; then
        printf 'Reusing the unchanged Python environment.\n'
        ln -s -- "$previous_python" "$installation/venv"
    else
        has_changes=true
        printf 'Creating the isolated Python environment...\n'
        python3 -m venv "$installation/venv"
        source_directory=$installation/source
        mkdir -p -- "$source_directory/src"
        cp -R -- "$repository/src/bnf_workbench" "$source_directory/src/"
        find "$source_directory/src" -type d -name __pycache__ -prune -exec rm -rf -- {} +
        cp -- "$repository/pyproject.toml" "$repository/README.md" "$source_directory/"
        printf 'Installing BNF Workbench and its dependencies...\n'
        "$installation/venv/bin/python" -m pip --disable-pip-version-check install "$source_directory"
        rm -rf -- "$source_directory"
        "$installation/venv/bin/python" -m pip check
        "$installation/venv/bin/bnf" check "$repository/examples/arithmetic.bnf"
    fi
    printf '%s\n' "$python_fingerprint" > "$installation/python-fingerprint"
    printf '%s\n' "$editor_fingerprint" > "$installation/editor-fingerprint"
    printf '%s\n' "$parser_fingerprint" > "$installation/parser-fingerprint"
    cp -- "$repository/install.sh" "$repository/uninstall.sh" "$installation/"
    printf '%s\n' "$MARKER_CONTENT" > "$installation/$INSTALLATION_MARKER"
    configure_path
    if [[ "$has_changes" == false && ${#modified_profiles[@]} == 0 ]] &&
       links_are_current &&
       cmp -s -- "$installation/managed-profiles" "$previous/managed-profiles" &&
       cmp -s -- "$installation/managed-sites" "$previous/managed-sites" &&
       cmp -s -- "$installation/install.sh" "$previous/install.sh" &&
       cmp -s -- "$installation/uninstall.sh" "$previous/uninstall.sh"; then
        rm -rf -- "$installation"
        installation=
        printf 'BNF Workbench is already up to date.\n'
        return 0
    fi
    activate_installation "$installation" "$current" "$command_path" "$site_directory"
    remove_legacy_package "$current" "$site_directory"
    rm -rf -- "$installation/profile-backups"
    remove_unused_installations "$root" "$installation"
    printf 'Installed bnf: %s\nInstalled Neovim runtime files: %s\n' "$command_path" "$site_directory"
    printf '%s\n' 'PATH is configured for new terminals. For this terminal, run:' \
        "  export PATH=\"\$HOME/.local/bin:\$PATH\"" \
        'Run bnf --help. Restart Neovim and open a .bnf file.'
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
