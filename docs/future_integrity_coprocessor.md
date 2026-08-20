# Future Integrity Coprocessor — Evidence-Based Week 3 Concept

## 1. Why this document exists

This document is included because the Week 3 measurements provide evidence
for a possible future onboard integrity-processing boundary.

It is a concept document, not a final hardware design.

## 2. Evidence

### Internal PX4/ULog

The analyzed SITL data contains:

- high-rate IMU data (~250 Hz nominal)
- attitude (~250 Hz nominal)
- local position (~125 Hz nominal)
- vehicle GPS (~31.25 Hz)
- raw GNSS sensor stream (~1.008 Hz)
- estimator innovations
- innovation variances
- innovation test ratios
- estimator status
- GNSS estimator checks
- GNSS estimator-aid source information
- sample/publication timestamp information

### Plain MAVLink observation

QGroundControl's MAVLink Inspector showed:

- `GPS_RAW_INT`
- `ATTITUDE`
- `ATTITUDE_QUATERNION`
- `GLOBAL_POSITION_INT`
- `LOCAL_POSITION_NED`
- `ESTIMATOR_STATUS`
- `ESTIMATOR_SENSOR_FUSION_STATUS`
- `GNSS_INTEGRITY`
- other standard telemetry messages

However, the detailed estimator-aid fields in the ULog were not observed
as individual messages in the supplied plain MAVLink Inspector list.

## 3. Justification

The measured evidence supports an onboard integrity boundary if the final
system requires detailed estimator-level information at runtime that is
not present in the current plain MAVLink telemetry stream.

The candidate boundary is:

PX4/uORB-side data
→ timestamp/stream/integrity observer
→ compact health/status output
→ navigation integrity system

## 4. What the coprocessor should NOT do yet

Do not implement:

- a second EKF
- a replacement GNSS receiver
- a complete navigation computer
- a speculative FPGA datapath
- a final MCU/FPGA selection

Those decisions require additional team requirements.

## 5. Candidate functions

The future coprocessor could provide:

- timestamp capture
- per-stream expected-rate checking
- Δt calculation
- gap detection
- duplicate timestamp detection
- out-of-order detection
- stale-data detection
- GNSS health/status aggregation
- estimator integrity flag aggregation
- fault counters
- compact health output

## 6. Open interface questions

The team must still decide:

- direct uORB bridge vs another onboard interface
- exact input message format
- exact internal field names
- NED/frame conversion location
- whether innovation/test-ratio values are required
- whether the coprocessor consumes raw sensor values or only health metadata
- health output protocol
- threshold configuration

## 7. Conclusion

A future integrity coprocessor is justified as a candidate architecture
because the measured PX4 internal data is richer and faster than the
currently observed GCS MAVLink stream.

The exact hardware implementation remains deliberately open until the
team freezes the interface and requirements.
