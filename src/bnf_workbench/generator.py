"""Bounded random expansion and verified generated-input contracts.

Generation uses the validated grammar analysis and reuses the real parser.
See ``docs/implementation/completed/generator.md`` for limits and Exrex isolation.
"""

from __future__ import annotations

import random
import re
import warnings
from collections.abc import Callable, Iterator, Mapping
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from io import StringIO
from random import Random
from typing import TYPE_CHECKING, cast

import exrex  # type: ignore[import-untyped]  # The pinned dependency ships no type information.

from bnf_workbench.diagnostics import (
    Diagnostic,
    DiagnosticCategory,
    GenerationError,
    InputSyntaxError,
    LexicalError,
)
from bnf_workbench.grammar import (
    Alternative,
    GrammarSymbol,
    LexicalRule,
    Literal,
    Rule,
    SymbolReference,
    SyntacticRule,
    WhitespaceMode,
)
from bnf_workbench.lexer import LexicalCategory
from bnf_workbench.parser import CompiledParser
from bnf_workbench.source import SourceSpan, SourceText
from bnf_workbench.tree import ParseTree, RuleNode, TokenNode

if TYPE_CHECKING:
    # Typeshed describes the regex parser under its former module name.
    import sre_parse as _regex_parser
else:
    from re import _parser as _regex_parser

DEFAULT_COUNT: int = 1
DEFAULT_MAX_DEPTH: int = 30
DEFAULT_MIN_DEPTH: int = 1

_MAX_ATTEMPTS = 100
_MAX_EXPANSIONS = 10_000
_MAX_TOKENS = 10_000
_MAX_CHARACTERS = 1_000_000
_MAX_REGEX_WORK = 2_000_000
_REGEX_REPETITION_RANGE = 20
_EXREX_COMPLEMENT_SIZE = len(exrex.CATEGORIES["category_any"])


@dataclass(frozen=True, slots=True)
class _RegexBounds:
    """Maximum emitted characters and sampling work for a supported regex."""

    characters: int
    work: int


class _UnsupportedRegex(Exception):
    """The regex preflight encountered an operation outside the sampling subset."""


@dataclass(frozen=True, slots=True)
class GenerationOptions:
    """Public generation controls; safety budgets remain internal constants.

    Equal seeds reproduce results for equal grammars, options, and dependency
    versions. A None seed requests a nondeterministically seeded random source.
    """

    count: int = DEFAULT_COUNT
    max_depth: int = DEFAULT_MAX_DEPTH
    seed: int | None = None
    min_depth: int = DEFAULT_MIN_DEPTH
    all_rules: bool = False

    def __post_init__(self: GenerationOptions) -> None:
        """Require positive output counts and positive rule-expansion depths."""
        if self.count < 1 or self.max_depth < 1 or self.min_depth < 1:
            raise ValueError("Generation count and depths must be positive.")


def _has_visible_character(text: str) -> bool:
    """Require a printable character other than whitespace."""
    return any(character.isprintable() and not character.isspace() for character in text)


@dataclass(frozen=True, slots=True)
class _DerivationBounds:
    """Deepest terminating path and potentially visible rules within a depth."""

    maximum_depth: int
    printable_rules: int


@dataclass(slots=True)
class _ExpansionAnalysis:
    """Cache bounded derivation possibilities without Python recursion."""

    rules: Mapping[str, Rule]
    minimum_depths: Mapping[str, int | None]
    rule_bits: Mapping[str, int]
    cache: dict[tuple[str, int], _DerivationBounds]

    def bounds(self: _ExpansionAnalysis, name: str, depth: int) -> _DerivationBounds:
        """Compute only rule/depth pairs reachable through terminating alternatives."""
        pending = [(name, depth, False)]
        while pending:
            rule_name, remaining, are_children_ready = pending.pop()
            key = (rule_name, remaining)
            if key in self.cache:
                continue
            rule = self.rules[rule_name]
            if isinstance(rule, LexicalRule):
                self.cache[key] = _DerivationBounds(1, self.rule_bits[rule_name])
                continue
            choices = _eligible_alternatives(rule, self.minimum_depths, remaining - 1)
            if not are_children_ready:
                pending.append((rule_name, remaining, True))
                children = dict.fromkeys(
                    symbol.name
                    for alternative in choices
                    for symbol in alternative.symbols
                    if isinstance(symbol, SymbolReference)
                )
                pending.extend((child, remaining - 1, False) for child in children)
                continue
            maximum_depth = 1
            printable_rules = 0
            for alternative in choices:
                bounds = self.alternative_bounds(rule, alternative, remaining)
                maximum_depth = max(maximum_depth, bounds.maximum_depth)
                printable_rules |= bounds.printable_rules
            self.cache[key] = _DerivationBounds(maximum_depth, printable_rules)
        return self.cache[(name, depth)]

    def alternative_bounds(
        self: _ExpansionAnalysis, rule: SyntacticRule, alternative: Alternative, depth: int
    ) -> _DerivationBounds:
        """Combine the cached possibilities of one eligible production's children."""
        maximum_depth = 1
        printable_rules = 0
        has_visible_literal = False
        for symbol in alternative.symbols:
            if isinstance(symbol, SymbolReference):
                child = self.cache[(symbol.name, depth - 1)]
                maximum_depth = max(maximum_depth, child.maximum_depth + 1)
                printable_rules |= child.printable_rules
            else:
                has_visible_literal |= _has_visible_character(symbol.value)
        if has_visible_literal or printable_rules:
            printable_rules |= self.rule_bits[rule.name]
        return _DerivationBounds(maximum_depth, printable_rules)


def generate_inputs(parser: CompiledParser, options: GenerationOptions) -> tuple[str, ...]:
    """Return exactly the requested number of independently verified inputs.

    Candidates are derived from parser.grammar, serialized under its whitespace
    policy, and accepted by parser.parse before being returned. A failed batch
    raises instead of returning fewer results or an unverified candidate.

    Raises:
        GenerationError: For exhausted budgets, unsupported regex generation,
            or a start symbol that exceeds the allowed derivation depth.
    """
    validated = parser.grammar
    rules = {rule.name: rule for rule in validated.grammar.rules}
    minimum_depths = {analysis.name: analysis.minimum_depth for analysis in validated.analysis}
    start = rules[validated.start_symbol]
    minimum_depth = minimum_depths[start.name]
    assert minimum_depth is not None
    if minimum_depth > options.max_depth:
        raise _generation_error(
            "max_depth",
            f"Start symbol <{start.name}> requires depth {minimum_depth}. "
            f"The requested maximum depth is {options.max_depth}.",
            start.span,
        )
    if minimum_depth > _MAX_EXPANSIONS:
        raise _generation_error(
            "expansion_limit",
            f"Start symbol <{start.name}> requires more than {_MAX_EXPANSIONS} rule expansions.",
            start.span,
        )

    analysis = _ExpansionAnalysis(
        rules,
        minimum_depths,
        {name: 1 << index for index, name in enumerate(rules)},
        {},
    )
    depth_limit = min(options.max_depth, _MAX_EXPANSIONS)
    bounds = analysis.bounds(start.name, depth_limit)
    minimum_requested_depth = min(options.min_depth, bounds.maximum_depth)
    if options.all_rules:
        unavailable = [
            name for name in rules if not bounds.printable_rules & analysis.rule_bits[name]
        ]
        if unavailable:
            raise _generation_error(
                "rule_coverage",
                "Cannot cover every rule with visible text within the maximum depth. "
                f"Unavailable rules: {', '.join(f'<{name}>' for name in unavailable)}.",
                rules[unavailable[0]].span,
            )

    random_source = Random(options.seed)
    whitespace = validated.grammar.whitespace
    patterns = {rule.name: rule.pattern for rule in parser.lexer.lexical_rules}
    sampler = _LexicalSampler(patterns, {}, random_source)
    accepted: list[str] = []
    for index in range(options.count):
        last_rejection: Diagnostic | None = None
        for _ in range(_MAX_ATTEMPTS):
            try:
                lexemes = _expand_candidate(
                    start, analysis, options, whitespace, random_source, sampler.sample
                )
                candidate = serialize_tokens(lexemes, whitespace)
                parsed = parser.parse(SourceText(candidate, name="<generated>"))
                parsed_depth, covered_rules = _tree_properties(parsed.tree)
                if not minimum_requested_depth <= parsed_depth <= options.max_depth:
                    raise _generation_error(
                        "depth_verification",
                        f"Parsed tree has depth {parsed_depth}; required depth is "
                        f"{minimum_requested_depth} through {options.max_depth}.",
                        start.span,
                    )
                if options.all_rules:
                    missing = [name for name in rules if name not in covered_rules]
                    if missing:
                        raise _generation_error(
                            "rule_coverage",
                            "Parsed tree does not cover every rule with visible text. "
                            f"Missing rules: {', '.join(f'<{name}>' for name in missing)}.",
                            rules[missing[0]].span,
                        )
            except (GenerationError, LexicalError, InputSyntaxError) as error:
                last_rejection = error.diagnostic
            else:
                accepted.append(candidate)
                break
        else:
            assert last_rejection is not None
            is_generation_failure = last_rejection.category is DiagnosticCategory.GENERATION
            reason = last_rejection.message
            if not is_generation_failure:
                reason = f"The parser rejected the last candidate. {reason}"
            raise GenerationError(
                Diagnostic(
                    last_rejection.code if is_generation_failure else "generation.attempt_limit",
                    DiagnosticCategory.GENERATION,
                    f"Could not generate sample {index + 1} for <{start.name}> "
                    f"after {_MAX_ATTEMPTS} attempts. {reason}",
                    span=last_rejection.span if is_generation_failure else start.span,
                )
            )
    return tuple(accepted)


def _tree_properties(tree: ParseTree) -> tuple[int, set[str]]:
    """Measure named-rule depth and coverage supported by visible token leaves."""
    pending: list[tuple[ParseTree, int, int | None]] = [(tree, 0, None)]
    maximum_depth = 0
    visible_tokens = 0
    covered: set[str] = set()
    while pending:
        node, depth, initial_visible_tokens = pending.pop()
        if isinstance(node, RuleNode):
            if initial_visible_tokens is not None:
                if visible_tokens > initial_visible_tokens:
                    covered.add(node.name)
                continue
            depth += 1
            maximum_depth = max(maximum_depth, depth)
            pending.append((node, depth, visible_tokens))
            pending.extend((child, depth, None) for child in reversed(node.children))
        elif isinstance(node, TokenNode):
            is_visible = _has_visible_character(node.token.lexeme)
            visible_tokens += int(is_visible)
            if isinstance(node.token.category, LexicalCategory):
                maximum_depth = max(maximum_depth, depth + 1)
                if is_visible:
                    covered.add(node.token.category.rule_name)
    return maximum_depth, covered


def serialize_tokens(lexemes: tuple[str, ...], whitespace: WhitespaceMode) -> str:
    """Join derived lexemes with spaces in ignore mode and exactly otherwise.

    Serialization does not establish validity; generate_inputs must reparse
    the result to detect token collisions and ignored-pattern interference.
    """
    return (" " if whitespace is WhitespaceMode.IGNORE else "").join(lexemes)


def _generation_error(code: str, message: str, span: SourceSpan) -> GenerationError:
    """Build a generation diagnostic at the relevant grammar definition."""
    return GenerationError(
        Diagnostic(f"generation.{code}", DiagnosticCategory.GENERATION, message, span=span)
    )


def _eligible_alternatives(
    rule: SyntacticRule, minimum_depths: Mapping[str, int | None], child_depth: int
) -> list[Alternative]:
    """Keep productions whose references can all terminate at the child depth."""
    eligible: list[Alternative] = []
    for alternative in rule.alternatives:
        for symbol in alternative.symbols:
            if isinstance(symbol, SymbolReference):
                minimum_depth = minimum_depths[symbol.name]
                if minimum_depth is None or minimum_depth > child_depth:
                    break
        else:
            eligible.append(alternative)
    return eligible


def _expand_candidate(
    start: Rule,
    analysis: _ExpansionAnalysis,
    options: GenerationOptions,
    whitespace: WhitespaceMode,
    random_source: Random,
    sample_lexeme: Callable[[LexicalRule, int, int], tuple[str, int]],
) -> tuple[str, ...]:
    """Expand one depth-eligible derivation within rule, token, and text budgets."""
    maximum_depth = analysis.bounds(
        start.name, min(options.max_depth, _MAX_EXPANSIONS)
    ).maximum_depth
    minimum_depth = min(options.min_depth, maximum_depth)
    required_depth = analysis.minimum_depths[start.name]
    assert required_depth is not None
    depth_limit = random_source.randint(
        max(minimum_depth, required_depth, (maximum_depth + 1) // 2), maximum_depth
    )
    target_depth = analysis.bounds(start.name, depth_limit).maximum_depth
    if target_depth < minimum_depth:
        depth_limit = target_depth = maximum_depth
    stack: list[tuple[Iterator[tuple[Rule | GrammarSymbol, int, bool]], int]] = [
        (iter(((start, target_depth, options.all_rules),)), depth_limit)
    ]
    visited_rules = 0
    lexemes: list[str] = []
    expansions = 0
    characters = 0
    remaining_regex_work = _MAX_REGEX_WORK
    separator_width = int(whitespace is WhitespaceMode.IGNORE)
    while stack:
        symbols, depth = stack[-1]
        item = next(symbols, None)
        if item is None:
            stack.pop()
            continue
        symbol, desired_depth, needs_printable = item
        if isinstance(symbol, SymbolReference):
            symbol = analysis.rules[symbol.name]
        if not isinstance(symbol, Literal):
            if expansions >= _MAX_EXPANSIONS:
                raise _generation_error(
                    "expansion_limit",
                    f"Exceeded the {_MAX_EXPANSIONS} rule expansion limit.",
                    symbol.span,
                )
            expansions += 1
            rule_bit = analysis.rule_bits[symbol.name]
            needs_printable |= options.all_rules and not bool(visited_rules & rule_bit)
            visited_rules |= rule_bit
            if isinstance(symbol, SyntacticRule):
                child_depth = depth - 1
                choices = [
                    alternative
                    for alternative in _eligible_alternatives(
                        symbol, analysis.minimum_depths, child_depth
                    )
                    if (
                        bounds := analysis.alternative_bounds(symbol, alternative, depth)
                    ).maximum_depth
                    >= desired_depth
                    and (not needs_printable or bounds.printable_rules & rule_bit)
                ]
                if options.all_rules and choices:
                    scores = [
                        (
                            analysis.alternative_bounds(symbol, alternative, depth).printable_rules
                            & ~visited_rules
                        ).bit_count()
                        for alternative in choices
                    ]
                    best_score = max(scores)
                    choices = [
                        alternative
                        for alternative, score in zip(choices, scores, strict=True)
                        if score == best_score
                    ]
                if not choices:
                    raise _generation_error(
                        "rule_coverage" if needs_printable else "depth_verification",
                        f"Rule <{symbol.name}> cannot satisfy the remaining depth "
                        "and visible-text requirements.",
                        symbol.span,
                    )
                alternative = random_source.choice(choices)
                children = [
                    index
                    for index, child in enumerate(alternative.symbols)
                    if isinstance(child, SymbolReference)
                    and analysis.cache[(child.name, child_depth)].maximum_depth >= desired_depth - 1
                ]
                depth_child = random_source.choice(children) if desired_depth > 1 else None
                printable_child: int | None = None
                if needs_printable and not any(
                    isinstance(child, Literal) and _has_visible_character(child.value)
                    for child in alternative.symbols
                ):
                    printable_children = [
                        index
                        for index, child in enumerate(alternative.symbols)
                        if isinstance(child, SymbolReference)
                        and analysis.cache[(child.name, child_depth)].printable_rules
                    ]
                    printable_child = (
                        depth_child
                        if depth_child in printable_children
                        else random_source.choice(printable_children)
                    )
                stack.append(
                    (
                        iter(
                            [
                                (
                                    child,
                                    desired_depth - 1 if index == depth_child else 1,
                                    index == printable_child,
                                )
                                for index, child in enumerate(alternative.symbols)
                            ]
                        ),
                        child_depth,
                    )
                )
                continue
        if len(lexemes) >= _MAX_TOKENS:
            raise _generation_error(
                "token_limit", f"Exceeded the {_MAX_TOKENS} token limit.", symbol.span
            )
        separator = separator_width if lexemes else 0
        remaining = _MAX_CHARACTERS - characters - separator
        if isinstance(symbol, Literal):
            lexeme = symbol.value
        else:
            lexeme, work = sample_lexeme(symbol, remaining, remaining_regex_work)
            remaining_regex_work -= work
            if needs_printable and not _has_visible_character(lexeme):
                raise _generation_error(
                    "rule_coverage",
                    f"Lexical rule <{symbol.name}> did not emit a visible character.",
                    symbol.span,
                )
        if len(lexeme) > remaining:
            raise _generation_error(
                "character_limit", f"Exceeded the {_MAX_CHARACTERS} character limit.", symbol.span
            )
        lexemes.append(lexeme)
        characters += separator + len(lexeme)
    return tuple(lexemes)


def _category_size(category: object) -> int:
    """Count an Exrex character category or reject its empty-string fallback."""
    characters = exrex.CATEGORIES.get(category)
    if characters is None:
        raise _UnsupportedRegex
    return len(characters)


def _character_class_work(members: list[tuple[int, object]]) -> int:
    """Count character class construction and complement removal work."""
    is_negated = members[0][0] == _regex_parser.NEGATE
    work = _EXREX_COMPLEMENT_SIZE if is_negated else 0
    for operation, operand in members:
        if operation == _regex_parser.NEGATE:
            continue
        if operation == _regex_parser.RANGE:
            first, last = cast(tuple[int, int], operand)
            size = last - first + 1
        elif operation == _regex_parser.CATEGORY:
            size = _category_size(operand)
        elif operation == _regex_parser.LITERAL:
            size = 1
        else:
            raise _UnsupportedRegex
        work += size * (_EXREX_COMPLEMENT_SIZE if is_negated else 1)
    return work


def _regex_bounds(pattern: _regex_parser.SubPattern, captures: dict[int, int]) -> _RegexBounds:
    """Inspect Python regex operations using Exrex's capped repeat counts."""
    characters = 0
    work = 0
    for operation, raw_operand in pattern.data:
        # The regex parser's tuple layout depends on its opcode.
        operand: object = raw_operand
        part_characters = 1
        part_work = 1
        if operation in (_regex_parser.LITERAL, _regex_parser.ANY, _regex_parser.NOT_LITERAL):
            if operation == _regex_parser.NOT_LITERAL:
                part_work += _EXREX_COMPLEMENT_SIZE
        elif operation == _regex_parser.AT:
            part_characters = 0
        elif operation == _regex_parser.CATEGORY:
            _category_size(operand)
        elif operation == _regex_parser.IN:
            part_work += _character_class_work(cast(list[tuple[int, object]], operand))
        elif operation in (_regex_parser.MAX_REPEAT, _regex_parser.MIN_REPEAT):
            minimum, maximum, body = cast(tuple[int, int, _regex_parser.SubPattern], operand)
            count = min(maximum, minimum + _REGEX_REPETITION_RANGE - 1)
            bounds = _regex_bounds(body, captures)
            part_characters = count * bounds.characters
            part_work += count * (1 + bounds.work)
        elif operation == _regex_parser.BRANCH:
            _, branches = cast(tuple[None, list[_regex_parser.SubPattern]], operand)
            part_characters = 0
            branch_work = 0
            for branch in branches:
                bounds = _regex_bounds(branch, captures)
                part_characters = max(part_characters, bounds.characters)
                branch_work = max(branch_work, bounds.work)
            part_work += branch_work
        elif operation == _regex_parser.SUBPATTERN:
            group, _, _, body = cast(tuple[int | None, int, int, _regex_parser.SubPattern], operand)
            bounds = _regex_bounds(body, captures)
            part_characters = bounds.characters
            part_work += bounds.work
            if group is not None:
                captures[group] = part_characters
        elif operation == _regex_parser.GROUPREF:
            part_characters = captures[cast(int, operand)]
            part_work += part_characters
        else:
            raise _UnsupportedRegex
        characters = min(_MAX_CHARACTERS + 1, characters + part_characters)
        work = min(_MAX_REGEX_WORK + 1, work + part_work)
    return _RegexBounds(characters, work)


def _get_lexeme(expression: str, random_source: Random) -> object:
    """Give one Exrex call the request's random stream and capture its output."""
    original_state = random.getstate()
    with StringIO() as output:
        try:
            random.setstate(random_source.getstate())
            with redirect_stdout(output), redirect_stderr(output):
                lexeme: object = exrex.getone(expression, limit=_REGEX_REPETITION_RANGE)
            if output.tell():
                raise _UnsupportedRegex
            return lexeme
        finally:
            advanced_state = random.getstate()
            random.setstate(original_state)
            random_source.setstate(advanced_state)


@dataclass(slots=True)
class _LexicalSampler:
    """Check bounds before Exrex and verify samples with the lexer regexes."""

    patterns: Mapping[str, re.Pattern[str]]
    bounds_by_rule: dict[str, _RegexBounds]
    random_source: Random

    def sample(
        self: _LexicalSampler, rule: LexicalRule, remaining_characters: int, remaining_work: int
    ) -> tuple[str, int]:
        """Draw one nonempty full match within the candidate's remaining budgets."""
        expression = rule.pattern.expression
        span = rule.pattern.span
        label = f"Lexical rule <{rule.name}>"
        if remaining_characters < 1:
            raise _generation_error(
                "character_limit", f"{label} exceeds the remaining character limit.", span
            )
        try:
            with warnings.catch_warnings():
                # Validated Python patterns may still emit advisories when reparsed.
                warnings.simplefilter("ignore", FutureWarning)
                warnings.simplefilter("ignore", DeprecationWarning)
                if len(expression) > remaining_work:
                    raise _generation_error(
                        "regex_work_limit", f"{label} exceeds the remaining regex work limit.", span
                    )
                bounds = self.bounds_by_rule.get(rule.name)
                if bounds is None:
                    bounds = _regex_bounds(_regex_parser.parse(expression), {})
                    self.bounds_by_rule[rule.name] = bounds
                if bounds.characters > remaining_characters:
                    raise _generation_error(
                        "character_limit", f"{label} exceeds the remaining character limit.", span
                    )
                work = len(expression) + bounds.work
                if work > remaining_work:
                    raise _generation_error(
                        "regex_work_limit", f"{label} exceeds the remaining regex work limit.", span
                    )
                lexeme = _get_lexeme(expression, self.random_source)
        except (
            _UnsupportedRegex,
            re.error,
            IndexError,
            KeyError,
            NotImplementedError,
            OverflowError,
            RecursionError,
            ValueError,
        ):
            raise _generation_error(
                "unsupported_regex", f"{label} uses a regex Exrex cannot generate.", span
            ) from None
        if isinstance(lexeme, str) and len(lexeme) > remaining_characters:
            raise _generation_error(
                "character_limit", f"{label} exceeds the remaining character limit.", span
            )
        if (
            not isinstance(lexeme, str)
            or not lexeme
            or not self.patterns[rule.name].fullmatch(lexeme)
        ):
            raise _generation_error(
                "invalid_lexeme", f"Exrex did not sample a nonempty full match for {label}.", span
            )
        return lexeme, work
