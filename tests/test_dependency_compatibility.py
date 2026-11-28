"""Exercise the pinned Lark Earley custom-token interface before integration."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from lark import Lark
from lark import Token as LarkToken
from lark.common import LexerConf
from lark.exceptions import UnexpectedInput
from lark.lexer import Lexer, LexerState


def _validated_tokens(value: object) -> Iterator[LarkToken]:
    if not isinstance(value, tuple):
        raise TypeError("The compatibility adapter accepts a pre-tokenized tuple.")
    for token in value:
        if not isinstance(token, LarkToken):
            raise TypeError("The compatibility stream must contain Lark tokens.")
        yield token


class _TokenStreamLexer(Lexer):
    __future_interface__ = 2

    def __init__(self: _TokenStreamLexer, lexer_conf: LexerConf) -> None:
        """Accept the configuration required by Lark's custom lexer interface."""

    def lex(
        self: _TokenStreamLexer, lexer_state: LexerState, parser_state: object
    ) -> Iterator[LarkToken]:
        yield from _validated_tokens(lexer_state.text)


@pytest.mark.parametrize(
    ("production", "values"),
    [
        ("root: root NUMBER | NUMBER", ("10", "20")),
        ("root: NUMBER root |", ("10", "20")),
        ("root: root root | NUMBER", ("10", "20", "30")),
        ("root:", ()),
    ],
)
def test_earley_accepts_independent_token_streams(production: str, values: tuple[str, ...]) -> None:
    backend = Lark(
        f"{production}\n%declare NUMBER",
        parser="earley",
        lexer=_TokenStreamLexer,
        start="root",
        ambiguity="resolve",
        keep_all_tokens=True,
        propagate_positions=True,
    )
    tokens = tuple(LarkToken("NUMBER", value) for value in values)
    result = backend.parse(tokens)
    leaves = tuple(result.scan_values(lambda node: isinstance(node, LarkToken)))
    assert leaves == tokens


def test_earley_preserves_supplied_token_positions_and_rejects_trailing_tokens() -> None:
    backend = Lark(
        "root: NUMBER\n%declare NUMBER",
        parser="earley",
        lexer=_TokenStreamLexer,
        start="root",
        keep_all_tokens=True,
        propagate_positions=True,
    )
    token = LarkToken(
        "NUMBER", "10", start_pos=7, line=2, column=3, end_pos=9, end_line=2, end_column=5
    )
    result = backend.parse((token,))
    assert result.children == [token]
    assert result.meta.start_pos == 7
    assert result.meta.end_pos == 9
    assert result.meta.line == 2
    assert result.meta.column == 3
    with pytest.raises(UnexpectedInput):
        backend.parse((token, token))
