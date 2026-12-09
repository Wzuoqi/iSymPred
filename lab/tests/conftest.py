"""Pytest configuration for lab tests.

Makes the repo root importable (so ``import lab`` works regardless of the
invocation cwd) and registers the ``integration`` marker for opt-in
real-data tests. Runs with ``venv/bin/python -m pytest lab/tests``.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "integration: requires real data/ assets (run with '-m integration')"
    )
