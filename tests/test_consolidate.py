import numpy as np

from atlas import consolidate


def unit(*rows):
    m = np.asarray(rows, dtype=np.float32)
    return m / np.linalg.norm(m, axis=1, keepdims=True)


def test_cluster_joins_close_claims_and_keeps_far_ones_apart():
    vectors = unit([1, 0, 0], [0.99, 0.1, 0], [0, 1, 0], [0.98, 0.05, 0.1], [0, 0, 1])
    assert consolidate.cluster(vectors, 0.85) == [[0, 1, 3], [2], [4]]


def test_cluster_caps_the_size():
    vectors = unit(*([[1, 0, 0]] * 5))
    assert consolidate.cluster(vectors, 0.85, max_size=2) == [[0, 1], [2, 3], [4]]


def test_status_rule():
    assert consolidate.status({"wikipedia"}, False) == "single_source"
    assert consolidate.status({"wikipedia", "press"}, False) == "solid"
    assert consolidate.status({"official"}, False) == "solid"
    assert consolidate.status({"scholarly", "press"}, True) == "conflicting"


def test_a_judgement_must_place_every_claim_once():
    ok = consolidate.Judgement(
        groups=[
            {"members": [1, 3], "summary": "x" * 10, "conflicting": False},
            {"members": [2], "summary": "y" * 10, "conflicting": False},
        ]
    )
    twice = consolidate.Judgement(
        groups=[
            {"members": [1, 2], "summary": "x" * 10, "conflicting": False},
            {"members": [2], "summary": "y" * 10, "conflicting": False},
        ]
    )
    assert consolidate._valid(ok, 3)
    assert not consolidate._valid(twice, 3)
