"""Exercise bounded derivations and production verification of generated input."""

from __future__ import annotations

import random
import sys
from pathlib import Path
from random import Random

import exrex  # type: ignore[import-untyped]  # The pinned dependency ships no type information.
import pytest

from bnf_workbench import generator
from bnf_workbench.diagnostics import (
    Diagnostic,
    DiagnosticCategory,
    GenerationError,
    GrammarError,
    InputSyntaxError,
    LexicalError,
)
from bnf_workbench.generator import GenerationOptions, generate_inputs, serialize_tokens
from bnf_workbench.grammar import LexicalRule, WhitespaceMode, validate_grammar
from bnf_workbench.grammar_parser import load_grammar, parse_grammar
from bnf_workbench.lexer import LexicalCategory, compile_lexer
from bnf_workbench.parser import CompiledParser, ParseResult, compile_parser
from bnf_workbench.source import SourceText
from bnf_workbench.tree import EpsilonNode, ParseTree, RuleNode, TokenNode

_EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def _expand(grammar: str, *, max_depth: int, seed: int = 0) -> tuple[str, ...]:
    """Expand a validated fixture without compiling a production parser."""
    validated = validate_grammar(parse_grammar(SourceText(grammar)))
    rules = {rule.name: rule for rule in validated.grammar.rules}
    minimum_depths = {analysis.name: analysis.minimum_depth for analysis in validated.analysis}

    def sample_lexeme(rule: LexicalRule, remaining: int, _work: int) -> tuple[str, int]:
        raise AssertionError(f"Unexpected lexical rule <{rule.name}> with {remaining} characters.")

    return generator._expand_candidate(
        rules[validated.start_symbol],
        generator._ExpansionAnalysis(
            rules, minimum_depths, {name: 1 << index for index, name in enumerate(rules)}, {}
        ),
        GenerationOptions(max_depth=max_depth),
        validated.grammar.whitespace,
        Random(seed),
        sample_lexeme,
    )


def _lexical_sampler(
    expression: str, random_source: Random
) -> tuple[LexicalRule, generator._LexicalSampler]:
    """Build the sampler with the same compiled patterns as the production lexer."""
    grammar = parse_grammar(SourceText(f"<token> ::= /{expression}/"))
    validated = validate_grammar(grammar, start_symbol="token")
    (rule,) = grammar.rules
    assert isinstance(rule, LexicalRule)
    patterns = {item.name: item.pattern for item in compile_lexer(validated).lexical_rules}
    return rule, generator._LexicalSampler(patterns, {}, random_source)


def _compile(grammar: str, *, start: str | None = None) -> CompiledParser:
    """Compile a BNF fixture through the frontend, validation, and parser."""
    return compile_parser(validate_grammar(parse_grammar(SourceText(grammar)), start_symbol=start))


def _assert_visible_rules(tree: ParseTree, expected: set[str]) -> None:
    """Check named occurrences against their parsed source text."""
    visible: set[str] = set()
    pending = [tree]
    while pending:
        node = pending.pop()
        if isinstance(node, RuleNode):
            source = node.span.source.text[node.span.start.offset : node.span.end.offset]
            if any(character.isprintable() and not character.isspace() for character in source):
                visible.add(node.name)
            pending.extend(node.children)
        elif isinstance(node, TokenNode) and isinstance(node.token.category, LexicalCategory):
            if any(
                character.isprintable() and not character.isspace()
                for character in node.token.lexeme
            ):
                visible.add(node.token.category.rule_name)
    assert visible == expected


@pytest.mark.parametrize(
    ("lexemes", "whitespace", "expected"),
    [
        ((), WhitespaceMode.IGNORE, ""),
        ((), WhitespaceMode.SIGNIFICANT, ""),
        (("int", "a\tb", ";"), WhitespaceMode.IGNORE, "int a\tb ;"),
        (("a", "\r\n", "b"), WhitespaceMode.SIGNIFICANT, "a\r\nb"),
    ],
)
def test_serialization_preserves_lexeme_interiors(
    lexemes: tuple[str, ...], whitespace: WhitespaceMode, expected: str
) -> None:
    assert serialize_tokens(lexemes, whitespace) == expected


def test_expansion_filters_unproductive_and_too_deep_alternatives() -> None:
    grammar = (
        '<start> ::= <loop> | "one" | <child> | "two" | E\n<child> ::= "three"\n<loop> ::= <loop>\n'
    )
    shallow_choices = [("one",), ("two",), ()]
    deep_choices = [("one",), ("three",), ("two",), ()]
    for seed in range(20):
        assert _expand(grammar, max_depth=1, seed=seed) in shallow_choices
        assert _expand(grammar, max_depth=2, seed=seed) in deep_choices


def test_expansion_uses_a_work_stack_beyond_python_recursion_depth() -> None:
    levels = 1_200
    grammar = "".join(f"<rule{index}> ::= <rule{index + 1}>\n" for index in range(levels - 1))
    grammar += f'<rule{levels - 1}> ::= "tail"'
    assert _expand(grammar, max_depth=levels) == ("tail",)


def test_expansion_budget_counts_rules_that_emit_no_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(generator, "_MAX_EXPANSIONS", 3)
    grammar = "<start> ::= <empty> <empty> <empty>\n<empty> ::= E"
    with pytest.raises(GenerationError) as failure:
        _expand(grammar, max_depth=2)
    assert failure.value.diagnostic.code == "generation.expansion_limit"


def test_start_depth_beyond_the_expansion_budget_fails_before_sampling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = _compile('<start> ::= <child>\n<child> ::= "x"')
    monkeypatch.setattr(generator, "_MAX_EXPANSIONS", 1)
    with pytest.raises(GenerationError) as failure:
        generate_inputs(parser, GenerationOptions(seed=3))
    assert failure.value.diagnostic.code == "generation.expansion_limit"


def test_expansion_budget_counts_tokens_independently_of_rules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(generator, "_MAX_TOKENS", 2)
    with pytest.raises(GenerationError) as failure:
        _expand('<start> ::= "a" "b" "c"', max_depth=1)
    assert failure.value.diagnostic.code == "generation.token_limit"


def test_character_budget_counts_inserted_spaces(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(generator, "_MAX_CHARACTERS", 2)
    grammar = '<start> ::= "a" "b"'
    with pytest.raises(GenerationError) as failure:
        _expand(grammar, max_depth=1)
    assert failure.value.diagnostic.code == "generation.character_limit"
    assert _expand(f"%whitespace significant\n{grammar}", max_depth=1) == ("a", "b")


def test_validation_rejects_unproductive_start_before_expansion() -> None:
    with pytest.raises(GrammarError) as failure:
        _expand("<start> ::= <start>", max_depth=20)
    assert failure.value.diagnostic.code == "grammar.nonproductive_start"


def test_regex_sampling_uses_seeded_state_without_mutating_global_random() -> None:
    expression = r"([ab]+)\1"
    original_state = random.getstate()
    rule, sampler = _lexical_sampler(expression, Random(7))
    _, repeated = _lexical_sampler(expression, Random(7))
    samples = [sampler.sample(rule, 40, 1_000)[0] for _ in range(10)]
    assert samples == [repeated.sample(rule, 40, 1_000)[0] for _ in range(10)]
    assert len(set(samples)) > 1
    assert all(value[: len(value) // 2] == value[len(value) // 2 :] for value in samples)
    assert random.getstate() == original_state


@pytest.mark.parametrize("raises", [False, True])
def test_exrex_failure_restores_random_state_and_captures_streams(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], raises: bool
) -> None:
    def getone(expression: str, limit: int) -> str:
        assert (expression, limit) == ("x", 20)
        random.random()
        print("unsupported")
        print("unsupported", file=sys.stderr)
        if raises:
            raise IndexError("empty character class")
        return "x"

    monkeypatch.setattr(exrex, "getone", getone)
    request_random = Random(7)
    request_state = request_random.getstate()
    original_state = random.getstate()
    rule, sampler = _lexical_sampler("x", request_random)
    with pytest.raises(GenerationError) as failure:
        sampler.sample(rule, 10, 100)
    assert failure.value.diagnostic.code == "generation.unsupported_regex"
    assert failure.value.diagnostic.span == rule.pattern.span
    assert request_random.getstate() != request_state
    assert random.getstate() == original_state
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("value", ["", "abc!"])
def test_regex_sampling_requires_a_nonempty_full_match(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    def getone(expression: str, limit: int) -> str:
        return value

    monkeypatch.setattr(exrex, "getone", getone)
    rule, sampler = _lexical_sampler("[a-z]+", Random(7))
    with pytest.raises(GenerationError) as failure:
        sampler.sample(rule, 100, 1_000)
    assert failure.value.diagnostic.code == "generation.invalid_lexeme"


@pytest.mark.parametrize(
    ("expression", "code"),
    [
        ("x{1000000000}", "character_limit"),
        (r"(?:\A){1000000000}x", "regex_work_limit"),
        (r"[\u0100-\U0010FFFF]{10}", "regex_work_limit"),
        ("(?=x)x", "unsupported_regex"),
        ("x++", "unsupported_regex"),
    ],
)
def test_unsafe_regexes_fail_before_exrex_allocation(
    monkeypatch: pytest.MonkeyPatch, expression: str, code: str
) -> None:
    def getone(expression: str, limit: int) -> str:
        pytest.fail(f"Exrex was invoked for {expression!r} with limit {limit}.")

    monkeypatch.setattr(exrex, "getone", getone)
    rule, sampler = _lexical_sampler(expression, Random(7))
    with pytest.raises(GenerationError) as failure:
        sampler.sample(rule, 1_000_000, 2_000_000)
    assert failure.value.diagnostic.code == f"generation.{code}"
    assert "<token>" in failure.value.diagnostic.message
    assert failure.value.diagnostic.span == rule.pattern.span


def test_seeds_control_production_choices_and_regex_values() -> None:
    parser = _compile('<start> ::= "a" <number> | "b" <number>\n<number> ::= /[0-9]+/')
    batch = generate_inputs(parser, GenerationOptions(count=30, max_depth=2, seed=42))
    assert batch == generate_inputs(parser, GenerationOptions(count=30, max_depth=2, seed=42))
    assert batch != generate_inputs(parser, GenerationOptions(count=30, max_depth=2, seed=43))
    assert {sample[0] for sample in batch} == {"a", "b"}
    assert len({sample[2:] for sample in batch}) > 1
    assert len(batch) == 30


def test_start_depth_includes_the_lexical_rule(monkeypatch: pytest.MonkeyPatch) -> None:
    parser = _compile("<start> ::= <lexical>\n<lexical> ::= /x/")

    def unexpected_random(seed: int | None) -> Random:
        pytest.fail(f"Random initialized before checking start depth with seed {seed!r}.")

    assert generate_inputs(parser, GenerationOptions(max_depth=2, seed=1)) == ("x",)
    monkeypatch.setattr(generator, "Random", unexpected_random)
    with pytest.raises(GenerationError) as failure:
        generate_inputs(parser, GenerationOptions(max_depth=1, seed=1))
    diagnostic = failure.value.diagnostic
    assert diagnostic.code == "generation.max_depth"
    assert diagnostic.category is DiagnosticCategory.GENERATION
    assert "<start> requires depth 2" in diagnostic.message
    assert diagnostic.span == parser.grammar.grammar.rules[0].span


def test_epsilon_is_verified_as_empty_source(monkeypatch: pytest.MonkeyPatch) -> None:
    parser = _compile("<start> ::= E")
    parsed_sources: list[SourceText] = []
    production_parse = CompiledParser.parse

    def parse(self: CompiledParser, source: SourceText) -> ParseResult:
        parsed_sources.append(source)
        result = production_parse(self, source)
        assert isinstance(result.tree, RuleNode)
        assert isinstance(result.tree.children[0], EpsilonNode)
        return result

    monkeypatch.setattr(CompiledParser, "parse", parse)
    assert generate_inputs(parser, GenerationOptions(count=2, max_depth=1, seed=1)) == ("", "")
    assert parsed_sources == [SourceText("", name="<generated>")] * 2


def test_lexical_start_is_verified_at_depth_one() -> None:
    parser = _compile(r"<letter> ::= /^([ab]{1,3})\1$/", start="<letter>")
    (sample,) = generate_inputs(parser, GenerationOptions(max_depth=1, seed=3))
    parsed = parser.parse(SourceText(sample))
    assert isinstance(parsed.tree, TokenNode)
    assert parsed.tree.token == parsed.tokens[0]
    assert parsed.tree.token.lexeme == sample


@pytest.mark.parametrize(
    "grammar",
    [
        '<start> ::= <start> "x" | "base"',
        '<start> ::= "x" <start> | "base"',
        '<start> ::= "x" <other> | "base"\n<other> ::= "x" <start> | "base"',
    ],
)
def test_recursive_grammars_finish_at_the_path_depth_limit(grammar: str) -> None:
    parser = _compile(grammar)
    assert (
        generate_inputs(parser, GenerationOptions(count=10, max_depth=1, seed=5)) == ("base",) * 10
    )
    batch = generate_inputs(parser, GenerationOptions(count=30, max_depth=4, seed=5))
    assert len(set(batch)) > 1
    assert all(1 <= len(parser.parse(SourceText(sample)).tokens) <= 4 for sample in batch)


def test_keyword_collision_retries_using_the_production_parser(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = _compile('<start> ::= <word>\n<word> ::= /[a-z]+/\n<reserved> ::= "if"')
    lexemes = iter(("if", "other"))
    parsed_sources: list[str] = []
    production_parse = CompiledParser.parse

    def getone(expression: str, limit: int) -> str:
        return next(lexemes)

    def parse(self: CompiledParser, source: SourceText) -> ParseResult:
        parsed_sources.append(source.text)
        return production_parse(self, source)

    monkeypatch.setattr(exrex, "getone", getone)
    monkeypatch.setattr(CompiledParser, "parse", parse)
    assert generate_inputs(parser, GenerationOptions(seed=2)) == ("other",)
    assert parsed_sources == ["if", "other"]


def test_significant_whitespace_emits_only_derived_text() -> None:
    parser = _compile('%whitespace significant\n<start> ::= "a" "  " "b"')
    (sample,) = generate_inputs(parser, GenerationOptions(seed=2))
    assert sample == "a  b"
    assert tuple(token.lexeme for token in parser.parse(SourceText(sample)).tokens) == (
        "a",
        "  ",
        "b",
    )


@pytest.mark.parametrize(
    "grammar",
    [
        '%ignore /x/\n<start> ::= "x"',
        '%ignore /a b/\n<start> ::= "a" "b"',
        '%whitespace significant\n<start> ::= "a" "b"\n<longer> ::= "ab"',
    ],
)
def test_parser_rejects_interference_after_serialization(grammar: str) -> None:
    parser = _compile(grammar)
    with pytest.raises(GenerationError) as failure:
        generate_inputs(parser, GenerationOptions(seed=2))
    diagnostic = failure.value.diagnostic
    assert diagnostic.code == "generation.attempt_limit"
    assert "after 100 attempts" in diagnostic.message
    assert "parser rejected" in diagnostic.message
    assert diagnostic.span is not None
    assert diagnostic.span.source == parser.grammar.grammar.source


@pytest.mark.parametrize(
    ("error_type", "category"),
    [
        (LexicalError, DiagnosticCategory.LEXICAL),
        (InputSyntaxError, DiagnosticCategory.SYNTAX),
    ],
)
def test_batch_is_atomic_when_a_subsequent_sample_exhausts_attempts(
    monkeypatch: pytest.MonkeyPatch,
    error_type: type[LexicalError] | type[InputSyntaxError],
    category: DiagnosticCategory,
) -> None:
    parser = _compile('<start> ::= "x"')
    verification_calls = 0
    production_parse = CompiledParser.parse

    def parse(self: CompiledParser, source: SourceText) -> ParseResult:
        nonlocal verification_calls
        verification_calls += 1
        if verification_calls == 1:
            return production_parse(self, source)
        raise error_type(Diagnostic("test.reject", category, "Injected rejection."))

    monkeypatch.setattr(CompiledParser, "parse", parse)
    with pytest.raises(GenerationError) as failure:
        generate_inputs(parser, GenerationOptions(count=2, seed=2))
    assert verification_calls == 101
    assert failure.value.diagnostic.code == "generation.attempt_limit"
    assert "sample 2" in failure.value.diagnostic.message
    assert "Injected rejection." in failure.value.diagnostic.message


def test_unsupported_regex_retains_its_rule_and_span_after_retries() -> None:
    parser = _compile("<start> ::= <token>\n<token> ::= /(?=x)x/")
    assert parser.parse(SourceText("x")).tokens[0].lexeme == "x"
    with pytest.raises(GenerationError) as failure:
        generate_inputs(parser, GenerationOptions(seed=2))
    diagnostic = failure.value.diagnostic
    assert diagnostic.code == "generation.unsupported_regex"
    assert "<token>" in diagnostic.message
    assert "after 100 attempts" in diagnostic.message
    rule = parser.grammar.grammar.rules[1]
    assert isinstance(rule, LexicalRule)
    assert diagnostic.span == rule.pattern.span


def test_generation_can_retry_an_alternative_with_an_unsupported_regex() -> None:
    parser = _compile('<start> ::= "safe" | <token>\n<token> ::= /(?=x)x/')
    assert generate_inputs(parser, GenerationOptions(seed=0)) == ("safe",)


def test_regex_work_budget_is_shared_by_lexemes_in_a_candidate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parser = _compile("<start> ::= <token> <token>\n<token> ::= /x/")
    sampled = 0

    def getone(expression: str, limit: int) -> str:
        nonlocal sampled
        sampled += 1
        return "x"

    monkeypatch.setattr(exrex, "getone", getone)
    monkeypatch.setattr(generator, "_MAX_REGEX_WORK", 3)
    with pytest.raises(GenerationError) as failure:
        generate_inputs(parser, GenerationOptions(seed=2))
    assert failure.value.diagnostic.code == "generation.regex_work_limit"
    assert sampled == 100


@pytest.mark.parametrize("grammar_name", ["arithmetic.bnf", "declarations.bnf", "simple_c.bnf"])
def test_generated_examples_reparse(grammar_name: str) -> None:
    parser = compile_parser(validate_grammar(load_grammar(_EXAMPLES / grammar_name)))
    batch = generate_inputs(parser, GenerationOptions(count=150, max_depth=12, seed=42))
    assert len(batch) == 150
    assert len(set(batch)) > 1
    for sample in batch:
        assert parser.parse(SourceText(sample)).source.text == sample


def test_default_depth_explores_recursive_paths_with_seeded_variety() -> None:
    parser = _compile('<start> ::= "x" <start> | "end"')
    batch = generate_inputs(parser, GenerationOptions(count=40, seed=42))
    depths = [len(parser.parse(SourceText(sample)).tokens) for sample in batch]
    assert all(15 <= depth <= 30 for depth in depths)
    assert len(set(depths)) >= 10
    assert len({sample for sample in batch}) >= 10


@pytest.mark.parametrize(("minimum", "maximum"), [(7, 12), (12, 12), (100, 12)])
def test_minimum_depth_is_verified_and_capped_by_the_maximum(minimum: int, maximum: int) -> None:
    parser = _compile('<start> ::= "x" <start> | "end"')
    batch = generate_inputs(
        parser, GenerationOptions(count=15, min_depth=minimum, max_depth=maximum, seed=42)
    )
    for sample in batch:
        depth = len(parser.parse(SourceText(sample)).tokens)
        assert min(minimum, maximum) <= depth <= maximum


def test_oversized_depth_requests_cap_at_the_longest_finite_derivation() -> None:
    parser = _compile(
        '<start> ::= "short" | "(" <middle> ")"\n<middle> ::= "[" <leaf> "]"\n<leaf> ::= "long"'
    )
    assert (
        generate_inputs(
            parser, GenerationOptions(count=3, min_depth=10**12, max_depth=10**12, seed=42)
        )
        == ("( [ long ] )",) * 3
    )


@pytest.mark.parametrize("grammar", ["<start> ::= E", '<start> ::= "x"'])
def test_oversized_minimum_accepts_depth_one_grammars(grammar: str) -> None:
    parser = _compile(grammar)
    (sample,) = generate_inputs(parser, GenerationOptions(min_depth=100, seed=2))
    assert parser.parse(SourceText(sample)).start_symbol == "start"


@pytest.mark.parametrize("grammar_name", ["arithmetic.bnf", "declarations.bnf", "simple_c.bnf"])
def test_every_generated_case_covers_every_rule_with_visible_text(grammar_name: str) -> None:
    parser = compile_parser(validate_grammar(load_grammar(_EXAMPLES / grammar_name)))
    options = GenerationOptions(count=5, all_rules=True, seed=42)
    batch = generate_inputs(parser, options)
    assert batch == generate_inputs(parser, options)
    assert len(set(batch)) > 1
    for sample in batch:
        _assert_visible_rules(
            parser.parse(SourceText(sample)).tree,
            {rule.name for rule in parser.grammar.grammar.rules},
        )


def test_all_rules_exercises_nullable_rules_with_nonempty_expansions() -> None:
    parser = _compile("<start> ::= <items>\n<items> ::= <word> <items> | E\n<word> ::= /[abc]/")
    for sample in generate_inputs(parser, GenerationOptions(count=10, all_rules=True, seed=3)):
        _assert_visible_rules(parser.parse(SourceText(sample)).tree, {"start", "items", "word"})


@pytest.mark.parametrize(
    ("grammar", "missing"),
    [
        ('<start> ::= "x"\n<unused> ::= "y"', "unused"),
        ('<start> ::= <empty> "x"\n<empty> ::= E', "empty"),
        ('%whitespace significant\n<start> ::= <space> "x"\n<space> ::= " "', "space"),
        ('<start> ::= <loop> | "x"\n<loop> ::= <loop>', "loop"),
        ('<start> ::= <left> | <right>\n<left> ::= "x"\n<right> ::= "y"', "Missing rules"),
        ('%whitespace significant\n<start> ::= <space> "x"\n<space> ::= /\\t/', "space"),
    ],
)
def test_all_rules_reports_impossible_visible_coverage(grammar: str, missing: str) -> None:
    parser = _compile(grammar)
    with pytest.raises(GenerationError) as failure:
        generate_inputs(parser, GenerationOptions(all_rules=True, seed=3))
    assert failure.value.diagnostic.code == "generation.rule_coverage"
    assert missing in failure.value.diagnostic.message
    assert failure.value.diagnostic.span is not None
    assert failure.value.diagnostic.span.source == parser.grammar.grammar.source


def test_all_rules_does_not_count_a_discarded_ambiguous_derivation() -> None:
    parser = _compile('<start> ::= <shallow> | <deep>\n<shallow> ::= "x"\n<deep> ::= <shallow>')
    with pytest.raises(GenerationError, match="Missing rules: <deep>"):
        generate_inputs(parser, GenerationOptions(all_rules=True, seed=3))


def test_visible_coverage_ignores_nonterminal_spans_containing_ignored_text() -> None:
    parser = _compile(
        '%whitespace significant\n%ignore /ghost/\n<start> ::= <space> "x"\n'
        '<space> ::= "\\t" <empty> "\\n"\n<empty> ::= E'
    )
    parsed = parser.parse(SourceText("\tghost\nx"))
    assert generator._tree_properties(parsed.tree) == (3, {"start"})


def test_all_rules_accepts_a_visible_lexical_start_and_caps_depth() -> None:
    parser = _compile("<word> ::= /[a-c]+/", start="word")
    (sample,) = generate_inputs(parser, GenerationOptions(min_depth=100, all_rules=True, seed=3))
    _assert_visible_rules(parser.parse(SourceText(sample)).tree, {"word"})
