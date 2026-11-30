"""Interactive session state and transactional grammar-reload boundaries.

Terminal editing belongs here; grammar interpretation remains in domain modules.
See ``docs/implementation/completed/repl.md`` for stale-revision and submission behavior.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from prompt_toolkit import PromptSession
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.key_binding import KeyBindings, KeyPressEvent

from bnf_workbench.arguments import GenerationArguments, add_generation_arguments
from bnf_workbench.diagnostics import (
    Diagnostic,
    DiagnosticCategory,
    GenerationError,
    GrammarError,
    InputSyntaxError,
    LexicalError,
    OperationalError,
    format_diagnostic,
)
from bnf_workbench.generator import DEFAULT_MAX_DEPTH, GenerationOptions, generate_inputs
from bnf_workbench.grammar import Grammar, validate_grammar
from bnf_workbench.grammar_parser import parse_grammar
from bnf_workbench.parser import CompiledParser, compile_parser
from bnf_workbench.source import SourceText
from bnf_workbench.tree import format_tree

_HELP = f"""Enter submits the buffer. Alt+Enter inserts a newline.
Ctrl+C discards the edit. Ctrl+D exits.
:help (:h)        Show commands and key bindings.
:start (:s) RULE  Select a start rule from the current grammar file.
:reload (:r)      Reload the grammar file.
:rules (:rl)      List the active grammar's rules.
:tree (:t)        Toggle concrete parse tree display.
:generate [N] [OPTIONS] (:g)  Generate verified inputs; default count: one.
  -n, --count N      Number of cases.
  -d, --max-depth N  Maximum rule depth (default: {DEFAULT_MAX_DEPTH}).
  -m, --min-depth N  Minimum depth, capped at the deepest possible derivation.
  -s, --seed N       Reproduce a batch.
  -a, --all-rules    Cover every rule with visible text in each case.
:quit (:q)        Exit the session."""
_COMMAND_ALIASES = {
    ":h": ":help",
    ":s": ":start",
    ":r": ":reload",
    ":rl": ":rules",
    ":t": ":tree",
    ":g": ":generate",
    ":q": ":quit",
}
_START_FAILURES = {"grammar.invalid_start", "grammar.nonproductive_start"}


@dataclass(slots=True)
class SessionState:
    """Mutable state owned by one interactive session.

    Attributes:
        grammar_path: Grammar file read for manual and automatic reloads.
        parser: Last successfully compiled grammar and selected start symbol.
        grammar_digest: SHA-256 digest of the bytes that produced parser.
        is_tree_enabled: Whether successful submissions display their trees.
    """

    grammar_path: Path
    parser: CompiledParser
    grammar_digest: bytes
    is_tree_enabled: bool = False


@dataclass(frozen=True, slots=True)
class ReloadResult:
    """Whether the on-disk revision can be used for the current submission.

    A rejected revision sets is_current and was_reloaded to False and carries
    one diagnostic. SessionState retains the last valid parser and digest.
    """

    is_current: bool
    was_reloaded: bool
    diagnostic: Diagnostic | None = None


def _read_grammar_bytes(path: Path) -> bytes:
    """Capture one on-disk grammar revision."""
    try:
        return path.read_bytes()
    except OSError as error:
        raise OperationalError(
            Diagnostic(
                "operational.read_failed",
                DiagnosticCategory.OPERATIONAL,
                f"Could not read grammar file {str(path)!r}. {error.strerror or error}",
            )
        ) from error


def _parse_grammar_bytes(path: Path, contents: bytes) -> Grammar:
    """Decode and parse the exact snapshot with its original line endings."""
    try:
        text = contents.decode("utf-8")
    except UnicodeDecodeError as error:
        raise OperationalError(
            Diagnostic(
                "operational.read_failed",
                DiagnosticCategory.OPERATIONAL,
                f"Could not read grammar file {str(path)!r}. {error}",
            )
        ) from error
    return parse_grammar(SourceText(text, name=str(path)))


def _select_snapshot(path: Path, start_symbol: str | None) -> tuple[CompiledParser, bytes]:
    """Compile the requested start and return the digest of the same revision."""
    contents = _read_grammar_bytes(path)
    grammar = _parse_grammar_bytes(path, contents)
    parser = compile_parser(validate_grammar(grammar, start_symbol=start_symbol))
    return parser, sha256(contents).digest()


def reload_grammar(session: SessionState, *, force: bool = False) -> ReloadResult:
    """Compare file contents and replace session state only after compilation.

    An unchanged valid revision returns is_current=True, was_reloaded=False.
    Invalid or unreadable revisions return a diagnostic without replacing the
    active parser. The caller must skip input testing when is_current=False.
    """
    try:
        contents = _read_grammar_bytes(session.grammar_path)
        digest = sha256(contents).digest()
        if digest == session.grammar_digest and not force:
            return ReloadResult(is_current=True, was_reloaded=False)

        grammar = _parse_grammar_bytes(session.grammar_path, contents)
        try:
            validated = validate_grammar(grammar, start_symbol=session.parser.grammar.start_symbol)
        except GrammarError as error:
            if error.diagnostic.code not in _START_FAILURES:
                raise
            validated = validate_grammar(grammar)
        parser = compile_parser(validated)
    except (GrammarError, OperationalError) as error:
        return ReloadResult(is_current=False, was_reloaded=False, diagnostic=error.diagnostic)

    session.parser, session.grammar_digest = parser, digest
    return ReloadResult(is_current=True, was_reloaded=True)


def _print_warnings(parser: CompiledParser) -> None:
    """Write warnings for the selected start in declaration order."""
    for warning in parser.grammar.warnings:
        print(format_diagnostic(warning), file=sys.stderr)


def _refresh_session(session: SessionState, *, force: bool = False) -> ReloadResult:
    """Check disk state and report the diagnostic or newly committed parser."""
    previous_start = session.parser.grammar.start_symbol
    result = reload_grammar(session, force=force)
    if result.diagnostic is not None:
        print(format_diagnostic(result.diagnostic), file=sys.stderr)
    if result.was_reloaded:
        print("Grammar reloaded.")
        new_start = session.parser.grammar.start_symbol
        if new_start != previous_start:
            print(f"Start symbol: <{new_start}>")
        _print_warnings(session.parser)
    return result


def _generate_submission(session: SessionState, arguments: list[str]) -> None:
    """Generate a complete batch from the current grammar revision."""
    try:
        argument_parser = argparse.ArgumentParser(
            add_help=False, exit_on_error=False, allow_abbrev=False
        )
        add_generation_arguments(argument_parser, positional_count=True)
        parsed, unknown = argument_parser.parse_known_args(
            arguments, namespace=GenerationArguments()
        )
        if unknown:
            raise ValueError
        options = GenerationOptions(
            count=parsed.positional_count if parsed.positional_count is not None else parsed.count,
            max_depth=parsed.max_depth,
            min_depth=parsed.min_depth,
            seed=parsed.seed,
            all_rules=parsed.all_rules,
        )
    except (argparse.ArgumentError, ValueError):
        print(
            "Usage: :generate [N] [-n N] [-d N] [-m N] [-s N] [-a] "
            "(counts and depths must be positive integers).",
            file=sys.stderr,
        )
        return

    result = _refresh_session(session)
    if not result.is_current:
        print("Generation skipped because the grammar file could not be loaded.", file=sys.stderr)
        return
    if not result.was_reloaded:
        _print_warnings(session.parser)
    try:
        generated = generate_inputs(session.parser, options)
    except GenerationError as error:
        print(format_diagnostic(error.diagnostic), file=sys.stderr)
        return
    print("\n\n".join(generated))


def execute_command(session: SessionState, command: str) -> bool:
    """Execute a colon command and return whether the session should continue.

    Only :quit returns False. Invalid commands emit a diagnostic and preserve
    usable session state. Source submissions must not call this function.
    """
    parts = command.split()
    if parts:
        parts[0] = _COMMAND_ALIASES.get(parts[0], parts[0])
    match parts:
        case [":quit"]:
            return False
        case [":help"]:
            print(_HELP)
        case [":start", start_symbol]:
            try:
                parser, digest = _select_snapshot(session.grammar_path, start_symbol)
            except (GrammarError, OperationalError) as error:
                print(format_diagnostic(error.diagnostic), file=sys.stderr)
            else:
                session.parser, session.grammar_digest = parser, digest
                print(f"Start symbol: <{parser.grammar.start_symbol}>")
                _print_warnings(parser)
        case [":reload"]:
            _refresh_session(session, force=True)
        case [":rules"]:
            for rule in session.parser.grammar.grammar.rules:
                print(f"<{rule.name}>")
        case [":tree"]:
            session.is_tree_enabled = not session.is_tree_enabled
            preference = "enabled" if session.is_tree_enabled else "disabled"
            print(f"Parse tree display {preference}.")
        case [":generate", *arguments]:
            _generate_submission(session, arguments)
        case [":start", *_]:
            print("Usage: :start RULE", file=sys.stderr)
        case [name, *_] if name in {":help", ":reload", ":rules", ":tree", ":quit"}:
            print(f"Usage: {name}", file=sys.stderr)
        case _:
            print("Unknown command. Type :help for available commands.", file=sys.stderr)
    return True


def _test_submission(session: SessionState, text: str) -> None:
    """Test against a current grammar revision and display the result."""
    if not _refresh_session(session).is_current:
        print("Input was not tested because the grammar file could not be loaded.", file=sys.stderr)
        return
    try:
        result = session.parser.parse(SourceText(text, name="<interactive>"))
    except (LexicalError, InputSyntaxError) as error:
        print("INVALID")
        print(format_diagnostic(error.diagnostic), file=sys.stderr)
        return
    print("VALID")
    if session.is_tree_enabled:
        print(format_tree(result.tree))


def _editing_bindings() -> KeyBindings:
    """Bind submission, multiline insertion, and EOF in the prompt editor."""
    bindings = KeyBindings()

    @bindings.add("enter")
    def submit(event: KeyPressEvent) -> None:
        """Accept the full buffer, including an empty one."""
        event.current_buffer.validate_and_handle()

    @bindings.add("escape", "enter")
    def insert_newline(event: KeyPressEvent) -> None:
        """Insert a newline without submitting the buffer."""
        event.current_buffer.insert_text("\n")

    @bindings.add("c-d")
    def exit_prompt(event: KeyPressEvent) -> None:
        """Exit on Ctrl+D even with an edit in progress."""
        event.app.exit(exception=EOFError())

    return bindings


def run_repl(grammar_path: Path, *, start_symbol: str | None = None) -> None:
    """Load a grammar and run a Prompt Toolkit session until quit or EOF.

    Enter submits one buffer; Alt+Enter inserts a newline. Ctrl+C discards the
    current edit and continues. Every source submission first checks reload
    status. Initial grammar and operational failures propagate to the CLI.

    Raises:
        GrammarError: If the initial grammar or selected start is invalid.
        OperationalError: If the initial file or terminal cannot be read.
    """
    parser, digest = _select_snapshot(grammar_path, start_symbol)
    session = SessionState(grammar_path, parser, digest)
    print(f"BNF Workbench\nGrammar: {grammar_path}\nStart symbol: <{parser.grammar.start_symbol}>")
    print("Type :help for available commands.")
    _print_warnings(parser)
    try:
        prompt = PromptSession[str](
            multiline=True, key_bindings=_editing_bindings(), history=InMemoryHistory()
        )
        while True:
            try:
                text = prompt.prompt("> ")
            except KeyboardInterrupt:
                continue
            except EOFError:
                return
            if text.lstrip().startswith(":"):
                if not execute_command(session, text):
                    return
            else:
                _test_submission(session, text)
    except BrokenPipeError:
        raise
    except (OSError, UnicodeError) as error:
        raise OperationalError(
            Diagnostic(
                "operational.terminal_failed",
                DiagnosticCategory.OPERATIONAL,
                f"Could not use the interactive terminal. {error}",
            )
        ) from error
