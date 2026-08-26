# Companion Computer Requirements — Week 4

## 1. Purpose

The companion computer hosts the software-side navigation and integrity
pipeline and receives health information produced by the hardware
timestamp-integrity monitor.

This document defines requirements without selecting a specific processor,
board, MCU, FPGA, or commercial platform.

## 2. Functional Requirements

The companion computer shall:

1. Receive navigation data required by the software integrity pipeline.
2. Receive hardware timestamp-health status.
3. Consume timestamp-health flags, aggregate state, and counters.
4. Continue software-side GNSS/EKF integrity monitoring.
5. Make the final fault-response decision in software.
6. Log integrity events for post-flight analysis and certification evidence.
7. Preserve timestamp information required for timing diagnostics.
8. Not require the hardware monitor to modify sensor data, EKF state, or
   actuator commands.

## 3. Hardware/Software Boundary

### Hardware monitor
- IMU timestamp gap detection
- GNSS timestamp gap detection
- GNSS stale detection
- duplicate timestamp detection
- out-of-order timestamp detection
- fault flags
- aggregate health state
- event counters

### Companion computer
- consume hardware-monitor outputs
- software GNSS/EKF integrity monitoring
- higher-level fault interpretation
- fault-response policy
- logging
- system integration

The hardware monitor reports faults only. It does not directly modify
sensor data, EKF state, or actuator commands.

## 4. Interface Requirements

The companion computer shall receive:
- timestamp-health status
- individual fault flags
- aggregate health state
- fault/event counters

The exact physical bus/protocol remains deferred until the platform is
selected. The primary timing-health path uses PX4/uORB timing information
rather than MAVLink telemetry.

## 5. Timing Requirements

The hardware monitor operates on PX4/uORB timestamps in microseconds.

Current v0 limits:
- IMU gap: 8 ms
- GNSS gap: 64 ms
- GNSS stale: 96 ms

## 6. Processing Requirements

The companion computer shall support the existing software integrity
pipeline, including navigation-state processing, EKF estimation,
GNSS/EKF integrity monitoring, NIS/CUSUM detection, integrity-state
management, and event logging.

## 7. Memory Requirements

Memory shall be sufficient for the navigation stack, EKF state/covariance,
integrity-monitor state, runtime logging, and communication buffers.

The timestamp monitor itself requires O(1) state per monitored stream and
does not require a large historical FIFO.

## 8. Reliability Requirements

The companion computer shall:
- preserve hardware fault information;
- distinguish hardware timing faults from software-estimator faults;
- maintain an auditable event history;
- avoid making hardware detection dependent on the companion computer.

## 9. Deployment Constraints

Selection shall consider deterministic execution, CPU capability, RAM/storage,
communication interfaces, power, physical integration, software support,
logging, reliability, and maintainability.

Exact part number, power budget, board, and production architecture remain
platform-dependent.

## 10. Deferred Decisions

- MCU vs FPGA
- exact processor/platform
- exact development board
- physical bus/protocol
- final RAM/flash sizing
- power budget
- production hardware part numbers
- final physical packaging

## 11. Week 4 Decision

**CONFIRMED:** The companion computer is the software-side integration and
decision-making platform. The hardware block remains a deterministic
timestamp/stream-health monitor. Hardware reports; the companion computer
interprets and responds.

**DEFERRED:** Specific companion-computer hardware and physical interface.

## 12. Status

**COMPLETE — Week 4 companion-computer requirements.**

---

**Integration note (Person D, 2026-08-26):** received from Person H as
part of the Week4 completion bundle. This is the dedicated requirements
document `ROADMAP.md` had been waiting on since Week 2 (prior docs
deferred MCU/FPGA/bus with reasoning but weren't themselves a
requirements doc) - genuine, real progress, checked off accordingly.
