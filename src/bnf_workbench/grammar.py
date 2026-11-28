"""Shared, backend-independent BNF representation and validation boundary.

Declaration order is preserved in tuples. Empty alternative symbol tuples
represent explicit epsilon. All rule names are bare original BNF names.
See ``docs/implementation/grammar.md`` for invariants and depth semantics.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TypeAlias

from bnf_workbench.diagnostics import Diagnostic
from bnf_workbench.source import SourceSpan, SourceText


class WhitespaceMode(StrEnum):
    """Whether the input lexer automatically skips space, tab, CR, and LF."""

    IGNORE = "ignore"
    SIGNIFICANT = "significant"


@dataclass(frozen=True, slots=True)
class SymbolReference:
    """A named reference resolved to a syntactic or lexical rule at validation."""

    name: str
    span: SourceSpan


@dataclass(frozen=True, slots=True)
class Literal:
    """A decoded, nonempty quoted terminal with its grammar source interval."""

    value: str
    span: SourceSpan


GrammarSymbol: TypeAlias = SymbolReference | Literal


@dataclass(frozen=True, slots=True)
class Alternative:
    """An ordered symbol sequence; an empty tuple represents explicit epsilon."""

    symbols: tuple[GrammarSymbol, ...]
    span: SourceSpan


@dataclass(frozen=True, slots=True)
class RegexPattern:
    r"""A Python regular expression after removing only BNF slash delimiters.

    The frontend converts delimiter escape ``\/`` to ``/`` while preserving
    other regular-expression escapes. The span includes the delimiters.
    """

    expression: str
    span: SourceSpan


@dataclass(frozen=True, slots=True)
class SyntacticRule:
    """One unique named BNF definition with one or more alternatives."""

    name: str
    alternatives: tuple[Alternative, ...]
    span: SourceSpan


@dataclass(frozen=True, slots=True)
class LexicalRule:
    """One unique named rule whose entire definition is one regex literal."""

    name: str
    pattern: RegexPattern
    span: SourceSpan


Rule: TypeAlias = SyntacticRule | LexicalRule


@dataclass(frozen=True, slots=True)
class Grammar:
    """A parsed grammar that has not yet passed semantic validation.

    Attributes:
        source: Original grammar buffer retained for diagnostics.
        rules: Both rule kinds in their original declaration order.
        whitespace: Automatic whitespace policy; defaults to ignore.
        ignored_patterns: Input patterns in directive declaration order.
    """

    source: SourceText
    rules: tuple[Rule, ...]
    whitespace: WhitespaceMode = WhitespaceMode.IGNORE
    ignored_patterns: tuple[RegexPattern, ...] = ()


@dataclass(frozen=True, slots=True)
class RuleAnalysis:
    """Fixed-point facts for one rule in declaration order.

    ``minimum_depth`` is None for an unproductive rule. A lexical rule or a
    syntactic rule deriving only literals or epsilon has minimum depth one.
    A rule is nullable exactly when it derives no parser-visible tokens.
    """

    name: str
    is_nullable: bool
    minimum_depth: int | None


@dataclass(frozen=True, slots=True)
class ValidatedGrammar:
    """A grammar validated for one selected start symbol.

    Only ``validate_grammar`` should construct this record in application code.
    Changing the selected start requires validation again. Consumers reuse the
    analysis instead of independently interpreting rule semantics.
    """

    grammar: Grammar
    start_symbol: str
    analysis: tuple[RuleAnalysis, ...]
    warnings: tuple[Diagnostic, ...] = ()


def validate_grammar(grammar: Grammar, *, start_symbol: str | None = None) -> ValidatedGrammar:
    """Validate definitions, regex progress, references, and start productivity.

    Args:
        grammar: Parsed grammar with original declaration order and spans.
        start_symbol: Bare or angle-bracketed rule name. None selects the first
            syntactic rule, regardless of preceding lexical definitions.

    Returns:
        Validation facts and warnings for the normalized selected start.

    Raises:
        GrammarError: For invalid definitions or a nonproductive start.
        NotImplementedError: Until grammar validation is implemented.
    """
    raise NotImplementedError("Grammar validation: docs/implementation/grammar.md")
