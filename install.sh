#!/usr/bin/env bash

INSTALLATION_MARKER=.bnf-workbench-install
MARKER_CONTENT='bnf-workbench installer'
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
    printf 'Installation failed: %s\n' "$*" >&2
    exit 1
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
    if [[ "${previous%/*}" != "$root" || "${previous##*/}" != installation-* ||
          -L "$previous" || ! -f "$previous/$INSTALLATION_MARKER" ]] ||
       ! cmp -s -- "$previous/$INSTALLATION_MARKER" <(printf '%s\n' "$MARKER_CONTENT"); then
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
            [[ "$zsh_directory" == /* ]] || fail 'ZDOTDIR must be an absolute path.'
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
            continue
        fi
        backup=$installation/profile-backups/${#modified_profiles[@]}
        if [[ -e "$profile" ]]; then
            cp -p -- "$profile" "$backup"
        fi
        mkdir -p -- "${profile%/*}"
        modified_profiles+=("$profile")
        printf '\n# Added by the BNF Workbench installer.\n%s\n' "$PATH_SETUP_LINE" >> "$profile"
        printf 'Configured PATH in %s\n' "$profile"
    done
}

prepare_installation_links() {
    local pointer=$1 command_path=$2 site_directory=$3 relative_path index previous_target
    link_paths=("$command_path")
    link_targets=("$pointer/venv/bin/bnf")
    for relative_path in "${EDITOR_RUNTIME_FILES[@]}"; do
        link_paths+=("$site_directory/$relative_path")
        link_targets+=("$pointer/editor/$relative_path")
    done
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
            'Install BNF Workbench and its Neovim package for the current user.' \
            'Add ~/.local/bin to PATH in Bash or Zsh startup files.'
        return 0
    fi
    [[ $# == 0 ]] || fail 'Unknown arguments. Use ./install.sh --help.'
    (( BASH_VERSINFO[0] > 4 || (BASH_VERSINFO[0] == 4 && BASH_VERSINFO[1] >= 4) )) ||
        fail 'Installation requires Bash 4.4+.'
    local command user_home=${HOME:?HOME must be set} data_directory repository root
    local command_path site_directory neovim_directory previous entry source_directory
    for command in python3 make nvim readlink mktemp cp rm ln mv cmp grep dirname mkdir find; do
        command -v "$command" >/dev/null || fail "Required command not found: $command"
    done
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' ||
        fail 'Installation requires Python 3.11+.'
    [[ "$user_home" == /* && "$user_home" != *:* && "$user_home" != *$'\n'* ]] ||
        fail 'HOME must be an absolute path without colons or line breaks.'
    data_directory=${XDG_DATA_HOME:-$user_home/.local/share}
    [[ "$data_directory" == /* && "$data_directory" != *$'\n'* ]] ||
        fail 'XDG_DATA_HOME must be an absolute path without line breaks.'
    data_directory=${data_directory%/}
    select_profiles "$user_home"
    neovim_directory=$(nvim --headless -u NONE -i NONE -n --cmd \
        "lua if vim.fn.has('nvim-0.11') == 0 then io.stderr:write('Neovim 0.11+ is required\\n'); vim.cmd('cquit 1') else io.write(vim.fn.stdpath('data')) end" \
        -c 'qa!')
    [[ "$neovim_directory" == /* && "$neovim_directory" != *$'\n'* ]] ||
        fail 'Neovim must report an absolute data directory without line breaks.'
    repository=$(dirname -- "$(readlink -f -- "${BASH_SOURCE[0]}")")
    root=$data_directory/bnf-workbench
    current=$root/current
    command_path=$user_home/.local/bin/bnf
    site_directory=$neovim_directory/site
    previous=$(previous_installation "$current")
    prepare_installation_links "$current" "$command_path" "$site_directory"
    trap cleanup EXIT
    trap 'exit 129' HUP
    trap 'exit 130' INT
    trap 'exit 143' TERM
    mkdir -p -- "$root"
    installation=$(mktemp -d "$root/installation-XXXXXXXX")
    mkdir -- "$installation/editor"
    for entry in src lua plugin ftplugin queries Makefile README.md; do
        cp -R -- "$repository/editors/tree-sitter-bnf-workbench/$entry" "$installation/editor/"
    done
    printf 'Building and checking the Neovim Tree-sitter parser...\n'
    make -C "$installation/editor"
    BNF_WORKBENCH_RUNTIME=$installation/editor \
    BNF_WORKBENCH_EXAMPLE=$repository/examples/arithmetic.bnf \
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
    "$installation/venv/bin/bnf" check "$repository/examples/arithmetic.bnf"
    printf '%s\n' "$MARKER_CONTENT" > "$installation/$INSTALLATION_MARKER"
    configure_path
    activate_installation "$installation" "$current" "$command_path" "$site_directory"
    remove_legacy_package "$current" "$site_directory"
    rm -rf -- "$installation/profile-backups"
    if [[ -n "$previous" ]]; then
        rm -rf -- "$previous" || printf 'Could not remove previous installation: %s\n' "$previous" >&2
    fi
    printf 'Installed bnf: %s\nInstalled Neovim runtime files: %s\n' "$command_path" "$site_directory"
    printf '%s\n' 'PATH is configured for new terminals. For this terminal, run:' \
        "  export PATH=\"\$HOME/.local/bin:\$PATH\"" \
        'Run bnf --help. Restart Neovim and open a .bnf file.'
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
