"""Earley compilation and full-input parsing behind a BNF-facing API.

This module exclusively owns Lark names, its custom lexer adapter, and backend
exceptions. See ``docs/implementation/parser.md`` for the adapter contract.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from lark import Lark

from bnf_workbench.grammar import ValidatedGrammar
from bnf_workbench.lexer import LexerSpecification, Token, TokenCategory
from bnf_workbench.source import SourceText
from bnf_workbench.tree import RuleNode, TokenNode


@dataclass(frozen=True, slots=True)
class ParserNames:
    """Bijective name maps for syntactic rules and terminal categories.

    Mappings are read-only snapshots constructed by the translator. Generated
    identifiers are deterministic ordinal names and never encode user text.
    """

    rule_to_internal: Mapping[str, str]
    terminal_to_internal: Mapping[TokenCategory, str]
    internal_to_rule: Mapping[str, str]
    internal_to_terminal: Mapping[str, TokenCategory]


@dataclass(frozen=True, slots=True)
class TranslatedGrammar:
    """Internal Lark grammar text, symbol mappings, and backend start name."""

    text: str
    names: ParserNames
    start_name: str


@dataclass(frozen=True, slots=True)
class ParseResult:
    """A successful complete parse with its original buffer and token stream.

    Rejection raises an expected exception instead of returning a partial tree.
    A lexical start returns a TokenNode; a syntactic start returns a RuleNode.
    """

    source: SourceText
    start_symbol: str
    tokens: tuple[Token, ...]
    tree: RuleNode | TokenNode


@dataclass(frozen=True, slots=True)
class CompiledParser:
    """A reusable grammar, lexer configuration, and private Earley backend.

    Backend state and generated names do not escape through ParseResult.
    Concurrent parsing on the same instance is outside the initial contract.
    """

    grammar: ValidatedGrammar
    lexer: LexerSpecification
    names: ParserNames
    _backend: Lark = field(repr=False)

    def parse(self: CompiledParser, source: SourceText) -> ParseResult:
        """Tokenize the complete source and derive the complete token stream.

        Raises:
            LexicalError: When any input character cannot be tokenized.
            InputSyntaxError: For unexpected tokens or unexpected EOF.
            NotImplementedError: Until Earley integration is implemented.
        """
        raise NotImplementedError("Earley parsing: docs/implementation/parser.md")


def translate_grammar(grammar: ValidatedGrammar) -> TranslatedGrammar:
    """Map validated BNF productions to declared terminals and safe rule names.

    The selected lexical start uses a private synthetic root. The synthetic
    root must be removed when converting the resulting concrete tree.

    Raises:
        NotImplementedError: Until Lark grammar translation is implemented.
    """
    raise NotImplementedError("Lark translation: docs/implementation/parser.md")


def compile_parser(grammar: ValidatedGrammar) -> CompiledParser:
    """Build the independent lexer and an Earley parser with a custom adapter.

    Only the adapter converts public Token objects into Lark tokens. Lark's
    contextual and dynamic lexers must not determine token categories.

    Raises:
        GrammarError: For a validated grammar the backend cannot compile.
        NotImplementedError: Until parser compilation is implemented.
    """
    raise NotImplementedError("Parser compilation: docs/implementation/parser.md")
