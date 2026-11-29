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
| [Diagnostics](diagnostics.md) | `diagnostics.py` | Source coordinates |
| [Grammar model and validation](grammar.md) | `grammar.py` | Source and diagnostics |
| [BNF frontend](grammar_parser.md) | `grammar_parser.py` | Grammar record definitions |
| [Independent lexer](lexer.md) | `lexer.py` | Validated grammar |
| [Concrete trees](tree.md) | `tree.py` | Token record definitions |
| [Earley parser](parser.md) | `parser.py` | Lexer and validated grammar |
| [Random generation](generator.md) | `generator.py` | Parser and grammar analysis |
| [Interactive testing](repl.md) | `repl.py` | Frontend, parser, generator, renderers |
| [CLI](cli.md) | `cli.py`, `__main__.py` | Domain APIs; help is already implemented |
| [Packaging and verification](packaging-testing.md) | `pyproject.toml`, tests, examples | All implemented concerns for release |

## Completed guides

| Guide | Implementation file | Evidence |
| --- | --- | --- |
| [Source coordinates](completed/source.md) | `source.py` | S1 integration and behavioral tests |

Source-coordinate indexing is integrated. The BNF frontend is ready for
integration. Validation and tree rendering can begin against existing records.
Diagnostic rendering uses source indexing. Lexer integration requires source
indexing and validation.
Parser integration then enables generation and REPL work in parallel. Complete
CLI handlers as their dependencies become available. The plan distinguishes
preparation from accepted integration and assigns one writer to shared CLI files.

Shared invariants are defined in [contracts](../contracts.md). Active guides
repeat the subset required by their concerns. The supplied full requirements
remain in [the specification](../specification.md). Current tests must continue
passing as behavioral tests are added. Remove each implemented function's
`NotImplementedError` documentation and body together.
