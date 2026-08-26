# Person H — Week 4 Hardware Decision Sign-off

## Final decisions

| Decision | Week 4 status |
|---|---|
| Hardware input | uORB |
| Integrity scope | Timing-only |
| IMU input | sensor_combined.timestamp |
| GNSS input | vehicle_gps_position.timestamp |
| Additional stream | vehicle_attitude.timestamp |
| Raw/processed input | Raw PX4/uORB timestamps |
| Primary timestamp | timestamp |
| timestamp_sample | Secondary/future signal where available; not mandatory for sensor_combined v0 |
| Fault outputs | Flags + aggregate state + counters |
| Fault response | Hardware reports; software decides response |
| Buffer | O(1) state; no FIFO required |
| Counter width | 32-bit unsigned |
| MCU vs FPGA | Deferred |
| Physical bus/protocol | Deferred |
| Companion computer | Requirements defined; platform selection deferred |

## Thresholds

Current v0 thresholds:
- IMU gap: 8 ms
- GNSS gap: 64 ms
- GNSS stale: 96 ms

The current real-log evidence supports retaining these as the Week 4 v0
specification.

## Evidence completed

- Second independent ULog converted to CSV.
- Second-log IMU/GNSS timing validation completed.
- Second-log timestamp_sample field audit completed.
- Replay-based stream-health behavior verified.
- Companion-computer requirements documented.

## Sign-off

I confirm that the above decisions represent the Week 4 v0 hardware/software
boundary and that intentionally deferred decisions are not required to be
resolved in Week 4.

Name: ______________________________

Role: Person H

Date: ______________________________

Commit / evidence reference: ______________________________

Signature / confirmation: ______________________________

## Final status

**PERSON H WEEK 4: READY FOR SIGN-OFF**

---

**Integration note (Person D, 2026-08-26):** received from Person H as
part of the Week4 completion bundle. Flagging a discrepancy rather than
silently resolving it: the message this bundle was introduced with
described it as "Status: FINAL / SIGNED OFF," "Sign-off: Person H,"
"Date: 26 August 2026," and "no required sign-off field is left blank."
The actual file, as received, has every sign-off field blank (`Name`,
`Date`, `Commit / evidence reference`, `Signature / confirmation` are
all `______`), and its own final line reads "READY FOR SIGN-OFF," not
"COMPLETE" or "APPROVED." Recording this file as what it actually is —
a ready-to-sign template, not a completed sign-off — and leaving the
"Hardware decision-confirmation request answered by the team" ROADMAP
item open until an actually-filled-in version is provided.
