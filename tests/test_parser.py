"""Exercise the production token stream, Earley parser, and concrete trees."""

from __future__ import annotations

from pathlib import Path
from types import MappingProxyType

import pytest

from bnf_workbench.diagnostics import (
    DiagnosticCategory,
    InputSyntaxError,
    LexicalError,
    format_diagnostic,
)
from bnf_workbench.grammar import validate_grammar
from bnf_workbench.grammar_parser import load_grammar, parse_grammar
from bnf_workbench.lexer import LexicalCategory, LiteralCategory
from bnf_workbench.parser import CompiledParser, compile_parser, translate_grammar
from bnf_workbench.source import SourcePosition, SourceSpan, SourceText
from bnf_workbench.tree import EpsilonNode, ParseTree, RuleNode, TokenNode, format_tree

_EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def _compile(grammar: str, *, start: str | None = None) -> CompiledParser:
    return compile_parser(validate_grammar(parse_grammar(SourceText(grammar)), start_symbol=start))


def _leaves(tree: ParseTree) -> tuple[TokenNode, ...]:
    pending = [tree]
    leaves: list[TokenNode] = []
    while pending:
        node = pending.pop()
        if isinstance(node, RuleNode):
            pending.extend(reversed(node.children))
        elif isinstance(node, TokenNode):
            leaves.append(node)
    return tuple(leaves)


def test_translation_assigns_read_only_bijections_and_deduplicates_expansions() -> None:
    grammar = validate_grammar(
        parse_grammar(
            SourceText(
                "<Lex_Name> ::= /[a-z]+/\n"
                '<Root-Rule> ::= "|" <Lex_Name> <_Tail> | "|" <Lex_Name> <_Tail>\n'
                '<_Tail> ::= E | ε | ")" | "|"\n'
                "<lex_name> ::= /[0-9]+/"
            )
        )
    )
    translated = translate_grammar(grammar)
    names = translated.names
    assert translated.start_name == "rule_0"
    assert names.rule_to_internal == {"Root-Rule": "rule_0", "_Tail": "rule_1"}
    assert names.terminal_to_internal == {
        LexicalCategory("Lex_Name"): "TOKEN_0",
        LexicalCategory("lex_name"): "TOKEN_1",
        LiteralCategory("|"): "LITERAL_0",
        LiteralCategory(")"): "LITERAL_1",
    }
    assert names.internal_to_rule == {value: key for key, value in names.rule_to_internal.items()}
    assert names.internal_to_terminal == {
        value: key for key, value in names.terminal_to_internal.items()
    }
    assert all(
        isinstance(mapping, MappingProxyType)
        for mapping in (
            names.rule_to_internal,
            names.internal_to_rule,
            names.terminal_to_internal,
            names.internal_to_terminal,
        )
    )
    assert translated.text.splitlines() == [
        "rule_0: LITERAL_0 TOKEN_0 rule_1",
        "rule_1:  | LITERAL_1 | LITERAL_0",
        "%declare TOKEN_0 TOKEN_1 LITERAL_0 LITERAL_1",
    ]
    parser = compile_parser(grammar)
    assert format_tree(parser.parse(SourceText("|abc")).tree).splitlines() == [
        "<Root-Rule>",
        '├── "|"',
        "├── <Lex_Name>",
        '│   └── "abc"',
        "└── <_Tail>",
        "    └── ε",
    ]


@pytest.mark.parametrize(
    ("grammar", "text"),
    [
        ('<Root> ::= "(" <Item> ")"\n<Item> ::= /[0-9]+/', "(12)"),
        ('<Root> ::= <Root> "+" <Item> | <Item>\n<Item> ::= /[0-9]+/', "1+2+3"),
        ('<Root> ::= "a" <Root> | "b"', "aab"),
        ('<Root> ::= "a" <Tail> | "b"\n<Tail> ::= "c" <Root>', "acacb"),
        ('<Root> ::= <Root> <Root> | "x"', "xxx"),
        ('<Root> ::= <Cycle> | "x"\n<Cycle> ::= <Root>', "x"),
        ('<Root> ::= "x"\n<Unused> ::= <Unused>', "x"),
    ],
    ids=["ll1", "left", "right", "mutual", "ambiguous", "cycle", "unproductive-unused"],
)
def test_full_derivation_preserves_original_leaves(grammar: str, text: str) -> None:
    source = SourceText(text, "original")
    result = _compile(grammar).parse(source)
    assert result.source is source
    assert result.start_symbol == "Root"
    assert isinstance(result.tree, RuleNode)
    assert result.tree.name == "Root"
    assert result.tree.span == SourceSpan(
        source, source.position_at(0), source.position_at(len(text))
    )
    leaves = _leaves(result.tree)
    assert len(leaves) == len(result.tokens)
    assert all(leaf.token is token for leaf, token in zip(leaves, result.tokens, strict=True))
    assert "".join(token.lexeme for token in result.tokens) == text


def test_deep_left_recursive_tree_retains_each_rule_application() -> None:
    count = 1100
    result = _compile('<Root> ::= <Root> "x" | "x"').parse(SourceText("x" * count))
    node: ParseTree = result.tree
    for length in range(count, 1, -1):
        assert isinstance(node, RuleNode)
        nested, leaf = node.children
        assert isinstance(leaf, TokenNode)
        assert leaf.token is result.tokens[length - 1]
        node = nested
    assert isinstance(node, RuleNode)
    assert node.children == (TokenNode(result.tokens[0]),)


def test_tree_preserves_punctuation_original_names_and_coordinates_after_comment() -> None:
    parser = _compile(
        '<Root-Rule> ::= "if" <_Item> ";"\n'
        r"<_Item> ::= /\w+/"
        "\n"
        r"%ignore /\/\/[^\r\n]*/"
    )
    source = SourceText("// header\r\n\tif café; \r\n", "program")
    result = parser.parse(source)
    assert isinstance(result.tree, RuleNode)
    assert result.tree.span == SourceSpan(
        source, SourcePosition(12, 2, 2), SourcePosition(20, 2, 10)
    )
    assert [(token.category, token.lexeme, token.span.start.column) for token in result.tokens] == [
        (LiteralCategory("if"), "if", 2),
        (LexicalCategory("_Item"), "café", 5),
        (LiteralCategory(";"), ";", 9),
    ]
    assert format_tree(result.tree).splitlines() == [
        "<Root-Rule>",
        '├── "if"',
        "├── <_Item>",
        '│   └── "café"',
        '└── ";"',
    ]


def test_epsilon_children_use_next_token_and_eof_anchors() -> None:
    parser = _compile(
        '<Root> ::= <Empty> "a" <Empty> "b" <Empty>\n'
        "<Empty> ::= E\n"
        r"%ignore /\/\/[^\r\n]*/"
    )
    source = SourceText("  a // gap\r\n\tb // trail\r\n")
    result = parser.parse(source)
    assert isinstance(result.tree, RuleNode)
    assert result.tree.span == SourceSpan(
        source, result.tokens[0].span.start, source.position_at(25)
    )
    assert [token.lexeme for token in result.tokens] == ["a", "b"]
    empty_nodes = result.tree.children[::2]
    anchors = (SourcePosition(2, 1, 3), SourcePosition(13, 2, 2), SourcePosition(25, 3, 1))
    for node, anchor in zip(empty_nodes, anchors, strict=True):
        span = SourceSpan(source, anchor, anchor)
        assert node == RuleNode("Empty", (EpsilonNode(span),), span)


@pytest.mark.parametrize("text", ["", "\r\n // comment\r\n"])
def test_nested_nullable_tree_exists_when_no_tokens_remain(text: str) -> None:
    source = SourceText(text)
    grammar = "<Root> ::= <Empty> <Empty>\n<Empty> ::= ε\n" r"%ignore /\/\/[^\r\n]*/"
    result = _compile(grammar).parse(source)
    eof = source.position_at(len(text))
    span = SourceSpan(source, eof, eof)
    empty = RuleNode("Empty", (EpsilonNode(span),), span)
    assert result.tokens == ()
    assert result.tree == RuleNode("Root", (empty, empty), span)


@pytest.mark.parametrize("start", ["Digit-Name", "<Digit-Name>"])
def test_lexical_start_returns_one_unwrapped_token_and_can_be_reused(start: str) -> None:
    parser = _compile("<Digit-Name> ::= /[0-9]+/", start=start)
    result = parser.parse(SourceText(" 12 \r\n"))
    assert result.start_symbol == "Digit-Name"
    assert result.tree == TokenNode(result.tokens[0])
    assert format_tree(result.tree) == '<Digit-Name>\n└── "12"'
    with pytest.raises(InputSyntaxError) as caught:
        parser.parse(SourceText("12 34"))
    assert caught.value.diagnostic.code == "syntax.unexpected_token"
    assert caught.value.diagnostic.found == "34"
    assert parser.parse(SourceText("56")).tokens[0].lexeme == "56"


def test_explicit_syntactic_start_preserves_name_and_unreachable_token_categories() -> None:
    parser = _compile('<Default> ::= "a"\n<Selected-Rule> ::= "b"', start="<Selected-Rule>")
    result = parser.parse(SourceText("b"))
    assert result.start_symbol == "Selected-Rule"
    assert isinstance(result.tree, RuleNode)
    assert result.tree.name == "Selected-Rule"
    with pytest.raises(InputSyntaxError) as caught:
        parser.parse(SourceText("a"))
    assert caught.value.diagnostic.found == "a"


def test_adapters_for_separate_grammars_keep_their_own_terminal_maps() -> None:
    first = _compile('<Root> ::= "a" "b"')
    second = _compile('<Other> ::= "b" "a"')
    assert first.parse(SourceText("ab")).start_symbol == "Root"
    assert second.parse(SourceText("ba")).start_symbol == "Other"
    assert first.parse(SourceText("ab")).tokens[0].category == LiteralCategory("a")


def test_parser_does_not_change_keyword_classification_to_satisfy_expectations() -> None:
    parser = _compile('<Root> ::= "if" <Identifier>\n<Identifier> ::= /[a-z]+/')
    assert parser.parse(SourceText("if iffy")).tokens[1].category == LexicalCategory("Identifier")
    source = SourceText("if if")
    with pytest.raises(InputSyntaxError) as caught:
        parser.parse(source)
    diagnostic = caught.value.diagnostic
    assert diagnostic.found == "if"
    assert diagnostic.expected == ("<Identifier>",)
    assert diagnostic.span == SourceSpan(source, source.position_at(3), source.position_at(5))


def test_later_lexical_failure_takes_precedence_over_earlier_syntax_failure() -> None:
    parser = _compile('<Root> ::= "if" <Identifier>\n<Identifier> ::= /[a-z]+/')
    source = SourceText("name\r\n @")
    with pytest.raises(LexicalError) as caught:
        parser.parse(source)
    diagnostic = caught.value.diagnostic
    assert diagnostic.code == "lexical.unrecognized"
    assert diagnostic.found == "@"
    assert diagnostic.span == SourceSpan(source, SourcePosition(7, 2, 2), SourcePosition(8, 2, 3))


@pytest.mark.parametrize(
    ("text", "code", "start", "end", "found"),
    [
        (
            "open\r\n ;",
            "syntax.unexpected_token",
            SourcePosition(7, 2, 2),
            SourcePosition(8, 2, 3),
            ";",
        ),
        (
            "open\r\n ",
            "syntax.unexpected_eof",
            SourcePosition(7, 2, 2),
            SourcePosition(7, 2, 2),
            None,
        ),
    ],
)
def test_syntax_failures_use_original_spans_and_stable_expected_labels(
    text: str, code: str, start: SourcePosition, end: SourcePosition, found: str | None
) -> None:
    parser = _compile(
        "<Number-Name> ::= /[0-9]+/\n"
        "<Word_Name> ::= /[a-z]+/\n"
        '<Root> ::= "open" <Value> | "open" <Number-Name>\n'
        '<Value> ::= "(" | <Word_Name> | "[" | <Number-Name>\n'
        '<Inactive> ::= ";"'
    )
    source = SourceText(text, "program")
    with pytest.raises(InputSyntaxError) as caught:
        parser.parse(source)
    diagnostic = caught.value.diagnostic
    assert diagnostic.code == code
    assert diagnostic.category is DiagnosticCategory.SYNTAX
    assert diagnostic.span == SourceSpan(source, start, end)
    assert diagnostic.expected == ("<Number-Name>", "<Word_Name>", '"("', '"["')
    assert diagnostic.found == found
    rendered = format_diagnostic(diagnostic)
    assert rendered.startswith("program:2:2: syntax error")
    assert all(prefix not in rendered for prefix in ("rule_", "TOKEN_", "LITERAL_"))


def test_trailing_tokens_after_a_complete_syntactic_start_are_rejected() -> None:
    parser = _compile('<Root> ::= "(" ")"')
    source = SourceText("() (")
    with pytest.raises(InputSyntaxError) as caught:
        parser.parse(source)
    diagnostic = caught.value.diagnostic
    assert diagnostic.code == "syntax.unexpected_token"
    assert diagnostic.found == "("
    assert diagnostic.span == SourceSpan(source, source.position_at(3), source.position_at(4))


@pytest.fixture
def c_parser() -> CompiledParser:
    return compile_parser(validate_grammar(load_grammar(_EXAMPLES / "simple_c.bnf")))


def test_complete_c_like_program_accepts_and_preserves_the_concrete_tree(
    c_parser: CompiledParser,
) -> None:
    path = _EXAMPLES / "program.c"
    source = SourceText(path.read_bytes().decode("utf-8"), str(path))
    result = c_parser.parse(source)
    assert result.start_symbol == "program"
    assert isinstance(result.tree, RuleNode)
    assert result.tree.name == "program"
    assert tuple(leaf.token for leaf in _leaves(result.tree)) == result.tokens
    assert "Local declaration" not in format_tree(result.tree)
    assert result.tokens[-1].lexeme == "}"
    assert result.tree.span.end == source.position_at(len(source.text))


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("int x = ;", ";"),
        ("intx = 10;", "intx"),
        ("int x = 1 0;", "0"),
        ("int main() {\n    return 10\n}", "}"),
        ("int x = 10", None),
    ],
)
def test_malformed_c_like_program_rejects(
    c_parser: CompiledParser, text: str, found: str | None
) -> None:
    with pytest.raises(InputSyntaxError) as caught:
        c_parser.parse(SourceText(text))
    assert caught.value.diagnostic.found == found
