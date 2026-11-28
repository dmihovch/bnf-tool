"""Public package identity for the BNF Workbench development scaffold.

Domain APIs live in their owning modules. Importing this package performs no
filesystem access, terminal setup, grammar compilation, or network activity.
"""

from importlib.metadata import version

__version__: str = version("bnf-workbench")
