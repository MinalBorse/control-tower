"""
data_generator.py
=================
Creates FAKE but realistic sensor data for a small factory.

Why fake data?
- Real factory data is secret, and public datasets do not match our manuals.
- When WE create the data, we know the TRUE answer (which machine fails, when, why).
  That "answer key" (ground truth) lets us MEASURE how good our copilot is.
  (Same idea as the planted hallucinations in the Sprint 2 RAGAs lab.)

What we create:
- 8 machines, 30 days, one reading per hour  ->  8 * 30 * 24 = 5,760 rows
- 4 sensors per reading: temperature, vibration, pressure, current
- 4 machines slowly break down in the last days (planted failures)
- 1 machine has a single random spike (to test that we do NOT raise false alarms)

Run it directly:   python -m copilot.data_generator
"""

import numpy as np
import pandas as pd

from copilot import config

# ---------------------------------------------------------------------------
# 1. Normal behaviour per machine TYPE
#    (mean, standard deviation) for each sensor
# ---------------------------------------------------------------------------
NORMAL_BEHAVIOUR = {
    "pump": {
        "temperature_c": (55.0, 1.5),
        "vibration_mm_s": (2.5, 0.3),
        "pressure_bar": (6.0, 0.15),
        "current_a": (18.0, 0.6),
    },
    "compressor": {
        "temperature_c": (75.0, 2.0),
        "vibration_mm_s": (3.5, 0.35),
        "pressure_bar": (8.0, 0.2),
        "current_a": (32.0, 1.0),
    },
    "cnc_spindle": {
        "temperature_c": (45.0, 1.2),
        "vibration_mm_s": (1.8, 0.2),
        "pressure_bar": (5.0, 0.1),   # coolant pressure
        "current_a": (12.0, 0.5),
    },
}

# ---------------------------------------------------------------------------
# 2. How each failure mode changes the sensors AT THE MOMENT OF FAILURE.
#    Before that, the change grows slowly (see `_degradation_factor`).
# ---------------------------------------------------------------------------
FAILURE_EFFECTS = {
    # A worn bearing makes the machine shake more and get a bit warmer.
    "bearing_wear": {"vibration_mm_s": +3.0, "temperature_c": +4.0},
    # Overheating: temperature climbs, the motor pulls more current.
    "overheating": {"temperature_c": +18.0, "current_a": +3.0},
    # A leaking seal: pressure drops, the pump works harder.
    "seal_leak": {"pressure_bar": -1.2, "current_a": +1.0},
}

# ---------------------------------------------------------------------------
# 3. Our factory: which machine is what, and what (if anything) goes wrong.
#    degradation_start_day = the day the problem STARTS (invisible at first)
#    The failure itself happens at the end of day 30.
# ---------------------------------------------------------------------------
FLEET = [
    {"machine_id": "M-01", "machine_type": "pump",        "failure_mode": None,           "degradation_start_day": None},
    {"machine_id": "M-02", "machine_type": "pump",        "failure_mode": "seal_leak",    "degradation_start_day": 21},
    {"machine_id": "M-03", "machine_type": "compressor",  "failure_mode": "overheating",  "degradation_start_day": 23},
    {"machine_id": "M-04", "machine_type": "compressor",  "failure_mode": None,           "degradation_start_day": None},
    {"machine_id": "M-05", "machine_type": "cnc_spindle", "failure_mode": "bearing_wear", "degradation_start_day": 20},
    {"machine_id": "M-06", "machine_type": "cnc_spindle", "failure_mode": None,           "degradation_start_day": None},
    {"machine_id": "M-07", "machine_type": "pump",        "failure_mode": "bearing_wear", "degradation_start_day": 22},
    {"machine_id": "M-08", "machine_type": "compressor",  "failure_mode": None,           "degradation_start_day": None},
]

TOTAL_DAYS = 30
HOURS = TOTAL_DAYS * 24
FAILURE_DAY = 30            # every failing machine breaks at the end of day 30
SPIKE_MACHINE = "M-08"      # this healthy machine gets one random spike


def _degradation_factor(hour: int, start_day: int) -> float:
    """
    Return a number between 0 and 1 that says "how broken" the machine is.

    - 0.0 before the problem starts
    - grows slowly at first, then faster (squared curve), like real wear
    - 1.0 at the moment of failure
    """
    start_hour = (start_day - 1) * 24
    end_hour = HOURS - 1
    if hour < start_hour:
        return 0.0
    progress = (hour - start_hour) / (end_hour - start_hour)  # 0 -> 1
    return progress ** 2  # squared = slow start, fast end


def generate_sensor_data(seed: int = 42) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Build the sensor table and the ground-truth table.

    Returns:
        sensors:       one row per machine per hour
        ground_truth:  one row per machine with the true failure (or None)
    """
    # A fixed seed means we get the SAME data every time (reproducible tests).
    rng = np.random.default_rng(seed)

    rows = []
    for machine in FLEET:
        normal = NORMAL_BEHAVIOUR[machine["machine_type"]]

        for hour in range(HOURS):
            day = hour // 24 + 1                 # day 1 ... day 30
            hour_of_day = hour % 24

            row = {
                "machine_id": machine["machine_id"],
                "machine_type": machine["machine_type"],
                "hour": hour,
                "day": day,
            }

            for sensor, (mean, std) in normal.items():
                # Normal value = mean + random noise
                value = mean + rng.normal(0, std)

                # Temperature follows the factory day/night rhythm a little bit.
                if sensor == "temperature_c":
                    value += 0.8 * np.sin(2 * np.pi * hour_of_day / 24)

                # Add the planted failure (if this machine has one).
                if machine["failure_mode"]:
                    effect = FAILURE_EFFECTS[machine["failure_mode"]].get(sensor, 0.0)
                    factor = _degradation_factor(hour, machine["degradation_start_day"])
                    value += effect * factor

                row[sensor] = round(float(value), 3)

            rows.append(row)

    sensors = pd.DataFrame(rows)

    # One single spike on a healthy machine (day 25, one hour only).
    # A good detector should NOT call this a failure, because it is just one hour.
    spike_mask = (sensors["machine_id"] == SPIKE_MACHINE) & (sensors["hour"] == 24 * 24 + 10)
    sensors.loc[spike_mask, "vibration_mm_s"] += 6.0

    # The answer key.
    ground_truth = pd.DataFrame(
        [
            {
                "machine_id": m["machine_id"],
                "machine_type": m["machine_type"],
                "failure_mode": m["failure_mode"] or "none",
                "degradation_start_day": m["degradation_start_day"],
                "failure_day": FAILURE_DAY if m["failure_mode"] else None,
            }
            for m in FLEET
        ]
    )
    return sensors, ground_truth


def ensure_data_exists() -> None:
    """Create the CSV files once. If they already exist, do nothing."""
    if config.SENSOR_CSV.exists() and config.GROUND_TRUTH_CSV.exists():
        return
    sensors, ground_truth = generate_sensor_data()
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    sensors.to_csv(config.SENSOR_CSV, index=False)
    ground_truth.to_csv(config.GROUND_TRUTH_CSV, index=False)


def load_sensor_data() -> pd.DataFrame:
    """Load the sensor CSV (creating it first if needed)."""
    ensure_data_exists()
    return pd.read_csv(config.SENSOR_CSV)


def load_ground_truth() -> pd.DataFrame:
    """Load the ground-truth CSV (creating it first if needed)."""
    ensure_data_exists()
    return pd.read_csv(config.GROUND_TRUTH_CSV)


# This block only runs when you start the file directly (not when importing it).
if __name__ == "__main__":
    sensors_df, truth_df = generate_sensor_data()
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    sensors_df.to_csv(config.SENSOR_CSV, index=False)
    truth_df.to_csv(config.GROUND_TRUTH_CSV, index=False)
    print(f"Saved {len(sensors_df)} sensor rows to {config.SENSOR_CSV}")
    print(truth_df)
