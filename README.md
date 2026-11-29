# BNF Workbench

BNF Workbench is a Python 3.11+ command-line project for traditional BNF grammars,
independent lexical analysis, Earley parsing, and bounded random input generation.
The installed executable is `bnf`. Runtime operations are designed to work offline.

## Current status

Packaging, argument parsing, `bnf check`, help, and `bnf --version` work.
Shared contracts are defined with typed records. Source indexing retains
original text, retrieves logical lines, and supports Unicode code points, tabs,
LF, CR, CRLF, and EOF positions. The BNF frontend loads UTF-8 grammar files and
parses traditional productions, regex definitions, and directives into grammar
records with source spans. Grammar validation resolves references, checks regex
progress, selects a productive start, and reports unreachable rules. The
independent lexer tokenizes input with original source spans. The diagnostic and
concrete-tree renderers return plain text. Earley parsing, generation, and
interactive operation remain pending.

`bnf test`, `bnf tree`, and `bnf generate` currently report an implementation
notice and exit with status 3.

## Check a grammar

```bash
bnf check examples/simple_c.bnf
```

`check` prints the selected start and counts of syntactic rules, lexical rules,
and productions. Use `--start expression` or `--start '<expression>'` to select
a different rule. Warnings and errors appear on stderr. The exit status is 0
for a valid grammar, 2 for an invalid grammar or usage, and 3 for a read failure.

## Lexer matching rules

The lexer uses literal and regex definitions from the entire grammar. At each
boundary it first consumes the longest matching `%ignore` pattern. By default
it also skips spaces, tabs, carriage returns, and line feeds between tokens.
`%whitespace significant` disables automatic skipping and keeps `%ignore`
active.

Among tokens, the longest match wins. A literal wins a tie with a regex, and
the first declared lexical rule wins a regex tie. Each regex contributes the
match returned by Python's `re` engine. In `/a|ab/`, Python tries `a` first,
so the expression contributes a one-character match for input `ab`.

## Development installation

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
bnf --help
python -m bnf_workbench --version
```

Runtime dependencies are Lark 1.3.1, Prompt Toolkit 3.0.53, and Exrex 0.12.0.
Development dependencies include pytest, mypy, Ruff, and the Python build frontend.
All direct dependency versions are pinned in `pyproject.toml`.

`requirements-dev.lock` records the complete dependency snapshot installed on
Linux with Python 3.12.3. To reproduce that snapshot:

```bash
python -m pip install -r requirements-dev.lock
python -m pip install --no-build-isolation --no-deps -e '.[dev]'
```

Installation requires available package distributions. Application commands must
not access the network. A wheelhouse can supply dependencies for offline installs.

## Checks

```bash
python -m pytest
python -m mypy
python -m ruff check .
python -m ruff format --check .
python -m pip check
python -m build --no-isolation
```

The current tests cover source coordinates and line retrieval, the BNF frontend,
foundation contracts, command-line wiring, and the selected dependency interfaces.
Python 3.11 is the configured language and type-checking minimum. Local execution
was verified on Python 3.12.3; additional interpreter versions require CI coverage.

## Implementation entry points

- [Implementation plan](IMPLEMENTATION_PLAN.md) defines task order, parallel
  assignments, agent communication and integration checkpoints.
- [Architecture](docs/architecture.md) defines ownership and dependencies.
- [Data contracts](docs/contracts.md) defines records, invariants, and failures.
- [Implementation guides](docs/implementation/README.md) indexes active
  implementation contracts and completed as-built documentation.
- [Full specification](docs/specification.md) preserves the supplied requirements.
- [Examples](examples/) contains target grammars and the reference C-like source.

An implementing agent needs the assigned module guide, the data contracts, and
the public signatures of imported records. Active guides state boundary
requirements. Completed guides record the behavior and checks delivered.

## Planned commands

```bash
bnf test examples/simple_c.bnf examples/program.c
bnf test examples/arithmetic.bnf --string '10 + (20 - 5)'
bnf test examples/simple_c.bnf - < examples/program.c
bnf test examples/simple_c.bnf
bnf generate examples/simple_c.bnf --start expression --count 10 --seed 42
bnf tree examples/simple_c.bnf --start expression --string '10 + (20 - 5)'
```

These operations remain pending. `test` without input will launch interactive
mode. Bare and angle-bracketed start names will be accepted. Generation will emit
only source text; multiple results will be separated by a blank line, which is
intended for human inspection and does not provide machine-readable framing.

## Scope and license

The first release supports the four specified commands and traditional BNF with
regex lexical definitions. EBNF, semantic analysis, AST construction, grammar
imports, plugin systems, servers, and graphical interfaces are outside scope.

A project license has not been selected. No `LICENSE` file is included in this
foundation revision. Dependency licenses remain attached to their distributions.
