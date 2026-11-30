# BNF Workbench

BNF Workbench is an offline Python 3.11+ command-line tool for traditional BNF
grammars. It provides deterministic lexing, Earley parsing, concrete parse trees,
and bounded generation verified by the production parser.

[Usage guide](USAGE.md)

## Installation

From a checkout or unpacked source distribution, install the CLI and Neovim
Tree-sitter package for your user:

```bash
./install.sh
```

Installation requires Bash 4.4+, GNU coreutils, Python 3.11+ with `venv` and
pip support, Neovim 0.11+, `make`, and a C compiler. Linux is verified.
Run the installer without `sudo`. It installs the
Python dependencies into a private virtual environment and builds the committed
Tree-sitter parser. Node.js and npm are not required.

| Component | Default location |
| --- | --- |
| CLI | `~/.local/bin/bnf` |
| Application environment and editor runtime | `~/.local/share/bnf-workbench/` |
| Neovim runtime files | `~/.local/share/nvim/site/{plugin,lua,ftplugin,parser,queries}/` |

`XDG_DATA_HOME` changes the application data location. The installer asks Neovim
for its data directory, including any `NVIM_APPNAME` override. Restart Neovim
and open a `.bnf` file to enable highlighting and `gd` navigation. No Neovim
configuration edit or plugin manager is required.

The installer links the plugin's Lua files, compiled parser, and queries into
Neovim's standard `site` runtime. Neovim and lazy.nvim load these files through
their existing runtime support. Installation requires no custom loader,
`runtimepath` change, or lazy.nvim specification. `:set filetype?` reports
`filetype=bnf_workbench` when the runtime is active.

The installer adds `~/.local/bin` to the startup files for the shell named by
`SHELL`. Bash setup updates `~/.bashrc` and the first existing login file among
`~/.bash_profile`, `~/.bash_login`, and `~/.profile`; it creates `~/.profile`
when none exists. Zsh setup updates `.zshrc` and `.zprofile` under exported
`ZDOTDIR`, or under `HOME` when `ZDOTDIR` is unset. Existing contents and
dotfile symlinks are preserved. Repeated installation adds no duplicate setup
lines or PATH entries.

Open a new terminal and run `bnf --help`. The installer also prints the command
to update PATH in the terminal already open. A child process cannot change
the parent shell's environment. Rerun `./install.sh` after updating the checkout.
Installation copies the application and editor runtime, so the checkout can be
moved or removed afterward. Failed builds preserve the active installation;
unrelated commands and packages at the destination paths are rejected.

The runtime dependencies are Lark 1.3.1, Prompt Toolkit 3.0.53, and Exrex 0.12.0.
Installation downloads Python build and runtime dependencies unless pip has
access to local wheels. Application commands work offline. To install from a
wheelhouse containing the dependencies and their transitive dependencies:

```bash
PIP_NO_INDEX=1 PIP_FIND_LINKS=/absolute/path/to/wheelhouse ./install.sh
```

The build dependencies are setuptools 84.2.1 and wheel 0.48.0. A CLI-only
installation can use `pipx install .`. Development uses a separate environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
```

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

Interactive aliases are `:h` for help, `:s` for start, `:r` for reload,
`:rl` for rules, `:t` for tree, `:g` for generate, and `:q` for quit.
`:generate` accepts the generation options listed below, including their short
forms. Its optional positional count and `--count` are mutually exclusive.

## Generate inputs

```bash
bnf generate examples/simple_c.bnf --start expression --count 10 --seed 42
bnf g examples/simple_c.bnf -n 3 -m 15 -d 25 -a -s 42
```

| Option | Short form | Behavior |
| --- | --- | --- |
| `--count N` | `-n N` | Number of cases, default 1 |
| `--max-depth N` | `-d N` | Maximum named-rule depth, default 30 |
| `--min-depth N` | `-m N` | Minimum depth, default 1, capped at the deepest derivation within the maximum |
| `--all-rules` | `-a` | Every named rule must have a visible token descendant in each parsed case |
| `--seed N` | `-s N` | Reproduce grammar choices and lexical sampling |
| `--start RULE` | `-r RULE` | Select the start rule |

Depth counts named rule applications on the longest path, including lexical
rules. Each candidate selects a random depth allowance from the upper half of
the attainable range and guides a random branch toward that depth. Oversized
depth requests cap at the grammar's deepest derivation within the maximum and
internal expansion budget. A maximum smaller than the start's required depth
remains an error.

`--all-rules` checks every declared syntactic and lexical rule in each returned
parse tree. A covered occurrence contains a printable, non-whitespace character
in its token descendants. Epsilon, whitespace-only text, and ignored text do
not count. Unreachable rules, incompatible branches, and other coverage failures
produce a generation error after preflight or bounded attempts. This option
covers rule names; it does not require every production alternative.

Every returned source passes the production lexer and parser. The CLI writes
the complete batch to stdout with a final
newline. It separates multiple results with a blank line for human inspection.
Source text can itself contain newlines.

CLI command aliases are `c` for `check`, `t` for `test`, `g` for `generate`,
and `tr` for `tree`. All commands accept `-r` for `--start` and `-h` for
`--help`. `test` and `tree` accept `-i` for `--string`. The executable accepts
`-v` for `--version`. For example, `bnf tr examples/arithmetic.bnf -i '1+2'`
prints the parsed expression tree.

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

## Neovim

The [Tree-sitter editor package](editors/tree-sitter-bnf-workbench/README.md)
provides separate colors for syntactic and lexical productions and same-file
`gd` definition jumps. It includes the generated parser and uses Neovim's
built-in Tree-sitter support. Installation requires Neovim 0.11+ and a C compiler.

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
