"""Deterministic, parser-independent input tokenization.

Categories contain original BNF identities, never generated Lark names.
See ``docs/implementation/completed/lexer.md`` for matching and ignored-input precedence.
"""

from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from typing import TypeAlias

from bnf_workbench.diagnostics import Diagnostic, DiagnosticCategory, GrammarError, LexicalError
from bnf_workbench.grammar import (
    LexicalRule,
    Literal,
    RegexPattern,
    ValidatedGrammar,
    WhitespaceMode,
)
from bnf_workbench.source import SourceSpan, SourceText

_AUTOMATIC_WHITESPACE = re.compile(r"[ \t\r\n]+")


@dataclass(frozen=True, slots=True)
class LiteralCategory:
    """Identity of a literal token, shared across equal decoded terminals."""

    value: str


@dataclass(frozen=True, slots=True)
class LexicalCategory:
    """Identity of a named regex token, preserving original rule case."""

    rule_name: str


TokenCategory: TypeAlias = LiteralCategory | LexicalCategory


@dataclass(frozen=True, slots=True)
class Token:
    """A category, unchanged matched lexeme, and exact input source interval."""

    category: TokenCategory
    lexeme: str
    span: SourceSpan


@dataclass(frozen=True, slots=True)
class CompiledLexicalRule:
    """One compiled Python regex and its original lexical rule name."""

    name: str
    pattern: re.Pattern[str]


@dataclass(frozen=True, slots=True)
class LexerSpecification:
    """Reusable lexer configuration independent of the selected parse state.

    Literal values are unique in first-appearance order. Lexical rules and
    ignored patterns retain declaration order. Compiled patterns have no
    implicit flags; users can specify inline flags inside their expressions.
    """

    literal_values: tuple[str, ...]
    lexical_rules: tuple[CompiledLexicalRule, ...]
    ignored_patterns: tuple[re.Pattern[str], ...]
    whitespace: WhitespaceMode


def _compile_pattern(pattern: RegexPattern) -> re.Pattern[str]:
    """Compile one expression and retain its grammar span on failure."""
    try:
        return re.compile(pattern.expression)
    except (re.error, OverflowError, RecursionError, ValueError) as error:
        raise GrammarError(
            Diagnostic(
                "grammar.invalid_regex",
                DiagnosticCategory.GRAMMAR,
                f"Invalid regex. {error}",
                span=pattern.span,
            )
        ) from None


def compile_lexer(grammar: ValidatedGrammar) -> LexerSpecification:
    """Collect literals and compile lexical and ignored regex definitions once.

    All declared rules participate, independent of the selected start symbol.

    Raises:
        GrammarError: If a regex fails compilation.
    """
    original = grammar.grammar
    literal_values = dict.fromkeys(
        symbol.value
        for rule in original.rules
        if not isinstance(rule, LexicalRule)
        for alternative in rule.alternatives
        for symbol in alternative.symbols
        if isinstance(symbol, Literal)
    )
    with warnings.catch_warnings():
        # A pattern evicted from the regex cache can warn again after validation.
        warnings.simplefilter("ignore", FutureWarning)
        warnings.simplefilter("ignore", DeprecationWarning)
        lexical_rules = tuple(
            CompiledLexicalRule(rule.name, _compile_pattern(rule.pattern))
            for rule in original.rules
            if isinstance(rule, LexicalRule)
        )
        ignored_patterns = tuple(_compile_pattern(pattern) for pattern in original.ignored_patterns)

    return LexerSpecification(
        tuple(literal_values), lexical_rules, ignored_patterns, original.whitespace
    )


def _regex_match_end(
    pattern: re.Pattern[str], source: SourceText, offset: int, definition: str | int
) -> int:
    """Return the match end or original offset, rejecting an empty match.

    The definition is a lexical rule name or a one-based ignore directive index.
    """
    match = pattern.match(source.text, offset)
    if match is None:
        return offset
    end = match.end()
    if end == offset:
        label = (
            f"Lexical rule <{definition}>"
            if isinstance(definition, str)
            else f"%ignore directive {definition} ({pattern.pattern!r})"
        )
        position = source.position_at(offset)
        raise LexicalError(
            Diagnostic(
                "lexical.zero_length_match",
                DiagnosticCategory.LEXICAL,
                f"{label} matched without consuming input.",
                span=SourceSpan(source, position, position),
                found=source.text[offset : offset + 1] or None,
            )
        )
    return end


def _read_token(source: SourceText, specification: LexerSpecification, offset: int) -> Token:
    """Select the winning literal or regex at a token boundary."""
    category: TokenCategory | None = None
    best_end = offset
    for value in specification.literal_values:
        literal_end = offset + len(value)
        if literal_end > best_end and source.text.startswith(value, offset):
            best_end = literal_end
            category = LiteralCategory(value)

    # Strictly longer matches preserve literal precedence and declaration order.
    for rule in specification.lexical_rules:
        regex_end = _regex_match_end(rule.pattern, source, offset, rule.name)
        if regex_end > best_end:
            best_end = regex_end
            category = LexicalCategory(rule.name)

    start = source.position_at(offset)
    if category is None:
        raise LexicalError(
            Diagnostic(
                "lexical.unrecognized",
                DiagnosticCategory.LEXICAL,
                "Unrecognized input character.",
                span=SourceSpan(source, start, source.position_at(offset + 1)),
                found=source.text[offset],
            )
        )
    return Token(
        category,
        source.text[offset:best_end],
        SourceSpan(source, start, source.position_at(best_end)),
    )


def tokenize(source: SourceText, specification: LexerSpecification) -> tuple[Token, ...]:
    """Tokenize the complete original buffer or raise one lexical error.

    Returned tokens exclude ignored input and retain half-open source spans.
    No parser state or expected-token set participates in token selection.
    This eager boundary guarantees lexical validation before syntactic parsing.

    Raises:
        LexicalError: For an unrecognized character or zero-length match.
    """
    tokens: list[Token] = []
    offset = 0
    while True:
        ignored_end = max(
            (
                _regex_match_end(pattern, source, offset, index)
                for index, pattern in enumerate(specification.ignored_patterns, start=1)
            ),
            default=offset,
        )
        if ignored_end > offset:
            offset = ignored_end
            continue
        if offset == len(source.text):
            return tuple(tokens)
        if specification.whitespace is WhitespaceMode.IGNORE:
            whitespace = _AUTOMATIC_WHITESPACE.match(source.text, offset)
            if whitespace is not None:
                offset = whitespace.end()
                continue

        token = _read_token(source, specification, offset)
        tokens.append(token)
        offset = token.span.end.offset
