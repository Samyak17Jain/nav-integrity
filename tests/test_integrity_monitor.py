import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.integrity_monitor import (
    CUSUM_DEGRADED_THRESHOLD,
    CUSUM_UNTRUSTED_THRESHOLD,
    DEGRADED_INNOVATION_THRESHOLD,
    UNTRUSTED_INNOVATION_THRESHOLD,
    apply_monitor_state,
    evaluate_state,
)


def test_evaluate_state_baseline_rules():
    assert evaluate_state(has_gnss=False) == "LOST"
    assert evaluate_state(has_gnss=True, innovation_norm=None) == "TRUSTED"
    assert evaluate_state(has_gnss=True, innovation_norm=5.0) == "TRUSTED"
    assert evaluate_state(has_gnss=True, innovation_norm=DEGRADED_INNOVATION_THRESHOLD) == "DEGRADED"
    assert evaluate_state(has_gnss=True, innovation_norm=UNTRUSTED_INNOVATION_THRESHOLD) == "UNTRUSTED"


def test_evaluate_state_cusum():
    # Below CUSUM threshold
    assert evaluate_state(has_gnss=True, innovation_norm=2.0, cusum_stat=10.0) == "TRUSTED"
    # Reaching degraded CUSUM threshold
    assert evaluate_state(has_gnss=True, innovation_norm=2.0, cusum_stat=CUSUM_DEGRADED_THRESHOLD) == "DEGRADED"
    # Reaching untrusted CUSUM threshold
    assert evaluate_state(has_gnss=True, innovation_norm=2.0, cusum_stat=CUSUM_UNTRUSTED_THRESHOLD) == "UNTRUSTED"


def test_evaluate_state_timing_anomaly():
    assert evaluate_state(has_gnss=True, is_timing_valid=False) == "DEGRADED"
    assert evaluate_state(has_gnss=True, is_timing_valid=True) == "TRUSTED"


def test_evaluate_state_warmup():
    # Warmup suppresses false alarms on high innovations during settling
    assert evaluate_state(has_gnss=True, innovation_norm=50.0, is_warmup=True) == "TRUSTED"
    assert evaluate_state(has_gnss=True, innovation_norm=50.0, is_warmup=False) == "UNTRUSTED"


def test_apply_monitor_state_accumulates_cusum():
    # Sustained slightly elevated innovation (e.g. 7.0 per step, above kappa=4.0)
    # Each step adds 3.0 to CUSUM. After 7 steps (21.0), should be DEGRADED.
    times = [float(i) * 0.2 for i in range(15)]
    estimate_df = pd.DataFrame({
        "t": times,
        "innovation_norm": [7.0] * len(times),
    })
    gnss_df = pd.DataFrame({
        "t": times,
        "valid": [True] * len(times),
    })

    monitored = apply_monitor_state(estimate_df, gnss_df, enable_cusum=True)
    states = monitored["state"].tolist()

    # Starts TRUSTED, transitions to DEGRADED once CUSUM exceeds 20.0
    assert states[0] == "TRUSTED"
    assert "DEGRADED" in states
    assert states[-1] in ("DEGRADED", "UNTRUSTED")


def test_apply_monitor_state_detects_gnss_timing_jitter():
    # Nominal 5Hz is 0.2s interval. Inject a 20ms jitter on sample 3
    times = [0.0, 0.2, 0.4, 0.625, 0.8]
    estimate_df = pd.DataFrame({
        "t": times,
        "innovation_norm": [1.0] * len(times),
    })
    gnss_df = pd.DataFrame({
        "t": times,
        "valid": [True] * len(times),
    })

    monitored = apply_monitor_state(estimate_df, gnss_df, enable_timing_check=True)
    states = monitored["state"].tolist()

    # Jitter at 0.625s should trigger DEGRADED timing state
    assert states[3] == "DEGRADED"


def test_apply_monitor_state_with_warmup():
    times = [0.0, 0.5, 1.0, 1.5, 2.0]
    estimate_df = pd.DataFrame({
        "t": times,
        "innovation_norm": [35.0, 35.0, 35.0, 35.0, 35.0],
    })
    gnss_df = pd.DataFrame({
        "t": times,
        "valid": [True] * len(times),
    })

    # With warmup=1.2s, t=0.0, 0.5, 1.0 are suppressed to TRUSTED
    monitored = apply_monitor_state(estimate_df, gnss_df, warmup_period_s=1.2)
    states = monitored["state"].tolist()

    assert states[0] == "TRUSTED"
    assert states[1] == "TRUSTED"
    assert states[2] == "TRUSTED"
    assert states[3] == "UNTRUSTED"
    assert states[4] == "UNTRUSTED"
