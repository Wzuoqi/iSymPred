"""Shared evaluation harness for ``lab/``.

Modules in this package contain zero direction-specific logic. Candidate
directions may import from here; they must not import each other.
"""

__all__ = [
    "assets",
    "contracts",
    "links",
    "metrics",
    "registry",
    "scaffold",
    "scoreboard",
    "splits",
    "universe",
]
