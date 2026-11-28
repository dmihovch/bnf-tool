"""Deterministic, parser-independent input tokenization contracts.

Categories contain original BNF identities, never generated Lark names.
See ``docs/implementation/lexer.md`` for matching and ignored-input precedence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TypeAlias

from bnf_workbench.grammar import ValidatedGrammar, WhitespaceMode
from bnf_workbench.source import SourceSpan, SourceText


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


def compile_lexer(grammar: ValidatedGrammar) -> LexerSpecification:
    """Collect literals and compile lexical and ignored regex definitions once.

    Raises:
        GrammarError: If a regex fails compilation or violates progress rules.
        NotImplementedError: Until lexer compilation is implemented.
    """
    raise NotImplementedError("Lexer compilation: docs/implementation/lexer.md")


def tokenize(source: SourceText, specification: LexerSpecification) -> tuple[Token, ...]:
    """Tokenize the complete original buffer or raise one lexical error.

    Returned tokens exclude ignored input and retain half-open source spans.
    No parser state or expected-token set participates in token selection.
    This eager boundary guarantees lexical validation before syntactic parsing.

    Raises:
        LexicalError: For an unrecognized character or zero-length match.
        NotImplementedError: Until deterministic tokenization is implemented.
    """
    raise NotImplementedError("Input tokenization: docs/implementation/lexer.md")
