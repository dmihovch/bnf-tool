"""Traditional BNF text frontend; no Lark syntax is exposed to users.

Parsing establishes structural correctness. Semantic validation belongs to
``grammar.validate_grammar``. See ``docs/implementation/completed/grammar_parser.md``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path

from bnf_workbench.diagnostics import Diagnostic, DiagnosticCategory, GrammarError, OperationalError
from bnf_workbench.grammar import (
    Alternative,
    Grammar,
    GrammarSymbol,
    LexicalRule,
    Literal,
    RegexPattern,
    Rule,
    SymbolReference,
    SyntacticRule,
    WhitespaceMode,
)
from bnf_workbench.source import SourceSpan, SourceText

_DEFINITION = "::="
_LINE_ENDINGS = "\r\n"
_RULE_NAME = re.compile(r"<[A-Za-z_][A-Za-z0-9_-]*>")
_ANGLE_ITEM = re.compile(r"<[^<>\r\n]*>?")
_BARE_ITEM = re.compile(r"""[^\s<>|'"/#%:]+""")
_TERMINAL_ESCAPES = {"\\": "\\", '"': '"', "'": "'", "n": "\n", "t": "\t", "r": "\r"}


class _ItemKind(Enum):
    """Scanner item kinds, including unsupported bare text and EOF."""

    NAME = auto()
    DEFINITION = auto()
    BAR = auto()
    LITERAL = auto()
    REGEX = auto()
    EPSILON = auto()
    DIRECTIVE = auto()
    BARE = auto()
    EOF = auto()


@dataclass(frozen=True, slots=True)
class _Item:
    """A grammar item with its interpreted value and original spelling span."""

    kind: _ItemKind
    value: str
    span: SourceSpan


def _span(source: SourceText, start: int, end: int) -> SourceSpan:
    """Resolve a half-open scanner interval in the original buffer."""
    return SourceSpan(source, source.position_at(start), source.position_at(end))


def _grammar_error(code: str, message: str, span: SourceSpan) -> GrammarError:
    """Build a grammar diagnostic at the responsible item."""
    return GrammarError(
        Diagnostic(f"grammar.{code}", DiagnosticCategory.GRAMMAR, message, span=span)
    )


def _scan_delimited(source: SourceText, start: int) -> _Item:
    """Read a quoted terminal or slash-delimited regex with its own escape rules."""
    text = source.text
    delimiter = text[start]
    is_regex = delimiter == "/"
    pieces: list[str] = []
    offset = start + 1
    while offset < len(text) and text[offset] not in _LINE_ENDINGS:
        character = text[offset]
        if character == delimiter:
            span = _span(source, start, offset + 1)
            if is_regex:
                return _Item(_ItemKind.REGEX, "".join(pieces), span)
            if not pieces:
                raise _grammar_error("empty_literal", "Use E or ε for an empty alternative.", span)
            return _Item(_ItemKind.LITERAL, "".join(pieces), span)
        if character != "\\":
            pieces.append(character)
            offset += 1
            continue

        escape_offset = offset + 1
        if escape_offset == len(text) or text[escape_offset] in _LINE_ENDINGS:
            if is_regex:
                offset = escape_offset
                break
            raise _grammar_error(
                "invalid_escape",
                "Incomplete terminal escape.",
                _span(source, offset, escape_offset),
            )
        escaped = text[escape_offset]
        if is_regex:
            # Consuming escape pairs keeps slashes after even backslash runs as delimiters.
            pieces.append(escaped if escaped == "/" else text[offset : escape_offset + 1])
        else:
            decoded = _TERMINAL_ESCAPES.get(escaped)
            if decoded is None:
                raise _grammar_error(
                    "invalid_escape",
                    f"Unsupported terminal escape {text[offset : escape_offset + 1]!r}.",
                    _span(source, offset, escape_offset + 1),
                )
            pieces.append(decoded)
        offset = escape_offset + 1

    span = _span(source, start, offset)
    if is_regex:
        raise _grammar_error("unterminated_regex", "Unterminated regex literal.", span)
    raise _grammar_error("unterminated_literal", "Unterminated quoted terminal.", span)


def _scan(source: SourceText) -> list[_Item]:
    """Scan grammar items while shielding quoted, regex, and comment content."""
    text = source.text
    items: list[_Item] = []
    offset = 0
    while offset < len(text):
        character = text[offset]
        if character.isspace():
            offset += 1
            continue
        if character == "#":
            while offset < len(text) and text[offset] not in _LINE_ENDINGS:
                offset += 1
            continue
        if character in "\"'/":
            item = _scan_delimited(source, offset)
            items.append(item)
            offset = item.span.end.offset
            continue

        end = offset + 1
        value = character
        if character == "<":
            name = _RULE_NAME.match(text, offset)
            if name is None:
                invalid_name = _ANGLE_ITEM.match(text, offset)
                assert invalid_name is not None
                raise _grammar_error(
                    "invalid_rule_name",
                    "Expected a rule name in angle brackets with an ASCII letter or underscore "
                    "first and only ASCII letters, digits, underscores, or hyphens after it.",
                    _span(source, offset, invalid_name.end()),
                )
            kind = _ItemKind.NAME
            end = name.end()
            value = text[offset + 1 : end - 1]
        elif text.startswith(_DEFINITION, offset):
            kind = _ItemKind.DEFINITION
            value = _DEFINITION
            end = offset + len(_DEFINITION)
        elif character == "|":
            kind = _ItemKind.BAR
        else:
            is_directive = character == "%"
            bare_item = _BARE_ITEM.match(text, end if is_directive else offset)
            if bare_item is not None:
                end = bare_item.end()
                value = text[offset:end]
            if is_directive:
                kind = _ItemKind.DIRECTIVE
            elif value in ("E", "ε"):
                kind = _ItemKind.EPSILON
            else:
                kind = _ItemKind.BARE
        items.append(_Item(kind, value, _span(source, offset, end)))
        offset = end

    items.append(_Item(_ItemKind.EOF, "", _span(source, offset, offset)))
    return items


class _Frontend:
    """Parse productions and line-scoped directives from scanner items."""

    def __init__(self: _Frontend, source: SourceText, items: list[_Item]) -> None:
        """Start at the first item and retain directive order during parsing."""
        self._source = source
        self._items = items
        self._index = 0
        self._whitespace: WhitespaceMode | None = None
        self._ignored_patterns: list[RegexPattern] = []

    def _peek(self: _Frontend) -> _Item:
        """Read the next unconsumed item, including EOF."""
        return self._items[self._index]

    def _advance(self: _Frontend) -> _Item:
        """Consume and return the current non-EOF item."""
        item = self._peek()
        self._index += 1
        return item

    def _at_rule_boundary(self: _Frontend) -> bool:
        """Detect a new definition, a directive, or the end of the grammar."""
        kind = self._peek().kind
        return kind in (_ItemKind.DIRECTIVE, _ItemKind.EOF) or (
            kind is _ItemKind.NAME and self._items[self._index + 1].kind is _ItemKind.DEFINITION
        )

    def _parse_directive(self: _Frontend) -> None:
        """Consume a complete directive on its own logical grammar line."""
        directive_index = self._index
        directive = self._advance()
        line = directive.span.start.line
        if directive.value not in ("%whitespace", "%ignore"):
            raise _grammar_error(
                "unknown_directive", f"Unknown directive {directive.value!r}.", directive.span
            )
        if directive_index and self._items[directive_index - 1].span.end.line == line:
            raise _grammar_error(
                "invalid_directive", "A directive must start its own line.", directive.span
            )
        argument = self._peek()
        if argument.kind is _ItemKind.EOF or argument.span.start.line != line:
            raise _grammar_error(
                "invalid_directive", f"{directive.value} requires one argument.", directive.span
            )
        self._advance()
        extra = self._peek()
        if extra.kind is not _ItemKind.EOF and extra.span.start.line == line:
            raise _grammar_error(
                "invalid_directive", f"{directive.value} accepts one argument.", extra.span
            )

        if directive.value == "%ignore":
            if argument.kind is not _ItemKind.REGEX:
                raise _grammar_error(
                    "invalid_directive", "%ignore requires a regex literal.", argument.span
                )
            self._ignored_patterns.append(RegexPattern(argument.value, argument.span))
        else:
            if argument.kind is not _ItemKind.BARE or argument.value not in (
                WhitespaceMode.IGNORE,
                WhitespaceMode.SIGNIFICANT,
            ):
                raise _grammar_error(
                    "invalid_directive",
                    "%whitespace requires ignore or significant.",
                    argument.span,
                )
            mode = WhitespaceMode(argument.value)
            if self._whitespace is not None and self._whitespace != mode:
                raise _grammar_error(
                    "conflicting_whitespace", "Conflicting %whitespace directive.", directive.span
                )
            self._whitespace = mode

    def _parse_alternative(self: _Frontend) -> Alternative:
        """Consume one nonempty symbol sequence or one explicit epsilon item."""
        first = self._peek()
        symbols: list[GrammarSymbol] = []
        while not self._at_rule_boundary() and self._peek().kind is not _ItemKind.BAR:
            item = self._advance()
            if item.kind is _ItemKind.NAME:
                symbols.append(SymbolReference(item.value, item.span))
            elif item.kind is _ItemKind.LITERAL:
                symbols.append(Literal(item.value, item.span))
            elif item.kind is _ItemKind.EPSILON:
                if not symbols and (self._at_rule_boundary() or self._peek().kind is _ItemKind.BAR):
                    return Alternative((), item.span)
                raise _grammar_error(
                    "mixed_epsilon", "Epsilon must be the only item in its alternative.", item.span
                )
            elif item.kind is _ItemKind.REGEX:
                raise _grammar_error(
                    "mixed_regex",
                    "A regex must be the entire right-hand side of a rule.",
                    item.span,
                )
            else:
                raise _grammar_error(
                    "unsupported_bnf", f"Unsupported BNF item {item.value!r}.", item.span
                )
        if not symbols:
            raise _grammar_error(
                "empty_alternative", "Write E or ε for an empty alternative.", first.span
            )
        span = SourceSpan(self._source, first.span.start, symbols[-1].span.end)
        return Alternative(tuple(symbols), span)

    def _parse_rule(self: _Frontend) -> Rule:
        """Parse a named definition as a lexical or syntactic rule."""
        name = self._advance()
        if name.kind is _ItemKind.BARE:
            raise _grammar_error(
                "unsupported_bnf", f"Unsupported BNF item {name.value!r}.", name.span
            )
        if name.kind is not _ItemKind.NAME:
            raise _grammar_error("expected_rule", "Expected a rule definition.", name.span)
        definition = self._peek()
        if definition.kind is not _ItemKind.DEFINITION:
            raise _grammar_error(
                "expected_definition", "Expected ::= after the rule name.", definition.span
            )
        self._advance()

        if self._peek().kind is _ItemKind.REGEX:
            regex = self._advance()
            if not self._at_rule_boundary():
                raise _grammar_error(
                    "mixed_regex",
                    "A regex must be the entire right-hand side of a rule.",
                    regex.span,
                )
            return LexicalRule(
                name.value,
                RegexPattern(regex.value, regex.span),
                SourceSpan(self._source, name.span.start, regex.span.end),
            )

        alternatives = [self._parse_alternative()]
        while self._peek().kind is _ItemKind.BAR:
            self._advance()
            alternatives.append(self._parse_alternative())
        span = SourceSpan(self._source, name.span.start, alternatives[-1].span.end)
        return SyntacticRule(name.value, tuple(alternatives), span)

    def parse(self: _Frontend) -> Grammar:
        """Build the grammar record in original declaration order."""
        rules: list[Rule] = []
        while self._peek().kind is not _ItemKind.EOF:
            if self._peek().kind is _ItemKind.DIRECTIVE:
                self._parse_directive()
            else:
                rules.append(self._parse_rule())
        return Grammar(
            self._source,
            tuple(rules),
            self._whitespace or WhitespaceMode.IGNORE,
            tuple(self._ignored_patterns),
        )


def parse_grammar(source: SourceText) -> Grammar:
    """Parse strict BNF text into ordered rules, directives, and source spans.

    This function performs no file reads, regex compilation, start selection,
    or parser-backend construction. It retains duplicate definitions so the
    semantic validator can report the second definition's original location.

    Raises:
        GrammarError: For malformed BNF syntax or unsupported constructs.
    """
    return _Frontend(source, _scan(source)).parse()


def load_grammar(path: Path) -> Grammar:
    """Read one UTF-8 grammar without newline translation and parse its text.

    File handles must close on both success and failure. This function has no
    network access and does not perform semantic validation.

    Raises:
        OperationalError: For filesystem or UTF-8 decoding failures.
        GrammarError: For malformed BNF syntax.
    """
    try:
        with path.open(encoding="utf-8", newline="") as grammar_file:
            text = grammar_file.read()
    except (OSError, UnicodeDecodeError) as error:
        reason = error.strerror if isinstance(error, OSError) else str(error)
        raise OperationalError(
            Diagnostic(
                "operational.read_failed",
                DiagnosticCategory.OPERATIONAL,
                f"Could not read grammar file {str(path)!r}. {reason or error}",
            )
        ) from error
    return parse_grammar(SourceText(text, name=str(path)))
