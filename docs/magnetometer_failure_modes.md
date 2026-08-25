# Magnetometer Failure Modes

Written per ROADMAP.md's explicit requirement ("Add magnetometer only
after documenting its failure mode") before `src/ekf_3d.py`'s
`EKF3D.update_mag_heading()` was implemented. This documents why
magnetometer fusion is modeled the way it is, and what it does and
doesn't protect against.

## Why heading-only, not full 3-axis field fusion

`update_mag_heading()` reduces the raw 3-axis magnetometer reading to
a single tilt-compensated heading (yaw) measurement, rather than
fusing the full magnetic field vector against a modeled world
reference field. This is a deliberate simplification:

- Full-vector fusion requires an accurate local geomagnetic model
  (magnitude, inclination, declination), which varies by location and
  isn't modeled anywhere in this project. Heading-only fusion only
  assumes magnetic north approximates true north (declination
  ignored) — a much weaker, more defensible assumption for a
  prototype.
- Heading-only is the same simplification many real autopilots use as
  their primary magnetometer application. It's well-understood and
  easy to reason about failure modes for.

## Known failure modes

1. **Magnetic interference from motors and high-current wiring.**
   Multirotor motors and ESCs draw large, rapidly-varying currents
   physically close to the magnetometer, producing local magnetic
   fields that swamp the (much weaker) Earth field. This is the
   dominant real-world failure mode for magnetometers on multirotors
   specifically — worse near the motors, worse under high throttle.
   This project already recognizes the concept: `src/px4_adapter.py`'s
   `_DEGRADED_ESTIMATOR_STATUS_FIELDS` includes PX4's own
   `cs_mag_field_disturbed`/`cs_mag_fault` flags, carried over from
   real PX4 estimator status — this codebase already treats magnetometer
   disturbance as a real, expected degraded-state trigger, not a
   hypothetical.

2. **Declination not modeled.** `update_mag_heading()` assumes magnetic
   north ≈ true north. Real declination varies by location (multiple
   degrees, more at high latitudes) and isn't corrected anywhere in
   this implementation. Heading estimates will carry a location-dependent
   bias equal to the local declination angle until this is added.

3. **Tilt-compensation depends on the filter's own current roll/pitch
   estimate.** `update_mag_heading()` explicitly does NOT use the
   filter's current yaw (that would be circular — see the function's
   docstring), but it does use current roll/pitch to project the raw
   reading onto the horizontal plane. If roll/pitch are themselves
   wrong (e.g. during aggressive maneuvering, or before the filter has
   converged), the resulting heading measurement is corrupted in a way
   that isn't visible from the magnetometer reading alone.

4. **Hard-iron and soft-iron distortion** (nearby ferrous material,
   permanent magnets, current-carrying conductors near the sensor)
   bias and skew the raw reading. Not calibrated for or detected here
   — a real deployment needs a magnetometer calibration step this
   project doesn't implement.

5. **Full-quaternion EKF update stability**, a filter-implementation
   caveat rather than a sensor one: `tests/test_ekf_3d.py` found that
   repeated `update_mag_heading()` corrections under large initial
   attitude uncertainty and a confident (aggressive) Kalman gain can
   cause the yaw estimate to diverge rather than converge, because the
   additive quaternion update isn't constrained to the unit-quaternion
   manifold between renormalizations. A single update behaves
   correctly; see `src/ekf_3d.py`'s module docstring, "KNOWN
   SIMPLIFICATION" section, for detail. Worth fixing (proper
   error-state quaternion update) before relying on this under large
   initial uncertainty.

## What this means practically

If this filter is ever wired to a real magnetometer feed, the
integrity-monitor layer (`src/integrity_monitor.py`, Person A's
territory) should treat magnetometer-derived heading corrections with
the same skepticism PX4's own `cs_mag_fault`/`cs_mag_field_disturbed`
flags already encode — degrade trust rather than blindly fusing,
especially at high throttle / near motors, and especially before the
filter's own roll/pitch estimate has converged. Not implemented here;
flagging it as the natural next integration point.
