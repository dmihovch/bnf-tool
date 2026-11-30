# Per-user installation

## Assignment and boundaries

This task owns `install.sh`, `tests/test_install.py`, installer documentation,
and the source-distribution manifest entries. It consumes the completed
packaging behavior and the existing Tree-sitter package. Domain modules,
shared records, dependency declarations, licensing, publishing, and the
four-command CLI are unchanged.

## Delivered behavior

`./install.sh` installs the CLI and the Neovim package for the current user.
The installer runs in Bash 4.4+ and requires GNU coreutils, Python 3.11+ with
venv and pip support, Neovim 0.11+, make, and a C compiler. GNU `readlink -f`
resolves the script location. GNU `mv -T` replaces an installation pointer
without following its directory target. Linux is the verification platform.
The script accepts `--help` and rejects unknown arguments.

The command link is `~/.local/bin/bnf`. Application files live under
`${XDG_DATA_HOME:-~/.local/share}/bnf-workbench/`. The installer asks Neovim
for `stdpath('data')`, including `NVIM_APPNAME`, and links five runtime assets
under its standard `site` directory:

- `plugin/bnf_workbench.lua`
- `lua/bnf_workbench.lua`
- `ftplugin/bnf_workbench.lua`
- `parser/bnf_workbench.so`
- `queries/bnf_workbench/`

Neovim and lazy.nvim load these files through their existing runtime support.
The installation adds no custom loader and makes no runtimepath or Neovim
configuration changes. Opening `.bnf` activates the filetype, highlighter,
and definition mapping.

Pip downloads pinned build and runtime dependencies. `PIP_NO_INDEX` and
`PIP_FIND_LINKS` support an existing offline wheelhouse. The installer creates
a private venv and installs from a copied source tree, so it does not depend
on the checkout afterward. Source copies exclude local package metadata and
bytecode. Editor copies contain the generated C sources, Lua runtime, queries,
Makefile, and README without node_modules or existing parser binaries.

The build checks open an example grammar in headless Neovim and require
filetype detection, a syntax-error-free parse, and the `gd` mapping. The
installed CLI validates the arithmetic grammar before activation.

## PATH configuration

The shell named by `SHELL` selects the startup files. An unset `SHELL` selects
Bash. Unsupported shells fail before installation changes.

| Shell | Updated startup files |
| --- | --- |
| Bash | `~/.bashrc` and the first existing file among `~/.bash_profile`, `~/.bash_login`, `~/.profile`. The default login file is `~/.profile`. |
| Zsh | `.zshrc` and `.zprofile` under exported `ZDOTDIR`, or `HOME` when unset. |

Each file receives a guarded PATH statement once. The statement adds
`$HOME/.local/bin` only when absent from PATH. HOME and PATH expand when the
user's shell reads the file; installation paths are not interpolated into
shell code. Existing file contents, permissions, and dotfile symlinks are
preserved. A leading newline separates the statement from existing content
without a final newline.

New terminals read the updated configuration. The installer prints an
`export PATH` command for the terminal already open. An executed child process
cannot change the parent shell's environment.

## Activation and failures

All six public links refer through one `current` symlink. Each build uses a new
private installation directory. The script checks existing destinations and
requires an owned directory name and an exact marker before replacing or
removing a previous installation. Unrelated files, directories, and symlinks
are rejected.

PATH files are updated after both components pass their build checks. The
installer saves private copies of modified startup files until activation.
Activation creates missing public links and replaces the shared pointer.
An update from the previous custom loader replaces only the link targeting
`current/editor/bootstrap.lua`, retaining its original target for rollback.
A failed build removes the candidate directory. A failed activation removes
new public links, restores replaced links and existing startup files, removes
newly created startup files, and preserves the previous installation.
Restoration preserves dotfile symlinks. A failed restoration retains its backups and reports their
location. An interruption after activation preserves the committed files and
links. EXIT, HUP, INT, and TERM handlers perform cleanup.

Successful updates remove their temporary backups and the previous
installation. They remove the old native package link only when it targets
`current/editor`. The old custom loader disappears with the previous
installation. A previous-installation cleanup failure is reported without
removing the new active installation. Updates from the earlier Python
installer use the same marker and private directory layout.

`MANIFEST.in` includes the shell script and editor sources in the source
distribution. The wheel retains its CLI-only contents. ShellCheck and
`bash -n` check the installer. Python tests remain under strict mypy.
Shell parameters have no type-annotation syntax.

## Verification

Repository checks use Python 3.12.3 in `.venv`. Installer tests source the
shell functions in separate Bash processes and exercise real filesystem
operations. They verify activation, updates, owned destinations, rollback
after partial activation, interrupted activation, custom-loader migration and
its rollback, unrelated legacy-package preservation, existing profile and
symlink preservation, missing/invalid ownership markers, relative-XDG
rejection, and help outside the checkout. Only a failure at the pointer
commit is injected; successful installation is verified separately.

PATH tests start fresh Bash interactive and login shells and verify command
lookup after setup. They cover all three login-profile choices, paths with
spaces and Unicode, repeated setup, existing PATH entries, and symlinked
dotfiles. Zsh file selection and exported ZDOTDIR are checked on the filesystem;
the verification environment has no Zsh executable.

| Command | Result |
| --- | --- |
| `.venv/bin/python -m pytest` | 538 passed, including 33 installer tests |
| `.venv/bin/python -m mypy` | Strict check passed for 26 files |
| `.venv/bin/python -m ruff check .` | Passed |
| `.venv/bin/python -m ruff format --check .` | 48 files formatted |
| `bash -n install.sh` | Passed |
| `shellcheck install.sh` | Passed |
| `.venv/bin/python -m build --no-isolation --sdist --wheel` | Source distribution and CLI wheel built |
| `make test` in the editor package | Eight corpus cases, 98 editor behavioral checks, and two installed startup modes passed |

Separate real-install checks used Bash 5.2, Neovim 0.11.6, and the system C
compiler under isolated HOME and XDG directories in `/tmp`. Paths included
spaces, apostrophes, and Unicode. Pip installed pinned cached wheels through
`PIP_NO_INDEX=1` and `PIP_FIND_LINKS`. Network downloads were unavailable in
the sandbox; online resolution was not verified. The AppImage Neovim
executable required the environment-specific `APPIMAGE_EXTRACT_AND_RUN=1`.

The shell installer updated installations created by the earlier Python
installer and the custom-loader version. A separate clean installation and a
repeat update ran directly from an unpacked source distribution. The archive
contained an executable `install.sh`, generated parser sources, runtime,
queries, Makefile, and `test/runtime.lua`. It excluded the replaced Python
installer and custom bootstrap. Successful updates removed the previous
installation. Both startup files retained one PATH statement after the repeat
update. The unpacked source directory was then removed.

Fresh Bash login and interactive shells found the installed command without
a manual PATH export. The installed CLI passed help, version, grammar
validation, input testing, tree display, and seeded generation outside the
checkout. All three generated arithmetic inputs passed a separate installed
CLI parse. Neovim started with an empty configuration and loaded the standard
site runtime without a runtimepath edit. It detected `.bnf`, parsed the
grammar, started highlighting, distinguished syntactic and lexical captures,
and jumped to a definition with `gd`.

A real update with `CC=/usr/bin/false` failed during compilation. It preserved
the active pointer and startup-file contents, removed the candidate directory,
and left `bnf` usable from a fresh Bash login shell. Installer-specific checks
have no unresolved failures.

The startup checks cover native loading and a plugin manager that disables
native loading and resets packpath. Both modes require the standard site
runtime to activate filetype detection, parsing, highlighting, and `gd`.
They verify that repeated plugin execution does not duplicate registrations
and the editor package directory was not added to runtimepath.

A separate isolated install using the user's installed lazy.nvim version and
its default runtime settings migrated the old custom-loader installation.
It passed filetype, parser, highlight, navigation, and unchanged-runtimepath
assertions. The user's existing installation was migrated to the standard
runtime layout, removing the custom loader and native package link.
The normal user configuration passed the editor assertions with
`loadplugins=false`. Hashes of all 19 existing Neovim Lua and shell startup
files matched their values before migration.
That normal configuration also reported LuaSnip and Mason write errors under
the filesystem sandbox, as it did before the BNF repair; BNF checks passed.

## Assumptions and deferred behavior

Native Windows and macOS support, automatic OS package installation, shells
other than Bash and Zsh, custom editor configurations that remove the data
site from runtimepath or suppress all runtime plugins, and simultaneous
installer processes are outside this task.
Updates require the same data locations as the existing installation.
Newline-containing data paths and HOME paths containing colons or newlines
are rejected. Other editors remain outside the existing Tree-sitter scope.

The project license remains unselected. No public domain contract changed.
The shell implementation cannot carry Python parameter annotations;
ShellCheck covers shell diagnostics and strict mypy covers Python tests.
No assigned installer requirement remains unmet.
The guide remains active pending integration acceptance.
