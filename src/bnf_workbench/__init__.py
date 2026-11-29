"""Expose the version from the installed BNF Workbench distribution metadata."""

from importlib.metadata import version

__version__: str = version("bnf-workbench")
