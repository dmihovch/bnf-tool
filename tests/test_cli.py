"""CLI wiring checks that do not require the pending domain algorithms."""

import subprocess
import sys
from pathlib import Path

import pytest

from bnf_workbench import __version__
from bnf_workbench.cli import CommandArguments, ExitStatus, build_argument_parser, main


@pytest.mark.parametrize("command", [None, "check", "test", "generate", "tree"])
def test_help_is_available_without_loading_files(
    command: str | None, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = ["--help"] if command is None else [command, "--help"]
    with pytest.raises(SystemExit) as error:
        main(arguments)
    assert error.value.code == ExitStatus.SUCCESS
    captured = capsys.readouterr()
    assert "usage: bnf" in captured.out
    assert captured.err == ""


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["unknown"],
        ["check"],
        ["tree", "language.bnf"],
        ["test", "language.bnf", "input.c", "--string", "x"],
        ["tree", "language.bnf", "input.c", "--string", "x"],
        ["generate", "language.bnf", "--count", "0"],
        ["generate", "language.bnf", "--count", "wrong"],
        ["generate", "language.bnf", "--max-depth", "-1"],
        ["test", "language.bnf", "--count", "3"],
    ],
)
def test_invalid_usage_is_rejected_before_dispatch(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as error:
        main(arguments)
    assert error.value.code == ExitStatus.INVALID_GRAMMAR_OR_USAGE
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "error:" in captured.err


@pytest.mark.parametrize(
    ("arguments", "expected_path", "expected_text"),
    [
        (["test", "grammar.bnf"], None, None),
        (["test", "grammar.bnf", "--string", ""], None, ""),
        (["tree", "grammar.bnf", "--string", "a\nb"], None, "a\nb"),
        (["test", "grammar.bnf", "-"], Path("-"), None),
        (["tree", "grammar.bnf", "source.c"], Path("source.c"), None),
    ],
)
def test_input_source_syntax_preserves_empty_and_multiline_strings(
    arguments: list[str], expected_path: Path | None, expected_text: str | None
) -> None:
    parsed_arguments = CommandArguments()
    build_argument_parser().parse_args(arguments, namespace=parsed_arguments)
    assert parsed_arguments.input_path == expected_path
    assert parsed_arguments.input_text == expected_text


@pytest.mark.parametrize("command", ["check", "test", "generate", "tree"])
def test_pending_commands_do_not_report_success(
    command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = [command, "language.bnf"]
    if command == "tree":
        arguments.extend(["--string", ""])
    assert main(arguments) == ExitStatus.OPERATION_FAILED
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "not implemented" in captured.err
    assert "Traceback" not in captured.err


@pytest.mark.parametrize("entry_point", ["module", "console"])
def test_installed_entry_points_work_outside_the_repository(
    entry_point: str, tmp_path: Path
) -> None:
    command = (
        [sys.executable, "-m", "bnf_workbench"]
        if entry_point == "module"
        else [str(Path(sys.executable).parent / "bnf")]
    )
    result = subprocess.run(
        [*command, "--version"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == ExitStatus.SUCCESS
    assert result.stdout == f"bnf {__version__}\n"
    assert result.stderr == ""
