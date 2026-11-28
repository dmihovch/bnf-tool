# Packaging and verification

## Owned concern

Maintain the `src/bnf_workbench` package, pyproject metadata, console entry point,
development dependencies, lock snapshot, distribution manifests, examples, and
test infrastructure. Packaging and foundation smoke checks are implemented.
Domain feature coverage remains work for each module's implementation phase.

No project license was specified. Do not invent copyright ownership or license
terms. The current repository omits LICENSE and the metadata license field until
the user selects a license. Runtime dependencies retain their own licenses.

## Installation contracts

- Python language minimum: 3.11. The local development interpreter is 3.12.3.
- Distribution: `bnf-workbench`, development version `0.1.0.dev0`.
- Import package: `bnf_workbench`, discovered under `src` by setuptools.
- Console entry point: `bnf = bnf_workbench.cli:main`.
- Module entry point: `python -m bnf_workbench`, dispatching to the same main.
- Package version: read through importlib.metadata from distribution metadata.
- Typed package: ship the `py.typed` marker in wheels.
- Runtime dependencies: Lark 1.3.1, Prompt Toolkit 3.0.53, Exrex 0.12.0.
- Dev tools: pytest 9.2.0, mypy 1.20.2, Ruff 0.17.6, build 1.6.1.
- Build backend: setuptools 84.2.1 and wheel 0.48.0.

All direct versions are pinned in pyproject.toml. requirements-dev.lock records
the installed development graph on Linux/Python 3.12.3, without hashes. It is a
tested environment snapshot rather than a guarantee of identical transitive
resolution on every operating system. Keep editable/local project paths and pip
itself out of this dependency snapshot. Regenerate from a clean environment or
distribution metadata if an uncommitted editable checkout confuses pip freeze.

Use `python -m pip install -e '.[dev]'` after creating a virtual environment.
Reproducing the lock can use `pip install -r requirements-dev.lock` followed by
`pip install --no-build-isolation --no-deps -e '.[dev]'`. Users should not need
manual runtime dependency installation. Normal application commands never
contact the network. Offline installation uses an already populated wheelhouse.

## Test organization

Current tests cover coordinate/option bounds, token identity, exception retention,
CLI usage/source-selection semantics, scaffold notices, installed entry points,
and Lark's custom-token Earley compatibility. These tests do not certify any
unimplemented BNF behavior. There are no blanket skips or expected-failure suites.

Add feature tests in their owning guide's files: source, diagnostics, grammar,
grammar frontend, lexer, parser, tree, generator, CLI, and REPL. Prefer real
boundary behavior to mocks of internal implementation. Unit tests may build
shared records directly; integration tests use the real pipeline.

pytest uses importlib import mode and requires the installed package. Do not add
src-directory sys.path modifications or a pytest pythonpath workaround; those
would hide installation failures. Tests treat warnings as errors. Narrow any
necessary third-party warning filter to an identified dependency and reason.

Run these checks with the project environment:

```bash
python -m pytest
python -m mypy
python -m ruff check .
python -m ruff format --check .
python -m pip check
python -m build --no-isolation
```

mypy checks src and tests in strict mode targeting Python 3.11. Ruff checks types,
imports, common errors, and production docstrings. Do not add broad Any types,
unchecked casts, ignored-import settings, or untyped adapters to satisfy checks.
A third-party boundary can use object plus runtime narrowing, as the Lark
compatibility test demonstrates.

## Dependency compatibility

`tests/test_dependency_compatibility.py` uses real Lark with a custom Lexer
subclass and __future_interface__=2. It tests left-recursive, right-recursive,
ambiguous, and empty productions; supplied token source positions; and complete
input consumption. Keep this test independent from production parser stubs.
Any Lark upgrade must pass this test and the eventual full parser suite.

Exrex generation must also receive tests for reproducible random state, bounded
repetitions, output capture, and unsupported expressions when implemented.
Prompt Toolkit integration must be tested with pipe input/dummy output without
requiring a terminal. Do not claim these unimplemented integration paths have
been verified merely because their distributions are installed.

## Distribution verification

Build both sdist and wheel. The sdist must include source, tests, docs, lock
snapshot, example grammars, and the reference source. The wheel contains the
import package, console script metadata, and typing marker; examples and agent
guides need not become runtime package resources.

Install the wheel into a separate fresh virtual environment, with dependencies
already present or supplied from a wheelhouse. Invoke bnf --help and --version
outside the repository. Rebuild a wheel from the sdist to detect missing
MANIFEST content. Verify build outputs and local .venv caches remain gitignored.

For final release, run supported-interpreter checks on Python 3.11 and any newer
versions claimed by project documentation. Local type checking with a 3.11 target
does not substitute for execution on 3.11. Do not publish the development version
or introduce a remote release pipeline as part of a local scaffold change.

## End-to-end acceptance

The example simple_c grammar preserves the supplied reference grammar, with
program.c as its accepted complete source. arithmetic.bnf exercises left
recursion; declarations.bnf places lexical definitions before the default start.

At domain completion, require these commands to work with their documented
statuses and stream separation:

```bash
bnf check examples/simple_c.bnf
bnf test examples/simple_c.bnf examples/program.c
bnf tree examples/simple_c.bnf --start expression --string '10 + (20 - 5)'
bnf generate examples/simple_c.bnf --start expression --count 10 --seed 42
```

Run several hundred generated-and-reparsed examples in the generator tests.
Reject missing expressions, joined keywords, split integers, and missing
semicolons. Exercise interactive reload after valid, invalid, and restored
revisions. A release requires all domain tests, usable syntax/installation
documentation, a selected project license, and the specification's offline
runtime behavior.
