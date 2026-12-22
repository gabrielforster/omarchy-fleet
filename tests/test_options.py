import unittest
from types import SimpleNamespace
from unittest.mock import patch

import fleet
import sample


class OptionsTest(unittest.TestCase):
    @patch("sample.graphics", side_effect=AssertionError)
    @patch("sample.os.statvfs", side_effect=AssertionError)
    def test_disabled(self, *_):
        values = sample.sample(False, "none")
        self.assertEqual(values[2], [])
        self.assertEqual(values[6], [])

    @patch(
        "sample.os.statvfs",
        return_value=SimpleNamespace(f_blocks=100, f_bfree=20, f_bavail=20),
    )
    def test_modes(self, stat):
        mounts = r"""1 0 0:1 /@ / rw - btrfs /dev/root rw
2 1 0:2 /@home /home rw - btrfs /dev/root rw
3 1 9:0 / /storage rw - ext4 /dev/md0 rw
4 1 9:0 /dir /storage/bind rw - ext4 /dev/md0 rw
5 1 0:3 / /run rw - tmpfs tmpfs rw
6 1 0:4 / /remote rw - nfs server:/data rw
7 1 8:2 / /my\040disk rw - ext4 /dev/sda2 rw"""
        with patch("sample.read", return_value=mounts):
            self.assertEqual(sample.disks("root"), [["/", 80]])
            self.assertEqual(
                sample.disks("all"), [["/", 80], ["/storage", 80], ["/my disk", 80]]
            )
        self.assertEqual(stat.call_count, 4)

    @patch(
        "sample.os.statvfs",
        return_value=SimpleNamespace(f_blocks=1000, f_bfree=60, f_bavail=9),
    )
    def test_reserved_space(self, _):
        self.assertEqual(sample.disks("root"), [["/", 100]])

    def test_invalid_disks(self):
        for rows in (
            [["/", True]],
            [["/", 101]],
            [["bad", 5]],
            [["/x\n", 0]],
            [["/", 0]] * 33,
        ):
            self.assertFalse(fleet.valid_disks(rows))
