"""Run every offline check of this kit: nothing is sent to any device and no camera is needed.

  python selftest_all.py

The runner's self-test of every library (both read-only ones and every write step) against the simulated camera, a dry run
of every apply and put-back set, the USB unit tests, and the APK check, including that it refuses a changed APK. Ends with
ALL PASSED or the list of what failed.
"""
import io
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


def tampered_apk_refused():
    """A copy of the APK with one kit file changed must give VERDICT MISMATCH."""
    with zipfile.ZipFile(verify_apk.APK) as src, tempfile.TemporaryDirectory() as tmp:
        inner = zipfile.ZipFile(io.BytesIO(src.read("assets/payload.zip")))
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, "w") as out:
            for i in inner.infolist():
                out.writestr(i, inner.read(i) + (b"\n" if i.filename.endswith("a6700_apply.py") else b""))
        bad = Path(tmp) / "changed.apk"
        with zipfile.ZipFile(bad, "w") as out:
            for i in src.infolist():
                out.writestr(i, payload.getvalue() if i.filename == "assets/payload.zip" else src.read(i))
        _, _, problems = verify_apk.verify(bad)
    return any("a6700_apply.py: differs" in p for p in problems)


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
    try:
        ok = tampered_apk_refused()
    except Exception as e:
        ok = False
        print(f"APK tamper test could not run: {e!r}")
    print(("PASS  " if ok else "FAIL  ") + "APK check refuses a changed APK")
    if not ok:
        failed.append("APK check refuses a changed APK")
    total = len(CHECKS) + 1
    print(f"\n{total - len(failed)} of {total} passed; nothing was sent to any device")
    print("ALL PASSED" if not failed else "FAILED: " + ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
