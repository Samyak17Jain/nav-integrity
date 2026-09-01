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


def test_apply_monitor_state_adaptive_timing_tolerates_real_world_jitter():
    """Real GPS receivers don't publish on the synthetic simulator's
    exact period. Directly measured on a real public PX4 log
    (healthy_baseline_cuavx7pro, 2026-08-31): inter-arrival gaps aren't
    smoothly spread, they cleanly alternate between two clusters
    (~400ms and ~600ms, roughly 50/50) around a ~570ms nominal - not an
    anomaly, just how that receiver behaves. Under the fixed 8ms
    tolerance this drove false DEGRADED for 99.7%/99.9% of two entirely
    healthy real flights. With >= 20 samples to measure a real median
    jitter from, the adaptive threshold should widen enough to keep this
    alternating-but-regular real-world pattern TRUSTED."""
    n = 31  # odd sample count -> even number of intervals, so the two
             # 0.4s/0.6s clusters split exactly evenly (15/15) and the
             # median naturally lands between them at 0.5, matching how
             # the real log's near-even 404/404 split behaved - an odd
             # interval count would let the median snap onto whichever
             # cluster holds the single middle-ranked value instead.
    times = [0.0]
    for i in range(n - 1):
        interval = 0.4 if i % 2 == 0 else 0.6  # matches the measured real cluster pattern
        times.append(times[-1] + interval)
    estimate_df = pd.DataFrame({
        "t": times,
        "innovation_norm": [0.15] * len(times),  # genuinely healthy NIS, as measured
    })
    gnss_df = pd.DataFrame({"t": times, "valid": [True] * len(times)})

    monitored = apply_monitor_state(estimate_df, gnss_df, enable_timing_check=True)

    # Under the old fixed 8ms tolerance, this alternating pattern would
    # DEGRADED almost every row; adaptively, it's this stream's own
    # normal cadence and should stay TRUSTED.
    assert (monitored["state"] == "TRUSTED").mean() > 0.9


def test_apply_monitor_state_adaptive_timing_still_flags_a_real_gap():
    """The adaptive tolerance must stay anchored to the measured normal
    jitter/rate, not become so loose it misses a genuine anomalous gap
    injected into an otherwise-regular stream."""
    times = [round(i * 0.2, 6) for i in range(30)]  # regular 5Hz, no jitter
    times[20] += 2.0  # one genuine multi-second gap among 30 samples
    for i in range(21, 30):
        times[i] += 2.0
    estimate_df = pd.DataFrame({
        "t": times,
        "innovation_norm": [0.15] * len(times),
    })
    gnss_df = pd.DataFrame({"t": times, "valid": [True] * len(times)})

    monitored = apply_monitor_state(estimate_df, gnss_df, enable_timing_check=True)
    states = monitored["state"].tolist()

    assert states[20] == "DEGRADED"  # the row right after the injected gap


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
    monitored = apply_monitor_state(estimate_df, gnss_df, warmup_period_s=1.2, enable_timing_check=False)
    states = monitored["state"].tolist()

    assert states[0] == "TRUSTED"
    assert states[1] == "TRUSTED"
    assert states[2] == "TRUSTED"
    assert states[3] == "UNTRUSTED"
    assert states[4] == "UNTRUSTED"


def test_apply_monitor_state_m_of_n_consecutive_violations():
    """An isolated moderate NIS excursion (>=15.0) should NOT trigger DEGRADED
    under M=2 consecutive violation gating (eliminating chi-square tail excursions),
    while two consecutive excursions must trigger DEGRADED."""
    # 5Hz GNSS timeline: 0.0 to 3.0s in 0.2s steps (first 2.0s is warmup)
    times = [round(i * 0.2, 6) for i in range(16)]
    gnss_df = pd.DataFrame({"t": times, "valid": [True] * len(times)})

    # Single isolated spike at t=2.2s (index 11, after default 2.0s warmup)
    innovations_single = [1.0] * len(times)
    innovations_single[11] = 16.5
    estimate_df_single = pd.DataFrame({"t": times, "innovation_norm": innovations_single})

    # Single spike: should stay TRUSTED under M=2
    monitored_single = apply_monitor_state(
        estimate_df_single, gnss_df, enable_cusum=False, consecutive_violations_required=2
    )
    assert (monitored_single["state"] == "TRUSTED").all()

    # Two consecutive spikes at t=2.2s (index 11) and t=2.4s (index 12)
    innovations_double = [1.0] * len(times)
    innovations_double[11] = 16.5
    innovations_double[12] = 16.8
    estimate_df_double = pd.DataFrame({"t": times, "innovation_norm": innovations_double})

    monitored_double = apply_monitor_state(
        estimate_df_double, gnss_df, enable_cusum=False, consecutive_violations_required=2
    )
    states_double = monitored_double["state"].tolist()

    # First spike at 2.2s is suppressed (M=1/2)
    assert states_double[11] == "TRUSTED"
    # Second spike at 2.4s triggers DEGRADED (M=2/2)
    assert states_double[12] == "DEGRADED"


def test_apply_monitor_state_severe_spike_immediate_untrusted():
    """A severe spike (>=30.0) should immediately trigger UNTRUSTED without
    waiting for consecutive violations."""
    times = [round(i * 0.2, 6) for i in range(16)]
    gnss_df = pd.DataFrame({"t": times, "valid": [True] * len(times)})

    innovations = [1.0] * len(times)
    innovations[11] = 35.0  # at t=2.2s, after warmup
    estimate_df = pd.DataFrame({"t": times, "innovation_norm": innovations})

    monitored = apply_monitor_state(estimate_df, gnss_df, enable_cusum=False)
    states = monitored["state"].tolist()

    assert states[11] == "UNTRUSTED"

