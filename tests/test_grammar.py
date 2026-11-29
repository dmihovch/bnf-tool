"""Behavioral tests for grammar validation and fixed-point analysis."""

from dataclasses import replace
from pathlib import Path

import pytest

from bnf_workbench.diagnostics import DiagnosticCategory, GrammarError, Severity
from bnf_workbench.grammar import (
    Alternative,
    Grammar,
    LexicalRule,
    Literal,
    RegexPattern,
    RuleAnalysis,
    SymbolReference,
    SyntacticRule,
    validate_grammar,
)
from bnf_workbench.grammar_parser import load_grammar, parse_grammar
from bnf_workbench.source import SourceSpan, SourceText


def test_resolves_forward_references_and_defaults_to_first_syntactic_rule() -> None:
    grammar = parse_grammar(
        SourceText(
            "<digit> ::= /[0-9]+/\n"
            "<Root> ::= <_part-1> <root> <digit>\n"
            '<root> ::= "root"\n'
            "<_part-1> ::= <digit>\n"
        )
    )
    validated = validate_grammar(grammar)

    assert validated.grammar is grammar
    assert validated.start_symbol == "Root"
    assert validated.analysis == (
        RuleAnalysis("digit", False, 1),
        RuleAnalysis("Root", False, 3),
        RuleAnalysis("root", False, 1),
        RuleAnalysis("_part-1", False, 2),
    )
    assert validated.warnings == ()


def test_duplicate_rule_reports_later_definition_and_first_position() -> None:
    source = SourceText('<Item> ::= /item/\r\n  <Item> ::= "item"\r\n', "duplicate.bnf")
    grammar = parse_grammar(source)
    with pytest.raises(GrammarError) as failure:
        validate_grammar(grammar)

    diagnostic = failure.value.diagnostic
    assert diagnostic.code == "grammar.duplicate_rule"
    assert diagnostic.category is DiagnosticCategory.GRAMMAR
    assert diagnostic.span is grammar.rules[1].span
    assert diagnostic.span.source is source
    assert (diagnostic.span.start.line, diagnostic.span.start.column) == (2, 3)
    assert "<Item>" in diagnostic.message
    assert "line 1, column 1" in diagnostic.message


def test_undefined_reference_in_unreachable_rule_reports_exact_case_and_span() -> None:
    source = SourceText('<Root> ::= "α"\r\n<Unused> ::= <root>\r\n', "case.bnf")
    with pytest.raises(GrammarError) as failure:
        validate_grammar(parse_grammar(source))

    diagnostic = failure.value.diagnostic
    assert diagnostic.code == "grammar.undefined_symbol"
    assert "<root>" in diagnostic.message
    assert diagnostic.span is not None
    assert diagnostic.span.source is source
    assert (diagnostic.span.start.line, diagnostic.span.start.column) == (2, 14)
    assert source.text[diagnostic.span.start.offset : diagnostic.span.end.offset] == "<root>"


@pytest.mark.parametrize("name", ["9root", "-root", "Røøt", "has space", "<root>", ""])
def test_rejects_invalid_rule_names_in_direct_records(name: str) -> None:
    source = SourceText(name)
    span = SourceSpan(source, source.position_at(0), source.position_at(len(name)))
    grammar = Grammar(source, (SyntacticRule(name, (Alternative((), span),), span),))

    with pytest.raises(GrammarError) as failure:
        validate_grammar(grammar)
    assert failure.value.diagnostic.code == "grammar.invalid_rule_name"
    assert failure.value.diagnostic.span is span


def test_direct_records_distinguish_absent_alternatives_and_epsilon() -> None:
    source = SourceText("")
    span = SourceSpan(source, source.position_at(0), source.position_at(0))
    rule = SyntacticRule("start", (), span)
    with pytest.raises(GrammarError) as failure:
        validate_grammar(Grammar(source, (rule,)))
    assert failure.value.diagnostic.code == "grammar.empty_alternative"
    assert failure.value.diagnostic.span is span

    epsilon_rule = replace(rule, alternatives=(Alternative((), span),))
    assert validate_grammar(Grammar(source, (epsilon_rule,))).analysis == (
        RuleAnalysis("start", True, 1),
    )


def test_rejects_empty_literal_in_direct_records() -> None:
    source = SourceText('<start> ::= ""')
    rule_span = SourceSpan(source, source.position_at(0), source.position_at(len(source.text)))
    literal_span = SourceSpan(source, source.position_at(12), rule_span.end)
    rule = SyntacticRule(
        "start", (Alternative((Literal("", literal_span),), literal_span),), rule_span
    )

    with pytest.raises(GrammarError) as failure:
        validate_grammar(Grammar(source, (rule,)))
    assert failure.value.diagnostic.code == "grammar.empty_literal"
    assert failure.value.diagnostic.span is literal_span


@pytest.mark.parametrize(
    "record", ["rule", "alternative", "reference", "literal", "lexical", "ignore"]
)
def test_rejects_spans_from_another_buffer_even_if_its_text_is_identical(record: str) -> None:
    source = SourceText("x")
    foreign = SourceText(source.text)
    span = SourceSpan(source, source.position_at(0), source.position_at(1))
    foreign_span = SourceSpan(foreign, span.start, span.end)
    reference = SymbolReference("start", foreign_span if record == "reference" else span)
    literal = Literal("x", foreign_span if record == "literal" else span)
    alternative = Alternative(
        (reference, literal), foreign_span if record == "alternative" else span
    )
    start = SyntacticRule("start", (alternative,), foreign_span if record == "rule" else span)
    lexical = LexicalRule(
        "token", RegexPattern("x", foreign_span if record == "lexical" else span), span
    )
    ignored = RegexPattern("x", foreign_span if record == "ignore" else span)

    with pytest.raises(GrammarError) as failure:
        validate_grammar(Grammar(source, (start, lexical), ignored_patterns=(ignored,)))
    diagnostic = failure.value.diagnostic
    assert diagnostic.code == "grammar.invalid_span"
    assert diagnostic.span is not None
    assert diagnostic.span.source is source


@pytest.mark.parametrize("override", ["_token-1", "<_token-1>", "\t <_token-1> \r\n"])
def test_explicit_lexical_start_accepts_bare_and_bracketed_names(override: str) -> None:
    grammar = parse_grammar(SourceText('<_token-1> ::= /a+/\n<Root> ::= "a"'))
    validated = validate_grammar(grammar, start_symbol=override)

    assert validated.start_symbol == "_token-1"
    assert validated.analysis[0] == RuleAnalysis("_token-1", False, 1)
    assert [warning.span for warning in validated.warnings] == [grammar.rules[1].span]


def test_lexical_only_grammar_requires_explicit_start() -> None:
    grammar = parse_grammar(SourceText("<Word> ::= /[a-z]+/\r\n", "tokens.bnf"))
    validated = validate_grammar(grammar, start_symbol="<Word>")
    assert validated.start_symbol == "Word"
    assert validated.warnings == ()

    with pytest.raises(GrammarError) as failure:
        validate_grammar(grammar)
    diagnostic = failure.value.diagnostic
    assert diagnostic.code == "grammar.invalid_start"
    assert "--start" in diagnostic.message
    assert diagnostic.span is not None
    assert diagnostic.span.source is grammar.source
    assert diagnostic.span.start == diagnostic.span.end == grammar.source.position_at(21)


def test_empty_grammar_has_no_start() -> None:
    source = SourceText("")
    with pytest.raises(GrammarError) as failure:
        validate_grammar(Grammar(source, ()))
    assert failure.value.diagnostic.code == "grammar.invalid_start"
    assert failure.value.diagnostic.span == SourceSpan(
        source, source.position_at(0), source.position_at(0)
    )


@pytest.mark.parametrize("override", ["", "root", "<Root", "Root>", "<<Root>>", "< Root >", "<>"])
def test_rejects_unknown_or_malformed_explicit_starts(override: str) -> None:
    grammar = parse_grammar(SourceText("<Root> ::= E"))
    with pytest.raises(GrammarError) as failure:
        validate_grammar(grammar, start_symbol=override)
    assert failure.value.diagnostic.code == "grammar.invalid_start"
    assert repr(override) in failure.value.diagnostic.message


@pytest.mark.parametrize("pattern_prefix", ["<token> ::= ", "%ignore "])
@pytest.mark.parametrize(
    "expression", ["", "a*", "a?", "a|", "^$", r"\b", "(?=a)", "(?<=a)", "(?!a)"]
)
def test_rejects_zero_width_patterns_even_when_they_need_context(
    pattern_prefix: str, expression: str
) -> None:
    source = SourceText(f'<Root> ::= "x"\r\n{pattern_prefix}/{expression}/\r\n', "width.bnf")
    with pytest.raises(GrammarError) as failure:
        validate_grammar(parse_grammar(source))

    diagnostic = failure.value.diagnostic
    assert diagnostic.code == "grammar.zero_length_regex"
    assert diagnostic.span is not None
    assert diagnostic.span.source is source
    assert (diagnostic.span.start.line, diagnostic.span.start.column) == (
        2,
        len(pattern_prefix) + 1,
    )
    assert (
        source.text[diagnostic.span.start.offset : diagnostic.span.end.offset] == f"/{expression}/"
    )


@pytest.mark.parametrize("pattern_prefix", ["<token> ::= ", "%ignore "])
@pytest.mark.parametrize(
    "expression", ["[", "(?<=a+)b", "a{999999999999}", "(" * 1000 + "a" + ")" * 1000]
)
def test_converts_invalid_regex_compilation_to_grammar_diagnostics(
    pattern_prefix: str, expression: str
) -> None:
    source = SourceText(f'<Root> ::= "x"\n{pattern_prefix}/{expression}/', "regex.bnf")
    with pytest.raises(GrammarError) as failure:
        validate_grammar(parse_grammar(source))

    diagnostic = failure.value.diagnostic
    assert diagnostic.code == "grammar.invalid_regex"
    assert diagnostic.span is not None
    assert diagnostic.span.source is source
    assert (
        source.text[diagnostic.span.start.offset : diagnostic.span.end.offset] == f"/{expression}/"
    )


@pytest.mark.parametrize(
    "expression", ["(?<=a)b(?=c)", "(?i:a)+", "(?m:^a)", "(?>a)", "a++", r"(a)\1", "[a&&b]"]
)
def test_positive_width_patterns_can_use_python_regex_features(expression: str) -> None:
    grammar = parse_grammar(SourceText(f"<Root> ::= <token>\n<token> ::= /{expression}/"))
    assert validate_grammar(grammar).analysis == (
        RuleAnalysis("Root", False, 2),
        RuleAnalysis("token", False, 1),
    )


def test_reference_resolution_precedes_compilation_and_compilation_precedes_width_checks() -> None:
    grammar = parse_grammar(SourceText("<first> ::= /a*/\n<Root> ::= <missing>\n%ignore /[/"))
    with pytest.raises(GrammarError) as failure:
        validate_grammar(grammar)
    assert failure.value.diagnostic.code == "grammar.undefined_symbol"

    grammar = parse_grammar(SourceText('<first> ::= /a*/\n<Root> ::= "x"\n%ignore /[/'))
    with pytest.raises(GrammarError) as failure:
        validate_grammar(grammar)
    assert failure.value.diagnostic.code == "grammar.invalid_regex"
    assert failure.value.diagnostic.span is grammar.ignored_patterns[0].span


def test_mutual_recursion_propagates_nullability_through_multiple_references() -> None:
    grammar = parse_grammar(
        SourceText("<Root> ::= <Left> <Right>\n<Left> ::= <Right> | E\n<Right> ::= <Left>\n")
    )
    assert validate_grammar(grammar).analysis == (
        RuleAnalysis("Root", True, 3),
        RuleAnalysis("Left", True, 1),
        RuleAnalysis("Right", True, 2),
    )


def test_later_alternative_can_reduce_known_depth_and_make_rule_nullable() -> None:
    grammar = parse_grammar(
        SourceText(
            '<literal> ::= "x"\n<middle> ::= <literal>\n<deep> ::= <middle>\n'
            '<Root> ::= <deep> | <short>\n<short> ::= E\n<with-literal> ::= <short> "!"'
        )
    )
    validated = validate_grammar(grammar, start_symbol="<Root>")
    assert validated.analysis == (
        RuleAnalysis("literal", False, 1),
        RuleAnalysis("middle", False, 2),
        RuleAnalysis("deep", False, 3),
        RuleAnalysis("Root", True, 2),
        RuleAnalysis("short", True, 1),
        RuleAnalysis("with-literal", False, 2),
    )


def test_accepts_left_recursion_ambiguity_and_reachable_unproductive_branches() -> None:
    grammar = parse_grammar(
        SourceText('<Expr> ::= <Expr> "+" <Expr> | <loop> | "x"\n<loop> ::= <loop>')
    )
    validated = validate_grammar(grammar)
    assert validated.analysis == (RuleAnalysis("Expr", False, 1), RuleAnalysis("loop", False, None))
    assert validated.warnings == ()

    with pytest.raises(GrammarError) as failure:
        validate_grammar(grammar, start_symbol="loop")
    diagnostic = failure.value.diagnostic
    assert diagnostic.code == "grammar.nonproductive_start"
    assert diagnostic.span is grammar.rules[1].span
    assert "<loop>" in diagnostic.message


def test_unreachable_warnings_include_unproductive_cycles_and_keep_declaration_order() -> None:
    grammar = parse_grammar(
        SourceText(
            "<Unseen> ::= /x/\n<Root> ::= <leaf>\n<cycle-A> ::= <cycle-B>\n"
            "<leaf> ::= E\n<cycle-B> ::= <cycle-A>"
        )
    )
    validated = validate_grammar(grammar)
    assert validated.analysis == (
        RuleAnalysis("Unseen", False, 1),
        RuleAnalysis("Root", True, 2),
        RuleAnalysis("cycle-A", False, None),
        RuleAnalysis("leaf", True, 1),
        RuleAnalysis("cycle-B", False, None),
    )
    assert len(validated.warnings) == 3
    for warning, rule in zip(
        validated.warnings, (grammar.rules[0], grammar.rules[2], grammar.rules[4]), strict=True
    ):
        assert warning.code == "grammar.unreachable_rule"
        assert warning.category is DiagnosticCategory.GRAMMAR
        assert warning.severity is Severity.WARNING
        assert warning.span is rule.span
        assert f"<{rule.name}>" in warning.message


def test_default_start_without_a_finite_derivation_is_rejected() -> None:
    grammar = parse_grammar(SourceText('<Root> ::= <cycle>\n<cycle> ::= <Root>\n<base> ::= "x"'))
    with pytest.raises(GrammarError) as failure:
        validate_grammar(grammar)
    assert failure.value.diagnostic.code == "grammar.nonproductive_start"
    assert failure.value.diagnostic.span is grammar.rules[0].span


def test_deep_rule_chain_uses_no_python_recursion() -> None:
    rule_count = 1200
    definitions = [f"<rule-{index}> ::= <rule-{index + 1}>\n" for index in range(rule_count - 1)]
    definitions.append(f"<rule-{rule_count - 1}> ::= E")
    validated = validate_grammar(parse_grammar(SourceText("".join(definitions))))

    assert validated.analysis[0] == RuleAnalysis("rule-0", True, rule_count)
    assert validated.warnings == ()


@pytest.mark.parametrize(
    ("filename", "start"),
    [
        ("arithmetic.bnf", "expression"),
        ("declarations.bnf", "program"),
        ("simple_c.bnf", "program"),
    ],
)
def test_validates_repository_example_grammars(filename: str, start: str) -> None:
    path = Path(__file__).resolve().parents[1] / "examples" / filename
    validated = validate_grammar(load_grammar(path))

    assert validated.start_symbol == start
    assert len(validated.analysis) == len(validated.grammar.rules)
    assert validated.warnings == ()
