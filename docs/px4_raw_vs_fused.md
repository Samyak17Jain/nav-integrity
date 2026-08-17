# PX4 Raw vs Fused Inputs — Week 3

## Purpose

This document defines which PX4 ULog topics are used as measurement inputs
to our navigation estimator and which topics represent PX4's already-fused
navigation estimate or SITL ground truth.

The distinction is important because our estimator must independently consume
sensor measurements. It must not consume PX4's own fused navigation estimate
as an input.

This classification is based on inspection of the real PX4 `gz_x500` SITL
ULog (`07_18_49.ulg`) generated on 2026-08-17 using `pyulog`.

---

## 1. Measurement inputs to our estimator

### IMU — `sensor_combined`

`sensor_combined` is used as the IMU measurement input to our estimator.

Relevant fields observed in the ULog include:

- `timestamp`
- `accelerometer_m_s2[0..2]`
- `gyro_rad[0..2]`
- `accelerometer_integral_dt`
- `gyro_integral_dt`
- `accelerometer_clipping`
- `gyro_clipping`

The measured SITL rate is approximately **244 Hz**.

The accelerometer measurements are specific-force measurements. In the
observed SITL log, the Z-axis acceleration is approximately -9.8 m/s² while
the vehicle is at rest, which confirms that gravity is present in the
measurement rather than already being removed by PX4's navigation estimator.

The gyro measurements are provided in rad/s.

For the current 2D estimator, only the required horizontal components are
mapped into the project's NED convention. The current estimator does not yet
contain attitude/orientation states, so the existing implementation assumes
the relevant acceleration is already expressed in the navigation frame.
This limitation must be addressed when the estimator is upgraded to 3D.

`sensor_combined` is therefore treated as a measurement input to our EKF,
not as PX4's fused position or velocity estimate.

---

### GNSS — `vehicle_gps_position`

`vehicle_gps_position` is used as the GNSS measurement input to our estimator.

Relevant fields observed in the ULog include:

- `timestamp`
- `timestamp_sample`
- `latitude_deg`
- `longitude_deg`
- `altitude_msl_m`
- `altitude_ellipsoid_m`
- `vel_n_m_s`
- `vel_e_m_s`
- `vel_d_m_s`
- `fix_type`
- `satellites_used`
- `hdop`
- `vdop`
- `eph`
- `epv`
- `jamming_indicator`
- `jamming_state`
- `spoofing_state`
- `authentication_state`

The measured SITL rate is approximately **30 Hz**.

The horizontal velocity fields:

- `vel_n_m_s`
- `vel_e_m_s`

are already expressed in the NED frame and therefore map directly to the
estimator's north/east velocity convention.

Latitude and longitude are geographic coordinates and require conversion to
a local north/east coordinate system before they can be used as the
position measurement expected by the current estimator.

The GNSS topic is therefore treated as an external measurement input rather
than PX4's fused navigation solution.

---

## 2. PX4's fused navigation estimate

### `vehicle_local_position`

`vehicle_local_position` represents PX4's fused local-position estimate.

It is **NOT an input to our EKF**.

PX4 combines multiple sensor sources through its onboard estimator to produce
this local navigation solution. Therefore, using it as an input to our EKF
would mix PX4's estimator output into our independent estimator.

Instead, `vehicle_local_position` will be used as one of the outputs against
which our estimator is compared.

The Week 3 comparison is:

```text
Our EKF estimate
       vs
PX4 vehicle_local_position