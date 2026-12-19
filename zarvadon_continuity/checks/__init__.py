"""Checks: the only place in the package that touches the outside world.

Each check returns a plain dict.  A dict is evidence only if it came from a
run; nothing in this package invents one.
"""

from .registry import CHECKS, run_check  # noqa: F401
