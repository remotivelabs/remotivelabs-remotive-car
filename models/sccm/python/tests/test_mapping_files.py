"""The mapping files this project ships load.

A file the library refuses stops the model at start-up, in the container. This says so here.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from remotivelabs.topology.mapping import load_mapping

MAPPINGS = sorted((Path(__file__).parent.parent / "config").glob("*.gateway-mapping.yaml"))


@pytest.mark.parametrize("path", MAPPINGS, ids=lambda p: p.name)
def test_the_mapping_file_loads(path: Path) -> None:
    assert load_mapping(path).mappings


def test_there_are_mapping_files_to_load() -> None:
    """A moved or renamed file would otherwise leave this module checking nothing."""
    assert MAPPINGS
