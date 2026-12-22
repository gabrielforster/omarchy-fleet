import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fleet


class FleetTest(unittest.TestCase):
    def test_live_local(self):
        route, values = fleet.metrics(None)
        self.assertEqual(route, "local")
        self.assertEqual(len(values), 7)

    def test_only_valid_metrics(self):
        for data in [
            [0, 0, 101, 0, 0],
            [True] * 5,
            [0] * 6,
            "<img>",
            None,
            [0, 0, 0, -1, 0],
        ]:
            with patch.object(fleet, "query", return_value={"values": data}):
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
        fleet,
        "metrics",
        side_effect=lambda target, *_: None if target else ("local", [0] * 5),
    )
    def test_partial_failure(self, *_):
        result = fleet.snapshot()
        self.assertEqual([row[2] for row in result["rows"]], ["live", "failed"])
        self.assertEqual(result["warnings"], ["tailError", "lanError"])

    def test_plain_text(self):
        qml = fleet.Path(fleet.__file__).with_name("BarWidget.qml").read_text()
        self.assertIn("textFormat: Text.PlainText", qml)
        self.assertIn('tooltipText: strings.t("tooltip")', qml)

    @patch.object(fleet, "query")
    def test_tailscale_route(self, query):
        query.return_value = [{"dev": "tailscale0"}]
        endpoints = ["2001:db8::1", "2001:db8::2"]
        self.assertEqual(fleet.connection_route(endpoints), "tail")
        query.assert_called_once_with(
            ["ip", "-j", "route", "get", endpoints[1], "from", endpoints[0]]
        )

    @patch.object(Path, "exists", return_value=True)
    @patch.object(fleet, "query")
    def test_direct_lan_only(self, query, exists):
        endpoints = ["192.0.2.1", "192.0.2.2"]
        query.return_value = [{"dev": "eth0"}]
        self.assertEqual(fleet.connection_route(endpoints), "lan")
        query.return_value = [{"dev": "eth0", "gateway": "192.0.2.3"}]
        self.assertEqual(fleet.connection_route(endpoints), "unknown")
        exists.return_value = False
        query.return_value = [{"dev": "tun0"}]
        self.assertEqual(fleet.connection_route(endpoints), "unknown")
        query.return_value = None
        self.assertEqual(fleet.connection_route(endpoints), "unknown")

    @patch.object(fleet, "query")
    def test_reject_invalid_endpoints(self, query):
        for endpoints in [
            [],
            None,
            ["-bad", "192.0.2.1"],
            [1, 2],
            ["192.0.2.1", "::1"],
        ]:
            self.assertEqual(fleet.connection_route(endpoints), "unknown")
        query.assert_not_called()
