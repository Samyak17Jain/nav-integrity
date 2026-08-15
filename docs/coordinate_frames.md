# Coordinate Frames — 2D Version

## 1. Scope

This project currently models horizontal two-dimensional motion only.

The active dimensions are:

```text
North
East
```

The following dimensions are out of scope for the current version:

- Vertical position.
- Vertical velocity.
- Altitude.
- Roll.
- Pitch.
- Vertical acceleration.
- Roll rate.
- Pitch rate.

The full PX4 three-dimensional conventions are retained for reference,
but the current observer uses only their horizontal components.

## 2. 2D navigation frame

The 2D navigation frame is the horizontal projection of the PX4 local
NED frame.

```text
+X: North
+Y: East
```

Units:

```text
position: metres
velocity: metres per second
acceleration: metres per second squared
```

The local origin shall be defined explicitly.

Proposed origin:

```text
north = 0 m
east = 0 m
```

The origin may correspond to the vehicle position when the observer
starts or to the PX4 local-estimator origin. The selected choice must
not change silently during one run.

## 3. Full PX4 reference frame

For reference, PX4 uses the local NED convention:

```text
+X: North
+Y: East
+Z: Down
```

Only the North and East axes are active in the current 2D version.

The Down axis is documented for compatibility but is not processed.

## 4. Vehicle body frame

The vehicle body frame is:

```text
+x: Forward
+y: Right
+z: Down
```

For the current 2D model, only the horizontal body axes are used:

```text
+x: Forward
+y: Right
```

The body frame rotates when the vehicle changes heading.

## 5. Vehicle heading

The vehicle heading, or yaw, describes the direction in which the
vehicle's forward body axis points relative to the navigation frame.

Proposed heading convention:

```text
yaw = 0: vehicle points North
positive yaw: rotation from North toward East
```

Yaw is measured in radians.

The valid wrapped range is:

```text
-pi <= yaw < pi
```

The yaw rate is measured in:

```text
radians per second
```

## 6. Body-frame and navigation-frame vectors

A horizontal vector expressed in the body frame has the form:

```text
v_body = [forward, right]
```

A horizontal vector expressed in the navigation frame has the form:

```text
v_nav = [north, east]
```

For yaw angle psi, the body-to-navigation rotation is:

```text
north = cos(psi) * forward - sin(psi) * right
east  = sin(psi) * forward + cos(psi) * right
```

In matrix form:

```text
[ north ]   [ cos(psi)  -sin(psi) ] [ forward ]
[ east  ] = [ sin(psi)   cos(psi) ] [ right   ]
```

This convention assumes:

- yaw = 0 points North;
- positive yaw turns toward East;
- positive body X points Forward;
- positive body Y points Right.

## 7. Important examples

When yaw is zero:

```text
body forward = navigation North
body right   = navigation East
```

Therefore:

```text
 body vector ->  navigation vector[0][1]
 body vector ->  navigation vector[0][1]
```

When yaw is +90 degrees:

```text
body forward = navigation East
```

Therefore:

```text
 body vector ->  navigation vector[0][1]
```

## 8. IMU data in the 2D model

The IMU normally provides three-dimensional measurements. The current
2D observer uses only:

- Horizontal acceleration components, after frame interpretation.
- Yaw rate around the vertical axis.

The 2D model does not estimate:

- Roll.
- Pitch.
- Vertical motion.

The exact IMU acceleration meaning must be confirmed. It may represent
specific force rather than gravity-compensated linear acceleration.

No gravity compensation shall be assumed without documentation.

## 9. GNSS data in the 2D model

GNSS position is initially represented using:

```text
latitude
longitude
```

Altitude is ignored in the 2D version.

For observer calculations, latitude and longitude should be converted
to local horizontal coordinates:

```text
north_m
east_m
```

The local reference point must be recorded:

```text
reference_latitude_deg
reference_longitude_deg
reference_timestamp_ns
```

Latitude and longitude shall not be directly treated as metres.

## 10. GNSS velocity

The preferred 2D GNSS velocity representation is:

```text
velocity_ned_2d = [north_mps, east_mps]
```

If the source provides a three-dimensional NED velocity, the 2D observer
uses only:

```text
north_mps
east_mps
```

The Down component is ignored in the current version.

## 11. PX4 compatibility

PX4's full local frame is NED and its body frame is Forward-Right-Down.
This document uses their horizontal components:

```text
navigation: North-East
body: Forward-Right
```

Any PX4 field mapped into this project shall have its original topic,
field name, unit, frame, and timestamp meaning recorded.

## 12. 2D validation tests

The implementation shall eventually test:

- Zero yaw.
- Positive forward motion.
- Positive rightward motion.
- Positive northward motion.
- Positive eastward motion.
- +90-degree yaw rotation.
- Conversion from body frame to navigation frame.
- Conversion from latitude/longitude to local North/East.
- Consistency of forward and inverse frame transformations.

## 13. Out of scope

The following are intentionally excluded from the current 2D version:

- Z position.
- Altitude.
- Vertical velocity.
- Roll.
- Pitch.
- Full 3D attitude.
- 3D rotations.
- Vertical acceleration.
- Roll and pitch angular rates.

## 14. Open questions

- Does the software observer define positive yaw in the same direction?
- Does the observer use North-East or East-North ordering?
- Is yaw available directly, or must it be estimated?
- Which PX4 local-origin definition will be used?
- Is the IMU horizontal acceleration already compensated for attitude?
