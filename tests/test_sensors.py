import subprocess
import unittest
from unittest.mock import patch

import fleet
import sample


class SensorsTest(unittest.TestCase):
    def test_residency(self):
        self.assertEqual(sample.awake(100, 250, 0.6), 75)
        self.assertEqual(sample.awake(100, 712, 0.6), 0)
        self.assertIsNone(sample.awake(None, 10, 1))
        self.assertIsNone(sample.awake(200, 100, 1))

    def test_sensor_ranges(self):
        self.assertEqual(sample.number("54700", -40, 150, 1000), 55)
        for invalid in ("N/A", "", "NaN", "999"):
            self.assertIsNone(sample.number(invalid, -40, 150))

    @patch("sample.subprocess.check_output")
    def test_nvidia(self, command):
        command.return_value = "0, 54.53\n99, N/A\n"
        self.assertEqual(sample.nvidia(), [["NVIDIA", 0, 55], ["NVIDIA", 99, None]])
        command.side_effect = subprocess.TimeoutExpired("nvidia-smi", 2)
        self.assertEqual(sample.nvidia(), [])

    @patch("fleet.query")
    def test_untrusted_sensor_output(self, query):
        for gpu in [
            ["<img>", 0, 0],
            ["AMD", 101, 0],
            ["Intel", False, None],
            ["AMD", 50, 151],
        ]:
            query.return_value = {"values": [0, 0, [], 0, 0] + [60, [gpu]]}
            self.assertIsNone(fleet.metrics("lab"))
        query.return_value = {"values": [0, 0, [], 0, 0] + [None, []]}
        self.assertEqual(
            fleet.metrics("lab"), ("unknown", query.return_value["values"])
        )
