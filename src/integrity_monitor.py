"""Rule-based and statistical integrity monitor for fault detection.

This module provides the navigation integrity observer's trust-state logic:
- Real-time state machine: TRUSTED, DEGRADED, UNTRUSTED, LOST
- Deterministic gating on normalized innovation squared (NIS)
- CUSUM (cumulative sum) residual tracking for subtle/persistent timing errors
- Stream-health inter-arrival timing jitter and latency checks
- Filter convergence warmup transient suppression
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

# Instantaneous innovation thresholds
DEGRADED_INNOVATION_THRESHOLD = 15.0
UNTRUSTED_INNOVATION_THRESHOLD = 30.0

# Timeout and timing health thresholds
GNSS_TIMEOUT_S = 1.0
TIMING_JITTER_THRESHOLD_S = 0.008  # > 8ms jitter against nominal dt (e.g. 5Hz/200ms)
TIMING_DELAY_THRESHOLD_S = 0.35    # > 350ms packet inter-arrival latency

# TIMING_JITTER_THRESHOLD_S/TIMING_DELAY_THRESHOLD_S above assume the
# synthetic simulator's exact, jitter-free GNSS period (5Hz/200ms,
# ~0 natural jitter). Confirmed 2026-08-31 (Person D + A) against 2 real
# public PX4 logs that real GPS receivers don't behave that way: median
# packet jitter measured at 120-150ms (vs. the 8ms fixed threshold) on a
# receiver publishing at ~1.8Hz / 550-570ms nominal interval (vs. the
# 350ms fixed delay threshold, itself assuming 5-10Hz per
# docs/operating_envelope.md). 99.75%/99.92% of real packets failed the
# fixed thresholds, driving the monitor to DEGRADED for 99.7%/99.9% of
# two entire real flights despite genuinely healthy NIS at those same
# GNSS updates (mean 0.13-0.16, well under the ~2.0 expected for a
# healthy NIS) - a timing-check false alarm, not a real position-quality
# problem. _resolve_timing_thresholds adapts both thresholds to the
# stream's own measured behavior once there's enough data to trust the
# measurement (same reasoning as
# src/px4_conversion.py's _resolve_attitude_match_tolerance_ns - a
# small test fixture's one deliberate jitter/gap isn't a cadence
# measurement, see _MIN_GNSS_SAMPLES_FOR_ADAPTIVE_TIMING).
_MIN_GNSS_SAMPLES_FOR_ADAPTIVE_TIMING = 20
_ADAPTIVE_JITTER_MARGIN = 1.5  # margin above measured median jitter
_ADAPTIVE_DELAY_MARGIN = 1.5   # margin above measured nominal inter-arrival gap

# CUSUM parameters for sub-threshold anomaly accumulation
CUSUM_KAPPA = 4.0                  # allowance parameter (E[NIS] ~ 2.0 on healthy)
CUSUM_DEGRADED_THRESHOLD = 20.0    # cumulative threshold for degraded state
CUSUM_UNTRUSTED_THRESHOLD = 40.0   # cumulative threshold for untrusted state
DEFAULT_WARMUP_PERIOD_S = 0.0      # raw baseline default (0.0s)
DEFAULT_CONSECUTIVE_NIS_VIOLATIONS = 1  # raw baseline default (1 update)

# Recommended operational parameters for benchmark and flight replay (Person N, docs/seed_61_analysis.md)
RECOMMENDED_WARMUP_PERIOD_S = 2.0  # 2.0s startup filter convergence transient suppression
RECOMMENDED_CONSECUTIVE_NIS_VIOLATIONS = 2  # M-of-N consecutive updates for moderate NIS threshold


def _has_valid_gnss_fix(t_seconds: float, gnss_df: pd.DataFrame) -> bool:
    """Return whether GNSS is still fresh within the valid-fix timeout window.

    The monitor owns the trust-state logic: a valid GNSS fix remains valid until
    the timeout expires. A single exact-tick packet match is not required.
    """
    if gnss_df.empty:
        return False

    gnss_times = pd.to_numeric(gnss_df["t"], errors="coerce")
    valid_mask = gnss_df.get("valid", pd.Series([True] * len(gnss_df)))
    valid_times = gnss_times[valid_mask.fillna(True).astype(bool)]

    if valid_times.empty:
        return False

    last_valid_time = valid_times[valid_times <= t_seconds].max()
    if pd.isna(last_valid_time):
        return False

    return (t_seconds - float(last_valid_time)) <= GNSS_TIMEOUT_S


def _resolve_timing_thresholds(pos_diffs: np.ndarray, nominal_dt: float) -> tuple[float, float]:
    """Derive (jitter_threshold_s, delay_threshold_s) from the GNSS
    stream's own measured inter-arrival gaps, falling back to the fixed
    TIMING_JITTER_THRESHOLD_S/TIMING_DELAY_THRESHOLD_S defaults when
    there are too few samples to trust a measured median (a handful of
    test-fixture samples with one deliberate gap isn't a cadence
    measurement) - see _MIN_GNSS_SAMPLES_FOR_ADAPTIVE_TIMING and the
    module-level comment above the constants for why this exists.
    """
    if len(pos_diffs) < _MIN_GNSS_SAMPLES_FOR_ADAPTIVE_TIMING:
        return TIMING_JITTER_THRESHOLD_S, TIMING_DELAY_THRESHOLD_S

    median_jitter = float(np.median(np.abs(pos_diffs - nominal_dt)))
    jitter_threshold = max(TIMING_JITTER_THRESHOLD_S, median_jitter * _ADAPTIVE_JITTER_MARGIN)
    delay_threshold = max(TIMING_DELAY_THRESHOLD_S, nominal_dt * _ADAPTIVE_DELAY_MARGIN)
    return jitter_threshold, delay_threshold


def evaluate_state(
    has_gnss: bool,
    innovation_norm: float | None = None,
    cusum_stat: float | None = None,
    is_timing_valid: bool = True,
    is_warmup: bool = False,
    consecutive_violations: int = 1,
    min_consecutive_violations: int = 1,
) -> str:
    """Return a trust state from the frozen Week 4 rule & statistical monitor.

    Priority order:
    1. No valid GNSS => LOST
    2. Timing stream fault (inter-arrival jitter, latency, out-of-order) => DEGRADED
    3. Filter warmup active => TRUSTED
    4. Severe instantaneous innovation (>=30) or high CUSUM (>=40) => UNTRUSTED
    5. Moderate innovation spike (>=15) with M-of-N consecutive violations => DEGRADED
    6. Moderate CUSUM accumulation (>=20) => DEGRADED
    7. Otherwise => TRUSTED
    """
    if not has_gnss:
        return "LOST"

    # Timing stream fault (inter-arrival jitter, latency, out-of-order)
    if not is_timing_valid:
        return "DEGRADED"

    if is_warmup:
        return "TRUSTED"

    # Severe innovation spike (catastrophic / step fault)
    if innovation_norm is not None and innovation_norm >= UNTRUSTED_INNOVATION_THRESHOLD:
        return "UNTRUSTED"

    # Severe CUSUM accumulation
    if cusum_stat is not None and cusum_stat >= CUSUM_UNTRUSTED_THRESHOLD:
        return "UNTRUSTED"

    # Moderate innovation spike (gated by M-of-N consecutive violations)
    if innovation_norm is not None and innovation_norm >= DEGRADED_INNOVATION_THRESHOLD:
        if consecutive_violations >= min_consecutive_violations:
            return "DEGRADED"

    # Moderate CUSUM accumulation
    if cusum_stat is not None and cusum_stat >= CUSUM_DEGRADED_THRESHOLD:
        return "DEGRADED"

    return "TRUSTED"


def apply_monitor_state(
    estimate_df: pd.DataFrame,
    gnss_df: pd.DataFrame,
    warmup_period_s: float = DEFAULT_WARMUP_PERIOD_S,
    enable_timing_check: bool = True,
    enable_cusum: bool = True,
    consecutive_violations_required: int = DEFAULT_CONSECUTIVE_NIS_VIOLATIONS,
) -> pd.DataFrame:
    """Assign a trust state to each estimate row based on GNSS validity, NIS, and timing.

    This is the boundary-layer integration point: it consumes EKF outputs from
    the estimate DataFrame and GNSS validity/timing metadata from gnss_df, then
    applies the frozen rule-based & CUSUM monitor without altering the estimator math.
    """
    result = estimate_df.copy()
    if "t" not in result.columns or len(result) == 0:
        return result

    t0 = float(result["t"].iloc[0])

    # Precompute GNSS packet inter-arrival timing health
    gnss_timing_health: dict[float, bool] = {}
    if not gnss_df.empty and "t" in gnss_df.columns:
        gnss_times = pd.to_numeric(gnss_df["t"], errors="coerce").dropna().values
        if len(gnss_times) > 1:
            dt_series = np.diff(gnss_times)
            pos_diffs = dt_series[dt_series > 0]
            nominal_dt = float(np.median(pos_diffs)) if len(pos_diffs) > 0 else 0.2
            jitter_threshold_s, delay_threshold_s = _resolve_timing_thresholds(pos_diffs, nominal_dt)

            for i, t_val in enumerate(gnss_times):
                if i == 0:
                    gnss_timing_health[float(t_val)] = True
                else:
                    dt = float(t_val - gnss_times[i - 1])
                    is_ok = (
                        (dt > 0)
                        and (abs(dt - nominal_dt) <= jitter_threshold_s)
                        and (dt <= delay_threshold_s)
                    )
                    gnss_timing_health[float(t_val)] = is_ok
        elif len(gnss_times) == 1:
            gnss_timing_health[float(gnss_times[0])] = True

    # Precompute valid GNSS timestamps
    gnss_times_valid = np.array([])
    if not gnss_df.empty and "t" in gnss_df.columns:
        g_times = pd.to_numeric(gnss_df["t"], errors="coerce")
        valid_mask = gnss_df.get("valid", pd.Series([True] * len(gnss_df))).fillna(True).astype(bool)
        gnss_times_valid = g_times[valid_mask].dropna().values

    states: list[str] = []
    cusum_s = 0.0
    consecutive_nis_violations = 0

    for _, row in result.iterrows():
        t_seconds = float(row["t"])
        is_warmup = (t_seconds - t0) < warmup_period_s

        # Check GNSS fix freshness
        if len(gnss_times_valid) == 0:
            has_gnss = False
        else:
            valid_le = gnss_times_valid[gnss_times_valid <= t_seconds]
            if len(valid_le) == 0:
                has_gnss = False
            else:
                has_gnss = (t_seconds - float(valid_le.max())) <= GNSS_TIMEOUT_S

        # Check timing health of most recent GNSS fix
        is_timing_valid = True
        if enable_timing_check and len(gnss_timing_health) > 0:
            recent_gnss_times = [gt for gt in gnss_timing_health.keys() if gt <= t_seconds]
            if recent_gnss_times:
                last_gt = max(recent_gnss_times)
                if (t_seconds - last_gt) <= GNSS_TIMEOUT_S:
                    is_timing_valid = gnss_timing_health[last_gt]

        # Check innovation & update CUSUM accumulator and M-of-N consecutive violations
        innovation = None
        if "innovation_norm" in result.columns:
            val = row.get("innovation_norm")
            if isinstance(val, (int, float)) and not (isinstance(val, float) and math.isnan(val)):
                innovation = float(val)
                if enable_cusum:
                    cusum_s = max(0.0, cusum_s + (innovation - CUSUM_KAPPA))

                if not is_warmup:
                    if innovation >= DEGRADED_INNOVATION_THRESHOLD:
                        consecutive_nis_violations += 1
                    else:
                        consecutive_nis_violations = 0
            else:
                if enable_cusum:
                    cusum_s = max(0.0, cusum_s * 0.995)

        st = evaluate_state(
            has_gnss=has_gnss,
            innovation_norm=innovation,
            cusum_stat=cusum_s if enable_cusum else None,
            is_timing_valid=is_timing_valid,
            is_warmup=is_warmup,
            consecutive_violations=consecutive_nis_violations,
            min_consecutive_violations=consecutive_violations_required,
        )
        states.append(st)

    result["state"] = states
    return result

