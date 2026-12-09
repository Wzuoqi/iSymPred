"""Step A scaffold tests: registry, spec cards, scaffold, packaging."""

from __future__ import annotations

from pathlib import Path

import pytest

from lab import LAB_ROOT, README_PATH, REPO_ROOT, TEMPLATE_DIR
from lab.common import contracts, registry, scaffold

EXPECTED_IDS = [
    "d01_graph",
    "d02_bayes",
    "d03_occf",
    "d04_semantic",
    "d05_nnpu",
    "d06_profile",
    "d07_conformal",
]


def test_all_seven_directions_present():
    specs = registry.scan_directions(LAB_ROOT)
    assert [s.id for s in specs] == EXPECTED_IDS


def test_spec_numbers_unique_and_ordered():
    specs = registry.scan_directions(LAB_ROOT)
    numbers = [s.number for s in specs]
    assert numbers == sorted(numbers)
    assert len(set(numbers)) == len(numbers)


@pytest.mark.parametrize("dir_id", EXPECTED_IDS)
def test_card_status_matches_spec(dir_id: str):
    spec = next(s for s in registry.scan_directions(LAB_ROOT) if s.id == dir_id)
    card = spec.card_path(LAB_ROOT)
    assert card.exists(), f"{card} missing"
    assert contracts.parse_card_status(card) == spec.status
    assert spec.status == "proposed"  # Step A: nothing started yet


@pytest.mark.parametrize("dir_id", EXPECTED_IDS)
def test_proposal_doc_exists(dir_id: str):
    spec = next(s for s in registry.scan_directions(LAB_ROOT) if s.id == dir_id)
    path = REPO_ROOT / spec.proposal
    assert path.is_file(), f"proposal doc not found: {path}"


def test_readme_registry_block_in_sync():
    specs = registry.scan_directions(LAB_ROOT)
    problems = registry.check_sync(specs, README_PATH)
    assert problems == [], "\n".join(problems)


def test_setup_py_excludes_lab_package():
    setup_text = (REPO_ROOT / "setup.py").read_text(encoding="utf-8")
    assert 'exclude=["lab", "lab.*"]' in setup_text
    from setuptools import find_packages

    packages = find_packages(str(REPO_ROOT))
    assert "lab" in packages  # lab is a real package...
    excluded = find_packages(str(REPO_ROOT), exclude=["lab", "lab.*"])
    assert not any(p == "lab" or p.startswith("lab.") for p in excluded)


def test_create_direction_in_tmp_root(tmp_path: Path):
    dest = scaffold.create_direction(
        lab_root=tmp_path,
        dir_id="d08_demo",
        title="演示方向",
        proposal="logs/08_algorithm_proposals/01_heterogeneous_graph_link_prediction.md",
        deps=["numpyro"],
        needs_gpu=False,
        weeks="3-4",
    )
    # Template subdirectories were copied.
    for sub in ("src", "tests", "results"):
        assert (dest / sub).is_dir()
    # The generated spec.json validates and matches the directory name.
    spec = contracts.load_spec(dest / "spec.json")
    assert spec.id == "d08_demo"
    assert spec.number == 8
    assert spec.deps == ["numpyro"]
    # The generated STATUS.md card carries the expected status header.
    assert contracts.parse_card_status(dest / "STATUS.md") == "proposed"
    # Placeholders were fully substituted.
    card_text = (dest / "STATUS.md").read_text(encoding="utf-8")
    assert "__ID__" not in card_text and "__DATE__" not in card_text


def test_create_direction_rejects_bad_id(tmp_path: Path):
    with pytest.raises(ValueError, match="direction id"):
        scaffold.create_direction(lab_root=tmp_path, dir_id="not_valid", title="x")
    with pytest.raises(ValueError, match="direction id"):
        scaffold.create_direction(lab_root=tmp_path, dir_id="d8_x", title="x")


def test_template_dir_intact():
    for rel in ("STATUS.md", "README.md", "spec.json"):
        assert (TEMPLATE_DIR / rel).is_file()
