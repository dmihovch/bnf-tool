"""Exercise interactive commands and current-revision checks without a TTY."""

from __future__ import annotations

import os
from hashlib import sha256
from pathlib import Path

import pytest
from prompt_toolkit import PromptSession
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from bnf_workbench import repl
from bnf_workbench.diagnostics import DiagnosticCategory, GrammarError, OperationalError
from bnf_workbench.generator import GenerationOptions, generate_inputs
from bnf_workbench.grammar import validate_grammar
from bnf_workbench.grammar_parser import load_grammar
from bnf_workbench.parser import CompiledParser, ParseResult, compile_parser
from bnf_workbench.repl import ReloadResult, SessionState, execute_command, reload_grammar, run_repl
from bnf_workbench.source import SourceText
from bnf_workbench.tree import RuleNode, TokenNode


def _run_interactive(path: Path, keys: bytes, *, start_symbol: str | None = None) -> None:
    with create_pipe_input() as pipe, create_app_session(input=pipe, output=DummyOutput()):
        pipe.send_bytes(keys)
        pipe.close()
        run_repl(path, start_symbol=start_symbol)


def _session(path: Path, *, start_symbol: str | None = None) -> SessionState:
    grammar = validate_grammar(load_grammar(path), start_symbol=start_symbol)
    return SessionState(path, compile_parser(grammar), sha256(path.read_bytes()).digest())


@pytest.fixture
def grammar_path(tmp_path: Path) -> Path:
    path = tmp_path / "editing.bnf"
    path.write_bytes(b'%whitespace significant\r\n<S> ::= "a\\nb" | "x" | E\r\n')
    return path


def test_prompt_submits_single_multiline_and_empty_input(
    grammar_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run_interactive(grammar_path, b"x\ra\x1b\rb\r\r:quit\r")

    captured = capsys.readouterr()
    assert f"Grammar: {grammar_path}\n" in captured.out
    assert "Start symbol: <S>\n" in captured.out
    assert captured.out.splitlines().count("VALID") == 3
    assert captured.err == ""


def test_cancel_discards_the_edit_and_eof_exits(
    grammar_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run_interactive(grammar_path, b"discard\x03x\rdiscard\x04should-not-submit\r")

    captured = capsys.readouterr()
    assert captured.out.splitlines().count("VALID") == 1
    assert "INVALID" not in captured.out
    assert captured.err == ""


def test_editing_and_command_history_use_the_prompt_buffer(
    grammar_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run_interactive(grammar_path, b"x\r\x1b[A\r:trex\x7fe\r:x\r:quit\r")

    captured = capsys.readouterr()
    assert captured.out.splitlines().count("VALID") == 2
    assert "Parse tree display enabled." in captured.out
    assert "Unknown command." in captured.err


def test_repl_commands_select_start_and_control_tree_display(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "commands.bnf"
    path.write_text('<Root> ::= <Word> ";"\n<Word> ::= /[a-z]+/\n', encoding="utf-8")

    _run_interactive(
        path,
        b"  :help\r:rules\r:tree\r:reload\ralpha;\r:start <Word>\ralpha\r"
        b":tree\ralpha\ralpha;\r@\r:quit\r",
    )

    captured = capsys.readouterr()
    assert "Alt+Enter inserts a newline." in captured.out
    assert "<Root>\n<Word>\n" in captured.out
    assert "Grammar reloaded.\nVALID\n<Root>\n├── <Word>" in captured.out
    assert 'Start symbol: <Word>\nVALID\n<Word>\n└── "alpha"\n' in captured.out
    assert "Parse tree display disabled.\nVALID\nINVALID\nINVALID\n" in captured.out
    assert "grammar warning: Rule <Root> is unreachable" in captured.err
    assert "<interactive>:1:6: syntax error:" in captured.err
    assert "<interactive>:1:1: lexical error:" in captured.err


@pytest.mark.parametrize(
    "command",
    [
        ":quit extra",
        ":help extra",
        ":reload extra",
        ":rules extra",
        ":tree extra",
        ":start",
        ":start S extra",
        ":unknown",
    ],
)
def test_bad_commands_preserve_session_state(
    grammar_path: Path, command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    session = _session(grammar_path)
    original_parser, original_digest = session.parser, session.grammar_digest

    assert execute_command(session, command) is True

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Usage:" in captured.err or "Unknown command." in captured.err
    assert session.parser is original_parser
    assert session.grammar_digest == original_digest
    assert session.is_tree_enabled is False


def test_start_selection_reads_current_bytes_and_keeps_state_on_failure(
    grammar_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    session = _session(grammar_path)
    original_parser, original_digest = session.parser, session.grammar_digest
    path = session.grammar_path
    contents = b"<New-Word> ::= /[a-z]+/\r\n"
    path.write_bytes(contents)
    session.is_tree_enabled = True

    assert execute_command(session, ":start Missing") is True
    assert session.parser is original_parser
    assert session.grammar_digest == original_digest
    assert session.is_tree_enabled
    assert "grammar error: Invalid start symbol" in capsys.readouterr().err

    assert execute_command(session, ":start <New-Word>") is True
    assert session.parser.grammar.start_symbol == "New-Word"
    assert session.grammar_digest == sha256(contents).digest()
    assert session.is_tree_enabled
    assert isinstance(session.parser.parse(SourceText("abc")).tree, TokenNode)
    assert capsys.readouterr().out == "Start symbol: <New-Word>\n"


def test_unchanged_and_forced_reloads_keep_exact_snapshot(grammar_path: Path) -> None:
    session = _session(grammar_path)
    original, digest = session.parser, session.grammar_digest
    assert reload_grammar(session) == ReloadResult(True, False)
    assert session.parser is original
    assert reload_grammar(session, force=True) == ReloadResult(True, True)
    assert session.parser is not original
    assert session.grammar_digest == digest
    assert session.parser.grammar.grammar.source.text == grammar_path.read_bytes().decode()


def test_reload_detects_changed_bytes_with_equal_timestamp_and_size(grammar_path: Path) -> None:
    session = _session(grammar_path)
    original = session.parser
    metadata = grammar_path.stat()
    revised = grammar_path.read_bytes().replace(b'"x"', b'"y"')
    grammar_path.write_bytes(revised)
    os.utime(grammar_path, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))

    assert reload_grammar(session) == ReloadResult(True, True)
    assert session.parser is not original
    assert session.grammar_digest == sha256(revised).digest()
    assert isinstance(session.parser.parse(SourceText("y")).tree, RuleNode)


@pytest.mark.parametrize("revised_start", [b"", b"<Selected> ::= <Selected>\n"])
def test_reload_falls_back_when_the_selected_start_is_unusable(
    tmp_path: Path, revised_start: bytes, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "fallback.bnf"
    path.write_bytes(b'<Old> ::= "x"\n<Selected> ::= "y"\n')
    session = _session(path, start_symbol="Selected")
    session.is_tree_enabled = True
    path.write_bytes(b'<New> ::= "z"\r\n' + revised_start)

    assert execute_command(session, ":reload") is True
    assert session.parser.grammar.start_symbol == "New"
    assert session.is_tree_enabled
    assert "Grammar reloaded.\nStart symbol: <New>\n" == capsys.readouterr().out


def test_reload_preserves_a_productive_start_over_a_new_default(tmp_path: Path) -> None:
    path = tmp_path / "preserve.bnf"
    path.write_bytes(b'<Selected> ::= "x"\n')
    session = _session(path)
    path.write_bytes(b'<New> ::= "z"\n<Selected> ::= "y"\n')

    assert reload_grammar(session) == ReloadResult(True, True)
    assert session.parser.grammar.start_symbol == "Selected"
    assert isinstance(session.parser.parse(SourceText("y")).tree, RuleNode)


@pytest.mark.parametrize(
    ("revised", "category"),
    [
        (None, DiagnosticCategory.OPERATIONAL),
        (b"\xff", DiagnosticCategory.OPERATIONAL),
        (b"<S> ::= | E\n", DiagnosticCategory.GRAMMAR),
        (b"<S> ::= <Undefined>\n", DiagnosticCategory.GRAMMAR),
        (b"<Lexical> ::= /[a-z]+/\n", DiagnosticCategory.GRAMMAR),
    ],
)
def test_failed_revisions_retain_all_state_and_allow_restored_bytes(
    grammar_path: Path, revised: bytes | None, category: DiagnosticCategory
) -> None:
    valid = grammar_path.read_bytes()
    session = _session(grammar_path)
    session.is_tree_enabled = True
    original, digest = session.parser, session.grammar_digest
    if revised is None:
        grammar_path.unlink()
    else:
        grammar_path.write_bytes(revised)

    for force in (False, False, True):
        result = reload_grammar(session, force=force)
        assert not result.is_current
        assert not result.was_reloaded
        assert result.diagnostic is not None and result.diagnostic.category == category
        assert session.parser is original
        assert session.grammar_digest == digest
        assert session.parser.grammar.start_symbol == "S"
        assert session.is_tree_enabled

    grammar_path.write_bytes(valid)
    assert reload_grammar(session) == ReloadResult(True, False)
    assert session.parser is original


def test_invalid_on_disk_bytes_block_live_submissions_until_restored(
    grammar_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    valid = grammar_path.read_bytes()
    original_prompt = PromptSession.prompt
    original_parse = CompiledParser.parse
    parsed: list[tuple[CompiledParser, str, str]] = []
    prompt_count = 0

    def read_input(prompt: PromptSession[str], message: str) -> str:
        nonlocal prompt_count
        text = original_prompt(prompt, message)
        prompt_count += 1
        if prompt_count == 2:
            grammar_path.write_bytes(b"<S> ::= | E\n")
        elif prompt_count == 4:
            grammar_path.write_bytes(valid)
        return text

    def record_parse(parser: CompiledParser, source: SourceText) -> ParseResult:
        parsed.append((parser, source.text, source.name))
        return original_parse(parser, source)

    monkeypatch.setattr(PromptSession, "prompt", read_input)
    monkeypatch.setattr(CompiledParser, "parse", record_parse)
    _run_interactive(grammar_path, b"x\rx\rx\rx\r:quit\r")

    captured = capsys.readouterr()
    assert captured.out.splitlines().count("VALID") == 2
    assert captured.err.count("grammar error:") == 2
    assert captured.err.count("Input was not tested") == 2
    assert len(parsed) == 2
    assert parsed[0][0] is parsed[1][0]
    assert [record[1:] for record in parsed] == [("x", "<interactive>")] * 2


@pytest.mark.parametrize(
    ("contents", "error"),
    [(b"<S> ::= | E\n", GrammarError), (b"\xff", OperationalError), (None, OperationalError)],
)
def test_initial_failure_propagates_before_starting_the_prompt(
    tmp_path: Path,
    contents: bytes | None,
    error: type[Exception],
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "bad.bnf"
    if contents is not None:
        path.write_bytes(contents)
    with pytest.raises(error):
        run_repl(path)
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    "arguments",
    ["0", "-2", "1.5", "three", "1 2", "-d 0", "-m -1", "-s text", "--wrong", "2 -n 3"],
)
def test_generate_rejects_invalid_counts_before_querying_the_revision(
    grammar_path: Path, arguments: str, capsys: pytest.CaptureFixture[str]
) -> None:
    session = _session(grammar_path)
    original = session.parser
    grammar_path.write_bytes(b"<S> ::= | E\n")

    assert execute_command(session, f":generate {arguments}") is True

    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "Usage: :generate [N] [-n N] [-d N] [-m N] [-s N] [-a] "
        "(counts and depths must be positive integers).\n"
    )
    assert session.parser is original


@pytest.mark.parametrize(("arguments", "count"), [("", 1), (" 4", 4)])
def test_generate_prints_exactly_a_verified_batch_and_routes_warnings(
    tmp_path: Path, arguments: str, count: int, capsys: pytest.CaptureFixture[str]
) -> None:
    grammar = tmp_path / "samples.bnf"
    grammar.write_text(
        '<S> ::= <Word> ";"\n<Word> ::= /[a-c]{3}/\n<Unused> ::= E\n', encoding="utf-8"
    )
    session = _session(grammar)

    assert execute_command(session, f":generate{arguments}") is True

    captured = capsys.readouterr()
    assert captured.out.endswith("\n")
    samples = captured.out.removesuffix("\n").split("\n\n")
    assert len(samples) == count
    for sample in samples:
        assert isinstance(session.parser.parse(SourceText(sample)).tree, RuleNode)
    assert captured.err.count("grammar warning: Rule <Unused> is unreachable") == 1


def test_generate_reports_failure_without_emitting_sources(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    grammar = tmp_path / "unsupported.bnf"
    grammar.write_text("<S> ::= <Word>\n<Word> ::= /(?=a)a/\n", encoding="utf-8")
    session = _session(grammar)
    assert isinstance(session.parser.parse(SourceText("a")).tree, RuleNode)

    assert execute_command(session, ":generate 2") is True

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "generation error: Could not generate sample 1 for <S>" in captured.err
    assert "Lexical rule <Word>" in captured.err
    assert "Traceback" not in captured.err


def test_generate_skips_stale_revisions_and_recovers_with_valid_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    grammar = tmp_path / "revision.bnf"
    grammar.write_bytes(b'<S> ::= "old"\n')
    session = _session(grammar)
    original, digest = session.parser, session.grammar_digest
    calls: list[CompiledParser] = []

    def record_generator(parser: CompiledParser, options: GenerationOptions) -> tuple[str, ...]:
        calls.append(parser)
        return generate_inputs(parser, options)

    monkeypatch.setattr(repl, "generate_inputs", record_generator)
    grammar.write_bytes(b"<S> ::= <Missing>\n")

    assert execute_command(session, ":generate") is True
    rejected = capsys.readouterr()
    assert rejected.out == ""
    assert "grammar error: Undefined symbol <Missing>." in rejected.err
    assert "Generation skipped" in rejected.err
    assert not calls
    assert session.parser is original
    assert session.grammar_digest == digest

    grammar.write_bytes(b'<New> ::= "new"\n')
    assert execute_command(session, ":generate 2") is True
    accepted = capsys.readouterr()
    assert accepted.out == "Grammar reloaded.\nStart symbol: <New>\nnew\n\nnew\n"
    assert accepted.err == ""
    assert calls == [session.parser]
    assert session.parser is not original


def test_prompt_can_generate_between_source_submissions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "prompt.bnf"
    path.write_bytes(b'<S> ::= "x"\n')

    _run_interactive(path, b":help\rx\r:generate 2\rx\r:quit\r")

    captured = capsys.readouterr()
    assert ":generate [N]" in captured.out
    assert captured.out.endswith("VALID\nx\n\nx\nVALID\n")
    assert captured.err == ""


@pytest.mark.parametrize(
    ("full", "alias"),
    [
        (":help", ":h"),
        (":start S", ":s S"),
        (":reload", ":r"),
        (":rules", ":rl"),
        (":tree", ":t"),
        (":quit", ":q"),
    ],
)
def test_command_aliases_match_output_and_session_state(
    grammar_path: Path, full: str, alias: str, capsys: pytest.CaptureFixture[str]
) -> None:
    full_session = _session(grammar_path)
    alias_session = _session(grammar_path)
    full_result = execute_command(full_session, full)
    full_output = capsys.readouterr()
    alias_result = execute_command(alias_session, alias)
    alias_output = capsys.readouterr()
    assert full_result == alias_result
    assert full_output == alias_output
    assert full_session.is_tree_enabled == alias_session.is_tree_enabled
    assert full_session.parser.grammar == alias_session.parser.grammar


@pytest.mark.parametrize(
    "command", [":g 2 -d 100 -m 100 -s 42 -a", ":g -n 2 -d 100 -m 100 -s 42 -a"]
)
def test_interactive_generation_accepts_the_cli_controls_and_caps_depth(
    tmp_path: Path, command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "generation.bnf"
    path.write_text("<S> ::= <Word>\n<Word> ::= /[abc]{3}/\n", encoding="utf-8")
    session = _session(path)
    assert execute_command(
        session, ":generate --count 2 --max-depth 100 --min-depth 100 --seed 42 --all-rules"
    )
    full_output = capsys.readouterr()
    assert execute_command(session, command)
    short_output = capsys.readouterr()
    assert full_output == short_output
    assert short_output.err == ""
    samples = short_output.out.removesuffix("\n").split("\n\n")
    assert len(samples) == 2
    for sample in samples:
        result = session.parser.parse(SourceText(sample))
        assert isinstance(result.tree, RuleNode)
        assert result.tree.name == "S"
        assert len(result.tokens) == 1


def test_prompt_shorthand_works_in_one_live_session(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    grammar_path = tmp_path / "shorthand.bnf"
    grammar_path.write_text('<S> ::= "x"\n', encoding="utf-8")
    _run_interactive(grammar_path, b":h\r:rl\r:t\rx\r:g 2 -d 100 -m 100 -s 42 -a\r:q\r")
    captured = capsys.readouterr()
    assert ":generate [N] [OPTIONS] (:g)" in captured.out
    assert "Parse tree display enabled." in captured.out
    assert "VALID" in captured.out
    assert captured.out.endswith("x\n\nx\n")
    assert captured.err == ""
