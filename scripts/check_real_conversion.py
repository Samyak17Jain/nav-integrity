"""
End-to-end smoke check: real PX4 log -> stage1 -> stage2, print summary stats.

Usage: python check_real_conversion.py /path/to/log.ulg
"""
import sys

from pyulog import ULog

from src.px4_adapter import load_attitude_quaternion_df, load_gnss_samples, load_imu_samples
from src.px4_conversion import common_t0_ns, convert_gnss_samples, convert_imu_samples


def main():
    path = sys.argv[1]
    ulog = ULog(path)

    imu_samples = load_imu_samples(ulog)
    gnss_samples = load_gnss_samples(ulog)
    attitude_df = load_attitude_quaternion_df(ulog)
    print(f"Stage 1: {len(imu_samples)} IMU samples, {len(gnss_samples)} GNSS samples, "
          f"{len(attitude_df)} attitude samples")

    t0 = common_t0_ns(imu_samples, gnss_samples)
    imu_meas = convert_imu_samples(imu_samples, t0_ns=t0, attitude_df=attitude_df)
    gnss_meas = convert_gnss_samples(gnss_samples, t0_ns=t0)
    print(f"Stage 2: {len(imu_meas)} ImuMeasurement, {len(gnss_meas)} GnssMeasurement")

    print(f"\nIMU t range: {imu_meas[0].t:.3f}s -> {imu_meas[-1].t:.3f}s")
    print(f"GNSS t range: {gnss_meas[0].t:.3f}s -> {gnss_meas[-1].t:.3f}s")

    print(f"\nFirst GNSS measurement (origin): x={gnss_meas[0].x:.4f}m y={gnss_meas[0].y:.4f}m")
    print(f"Last GNSS measurement: x={gnss_meas[-1].x:.4f}m y={gnss_meas[-1].y:.4f}m")

    xs = [m.x for m in gnss_meas]
    ys = [m.y for m in gnss_meas]
    print(f"\nGNSS x range: {min(xs):.2f}m to {max(xs):.2f}m")
    print(f"GNSS y range: {min(ys):.2f}m to {max(ys):.2f}m")

    # check whether IMU/GNSS t values actually ever coincide exactly (the known
    # limitation noted in px4_conversion.py's docstring)
    imu_ts = {round(m.t, 6) for m in imu_meas}
    gnss_ts = {round(m.t, 6) for m in gnss_meas}
    exact_matches = imu_ts & gnss_ts
    print(f"\nExact t-value overlaps between IMU and GNSS streams: {len(exact_matches)} "
          f"(out of {len(gnss_ts)} GNSS timestamps)")


if __name__ == "__main__":
    main()
