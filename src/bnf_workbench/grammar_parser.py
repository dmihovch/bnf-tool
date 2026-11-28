"""Traditional BNF text frontend; no Lark syntax is exposed to users.

Parsing establishes structural correctness. Semantic validation belongs to
``grammar.validate_grammar``. See ``docs/implementation/grammar_parser.md``.
"""

from __future__ import annotations

from pathlib import Path

from bnf_workbench.grammar import Grammar
from bnf_workbench.source import SourceText


def parse_grammar(source: SourceText) -> Grammar:
    """Parse strict BNF text into ordered rules, directives, and source spans.

    This function performs no file reads, regex compilation, start selection,
    or parser-backend construction. It retains duplicate definitions so the
    semantic validator can report the second definition's original location.

    Raises:
        GrammarError: For malformed BNF syntax or unsupported constructs.
        NotImplementedError: Until the grammar frontend is implemented.
    """
    raise NotImplementedError("BNF parsing: docs/implementation/grammar_parser.md")


def load_grammar(path: Path) -> Grammar:
    """Read one UTF-8 grammar without newline translation and parse its text.

    File handles must close on both success and failure. This function has no
    network access and does not perform semantic validation.

    Raises:
        OperationalError: For filesystem or UTF-8 decoding failures.
        GrammarError: For malformed BNF syntax.
        NotImplementedError: Until grammar loading is implemented.
    """
    raise NotImplementedError("Grammar loading: docs/implementation/grammar_parser.md")
