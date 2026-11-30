# BNF Workbench

An offline Python 3.11+ CLI for traditional BNF grammars, with deterministic
lexing, Earley parsing, concrete parse trees, and parser-verified generation.

```sh
bnf check examples/simple_c.bnf
bnf test examples/simple_c.bnf examples/program.c
bnf test examples/arithmetic.bnf
bnf tree examples/arithmetic.bnf --string '10 + (20 - 5)'
bnf generate examples/simple_c.bnf --start expression --count 10 --seed 42
```

[Usage guide](USAGE.md): commands, options, interactive testing, and exit codes.

## Installation

From a checkout or unpacked source distribution:

```sh
./install.sh
```

- Requires Bash 4.4+, GNU coreutils, Python 3.11+ with `venv` and pip,
  Neovim 0.11+, `make`, and a C compiler. Linux is verified.
- Run without `sudo`. The installer includes the CLI and
  [Neovim highlighting and definition jumps](editors/tree-sitter-bnf-workbench/README.md).
- Bash and Zsh startup files receive `~/.local/bin` PATH setup. Open a new
  terminal, or use the PATH command printed by the installer.
- Restart Neovim and open a `.bnf` file. No editor configuration is required.

| Component | Default location |
| --- | --- |
| CLI | `~/.local/bin/bnf` |
| Private Python environment and editor runtime | `~/.local/share/bnf-workbench/` |
| Neovim runtime links | `~/.local/share/nvim/site/{plugin,lua,ftplugin,parser,queries}/` |

`XDG_DATA_HOME` changes the application data location. Neovim's data directory
respects `NVIM_APPNAME`. Installed files work after removing the checkout.
Failed builds preserve the active installation; unrelated destination files
are rejected.

Installation downloads Python dependencies. For an offline wheelhouse containing
build, runtime, and transitive dependencies:

```sh
PIP_NO_INDEX=1 PIP_FIND_LINKS=/absolute/path/to/wheelhouse ./install.sh
```

Dependency versions are pinned in [pyproject.toml](pyproject.toml).
A CLI-only installation uses `pipx install .`.

## Development

Use the project `.venv` with the `dev` extra.

```sh
python -m pytest
python -m mypy
python -m ruff check .
python -m ruff format --check .
python -m pip check
python -m build --no-isolation
```

Checks target Python 3.11-compatible syntax.
[requirements-dev.lock](requirements-dev.lock) records Linux dependencies
resolved with Python 3.12.3.

## Reference

- [Grammar syntax and requirements](docs/specification.md)
- [Architecture](docs/architecture.md)
- [Data contracts](docs/contracts.md)
- [Examples](examples/)

No project license has been selected.
