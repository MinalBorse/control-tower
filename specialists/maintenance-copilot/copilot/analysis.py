"""
analysis.py
===========
The "maths" part of the copilot. 100% Python code, NO AI.

Golden rule of this project:
    Numbers are calculated by CODE. The LLM only EXPLAINS them.
Why? LLMs can make up numbers (hallucinate). Code cannot.

How we decide if a machine is unhealthy (simple statistics):
1. "Baseline" = the first 7 days, when every machine was healthy.
2. "Recent"   = the last 24 hours.
3. z-score    = (recent average - baseline average) / baseline spread
   - z around 0  -> normal
   - z >= 3      -> warning
   - z >= 6      -> critical
4. Trend      = how fast the value moved per day in the last 72 hours.

Because we AVERAGE 24 hours, a single crazy spike (like on machine M-08)
does not trigger an alarm. That is on purpose.
"""

import numpy as np
import pandas as pd

from copilot import config
from copilot.schemas import SensorFinding, SensorReading

SENSORS = ["temperature_c", "vibration_mm_s", "pressure_bar", "current_a"]

# Which error code from the manuals matches which symptom.
# These codes appear in the manuals (data/manuals/*.md), so the keyword search
# can find the right manual section by exact code (Sprint 2, BM25 search).
ERROR_CODES = {
    ("vibration_mm_s", "up"): "E-2101",
    ("temperature_c", "up"): "E-3105",
    ("pressure_bar", "down"): "E-4012",
    ("current_a", "up"): "E-5003",
}


def _severity_from_z(abs_z: float) -> str:
    """Turn a z-score into a severity label using our fixed thresholds."""
    if abs_z >= config.CRITICAL_Z:
        return "critical"
    if abs_z >= config.WARNING_Z:
        return "warning"
    return "normal"


def _guess_fault(readings: list[SensorReading]) -> str:
    """
    A simple RULE-BASED first guess of the fault (no AI).
    The LLM can later agree or disagree, using the manual.
    """
    z = {r.sensor: r.z_score for r in readings}

    # Only look at sensors that are clearly unusual.
    if z["vibration_mm_s"] >= config.WARNING_Z:
        return "bearing_wear"          # shaking -> bearing (checked first on purpose)
    if z["pressure_bar"] <= -config.WARNING_Z:
        return "seal_leak"             # pressure falling -> leak
    if z["temperature_c"] >= config.WARNING_Z:
        return "overheating"
    if z["current_a"] >= config.WARNING_Z:
        return "electrical"
    return "none"


def analyze_machine(sensors: pd.DataFrame, machine_id: str, up_to_day: int) -> SensorFinding:
    """
    Analyse one machine using ONLY data up to (and including) `up_to_day`.

    Using `up_to_day` lets us "replay" history: we can pretend it is day 22
    and see what the copilot would have known on that day. This is how the
    evaluation measures how EARLY we warn before a failure.
    """
    if up_to_day <= config.BASELINE_DAYS:
        raise ValueError(f"up_to_day must be after the {config.BASELINE_DAYS} baseline days")

    machine = sensors[sensors["machine_id"] == machine_id]
    if machine.empty:
        raise ValueError(f"Unknown machine id: {machine_id}")

    # Only the past: no peeking into the future!
    machine = machine[machine["day"] <= up_to_day].sort_values("hour")

    baseline = machine[machine["day"] <= config.BASELINE_DAYS]
    recent = machine.tail(config.RECENT_HOURS)
    trend_window = machine.tail(config.TREND_HOURS)

    readings: list[SensorReading] = []
    for sensor in SENSORS:
        base_mean = float(baseline[sensor].mean())
        base_std = float(baseline[sensor].std()) or 1e-6   # avoid dividing by zero
        recent_mean = float(recent[sensor].mean())
        z_score = (recent_mean - base_mean) / base_std

        # Trend = slope of a straight line through the last 72 hours.
        # np.polyfit(x, y, 1) returns [slope, intercept]. Slope is "per hour".
        hours = trend_window["hour"].to_numpy()
        values = trend_window[sensor].to_numpy()
        slope_per_hour = float(np.polyfit(hours, values, 1)[0])

        readings.append(
            SensorReading(
                sensor=sensor,
                baseline_mean=round(base_mean, 3),
                baseline_std=round(base_std, 3),
                recent_mean=round(recent_mean, 3),
                z_score=round(z_score, 2),
                trend_per_day=round(slope_per_hour * 24, 3),
            )
        )

    # The most unusual sensor decides the severity.
    main = max(readings, key=lambda r: abs(r.z_score))
    severity = _severity_from_z(abs(main.z_score))
    direction = "up" if main.z_score > 0 else "down"
    error_code = ERROR_CODES.get((main.sensor, direction), "none") if severity != "normal" else "none"

    # Evidence sentences: every number here comes from the calculation above.
    evidence = []
    for r in sorted(readings, key=lambda r: abs(r.z_score), reverse=True):
        if abs(r.z_score) >= config.WARNING_Z:
            evidence.append(
                f"{r.sensor}: last 24 h average {r.recent_mean} vs normal {r.baseline_mean} "
                f"(z = {r.z_score:+.1f}), changing {r.trend_per_day:+.3f} per day"
            )
    if not evidence:
        evidence.append("All sensors are within their normal range.")

    return SensorFinding(
        machine_id=machine_id,
        machine_type=str(machine["machine_type"].iloc[0]),
        day=up_to_day,
        severity=severity,
        main_sensor=main.sensor,
        max_abs_z=round(abs(main.z_score), 2),
        suspected_fault=_guess_fault(readings) if severity != "normal" else "none",
        error_code=error_code,
        readings=readings,
        evidence=evidence,
    )


def list_machines(sensors: pd.DataFrame) -> list[str]:
    """All machine ids, sorted (M-01, M-02, ...)."""
    return sorted(sensors["machine_id"].unique().tolist())
