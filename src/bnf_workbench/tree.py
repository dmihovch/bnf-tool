"""Backend-independent concrete parse trees and plain-text rendering.

Rule nesting, token categories, punctuation, and explicit epsilon are retained.
See ``docs/implementation/completed/tree.md`` for node and display invariants.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TypeAlias

from bnf_workbench.lexer import LexicalCategory, Token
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


def _quote_lexeme(lexeme: str) -> str:
    """Quote a lexeme and escape nonprintable Unicode on the same line."""
    quoted = json.dumps(lexeme, ensure_ascii=False)
    if quoted.isprintable():
        return quoted
    return "".join(
        character if character.isprintable() else json.dumps(character)[1:-1]
        for character in quoted
    )


def format_tree(tree: ParseTree) -> str:
    """Render the concrete tree with branch glyphs and escaped quoted values.

    The result contains no trailing newline or terminal escape sequences.
    Named lexical tokens display their BNF category above their lexeme.
    """
    lines: list[str] = []
    pending: list[tuple[ParseTree, str, bool | None]] = [(tree, "", None)]
    while pending:
        node, prefix, is_last_sibling = pending.pop()
        if is_last_sibling is None:
            line_prefix = child_prefix = prefix
        elif is_last_sibling:
            line_prefix = prefix + "└── "
            child_prefix = prefix + "    "
        else:
            line_prefix = prefix + "├── "
            child_prefix = prefix + "│   "

        if isinstance(node, RuleNode):
            lines.append(f"{line_prefix}<{node.name}>")
            for reverse_index, child in enumerate(reversed(node.children)):
                pending.append((child, child_prefix, reverse_index == 0))
        elif isinstance(node, EpsilonNode):
            lines.append(f"{line_prefix}ε")
        else:
            token = node.token
            if isinstance(token.category, LexicalCategory):
                lines.append(f"{line_prefix}<{token.category.rule_name}>")
                line_prefix = child_prefix + "└── "
            lines.append(f"{line_prefix}{_quote_lexeme(token.lexeme)}")

    return "\n".join(lines)
