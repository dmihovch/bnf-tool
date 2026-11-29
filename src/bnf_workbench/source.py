"""Source text and coordinates shared by grammar and input diagnostics.

Offsets count Python string characters, starting at zero. Lines and columns
start at one. Spans are half-open and retain the unmodified source text.
See ``docs/implementation/completed/source.md`` for newline and coordinate rules.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class SourceText:
    """An immutable source buffer and its display name.

    Attributes:
        text: Original decoded text, including whitespace and line endings.
        name: Filename or a label such as ``<string>`` or ``<stdin>``.
    """

    text: str
    name: str = "<string>"
    _line_starts: tuple[int, ...] = field(init=False, repr=False, compare=False)

    def __post_init__(self: SourceText) -> None:
        """Index logical line starts without changing the source text."""
        line_starts = (0, *(ending.end() for ending in re.finditer(r"\r\n|\r|\n", self.text)))
        object.__setattr__(self, "_line_starts", line_starts)

    def position_at(self: SourceText, offset: int) -> SourcePosition:
        """Resolve an offset, including end-of-input, to a source position.

        Raises:
            ValueError: If offset is outside ``0 <= offset <= len(text)``.
        """
        if not 0 <= offset <= len(self.text):
            raise ValueError(f"Offset {offset} is outside the valid range 0..{len(self.text)}.")
        line_index = bisect_right(self._line_starts, offset) - 1
        return SourcePosition(
            offset=offset,
            line=line_index + 1,
            column=offset - self._line_starts[line_index] + 1,
        )

    def line_text(self: SourceText, line_number: int) -> str:
        """Return one logical line without its line ending.

        Raises:
            ValueError: If the one-based line number does not exist.
        """
        if not 1 <= line_number <= len(self._line_starts):
            raise ValueError(
                f"Line number {line_number} is outside the valid range 1..{len(self._line_starts)}."
            )
        line_start = self._line_starts[line_number - 1]
        if line_number == len(self._line_starts):
            line_end = len(self.text)
        else:
            line_end = self._line_starts[line_number] - 1
            if (
                line_end > line_start
                and self.text[line_end] == "\n"
                and self.text[line_end - 1] == "\r"
            ):
                line_end -= 1
        return self.text[line_start:line_end]


@dataclass(frozen=True, slots=True)
class SourcePosition:
    """A character offset and its one-based logical line and column.

    Tabs and Unicode code points each advance the logical column by one.
    Consumers obtain consistent coordinates through ``SourceText.position_at``.
    """

    offset: int
    line: int
    column: int

    def __post_init__(self: SourcePosition) -> None:
        """Reject negative offsets and nonpositive line or column numbers."""
        if self.offset < 0 or self.line < 1 or self.column < 1:
            raise ValueError("Offsets must be nonnegative; lines and columns must be positive.")


@dataclass(frozen=True, slots=True)
class SourceSpan:
    """A half-open interval in one source buffer.

    Equal endpoints describe epsilon or an end-of-input diagnostic. Position
    producers own correspondence between offsets and line/column coordinates.
    """

    source: SourceText
    start: SourcePosition
    end: SourcePosition

    def __post_init__(self: SourceSpan) -> None:
        """Reject reversed intervals and endpoints outside the source buffer."""
        if not self.start.offset <= self.end.offset <= len(self.source.text):
            raise ValueError("Span endpoints must be ordered and within the source.")
