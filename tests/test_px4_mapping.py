import unittest

from src.integrity_observer.px4_mapping import (
    map_fields,
    timestamp_delta_us,
    timestamp_health,
)


class TestPX4Mapping(unittest.TestCase):
    def test_vehicle_gps_position_mapping(self):
        row = {
            "timestamp": 1000000,
            "fix_type": 3,
            "satellites_used": 10,
            "hdop": 0.7,
            "vdop": 1.1,
            "eph": 0.9,
            "epv": 1.78,
            "jamming_state": 0,
            "spoofing_state": 0,
            "vel_ned_valid": 1,
        }

        out = map_fields("vehicle_gps_position", row)

        self.assertEqual(out["gnss_timestamp_us"], 1000000)
        self.assertEqual(out["gnss_fix_type"], 3)
        self.assertEqual(out["gnss_satellites"], 10)
        self.assertEqual(out["gnss_vel_ned_valid"], 1)

    def test_timestamp_delta(self):
        self.assertEqual(timestamp_delta_us(1000, 5000), 4000)

    def test_normal_timestamp(self):
        result = timestamp_health(
            previous_us=100000,
            current_us=104000,
            expected_dt_us=4000,
            tolerance_us=500,
        )

        self.assertTrue(result["valid"])
        self.assertFalse(result["duplicate"])
        self.assertFalse(result["out_of_order"])
        self.assertFalse(result["gap"])
        self.assertEqual(result["dt_us"], 4000)

    def test_duplicate_timestamp(self):
        result = timestamp_health(
            previous_us=100000,
            current_us=100000,
            expected_dt_us=4000,
            tolerance_us=500,
        )

        self.assertFalse(result["valid"])
        self.assertTrue(result["duplicate"])
        self.assertFalse(result["out_of_order"])

    def test_out_of_order_timestamp(self):
        result = timestamp_health(
            previous_us=100000,
            current_us=99000,
            expected_dt_us=4000,
            tolerance_us=500,
        )

        self.assertFalse(result["valid"])
        self.assertFalse(result["duplicate"])
        self.assertTrue(result["out_of_order"])

    def test_gap(self):
        result = timestamp_health(
            previous_us=100000,
            current_us=112000,
            expected_dt_us=4000,
            tolerance_us=1000,
        )

        self.assertTrue(result["valid"])
        self.assertTrue(result["gap"])
        self.assertEqual(result["dt_us"], 12000)


if __name__ == "__main__":
    unittest.main()
