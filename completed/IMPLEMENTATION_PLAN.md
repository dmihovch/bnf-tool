# Implementation plan

## Scope and starting point

The starting revision provided packaging, pinned dependencies, typed shared
records, documented stubs, examples, and foundation tests. This plan records
the implementation schedule and accepted checkpoints.

Implement the four specified commands and their offline domain behavior. Keep
the existing module boundaries and public contracts. EBNF, semantic analysis,
ASTs, plugin systems, grammar imports, and additional commands remain outside
scope.

Read [repository instructions](../AGENTS.md), [architecture](../docs/architecture.md),
[shared contracts](../docs/contracts.md), and the assigned
[module guide](../docs/implementation/README.md) before implementation. The
[supplied specification](../docs/specification.md) defines product requirements.
This plan defines scheduling and coordination; module guides define algorithms
and acceptance tests. Escalate contradictory instructions through the protocol
below instead of silently choosing different contracts in different modules.

## Execution status

The S1 assignment uses base revision `62a2f85` on
`codex/s1-source-coordinates`, with one implementation and integration owner.

| Task | State | Evidence |
| --- | --- | --- |
| C0 | Integrated | Clean baseline; 43 tests, strict mypy, Ruff lint and formatting passed in `.venv` |
| S1 | Integrated | Source/record boundary passed on this branch; 68 tests, strict mypy, Ruff lint and formatting passed in `.venv` on Python 3.12.3 |
| F1 | Integrated | [PR #3](https://github.com/dmihovch/bnf-tool/pull/3) merged at `e03e34f`. The merged baseline passed 154 tests, strict mypy, Ruff lint and formatting in `.venv` on Python 3.12.3. |
| D1 | Integrated | [PR #5](https://github.com/dmihovch/bnf-tool/pull/5) merged at `75510c6`. The handoff recorded 173 passing tests, strict mypy, Ruff lint and formatting. |
| V1 | Integrated | [PR #6](https://github.com/dmihovch/bnf-tool/pull/6) merged at `d90d88e`. The handoff recorded 226 passing tests on Python 3.12.3 and 3.11.14, strict mypy, Ruff lint and formatting, and validation of all three example grammars. |
| T1 | Integrated | [PR #7](https://github.com/dmihovch/bnf-tool/pull/7) merged at `c098061`. The merged baseline passed 254 tests, strict mypy, Ruff lint and formatting in `.venv` on Python 3.12.3. |
| L1 | Integrated | [PR #8](https://github.com/dmihovch/bnf-tool/pull/8) merged at `b2dd777`. The merged baseline passed 286 tests, strict mypy, Ruff lint and formatting in `.venv` on Python 3.12.3. |
| C1 | Integrated | [PR #9](https://github.com/dmihovch/bnf-tool/pull/9) merged at `06c8318`. The coordinator verified that commit as `origin/master` and ran 303 tests, strict mypy, Ruff lint and formatting in `.venv` on Python 3.12.3. |
| P1 | Integrated | Worker head `1451c03`; integration merge `feaa9a4`. Python 3.12.3 passed 331 tests, strict mypy, Ruff lint and format checks, and the lexer/parser/tree boundary gate. |
| C2 | Integrated | Worker head `a8c463f`; integration merge `1d7b126`. Python 3.12.3 passed 360 tests, strict mypy, Ruff lint and format checks. |
| R1 | Integrated | Worker head `fcd39d3`; integration merge `c8a4b13`. The combined Python 3.12.3 checkout passed 387 tests, strict mypy, Ruff lint and format checks. |
| G1 | Integrated | Worker head `7b10015`; integration merge `037d8c7`. The combined Python 3.12.3 checkout passed 427 tests, including 450 generated-and-reparsed examples, strict mypy, Ruff lint and format checks, and dependency consistency. |
| I1 | Integrated | CLI topic `e34e88d`; REPL topic `85f9cb2`. Both halves merged by `b472729`. Acceptance commit `902cb70` removed the scaffold. The combined Python 3.12.3 checkout passed 449 tests, strict mypy, Ruff lint and format checks. The no-source REPL test runs tree display and verified generation in one session. |
| Q1 | Integrated | Verified revision `902cb70a68e2f2273fd45cbb983f0b591b20f38f`. The [packaging guide](../docs/implementation/completed/packaging-testing.md) incorporates the checks recorded at local Q1 head `2dd88636215d864d056be52cd43601cfeaeb5efc`. 449 tests and all static checks passed on each tested Python version from 3.11 through 3.15. Wheel build, sdist rebuild, clean offline wheel installs, and the isolated runtime gate passed. |

S1 owns `src/bnf_workbench/source.py`, `tests/test_source.py`, and
`docs/implementation/completed/source.md`. Documentation status updates belong
to the integration owner. Public records and coordinate semantics follow
`docs/contracts.md`; no contract changes or unresolved questions are required.
Other domain implementations, dependencies, CLI handlers, and packaging remain
deferred. S1 acceptance requires the four repository checks and the source/record
boundary cases in its guide. F1, D1, and L1 consume the source-coordinate API.
S1 has no remaining implementation work. Supported-interpreter and distribution
verification for release remains part of Q1.

F1 used base revision `1ac7dcc` on `codex/f1-bnf-frontend`. The completed
[BNF frontend guide](../docs/implementation/completed/grammar_parser.md)
records the behavior, diagnostics, and acceptance results for
`src/bnf_workbench/grammar_parser.py` and `tests/test_grammar_parser.py`.

V1 uses base revision `e03e34f` on `codex/v1-grammar-validation` and owns
`src/bnf_workbench/grammar.py`, `tests/test_grammar.py`, and
[the validation guide](../docs/implementation/completed/grammar.md). C0 provides the shared
contracts. S1 provides source positions and F1 provides grammar records in the
example-file tests. V1 uses the existing diagnostic records. The coordinator
owns shared status and guide references. The V1 guide records error cases and
acceptance commands. Lexer compilation and matching, diagnostic rendering,
CLI dispatch, other domain modules, and packaging remain assigned to their
existing tasks. V1 has no unresolved contract questions.

## Task order and dependencies

"Can begin" identifies when implementation or isolated unit tests can start.
"Completion requires" identifies the implementations that must be integrated
before the task can be accepted. Existing record definitions permit some work
before the functions producing those records are implemented.

| Task | Concern and guide | Can begin | Completion requires | Required result |
| --- | --- | --- | --- | --- |
| C0 | Baseline and contract coordination | Immediately | Existing foundation checks | Assign owners, record boundaries, confirm baseline and existing design decisions |
| S1 | [Source coordinates](../docs/implementation/completed/source.md) | After C0 | No other implementation task | Correct original-text coordinates, line retrieval, EOF and CRLF behavior |
| F1 | [BNF frontend](../docs/implementation/completed/grammar_parser.md) | After C0, against existing grammar records | S1 | Strict BNF parsing, directives, decoding, spans, UTF-8 grammar loading |
| V1 | [Grammar validation](../docs/implementation/completed/grammar.md) | After C0, using directly constructed records | No other implementation task | Resolved references, regex progress checks, selected starts, fixed-point analysis and warnings |
| D1 | [Diagnostic rendering](../docs/implementation/completed/diagnostics.md) | After S1 | S1 | Plain-text diagnostics with aligned source context and no terminal side effects |
| T1 | [Tree rendering](../docs/implementation/completed/tree.md) | After C0, using existing node and token records | No other implementation task | Concrete-tree display preserving lexical names, literals, nesting and epsilon |
| L1 | [Independent lexer](../docs/implementation/completed/lexer.md) | After S1 and V1 | S1 and V1 | Deterministic complete tokenization, ignored input, whitespace policy and exact spans |
| C1 | [CLI check handler](../docs/implementation/completed/cli.md) | After F1, V1 and D1 | F1, V1 and D1 | First usable domain command: grammar validation, summary, warnings and statuses |
| P1 | [Earley integration](../docs/implementation/completed/parser.md) | Translation and adapter preparation after C0; full parsing after L1 | S1, F1, V1 and L1 | Full-input parsing, custom token adapter, original-name trees and structured syntax errors |
| C2 | [Batch test and tree handlers](../docs/implementation/completed/cli.md) | After P1, D1 and T1 | C1, P1, D1 and T1 | File, string and stdin parsing, concrete trees, exact stdout/stderr and statuses |
| G1 | [Generation](../docs/implementation/completed/generator.md) | After P1; bounded-expansion preparation can use V1 analysis earlier | P1 and V1 | Bounded, seeded, serialized inputs verified by the production parser |
| R1 | [REPL core](../docs/implementation/completed/repl.md) | After F1, P1, D1 and T1 | F1, P1, D1 and T1 | Editing, source testing, tree toggle, start changes and transactional reloads; generation integration remains I1 |
| I1 | Remaining CLI and REPL integration | After G1, R1 and C2 | G1, R1 and C2 | CLI generation, no-source test dispatch, interactive :generate, complete four-command behavior |
| Q1 | [Final verification and packaging](../docs/implementation/completed/packaging-testing.md) | Packaging review and test preparation can run throughout | C1 and I1, plus all upstream tasks | Full behavioral checks, supported-interpreter execution, offline runtime and clean distribution installation |

V1 unit tests can construct Grammar and SourceSpan records directly. They do not
need the frontend or diagnostic formatter. T1 can render hand-built nodes without
the parser. P1 returns tree records and does not require T1's formatter to work.
L1 can be tested against validated hand-built grammars before F1 is complete.
The eventual parser acceptance gate uses real grammar files and therefore needs
F1 even when its translation unit tests already pass.

```mermaid
flowchart TD
    C0[Contracts and assignments] --> S1[Source coordinates]
    C0 --> F1[BNF frontend]
    C0 --> V1[Validation and analysis]
    C0 --> T1[Tree rendering]
    S1 --> D1[Diagnostic rendering]
    S1 --> L1[Independent lexer]
    V1 --> L1
    F1 --> C1[CLI check]
    V1 --> C1
    D1 --> C1
    F1 --> P1[Earley parser]
    L1 --> P1
    P1 --> C2[Batch test and tree]
    T1 --> C2
    D1 --> C2
    P1 --> G1[Generation]
    P1 --> R1[REPL core]
    T1 --> R1
    D1 --> R1
    G1 --> I1[CLI and REPL completion]
    R1 --> I1
    C2 --> I1
    C1 --> Q1[Final verification]
    I1 --> Q1
```

The source/validation -> lexer -> parser path controls the earliest start of
verified generation and interactive parsing. Schedule diagnostic and tree work
alongside that path. Implement C1 as soon as its dependencies pass; do not wait
for the parser to provide a working `bnf check`.

## Parallel execution with one coordinator and three workers

Agent labels identify available slots, not permanent module assignments. Move a
worker to another ready task after its current handoff is integrated. Independent
tasks need not wait for every task in the same row to finish.

| Stage | Worker A | Worker B | Worker C | Coordinator / CLI owner |
| --- | --- | --- | --- | --- |
| 1 | S1 source | F1 frontend preparation, then span integration after S1 | V1 validation and analysis | C0 assignments, contract questions, baseline |
| 2 | D1 diagnostics, then T1 tree rendering | Finish F1, then prepare P1 translation and adapter in the same parser assignment | L1 lexer after S1 and V1 | C1 check handler when ready; integrate boundary tests |
| 3 | Finish T1, then prepare R1 tests | Complete P1 against the integrated lexer and frontend | Lexer/parser boundary regressions in an explicitly assigned test file | C2 batch handlers after parser and renderers pass |
| 4 | R1 REPL core | Independent acceptance and packaging checks | G1 generator | Integrate ready work; prepare CLI portions of I1 |
| 5 | REPL portion of I1, including :generate | Q1 verification of integrated behavior | Generation fixes from integration evidence | CLI portion of I1, then final integrated checks and documentation |

Frontend preparation includes scanning and structural parsing against existing
records. Parser preparation includes translation and the tested custom-lexer
seam. Neither task is complete while its required production dependencies remain
stubs. Generator preparation can cover eligible alternatives, budget accounting
and serialization; full acceptance requires real parse verification.

With fewer workers, take the next ready task from the dependency table. With
additional workers, assign T1 earlier or assign independent regression tests.
Do not divide a source file among simultaneous writers to increase concurrency.

## File ownership and assignment packets

The coordinator owns the integration baseline and assignments. A worker owns its
assigned source module, feature test files and module guide. Each assignment
must contain:

- Task ID, scope and explicit deferred portions.
- Owned source, test and guide paths; list any shared files it must not edit.
- Input/output contract references and prerequisite task states.
- Required behavior, error cases and acceptance commands.
- Known unresolved questions and the agents producing consumed contracts.
- The shared checkout identifier, or base revision when a committed base exists.

Use these default ownership boundaries:

| Files | Writer |
| --- | --- |
| A domain source module, its feature tests and its implementation guide | Assigned module owner |
| `tests/test_grammar_parser.py` | Frontend owner |
| `tests/test_grammar.py` | Validation owner |
| `cli.py`, `__main__.py`, `tests/test_cli.py` | One CLI owner across C1, C2 and I1; coordinator by default |
| `tests/test_contracts.py`, public record/schema changes | Coordinator schedules changes with the defining module owner |
| `docs/contracts.md`, `docs/architecture.md`, this plan and top-level instructions | Coordinator |
| `pyproject.toml`, dependency lock, manifest and package metadata | Coordinator or one explicitly assigned packaging owner |
| New cross-module regression files | One explicitly assigned integration-test owner |

Agents in one shared checkout see each other's edits. Do not reset, replace or
format another agent's files. Limit automated fixes to owned paths during active
parallel work. Run whole-repository formatting checks without mutation at an
integration checkpoint. Transfer ownership explicitly before another worker
edits an existing file. Separate worktrees, if used, require an agreed base and
integration owner; do not assume spawning an agent creates an isolated checkout.

## Agent communication

Use direct internal agent messages for active coordination. Include the task ID
and receiving owner. In environments providing collaboration tools, use
`collaboration.send_message` for running agents; the coordinator can use
`collaboration.followup_task` to give an idle agent additional work. When agents
are in separate chats, route requests and responses through the coordinator.

| Situation | Send to | Required response |
| --- | --- | --- |
| Local implementation choice within the documented API | No cross-agent request needed | Owner implements and tests it |
| Consumer observes producer behavior violating an existing contract | Producer owner; copy coordinator | Producer reproduces it and identifies the owning fix |
| Contract is ambiguous or needs a field/signature/invariant change | Defining owner and affected consumer owners; copy coordinator | Coordinator records the resolved decision before dependent edits |
| Task cannot continue on a required dependency | Coordinator and dependency owner | Coordinator records the block and assigns independent ready work where available |
| Task is ready for integration | Coordinator and immediate consumer owners | Coordinator runs the integration gate and reports integrated or a concrete failure |
| Product requirements conflict or proposed behavior expands scope | Coordinator | Coordinator asks the user for the unresolved product decision and continues unaffected work |

Raise a question when the first reproducer or contradictory requirement is
identified. Do not wait until handoff. Check the contract and module guide before
asking a question they already answer. A consumer must not duplicate producer
logic to work around a pending clarification.

Send issue and clarification messages in this form:

```text
Type: QUESTION or BLOCKED
Task: P1
To: producer owner; coordinator copied
Boundary: file, symbol, and contract section
Evidence: smallest grammar/input or record fixture and actual result
Expected: documented behavior, or the two conflicting interpretations
Proposal: recommended resolution and affected producer/consumer files
Decision needed: exact question and the task portion it blocks
Independent work: what can continue while this is unresolved
```

The receiving owner acknowledges the request with its owning task and either an
answer, a proposed fix, or the additional evidence needed. If no answer arrives
by the next coordination checkpoint, the requester follows up with the
coordinator. An unanswered blocking question stays unresolved; elapsed time does
not authorize a contract change.

## Contract changes and recorded decisions

1. The requester proposes the smallest change and identifies all producers,
   consumers, tests and documentation affected.
2. The defining owner and affected consumers check compatibility with the
   existing specification. The coordinator resolves implementation choices
   within that scope. User clarification is reserved for unresolved product
   choices, conflicting user requirements or scope changes.
3. The coordinator records the decision in the shared contracts or architecture,
   including the affected invariant and its reason. Messages announce the
   decision and point to that repository text.
4. The coordinator assigns the edits to the owning agents. Schedule incompatible
   producer/consumer updates as one integration change. Dependent work uses the
   last integrated contract until the new boundary is available.
5. Add a cross-boundary regression and rerun the affected producer and consumer
   checks before reporting the change integrated.

Do not settle the same question separately in two agent chats. Treat repository
contracts as the durable record. Keep active task states and unresolved blockers
in one coordinator-maintained execution log or status message. Use planned,
active, blocked, ready for integration and integrated as distinct states. A ready
handoff does not mean its consumers can already depend on it.

## Handoffs and integration checkpoints

Each module owner sends this handoff when its assigned scope is complete:

```text
Type: READY
Task and owned scope:
Files changed:
Public interfaces and invariants implemented:
Contract changes: none, or link to recorded decision
Checks: exact commands, results, and the checkout/revision tested
Boundary examples: accepted/rejected cases relevant to consumers
Remaining work: explicit deferred items and unresolved failures
Next consumers:
```

The coordinator integrates in dependency order and reports a concrete failure
to the responsible owner if a gate fails. If ownership is unclear, the producer
and consumer reduce the failure to the boundary records together. Do not assign
blame from the failing test's filename alone.

| Checkpoint | Evidence required before consumers proceed |
| --- | --- |
| Source and record boundaries | CRLF/Unicode/EOF coordinates, immutable records, structured failures |
| Frontend + validation + diagnostics | Real example grammars validate; invalid definitions show source diagnostics; C1 command works |
| Lexer + parser + trees | Complete source accepts, malformed/trailing input rejects, lexical choices remain independent, concrete nodes and renderers agree |
| CLI batch behavior | File/string/stdin inputs, empty strings, expected statuses and stdout/stderr separation |
| Generation + REPL | Every generated result reparses; seeded batches repeat; invalid reload skips the submission and retains the previous parser; all colon commands work |
| Final package | Full tests, strict types, lint/format, dependency consistency, build/install and supported-interpreter execution |

Workers run their behavioral tests and applicable strict checks before handoff.
The coordinator runs the complete test suite, mypy, Ruff lint and formatting
checks on a stable integrated checkout at each accepted checkpoint. Record any
unrelated failure rather than hiding it with skips, broad exception catches or
weaker checker settings. A known incomplete dependency is not a passing result.

Replace scaffold-notice tests as their handlers become functional. Keep tests
for remaining stubs until those scopes are implemented. R1 is an explicitly
partial REPL task; do not claim full interactive support before I1 implements
`:generate`. Remove the CLI scaffold notice and NotImplementedError catch only
after every domain handler and branch is implemented.

## Task completion, documentation, and archival

A task is complete when the coordinator accepts its integration checkpoint and
records the state as integrated. A ready handoff does not mark a task complete.

Before a ready handoff, the task owner updates its guide to describe the
behavior, interfaces, failure cases, and tests present in the implementation.
The guide records the exact checks and their results. The guide identifies
deferred behavior and unresolved failures. Requested behavior and acceptance
criteria do not count as evidence that behavior exists.

After integration, move the task-specific plan, assignment packet, or pre-build
guide into a `completed/` subdirectory beneath its current planning directory.
Implementation guides move to `docs/implementation/completed/`. Update task
links, guide indexes, and source references in the same change. Keep a
multi-task plan in its active location while unfinished tasks remain. Update
completed task states and evidence in that plan, and archive the task-specific
guide or packet. Move the whole plan into a sibling `completed/` directory only
after every task in it is complete. Completed documents record as-built behavior
and evidence.

## Final acceptance and remaining decisions

Q1 uses the commands and acceptance cases in the packaging guide. It must also
execute several hundred generated-and-reparsed samples, invalid/recovered reload
sessions, source-location regressions and offline runtime checks. Verify a clean
wheel installation outside the repository and execute on Python 3.11 plus the
additional interpreter versions claimed in release documentation.

Project licensing remains a user decision. It does not block implementation of
the domain modules. Record an unset license as a release-readiness gap; do not
select terms, publish a distribution or expand the product scope as part of
agent coordination. CLI interruption/broken-pipe behavior must be resolved by
the CLI owner within the documented exit-status contract before final acceptance.

The scheduling assumption is one coordinator with up to three workers and one
writer per file. Current task states are recorded in the execution status above.
No coding-standard conflict is introduced by this plan.
