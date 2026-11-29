"""Run every offline check of this kit: nothing is sent to any device and no camera is needed.

  python selftest_all.py

The runner's self-test of every library (both read-only ones and every write step) against the simulated camera, a dry run
of every apply and put-back set, the USB unit tests, the APK check, including that it refuses a changed APK, and the
regression tests of the host-side fixes. Ends with ALL PASSED or the list of what failed.
"""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
CT6 = TOOLS / "camera_tests" / "CT6_memory_read_check"
CT1 = TOOLS / "camera_tests" / "CT1_usb_first_contact"
sys.path[:0] = [str(CT6), str(TOOLS)]
import a6700_apply  # noqa: E402
import verify_apk  # noqa: E402

PY = [sys.executable, "-I", "-B"]
RUN, APPLY = str(CT6 / "a6700_run.py"), str(CT6 / "a6700_apply.py")
CHECKS = [(f"{w} --selftest", PY + [RUN, w, "--selftest"]) for w in ["check", "dump", *a6700_apply.a6700_run.WRITE_STEPS]]
CHECKS += [(f"{w} --dry-run", PY + [RUN, w, "--dry-run"]) for w in ("check", "dump")]
CHECKS += [(f"{s} --dry-run", PY + [APPLY, s, "--dry-run"]) for s in a6700_apply.STEPS]
CHECKS += [(f"apply {o} --dry-run", PY + [APPLY, "apply", o, "--dry-run"]) for o in ("--no-screen", "--no-meta")]
CHECKS += [("USB unit tests", PY + ["-m", "unittest", "discover", "-q", "-s", str(CT1), "-p", "test_macos_takeover.py"]),
           ("APK check", PY + [str(TOOLS / "verify_apk.py")])]


def tampered_apk_refused(target, expect):
    """A copy of the APK with one kit file changed must give VERDICT MISMATCH, naming that file."""
    with zipfile.ZipFile(verify_apk.APK) as src, tempfile.TemporaryDirectory() as tmp:
        inner = zipfile.ZipFile(io.BytesIO(src.read("assets/payload.zip")))
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, "w") as out:
            for i in inner.infolist():
                out.writestr(i, inner.read(i) + (b"\n" if i.filename.endswith(target) else b""))
        bad = Path(tmp) / "changed.apk"
        with zipfile.ZipFile(bad, "w") as out:
            for i in src.infolist():
                out.writestr(i, payload.getvalue() if i.filename == "assets/payload.zip" else src.read(i))
        _, _, problems = verify_apk.verify(bad)
    return any(target + ": " + expect in p for p in problems)


def ready_gate_refuses_unread_sites():
    """A check whose coprocessor reads stopped at an identity page says VERDICT READY (a6700read.c:374-376); neither the saved-check
    gate (--replug) nor the one-session gate may accept it. The helper's text goes through the runner's own parser, as a real result does."""
    run, e = a6700_apply.a6700_run, a6700_apply.a6700_run.expected()
    head = "a6700read a6700read_v1 check for ILCE-6700 2.00; read-only\n" + "".join(
        "file %s  bytes 1 sha256 %s  SAME as the 2.00 update\n" % (n, h) for n, h in e["id_files"].items())
    pages = "".join("page %s sha256 %s  SAME as the 2.00 update\n" % (a, h) for a, h in e["id_pages"].items())
    sites = "".join("site %s 0x%08x len %d bytes 00  STOCK\n" % (x["name"], int(x["address"], 16), x["length"]) for x in e["cp_sites"])
    tail = "== summary\nplaces not as the 2.00 update or not read: 0\nVERDICT READY (every identity check same, every site stock or a target of this kit)\n== done\n"
    stopped = head + "== identity: coprocessor code pages\npage 0x128000!! transfer failed 5 at 0x128000; no further coprocessor reads\n"
    saved_which, saved_sessions = run.WHICH, a6700_apply.sessions
    verdicts = []
    try:
        run.WHICH = "check"
        cut_off = head + "VERDICT READY (a line from a copied camera log)\n" + pages + sites
        for text in (stopped + tail, cut_off, head + pages + sites + tail):
            man = {"results": {"which": "check", "ct6": {"result": run.check_result(text.encode())}}}
            a6700_apply.sessions = lambda m=man: [(Path("CT6_test"), m)]
            verdicts.append((a6700_apply.last_check()[1], a6700_apply.check_ready(man["results"]["ct6"]["result"])[0]))
    finally:
        run.WHICH, a6700_apply.sessions = saved_which, saved_sessions
    return verdicts == [(False, False), (False, False), (True, True)]


def no_meta_refused_for_apply50():
    r = subprocess.run(PY + [APPLY, "apply50", "--no-meta", "--dry-run"], capture_output=True, text=True, encoding="utf8", errors="replace", timeout=600)
    return r.returncode != 0 and "--no-meta goes with apply or apply32" in r.stdout + r.stderr


def cut_off_write_result_is_unknown():
    run = a6700_apply.a6700_run
    saved = run.WHICH
    head = b"readcheck 1 level 13\npass 1: read every site; nothing is written unless all are as expected\n"
    try:
        run.WHICH = "L13"
        tails = (b"", b"site 0x00128abc length 4: !! holds neither the stock nor the new bytes; nothing is written\n", b"DONE: 4 words\n== done\n")
        outcomes = [run.write_result(head + tail)["s3"]["outcome"] for tail in tails]
    finally:
        run.WHICH = saved
    return outcomes == ["UNKNOWN", "NOTHING WRITTEN", "DONE"]


def device_serials_masked_in_log():
    c = a6700_apply.c
    serial = "USB\\VID_054C&PID_0D9F\\5A1B2C3D4E5F"
    events = []
    session = type("S", (), {"log": lambda self, kind, **f: events.append(f)})()
    saved = c.pnp_sony_devices
    try:
        c.pnp_sony_devices = lambda: [{"instance_id": serial, "class": "Image", "name": "ILCE-6700", "service": "usbscan", "status": "OK"}]
        with contextlib.redirect_stdout(io.StringIO()):
            rows = c.print_pnp(session, "test")
    finally:
        c.pnp_sony_devices = saved
    return "5A1B2C3D4E5F" not in repr(events) and events[0]["devices"][0]["instance_id"].endswith("***5F") and rows[0]["instance_id"] == serial


def macos_launchers_executable():
    """Each macOS launcher runs run.sh; a file without the execute bit stops every live run with "Permission denied"."""
    mac = TOOLS.parents[1] / "macos"
    return os.name == "nt" or all(os.access(p, os.X_OK) for p in [mac / "run.sh", *mac.glob("*.command")])


TESTS = [("APK check refuses a changed kit file", lambda: tampered_apk_refused("ct6_level1_run.py", "differs")),
         ("APK check refuses a changed earlier file", lambda: tampered_apk_refused("a6700_apply.py", "not the earlier version")),
         ("READY gate refuses a check whose coprocessor reads stopped", ready_gate_refuses_unread_sites),
         ("apply50 --no-meta is refused", no_meta_refused_for_apply50),
         ("a cut-off write result is UNKNOWN, not NOTHING WRITTEN", cut_off_write_result_is_unknown),
         ("device serials are masked in the saved log", device_serials_masked_in_log),
         ("macOS launchers and run.sh are executable", macos_launchers_executable)]


def main():
    failed = []
    for name, cmd in CHECKS:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf8", errors="replace", timeout=600)
        except subprocess.TimeoutExpired:
            r = subprocess.CompletedProcess(cmd, 1, "", "no answer within 10 minutes")
        ok = r.returncode == 0 and "Traceback" not in r.stdout + r.stderr
        print(("PASS  " if ok else "FAIL  ") + name, flush=True)
        if not ok:
            failed.append(name)
            print(r.stdout[-3000:] + r.stderr[-3000:])
    for name, test in TESTS:
        try:
            ok = test()
        except Exception as e:
            ok = False
            print(f"{name}: could not run: {e!r}")
        print(("PASS  " if ok else "FAIL  ") + name, flush=True)
        if not ok:
            failed.append(name)
    total = len(CHECKS) + len(TESTS)
    print(f"\n{total - len(failed)} of {total} passed; nothing was sent to any device")
    print("ALL PASSED" if not failed else "FAILED: " + ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
