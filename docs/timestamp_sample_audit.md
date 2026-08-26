# Timestamp / Timestamp-Sample Audit

The second real log was audited after ULog-to-CSV conversion.

| CSV/topic | `timestamp` | `timestamp_sample` |
|---|---:|---:|
| `run_01_sensor_combined_0.csv` | YES | NO |
| `run_01_vehicle_gps_position_0.csv` | YES | YES |
| `run_01_vehicle_attitude_groundtruth_0.csv` | YES | YES |
| `run_01_vehicle_attitude_setpoint_0.csv` | YES | NO |
| `run_01_vehicle_attitude_0.csv` | YES | YES |

## Decision

- `timestamp` remains the primary v0 timing field.
- `timestamp_sample` is retained where the selected PX4 topic actually provides it.
- No v0 latency threshold is introduced.
- The audit confirms that `timestamp_sample` availability must be checked per topic.

## v0 mapping

```text
sensor_combined.timestamp
        ↓
imu_timestamp_us

vehicle_gps_position.timestamp
        ↓
gnss_timestamp_us

vehicle_gps_position.timestamp_sample
        ↓
gnss_timestamp_sample_us (secondary/future latency signal)
```

`vehicle_attitude` remains a future extension for the timing monitor rather than silently becoming part of the verified v0 implementation.

---

**Integration note (Person D, 2026-08-26):** received from Person H,
sourced from the same `run_01.ulg` CSVs as `docs/second_log_validation.md`
(see that file's correction note - it's not a genuinely second flight).
Unlike the timing-threshold validation, that doesn't undermine this
specific finding: field *presence* is a PX4 topic-schema property tied
to the message definition, not flight-specific behavior, so auditing it
against one log's CSVs is legitimate evidence regardless of which
flight it came from. Closes the "timestamp_sample field availability/
placement per topic" pre-RTL item - confirms `sensor_combined` (IMU)
has no `timestamp_sample` field at all, which the v0 spec's "secondary
where available" language already correctly anticipated.
