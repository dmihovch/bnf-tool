"""Argument parsing, command dispatch, and Unix exit status ownership.

See ``docs/implementation/cli.md`` for command behavior and implementation status.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from enum import IntEnum
from pathlib import Path
from typing import TextIO

from bnf_workbench import __version__
from bnf_workbench.diagnostics import (
    Diagnostic,
    DiagnosticCategory,
    InputSyntaxError,
    LexicalError,
    OperationalError,
    WorkbenchError,
    format_diagnostic,
)
from bnf_workbench.generator import (
    DEFAULT_COUNT,
    DEFAULT_MAX_DEPTH,
    GenerationOptions,
    generate_inputs,
)
from bnf_workbench.grammar import SyntacticRule, validate_grammar
from bnf_workbench.grammar_parser import load_grammar
from bnf_workbench.parser import CompiledParser, ParseResult, compile_parser
from bnf_workbench.repl import run_repl
from bnf_workbench.source import SourceText
from bnf_workbench.tree import format_tree


class ExitStatus(IntEnum):
    """Stable command exit statuses shared by installed and module entry points."""

    SUCCESS = 0
    INPUT_REJECTED = 1
    INVALID_GRAMMAR_OR_USAGE = 2
    OPERATION_FAILED = 3


class CommandArguments(argparse.Namespace):
    """Typed destinations populated exclusively by build_argument_parser."""

    command: str
    grammar_path: Path
    start_symbol: str | None
    input_path: Path | None
    input_text: str | None
    count: int
    seed: int | None
    max_depth: int


def _positive_integer(value: str) -> int:
    """Parse a positive count or depth with argparse usage-error semantics."""
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("must be a positive integer") from error
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def build_argument_parser() -> argparse.ArgumentParser:
    """Define the four commands and validate mutually exclusive input sources."""
    argument_parser = argparse.ArgumentParser(
        prog="bnf",
        description="Write, validate, test, and generate traditional BNF inputs.",
        epilog="Development scaffold: interactive generation is pending.",
    )
    argument_parser.add_argument("--version", action="version", version=f"bnf {__version__}")
    argument_parser.set_defaults(
        start_symbol=None,
        input_path=None,
        input_text=None,
        count=DEFAULT_COUNT,
        seed=None,
        max_depth=DEFAULT_MAX_DEPTH,
    )
    commands = argument_parser.add_subparsers(dest="command", required=True)
    descriptions: tuple[tuple[str, str], ...] = (
        ("check", "Validate a grammar definition."),
        ("test", "Test a file, a string, stdin, or interactive input."),
        ("generate", "Generate inputs verified against a grammar."),
        ("tree", "Display a concrete parse tree."),
    )
    for command, description in descriptions:
        subcommand = commands.add_parser(command, help=description, description=description)
        subcommand.add_argument("grammar_path", type=Path, metavar="GRAMMAR")
        subcommand.add_argument("--start", dest="start_symbol", metavar="RULE")
        if command in {"test", "tree"}:
            inputs = subcommand.add_mutually_exclusive_group(required=command == "tree")
            inputs.add_argument(
                "input_path", type=Path, nargs="?", metavar="INPUT", help="File, or - for stdin."
            )
            inputs.add_argument("--string", dest="input_text", metavar="TEXT")
        if command == "generate":
            subcommand.add_argument("--count", type=_positive_integer, default=DEFAULT_COUNT)
            subcommand.add_argument("--seed", type=int)
            subcommand.add_argument(
                "--max-depth", type=_positive_integer, default=DEFAULT_MAX_DEPTH
            )
    return argument_parser


def run_check(grammar_path: Path, *, start_symbol: str | None = None) -> ExitStatus:
    """Load and validate one grammar, then print its summary and warnings.

    Raises:
        GrammarError: If the grammar or selected start is invalid.
        OperationalError: If the grammar file cannot be read as UTF-8.
    """
    validated = validate_grammar(load_grammar(grammar_path), start_symbol=start_symbol)
    rules = validated.grammar.rules
    syntactic_count = 0
    production_count = 0
    for rule in rules:
        if isinstance(rule, SyntacticRule):
            syntactic_count += 1
            production_count += len(rule.alternatives)

    print(
        "Grammar valid.\n\n"
        f"Start symbol: <{validated.start_symbol}>\n"
        f"Syntactic rules: {syntactic_count}\n"
        f"Lexical rules: {len(rules) - syntactic_count}\n"
        f"Productions: {production_count}"
    )
    _print_warnings(validated.warnings)
    return ExitStatus.SUCCESS


def _print_warnings(warnings: tuple[Diagnostic, ...]) -> None:
    """Write grammar warnings in declaration order."""
    for warning in warnings:
        print(format_diagnostic(warning), file=sys.stderr)


def _compile_grammar(grammar_path: Path, start_symbol: str | None) -> CompiledParser:
    """Load, validate, and compile a grammar, then emit its warnings."""
    validated = validate_grammar(load_grammar(grammar_path), start_symbol=start_symbol)
    parser = compile_parser(validated)
    _print_warnings(validated.warnings)
    return parser


def _read_source(input_source: Path | str) -> SourceText:
    """Read a file or stdin through EOF, or preserve explicitly supplied text."""
    if isinstance(input_source, str):
        return SourceText(input_source)

    is_stdin = input_source == Path("-")
    source_name = "<stdin>" if is_stdin else str(input_source)
    try:
        if is_stdin:
            text = sys.stdin.read()
        else:
            with input_source.open(encoding="utf-8", newline="") as input_file:
                text = input_file.read()
    except (OSError, UnicodeError) as error:
        description = "stdin" if is_stdin else f"input file {source_name!r}"
        reason = error.strerror if isinstance(error, OSError) else str(error)
        raise OperationalError(
            Diagnostic(
                "operational.read_failed",
                DiagnosticCategory.OPERATIONAL,
                f"Could not read {description}. {reason or error}",
            )
        ) from error
    return SourceText(text, name=source_name)


def _parse_batch(
    grammar_path: Path,
    input_path: Path | None,
    input_text: str | None,
    start_symbol: str | None,
) -> ParseResult | None:
    """Parse one batch source, returning None for invalid direct-handler usage."""
    input_source = input_text if input_text is not None else input_path
    if input_source is None or (input_path is not None and input_text is not None):
        print("bnf: error: specify exactly one input file, -, or --string.", file=sys.stderr)
        return None
    parser = _compile_grammar(grammar_path, start_symbol)
    return parser.parse(_read_source(input_source))


def run_test(
    grammar_path: Path,
    *,
    input_path: Path | None = None,
    input_text: str | None = None,
    start_symbol: str | None = None,
) -> ExitStatus:
    """Test a complete source or open an interactive session.

    A Path of '-' selects stdin. An empty input_text is a supplied empty input.

    Raises:
        GrammarError: If the grammar or selected start is invalid.
        OperationalError: If a file or stdin cannot be read.
    """
    if input_path is None and input_text is None:
        run_repl(grammar_path, start_symbol=start_symbol)
        return ExitStatus.SUCCESS
    try:
        result = _parse_batch(grammar_path, input_path, input_text, start_symbol)
    except (LexicalError, InputSyntaxError) as error:
        print("INVALID")
        print(format_diagnostic(error.diagnostic), file=sys.stderr)
        return ExitStatus.INPUT_REJECTED
    if result is None:
        return ExitStatus.INVALID_GRAMMAR_OR_USAGE
    print("VALID")
    return ExitStatus.SUCCESS


def run_generate(
    grammar_path: Path,
    options: GenerationOptions,
    *,
    start_symbol: str | None = None,
) -> ExitStatus:
    """Write the complete verified batch, separated by blank lines.

    Raises:
        GrammarError: If the grammar or selected start is invalid.
        OperationalError: If the grammar file cannot be read.
        GenerationError: If the whole batch cannot be verified.
    """
    parser = _compile_grammar(grammar_path, start_symbol)
    batch = generate_inputs(parser, options)
    print("\n\n".join(batch))
    return ExitStatus.SUCCESS


def run_tree(
    grammar_path: Path,
    *,
    input_path: Path | None = None,
    input_text: str | None = None,
    start_symbol: str | None = None,
) -> ExitStatus:
    """Parse exactly one file, string, or stdin buffer and print its tree.

    Raises:
        GrammarError: If the grammar or selected start is invalid.
        OperationalError: If a file or stdin cannot be read.
    """
    try:
        result = _parse_batch(grammar_path, input_path, input_text, start_symbol)
    except (LexicalError, InputSyntaxError) as error:
        print(format_diagnostic(error.diagnostic), file=sys.stderr)
        return ExitStatus.INPUT_REJECTED
    if result is None:
        return ExitStatus.INVALID_GRAMMAR_OR_USAGE
    print(format_tree(result.tree))
    return ExitStatus.SUCCESS


def _dispatch(arguments: Sequence[str] | None) -> ExitStatus:
    """Dispatch parsed arguments and present structured workbench errors."""
    parsed_arguments = CommandArguments()
    build_argument_parser().parse_args(arguments, namespace=parsed_arguments)
    try:
        match parsed_arguments.command:
            case "check":
                return run_check(
                    parsed_arguments.grammar_path, start_symbol=parsed_arguments.start_symbol
                )
            case "test":
                return run_test(
                    parsed_arguments.grammar_path,
                    input_path=parsed_arguments.input_path,
                    input_text=parsed_arguments.input_text,
                    start_symbol=parsed_arguments.start_symbol,
                )
            case "generate":
                options = GenerationOptions(
                    count=parsed_arguments.count,
                    max_depth=parsed_arguments.max_depth,
                    seed=parsed_arguments.seed,
                )
                return run_generate(
                    parsed_arguments.grammar_path,
                    options,
                    start_symbol=parsed_arguments.start_symbol,
                )
            case "tree":
                return run_tree(
                    parsed_arguments.grammar_path,
                    input_path=parsed_arguments.input_path,
                    input_text=parsed_arguments.input_text,
                    start_symbol=parsed_arguments.start_symbol,
                )
            case _:
                raise AssertionError("Argparse accepted an unknown command.")
    except NotImplementedError as error:
        print(f"bnf: {error}", file=sys.stderr)
        return ExitStatus.OPERATION_FAILED
    except WorkbenchError as error:
        print(format_diagnostic(error.diagnostic), file=sys.stderr)
        match error.diagnostic.category:
            case DiagnosticCategory.GRAMMAR:
                return ExitStatus.INVALID_GRAMMAR_OR_USAGE
            case DiagnosticCategory.LEXICAL | DiagnosticCategory.SYNTAX:
                return ExitStatus.INPUT_REJECTED
            case _:
                return ExitStatus.OPERATION_FAILED


def _discard_stream_output(stream: TextIO) -> None:
    """Prevent interpreter shutdown from retrying a failed output stream."""
    with open(os.devnull, "wb") as sink:
        os.dup2(sink.fileno(), stream.fileno())


def _flush_output() -> None:
    """Flush both process streams and retain the first write failure."""
    failure: OSError | None = None
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except OSError as error:
            _discard_stream_output(stream)
            if failure is None:
                failure = error
    if failure is not None:
        raise failure


def main(arguments: Sequence[str] | None = None) -> int:
    """Run one CLI command with stable statuses for Unix interruptions.

    Argparse raises SystemExit for help, version, and invalid usage. Keyboard
    interrupts outside the prompt editor and output failures return status 3.
    """
    try:
        try:
            return _dispatch(arguments)
        finally:
            _flush_output()
    except BrokenPipeError:
        return ExitStatus.OPERATION_FAILED
    except (KeyboardInterrupt, OSError, UnicodeError) as error:
        message = (
            "Interrupted."
            if isinstance(error, KeyboardInterrupt)
            else f"Could not write command output. {error}"
        )
        try:
            print(f"operational error: {message}", file=sys.stderr, flush=True)
        except OSError:
            _discard_stream_output(sys.stderr)
        return ExitStatus.OPERATION_FAILED
