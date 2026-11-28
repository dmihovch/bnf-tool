"""Bounded random expansion and verified generated-input contracts.

Generation uses the validated grammar analysis and reuses the real parser.
See ``docs/implementation/generator.md`` for limits and Exrex isolation.
"""

from __future__ import annotations

from dataclasses import dataclass

from bnf_workbench.grammar import WhitespaceMode
from bnf_workbench.parser import CompiledParser

DEFAULT_COUNT: int = 1
DEFAULT_MAX_DEPTH: int = 20


@dataclass(frozen=True, slots=True)
class GenerationOptions:
    """Public generation controls; safety budgets remain internal constants.

    Equal seeds reproduce results for equal grammars, options, and dependency
    versions. A None seed requests a nondeterministically seeded random source.
    """

    count: int = DEFAULT_COUNT
    max_depth: int = DEFAULT_MAX_DEPTH
    seed: int | None = None

    def __post_init__(self: GenerationOptions) -> None:
        """Require positive output counts and positive rule-expansion depths."""
        if self.count < 1 or self.max_depth < 1:
            raise ValueError("Generation count and maximum depth must be positive.")


def generate_inputs(parser: CompiledParser, options: GenerationOptions) -> tuple[str, ...]:
    """Return exactly the requested number of independently verified inputs.

    Candidates are derived from parser.grammar, serialized under its whitespace
    policy, and accepted by parser.parse before being returned. A failed batch
    raises instead of returning fewer results or an unverified candidate.

    Raises:
        GenerationError: For exhausted budgets, unsupported regex generation,
            or a start symbol that exceeds the allowed derivation depth.
        NotImplementedError: Until bounded generation is implemented.
    """
    raise NotImplementedError("Input generation: docs/implementation/generator.md")


def serialize_tokens(lexemes: tuple[str, ...], whitespace: WhitespaceMode) -> str:
    """Join derived lexemes with spaces in ignore mode and exactly otherwise.

    Serialization does not establish validity; generate_inputs must reparse
    the result to detect token collisions and ignored-pattern interference.

    Raises:
        NotImplementedError: Until token serialization is implemented.
    """
    raise NotImplementedError("Token serialization: docs/implementation/generator.md")
