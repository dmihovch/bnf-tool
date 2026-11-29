"""Shared, backend-independent BNF representation and validation boundary.

Declaration order is preserved in tuples. Empty alternative symbol tuples
represent explicit epsilon. All rule names are bare original BNF names.
See ``docs/implementation/completed/grammar.md`` for invariants and depth semantics.
"""

from __future__ import annotations

import re
import warnings
from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, TypeAlias

from bnf_workbench.diagnostics import Diagnostic, DiagnosticCategory, GrammarError, Severity
from bnf_workbench.source import SourceSpan, SourceText

if TYPE_CHECKING:
    # Typeshed describes the regex parser under its former module name.
    import sre_parse as _parser
else:
    from re import _parser

_RULE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")


class WhitespaceMode(StrEnum):
    """Whether the input lexer automatically skips space, tab, CR, and LF."""

    IGNORE = "ignore"
    SIGNIFICANT = "significant"


@dataclass(frozen=True, slots=True)
class SymbolReference:
    """A named reference resolved to a syntactic or lexical rule at validation."""

    name: str
    span: SourceSpan


@dataclass(frozen=True, slots=True)
class Literal:
    """A decoded, nonempty quoted terminal with its grammar source interval."""

    value: str
    span: SourceSpan


GrammarSymbol: TypeAlias = SymbolReference | Literal


@dataclass(frozen=True, slots=True)
class Alternative:
    """An ordered symbol sequence; an empty tuple represents explicit epsilon."""

    symbols: tuple[GrammarSymbol, ...]
    span: SourceSpan


@dataclass(frozen=True, slots=True)
class RegexPattern:
    r"""A Python regular expression after removing only BNF slash delimiters.

    The frontend converts delimiter escape ``\/`` to ``/`` while preserving
    other regular-expression escapes. The span includes the delimiters.
    """

    expression: str
    span: SourceSpan


@dataclass(frozen=True, slots=True)
class SyntacticRule:
    """One unique named BNF definition with one or more alternatives."""

    name: str
    alternatives: tuple[Alternative, ...]
    span: SourceSpan


@dataclass(frozen=True, slots=True)
class LexicalRule:
    """One unique named rule whose entire definition is one regex literal."""

    name: str
    pattern: RegexPattern
    span: SourceSpan


Rule: TypeAlias = SyntacticRule | LexicalRule


@dataclass(frozen=True, slots=True)
class Grammar:
    """A parsed grammar that has not yet passed semantic validation.

    Attributes:
        source: Original grammar buffer retained for diagnostics.
        rules: Both rule kinds in their original declaration order.
        whitespace: Automatic whitespace policy; defaults to ignore.
        ignored_patterns: Input patterns in directive declaration order.
    """

    source: SourceText
    rules: tuple[Rule, ...]
    whitespace: WhitespaceMode = WhitespaceMode.IGNORE
    ignored_patterns: tuple[RegexPattern, ...] = ()


@dataclass(frozen=True, slots=True)
class RuleAnalysis:
    """Fixed-point facts for one rule in declaration order.

    ``minimum_depth`` is None for an unproductive rule. A lexical rule or a
    syntactic rule deriving only literals or epsilon has minimum depth one.
    A rule is nullable exactly when it derives no parser-visible tokens.
    """

    name: str
    is_nullable: bool
    minimum_depth: int | None


@dataclass(frozen=True, slots=True)
class ValidatedGrammar:
    """A grammar validated for one selected start symbol.

    Only ``validate_grammar`` should construct this record in application code.
    Changing the selected start requires validation again. Consumers reuse the
    analysis instead of independently interpreting rule semantics.
    """

    grammar: Grammar
    start_symbol: str
    analysis: tuple[RuleAnalysis, ...]
    warnings: tuple[Diagnostic, ...] = ()


def _grammar_error(code: str, message: str, span: SourceSpan) -> GrammarError:
    """Build one semantic grammar error at its original source interval."""
    return GrammarError(
        Diagnostic(f"grammar.{code}", DiagnosticCategory.GRAMMAR, message, span=span)
    )


def _index_rules(grammar: Grammar, end_span: SourceSpan) -> dict[str, Rule]:
    """Index unique valid names in mixed declaration order."""
    rules: dict[str, Rule] = {}
    for rule in grammar.rules:
        _check_span(rule.span, end_span)
        if _RULE_NAME.fullmatch(rule.name) is None:
            raise _grammar_error(
                "invalid_rule_name", f"Invalid rule name {rule.name!r}.", rule.span
            )
        if rule.name in rules:
            earlier = rules[rule.name].span.start
            raise _grammar_error(
                "duplicate_rule",
                f"Duplicate definition of <{rule.name}>. "
                f"The first definition is at line {earlier.line}, column {earlier.column}.",
                rule.span,
            )
        rules[rule.name] = rule
    return rules


def _check_span(span: SourceSpan, context: SourceSpan) -> None:
    """Require the original buffer for every grammar record's source interval."""
    if span.source is not context.source:
        raise _grammar_error(
            "invalid_span", "A grammar record refers to a different source buffer.", context
        )


def _validate_structure(grammar: Grammar, end_span: SourceSpan) -> None:
    """Check structural invariants that typed records can violate."""
    for rule in grammar.rules:
        if isinstance(rule, LexicalRule):
            _check_span(rule.pattern.span, rule.span)
            continue
        if not rule.alternatives:
            raise _grammar_error(
                "empty_alternative", f"Rule <{rule.name}> requires an alternative.", rule.span
            )
        for alternative in rule.alternatives:
            _check_span(alternative.span, rule.span)
            for symbol in alternative.symbols:
                _check_span(symbol.span, alternative.span)
                if isinstance(symbol, Literal) and not symbol.value:
                    raise _grammar_error(
                        "empty_literal", "Use E or ε for an empty alternative.", symbol.span
                    )
    for pattern in grammar.ignored_patterns:
        _check_span(pattern.span, end_span)


def _resolve_references(rules: dict[str, Rule]) -> dict[str, tuple[str, ...]]:
    """Resolve every reference and collect each rule's distinct dependencies."""
    references: dict[str, tuple[str, ...]] = {}
    for name, rule in rules.items():
        children: dict[str, None] = {}
        if isinstance(rule, SyntacticRule):
            for alternative in rule.alternatives:
                for symbol in alternative.symbols:
                    if isinstance(symbol, SymbolReference):
                        if symbol.name not in rules:
                            raise _grammar_error(
                                "undefined_symbol",
                                f"Undefined symbol <{symbol.name}>.",
                                symbol.span,
                            )
                        children[symbol.name] = None
        references[name] = tuple(children)
    return references


def _validate_patterns(patterns: tuple[RegexPattern, ...]) -> None:
    """Compile all patterns and require a positive lower bound on consumption."""
    with warnings.catch_warnings():
        # Warnings about future regex syntax do not invalidate current syntax.
        warnings.simplefilter("ignore", FutureWarning)
        warnings.simplefilter("ignore", DeprecationWarning)
        try:
            for pattern in patterns:
                re.compile(pattern.expression)
            for pattern in patterns:
                # An empty-input probe cannot detect assertions that need context.
                minimum_width, _ = _parser.parse(pattern.expression, 0).getwidth()
                if minimum_width == 0:
                    raise _grammar_error(
                        "zero_length_regex", "Regex patterns must consume input.", pattern.span
                    )
        except (re.error, OverflowError, RecursionError, ValueError) as error:
            raise _grammar_error("invalid_regex", f"Invalid regex. {error}", pattern.span) from None


def _select_start(rules: dict[str, Rule], override: str | None, end_span: SourceSpan) -> str:
    """Normalize an explicit start or select the first syntactic definition."""
    if override is not None:
        name = override.strip()
        if name.startswith("<") and name.endswith(">"):
            name = name[1:-1]
        if name in rules:
            return name
        raise _grammar_error("invalid_start", f"Invalid start symbol {override!r}.", end_span)

    for rule in rules.values():
        if isinstance(rule, SyntacticRule):
            return rule.name
    raise _grammar_error(
        "invalid_start", "No default start symbol. Select a rule with --start.", end_span
    )


def _analyze_rule(rule: SyntacticRule, analysis: dict[str, RuleAnalysis]) -> RuleAnalysis:
    """Compute nullability and minimum depth from current child facts."""
    is_nullable = False
    minimum_depth: int | None = None
    for alternative in rule.alternatives:
        is_alternative_nullable = True
        maximum_child_depth = 0
        for symbol in alternative.symbols:
            if isinstance(symbol, Literal):
                is_alternative_nullable = False
                continue
            child = analysis[symbol.name]
            if child.minimum_depth is None:
                break
            is_alternative_nullable = is_alternative_nullable and child.is_nullable
            maximum_child_depth = max(maximum_child_depth, child.minimum_depth)
        else:
            is_nullable = is_nullable or is_alternative_nullable
            candidate = maximum_child_depth + 1
            if minimum_depth is None or candidate < minimum_depth:
                minimum_depth = candidate
    return RuleAnalysis(rule.name, is_nullable, minimum_depth)


def _analyze_rules(
    rules: dict[str, Rule], references: dict[str, tuple[str, ...]]
) -> dict[str, RuleAnalysis]:
    """Propagate changes to dependent rules until all facts stabilize."""
    analysis = {
        name: RuleAnalysis(name, False, 1 if isinstance(rule, LexicalRule) else None)
        for name, rule in rules.items()
    }
    syntactic_rules = {
        name: rule for name, rule in rules.items() if isinstance(rule, SyntacticRule)
    }
    dependents: dict[str, list[str]] = {name: [] for name in syntactic_rules}
    for name, children in references.items():
        for child in children:
            if child in dependents:
                dependents[child].append(name)

    pending = deque(syntactic_rules)
    queued = set(syntactic_rules)
    while pending:
        name = pending.popleft()
        queued.remove(name)
        updated = _analyze_rule(syntactic_rules[name], analysis)
        if updated != analysis[name]:
            analysis[name] = updated
            for dependent in dependents[name]:
                if dependent not in queued:
                    queued.add(dependent)
                    pending.append(dependent)
    return analysis


def _unreachable_warnings(
    rules: dict[str, Rule], references: dict[str, tuple[str, ...]], start: str
) -> tuple[Diagnostic, ...]:
    """Report unreachable declarations in their original order."""
    reachable = {start}
    pending = [start]
    while pending:
        for child in references[pending.pop()]:
            if child not in reachable:
                reachable.add(child)
                pending.append(child)

    return tuple(
        Diagnostic(
            "grammar.unreachable_rule",
            DiagnosticCategory.GRAMMAR,
            f"Rule <{name}> is unreachable from start symbol <{start}>.",
            severity=Severity.WARNING,
            span=rule.span,
        )
        for name, rule in rules.items()
        if name not in reachable
    )


def validate_grammar(grammar: Grammar, *, start_symbol: str | None = None) -> ValidatedGrammar:
    """Validate definitions, regex progress, references, and start productivity.

    Args:
        grammar: Parsed grammar with original declaration order and spans.
        start_symbol: Bare or angle-bracketed rule name. None selects the first
            syntactic rule, regardless of preceding lexical definitions.

    Returns:
        Validation facts and warnings for the normalized selected start.

    Raises:
        GrammarError: For invalid definitions or a nonproductive start.
    """
    end = grammar.source.position_at(len(grammar.source.text))
    end_span = SourceSpan(grammar.source, end, end)
    rules = _index_rules(grammar, end_span)
    _validate_structure(grammar, end_span)
    references = _resolve_references(rules)
    patterns = tuple(rule.pattern for rule in grammar.rules if isinstance(rule, LexicalRule))
    _validate_patterns(patterns + grammar.ignored_patterns)
    start = _select_start(rules, start_symbol, end_span)
    analysis = _analyze_rules(rules, references)
    if analysis[start].minimum_depth is None:
        raise _grammar_error(
            "nonproductive_start",
            f"Start symbol <{start}> has no finite derivation.",
            rules[start].span,
        )
    return ValidatedGrammar(
        grammar, start, tuple(analysis.values()), _unreachable_warnings(rules, references, start)
    )
