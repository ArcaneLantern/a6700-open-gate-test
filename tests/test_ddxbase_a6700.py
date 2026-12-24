"""Offline verification tests for ddxbase_a6700_v1 (OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE)."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CT6 = ROOT / "windows" / "tools" / "camera_tests" / "CT6_memory_read_check"
sys.path.insert(0, str(CT6))
import a6700_apply  # noqa: E402
import a6700_run  # noqa: E402
import ct1_common as c  # noqa: E402

DDX_DIR = ROOT / "contrib" / "a6700" / "ddxbase"


def _find_cpapp():
    cands = []
    if os.environ.get("A6700_CPAPP_B"):
        cands.append(Path(os.environ["A6700_CPAPP_B"]))
    if os.environ.get("A6700_FW_DIR"):
        fw = Path(os.environ["A6700_FW_DIR"])
        cands.extend([fw / "cpapp-b.bin", fw / "nflasha8/cpapp-b.bin", fw / "nflasha8_unpacked/cpapp-b.bin"])
    for p in cands:
        if p.is_file():
            return p
    return None


class DdxbaseA6700Tests(unittest.TestCase):
    def test_libraries_present_pinned_and_unique(self):
        for step in ("D16", "D17", "E16", "E17"):
            name, sha, _ = a6700_run.WRITE_STEPS[step]
            lib = a6700_run.S3 / name
            self.assertTrue(lib.is_file(), f"missing {lib}")
            self.assertEqual(c.sha256(lib.read_bytes()), sha, step)
            self.assertEqual(a6700_run.PINS[step], (name, sha))
        # Unique LEVELS values and case-insensitive filenames across all steps
        self.assertEqual(len(a6700_run.LEVELS), len(set(a6700_run.LEVELS.values())))
        names = [v[0].lower() for v in a6700_run.PINS.values()]
        self.assertEqual(len(names), len(set(names)))

    def test_forms_launchers_and_kit_options(self):
        self.assertEqual(a6700_apply.STEPS["ddxbase"], ("D16", "E16"))
        self.assertEqual(a6700_apply.STEPS["ddxbase-putback"], ("E17", "D17"))
        self.assertEqual(a6700_apply.one_session_plan(("D16", "E16"), True), ("check", "D16", "E16"))
        self.assertEqual(a6700_apply.one_session_plan(("E17", "D17"), False), ("E17", "D17"))
        for name in ("ddxbase_apply", "ddxbase_putback"):
            mac = ROOT / "macos" / f"{name}.command"
            win = ROOT / "windows" / f"{name}.cmd"
            self.assertTrue(mac.is_file() and os.access(mac, os.X_OK), mac)
            self.assertTrue(win.is_file() and b"\r\n" in win.read_bytes(), win)
        opts = json.loads((ROOT / "desktop" / "kit_options.json").read_text(encoding="utf8"))
        by_name = {entry["name"]: entry for entry in opts["actions"]}
        self.assertIn("Ddxbase apply", by_name)
        self.assertIn("Ddxbase putback", by_name)
        self.assertEqual(by_name["Ddxbase apply"]["args"], ["ddxbase"])
        self.assertEqual(by_name["Ddxbase putback"]["args"], ["ddxbase-putback"])
        self.assertIn("NOT YET RUN ON PHYSICAL HARDWARE", by_name["Ddxbase apply"]["text"])

    def test_cave_bounds_and_artifacts_present(self):
        for fname in (
            "build_ddxbase.py",
            "emu_ddxbase.py",
            "expected_words_ddxbase_a6700_cave.h",
            "expected_words_ddxbase_a6700_main.h",
            "emulation_result_ddxbase.txt",
            "README.md",
        ):
            self.assertTrue((DDX_DIR / fname).is_file(), fname)
        cave_h = (DDX_DIR / "expected_words_ddxbase_a6700_cave.h").read_text(encoding="utf8")
        addrs = [int(x, 16) for x in re.findall(r"\{\s*(0x[0-9a-fA-F]+),\s*\{", cave_h)]
        self.assertEqual(len(addrs), 42)
        self.assertEqual(min(addrs), 0xC12F40)
        self.assertEqual(max(addrs), 0xC12FE4)
        self.assertLess(max(addrs) + 4, 0xC13000)

    def test_apply_selftest_and_dry_run(self):
        for form in ("ddxbase", "ddxbase-putback"):
            for flag in ("--selftest", "--dry-run"):
                r = subprocess.run(
                    [sys.executable, "-B", str(CT6 / "a6700_apply.py"), form, flag],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                self.assertIn("0" if False else form, r.stdout)

    def test_unicorn_emulation_with_firmware(self):
        cp_path = _find_cpapp()
        if cp_path is None:
            self.skipTest("A6700_CPAPP_B not set")
        sys.path.insert(0, str(DDX_DIR))
        import build_ddxbase  # noqa: E402
        import emu_ddxbase  # noqa: E402

        cp = cp_path.read_bytes()
        with tempfile.TemporaryDirectory() as td:
            rows_cave, rows_main, g_cave, g_main = build_ddxbase.gen_headers(cp, Path(td))
        built = {k: a6700_run.S3 / a6700_run.PINS[k][0] for k in ("D16", "D17", "E16", "E17")}
        elf_lines = build_ddxbase.emulate_all(cp, built, rows_cave, rows_main, g_cave, g_main)
        self.assertEqual(len(elf_lines), 6)
        t2_res, _ = emu_ddxbase.run_all_tests(cp)
        self.assertEqual(len(t2_res), 25)


if __name__ == "__main__":
    unittest.main()
