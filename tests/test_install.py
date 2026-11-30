from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

INSTALLER = Path(__file__).resolve().parents[1] / "install.sh"
INSTALLATION_MARKER = ".bnf-workbench-install"
MARKER_CONTENT = "bnf-workbench installer\n"
EDITOR_RUNTIME_FILES = (
    "plugin/bnf_workbench.lua",
    "lua/bnf_workbench.lua",
    "ftplugin/bnf_workbench.lua",
    "parser/bnf_workbench.so",
    "queries/bnf_workbench/highlights.scm",
)
PATH_SETUP_LINE = (
    'case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) export PATH="$HOME/.local/bin:$PATH" ;; esac'
)


def run_installer_functions(
    commands: str, *paths: Path, environment: Mapping[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "bash",
            "-c",
            'set -euo pipefail\nsource "$1"\nshift\n' + commands,
            "installer-check",
            str(INSTALLER),
            *(str(path) for path in paths),
        ],
        env=os.environ | (environment or {}),
        capture_output=True,
        text=True,
        check=False,
    )


def prepared_installation(root: Path, name: str) -> Path:
    """Create a release fixture for activation and rollback filesystem checks."""
    installation = root / f"installation-{name}"
    (installation / "venv/bin").mkdir(parents=True)
    (installation / "venv/bin/bnf").write_text(name, encoding="utf-8")
    for relative_path in EDITOR_RUNTIME_FILES:
        destination = installation / "editor" / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(name, encoding="utf-8")
    (installation / INSTALLATION_MARKER).write_text(MARKER_CONTENT, encoding="utf-8")
    return installation


def test_activation_installs_and_updates_all_destinations(tmp_path: Path) -> None:
    root = tmp_path / "data with spaces/bnf-workbench"
    current = root / "current"
    command = tmp_path / "bin/bnf"
    site = tmp_path / "nvim/site"
    first = prepared_installation(root, "first")
    second = prepared_installation(root, "second")
    result = run_installer_functions(
        'activate_installation "$1" "$2" "$3" "$4"\nprevious_installation "$2"',
        first,
        current,
        command,
        site,
    )
    assert result.returncode == 0, result.stderr
    assert command.read_text(encoding="utf-8") == "first"
    for relative_path in EDITOR_RUNTIME_FILES:
        assert (site / relative_path).read_text(encoding="utf-8") == "first"
    assert result.stdout.strip() == str(first)

    result = run_installer_functions(
        'activate_installation "$1" "$2" "$3" "$4"',
        second,
        current,
        command,
        site,
    )
    assert result.returncode == 0, result.stderr
    assert command.read_text(encoding="utf-8") == "second"
    for relative_path in EDITOR_RUNTIME_FILES:
        assert (site / relative_path).read_text(encoding="utf-8") == "second"
    assert current.readlink() == second


@pytest.mark.parametrize("kind", ["file", "directory", "symlink", "broken-symlink"])
def test_conflicting_destination_is_preserved(tmp_path: Path, kind: str) -> None:
    destination = tmp_path / "bnf"
    original = tmp_path / "original"
    original.write_text("unrelated command", encoding="utf-8")
    if kind == "file":
        destination.write_text("unrelated command", encoding="utf-8")
    elif kind == "directory":
        destination.mkdir()
    else:
        destination.symlink_to(original if kind == "symlink" else tmp_path / "missing")

    result = run_installer_functions(
        'validate_link "$1" "$2"', destination, tmp_path / "current/venv/bin/bnf"
    )
    assert result.returncode == 1
    assert "Refusing to replace" in result.stderr
    assert original.read_text(encoding="utf-8") == "unrelated command"
    assert destination.exists() or destination.is_symlink()


@pytest.mark.parametrize("has_previous", [False, True])
@pytest.mark.parametrize("has_profile_symlink", [False, True])
def test_failed_activation_rolls_back_links_and_profile_edits(
    tmp_path: Path, has_previous: bool, has_profile_symlink: bool
) -> None:
    root = tmp_path / "data/bnf-workbench"
    current = root / "current"
    command = tmp_path / "bin/bnf"
    site = tmp_path / "nvim/site"
    profile = tmp_path / ".bashrc"
    original_profile = b"# My existing configuration\nexport EDITOR=nvim"
    if has_profile_symlink:
        actual_profile = tmp_path / "dotfiles/bashrc"
        actual_profile.parent.mkdir()
        actual_profile.write_bytes(original_profile)
        profile.symlink_to(actual_profile)
    else:
        profile.write_bytes(original_profile)
    if has_previous:
        previous = prepared_installation(root, "previous")
        result = run_installer_functions(
            'activate_installation "$1" "$2" "$3" "$4"',
            previous,
            current,
            command,
            site,
        )
        assert result.returncode == 0, result.stderr
    candidate = prepared_installation(root, "candidate")
    (candidate / "activate").write_text("block activation", encoding="utf-8")
    result = run_installer_functions(
        'installation=$1; current=$2; profile_files=("$5"); trap cleanup EXIT\n'
        'configure_path\nactivate_installation "$1" "$2" "$3" "$4"',
        candidate,
        current,
        command,
        site,
        profile,
    )
    assert result.returncode != 0
    assert profile.read_bytes() == original_profile
    assert profile.is_symlink() == has_profile_symlink
    assert not candidate.exists()
    if has_previous:
        assert command.read_text(encoding="utf-8") == "previous"
        for relative_path in EDITOR_RUNTIME_FILES:
            assert (site / relative_path).read_text(encoding="utf-8") == "previous"
    else:
        assert not command.is_symlink()
        for relative_path in EDITOR_RUNTIME_FILES:
            assert not (site / relative_path).is_symlink()
        assert not current.exists()


@pytest.mark.parametrize("blocked_directory", ["plugin", "lua", "ftplugin", "parser", "queries"])
def test_failed_editor_link_removes_new_profile_and_created_links(
    tmp_path: Path, blocked_directory: str
) -> None:
    candidate = prepared_installation(tmp_path, "candidate")
    current = tmp_path / "current"
    command = tmp_path / "bin/bnf"
    site = tmp_path / "nvim/site"
    site.mkdir(parents=True)
    blocked_parent = site / blocked_directory
    blocked_parent.write_text("unrelated file", encoding="utf-8")
    profile = tmp_path / ".bashrc"
    result = run_installer_functions(
        'installation=$1; current=$2; profile_files=("$5"); trap cleanup EXIT\n'
        'configure_path\nactivate_installation "$1" "$2" "$3" "$4"',
        candidate,
        current,
        command,
        site,
        profile,
    )
    assert result.returncode != 0
    assert not command.is_symlink()
    for relative_path in EDITOR_RUNTIME_FILES:
        assert not (site / relative_path).is_symlink()
    assert not profile.exists()
    assert blocked_parent.read_text(encoding="utf-8") == "unrelated file"
    assert not current.exists()


def test_interruption_after_commit_preserves_installation_and_path(tmp_path: Path) -> None:
    candidate = prepared_installation(tmp_path, "candidate")
    current = tmp_path / "current"
    command = tmp_path / "bin/bnf"
    site = tmp_path / "nvim/site"
    profile = tmp_path / ".bashrc"
    result = run_installer_functions(
        'installation=$1; current=$2; profile_files=("$5"); trap cleanup EXIT\n'
        "trap 'exit 143' TERM\n"
        'mv() { command mv "$@"; kill -TERM "$$"; }\n'
        'configure_path\nactivate_installation "$1" "$2" "$3" "$4"',
        candidate,
        current,
        command,
        site,
        profile,
    )
    assert result.returncode == 143
    assert command.read_text(encoding="utf-8") == "candidate"
    for relative_path in EDITOR_RUNTIME_FILES:
        assert (site / relative_path).read_text(encoding="utf-8") == "candidate"
    assert PATH_SETUP_LINE in profile.read_text(encoding="utf-8")


@pytest.mark.parametrize("fails_before_commit", [False, True])
def test_migration_replaces_legacy_loader_and_preserves_it_on_failure(
    tmp_path: Path, fails_before_commit: bool
) -> None:
    root = tmp_path / "data/bnf-workbench"
    previous = prepared_installation(root, "previous")
    (previous / "editor/bootstrap.lua").write_text("legacy loader", encoding="utf-8")
    current = root / "current"
    current.symlink_to(previous)
    command = tmp_path / "bin/bnf"
    command.parent.mkdir()
    command.symlink_to(current / "venv/bin/bnf")
    site = tmp_path / "nvim/site"
    legacy_package = site / "pack/bnf-workbench/start/bnf-workbench"
    legacy_package.parent.mkdir(parents=True)
    legacy_package.symlink_to(current / "editor")
    entry = site / "plugin/bnf_workbench.lua"
    entry.parent.mkdir()
    entry.symlink_to(current / "editor/bootstrap.lua")
    candidate = prepared_installation(root, "candidate")
    if fails_before_commit:
        (candidate / "activate").write_text("block activation", encoding="utf-8")
    result = run_installer_functions(
        "installation=$1; current=$2; trap cleanup EXIT\n"
        'activate_installation "$1" "$2" "$3" "$4"\nremove_legacy_package "$2" "$4"',
        candidate,
        current,
        command,
        site,
    )
    if fails_before_commit:
        assert result.returncode != 0
        assert current.readlink() == previous
        assert entry.readlink() == current / "editor/bootstrap.lua"
        assert entry.read_text(encoding="utf-8") == "legacy loader"
        assert legacy_package.is_symlink()
        assert command.read_text(encoding="utf-8") == "previous"
        assert not candidate.exists()
        for relative_path in EDITOR_RUNTIME_FILES[1:]:
            assert not (site / relative_path).is_symlink()
    else:
        assert result.returncode == 0, result.stderr
        assert current.readlink() == candidate
        assert entry.readlink() == current / "editor/plugin/bnf_workbench.lua"
        assert not legacy_package.is_symlink()
        assert command.read_text(encoding="utf-8") == "candidate"
        for relative_path in EDITOR_RUNTIME_FILES:
            assert (site / relative_path).read_text(encoding="utf-8") == "candidate"


@pytest.mark.parametrize("kind", ["file", "directory", "symlink"])
def test_legacy_cleanup_preserves_unrelated_packages(tmp_path: Path, kind: str) -> None:
    site = tmp_path / "nvim/site"
    package = site / "pack/bnf-workbench/start/bnf-workbench"
    package.parent.mkdir(parents=True)
    if kind == "file":
        package.write_text("unrelated file", encoding="utf-8")
    elif kind == "directory":
        package.mkdir()
    else:
        package.symlink_to(tmp_path / "unrelated")
    result = run_installer_functions('remove_legacy_package "$1" "$2"', tmp_path / "current", site)
    assert result.returncode == 0, result.stderr
    assert package.exists() or package.is_symlink()


@pytest.mark.parametrize("problem", ["outside-root", "missing-marker", "invalid-marker", "symlink"])
def test_unowned_current_target_is_rejected(tmp_path: Path, problem: str) -> None:
    previous_root = tmp_path / "elsewhere" if problem == "outside-root" else tmp_path
    previous = prepared_installation(previous_root, "previous")
    current = tmp_path / "current"
    if problem == "missing-marker":
        (previous / INSTALLATION_MARKER).unlink()
    elif problem == "invalid-marker":
        (previous / INSTALLATION_MARKER).write_bytes(b"\xff")
    elif problem == "symlink":
        alias = tmp_path / "installation-alias"
        alias.symlink_to(previous)
        previous = alias
    current.symlink_to(previous)
    result = run_installer_functions('previous_installation "$1"', current)
    assert result.returncode == 1
    assert "Unrecognized installation" in result.stderr
    assert (previous / "venv/bin/bnf").read_text(encoding="utf-8") == "previous"


@pytest.mark.parametrize("login_profile", [".profile", ".bash_login", ".bash_profile"])
def test_bash_path_setup_is_persistent_and_idempotent(tmp_path: Path, login_profile: str) -> None:
    user_home = tmp_path / "home with spaces 'é'"
    user_home.mkdir()
    profile = user_home / login_profile
    profile.write_text("# Existing configuration\n", encoding="utf-8")
    candidate = prepared_installation(tmp_path, "candidate")
    command = user_home / ".local/bin/bnf"
    command.parent.mkdir(parents=True)
    command.symlink_to(sys.executable)
    environment = {"HOME": str(user_home), "SHELL": "/bin/bash"}
    result = run_installer_functions(
        'installation=$2; select_profiles "$1"\nconfigure_path\nconfigure_path',
        user_home,
        candidate,
        environment=environment,
    )
    assert result.returncode == 0, result.stderr
    assert profile.read_text(encoding="utf-8").startswith("# Existing configuration\n")
    for startup in (profile, user_home / ".bashrc"):
        assert startup.read_text(encoding="utf-8").count(PATH_SETUP_LINE) == 1
    if login_profile != ".profile":
        assert not (user_home / ".profile").exists()

    for flags in (["--noprofile", "-ic"], ["--login", "-c"]):
        shell = subprocess.run(
            ["bash", *flags, "command -v bnf"],
            env=os.environ | environment,
            capture_output=True,
            text=True,
            check=False,
        )
        assert shell.returncode == 0, shell.stderr
        assert shell.stdout.strip() == str(command)


def test_path_setup_preserves_profile_symlinks(tmp_path: Path) -> None:
    actual_profile = tmp_path / "dotfiles/bashrc"
    actual_profile.parent.mkdir()
    actual_profile.write_text("# Managed dotfiles\n", encoding="utf-8")
    profile = tmp_path / ".bashrc"
    profile.symlink_to(actual_profile)
    candidate = prepared_installation(tmp_path, "candidate")
    result = run_installer_functions(
        'installation=$1; profile_files=("$2"); configure_path', candidate, profile
    )
    assert result.returncode == 0, result.stderr
    assert profile.is_symlink()
    assert PATH_SETUP_LINE in actual_profile.read_text(encoding="utf-8")


def test_zsh_uses_exported_zdotdir(tmp_path: Path) -> None:
    user_home = tmp_path / "home"
    user_home.mkdir()
    zsh_directory = tmp_path / "zsh config"
    candidate = prepared_installation(tmp_path, "candidate")
    result = run_installer_functions(
        'installation=$2; select_profiles "$1"; configure_path; configure_path',
        user_home,
        candidate,
        environment={"SHELL": "/bin/zsh", "ZDOTDIR": str(zsh_directory)},
    )
    assert result.returncode == 0, result.stderr
    for name in (".zshrc", ".zprofile"):
        assert (zsh_directory / name).read_text(encoding="utf-8").count(PATH_SETUP_LINE) == 1
    assert list(user_home.iterdir()) == []


def test_path_guard_does_not_duplicate_an_existing_path_entry(tmp_path: Path) -> None:
    environment = {"HOME": str(tmp_path), "PATH": str(tmp_path / ".local/bin") + ":/usr/bin:/bin"}
    result = run_installer_functions(
        "before=$PATH\n" + PATH_SETUP_LINE + '\n[[ "$PATH" == "$before" ]]',
        environment=environment,
    )
    assert result.returncode == 0, result.stderr


def test_relative_data_directory_fails_before_installing(tmp_path: Path) -> None:
    result = subprocess.run(
        ["bash", str(INSTALLER)],
        env=os.environ | {"HOME": str(tmp_path), "XDG_DATA_HOME": "relative/path"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "XDG_DATA_HOME must be an absolute path" in result.stderr
    assert list(tmp_path.iterdir()) == []


def test_help_runs_outside_the_checkout(tmp_path: Path) -> None:
    result = subprocess.run(
        ["bash", str(INSTALLER), "--help"],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "PATH" in result.stdout
    assert result.stderr == ""


def test_installer_has_valid_bash_syntax() -> None:
    subprocess.run(["bash", "-n", str(INSTALLER)], check=True)
