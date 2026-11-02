"""Tests for the code-only sensor analysis."""

import pytest

from copilot.analysis import analyze_machine
from copilot.data_generator import generate_sensor_data

SENSORS, TRUTH = generate_sensor_data()


def test_data_has_expected_size():
    # 8 machines * 30 days * 24 hours
    assert len(SENSORS) == 8 * 30 * 24


def test_healthy_machine_is_normal():
    assert analyze_machine(SENSORS, "M-01", up_to_day=30).severity == "normal"


@pytest.mark.parametrize(
    "machine_id, fault",
    [("M-02", "seal_leak"), ("M-03", "overheating"), ("M-05", "bearing_wear"), ("M-07", "bearing_wear")],
)
def test_failing_machines_are_critical_on_last_day(machine_id, fault):
    finding = analyze_machine(SENSORS, machine_id, up_to_day=30)
    assert finding.severity == "critical"
    assert finding.suspected_fault == fault


def test_single_spike_is_not_an_alarm():
    # M-08 has ONE crazy vibration reading on day 25. Averaging 24 hours ignores it.
    assert analyze_machine(SENSORS, "M-08", up_to_day=25).severity == "normal"


def test_no_peeking_into_the_future():
    # On day 15 nothing has started failing yet, even for machines that fail later.
    assert analyze_machine(SENSORS, "M-05", up_to_day=15).severity == "normal"


def test_day_inside_baseline_is_rejected():
    with pytest.raises(ValueError):
        analyze_machine(SENSORS, "M-01", up_to_day=5)
