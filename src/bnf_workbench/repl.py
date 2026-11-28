"""Interactive session state and transactional grammar-reload boundaries.

Terminal editing belongs here; grammar interpretation remains in domain modules.
See ``docs/implementation/repl.md`` for stale-revision and submission behavior.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from bnf_workbench.diagnostics import Diagnostic
from bnf_workbench.parser import CompiledParser


@dataclass(slots=True)
class SessionState:
    """Mutable state owned by one interactive session.

    Attributes:
        grammar_path: Grammar file read for manual and automatic reloads.
        parser: Last successfully compiled grammar and selected start symbol.
        grammar_digest: SHA-256 digest of the bytes that produced parser.
        is_tree_enabled: Whether successful submissions display their trees.
    """

    grammar_path: Path
    parser: CompiledParser
    grammar_digest: bytes
    is_tree_enabled: bool = False


@dataclass(frozen=True, slots=True)
class ReloadResult:
    """Whether the on-disk revision can be used for the current submission.

    A rejected revision sets is_current and was_reloaded to False and carries
    one diagnostic. SessionState retains the last valid parser and digest.
    """

    is_current: bool
    was_reloaded: bool
    diagnostic: Diagnostic | None = None


def reload_grammar(session: SessionState, *, force: bool = False) -> ReloadResult:
    """Compare file contents and replace session state only after compilation.

    An unchanged valid revision returns is_current=True, was_reloaded=False.
    Invalid or unreadable revisions return a diagnostic without replacing the
    active parser. The caller must skip input testing when is_current=False.

    Raises:
        NotImplementedError: Until transactional reloading is implemented.
    """
    raise NotImplementedError("Grammar reloading: docs/implementation/repl.md")


def execute_command(session: SessionState, command: str) -> bool:
    """Execute a colon command and return whether the session should continue.

    Only :quit returns False. Invalid commands emit a diagnostic and preserve
    usable session state. Source submissions must not call this function.

    Raises:
        NotImplementedError: Until interactive commands are implemented.
    """
    raise NotImplementedError("Interactive commands: docs/implementation/repl.md")


def run_repl(grammar_path: Path, *, start_symbol: str | None = None) -> None:
    """Load a grammar and run a Prompt Toolkit session until quit or EOF.

    Enter submits one buffer; Alt+Enter inserts a newline. Ctrl+C discards the
    current edit and continues. Every source submission first checks reload
    status. Initial grammar and operational failures propagate to the CLI.

    Raises:
        GrammarError: If the initial grammar or selected start is invalid.
        OperationalError: If the initial file or terminal cannot be read.
        NotImplementedError: Until interactive testing is implemented.
    """
    raise NotImplementedError("Interactive testing: docs/implementation/repl.md")
