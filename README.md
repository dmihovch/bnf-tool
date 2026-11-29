# BNF Workbench

BNF Workbench is an offline Python 3.11+ command-line tool for traditional BNF
grammars. It provides deterministic lexing, Earley parsing, concrete parse trees,
and bounded generation verified by the production parser.

[Usage guide](USAGE.md)

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
bnf --help
python -m bnf_workbench --version
```

The runtime dependencies are Lark 1.3.1, Prompt Toolkit 3.0.53, and Exrex 0.12.0.
An offline installation can use a local wheelhouse. Application commands work
offline.

## Check a grammar

```bash
bnf check examples/simple_c.bnf
```

`check` prints the selected start and counts of syntactic rules, lexical rules,
and productions. Use `--start expression` or `--start '<expression>'` on any
command to select a rule. The default is the first syntactic rule. A lexical-only
grammar requires an explicit start.

## Test input and show trees

```bash
bnf test examples/simple_c.bnf examples/program.c
bnf test examples/arithmetic.bnf --string '10 + (20 - 5)'
bnf test examples/simple_c.bnf - < examples/program.c
bnf tree examples/simple_c.bnf --start expression --string '10 + (20 - 5)'
```

Both commands accept a UTF-8 file, an explicit `--string` including the empty
string, or stdin via `-`. `test` prints `VALID` or `INVALID`. `tree` prints the
concrete tree on success. Trees retain original rule names, lexical values,
punctuation, nesting, and epsilon expansions.

```bash
bnf test examples/simple_c.bnf
```

With no source, `test` opens an interactive session. Enter submits the current
buffer. Alt+Enter inserts a newline. Ctrl+C clears the current edit and Ctrl+D
exits. `:help` lists commands. Use `:tree` to toggle tree display,
`:start RULE` to select a start, `:rules` to list rules, `:reload` to force
recompilation, `:generate [N]` to generate inputs, and `:quit` to exit.
The session checks the current grammar before each source test or generation
request. An invalid revision blocks that operation until a valid revision is
available.

## Generate inputs

```bash
bnf generate examples/simple_c.bnf --start expression --count 10 --seed 42
```

`generate` accepts `--count` (default 1), `--max-depth` (default 20), and
`--seed` for reproducible sampling. Every returned source passes the production
lexer and parser. The CLI writes the complete batch to stdout with a final
newline. It separates multiple results with a blank line for human inspection.
Source text can itself contain newlines.

## Diagnostics and exit statuses

Warnings and errors go to stderr. Exit statuses are shared by both entry points.

| Status | Meaning |
| --- | --- |
| 0 | Successful operation or accepted input |
| 1 | Rejected batch input |
| 2 | Invalid grammar or command usage |
| 3 | Operational or generation failure |

An interruption outside the prompt editor returns status 3 with a diagnostic.
A closed output pipe returns status 3 silently.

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

## Development checks

```bash
python -m pip install -e '.[dev]'
python -m pytest
python -m mypy
python -m ruff check .
python -m ruff format --check .
python -m pip check
python -m build --no-isolation
```

The development checkers target Python 3.11-compatible syntax. Q1 passed
the full suite on Python 3.11.14, 3.12.3, 3.13.18, 3.14.10, and 3.15.2.
`requirements-dev.lock` records the resolved dependencies on Linux with
Python 3.12.3.

## Implementation references

- [Implementation plan](completed/IMPLEMENTATION_PLAN.md)
- [Architecture](docs/architecture.md)
- [Data contracts](docs/contracts.md)
- [Implementation guides](docs/implementation/README.md)
- [Full specification](docs/specification.md)
- [Examples](examples/)

The supported grammar syntax is traditional BNF with regex lexical definitions.
EBNF, AST construction, semantic analysis, grammar imports, plugin systems,
servers, and graphical interfaces are outside scope. A project license remains
to be selected before release.
