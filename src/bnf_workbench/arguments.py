"""Shared generation option syntax for batch and interactive commands."""

import argparse

from bnf_workbench.generator import DEFAULT_COUNT, DEFAULT_MAX_DEPTH, DEFAULT_MIN_DEPTH


class GenerationArguments(argparse.Namespace):
    """Typed generation destinations shared by the CLI and REPL."""

    count: int = DEFAULT_COUNT
    max_depth: int = DEFAULT_MAX_DEPTH
    min_depth: int = DEFAULT_MIN_DEPTH
    seed: int | None = None
    all_rules: bool = False
    positional_count: int | None = None


def positive_integer(value: str) -> int:
    """Parse a positive count or depth with argparse usage-error semantics."""
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("must be a positive integer") from error
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def add_generation_arguments(
    argument_parser: argparse.ArgumentParser, *, positional_count: bool = False
) -> None:
    """Register identical generation controls and aliases on either command surface."""
    counts = argument_parser.add_mutually_exclusive_group()
    counts.add_argument("-n", "--count", type=positive_integer, default=DEFAULT_COUNT)
    if positional_count:
        counts.add_argument("positional_count", nargs="?", type=positive_integer)
    argument_parser.add_argument("-s", "--seed", type=int)
    argument_parser.add_argument(
        "-d",
        "--max-depth",
        type=positive_integer,
        default=DEFAULT_MAX_DEPTH,
        help=f"Maximum named-rule depth (default: {DEFAULT_MAX_DEPTH}).",
    )
    argument_parser.add_argument(
        "-m",
        "--min-depth",
        type=positive_integer,
        default=DEFAULT_MIN_DEPTH,
        help="Minimum depth, capped at the deepest possible derivation.",
    )
    argument_parser.add_argument(
        "-a",
        "--all-rules",
        action="store_true",
        help="Require every named rule to produce visible text in each parsed case.",
    )
