"""Behavioral checks for CLI entry points, arguments, and grammar validation."""

import subprocess
import sys
from pathlib import Path

import pytest

from bnf_workbench import __version__
from bnf_workbench.cli import CommandArguments, ExitStatus, build_argument_parser, main

_MODULE_COMMAND = (sys.executable, "-m", "bnf_workbench")
_CONSOLE_COMMAND = (str(Path(sys.executable).parent / "bnf"),)
_ENTRY_POINTS = (
    pytest.param(_MODULE_COMMAND, id="module"),
    pytest.param(_CONSOLE_COMMAND, id="console"),
)
_EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def _run_cli(
    command: tuple[str, ...], directory: Path, *arguments: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [*command, *arguments],
        cwd=directory,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=10,
    )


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


@pytest.mark.parametrize("command", ["test", "generate", "tree"])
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


@pytest.mark.parametrize("command", _ENTRY_POINTS)
@pytest.mark.parametrize("option", ["--help", "--version"])
def test_installed_entry_points_work_outside_the_repository(
    command: tuple[str, ...], option: str, tmp_path: Path
) -> None:
    result = _run_cli(command, tmp_path, option)

    assert result.returncode == ExitStatus.SUCCESS
    assert result.stderr == ""
    if option == "--help":
        assert result.stdout.startswith("usage: bnf")
    else:
        assert result.stdout == f"bnf {__version__}\n"


@pytest.mark.parametrize("command", _ENTRY_POINTS)
@pytest.mark.parametrize(
    ("grammar_name", "start", "syntactic", "lexical", "productions"),
    [
        ("arithmetic.bnf", "expression", 3, 1, 7),
        ("declarations.bnf", "program", 2, 2, 3),
        ("simple_c.bnf", "program", 14, 2, 28),
    ],
)
def test_check_summarizes_repository_grammars(
    command: tuple[str, ...],
    tmp_path: Path,
    grammar_name: str,
    start: str,
    syntactic: int,
    lexical: int,
    productions: int,
) -> None:
    result = _run_cli(command, tmp_path, "check", str(_EXAMPLES / grammar_name))

    assert result.returncode == ExitStatus.SUCCESS
    assert result.stdout == (
        "Grammar valid.\n\n"
        f"Start symbol: <{start}>\n"
        f"Syntactic rules: {syntactic}\n"
        f"Lexical rules: {lexical}\n"
        f"Productions: {productions}\n"
    )
    assert result.stderr == ""


@pytest.mark.parametrize("start", ["Word", "<Word>"])
def test_check_reports_ordered_warnings_for_the_selected_start(tmp_path: Path, start: str) -> None:
    grammar_path = tmp_path / "warning example.bnf"
    first = '<Unused> ::= "x"'
    last = '<Other> ::= "y" | E'
    grammar_path.write_text(f"{first}\n<Word> ::= /[a-z]+/\n{last}\n", encoding="utf-8")

    result = _run_cli(_CONSOLE_COMMAND, tmp_path, "check", grammar_path.name, "--start", start)

    assert result.returncode == ExitStatus.SUCCESS
    assert result.stdout == (
        "Grammar valid.\n\n"
        "Start symbol: <Word>\n"
        "Syntactic rules: 2\n"
        "Lexical rules: 1\n"
        "Productions: 3\n"
    )
    assert result.stderr == (
        f"{grammar_path.name}:1:1: grammar warning: "
        "Rule <Unused> is unreachable from start symbol <Word>.\n\n"
        f"{first}\n{'^' * len(first)}\n"
        f"{grammar_path.name}:3:1: grammar warning: "
        "Rule <Other> is unreachable from start symbol <Word>.\n\n"
        f"{last}\n{'^' * len(last)}\n"
    )


def test_check_accepts_lexical_only_grammar_with_an_explicit_start(tmp_path: Path) -> None:
    grammar_path = tmp_path / "tokens.bnf"
    grammar_path.write_text("<Word> ::= /[a-z]+/\n", encoding="utf-8")

    result = _run_cli(_MODULE_COMMAND, tmp_path, "check", grammar_path.name, "--start", "Word")

    assert result.returncode == ExitStatus.SUCCESS
    assert result.stdout == (
        "Grammar valid.\n\n"
        "Start symbol: <Word>\n"
        "Syntactic rules: 0\n"
        "Lexical rules: 1\n"
        "Productions: 0\n"
    )
    assert result.stderr == ""


@pytest.mark.parametrize(
    ("grammar", "options", "diagnostic_prefix", "context"),
    [
        (
            "<Start> ::= | E\n",
            (),
            "1:13: grammar error: Write E or ε for an empty alternative.",
            "<Start> ::= | E\n            ^",
        ),
        (
            "<Start> ::= <Missing>\n",
            (),
            "1:13: grammar error: Undefined symbol <Missing>.",
            "<Start> ::= <Missing>\n            ^^^^^^^^^",
        ),
        (
            "<Start> ::= <Word>\n<Word> ::= /[/\n",
            (),
            "2:12: grammar error: Invalid regex.",
            "<Word> ::= /[/\n           ^^^",
        ),
        (
            "<Start> ::= E\n",
            ("--start", "<Missing>"),
            "2:1: grammar error: Invalid start symbol '<Missing>'.",
            "\n\n^\n",
        ),
        (
            "<Word> ::= /[a-z]+/\n",
            (),
            "2:1: grammar error: No default start symbol.",
            "\n\n^\n",
        ),
    ],
)
def test_check_prints_grammar_errors_only_on_stderr(
    tmp_path: Path, grammar: str, options: tuple[str, ...], diagnostic_prefix: str, context: str
) -> None:
    grammar_path = tmp_path / "language.bnf"
    grammar_path.write_text(grammar, encoding="utf-8")

    result = _run_cli(_MODULE_COMMAND, tmp_path, "check", grammar_path.name, *options)

    assert result.returncode == ExitStatus.INVALID_GRAMMAR_OR_USAGE
    assert result.stdout == ""
    assert result.stderr.startswith(f"{grammar_path.name}:{diagnostic_prefix}")
    assert context in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize(
    "contents", [pytest.param(None, id="missing"), pytest.param(b"\xff", id="invalid-utf8")]
)
def test_check_prints_read_failures_only_on_stderr(tmp_path: Path, contents: bytes | None) -> None:
    grammar_path = tmp_path / "language.bnf"
    if contents is not None:
        grammar_path.write_bytes(contents)

    result = _run_cli(_CONSOLE_COMMAND, tmp_path, "check", grammar_path.name)

    assert result.returncode == ExitStatus.OPERATION_FAILED
    assert result.stdout == ""
    assert result.stderr.startswith(
        f"operational error: Could not read grammar file {grammar_path.name!r}."
    )
    assert "Traceback" not in result.stderr
