"""Earley compilation and full-input parsing behind a BNF-facing API.

This module exclusively owns Lark names, its custom lexer adapter, and backend
exceptions. See ``docs/implementation/completed/parser.md`` for the adapter contract.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from lark import Lark
from lark import Token as LarkToken
from lark import Tree as LarkTree
from lark.common import LexerConf
from lark.exceptions import GrammarError as LarkGrammarError
from lark.exceptions import UnexpectedEOF, UnexpectedToken
from lark.lexer import Lexer, LexerState

from bnf_workbench.diagnostics import Diagnostic, DiagnosticCategory, GrammarError, InputSyntaxError
from bnf_workbench.grammar import (
    GrammarSymbol,
    LexicalRule,
    Literal,
    SyntacticRule,
    ValidatedGrammar,
)
from bnf_workbench.lexer import (
    LexerSpecification,
    LexicalCategory,
    LiteralCategory,
    Token,
    TokenCategory,
    compile_lexer,
    tokenize,
)
from bnf_workbench.source import SourceSpan, SourceText
from bnf_workbench.tree import EpsilonNode, ParseTree, RuleNode, TokenNode

_LEXICAL_START_WRAPPER = "start"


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
class _TokenStream:
    """Immutable source tokens accepted by the private Lark lexer."""

    tokens: tuple[Token, ...]


def _adapter_for(names: ParserNames) -> type[Lexer]:
    """Bind the custom lexer to one parser's terminal names."""

    class TokenStreamLexer(Lexer):
        """Convert preclassified tokens to Lark's token representation."""

        __future_interface__ = 2

        def __init__(self: TokenStreamLexer, lexer_conf: LexerConf) -> None:
            """Accept the configuration required by Lark's custom lexer interface."""

        def lex(
            self: TokenStreamLexer, lexer_state: LexerState, parser_state: object
        ) -> Iterator[LarkToken]:
            """Emit the original token sequence with its source coordinates."""
            stream: object = lexer_state.text
            if not isinstance(stream, _TokenStream):
                raise TypeError("The parser adapter requires pre-tokenized input.")
            for token in stream.tokens:
                start, end = token.span.start, token.span.end
                yield LarkToken(
                    names.terminal_to_internal[token.category],
                    token.lexeme,
                    start_pos=start.offset,
                    line=start.line,
                    column=start.column,
                    end_pos=end.offset,
                    end_line=end.line,
                    end_column=end.column,
                )

    return TokenStreamLexer


def _expected_labels(expected: Iterable[str], names: ParserNames) -> tuple[str, ...]:
    """Display expected terminals in lexical declaration and literal appearance order."""
    expected_names = frozenset(expected)
    return tuple(
        f"<{category.rule_name}>"
        if isinstance(category, LexicalCategory)
        else json.dumps(category.value, ensure_ascii=False)
        for internal, category in names.internal_to_terminal.items()
        if internal in expected_names
    )


def _node_span(node: ParseTree) -> SourceSpan:
    """Return the span of a concrete node, including token leaves."""
    return node.token.span if isinstance(node, TokenNode) else node.span


def _concrete_tree(
    derivation: LarkTree[LarkToken],
    tokens: tuple[Token, ...],
    source: SourceText,
    names: ParserNames,
) -> RuleNode:
    """Convert one derivation in source order without recursing on Python's stack."""
    frames: list[tuple[LarkTree[LarkToken], list[ParseTree]]] = [(derivation, [])]
    token_index = 0
    eof = source.position_at(len(source.text))
    while True:
        branch, children = frames[-1]
        if len(children) < len(branch.children):
            child = branch.children[len(children)]
            if isinstance(child, LarkTree):
                frames.append((child, []))
            else:
                children.append(TokenNode(tokens[token_index]))
                token_index += 1
            continue

        if children:
            span = SourceSpan(source, _node_span(children[0]).start, _node_span(children[-1]).end)
        else:
            anchor = tokens[token_index].span.start if token_index < len(tokens) else eof
            span = SourceSpan(source, anchor, anchor)
            children.append(EpsilonNode(span))
        node = RuleNode(names.internal_to_rule[branch.data], tuple(children), span)
        frames.pop()
        if not frames:
            return node
        frames[-1][1].append(node)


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
        """
        tokens = tokenize(source, self.lexer)
        try:
            derivation = self._backend.parse(_TokenStream(tokens))
        except UnexpectedToken as error:
            offending = next(
                token for token in tokens if token.span.start.offset == error.pos_in_stream
            )
            raise InputSyntaxError(
                Diagnostic(
                    "syntax.unexpected_token",
                    DiagnosticCategory.SYNTAX,
                    "Unexpected token.",
                    span=offending.span,
                    expected=_expected_labels(error.expected, self.names),
                    found=offending.lexeme,
                )
            ) from None
        except UnexpectedEOF as error:
            eof = source.position_at(len(source.text))
            raise InputSyntaxError(
                Diagnostic(
                    "syntax.unexpected_eof",
                    DiagnosticCategory.SYNTAX,
                    "Unexpected end of input.",
                    span=SourceSpan(source, eof, eof),
                    expected=_expected_labels(error.expected, self.names),
                )
            ) from None

        start_symbol = self.grammar.start_symbol
        tree = (
            _concrete_tree(derivation, tokens, source, self.names)
            if start_symbol in self.names.rule_to_internal
            else TokenNode(tokens[0])
        )
        return ParseResult(source, start_symbol, tokens, tree)


def _translate_symbol(symbol: GrammarSymbol, names: ParserNames) -> str:
    """Resolve one grammar symbol to the backend rule or terminal identifier."""
    if isinstance(symbol, Literal):
        return names.terminal_to_internal[LiteralCategory(symbol.value)]
    if symbol.name in names.rule_to_internal:
        return names.rule_to_internal[symbol.name]
    return names.terminal_to_internal[LexicalCategory(symbol.name)]


def translate_grammar(grammar: ValidatedGrammar) -> TranslatedGrammar:
    """Map validated BNF productions to declared terminals and safe rule names.

    The selected lexical start uses a private synthetic root.
    """
    rules = grammar.grammar.rules
    syntactic_rules = tuple(rule for rule in rules if isinstance(rule, SyntacticRule))
    lexical_rules = tuple(rule for rule in rules if isinstance(rule, LexicalRule))
    literal_values = dict.fromkeys(
        symbol.value
        for rule in syntactic_rules
        for alternative in rule.alternatives
        for symbol in alternative.symbols
        if isinstance(symbol, Literal)
    )
    rule_to_internal = {rule.name: f"rule_{index}" for index, rule in enumerate(syntactic_rules)}
    terminal_to_internal: dict[TokenCategory, str] = {
        LexicalCategory(rule.name): f"TOKEN_{index}" for index, rule in enumerate(lexical_rules)
    }
    terminal_to_internal.update(
        (LiteralCategory(value), f"LITERAL_{index}") for index, value in enumerate(literal_values)
    )
    names = ParserNames(
        rule_to_internal=MappingProxyType(rule_to_internal),
        terminal_to_internal=MappingProxyType(terminal_to_internal),
        internal_to_rule=MappingProxyType({name: rule for rule, name in rule_to_internal.items()}),
        internal_to_terminal=MappingProxyType(
            {name: category for category, name in terminal_to_internal.items()}
        ),
    )

    lines: list[str] = []
    for rule in syntactic_rules:
        expansions = dict.fromkeys(
            " ".join(_translate_symbol(symbol, names) for symbol in alternative.symbols)
            for alternative in rule.alternatives
        )
        lines.append(f"{rule_to_internal[rule.name]}: {' | '.join(expansions)}")

    start_name = rule_to_internal.get(grammar.start_symbol)
    if start_name is None:
        start_name = _LEXICAL_START_WRAPPER
        lines.append(f"{start_name}: {terminal_to_internal[LexicalCategory(grammar.start_symbol)]}")
    if terminal_to_internal:
        lines.append(f"%declare {' '.join(terminal_to_internal.values())}")
    return TranslatedGrammar("\n".join(lines), names, start_name)


def compile_parser(grammar: ValidatedGrammar) -> CompiledParser:
    """Build the independent lexer and an Earley parser with a custom adapter.

    Only the adapter converts public Token objects into Lark tokens. Lark's
    contextual and dynamic lexers must not determine token categories.

    Raises:
        GrammarError: For a validated grammar the backend cannot compile.
    """
    lexer = compile_lexer(grammar)
    translated = translate_grammar(grammar)
    try:
        backend = Lark(
            translated.text,
            parser="earley",
            lexer=_adapter_for(translated.names),
            start=translated.start_name,
            ambiguity="resolve",
            keep_all_tokens=True,
            propagate_positions=True,
        )
    except LarkGrammarError:
        start_rule = next(
            rule for rule in grammar.grammar.rules if rule.name == grammar.start_symbol
        )
        raise GrammarError(
            Diagnostic(
                "grammar.parser_compilation",
                DiagnosticCategory.GRAMMAR,
                f"Could not compile a parser for start symbol <{start_rule.name}>.",
                span=start_rule.span,
            )
        ) from None
    return CompiledParser(grammar, lexer, translated.names, backend)
