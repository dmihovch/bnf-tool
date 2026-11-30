from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Mapping
from importlib.metadata import distribution
from pathlib import Path
from zipfile import ZipFile

import pytest

INSTALLER = Path(__file__).resolve().parents[1] / "install.sh"
UNINSTALLER = INSTALLER.with_name("uninstall.sh")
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


@pytest.mark.parametrize("script", [INSTALLER, UNINSTALLER])
def test_help_runs_outside_the_checkout(tmp_path: Path, script: Path) -> None:
    result = subprocess.run(
        ["bash", str(script), "--help"],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert "PATH" in result.stdout
    assert result.stderr == ""


def test_installer_has_valid_bash_syntax() -> None:
    subprocess.run(["bash", "-n", str(INSTALLER), str(UNINSTALLER)], check=True)


def run_uninstaller(environment: Mapping[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(UNINSTALLER)],
        env=os.environ | environment,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("has_profile_symlink", [False, True])
@pytest.mark.parametrize("profile_change", ["unchanged", "appended", "edited", "preexisting"])
def test_uninstall_preserves_user_files_and_profile_changes(
    tmp_path: Path, has_profile_symlink: bool, profile_change: str
) -> None:
    user_home = tmp_path / "home with spaces"
    user_home.mkdir()
    root = tmp_path / "data/bnf-workbench"
    candidate = prepared_installation(root, "active")
    prepared_installation(root, "retained")
    current = root / "current"
    command = user_home / ".local/bin/bnf"
    sites = (tmp_path / "first nvim/site", tmp_path / "second nvim/site")
    for site in sites:
        result = run_installer_functions(
            'activate_installation "$1" "$2" "$3" "$4"', candidate, current, command, site
        )
        assert result.returncode == 0, result.stderr
    profile = user_home / ".bashrc"
    if has_profile_symlink:
        actual_profile = user_home / "dotfiles/bashrc"
        actual_profile.parent.mkdir()
        profile.symlink_to(actual_profile)
    original = b"# Original configuration without a final newline"
    block = b"\n# Added by the BNF Workbench installer.\n" + PATH_SETUP_LINE.encode() + b"\n"
    profile.write_bytes(original + block)
    recorded_profiles = b"" if profile_change == "preexisting" else os.fsencode(profile) + b"\0"
    (candidate / "managed-profiles").write_bytes(recorded_profiles)
    (candidate / "managed-sites").write_bytes(b"".join(os.fsencode(site) + b"\0" for site in sites))
    expected = original
    if profile_change == "appended":
        profile.write_bytes(profile.read_bytes() + b"# My later edit\n")
        expected += b"# My later edit\n"
    elif profile_change == "edited":
        profile.write_bytes(profile.read_bytes().replace(b"export PATH", b"export CUSTOM_PATH"))
        expected = profile.read_bytes()
    elif profile_change == "preexisting":
        expected = profile.read_bytes()
    unrelated = sites[0] / "plugin/other.lua"
    unrelated.write_text("user plugin", encoding="utf-8")
    replaced = sites[0] / "lua/bnf_workbench.lua"
    replaced.unlink()
    replaced.write_text("user replacement", encoding="utf-8")
    unowned = root / "installation-unowned"
    unowned.mkdir()
    (unowned / "keep").write_text("user file", encoding="utf-8")
    environment = {
        "HOME": str(user_home),
        "XDG_DATA_HOME": str(root.parent),
        "NVIM_APPNAME": "different-app",
        "SHELL": "/bin/fish",
    }
    result = run_uninstaller(environment)
    assert result.returncode == 0, result.stderr
    assert not current.is_symlink()
    assert not command.is_symlink()
    assert not candidate.exists()
    assert not (root / "installation-retained").exists()
    assert profile.is_symlink() == has_profile_symlink
    assert profile.read_bytes() == expected
    assert unrelated.read_text(encoding="utf-8") == "user plugin"
    assert replaced.read_text(encoding="utf-8") == "user replacement"
    assert (unowned / "keep").read_text(encoding="utf-8") == "user file"
    for site in sites:
        for relative_path in EDITOR_RUNTIME_FILES:
            assert not (site / relative_path).is_symlink()
    result = run_uninstaller(environment)
    assert result.returncode == 0, result.stderr
    assert "not installed" in result.stdout


def test_uninstall_rejects_unowned_current_without_modification(tmp_path: Path) -> None:
    root = tmp_path / "data/bnf-workbench"
    root.mkdir(parents=True)
    unrelated = tmp_path / "other"
    unrelated.mkdir()
    (unrelated / "keep").write_text("user file", encoding="utf-8")
    (root / "current").symlink_to(unrelated)
    result = run_uninstaller({"HOME": str(tmp_path), "XDG_DATA_HOME": str(root.parent)})
    assert result.returncode == 1
    assert "Unrecognized installation" in result.stderr
    assert (root / "current").readlink() == unrelated
    assert (unrelated / "keep").read_text(encoding="utf-8") == "user file"


def test_uninstall_removes_legacy_runtime_and_path_setup(tmp_path: Path) -> None:
    user_home = tmp_path / "home"
    user_home.mkdir()
    root = tmp_path / "data/bnf-workbench"
    previous = prepared_installation(root, "legacy")
    current = root / "current"
    current.symlink_to(previous)
    command = user_home / ".local/bin/bnf"
    command.parent.mkdir(parents=True)
    command.symlink_to(current / "venv/bin/bnf")
    site = tmp_path / "data/legacy-nvim/site"
    plugin = site / "plugin/bnf_workbench.lua"
    plugin.parent.mkdir(parents=True)
    plugin.symlink_to(current / "editor/bootstrap.lua")
    package = site / "pack/bnf-workbench/start/bnf-workbench"
    package.parent.mkdir(parents=True)
    package.symlink_to(current / "editor")
    zsh_directory = tmp_path / "zsh"
    zsh_directory.mkdir()
    profile = zsh_directory / ".zshrc"
    original = b"# Original configuration\n"
    profile.write_bytes(
        original + b"\n# Added by the BNF Workbench installer.\n" + PATH_SETUP_LINE.encode() + b"\n"
    )
    # The failing command checks the legacy fallback when Neovim is unavailable.
    commands = tmp_path / "commands"
    commands.mkdir()
    (commands / "nvim").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    (commands / "nvim").chmod(0o755)
    result = run_uninstaller(
        {
            "HOME": str(user_home),
            "XDG_DATA_HOME": str(root.parent),
            "NVIM_APPNAME": "legacy-nvim",
            "ZDOTDIR": str(zsh_directory),
            "PATH": str(commands) + os.pathsep + os.environ["PATH"],
        }
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert not current.is_symlink()
    assert not command.is_symlink()
    assert not plugin.is_symlink()
    assert not package.is_symlink()
    assert not previous.exists()
    assert profile.read_bytes() == original


def test_fingerprints_follow_content_and_ignore_generated_files(tmp_path: Path) -> None:
    source = tmp_path / "src/bnf_workbench"
    source.mkdir(parents=True)
    (source / "cli.py").write_text("# First revision\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Package\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")

    def fingerprint() -> str:
        result = run_installer_functions('component_fingerprint "$1" python', tmp_path)
        assert result.returncode == 0, result.stderr
        return result.stdout

    original = fingerprint()
    activated = run_installer_functions(
        'component_fingerprint "$1" python',
        tmp_path,
        environment={"PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"]},
    )
    assert activated.returncode == 0, activated.stderr
    assert activated.stdout == original
    (source / "__pycache__").mkdir()
    (source / "__pycache__/cli.cpython-311.pyc").write_bytes(b"generated bytecode")
    (source / "cli.py").touch()
    assert fingerprint() == original
    (source / "cli.py").write_text("# Other revision\n", encoding="utf-8")
    assert fingerprint() != original


def make_offline_wheelhouse(directory: Path) -> None:
    """Repackage the test environment's dependencies for network-free installation."""
    directory.mkdir()
    for name in ("setuptools", "wheel", "packaging", "lark", "prompt_toolkit", "exrex", "wcwidth"):
        package = distribution(name)
        wheel_metadata = package.read_text("WHEEL")
        assert wheel_metadata is not None
        tag = next(
            line.removeprefix("Tag: ")
            for line in wheel_metadata.splitlines()
            if line.startswith("Tag: ")
        )
        filename = f"{name}-{package.version}-{tag}.whl"
        assert package.files is not None
        with ZipFile(directory / filename, "w") as wheel:
            for relative in package.files:
                if ".." not in relative.parts and relative.suffix != ".pyc":
                    wheel.write(str(package.locate_file(relative)), str(relative))


def test_install_update_repair_and_standalone_uninstall(tmp_path: Path) -> None:
    """Exercise real pip builds, CLI checks, compilation, and Neovim runtime checks."""
    if shutil.which("nvim") is None or shutil.which("make") is None or shutil.which("cc") is None:
        pytest.skip("Installer integration requires Neovim, make, and a C compiler")
    neovim = subprocess.run(
        [
            "nvim",
            "--headless",
            "-u",
            "NONE",
            "-i",
            "NONE",
            "-n",
            "--cmd",
            "lua if vim.fn.has('nvim-0.11') == 0 then vim.cmd('cquit 1') end",
            "-c",
            "qa!",
        ],
        env=os.environ | {"NVIM_LOG_FILE": str(tmp_path / "neovim.log")},
        capture_output=True,
        check=False,
    )
    if neovim.returncode != 0:
        pytest.skip("Installer integration requires a working Neovim 0.11+")
    repository = tmp_path / "checkout"
    repository.mkdir()
    for name in ("src", "editors", "examples"):
        shutil.copytree(
            INSTALLER.parent / name,
            repository / name,
            ignore=shutil.ignore_patterns("__pycache__", "node_modules", "parser", ".pytest_cache"),
        )
    for name in ("install.sh", "uninstall.sh", "README.md", "pyproject.toml"):
        shutil.copy2(INSTALLER.parent / name, repository / name)
    wheelhouse = tmp_path / "wheelhouse"
    make_offline_wheelhouse(wheelhouse)
    user_home = tmp_path / "home"
    user_home.mkdir()
    environment = os.environ | {
        "HOME": str(user_home),
        "SHELL": "/bin/bash",
        "XDG_DATA_HOME": str(tmp_path / "data"),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_STATE_HOME": str(tmp_path / "state"),
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "NVIM_APPNAME": "bnf-installer-test",
        "PIP_NO_INDEX": "1",
        "PIP_FIND_LINKS": str(wheelhouse),
        "PIP_NO_CACHE_DIR": "1",
    }

    def install() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(repository / "install.sh")],
            cwd=tmp_path,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

    result = install()
    assert result.returncode == 0, result.stdout + result.stderr
    current = tmp_path / "data/bnf-workbench/current"
    first = current.resolve()
    python_component = (current / "venv").resolve()
    editor_component = (current / "editor").resolve()
    result = install()
    assert result.returncode == 0, result.stdout + result.stderr
    assert "already up to date" in result.stdout
    assert current.resolve() == first

    command = user_home / ".local/bin/bnf"
    command.unlink()
    site = tmp_path / "data/bnf-installer-test/site"
    (site / "parser/bnf_workbench.so").unlink()
    (user_home / ".bashrc").write_text("# My configuration\n", encoding="utf-8")
    result = install()
    assert result.returncode == 0, result.stdout + result.stderr
    assert (current / "venv").resolve() == python_component
    assert (current / "editor").resolve() == editor_component
    assert command.is_symlink()
    assert (site / "parser/bnf_workbench.so").is_symlink()
    assert (user_home / ".bashrc").read_text().count(PATH_SETUP_LINE) == 1

    lua_source = repository / "editors/tree-sitter-bnf-workbench/lua/bnf_workbench.lua"
    with lua_source.open("a", encoding="utf-8") as stream:
        stream.write("\n-- Updated runtime\n")
    result = install()
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Reusing the unchanged Tree-sitter parser" in result.stdout
    assert "Building the Neovim" not in result.stdout
    assert (current / "venv").resolve() == python_component
    assert (current / "editor").resolve() != editor_component
    assert (site / "lua/bnf_workbench.lua").read_text().endswith("-- Updated runtime\n")
    editor_component = (current / "editor").resolve()

    cli_source = repository / "src/bnf_workbench/cli.py"
    with cli_source.open("a", encoding="utf-8") as stream:
        stream.write("\n# Updated CLI\n")
    result = install()
    assert result.returncode == 0, result.stdout + result.stderr
    assert (current / "venv").resolve() != python_component
    assert (current / "editor").resolve() == editor_component
    assert "Building the Neovim" not in result.stdout
    installed_cli = next((current / "venv/lib").glob("python*/site-packages/bnf_workbench/cli.py"))
    assert installed_cli.read_text().endswith("# Updated CLI\n")
    assert not python_component.exists()

    parser_source = repository / "editors/tree-sitter-bnf-workbench/src/parser.c"
    original_parser = parser_source.read_bytes()
    parser_source.write_bytes(original_parser + b"\ninvalid C source\n")
    active = current.resolve()
    releases = set(current.parent.iterdir())
    result = install()
    assert result.returncode != 0
    assert current.resolve() == active
    assert set(current.parent.iterdir()) == releases
    parser_source.write_bytes(original_parser)

    environment["NVIM_APPNAME"] = "second-app"
    environment["SHELL"] = "/bin/zsh"
    environment["ZDOTDIR"] = str(tmp_path / "zsh settings")
    result = install()
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Installing BNF" not in result.stdout
    assert "Building the Neovim" not in result.stdout
    second_site = tmp_path / "data/second-app/site"
    assert (second_site / "parser/bnf_workbench.so").is_symlink()
    shutil.rmtree(repository)
    result = subprocess.run(
        ["bash", str(current / "uninstall.sh")],
        env=environment | {"SHELL": "/bin/fish", "NVIM_APPNAME": "third-app"},
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert not current.parent.exists()
    assert not command.is_symlink()
    assert not (site / "parser/bnf_workbench.so").is_symlink()
    assert not (second_site / "parser/bnf_workbench.so").is_symlink()
    assert (user_home / ".bashrc").read_text() == "# My configuration\n"
    assert (tmp_path / "zsh settings/.zshrc").read_bytes() == b""
