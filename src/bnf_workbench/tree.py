"""Backend-independent concrete parse trees and plain-text rendering boundary.

Rule nesting, token categories, punctuation, and explicit epsilon are retained.
See ``docs/implementation/tree.md`` for node and display invariants.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypeAlias

from bnf_workbench.lexer import Token
from bnf_workbench.source import SourceSpan


@dataclass(frozen=True, slots=True)
class RuleNode:
    """One syntactic-rule expansion using the original bare BNF name."""

    name: str
    children: tuple[ParseTree, ...]
    span: SourceSpan


@dataclass(frozen=True, slots=True)
class TokenNode:
    """A matched literal or named lexical token with its original lexeme."""

    token: Token


@dataclass(frozen=True, slots=True)
class EpsilonNode:
    """An empty alternative anchored to a zero-width input source interval."""

    span: SourceSpan


ParseTree: TypeAlias = RuleNode | TokenNode | EpsilonNode


def format_tree(tree: ParseTree) -> str:
    """Render the concrete tree with branch glyphs and escaped quoted values.

    The result contains no trailing newline or terminal escape sequences.
    Named lexical tokens display their BNF category above their lexeme.

    Raises:
        NotImplementedError: Until tree rendering is implemented.
    """
    raise NotImplementedError("Tree rendering: docs/implementation/tree.md")
