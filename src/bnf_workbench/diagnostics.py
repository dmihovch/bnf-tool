"""Structured diagnostics and expected failures without terminal side effects.

Only presentation boundaries print diagnostics or choose process exit statuses.
See ``docs/implementation/diagnostics.md`` for formatting and exception policy.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from bnf_workbench.source import SourceSpan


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


def format_diagnostic(diagnostic: Diagnostic) -> str:
    """Render a diagnostic with source context, without a trailing newline.

    The formatter returns plain text and performs no stream writes. See the
    module guide for tab alignment, EOF carets, and expected-token ordering.

    Raises:
        NotImplementedError: Until diagnostic rendering is implemented.
    """
    raise NotImplementedError("Diagnostic rendering: docs/implementation/diagnostics.md")
