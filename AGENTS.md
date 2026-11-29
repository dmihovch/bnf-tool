# Repository instructions

This repository currently contains a foundation scaffold. Implement only the
module or phase assigned by the user. An implementation notice or an unimplemented
stub is never evidence that a domain operation succeeded.

Read `IMPLEMENTATION_PLAN.md`, `docs/architecture.md`, `docs/contracts.md`, and
the assigned guide in `docs/implementation/` before changing a domain module.
Follow the plan's task dependencies, file ownership, clarification protocol and
integration checkpoints. The supplied full product requirements are in
`docs/specification.md`.

Keep implementation documentation aligned with delivered behavior. Before a
task handoff, update its guide to describe what the code implements and what the
checks verify. State deferred behavior and unresolved failures. Do not present
requested behavior, planned algorithms, or scaffold notices as implemented
facts.

After the coordinator accepts a task as integrated, move its task-specific plan,
assignment packet, or pre-build guide into a `completed/` subdirectory of its
current planning directory. Store completed implementation guides in
`docs/implementation/completed/`. Update links, indexes, and source references
in the same change. Keep a multi-task plan in its active location while it has
unfinished tasks. Record completed task status and evidence there. Move the
whole plan into its sibling `completed/` directory after every task in it is
complete. A ready handoff does not trigger archival.

Use Python 3.11-compatible syntax, annotated parameters and return values, strict
mypy checks, and descriptive docstrings. Preserve the `src` package layout and
the four-command CLI. Add dependencies only when the assigned concern requires
them and existing dependencies cannot provide the behavior.

Grammar interpretation belongs to `grammar_parser.py` and `grammar.py`. The
input lexer is deterministic and independent of parser expectations. Lark names
and exceptions remain inside `parser.py`. Generation must verify every result
through the production lexer and parser.

Public contract changes require updates to their producer, consumers, contract
documentation, and relevant implementation guides. Keep source spans and original
BNF names across boundaries. Avoid backend types in new shared records.

Run `python -m pytest`, `python -m mypy`, `python -m ruff check .`, and
`python -m ruff format --check .` after implementation. Use the project virtual
environment. Add behavioral tests for implemented features; do not add passing
placeholders, blanket expected failures, or tests that treat a stub as success.

Do not change the selected project license or publish packages without a user
request. A license has not yet been selected.
