"""Structured diagnostics and expected failures without terminal side effects.

Only presentation boundaries print diagnostics or choose process exit statuses.
See ``docs/implementation/completed/diagnostics.md`` for formatting and exception policy.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from bnf_workbench.source import SourceSpan

_TAB_STOP = 4


class DiagnosticCategory(StrEnum):
    """The stage responsible for a user-visible failure."""

    GRAMMAR = "grammar"
    LEXICAL = "lexical"
    SYNTAX = "syntax"
    GENERATION = "generation"
    OPERATIONAL = "operational"


class Severity(StrEnum):
    """Whether a diagnostic prevents the requested operation."""

    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True, slots=True)
class Diagnostic:
    """A failure or warning expressed entirely in user-facing terminology.

    Attributes:
        code: Stable dotted identifier, such as ``grammar.undefined_symbol``.
        category: Processing stage responsible for the diagnostic.
        message: Explanation without a filename prefix or trailing newline.
        severity: Error by default; warnings accompany validated grammars.
        span: Relevant source interval, or None for failures without text.
        expected: Display labels such as ``<integer>`` or ``";"``.
        found: Raw lexeme or character, or None for EOF or a non-input error.
    """

    code: str
    category: DiagnosticCategory
    message: str
    severity: Severity = Severity.ERROR
    span: SourceSpan | None = None
    expected: tuple[str, ...] = ()
    found: str | None = None


class WorkbenchError(Exception):
    """Base class for expected domain failures carrying one diagnostic."""

    diagnostic: Diagnostic

    def __init__(self: WorkbenchError, diagnostic: Diagnostic) -> None:
        """Retain the diagnostic and expose its message as exception text."""
        self.diagnostic = diagnostic
        super().__init__(diagnostic.message)


class GrammarError(WorkbenchError):
    """A malformed or invalid user grammar."""


class LexicalError(WorkbenchError):
    """An input position with no valid advancing lexical match."""


class InputSyntaxError(WorkbenchError):
    """A token stream that cannot be fully derived from the selected start."""


class GenerationError(WorkbenchError):
    """A generation request that cannot complete within finite limits."""


class OperationalError(WorkbenchError):
    """An expected filesystem, encoding, or terminal operation failure."""


def _escape_character(character: str) -> str:
    """Keep printable characters and show nonprintable characters as escapes."""
    return character if character.isprintable() else ascii(character)[1:-1]


def _escape_text(text: str) -> str:
    """Make untrusted text safe to display on a single line."""
    if text.isprintable():
        return text
    return "".join(_escape_character(character) for character in text)


def _format_source_context(span: SourceSpan) -> tuple[str, str]:
    """Return the first source line and its aligned caret underline."""
    source_line = span.source.line_text(span.start.line)
    start_column = span.start.column - 1
    end_column = span.end.column - 1 if span.start.line == span.end.line else len(source_line)
    displayed_characters: list[str] = []
    display_column = 0
    caret_indent = 0
    caret_width = 0
    for column, character in enumerate(source_line):
        if character == "\t":
            displayed = " " * (_TAB_STOP - display_column % _TAB_STOP)
        else:
            displayed = _escape_character(character)
        displayed_characters.append(displayed)
        display_column += len(displayed)
        if column < start_column:
            caret_indent = display_column
        elif column < end_column:
            caret_width = display_column - caret_indent

    return "".join(displayed_characters), " " * caret_indent + "^" * max(1, caret_width)


def format_diagnostic(diagnostic: Diagnostic) -> str:
    """Render plain text with optional source context and no trailing newline."""
    heading = f"{diagnostic.category} {diagnostic.severity}: {_escape_text(diagnostic.message)}"
    if diagnostic.span is None:
        lines = [heading]
    else:
        span = diagnostic.span
        source_name = _escape_text(span.source.name)
        location = f"{source_name}:{span.start.line}:{span.start.column}"
        lines = [f"{location}: {heading}", "", *_format_source_context(span)]

    if diagnostic.expected:
        labels = ", ".join(_escape_text(label) for label in dict.fromkeys(diagnostic.expected))
        lines.append(f"Expected: {labels}")
    if diagnostic.found is not None:
        quoted = diagnostic.found.replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'Found: "{_escape_text(quoted)}"')
    elif diagnostic.category is DiagnosticCategory.SYNTAX:
        lines.append("Found: end of input")

    return "\n".join(lines)
