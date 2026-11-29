import re
from dataclasses import replace
from pathlib import Path

import pytest

from bnf_workbench.diagnostics import DiagnosticCategory, GrammarError, LexicalError
from bnf_workbench.grammar import WhitespaceMode, validate_grammar
from bnf_workbench.grammar_parser import load_grammar, parse_grammar
from bnf_workbench.lexer import (
    CompiledLexicalRule,
    LexerSpecification,
    LexicalCategory,
    LiteralCategory,
    Token,
    TokenCategory,
    compile_lexer,
    tokenize,
)
from bnf_workbench.source import SourcePosition, SourceSpan, SourceText

_DECLARATIONS = """
<Declaration> ::= "int" <Identifier> "=" <Integer> ";"
<Operators> ::= "==" "="
<Identifier> ::= /[a-zA-Z_][a-zA-Z_0-9]*/
<Integer> ::= /[0-9]+/
"""


def _compile(grammar_text: str) -> LexerSpecification:
    return compile_lexer(validate_grammar(parse_grammar(SourceText(grammar_text, "test.bnf"))))


def _matches(tokens: tuple[Token, ...]) -> tuple[tuple[TokenCategory, str], ...]:
    return tuple((token.category, token.lexeme) for token in tokens)


def test_compiles_all_rules_in_declaration_order_independent_of_start() -> None:
    grammar = parse_grammar(
        SourceText(
            '<Start> ::= "start" <Later> | "repeat"\n'
            "<First> ::= /word/\n"
            '<Unused> ::= "word" "repeat" "last"\n'
            "<Later> ::= /word|other/\n"
            "%ignore /comment/\n"
            "%whitespace significant\n"
            "%ignore / +/\n"
        )
    )
    default = compile_lexer(validate_grammar(grammar))
    assert default.literal_values == ("start", "repeat", "word", "last")
    assert [(rule.name, rule.pattern.pattern) for rule in default.lexical_rules] == [
        ("First", "word"),
        ("Later", "word|other"),
    ]
    assert tuple(pattern.pattern for pattern in default.ignored_patterns) == ("comment", " +")
    assert default.whitespace is WhitespaceMode.SIGNIFICANT

    source = SourceText("start comment word other repeat last")
    expected = (
        (LiteralCategory("start"), "start"),
        (LiteralCategory("word"), "word"),
        (LexicalCategory("Later"), "other"),
        (LiteralCategory("repeat"), "repeat"),
        (LiteralCategory("last"), "last"),
    )
    assert _matches(tokenize(source, default)) == expected
    for start in ("Unused", "First"):
        overridden = compile_lexer(validate_grammar(grammar, start_symbol=start))
        assert overridden == default
        assert _matches(tokenize(source, overridden)) == expected


@pytest.mark.parametrize("text", ["int x = 10;", "int x=10;", "\tint   x\r\n=\r10\n; \t"])
def test_tokenizes_declarations_at_whitespace_boundaries(text: str) -> None:
    assert _matches(tokenize(SourceText(text), _compile(_DECLARATIONS))) == (
        (LiteralCategory("int"), "int"),
        (LexicalCategory("Identifier"), "x"),
        (LiteralCategory("="), "="),
        (LexicalCategory("Integer"), "10"),
        (LiteralCategory(";"), ";"),
    )


def test_prefers_the_longest_token_across_literals_and_regexes() -> None:
    source = SourceText("intx integer = == 1 0")

    assert _matches(tokenize(source, _compile(_DECLARATIONS))) == (
        (LexicalCategory("Identifier"), "intx"),
        (LexicalCategory("Identifier"), "integer"),
        (LiteralCategory("="), "="),
        (LiteralCategory("=="), "=="),
        (LexicalCategory("Integer"), "1"),
        (LexicalCategory("Integer"), "0"),
    )


@pytest.mark.parametrize(("first", "second"), [("Upper", "Word-Part"), ("Word-Part", "Upper")])
def test_breaks_regex_ties_by_declaration_order(first: str, second: str) -> None:
    specification = _compile(
        f"<Start> ::= <{second}>\n<{first}> ::= /ABC/\n<{second}> ::= /[A-Z]+/"
    )

    assert _matches(tokenize(SourceText("ABC"), specification)) == (
        (LexicalCategory(first), "ABC"),
    )


def test_preserves_spaces_inside_a_quoted_string_match() -> None:
    specification = _compile(
        r"""
<Start> ::= <String>
<String> ::= /"([^"\\]|\\.)*"/
"""
    )
    text = '"hello world"'

    assert _matches(tokenize(SourceText(f" {text} "), specification)) == (
        (LexicalCategory("String"), text),
    )


@pytest.mark.parametrize("separator", ["\u00a0", "\u2003", "\v", "\f"])
def test_default_whitespace_excludes_other_whitespace_characters(separator: str) -> None:
    source = SourceText(f"a{separator}b")

    with pytest.raises(LexicalError) as failure:
        tokenize(source, _compile('<Start> ::= "a" "b"'))

    assert failure.value.diagnostic.found == separator


def test_significant_whitespace_can_form_a_token_and_still_skips_explicit_ignores() -> None:
    specification = _compile('%whitespace significant\n%ignore /!+/\n<Start> ::= "a" " " "b"\n')

    assert _matches(tokenize(SourceText("a!! b"), specification)) == (
        (LiteralCategory("a"), "a"),
        (LiteralCategory(" "), " "),
        (LiteralCategory("b"), "b"),
    )
    with pytest.raises(LexicalError) as failure:
        tokenize(SourceText("a\tb"), specification)
    assert failure.value.diagnostic.found == "\t"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a/*comment*/b//tail", ("a", "b")),
        ("//comment", ()),
        ("\r\n/*comment*/\t//tail", ()),
        ("", ()),
    ],
)
def test_skips_adjacent_comments_and_comments_reaching_eof(
    text: str, expected: tuple[str, ...]
) -> None:
    specification = _compile(
        r"""
<Start> ::= <Word>
<Word> ::= /[a-z]+/
%ignore /\/\/[^\r\n]*/
%ignore /\/\*[\s\S]*?\*\//
"""
    )

    assert _matches(tokenize(SourceText(text), specification)) == tuple(
        (LexicalCategory("Word"), lexeme) for lexeme in expected
    )


def test_longest_ignored_match_takes_precedence_over_a_longer_token() -> None:
    specification = _compile('<Start> ::= "xyz" | "yz" | "z"\n%ignore /x/\n%ignore /xy/\n')

    assert _matches(tokenize(SourceText("xyz"), specification)) == ((LiteralCategory("z"), "z"),)


def test_ignored_pattern_can_consume_leading_whitespace_at_a_boundary() -> None:
    specification = _compile("<Start> ::= <Word>\n<Word> ::= /[a-z]+/\n%ignore / +skip/\n")

    assert _matches(tokenize(SourceText("hello  skip world"), specification)) == (
        (LexicalCategory("Word"), "hello"),
        (LexicalCategory("Word"), "world"),
    )


def test_ignored_pattern_inside_a_selected_token_does_not_interrupt_the_token() -> None:
    specification = _compile("<Start> ::= <Word>\n<Word> ::= /[a-z]+/\n%ignore /skip/\n")

    assert _matches(tokenize(SourceText("firstskip skip"), specification)) == (
        (LexicalCategory("Word"), "firstskip"),
    )


def test_regex_matching_sees_original_lookbehind_and_anchor_context() -> None:
    specification = _compile('<Start> ::= "x" <Suffix>\n<Head> ::= /^y/\n<Suffix> ::= /(?<=x)y/\n')

    assert _matches(tokenize(SourceText("xy"), specification)) == (
        (LiteralCategory("x"), "x"),
        (LexicalCategory("Suffix"), "y"),
    )


def test_retains_inline_flags_for_lexical_and_ignored_regexes() -> None:
    specification = _compile("<Start> ::= <Word>\n<Word> ::= /(?i)word/\n%ignore /(?i)comment/\n")

    assert _matches(tokenize(SourceText("WorD CoMMeNT"), specification)) == (
        (LexicalCategory("Word"), "WorD"),
    )


def test_compares_returned_matches_without_reordering_regex_alternation() -> None:
    grammar = '<Start> ::= <Ordered> "b"\n<Ordered> ::= /a|ab/\n'
    source = SourceText("ab")

    assert _matches(tokenize(source, _compile(grammar))) == (
        (LexicalCategory("Ordered"), "a"),
        (LiteralCategory("b"), "b"),
    )
    assert _matches(tokenize(source, _compile(grammar + "<Whole> ::= /ab/"))) == (
        (LexicalCategory("Whole"), "ab"),
    )


def test_preserves_original_slices_and_crlf_unicode_coordinates() -> None:
    specification = _compile(
        '<Start> ::= <String> "🦊"\n<String> ::= /"[^"]*"/\n' r"%ignore /\/\*[\s\S]*?\*\//"
    )
    source = SourceText('\t/* α\r\n */"你好\r\n a"\r\n🦊', "source.txt")
    tokens = tokenize(source, specification)

    assert tokens == (
        Token(
            LexicalCategory("String"),
            '"你好\r\n a"',
            SourceSpan(source, SourcePosition(10, 2, 4), SourcePosition(18, 3, 4)),
        ),
        Token(
            LiteralCategory("🦊"),
            "🦊",
            SourceSpan(source, SourcePosition(20, 4, 1), SourcePosition(21, 4, 2)),
        ),
    )
    for token in tokens:
        assert token.span.source is source
        assert token.lexeme == source.text[token.span.start.offset : token.span.end.offset]


def test_raises_at_first_unrecognized_character_after_valid_tokens() -> None:
    source = SourceText("10\r\n \t💥!", "source.txt")

    with pytest.raises(LexicalError) as failure:
        tokenize(source, _compile(_DECLARATIONS))

    diagnostic = failure.value.diagnostic
    assert diagnostic.code == "lexical.unrecognized"
    assert diagnostic.category is DiagnosticCategory.LEXICAL
    assert diagnostic.found == "💥"
    assert diagnostic.span == SourceSpan(source, SourcePosition(6, 2, 3), SourcePosition(7, 2, 4))
    assert diagnostic.span.source is source


@pytest.mark.parametrize(
    ("is_ignored", "expression", "text", "offset", "label", "found"),
    [
        (False, "(?<=x)(?=y)", "xy", 1, "<Injected-Name>", "y"),
        (True, "(?<=x)(?=y)", "xy", 1, "%ignore directive 2", "y"),
        (True, r"\Z", "x", 1, "%ignore directive 2", None),
        (True, "(?=!)", "!", 0, "%ignore directive 2", "!"),
    ],
)
def test_rejects_context_dependent_zero_width_matches(
    is_ignored: bool, expression: str, text: str, offset: int, label: str, found: str | None
) -> None:
    specification = _compile('<Start> ::= "x" | "y"\n%ignore /!+/\n')
    pattern = re.compile(expression)
    if is_ignored:
        specification = replace(
            specification, ignored_patterns=(*specification.ignored_patterns, pattern)
        )
    else:
        specification = replace(
            specification, lexical_rules=(CompiledLexicalRule("Injected-Name", pattern),)
        )
    source = SourceText(text)

    with pytest.raises(LexicalError) as failure:
        tokenize(source, specification)

    diagnostic = failure.value.diagnostic
    assert diagnostic.code == "lexical.zero_length_match"
    assert label in diagnostic.message
    assert diagnostic.found == found
    position = source.position_at(offset)
    assert diagnostic.span == SourceSpan(source, position, position)


def test_reports_compilation_failure_at_the_original_pattern_span() -> None:
    grammar = validate_grammar(parse_grammar(SourceText('<Start> ::= "x"\n%ignore /a+/\n')))
    invalid_pattern = replace(grammar.grammar.ignored_patterns[0], expression="[")
    invalid = replace(
        grammar, grammar=replace(grammar.grammar, ignored_patterns=(invalid_pattern,))
    )

    with pytest.raises(GrammarError) as failure:
        compile_lexer(invalid)

    diagnostic = failure.value.diagnostic
    assert diagnostic.code == "grammar.invalid_regex"
    assert diagnostic.category is DiagnosticCategory.GRAMMAR
    assert diagnostic.span is invalid_pattern.span


def test_compilation_accepts_validated_regex_after_the_cache_is_cleared() -> None:
    grammar = validate_grammar(parse_grammar(SourceText("<Start> ::= <Word>\n<Word> ::= /[a&&b]/")))
    re.purge()

    assert compile_lexer(grammar).lexical_rules[0].pattern.pattern == "[a&&b]"


def test_tokenizes_the_repository_c_like_example() -> None:
    examples = Path(__file__).resolve().parents[1] / "examples"
    specification = compile_lexer(validate_grammar(load_grammar(examples / "simple_c.bnf")))
    source_path = examples / "program.c"
    source = SourceText(source_path.read_bytes().decode("utf-8"), str(source_path))

    tokens = tokenize(source, specification)

    assert [token.lexeme for token in tokens] == (
        "int global = 10 ; int main ( ) { int x = 20 ; int y = global + x ; "
        "y = y - 5 ; return y ; }"
    ).split()
    assert tokens[10].span.start.line == 5
