"""
The README's test counts, checked against the suite that is actually running.

They have drifted twice: 263 across 25 files when it was 265/27, and 329/31
when it was 348/32. Each time the number was corrected by hand and each time it
went stale again a few commits later, which is the same shape as every other
defect this project has found in itself — a figure that was true once, left
standing after the thing it described moved.

So it is measured rather than remembered. pytest knows the collected count
exactly; `conftest.pytest_collection_modifyitems` records it, and this compares
it to what the README claims. Counting `def test_` in the source would not
work: five files use `@parametrize` and would be undercounted.

The check skips rather than fails when only part of the suite was selected,
because `pytest tests/test_demo.py` collects nine items and the README is not
wrong about that.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.conftest import COLLECTED

README = Path(__file__).resolve().parent.parent / "README.md"
TEST_FILES = sorted(p.name for p in (Path(__file__).resolve().parent).glob("test_*.py"))
# The one CI leaves out, because it needs the `rag` extra.
CI_EXCLUDES = "test_embeddings.py"


def readme_claim() -> tuple[int, int, int]:
    """The (total, ci, files) the README states, from the Quick Start line."""
    text = README.read_text()
    match = re.search(r"(\d+) tests across (\d+) files \(CI runs (\d+):", text)
    assert match, "the README no longer states its test counts in the expected form"
    return int(match.group(1)), int(match.group(3)), int(match.group(2))


def test_the_readme_states_the_number_of_test_files_it_has():
    _, _, claimed_files = readme_claim()

    assert claimed_files == len(TEST_FILES), (
        f"README says {claimed_files} test files; there are {len(TEST_FILES)}"
    )


def test_the_readme_states_the_number_of_tests_that_actually_collect():
    collected = COLLECTED.get("count")
    files = COLLECTED.get("files") or set()
    if collected is None:
        pytest.skip("collection count unavailable")

    ran_everything = files >= set(TEST_FILES)
    ran_ci_selection = files >= {f for f in TEST_FILES if f != CI_EXCLUDES} and (
        CI_EXCLUDES not in files
    )
    claimed_total, claimed_ci, _ = readme_claim()

    if ran_everything:
        assert collected == claimed_total, (
            f"README says {claimed_total} tests; {collected} collected"
        )
    elif ran_ci_selection:
        assert collected == claimed_ci, (
            f"README says CI runs {claimed_ci} tests; {collected} collected"
        )
    else:
        pytest.skip("only part of the suite was selected; the README is not about that")


def test_the_two_figures_differ_by_the_file_ci_leaves_out():
    """
    A sanity check on the pair. If they are ever equal, either CI stopped
    excluding `test_embeddings.py` or one of the numbers was copied from the
    other without being measured.
    """
    claimed_total, claimed_ci, _ = readme_claim()

    assert claimed_total > claimed_ci
    assert CI_EXCLUDES in TEST_FILES
