# Implementation guides

Active guides state the owned concern, imported contracts, public interfaces,
planned behavior, failure cases, and acceptance tests. Guides in `completed/`
record implemented behavior and verification evidence. Active guides also record
implemented behavior for tasks ready for integration.

The [top-level implementation plan](../../IMPLEMENTATION_PLAN.md) defines task
dependencies, parallel assignments, file ownership, agent communication and
integration checkpoints.

| Guide | Implementation file | Dependencies (records or behavior) |
| --- | --- | --- |
| [Interactive testing](repl.md) | `repl.py` | Frontend, parser, generator, renderers |
| [CLI](cli.md) | `cli.py`, `__main__.py` | Domain APIs; help is already implemented |
| [Packaging and verification](packaging-testing.md) | `pyproject.toml`, tests, examples | All implemented concerns for release |

## Completed guides

| Guide | Implementation file | Evidence |
| --- | --- | --- |
| [Source coordinates](completed/source.md) | `source.py` | S1 integration and behavioral tests |
| [BNF frontend](completed/grammar_parser.md) | `grammar_parser.py` | F1 integration at `e03e34f` and behavioral tests |
| [Diagnostics](completed/diagnostics.md) | `diagnostics.py` | D1 integration at `75510c6` and behavioral tests |
| [Grammar model and validation](completed/grammar.md) | `grammar.py` | V1 integration at `d90d88e` and behavioral tests |
| [Concrete trees](completed/tree.md) | `tree.py` | T1 integration at `c098061` and behavioral tests |
| [Independent lexer](completed/lexer.md) | `lexer.py` | L1 integration at `b2dd777` and behavioral tests |
| [Earley parser](completed/parser.md) | `parser.py` | P1 integration and lexer/parser/tree boundary checks |
| [Random generation](completed/generator.md) | `generator.py` | G1 integration and 450 generated inputs reparsed |

Parser integration enables generation and REPL work. The plan specifies CLI
dependencies and assigns one writer to shared CLI files.

Shared invariants are defined in [contracts](../contracts.md). Active guides
repeat the subset required by their concerns. The supplied full requirements
remain in [the specification](../specification.md). Current tests must continue
passing as behavioral tests are added. Remove each implemented function's
`NotImplementedError` documentation and body together.
