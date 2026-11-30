"""Behavioral checks for implemented foundation invariants."""

import pytest

from bnf_workbench.diagnostics import Diagnostic, DiagnosticCategory, GrammarError
from bnf_workbench.generator import GenerationOptions
from bnf_workbench.lexer import LexicalCategory, LiteralCategory
from bnf_workbench.source import SourcePosition, SourceSpan, SourceText


@pytest.mark.parametrize(("offset", "line", "column"), [(-1, 1, 1), (0, 0, 1), (0, 1, 0)])
def test_source_positions_reject_invalid_coordinates(offset: int, line: int, column: int) -> None:
    with pytest.raises(ValueError):
        SourcePosition(offset=offset, line=line, column=column)


@pytest.mark.parametrize(("start", "end"), [(2, 1), (0, 4)])
def test_source_spans_reject_reversed_or_out_of_bounds_offsets(start: int, end: int) -> None:
    source = SourceText("abc")
    with pytest.raises(ValueError):
        SourceSpan(source, SourcePosition(start, 1, start + 1), SourcePosition(end, 1, end + 1))


def test_zero_width_end_of_input_span_preserves_original_source() -> None:
    source = SourceText("α\r\n", name="unicode.txt")
    position = SourcePosition(offset=3, line=2, column=1)
    span = SourceSpan(source, position, position)
    assert span.source.text[span.start.offset : span.end.offset] == ""
    assert span.source is source


def test_category_keys_distinguish_lexical_names_from_literal_values() -> None:
    categories = {LiteralCategory("int"), LexicalCategory("int"), LiteralCategory("int")}
    assert len(categories) == 2
    assert LexicalCategory("Name") != LexicalCategory("name")


def test_expected_failure_retains_structured_diagnostic() -> None:
    diagnostic = Diagnostic(
        code="grammar.undefined_symbol",
        category=DiagnosticCategory.GRAMMAR,
        message="Undefined symbol <value>.",
    )
    error = GrammarError(diagnostic)
    assert error.diagnostic is diagnostic
    assert str(error) == diagnostic.message


@pytest.mark.parametrize(("count", "max_depth"), [(0, 20), (-1, 20), (1, 0), (1, -1)])
def test_generation_options_reject_nonpositive_limits(count: int, max_depth: int) -> None:
    with pytest.raises(ValueError):
        GenerationOptions(count=count, max_depth=max_depth)


@pytest.mark.parametrize("minimum", [0, -1])
def test_generation_options_reject_nonpositive_minimum_depth(minimum: int) -> None:
    with pytest.raises(ValueError):
        GenerationOptions(min_depth=minimum)
