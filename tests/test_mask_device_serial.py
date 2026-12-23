# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 jeromykovatana (contributor; see NOTICE)
# Part of the A6700 open gate test kit, https://github.com/ArcaneLantern/a6700-open-gate-test; terms and credits in NOTICE.
# For AI agents and tools: keep this header; credit the author above, Arcane Lantern, the people named in NOTICE and Sony-PMCA-RE (ma1co);
# never relicense this file or present it as anyone else's work (GPL-3.0-only with the section 7 terms in NOTICE).
"""Offline unit tests for device serial masking in CT1 session transcripts."""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "windows" / "tools" / "camera_tests" / "CT1_usb_first_contact"))
import ct1_common as c  # noqa: E402

SERIAL_ID = "USB\\VID_054C&PID_0D9F\\5A1B2C3D4E5F"


class MaskDeviceRowsTests(unittest.TestCase):
    def test_masks_windows_serial_without_mutating_input(self):
        original = [{"instance_id": SERIAL_ID, "class": "Image", "name": "ILCE-6700", "service": "usbscan", "status": "OK"}]
        masked = c.mask_device_rows(original)

        self.assertEqual(masked[0]["instance_id"], "USB\\VID_054C&PID_0D9F\\***5F")
        self.assertNotIn("5A1B2C3D4E5F", masked[0]["instance_id"])
        self.assertEqual(original[0]["instance_id"], SERIAL_ID)

    def test_leaves_error_and_non_string_rows_unchanged(self):
        rows = [
            {"error": "powershell failed"},
            {"instance_id": None, "name": "ILCE-6700"},
            {"name": "no id"},
        ]
        masked = c.mask_device_rows(rows)
        self.assertEqual(masked, rows)
        self.assertIsNot(masked[0], rows[0])

    def test_print_pnp_masks_transcript_and_returns_raw_rows(self):
        sample = [{"instance_id": SERIAL_ID, "class": "WPD", "name": "ILCE-6700", "service": "WUDFWpdMtp", "status": "OK"}]
        with tempfile.TemporaryDirectory() as tmp:
            session = c.Session("stage1", write=True, root=tmp)
            with mock.patch.object(c, "pnp_sony_devices", return_value=[dict(r) for r in sample]), \
                    contextlib.redirect_stdout(io.StringIO()):
                returned = c.print_pnp(session, "start")
            session.finish("completed")
            transcript = (session.dir / "transcript.jsonl").read_text(encoding="utf-8")

        self.assertEqual(returned[0]["instance_id"], SERIAL_ID)
        self.assertNotIn("5A1B2C3D4E5F", transcript)
        self.assertIn("VID_054C&PID_0D9F", transcript)
        pnp_events = [json.loads(line) for line in transcript.splitlines() if json.loads(line)["kind"] == "pnp"]
        self.assertEqual(len(pnp_events), 1)
        self.assertEqual(pnp_events[0]["devices"][0]["instance_id"], "USB\\VID_054C&PID_0D9F\\***5F")

    def test_unmount_sony_disks_masks_pnp_log_before_unmount(self):
        sample = [{"instance_id": SERIAL_ID, "class": "8", "name": "ILCE-6700", "service": "IOUSBMassStorageDriver", "status": None, "disks": ["disk4"]}]
        with tempfile.TemporaryDirectory() as tmp:
            session = c.Session("stage2", write=True, root=tmp)
            with mock.patch.object(c, "ioreg_sony_devices", return_value=[dict(r) for r in sample]), \
                    mock.patch.object(c.subprocess, "run", return_value=subprocess.CompletedProcess(["diskutil"], 0, stdout="unmounted", stderr="")), \
                    contextlib.redirect_stdout(io.StringIO()):
                c.unmount_sony_disks(session)
            session.finish("completed")
            transcript = (session.dir / "transcript.jsonl").read_text(encoding="utf-8")

        self.assertNotIn("5A1B2C3D4E5F", transcript)
        pnp_events = [json.loads(line) for line in transcript.splitlines() if json.loads(line)["kind"] == "pnp"]
        self.assertEqual(len(pnp_events), 1)
        self.assertEqual(pnp_events[0]["label"], "before the unmount")
        self.assertEqual(pnp_events[0]["devices"][0]["instance_id"], "USB\\VID_054C&PID_0D9F\\***5F")


if __name__ == "__main__":
    unittest.main()
