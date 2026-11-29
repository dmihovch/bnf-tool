# Packaging and verification

## Installation

BNF Workbench is distributed as `bnf-workbench` version `0.1.0.dev0`.
Setuptools discovers `bnf_workbench` under `src`. The wheel ships the
`py.typed` marker and the console entry point `bnf = bnf_workbench.cli:main`.
The `python -m bnf_workbench` entry point calls the same function. Both
entry points read their version from the installed distribution metadata.

The package declares `Requires-Python: >=3.11`. The runtime pins are Lark
1.3.1, Prompt Toolkit 3.0.53, and Exrex 0.12.0. The verification tools are
pytest 9.2.0, mypy 1.20.2, Ruff 0.17.6, build 1.6.1, setuptools 84.2.1, and
wheel 0.48.0. `requirements-dev.lock` records the Linux CPython 3.12.3
dependency graph without artifact hashes.

After creating and activating a virtual environment, use
`python -m pip install -e '.[dev]'` for development. Q1 populated a wheelhouse
with the pinned dependencies and installed the lock and the checkout with
the following commands in each development environment.

```bash
python -m pip --disable-pip-version-check --no-cache-dir install --no-index \
  --find-links /tmp/bnf-finish-wheelhouse -r requirements-dev.lock
python -m pip --disable-pip-version-check --no-cache-dir install --no-index \
  --find-links /tmp/bnf-finish-wheelhouse --no-deps --no-build-isolation -e .
```

## Source verification

Q1 verified accepted I1 source revision
`902cb70a68e2f2273fd45cbb983f0b591b20f38f` on the local
`codex/finish-bnf-q1` branch. The editable installation in each environment
resolved to that worktree's `src/bnf_workbench/__init__.py`. The checks ran
on Linux x86-64 with the pinned dependencies.

| CPython | `python -m pytest` | `python -m mypy` | `python -m ruff check .` | `python -m ruff format --check .` | `python -m pip --disable-pip-version-check --no-cache-dir check` |
| --- | --- | --- | --- | --- | --- |
| 3.11.14 | 449 passed | Passed | Passed | Passed | No broken requirements |
| 3.12.3 | 449 passed | Passed | Passed | Passed | No broken requirements |
| 3.13.18 | 449 passed | Passed | Passed | Passed | No broken requirements |
| 3.14.10 | 449 passed | Passed | Passed | Passed | No broken requirements |
| 3.15.2 | 449 passed | Passed | Passed | Passed | No broken requirements |

Strict mypy checked 24 source and test files against a Python 3.11 target.
Ruff checked formatting for 42 files. Pytest uses importlib import mode,
requires the installed package, and treats warnings as errors. The suite
covers the complete grammar and input pipeline, the pinned Lark custom
lexer interface, Exrex generation, Prompt Toolkit editing and reloads,
and both application entry points.

## Distribution verification

CPython 3.12.3 built both distributions from the accepted source revision.
CPython 3.11.14 rebuilt the wheel from the unpacked sdist.

```bash
output=/tmp/bnf-finish-q1-verify/distributions
mkdir -p "$output/from-sdist"
python -m build --no-isolation --sdist --wheel --outdir "$output/dist"
tar -xf "$output/dist/bnf_workbench-0.1.0.dev0.tar.gz" -C "$output/from-sdist"
python -m build --no-isolation --wheel --outdir "$output/rebuilt" \
  "$output/from-sdist/bnf_workbench-0.1.0.dev0"
```

The sdist contained all 50 required tracked files with their original contents.
They included the source, test suite, guides, metadata, lock snapshot, example
grammars, and reference program. The wheel contained 18 members, including
the import package, entry point metadata, and typing marker. Direct and
rebuilt wheels matched byte for byte. `git check-ignore` confirmed the
build, distribution, virtual environment, and test and lint cache paths are
ignored.

| Artifact | SHA-256 |
| --- | --- |
| `bnf_workbench-0.1.0.dev0.tar.gz` | `5b03d05f8eadb22104b78474688c1d82c453e842a8e0753e8539744ff32bfcf8` |
| Direct and rebuilt `bnf_workbench-0.1.0.dev0-py3-none-any.whl` | `6341e15e74adef230c295595f712013b2746048897809238861f1ed8261b9695` |

## Installed offline runtime

Each matrix interpreter created a fresh runtime environment with
`python -m venv`. Its installer resolved runtime dependencies from the
wheelhouse and installed the rebuilt wheel.

```bash
python -m pip --disable-pip-version-check --no-cache-dir install --no-index \
  --find-links /tmp/bnf-finish-wheelhouse \
  /tmp/bnf-finish-q1-verify/distributions/rebuilt/bnf_workbench-0.1.0.dev0-py3-none-any.whl
python -m pip --disable-pip-version-check --no-cache-dir check
```

All five runtime environments reported no broken requirements. The runtime
harness verified each package import came from the wheel installation.
Every run started outside the repository with copied example files and
used `unshare --user --map-root-user --net` to isolate the application
and its subprocesses from the host network.

These commands passed through both `bnf` and the equivalent
`python -m bnf_workbench` invocation on every interpreter.

```bash
bnf --help
bnf --version
bnf check examples/simple_c.bnf
bnf test examples/simple_c.bnf examples/program.c
bnf tree examples/simple_c.bnf --start expression --string '10 + (20 - 5)'
bnf generate examples/simple_c.bnf --start expression --count 10 --seed 42
```

The harness checked exit statuses 0 to 3 and stdout and stderr separation.
Missing expression, joined keyword, split integer, and missing semicolon
cases rejected as syntax errors. A later unrecognized character produced a
lexical error. A rejected tree request and a failed generation request left
stdout empty.
A closed stdout pipe returned status 3 without a diagnostic or traceback.

On each interpreter the harness independently reparsed 620 results using the
production parser. That count includes 10 results from each CLI entry point and
200 per grammar from the API. The API batch used seeds 443, 444, and 445 and
maximum depths 12, 10, and 10 for `simple_c.bnf` expression,
`arithmetic.bnf` expression, and `declarations.bnf` program respectively.
Repeated generation with the same options produced identical results within
each interpreter. Source checks verified Unicode token spans, CRLF after a
comment, and the original EOF diagnostic position.

An installed `bnf test` PTY session accepted input, skipped two submissions
against an invalid grammar revision, accepted input after restoration, and
accepted input against a new valid revision. Interactive `:generate`
produced a valid sample against the replacement grammar and `:quit` exited
with status 0. This sequence passed on all five interpreters.

The local command transcripts are in `/tmp/bnf-finish-q1-verify/logs`.
The Q1 checks passed. The repository stores the completed plan under
`completed/` and the implementation guides under
`docs/implementation/completed/`. `MANIFEST.in` includes the archived plan
and all guides in the sdist.

The project license remains unset. Selecting a license is a release requirement.
