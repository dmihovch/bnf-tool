"""Behavioral checks for original-text coordinates and logical line retrieval."""

from dataclasses import FrozenInstanceError, fields

import pytest

from bnf_workbench.source import SourcePosition, SourceSpan, SourceText


@pytest.mark.parametrize(
    ("text", "coordinates", "lines"),
    [
        ("", ((1, 1),), ("",)),
        ("abc", ((1, 1), (1, 2), (1, 3), (1, 4)), ("abc",)),
        ("a\nb", ((1, 1), (1, 2), (2, 1), (2, 2)), ("a", "b")),
        ("a\rb", ((1, 1), (1, 2), (2, 1), (2, 2)), ("a", "b")),
        ("a\r\nb", ((1, 1), (1, 2), (1, 3), (2, 1), (2, 2)), ("a", "b")),
        ("a\r\nb\n", ((1, 1), (1, 2), (1, 3), (2, 1), (2, 2), (3, 1)), ("a", "b", "")),
        ("\n\r\r\n", ((1, 1), (2, 1), (3, 1), (3, 2), (4, 1)), ("", "", "", "")),
        ("\r\n\n\r", ((1, 1), (1, 2), (2, 1), (3, 1), (4, 1)), ("", "", "", "")),
        (
            "a\rb\r\nc\nd",
            ((1, 1), (1, 2), (2, 1), (2, 2), (2, 3), (3, 1), (3, 2), (4, 1), (4, 2)),
            ("a", "b", "c", "d"),
        ),
        ("α\t🙂e\u0301", ((1, 1), (1, 2), (1, 3), (1, 4), (1, 5), (1, 6)), ("α\t🙂e\u0301",)),
        ("\tα\r\n🙂", ((1, 1), (1, 2), (1, 3), (1, 4), (2, 1), (2, 2)), ("\tα", "🙂")),
        (
            "\v\f\x85\u2028\u2029",
            ((1, 1), (1, 2), (1, 3), (1, 4), (1, 5), (1, 6)),
            ("\v\f\x85\u2028\u2029",),
        ),
    ],
)
def test_positions_and_lines_preserve_original_text(
    text: str, coordinates: tuple[tuple[int, int], ...], lines: tuple[str, ...]
) -> None:
    source = SourceText(text, name="../unresolved/source.txt")

    assert len(coordinates) == len(text) + 1
    for offset, (line, column) in enumerate(coordinates):
        assert source.position_at(offset) == SourcePosition(offset, line, column)
    for line_number, expected_line in enumerate(lines, start=1):
        assert source.line_text(line_number) == expected_line

    assert source.text == text
    assert source.name == "../unresolved/source.txt"


@pytest.mark.parametrize("ending", ["\n", "\r", "\r\n"])
def test_trailing_line_ending_creates_empty_final_line(ending: str) -> None:
    source = SourceText("value" + ending)

    assert source.line_text(1) == "value"
    assert source.line_text(2) == ""
    assert source.position_at(len(source.text)) == SourcePosition(len(source.text), 2, 1)
    with pytest.raises(ValueError, match=r"valid range 1\.\.2"):
        source.line_text(3)


@pytest.mark.parametrize("text", ["", "abc", "α\r\n🙂"])
def test_positions_reject_offsets_outside_source(text: str) -> None:
    source = SourceText(text)

    for offset in (-1, len(text) + 1):
        with pytest.raises(ValueError, match=rf"valid range 0\.\.{len(text)}"):
            source.position_at(offset)


@pytest.mark.parametrize(("text", "line_count"), [("", 1), ("abc", 1), ("a\r\nb\n", 3)])
def test_lines_reject_nonexistent_line_numbers(text: str, line_count: int) -> None:
    source = SourceText(text)

    for line_number in (-1, 0, line_count + 1):
        with pytest.raises(ValueError, match=rf"valid range 1\.\.{line_count}"):
            source.line_text(line_number)


def test_source_spans_use_original_unicode_offsets_and_eof() -> None:
    source = SourceText("α\r\n\t🙂e\u0301\r", name="<interactive>")
    start = source.position_at(4)
    end = source.position_at(7)
    span = SourceSpan(source, start, end)

    assert start == SourcePosition(4, 2, 2)
    assert end == SourcePosition(7, 2, 5)
    assert span.source is source
    assert span.source.text[start.offset : end.offset] == "🙂e\u0301"

    end_of_input = source.position_at(len(source.text))
    empty_span = SourceSpan(source, end_of_input, end_of_input)
    assert empty_span.start == SourcePosition(8, 3, 1)
    assert empty_span.end == empty_span.start


def test_line_index_preserves_frozen_record_contract() -> None:
    source = SourceText("α\r\n", "sample.bnf")
    equivalent_source = SourceText(text="α\r\n", name="sample.bnf")

    source.position_at(2)
    source.line_text(2)

    assert source == equivalent_source
    assert hash(source) == hash(equivalent_source)
    assert source != SourceText(source.text, "other.bnf")
    assert repr(source) == "SourceText(text='α\\r\\n', name='sample.bnf')"
    assert tuple(field.name for field in fields(SourceText) if field.init) == ("text", "name")
    assert all(not field.compare for field in fields(SourceText) if not field.init)


@pytest.mark.parametrize("attribute_name", ["text", "name"])
def test_source_buffers_are_immutable(attribute_name: str) -> None:
    source = SourceText("original", "sample.bnf")

    with pytest.raises(FrozenInstanceError):
        setattr(source, attribute_name, "changed")
