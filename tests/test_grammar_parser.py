"""Behavioral tests for the traditional BNF frontend and grammar-file boundary."""

from pathlib import Path

import pytest

from bnf_workbench.diagnostics import DiagnosticCategory, GrammarError, OperationalError
from bnf_workbench.grammar import (
    LexicalRule,
    Literal,
    SymbolReference,
    SyntacticRule,
    WhitespaceMode,
)
from bnf_workbench.grammar_parser import load_grammar, parse_grammar
from bnf_workbench.source import SourcePosition, SourceSpan, SourceText


def spelling(span: SourceSpan) -> str:
    return span.source.text[span.start.offset : span.end.offset]


@pytest.mark.parametrize("ending", ["\n", "\r\n", "\r"])
def test_multiline_rules_preserve_symbols_and_original_coordinates(ending: str) -> None:
    lines = (
        "# Comment with a fake definition <fake> ::= E",
        '<Expr_1> ::= "λ" # More grammar characters | %ignore <bad',
        "\t<term-with-hyphen>",
        "\t| <Expr_1> '+' <term-with-hyphen>",
        "\t| ε # Last alternative",
        "<term-with-hyphen>",
        "  ::= /[0-9]+/",
    )
    source = SourceText(ending.join(lines), "expressions.bnf")
    grammar = parse_grammar(source)

    assert grammar.source is source
    root, lexical = grammar.rules
    assert isinstance(root, SyntacticRule)
    assert root.name == "Expr_1"
    sequence, recursion, epsilon = root.alternatives
    terminal, reference = sequence.symbols
    assert isinstance(terminal, Literal)
    assert terminal.value == "λ"
    assert spelling(terminal.span) == '"λ"'
    terminal_start = len(lines[0]) + len(ending) + lines[1].index('"')
    assert terminal.span.start == SourcePosition(terminal_start, 2, 14)
    assert terminal.span.end == SourcePosition(terminal_start + 3, 2, 17)
    assert isinstance(reference, SymbolReference)
    assert reference.name == "term-with-hyphen"
    assert reference.span.start.line == 3
    assert reference.span.start.column == 2
    assert spelling(reference.span) == "<term-with-hyphen>"
    assert spelling(sequence.span) == ending.join((lines[1][13:], lines[2]))
    assert sequence.span.source is source
    assert [spelling(symbol.span) for symbol in recursion.symbols] == [
        "<Expr_1>",
        "'+'",
        "<term-with-hyphen>",
    ]
    assert spelling(recursion.span) == "<Expr_1> '+' <term-with-hyphen>"
    assert epsilon.symbols == ()
    assert spelling(epsilon.span) == "ε"
    assert spelling(root.span) == ending.join((*lines[1:4], "\t| ε"))
    assert root.span.end == epsilon.span.end

    assert isinstance(lexical, LexicalRule)
    assert lexical.name == "term-with-hyphen"
    assert lexical.pattern.expression == "[0-9]+"
    assert spelling(lexical.pattern.span) == "/[0-9]+/"
    assert spelling(lexical.span) == ending.join(lines[5:])
    assert lexical.span.end.offset == len(source.text)


def test_same_line_definitions_retain_order_case_and_duplicates() -> None:
    source = SourceText('<_id> ::= /[a-z]+/ <Root> ::= <_id> <missing> <root> ::= E <Root> ::= "x"')
    grammar = parse_grammar(source)

    assert [rule.name for rule in grammar.rules] == ["_id", "Root", "root", "Root"]
    assert [spelling(rule.span) for rule in grammar.rules] == [
        "<_id> ::= /[a-z]+/",
        "<Root> ::= <_id> <missing>",
        "<root> ::= E",
        '<Root> ::= "x"',
    ]
    first_root = grammar.rules[1]
    assert isinstance(first_root, SyntacticRule)
    assert [
        symbol.name
        for symbol in first_root.alternatives[0].symbols
        if isinstance(symbol, SymbolReference)
    ] == ["_id", "missing"]


def test_explicit_epsilon_and_quoted_epsilon_remain_distinct() -> None:
    grammar = parse_grammar(SourceText("""<root> ::= E | ε | "E" | 'ε' """))
    (rule,) = grammar.rules
    assert isinstance(rule, SyntacticRule)
    ascii_empty, unicode_empty, ascii_terminal, unicode_terminal = rule.alternatives

    assert ascii_empty.symbols == unicode_empty.symbols == ()
    assert spelling(ascii_empty.span) == "E"
    assert spelling(unicode_empty.span) == "ε"
    assert ascii_terminal.symbols == (Literal("E", ascii_terminal.span),)
    assert unicode_terminal.symbols == (Literal("ε", unicode_terminal.span),)


@pytest.mark.parametrize("quote", ['"', "'"])
def test_terminal_escapes_and_protected_items_in_both_quote_styles(quote: str) -> None:
    protected = "# <fake> ::= | * + ? () [] {} / %ignore"
    escapes = r"""\\\"\'\n\t\r"""
    quoted = f"{quote}{protected}{escapes}{quote}"
    (rule,) = parse_grammar(SourceText(f"<root> ::= {quoted}{quote}next{quote}")).rules
    assert isinstance(rule, SyntacticRule)
    terminal, adjacent = rule.alternatives[0].symbols

    assert isinstance(terminal, Literal)
    assert terminal.value == protected + "\\\"'\n\t\r"
    assert spelling(terminal.span) == quoted
    assert isinstance(adjacent, Literal)
    assert adjacent.value == "next"


@pytest.mark.parametrize(
    ("regex", "expression"),
    [
        (r"/[#|<>=?:*+()]/", r"[#|<>=?:*+()]"),
        (r"/<fake>::=|#/", r"<fake>::=|#"),
        (r"/[\/]/", r"[/]"),
        (r"/[\/]\d+\n\w+\t\r/", r"[/]\d+\n\w+\t\r"),
        (r"/tail\\/", r"tail\\"),
        (r"/tail\\\/more/", r"tail\\/more"),
        (r"/tail\\\\/", r"tail\\\\"),
        (r"/(/", "("),
        ("//", ""),
    ],
)
def test_regex_escaping_preserves_python_expression_and_delimiter_span(
    regex: str, expression: str
) -> None:
    grammar = parse_grammar(SourceText(f'<pattern> ::= {regex} <next> ::= "x"'))
    rule, next_rule = grammar.rules

    assert isinstance(rule, LexicalRule)
    assert rule.pattern.expression == expression
    assert spelling(rule.pattern.span) == regex
    assert next_rule.name == "next"


@pytest.mark.parametrize("ending", ["\n", "\r\n", "\r"])
def test_line_directives_preserve_modes_patterns_and_comments(ending: str) -> None:
    source = SourceText(
        ending.join(
            (
                "  %whitespace significant # trailing comment",
                r"%ignore /\/\/[^\n]*/ # comment",
                '<root> ::= " " <tail>',
                "\t%whitespace significant",
                r"%ignore /\/\*[\s\S]*?\*\//",
                "<tail> ::= E",
                "%ignore /#[^|]*/ # at EOF",
            )
        )
    )
    grammar = parse_grammar(source)

    assert grammar.whitespace is WhitespaceMode.SIGNIFICANT
    assert [rule.name for rule in grammar.rules] == ["root", "tail"]
    assert [pattern.expression for pattern in grammar.ignored_patterns] == [
        r"//[^\n]*",
        r"/\*[\s\S]*?\*/",
        r"#[^|]*",
    ]
    assert [spelling(pattern.span) for pattern in grammar.ignored_patterns] == [
        r"/\/\/[^\n]*/",
        r"/\/\*[\s\S]*?\*\//",
        "/#[^|]*/",
    ]
    assert [pattern.span.start.line for pattern in grammar.ignored_patterns] == [2, 5, 7]


@pytest.mark.parametrize("text", ["", " \t\r\n# Comment only\r", "%whitespace ignore"])
def test_empty_grammar_uses_default_whitespace(text: str) -> None:
    grammar = parse_grammar(SourceText(text))

    assert grammar.rules == ()
    assert grammar.ignored_patterns == ()
    assert grammar.whitespace is WhitespaceMode.IGNORE


@pytest.mark.parametrize(
    ("text", "code", "highlight"),
    [
        ('"x"', "expected_rule", '"x"'),
        ('<rule> := "x"', "expected_definition", ":"),
        ("<rule>", "expected_definition", ""),
        ("<1rule> ::= E", "invalid_rule_name", "<1rule>"),
        ("<é> ::= E", "invalid_rule_name", "<é>"),
        ("<rule space> ::= E", "invalid_rule_name", "<rule space>"),
        ("<rule> ::= <bad.name>", "invalid_rule_name", "<bad.name>"),
        ("<rule> ::= <unclosed", "invalid_rule_name", "<unclosed"),
        ("<rule> ::= <rule>*", "unsupported_bnf", "*"),
        ("<rule> ::= <rule>+", "unsupported_bnf", "+"),
        ("<rule> ::= <rule>?", "unsupported_bnf", "?"),
        ("<rule> ::= (<rule>)", "unsupported_bnf", "("),
        ("<rule> ::= [<rule>]", "unsupported_bnf", "["),
        ("<rule> ::= {<rule>}", "unsupported_bnf", "{"),
        ("<rule> ::= EMPTY", "unsupported_bnf", "EMPTY"),
        ("<rule> ::= E-foo", "unsupported_bnf", "E-foo"),
        ("<rule> ::= εname", "unsupported_bnf", "εname"),
        ("<rule> ::= ", "empty_alternative", ""),
        ("<rule> ::= | E", "empty_alternative", "|"),
        ("<rule> ::= E |", "empty_alternative", ""),
        ("<rule> ::= E || E", "empty_alternative", "|"),
        ("<rule> ::= # comment\n<next> ::= E", "empty_alternative", "<next>"),
        ("<rule> ::= E |\n%ignore /x/", "empty_alternative", "%ignore"),
        ('<rule> ::= "x" ε', "mixed_epsilon", "ε"),
        ("<rule> ::= E <tail>", "mixed_epsilon", "E"),
        ("<rule> ::= E ε", "mixed_epsilon", "E"),
        ("<rule> ::= /x/ | <other>", "mixed_regex", "/x/"),
        ('<rule> ::= /x/ "x"', "mixed_regex", "/x/"),
        ('<rule> ::= "x" /x/', "mixed_regex", "/x/"),
        ('<rule> ::= "x" | /x/', "mixed_regex", "/x/"),
        ("<rule> ::= /x/ /y/", "mixed_regex", "/x/"),
        ("<rule> ::= /[/]/", "unterminated_regex", "/"),
        (r'<rule> ::= "bad\q"', "invalid_escape", r"\q"),
        ("<rule> ::= 'bad\\", "invalid_escape", "\\"),
        ("<rule> ::= 'bad\\\r\n'", "invalid_escape", "\\"),
        ('<rule> ::= "bad', "unterminated_literal", '"bad'),
        ("<rule> ::= 'bad\n'", "unterminated_literal", "'bad"),
        ('<rule> ::= "bad\r\n"', "unterminated_literal", '"bad'),
        ('<rule> ::= ""', "empty_literal", '""'),
        ("<rule> ::= ''", "empty_literal", "''"),
        ("<rule> ::= /bad", "unterminated_regex", "/bad"),
        ("<rule> ::= /bad\r/", "unterminated_regex", "/bad"),
        ("<rule> ::= /bad\\\n/", "unterminated_regex", "/bad\\"),
        (r"<rule> ::= /bad\/", "unterminated_regex", r"/bad\/"),
        ("%other /x/", "unknown_directive", "%other"),
        ("%ignore # argument required", "invalid_directive", "%ignore"),
        ("%whitespace\nignore", "invalid_directive", "%whitespace"),
        ("%ignore\n/x/", "invalid_directive", "%ignore"),
        ('%ignore "x"', "invalid_directive", '"x"'),
        ('%whitespace "ignore"', "invalid_directive", '"ignore"'),
        ("%whitespace other", "invalid_directive", "other"),
        ("%whitespace E", "invalid_directive", "E"),
        ("%ignore /x/ /y/", "invalid_directive", "/y/"),
        ("%ignore /x/ <rule> ::= E", "invalid_directive", "<rule>"),
        ("<rule> ::= E %ignore /x/", "invalid_directive", "%ignore"),
        ("<rule> ::= E\n%ignore /x/\n| E", "expected_rule", "|"),
        (
            "%whitespace ignore\r\n  %whitespace significant",
            "conflicting_whitespace",
            "%whitespace",
        ),
    ],
)
def test_invalid_grammar_reports_structured_error(text: str, code: str, highlight: str) -> None:
    source = SourceText(text, "invalid.bnf")
    with pytest.raises(GrammarError) as caught:
        parse_grammar(source)

    diagnostic = caught.value.diagnostic
    assert diagnostic.category is DiagnosticCategory.GRAMMAR
    assert diagnostic.code == f"grammar.{code}"
    assert diagnostic.span is not None
    assert diagnostic.span.source is source
    assert spelling(diagnostic.span) == highlight
    if not highlight:
        assert diagnostic.span.start.offset == len(text)
    if code == "conflicting_whitespace":
        assert diagnostic.span.start.line == 2
        assert diagnostic.span.start.column == 3


def test_load_grammar_retains_utf8_path_and_mixed_line_endings(tmp_path: Path) -> None:
    path = tmp_path / "ε rules.bnf"
    text = '# comment\r<root> ::= "π"\r\n  | ε\n'
    path.write_bytes(text.encode("utf-8"))

    grammar = load_grammar(path)
    (rule,) = grammar.rules
    assert grammar.source == SourceText(text, str(path))
    assert spelling(rule.span) == '<root> ::= "π"\r\n  | ε'
    assert rule.span.start.line == 2
    assert rule.span.end.line == 3


@pytest.mark.parametrize("contents", [None, b"\xff"])
def test_load_grammar_reports_missing_file_and_invalid_utf8(
    tmp_path: Path, contents: bytes | None
) -> None:
    path = tmp_path / "unreadable.bnf"
    if contents is not None:
        path.write_bytes(contents)

    with pytest.raises(OperationalError) as caught:
        load_grammar(path)

    diagnostic = caught.value.diagnostic
    assert diagnostic.category is DiagnosticCategory.OPERATIONAL
    assert diagnostic.code == "operational.read_failed"
    assert diagnostic.span is None
    assert str(path) in diagnostic.message


def test_load_grammar_preserves_structure_error_and_path(tmp_path: Path) -> None:
    path = tmp_path / "invalid.bnf"
    path.write_text("<root> ::= ", encoding="utf-8")

    with pytest.raises(GrammarError) as caught:
        load_grammar(path)

    diagnostic = caught.value.diagnostic
    assert diagnostic.code == "grammar.empty_alternative"
    assert diagnostic.span is not None
    assert diagnostic.span.source.name == str(path)


@pytest.mark.parametrize(
    ("name", "first_rule", "rule_count", "ignored_patterns"),
    [
        ("arithmetic.bnf", "expression", 4, 0),
        ("declarations.bnf", "identifier", 4, 0),
        ("simple_c.bnf", "program", 16, 2),
    ],
)
def test_load_repository_examples(
    name: str, first_rule: str, rule_count: int, ignored_patterns: int
) -> None:
    path = Path(__file__).resolve().parents[1] / "examples" / name
    grammar = load_grammar(path)

    assert grammar.rules[0].name == first_rule
    assert len(grammar.rules) == rule_count
    assert len(grammar.ignored_patterns) == ignored_patterns
    assert grammar.source.name == str(path)
