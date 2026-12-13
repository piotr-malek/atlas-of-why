import json
from pathlib import Path

import pytest

from atlas.contracts.marts import CONTRACTS

FIXTURE_MARTS = Path(__file__).parent / "fixtures" / "marts"


@pytest.mark.parametrize("name", sorted(CONTRACTS))
def test_fixture_marts_follow_their_contract(name):
    rows = json.loads((FIXTURE_MARTS / f"{name}.json").read_text())
    assert rows
    for row in rows:
        CONTRACTS[name].model_validate(row)
