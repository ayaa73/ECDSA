"""Tests for core/birthday.py (P4): birthday-attack arithmetic and search."""
from __future__ import annotations

import math

import pytest

from ecdsa_edu.core.birthday import (
    CollisionSearch, collision_probability, count_pairs, fifty_percent_log2, fifty_percent_point,
    trial_counts, truncated_hash,
)
from ecdsa_edu.core.curves_registry import get_curve
from ecdsa_edu.core.hashing import hash_message


@pytest.mark.parametrize("name", ["toy-17", "toy-97"])
@pytest.mark.parametrize("hash_name", ["sha256", "sha1"])
def test_truncated_hash_matches_ecdsa_e(name, hash_name):
    curve = get_curve(name)
    for msg in (b"", b"abc", b"Pay Bob 10 USD"):
        assert truncated_hash(msg, curve.n.bit_length(), hash_name) == hash_message(msg, curve, hash_name)


def test_truncated_hash_rejects_bad_input():
    with pytest.raises(TypeError):
        truncated_hash("text", 7)
    with pytest.raises(ValueError):
        truncated_hash(b"x", 0)
    with pytest.raises(ValueError):
        truncated_hash(b"x", 7, "md17")


def test_count_pairs():
    assert [count_pairs(m) for m in (0, 1, 2, 3, 13)] == [0, 0, 1, 3, 78]
    with pytest.raises(ValueError):
        count_pairs(-1)


def test_collision_probability_worked_example():
    trace = []
    p = collision_probability(13, 2 ** 7, trace)
    assert p == pytest.approx(0.4558, abs=1e-3)  # 78 pairs, lambda = 78/128
    assert [s.title for s in trace][0] == "Count the pairs of messages"
    assert trace[0].values["pairs"] == "78"
    assert len(trace) == 5


def test_collision_probability_limits():
    assert collision_probability(0, 100) == 0 and collision_probability(1, 100) == 0
    assert collision_probability(10_000, 100) == pytest.approx(1.0)


@pytest.mark.parametrize("bits,expected", [(7, 13.3), (16, 301.4), (32, 77163), (64, 5.057e9)])
def test_fifty_percent_point_matches_spec_table(bits, expected):
    assert fifty_percent_point(2 ** bits) == pytest.approx(expected, rel=2e-3)
    assert fifty_percent_log2(2 ** bits) == pytest.approx(math.log2(expected), abs=0.02)


def test_fifty_percent_point_for_huge_outputs():
    assert fifty_percent_point(2 ** 256) == pytest.approx(4.006e38, rel=2e-3)
    assert fifty_percent_point(2 ** 160) == pytest.approx(1.423e24, rel=2e-3)


def test_collision_search_finds_two_different_messages_with_one_digest():
    search = CollisionSearch(8)
    result = search.run_to_collision()
    earlier_msg, earlier_idx = result.earlier
    assert earlier_msg != result.message and earlier_idx < result.index == search.count
    assert truncated_hash(earlier_msg.encode(), 8) == truncated_hash(result.message.encode(), 8) == result.digest


def test_collision_search_validates_arguments():
    with pytest.raises(ValueError):
        CollisionSearch(0)
    with pytest.raises(ValueError):
        CollisionSearch(33)
    with pytest.raises(ValueError):
        CollisionSearch(8, "md17")


def test_trial_counts_cluster_around_the_theory():
    counts = trial_counts(10, "sha1", runs=200)
    median = sorted(counts)[len(counts) // 2]
    assert 0.6 * fifty_percent_point(2 ** 10) < median < 1.5 * fifty_percent_point(2 ** 10)
