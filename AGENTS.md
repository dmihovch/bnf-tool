# Repository instructions

Implement only the module or phase assigned by the user. Use behavioral checks
as evidence that a domain operation succeeds.

Read `docs/architecture.md` and `docs/contracts.md` before changing a domain
module. The supplied full product requirements are in `docs/specification.md`.

Keep the README, usage guide, architecture, and contracts aligned with delivered
behavior. State deferred behavior and unresolved failures. Completed planning
and handoff documents have been removed; do not add references to them.

Use Python 3.11-compatible syntax, annotated parameters and return values, strict
mypy checks, and descriptive docstrings. Preserve the `src` package layout and
the four-command CLI. Add dependencies only when the assigned concern requires
them and existing dependencies cannot provide the behavior.

Grammar interpretation belongs to `grammar_parser.py` and `grammar.py`. The
input lexer is deterministic and independent of parser expectations. Lark names
and exceptions remain inside `parser.py`. Generation must verify every result
through the production lexer and parser.

Public contract changes require updates to their producer, consumers, and contract
documentation. Keep source spans and original BNF names across boundaries. Avoid
backend types in new shared records.

Run `python -m pytest`, `python -m mypy`, `python -m ruff check .`, and
`python -m ruff format --check .` after implementation. Use the project virtual
environment. Add behavioral tests for implemented features; do not add passing
placeholders, blanket expected failures, or tests that treat a stub as success.

Do not change the selected project license or publish packages without a user
request. A license has not yet been selected.
