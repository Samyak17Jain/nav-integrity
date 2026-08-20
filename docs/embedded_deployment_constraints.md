# Embedded Deployment Constraints — Person H Week 3

## 1. Purpose

Define the initial constraints for a future timestamp/stream-integrity
monitor without prematurely selecting an MCU, FPGA, PCB, or bus.

## 2. Candidate function

The candidate hardware block is a:

**Timestamp + Stream Health Monitor**

Primary responsibilities:

- maintain per-stream timing expectations
- capture timestamps
- calculate inter-arrival Δt
- detect large gaps
- detect duplicate/non-increasing timestamps
- detect out-of-order data where observable
- detect stale GNSS
- maintain fault/anomaly counters
- expose compact health flags/status

## 3. Measured timing requirements

The current SITL log establishes different stream cadences:

| Stream | Nominal/observed interval |
|---|---:|
| IMU | 4 ms |
| Attitude | 4 ms |
| EKF timestamps | 4 ms |
| Local position | 8 ms |
| Estimator publication | 8 ms observed |
| Vehicle GPS | 32 ms |
| Raw GNSS sensor stream | ~1 s |

Therefore:

**The monitor requires per-stream configuration.**

A single timing threshold cannot be applied to all streams.

## 4. Timestamp resolution

Microsecond timestamps are present in PX4 ULog data.

A future monitor should therefore preserve timestamp information at
microsecond-scale resolution, or document an equivalent resolution that
is sufficient for the selected timing thresholds.

This is a requirement for timing observability, not a final clock/MCU
selection.

## 5. Timestamp semantics

Where a source provides both:

- `timestamp`
- `timestamp_sample`

the implementation must preserve their distinction.

The monitor must not silently replace sample time with publication time.

## 6. GNSS health

The measured GNSS stream provides useful health information:

- fix type
- satellite count
- HDOP/VDOP
- EPH/EPV
- jamming state
- spoofing state
- velocity validity

The future monitor should consume only the GNSS health indicators that
the team decides are necessary. It should not reimplement the GNSS
receiver.

## 7. Estimator integrity

The PX4 logs expose:

- innovations
- innovation variances
- innovation test ratios
- estimator status
- GNSS estimator checks
- GNSS estimator aid-source information

The hardware should not duplicate the EKF unless explicitly required.

A more appropriate boundary is likely:

PX4 estimator → integrity indicators → hardware stream-health logic.

## 8. Event counters

Candidate counters:

- timestamp gap counter
- duplicate timestamp counter
- out-of-order counter
- stale-stream counter
- GNSS invalid counter
- GNSS spoof/jamming indication counter
- estimator fault/status counter

Exact counter widths and thresholds are TBD.

## 9. Interface constraints

Before hardware implementation, the team must decide:

- input transport
- whether data arrives directly from PX4/uORB-side software
- whether a companion MCU is involved
- timestamp source
- internal frame convention
- unit convention
- fault/health output format
- reset behavior
- overflow behavior

## 10. Resource sizing

Do not claim a final CPU/FPGA requirement from this Week 3 log alone.

The measured highest nominal stream rate is approximately 250 Hz, but
the final resource budget must include:

- number of streams monitored
- timestamp processing
- health logic
- buffering
- interface overhead
- worst-case burst behavior
- future firmware/vehicle configurations

## 11. Integration constraint

The team currently has a fixed-Δt estimator path.

Person H should not independently change the estimator contract.

If measured timestamps demonstrate variable Δt, the team should decide
whether the future interface carries:

1. timestamp only,
2. measured Δt,
3. both timestamp and Δt.

That decision belongs in the shared integration contract.

## 12. Hardware boundary recommendation

For Week 3, keep the hardware block at the level of:

**timestamp + stream health + compact integrity/status outputs**

rather than attempting to implement a second navigation estimator.
