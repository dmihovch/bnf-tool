"""Behavioral checks for CLI entry points, arguments, and grammar validation."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input.defaults import create_pipe_input
from prompt_toolkit.output import DummyOutput

from bnf_workbench import __version__
from bnf_workbench.cli import (
    CommandArguments,
    ExitStatus,
    build_argument_parser,
    main,
    run_test,
    run_tree,
)

_MODULE_COMMAND = (sys.executable, "-m", "bnf_workbench")
_CONSOLE_COMMAND = (str(Path(sys.executable).parent / "bnf"),)
_ENTRY_POINTS = (
    pytest.param(_MODULE_COMMAND, id="module"),
    pytest.param(_CONSOLE_COMMAND, id="console"),
)
_EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def _run_cli(
    command: tuple[str, ...], directory: Path, *arguments: str, input_text: str | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [*command, *arguments],
        cwd=directory,
        input=input_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=10,
    )


@pytest.mark.parametrize(
    "command", [None, "check", "test", "generate", "tree", "c", "t", "g", "tr"]
)
def test_help_is_available_without_loading_files(
    command: str | None, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = ["--help"] if command is None else [command, "--help"]
    with pytest.raises(SystemExit) as error:
        main(arguments)
    assert error.value.code == ExitStatus.SUCCESS
    captured = capsys.readouterr()
    assert "usage: bnf" in captured.out
    assert "Development scaffold" not in captured.out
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
        ["g", "language.bnf", "-m", "0"],
        ["g", "language.bnf", "--min-depth", "wrong"],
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


@pytest.mark.parametrize("command", _ENTRY_POINTS)
@pytest.mark.parametrize("option", ["--help", "--version", "-h", "-v"])
def test_installed_entry_points_work_outside_the_repository(
    command: tuple[str, ...], option: str, tmp_path: Path
) -> None:
    result = _run_cli(command, tmp_path, option)

    assert result.returncode == ExitStatus.SUCCESS
    assert result.stderr == ""
    if option in {"--help", "-h"}:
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


@pytest.mark.parametrize("entry_point", _ENTRY_POINTS)
@pytest.mark.parametrize(
    ("command", "expected"),
    [("test", "VALID\n"), ("tree", '<Line>\n└── "é\\r\\nend"\n')],
)
@pytest.mark.parametrize("source", ["file", "string", "stdin"])
def test_batch_parses_each_input_source_without_newline_translation(
    entry_point: tuple[str, ...],
    command: str,
    expected: str,
    source: str,
    tmp_path: Path,
) -> None:
    grammar = tmp_path / "language.bnf"
    grammar.write_text('%whitespace significant\n<Line> ::= "é\\r\\nend"\n', encoding="utf-8")
    input_text = "é\r\nend"
    stdin = None
    arguments: tuple[str, ...]
    if source == "file":
        input_path = tmp_path / "source text"
        input_path.write_bytes(input_text.encode())
        arguments = (input_path.name,)
    elif source == "string":
        arguments = ("--string", input_text)
    else:
        (tmp_path / "-").write_bytes(b"unused")
        arguments = ("-",)
        stdin = input_text

    result = _run_cli(entry_point, tmp_path, command, grammar.name, *arguments, input_text=stdin)

    assert result.returncode == ExitStatus.SUCCESS
    assert result.stdout == expected
    assert result.stderr == ""


@pytest.mark.parametrize(
    ("command", "expected"), [("test", "VALID\n"), ("tree", "<Empty>\n└── ε\n")]
)
def test_batch_treats_empty_string_as_a_source(tmp_path: Path, command: str, expected: str) -> None:
    grammar = tmp_path / "epsilon.bnf"
    grammar.write_text("<Empty> ::= E\n", encoding="utf-8")

    result = _run_cli(_MODULE_COMMAND, tmp_path, command, grammar.name, "--string", "")

    assert result.returncode == ExitStatus.SUCCESS
    assert result.stdout == expected
    assert result.stderr == ""


@pytest.mark.parametrize("start", ["Word", "<Word>"])
def test_tree_preserves_selected_lexical_start_and_routes_warnings(
    tmp_path: Path, start: str
) -> None:
    grammar = tmp_path / "language.bnf"
    grammar.write_text('<Root> ::= <Word> ";"\n<Word> ::= /[a-z]+/\n', encoding="utf-8")

    result = _run_cli(
        _CONSOLE_COMMAND, tmp_path, "tree", grammar.name, "--start", start, "--string", "abc"
    )

    assert result.returncode == ExitStatus.SUCCESS
    assert result.stdout == '<Word>\n└── "abc"\n'
    assert "grammar warning: Rule <Root> is unreachable from start symbol <Word>." in result.stderr


def test_tree_prints_literal_punctuation_and_original_token_names(tmp_path: Path) -> None:
    result = _run_cli(
        _MODULE_COMMAND, tmp_path, "tree", str(_EXAMPLES / "arithmetic.bnf"), "--string", "1+2"
    )

    assert result.returncode == ExitStatus.SUCCESS
    assert "<integer>\n" in result.stdout
    assert '"1"\n' in result.stdout
    assert '"+"\n' in result.stdout
    assert '"2"\n' in result.stdout
    assert result.stderr == ""


@pytest.mark.parametrize("command", ["test", "tree"])
@pytest.mark.parametrize(
    ("source", "diagnostic"),
    [
        ("string", "<string>:1:1: lexical error:"),
        ("file", "source.c:2:2: syntax error: Unexpected token."),
        ("stdin", "<stdin>:2:1: syntax error: Unexpected end of input."),
    ],
)
def test_batch_rejection_reports_source_location_and_only_test_prints_invalid(
    tmp_path: Path, command: str, source: str, diagnostic: str
) -> None:
    grammar = tmp_path / "language.bnf"
    grammar.write_text('<Root> ::= "x" ";"\n', encoding="utf-8")
    stdin = None
    arguments: tuple[str, ...]
    if source == "string":
        arguments = ("--string", "@")
    elif source == "file":
        input_path = tmp_path / "source.c"
        input_path.write_bytes(b"x\r\n;;")
        arguments = (input_path.name,)
    else:
        arguments = ("-",)
        stdin = "x\r\n"

    result = _run_cli(
        _MODULE_COMMAND, tmp_path, command, grammar.name, *arguments, input_text=stdin
    )

    assert result.returncode == ExitStatus.INPUT_REJECTED
    assert result.stdout == ("INVALID\n" if command == "test" else "")
    assert result.stderr.startswith(diagnostic)
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("command", ["test", "tree"])
@pytest.mark.parametrize(
    "contents", [pytest.param(None, id="missing"), pytest.param(b"\xff", id="invalid-utf8")]
)
def test_batch_source_read_failure_has_no_result(
    tmp_path: Path, command: str, contents: bytes | None
) -> None:
    grammar = tmp_path / "language.bnf"
    grammar.write_text("<Root> ::= E\n", encoding="utf-8")
    source = tmp_path / "source.c"
    if contents is not None:
        source.write_bytes(contents)

    result = _run_cli(_CONSOLE_COMMAND, tmp_path, command, grammar.name, source.name)

    assert result.returncode == ExitStatus.OPERATION_FAILED
    assert result.stdout == ""
    assert result.stderr.startswith("operational error: Could not read input file 'source.c'.")
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("command", ["test", "tree"])
def test_batch_grammar_failure_has_no_result(tmp_path: Path, command: str) -> None:
    grammar = tmp_path / "language.bnf"
    grammar.write_text("<Root> ::= <Missing>\n", encoding="utf-8")

    result = _run_cli(_MODULE_COMMAND, tmp_path, command, grammar.name, "--string", "")

    assert result.returncode == ExitStatus.INVALID_GRAMMAR_OR_USAGE
    assert result.stdout == ""
    assert "grammar error: Undefined symbol <Missing>." in result.stderr


def test_direct_batch_handlers_reject_missing_or_conflicting_sources(
    capsys: pytest.CaptureFixture[str],
) -> None:
    grammar = Path("unused.bnf")

    assert run_tree(grammar) == ExitStatus.INVALID_GRAMMAR_OR_USAGE
    for handler in (run_test, run_tree):
        assert (
            handler(grammar, input_path=Path("-"), input_text="")
            == ExitStatus.INVALID_GRAMMAR_OR_USAGE
        )

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "bnf: error: specify exactly one input file, -, or --string.\n" * 3


@pytest.mark.parametrize("entry_point", _ENTRY_POINTS)
def test_generate_prints_only_the_complete_seeded_batch_and_stderr_warnings(
    entry_point: tuple[str, ...], tmp_path: Path
) -> None:
    grammar = tmp_path / "grammar.bnf"
    grammar.write_text(
        '<Unused> ::= "unused"\n'
        '<Pair> ::= <Number> "+" <Number> | <Number> "-" <Number>\n'
        "<Number> ::= /[0-9]{2}/\n",
        encoding="utf-8",
    )
    arguments = (
        "generate",
        grammar.name,
        "--start",
        "<Pair>",
        "--count",
        "4",
        "--seed",
        "42",
        "--max-depth",
        "2",
    )

    result = _run_cli(entry_point, tmp_path, *arguments)
    repeated = _run_cli(entry_point, tmp_path, *arguments)

    assert result.returncode == repeated.returncode == ExitStatus.SUCCESS
    assert result.stdout == repeated.stdout
    assert result.stderr == repeated.stderr
    assert result.stderr.count("grammar warning:") == 1
    assert "<Unused> is unreachable from start symbol <Pair>" in result.stderr
    assert result.stdout.endswith("\n")
    samples = result.stdout.removesuffix("\n").split("\n\n")
    assert len(samples) == 4
    for sample in samples:
        test = _run_cli(
            entry_point, tmp_path, "test", grammar.name, "--start", "Pair", "--string", sample
        )
        assert test.returncode == ExitStatus.SUCCESS
        assert test.stdout == "VALID\n"


@pytest.mark.parametrize(
    ("production", "expected"), [('"x"', "x\n"), ("E", "\n"), ('"a\\nb"', "a\nb\n")]
)
def test_generate_single_result_has_one_output_terminator(
    tmp_path: Path, production: str, expected: str
) -> None:
    grammar = tmp_path / "grammar.bnf"
    grammar.write_text(f"<Start> ::= {production}\n", encoding="utf-8")

    result = _run_cli(_MODULE_COMMAND, tmp_path, "generate", grammar.name)

    assert result.returncode == ExitStatus.SUCCESS
    assert result.stdout == expected
    assert result.stderr == ""


@pytest.mark.parametrize("entry_point", _ENTRY_POINTS)
@pytest.mark.parametrize(
    ("long_arguments", "short_arguments"),
    [
        (("check", "--start", "Root"), ("c", "-r", "Root")),
        (("test", "--start", "Root", "--string", "abc"), ("t", "-r", "Root", "-i", "abc")),
        (("tree", "--string", "abc"), ("tr", "-i", "abc")),
        (
            (
                "generate",
                "--start",
                "Root",
                "--count",
                "3",
                "--seed",
                "42",
                "--min-depth",
                "100",
                "--max-depth",
                "100",
                "--all-rules",
            ),
            ("g", "-r", "Root", "-n", "3", "-s", "42", "-m", "100", "-d", "100", "-a"),
        ),
    ],
)
def test_short_commands_and_options_match_full_commands(
    entry_point: tuple[str, ...],
    tmp_path: Path,
    long_arguments: tuple[str, ...],
    short_arguments: tuple[str, ...],
) -> None:
    grammar = tmp_path / "language.bnf"
    grammar.write_text("<Root> ::= <Word>\n<Word> ::= /[a-c]{3}/\n", encoding="utf-8")
    full = _run_cli(entry_point, tmp_path, long_arguments[0], grammar.name, *long_arguments[1:])
    short = _run_cli(entry_point, tmp_path, short_arguments[0], grammar.name, *short_arguments[1:])
    assert full.returncode == short.returncode == ExitStatus.SUCCESS
    assert full.stdout == short.stdout
    assert full.stderr == short.stderr == ""


def test_generate_all_rules_failure_prints_no_partial_batch(tmp_path: Path) -> None:
    grammar = tmp_path / "language.bnf"
    grammar.write_text('<Root> ::= <Empty> "x"\n<Empty> ::= E\n', encoding="utf-8")
    result = _run_cli(_MODULE_COMMAND, tmp_path, "g", grammar.name, "-a", "-n", "3")
    assert result.returncode == ExitStatus.OPERATION_FAILED
    assert result.stdout == ""
    assert "Unavailable rules: <Empty>" in result.stderr


@pytest.mark.parametrize(
    ("grammar_text", "expected_error"),
    [
        ("<Start> ::= <Word>\n<Word> ::= /abc/\n", "requires depth 2"),
        ('%ignore /x/\n<Start> ::= "x"\n', "parser rejected the last candidate"),
        ("<Start> ::= /(?=a)a/\n", "uses a regex Exrex cannot generate"),
    ],
)
def test_generate_failure_keeps_stdout_empty(
    tmp_path: Path, grammar_text: str, expected_error: str
) -> None:
    grammar = tmp_path / "grammar.bnf"
    grammar.write_text(grammar_text, encoding="utf-8")
    is_lexical = "(?=" in grammar_text
    start = ("--start", "Start") if is_lexical else ()

    result = _run_cli(
        _CONSOLE_COMMAND,
        tmp_path,
        "generate",
        grammar.name,
        "--count",
        "3",
        "--max-depth",
        "1",
        *start,
    )

    assert result.returncode == ExitStatus.OPERATION_FAILED
    assert result.stdout == ""
    assert "generation error:" in result.stderr
    assert expected_error in result.stderr
    assert "Traceback" not in result.stderr


def test_no_source_test_runs_tree_and_generation_with_the_selected_start(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    grammar = tmp_path / "grammar.bnf"
    grammar.write_text('<Root> ::= "x"\n<Word> ::= /abc/\n', encoding="utf-8")

    with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
        pipe.send_bytes(b":tree\rabc\r:generate 2\r:quit\r")
        pipe.close()
        assert main(["test", str(grammar), "--start", "<Word>"]) == ExitStatus.SUCCESS

    captured = capsys.readouterr()
    assert "Start symbol: <Word>\n" in captured.out
    assert captured.out.endswith('VALID\n<Word>\n└── "abc"\nabc\n\nabc\n')
    assert captured.err.count("grammar warning: Rule <Root> is unreachable") == 2


@pytest.mark.parametrize(
    ("grammar_bytes", "status", "diagnostic"),
    [
        (None, ExitStatus.OPERATION_FAILED, "operational error: Could not read grammar file"),
        (b"<Start> ::= <Missing>\n", ExitStatus.INVALID_GRAMMAR_OR_USAGE, "grammar error:"),
    ],
)
def test_no_source_test_rejects_initial_failure_before_prompt(
    tmp_path: Path, grammar_bytes: bytes | None, status: ExitStatus, diagnostic: str
) -> None:
    grammar = tmp_path / "grammar.bnf"
    if grammar_bytes is not None:
        grammar.write_bytes(grammar_bytes)

    result = _run_cli(_MODULE_COMMAND, tmp_path, "test", grammar.name, input_text=":quit\n")

    assert result.returncode == status
    assert result.stdout == ""
    assert diagnostic in result.stderr


@pytest.mark.parametrize("entry_point", _ENTRY_POINTS)
def test_closed_stdout_pipe_returns_operational_status_without_traceback(
    entry_point: tuple[str, ...], tmp_path: Path
) -> None:
    grammar = tmp_path / "grammar.bnf"
    grammar.write_text('<Start> ::= "x"\n', encoding="utf-8")
    read_end, write_end = os.pipe()
    os.close(read_end)
    try:
        result = subprocess.run(
            [*entry_point, "generate", grammar.name],
            cwd=tmp_path,
            stdout=write_end,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=10,
        )
    finally:
        os.close(write_end)

    assert result.returncode == ExitStatus.OPERATION_FAILED
    assert result.stderr == ""


def test_sigint_during_batch_input_returns_operational_status(tmp_path: Path) -> None:
    grammar = tmp_path / "grammar.bnf"
    grammar.write_text("<Start> ::= E\n", encoding="utf-8")
    script = """
import io
import signal
import sys

from bnf_workbench.cli import main


class InterruptedInput(io.StringIO):
    def read(self, size: int = -1) -> str:
        signal.raise_signal(signal.SIGINT)
        return super().read(size)


signal.signal(signal.SIGINT, signal.default_int_handler)
sys.stdin = InterruptedInput()
raise SystemExit(main(["test", sys.argv[1], "-"]))
"""

    result = _run_cli((sys.executable, "-c", script), tmp_path, grammar.name)

    assert result.returncode == ExitStatus.OPERATION_FAILED
    assert result.stdout == ""
    assert result.stderr == "operational error: Interrupted.\n"
