"""Rule-based integrity monitor for Week 2 fault detection.

This is intentionally a simple baseline: it uses GNSS validity and innovation
magnitude as the trigger signals. The goal is to get a real state machine into
place without introducing ML or heavier modeling before the rules are proven.
"""

from __future__ import annotations

import math

import pandas as pd


DEGRADED_INNOVATION_THRESHOLD = 6.0
UNTRUSTED_INNOVATION_THRESHOLD = 20.0
GNSS_TIMEOUT_S = 1.0


def _has_valid_gnss_fix(t_seconds: float, gnss_df: pd.DataFrame) -> bool:
    """Return whether GNSS is still fresh within the valid-fix timeout window.

    The monitor owns the trust-state logic, and the rule here is intentionally
    simple: a valid GNSS fix remains valid until the timeout expires. A single
    exact-tick packet match is not enough to represent long-term liveness.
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


def evaluate_state(has_gnss: bool, innovation_norm: float | None) -> str:
    """Return a trust state from the Week 2 baseline rule set.

    Priority order is important:
    1. No valid GNSS => LOST
    2. Valid GNSS with no innovation value => TRUSTED
    3. Innovation >= 20.0 => UNTRUSTED
    4. Innovation >= 6.0 => DEGRADED
    5. Otherwise => TRUSTED

    This keeps the logic intentionally simple and leaves the estimator math
    itself untouched in src/ekf.py.
    """
    if not has_gnss:
        return "LOST"

    if innovation_norm is None:
        return "TRUSTED"

    if innovation_norm >= UNTRUSTED_INNOVATION_THRESHOLD:
        return "UNTRUSTED"
    if innovation_norm >= DEGRADED_INNOVATION_THRESHOLD:
        return "DEGRADED"
    return "TRUSTED"


def apply_monitor_state(estimate_df: pd.DataFrame, gnss_df: pd.DataFrame) -> pd.DataFrame:
    """Assign a trust state to each estimate row based on GNSS validity and NIS.

    This is the boundary-layer integration point: it consumes EKF outputs from
    the estimate DataFrame and GNSS validity metadata from gnss_df, then applies
    the rule-based monitor without changing the estimator math in src/ekf.py.

    A valid GNSS condition is based on whether the last valid fix is still within
    the configured timeout window, not whether a packet happened to land on the
    exact same timestamp.
    """
    result = estimate_df.copy()
    if "t" not in result.columns or len(result) == 0:
        return result

    states: list[str] = []
    for _, row in result.iterrows():
        t_seconds = float(row["t"])
        has_gnss = _has_valid_gnss_fix(t_seconds, gnss_df)

        innovation = None
        if "innovation_norm" in result.columns:
            value = row.get("innovation_norm")
            if isinstance(value, (int, float)) and not math.isnan(float(value)):
                innovation = float(value)

        states.append(evaluate_state(has_gnss=has_gnss, innovation_norm=innovation))

    result["state"] = states
    return result
