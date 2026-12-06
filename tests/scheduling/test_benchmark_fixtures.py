"""Tests for the P0-A deterministic benchmark fixtures and canonical hashing."""

from decimal import Decimal

import pytest

from construction_pm.scheduling.benchmark_fixtures import (
    SHAPES,
    _edges,
    canonical_hash,
    canonical_json,
    date_network,
    date_schedule_payload,
    environment_fingerprint,
    leveling_case,
    leveling_orchestration_case,
    leveling_orchestration_payload,
    leveling_payload,
    measure,
    peak_rss_kb,
    run_date_schedule,
    run_leveling,
    run_leveling_orchestration,
    run_time_schedule,
    time_network,
    time_schedule_payload,
)


@pytest.mark.parametrize("shape", SHAPES)
def test_date_fixture_is_reproducible(shape):
    first = date_network(200, shape, seed=7)
    second = date_network(200, shape, seed=7)
    assert first.activities == second.activities
    assert first.relationships == second.relationships
    assert first.counts == second.counts


@pytest.mark.parametrize("shape", SHAPES)
def test_time_fixture_is_reproducible(shape):
    first = time_network(100, shape, seed=7, float_days=2)
    second = time_network(100, shape, seed=7, float_days=2)
    assert first.activities == second.activities
    assert first.relationships == second.relationships
    assert first.project_finish == second.project_finish


def test_leveling_fixture_is_reproducible():
    first = leveling_case(100, seed=7)
    second = leveling_case(100, seed=7)
    assert first.activities == second.activities
    assert first.capacities == second.capacities


@pytest.mark.parametrize("shape", SHAPES)
def test_all_fixture_edges_point_forward_so_the_network_is_a_dag(shape):
    for size in (0, 1, 2, 3, 17, 200):
        for predecessor, successor, _ in _edges(size, shape, seed=3):
            assert 0 <= predecessor < successor < size


def test_seed_changes_the_dag_but_not_the_activity_set():
    first = date_network(200, "dag", seed=1)
    second = date_network(200, "dag", seed=2)
    assert first.activities == second.activities
    assert first.relationships != second.relationships


def test_date_fixture_counts_match_the_network_size():
    fixture = date_network(1000, "dag")
    assert fixture.counts["activities"] == 1000
    assert fixture.counts["relationships"] > 0


def test_canonical_hash_is_stable_and_order_insensitive_for_mappings():
    left = {"a": 1, "b": {"y": 2, "x": 1}}
    right = {"b": {"x": 1, "y": 2}, "a": 1}
    assert canonical_json(left) == canonical_json(right)
    assert canonical_hash(left) == canonical_hash(right)


def test_canonical_hash_changes_when_a_value_changes():
    assert canonical_hash({"float": 1}) != canonical_hash({"float": 2})


def test_date_schedule_payload_is_deterministic_for_one_network():
    fixture = date_network(60, "mixed", seed=5)
    first = canonical_hash(date_schedule_payload(run_date_schedule(fixture)))
    second = canonical_hash(date_schedule_payload(run_date_schedule(fixture)))
    assert first == second


def test_time_schedule_payload_is_deterministic_for_one_network():
    fixture = time_network(40, "mixed", seed=5, float_days=1)
    first = canonical_hash(time_schedule_payload(run_time_schedule(fixture)))
    second = canonical_hash(time_schedule_payload(run_time_schedule(fixture)))
    assert first == second


def test_leveling_case_actually_over_allocates_and_shifts():
    fixture = leveling_case(40)
    shifts = run_leveling(fixture)
    assert shifts, "the fixture must exercise real leveling work"
    assert all(shift.shift_working_days > 0 for shift in shifts)
    assert canonical_hash(leveling_payload(shifts)) == canonical_hash(
        leveling_payload(run_leveling(leveling_case(40)))
    )


@pytest.mark.parametrize(
    ("size", "expected_hash"),
    [
        (40, "f4c24a36388a6b4fe8a46e67e4a4187b4bba7ccdab2e195f12aa7758e7834cf6"),
        (60, "7fd94ae8f175e65a134f457823d3aa5f5b3d7242822829aca449e5191071f9d6"),
        (110, "f0b179207a5ef97ef944536f9615e5a8a1083fea33069c7bb266c22a1a321ccb"),
    ],
)
def test_leveling_shift_sequence_matches_the_pre_ledger_reference(size, expected_hash):
    """Golden hashes captured from the reference engine before P0-D."""

    assert canonical_hash(leveling_payload(run_leveling(leveling_case(size)))) == expected_hash


def test_measure_reports_real_samples_and_process_peak_rss():
    timing = measure(lambda: sum(range(1000)), repeat=3, warmup=1)
    assert timing["wall"]["count"] == 3
    assert timing["cpu"]["count"] == 3
    assert timing["wall"]["min_ms"] >= 0
    assert timing["peak_rss_kb"] > 0
    assert "result" in timing


def test_peak_rss_kb_is_measured_without_the_posix_resource_module():
    """Windows ships no POSIX `resource`, and the scheduling ledgers compare Peak RSS.

    The fixture module therefore has to read the same process high-water mark from
    PSAPI there; a zero would silently pass every memory ceiling the ledgers set.
    """

    before = peak_rss_kb()
    assert before > 0, "peak RSS is a number on this platform, not a placeholder"

    # 64 MiB written page by page, so a working-set reader has to notice the whole
    # of it; a reader that only counts committed but untouched pages notices none.
    size = 64 * 1024 * 1024
    block = bytearray(size)
    for offset in range(0, size, 4096):
        block[offset] = 1
    during = peak_rss_kb()

    assert during >= before, (before, during)
    assert during - before >= 8 * 1024, (before, during)
    del block
    # Peak RSS is a high-water mark: freeing the memory must not lower the answer,
    # which is what separates a real reading from the current working set.
    assert peak_rss_kb() >= during, "peak RSS went down when memory was released"

    import sys

    from construction_pm.scheduling import benchmark_fixtures

    if sys.platform == "win32":
        assert benchmark_fixtures.resource is None
        assert benchmark_fixtures._win32_peak_working_set_kb() >= 8 * 1024
    else:
        assert benchmark_fixtures.resource is not None


def test_environment_fingerprint_reports_capacity():
    fingerprint = environment_fingerprint("deadbeef")
    assert fingerprint["python"]
    assert fingerprint["cpu_count"] >= 1
    assert fingerprint["git_sha"] == "deadbeef"


def test_leveling_case_rejects_invalid_arguments():
    with pytest.raises(ValueError):
        leveling_case(10, resources=0)
    with pytest.raises(ValueError):
        date_network(10, "unknown-shape")


def test_time_amounts_remain_decimal_in_the_payload():
    fixture = time_network(20, "dag", float_days=1)
    result = run_time_schedule(fixture)
    payload = time_schedule_payload(result)
    sample = payload["floats"]["ACT-0000000"]
    assert isinstance(sample["total_float_value"], str)
    assert Decimal(sample["total_float_value"]) >= Decimal("0")


def test_leveling_orchestration_fixture_is_reproducible():
    first = leveling_orchestration_case(20)
    second = leveling_orchestration_case(20)
    assert first.counts == second.counts
    assert first.project_finish == second.project_finish
    assert first.leveling_input.forward_activities == second.leveling_input.forward_activities
    assert first.leveling_input.capacities == second.leveling_input.capacities


@pytest.mark.parametrize(
    ("size", "expected_hash"),
    [
        (20, "d23faac45ef0a923c6d0df169749372806356b5e5abcce8be8979d46d13bbaf6"),
        (50, "a43f0cd7a8b254b35c85a64c17926910ad4ca9beec12b7f92dda9c04ea8a0c6d"),
    ],
)
def test_leveling_orchestration_output_matches_the_reference_engine(size, expected_hash):
    result, forward, backward = run_leveling_orchestration(leveling_orchestration_case(size))
    payload = leveling_orchestration_payload(result, forward, backward)
    assert canonical_hash(payload) == expected_hash
    assert backward == ()


def test_leveling_orchestration_fixture_rejects_invalid_arguments():
    with pytest.raises(ValueError):
        leveling_orchestration_case(1)
    with pytest.raises(ValueError):
        leveling_orchestration_case(10, duration_days=0)
