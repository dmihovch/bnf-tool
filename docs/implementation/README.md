# Implementation guides

The completed guides record delivered behavior and verification evidence.
The [completed implementation plan](../../completed/IMPLEMENTATION_PLAN.md)
records task dependencies, assignments, and acceptance checkpoints.

| Guide | Implementation file | Evidence |
| --- | --- | --- |
| [Source coordinates](completed/source.md) | `source.py` | S1 integration and behavioral tests |
| [BNF frontend](completed/grammar_parser.md) | `grammar_parser.py` | F1 integration at `e03e34f` and behavioral tests |
| [Diagnostics](completed/diagnostics.md) | `diagnostics.py` | D1 integration at `75510c6` and behavioral tests |
| [Grammar model and validation](completed/grammar.md) | `grammar.py` | V1 integration at `d90d88e` and behavioral tests |
| [Concrete trees](completed/tree.md) | `tree.py` | T1 integration at `c098061` and behavioral tests |
| [Independent lexer](completed/lexer.md) | `lexer.py` | L1 integration at `b2dd777` and behavioral tests |
| [Earley parser](completed/parser.md) | `parser.py` | P1 integration and lexer/parser/tree boundary checks |
| [Random generation](completed/generator.md) | `generator.py` | G1 integration, depth controls, visible rule coverage, and generated inputs reparsed |
| [Interactive testing](completed/repl.md) | `repl.py` | R1 and I1 integration, live prompt and reload verification |
| [Command-line interface](completed/cli.md) | `cli.py`, `__main__.py` | C1, C2, and I1 integration through both entry points |
| [Packaging and verification](completed/packaging-testing.md) | `pyproject.toml`, tests, examples | Q1 interpreter, build, install, and offline runtime verification |

Shared invariants are defined in [contracts](../contracts.md). Product
requirements remain in [the specification](../specification.md).

## Editor support

[Tree-sitter and Neovim support](tree-sitter.md) records the editor package's
implementation and verification. The guide remains active pending integration
acceptance.

## User installation

[Per-user installation](installation.md) records the CLI and Neovim runtime
installer, its filesystem checks, and clean-install verification.
The guide remains active pending integration acceptance.
