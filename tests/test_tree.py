import sys
from copy import deepcopy

import pytest

from bnf_workbench.lexer import LexicalCategory, LiteralCategory, Token
from bnf_workbench.source import SourceSpan, SourceText
from bnf_workbench.tree import EpsilonNode, ParseTree, RuleNode, TokenNode, format_tree


def _span(source: SourceText, start: int, end: int) -> SourceSpan:
    return SourceSpan(source, source.position_at(start), source.position_at(end))


@pytest.mark.parametrize(
    ("lexeme", "expected"),
    [
        ("+", '"+"'),
        ("ε", '"ε"'),
        ("café 東京 😀", '"café 東京 😀"'),
        ('"\\\t\r\n\x00\x1b', r'"\"\\\t\r\n\u0000\u001b"'),
        ("\x7f\x85\x9b\u2028\u2029\u202e", r'"\u007f\u0085\u009b\u2028\u2029\u202e"'),
    ],
)
def test_formats_literal_root_on_one_line(lexeme: str, expected: str) -> None:
    source = SourceText(lexeme)
    token = Token(LiteralCategory(lexeme), lexeme, _span(source, 0, len(lexeme)))

    assert format_tree(TokenNode(token)) == expected


def test_formats_lexical_root_with_original_name_and_quoted_epsilon_marker() -> None:
    source = SourceText("E")
    token = Token(LexicalCategory("Identifier-Part"), "E", _span(source, 0, 1))

    assert format_tree(TokenNode(token)) == '<Identifier-Part>\n└── "E"'


def test_formats_nested_rules_in_production_order_with_continuation_bars() -> None:
    source = SourceText("10 + 20")
    integer = LexicalCategory("Integer")
    first = TokenNode(Token(integer, "10", _span(source, 0, 2)))
    plus = TokenNode(Token(LiteralCategory("+"), "+", _span(source, 3, 4)))
    second = TokenNode(Token(integer, "20", _span(source, 5, 7)))
    empty = _span(source, 3, 3)
    optional = RuleNode("Optional", (EpsilonNode(empty),), empty)
    term = RuleNode("Term", (first, optional), _span(source, 0, 3))
    nested = RuleNode("Expression", (second,), _span(source, 5, 7))
    tree = RuleNode("Expression", (term, plus, nested), _span(source, 0, 7))

    assert format_tree(tree) == (
        "<Expression>\n"
        "├── <Term>\n"
        "│   ├── <Integer>\n"
        '│   │   └── "10"\n'
        "│   └── <Optional>\n"
        "│       └── ε\n"
        '├── "+"\n'
        "└── <Expression>\n"
        "    └── <Integer>\n"
        '        └── "20"'
    )


def test_formats_a_tree_deeper_than_the_python_recursion_limit() -> None:
    span = _span(SourceText(""), 0, 0)
    depth = sys.getrecursionlimit() + 1
    tree: ParseTree = EpsilonNode(span)
    for _ in range(depth):
        tree = RuleNode("recursive", (tree,), span)

    lines = format_tree(tree).split("\n")

    assert len(lines) == depth + 1
    assert lines[:2] == ["<recursive>", "└── <recursive>"]
    assert lines[-1] == "    " * (depth - 1) + "└── ε"


def test_formatting_preserves_records_and_uses_no_io(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source = SourceText(" café\r\n", "/nonexistent/input.txt")
    span = _span(source, 1, 5)
    child = TokenNode(Token(LexicalCategory("Word"), "café", span))
    tree = RuleNode("Root", (child,), span)
    snapshot = deepcopy(tree)

    def forbid_open(*args: object, **kwargs: object) -> None:
        raise AssertionError("Tree formatting opened a file")

    with monkeypatch.context() as patch:
        patch.setattr("builtins.open", forbid_open)
        patch.setattr("io.open", forbid_open)
        formatted = format_tree(tree)

    assert formatted == '<Root>\n└── <Word>\n    └── "café"'
    assert capsys.readouterr() == ("", "")
    assert tree == snapshot
    assert tree.children[0] is child
    assert child.token.span.source is source
