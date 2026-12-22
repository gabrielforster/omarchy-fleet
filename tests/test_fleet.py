import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fleet


class FleetTest(unittest.TestCase):
    def test_live_local(self):
        self.assertEqual(len(fleet.metrics(None)), 7)

    def test_only_valid_metrics(self):
        for data in [
            [0, 0, 101, 0, 0],
            [True] * 5,
            [0] * 6,
            "<img>",
            None,
            [0, 0, 0, -1, 0],
        ]:
            with patch.object(fleet, "query", return_value=data):
                self.assertIsNone(fleet.metrics("lab"))

    def test_untrusted_peer(self):
        tail = {
            "Peer": {
                "key": {"HostName": "<img src='file'>", "TailscaleIPs": ["192.0.2.2"]}
            }
        }
        (row,) = fleet.inventory({}, tail, [])
        self.assertNotIn("<", row[0])
        self.assertEqual(row[2], "offline")
        self.assertEqual(
            fleet.inventory({"node": {"addresses": ["192.0.2.2"]}}, tail, []), []
        )

    def test_config(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "hosts.json"
            for alias in ("-oProxyCommand=bad", "<img>", "server;exit", "", "server"):
                data = {"node": {"ssh": alias, "addresses": ["192.0.2.1"]}}
                path.write_text(json.dumps(data))
                if alias == "server":
                    self.assertEqual(fleet.hosts(path), data)
                else:
                    with self.assertRaises(ValueError):
                        fleet.hosts(path)

    def test_output_cap(self):
        self.assertIsNone(fleet.query(["yes"], None, 512))

    @patch.object(
        fleet, "hosts", return_value={"lab": {"ssh": "box", "addresses": ["192.0.2.3"]}}
    )
    @patch.object(fleet, "query", return_value=None)
    @patch.object(
        fleet, "metrics", side_effect=lambda target: None if target else [0] * 5
    )
    def test_partial_failure(self, *_):
        result = fleet.snapshot()
        self.assertEqual([row[2] for row in result["rows"]], ["live", "failed"])
        self.assertEqual(result["warnings"], ["tailError", "lanError"])

    def test_plain_text(self):
        qml = fleet.Path(fleet.__file__).with_name("BarWidget.qml").read_text()
        self.assertIn("textFormat: Text.PlainText", qml)
        self.assertIn('tooltipText: strings.t("tooltip")', qml)
