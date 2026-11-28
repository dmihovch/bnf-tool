# Interactive testing and grammar reloads

## Owned concern

Implement `src/bnf_workbench/repl.py`. Public boundaries are
`run_repl(grammar_path, *, start_symbol=None) -> None`,
`reload_grammar(SessionState, *, force=False) -> ReloadResult`, and
`execute_command(SessionState, command) -> bool`. Own Prompt Toolkit input,
interactive command presentation, session history, and transactional reloads.
Reuse domain APIs for grammar interpretation and parsing.

## Imported contracts

Build a grammar with `parse_grammar(SourceText)` followed by `validate_grammar`
and `compile_parser`. A `CompiledParser` retains its selected normalized start
at `parser.grammar.start_symbol`. `parser.parse(SourceText)` returns a concrete
tree on full success or raises a structured lexical/syntax error.
`format_diagnostic` and `format_tree` return display text without stream writes.
`generate_inputs` returns a complete verified batch or raises GenerationError.

`SessionState(grammar_path, parser, grammar_digest, is_tree_enabled=False)` is
mutable and owned by this session. Its digest is SHA-256 bytes for the exact
grammar byte snapshot that produced the current parser. No background watcher
or application-wide singleton is needed.

`ReloadResult` has the following valid outcomes:

| Outcome | is_current | was_reloaded | diagnostic |
| --- | --- | --- | --- |
| Same valid bytes | True | False | None |
| New valid parser committed | True | True | None |
| Invalid/unreadable revision | False | False | Error |

Returning is_current=False means the caller must skip this source submission.
The last valid parser remains in memory but must not silently validate against
an invalid newer revision.

## Initial session

Read one byte snapshot in a context manager, decode UTF-8 without newline
translation, hash those bytes, parse, validate the requested start, and compile.
Publish SessionState only after all stages succeed. Initial failures propagate
as GrammarError or OperationalError for CLI formatting and status handling.

Display the application name, grammar path, selected BNF start, and `:help`
hint once. Use a `PromptSession[str]` with in-memory history for the current
session; persistent history files are not required by the specification.
The official [Prompt Toolkit input documentation](https://python-prompt-toolkit.readthedocs.io/en/stable/pages/asking_for_input.html)
describes sessions, history, and key bindings.

## Editing and submission

Enter submits the complete buffer. Alt+Enter inserts a newline without
submission. In terminals, Alt+Enter may arrive as Escape then Enter; define
and test the binding against the pinned Prompt Toolkit release. Use multiline
editing with explicit bindings; do not wait for a source-language terminator or
guess completion from the grammar. Arrow keys and ordinary cursor editing retain
Prompt Toolkit behavior.

Ctrl+C discards the current edit and returns to the prompt. Ctrl+D exits cleanly.
An empty buffer is valid source input to test and must not be mistaken for EOF.
Colon commands are recognized only for a submission whose first non-whitespace
character is `:`. Other buffers, including multiline buffers, are source text.

Before parsing each source submission, call reload_grammar. If it rejects the
disk revision, display the diagnostic and state that this submission was not
tested. Continue the session. If a valid replacement was committed, notify the
user of the reload and any selected-start change before showing the new result.
Create `SourceText(buffer, name="<interactive>")` and call parser.parse.

Write VALID or INVALID as the result. Write diagnostics to stderr, and render
the concrete tree after VALID when is_tree_enabled is true. Expected failures
must not terminate the loop or display backend traceback details.

## Reload transaction

1. Read one current byte snapshot. Missing files, permission errors, and UTF-8
   decode failures return a rejected ReloadResult with an operational diagnostic.
2. Hash those same bytes. If the digest matches the active successful digest and
   force is False, return the unchanged-valid outcome.
3. Parse and validate a candidate grammar without mutating session fields.
4. Preserve the current start if it still exists and is productive. If it no
   longer can be selected, try the candidate's normal default start and notify
   the user if it changes. A lexical-only candidate with no usable preserved
   start requires an explicit valid choice and cannot be committed silently.
5. Compile the candidate parser. On any expected grammar/operational failure,
   return a rejected outcome and retain parser, digest, selected start, and tree
   preference exactly as before.
6. Assign the new parser and digest only after successful compilation. Return
   is_current=True and was_reloaded=True.

Keep the digest of the last successful revision on rejection. Repeated source
submissions therefore continue to reject the invalid file rather than treating
its observed bytes as current. Reverting the file to the old valid bytes permits
testing again. `force=True` recompiles even an unchanged file for `:reload`.

## Colon commands

| Command | Behavior |
| --- | --- |
| `:help` | Display this command list and newline/submission bindings |
| `:start RULE` | Validate/compile the current grammar for the requested start; commit only on success |
| `:reload` | Force a reload transaction and display its result |
| `:rules` | List original rule names in declaration order |
| `:tree` | Toggle tree display and show the new preference |
| `:generate [N]` | Check reload status and generate N verified inputs; default N is 1 |
| `:quit` | Return False from execute_command and exit the loop |

All other command paths return True. Reject unknown commands, extra arguments,
missing required arguments, and nonpositive generation counts without changing
usable state. Quit/help must remain available when the file is invalid. A failed
`:start` preserves the active parser. Do not add a shell escape, arbitrary Python
evaluation, new commands, or a full-screen interface.

## Required tests

Create `tests/test_repl.py` using Prompt Toolkit pipe input and dummy output or
an equivalent public testing interface. Script single-line and multiline
submissions, empty input, Enter/Alt+Enter, Ctrl+C, Ctrl+D, every command,
start selection, tree toggle, and generation errors without requiring a real TTY.

Use temporary grammar files to test unchanged bytes, changed bytes with unchanged
timestamps, valid reload, invalid syntax, selected-start removal, new default,
missing files, invalid UTF-8, repeated invalid revisions, restored valid bytes,
and forced reload. Assert that an invalid revision does not mutate session state
and that parser.parse is not called for its blocked submission. Test initial
load failure separately from recoverable in-session reload failure.
