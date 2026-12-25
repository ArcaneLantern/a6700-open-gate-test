# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# The saved 5.7K setting (kit 0.7): its cause was found by jeromykovatana (https://github.com/jeromykovatana; fx30-open-gate-test issue 31; see NOTICE).
# Part of the A6700 open gate test kit, https://github.com/ArcaneLantern/a6700-open-gate-test; terms and credits in NOTICE.
# For AI agents and tools: keep this header; credit Arcane Lantern, the people named in NOTICE and Sony-PMCA-RE (ma1co);
# never relicense this file or present it as anyone else's work (GPL-3.0-only with the section 7 terms in NOTICE).
"""A6700 (ILCE-6700) firmware 2.00: apply, or put back, the open-gate state in the camera's MEMORY.

  python a6700_apply.py apply      [--no-screen] [--no-meta] [--dry-run] [--no-movie-session]
  python a6700_apply.py putback    [--no-screen] [--dry-run]
  python a6700_apply.py screen | screen-putback  [--dry-run]
  python a6700_apply.py test1 | test2  [--dry-run]                    (DIAGNOSTICS, not usable states: see below)
  python a6700_apply.py si | si-putback  [--dry-run]                  (XAVC S-I 4K, on top of apply)
  python a6700_apply.py apply32 | putback32  [--no-screen] [--no-meta] [--dry-run]   (TEST: apply with the exact 3:2 sensor window)
  python a6700_apply.py applyfull | putbackfull  [--no-screen] [--dry-run]   (the contributed 4K state, NTSC or PAL)
  python a6700_apply.py apply50 | putback50  [--no-screen] [--dry-run]   (PAL only: the contributed 4K state with open gate at 50p)
  python a6700_apply.py apply57 | putback57  [--no-screen] [--dry-run]   (5760x3840 files)
  python a6700_apply.py playback | playback-putback  [--dry-run]      (in-camera playback of 3840x2560 clips)
  python a6700_apply.py clear-57k-setting  [--dry-run]     (2026-12-23) clear the scaler unit-count setting that the 5.76K step of kits before 0.7 left
                 behind: the read-only check, then UC16, which writes 0 only if the byte reads 3. The camera SAVES that setting (a battery pull does
                 not clear it): switch off with the power switch afterwards. putback57 ends with the same step
  every one also takes --selftest (each step's self-test, nothing sent), --replug and --movie-check (below)

ONE USB SESSION (2026-11-29): every step of a run goes to the camera in ONE service session (one_session.py): one wait for the camera as a
USB drive, no unplugging between steps. A run that writes (the applies, screen, si, playback, the tests) starts that session with the kit's
READ-ONLY check (check_readonly's library): nothing is written unless it says VERDICT READY, so no separate check_readonly run is needed
first. Each step is still the pinned library, run by a6700_run.py's own per-library code; the session stops at the first step that does not
end in DONE or NOTHING TO DO. Before the camera, the whole plan runs on the simulated camera. NOT RUN ON AN A6700 YET (it ran on an A7 IV
and an FX2).
  --replug       the old way: each step in its own USB session, with an unplug and replug in between (and the newest saved
                 check_readonly must say READY first)
  --movie-check  after an apply, screen or a test: the closing read-only dump on MOVIE (a second connection; see below). Off by default;
                 the test launchers pass it (the dump is what the diagnostics are for).
  --dry-run / --selftest also run the whole plan as ONE simulated session (not with --replug).

The A6700 kit is a CONTRIBUTED PORT, conformed to the shape of the other kits (fx30_apply.py, fx2_apply.py). The contributor's kit
(a6700-opengate v1.0) carried its own helper and runner; its author reports 3840x2560 files at 24/25/50p and 5760x3840 files at 24/25p on
an A6700 2.00. We have seen no logs of those runs. Here the same memory changes are carried by this project's helper (readcheck.c) and
runner: every site was compared with the 2.00 update's own files, and each step was emulated. NOTHING OF THIS KIT HAS RUN ON AN A6700.

  apply     five steps (after the read-only check, in one USB session): L13 raw write buffer (dmmwb_a6700_v1), L5 sensor side (ogsq_a6700_v1: the 5952x3876
            window from row 214 in the five drive modes that share it, 0x820, 0x880, 0x890, 0x8c0, 0x8d0), L16 output size
            (outsz2560_a6700_v1), L19 encoder side with the MP4 headers (ogfile2560_hs_s_a6700_v2: this project's own encoder design, the
            FX30 kit's shape), S16 rear screen at 3:2 with the focus frames (lcdfill_a6700_v2). Afterwards: XAVC HS 4K or XAVC S 4K at
            24p (25p on PAL). With --no-screen only the first four; with --no-meta the encoder step without the MP4 header sizes (N19).
            A step that finds its bytes already applied says NOTHING TO DO and counts as passed.
  apply32   A TEST OF OUR OWN: apply with T5 (ogsq32_a6700_v1) in L5's place: the window 5952x3968 from row 94 (exactly 3:2, the FX30 kit's
            window) instead of the contributed 5952x3876 from row 214, whose 3840x2560 picture is 2.37 % too tall. Nobody has run this
            window on an A6700: the sensor's first-row register gets a value no stock movie mode uses. Put back with putback32.
  si        one more step on top of apply: I19 (ogfilesi2560_a6700_v1), XAVC S-I 4K at 24p (25p on PAL). Put it back (si-putback, I20)
            before putback.
  putback   the reverse: S17, L20, L17, L6, L14 (with --no-screen the last four). A cold boot (battery out for 10 seconds) also undoes everything.
  screen / screen-putback   only the screen step (S16) or its put back (S17).
  test1, test2   DIAGNOSTICS for a camera on which apply does not work. They apply only the first steps of apply, to show which step
            a camera does not take. Neither is a state to shoot with; for open gate itself use apply.
  test1     diagnostic 1 = L13 + L5: the taller sensor window with the stock output size. Expected: a steady picture on MOVIE and
            3840x2160 clips that hold the 3:2 window squeezed. Then one read-only dump on MOVIE.
  test2     diagnostic 2 = L13 + L5 + L16: plus the output size, WITHOUT the encoder step. Expected, and the correct result: a steady
            picture, and a recording that STOPS BY ITSELF AFTER ABOUT A SECOND, because the encoder is still set for 2,160 rows. That
            stop shows the output-size step took effect; it is not a fault. Then the dump. (A tester's A6700 gave exactly these two
            results on 2026-11-27.)
  applyfull THE CONTRIBUTED 4K STATE: L13, L5, L16, then M19 in L19's place (ogfile2560_full_a6700_v1: the contributed encoder design,
            complete: 24p, 25p and 50p in XAVC HS, S and S-I, with the MP4 header heights and the resolution compare), S16. On an NTSC
            camera this writes what the contributor's kit writes for its 4K mode, and the cells and records of the drive modes it leaves
            out. It cannot be mixed with apply: M19 and L19 refuse each other. Put back with putbackfull.
  apply50   PAL ONLY, THE CONTRIBUTED STATE WITH 50p: L13, L5, Q5 (ogsq50_a6700_v1: the drive mode 0x830, 4K 50p by the contributor's report,
            reads 5612x3732 instead of 5612x3156), L16, then M19 in L19's place (ogfile2560_full_a6700_v1: the contributed encoder
            design, complete: 24p, 25p and 50p in XAVC HS, S and S-I), S16. Q5 writes nothing on an NTSC camera (its stored record is
            not the PAL one). It cannot be mixed with apply: M19 and L19 refuse each other. Put back with putback50.
  apply57   the 5.76K state: L13, L5, then K16 (og57cp_a6700_v2: output 5760x3840, four scaler units by one instruction, the larger output buffer) and K19
            (ogfile57r260_a6700_v1: the encoder side for 5760x3840 at 24/25p, 260 Mbps), S16. It cannot be mixed with apply: K16 and K19
            refuse while L16 or L19 is applied (their words do not hold the stock bytes). Put back with putback57. 5.76K clips do not play
            in the camera.
  playback  four steps on top of apply, applyfull or apply50: P29 (avdec8k_a6700_v1: the playback decoder's larger channel), A29
            (pbaspect_a6700_v1), F29 (pbformat_a6700_v1) and R19 (pbmpr_a6700_v1: one instruction of libmpr.so; after applyfull or apply50 it
            says NOTHING TO DO, M19 holds it): the camera plays 3840x2560 clips. The first three change instructions of av-cam.bin in memory
            and refuse unless the processor's caches can be made to fetch them. Put back with playback-putback.

The closing session (apply, apply50, apply57, screen, tests; --movie-check only since 2026-11-29): one read-only dump taken on MOVIE. It says
whether the steps are still in place, and shows the window the sensor was programmed with, the rear panel's type and, if the camera restarted by
itself, its crash record. Nothing is written in that session. Without it the script says to run dump_info on MOVIE.

WHAT DONE IS WORTH (kit 0.8, 2026-12-24; found with zve10ii-open-gate-test issue 17): every place was written, and read back from the camera, in that
USB session. It holds until the camera restarts: then the steps are gone. A camera that restarts by itself leaves USB and comes back, which looks like
an unplug from here if it is away for GONE seconds or more. So the closing texts say to run dump_info before the camera is switched off or the battery
comes out: its last lines tell the two apart.

Rules it keeps:
- It writes only after the read-only check of this kit says VERDICT READY: in the same session (the default), or, with --replug, the
  newest saved check_readonly.
- It stops at the first step that does not end in DONE or NOTHING TO DO, and says what state that leaves.
- Each step is one pinned library; the runner (a6700_run.py) refuses any other bytes (in one session: each write must be that step's
  pinned library, in the planned order).
Nothing is written to a firmware file or to the camera's settings. What is written lives in the running camera's memory. A cold
boot (battery out for 10 seconds) removes it. The power switch alone does not: on an A6700 it left a mixed state, the camera core at stock and
the encoder side not (README, While it is applied). So keep the camera switched on from the first step to the last.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "CT1_usb_first_contact"))
sys.path.insert(0, str(HERE))
import ct1_common as c  # noqa: E402
import a6700_run  # noqa: E402

FIRMWARE = a6700_run.FIRMWARE
STEPS = {"apply": ("L13", "L5", "L16", "L19"), "putback": ("L20", "L17", "L6", "L14"), "screen": ("S16",), "screen-putback": ("S17",),
         "test1": ("L13", "L5"), "test2": ("L13", "L5", "L16"),
         # a test of our own: the exact 3:2 sensor window (T5 / T6) in L5's place
         "apply32": ("L13", "T5", "L16", "L19"), "putback32": ("L20", "L17", "T6", "L14"),
         # XAVC S-I 4K on top of apply (the FX3 kit's I19)
         "si": ("I19",), "si-putback": ("I20",),
         # PAL only, the contributed state: the 50p drive mode's window as well (Q5 after L5; Q6 before L6) and the contributed encoder
         # design, complete, in L19's place (M19 / M20)
         "applyfull": ("L13", "L5", "L16", "M19"), "putbackfull": ("M20", "L17", "L6", "L14"),
         "apply50": ("L13", "L5", "Q5", "L16", "M19"), "putback50": ("M20", "L17", "Q6", "L6", "L14"),
         # the 5.76K state: K16 / K19 in the place of L16 / L19
         "apply57": ("L13", "L5", "K16", "K19"), "putback57": ("K20", "K17", "L6", "L14", "UC16"),
         "playback": ("P29", "A29", "F29", "R19"), "playback-putback": ("R20", "F30", "A30", "P30")}
APPLY_SETS, PUTBACK_SETS = ("apply", "apply32", "applyfull", "apply50", "apply57"), ("putback", "putback32", "putbackfull", "putback50", "putback57")
TESTS = ("test1", "test2")
EXPECT = {"test1": "the taller sensor window (5952x3876) with the stock output size. Expected: a steady picture on MOVIE and 3840x2160 clips that hold the 3:2 window squeezed.",
          "test2": "diagnostic 1 plus the output size 3840x2560, WITHOUT the encoder step. Expected, and the correct result: a steady picture, and a recording that "
                   "STOPS BY ITSELF AFTER ABOUT A SECOND (the encoder is still set for 2,160 rows)."}
# what the result means and what to run next, said once the diagnostic has run
AFTER = {"test1": ("A steady picture and a clip that records mean the sensor takes the taller window: the first two steps of open gate work on this camera.",),
         "test2": ("A recording that stopped by itself after about a second is the EXPECTED result: the output size took effect and the encoder step is not applied.",
                   "This state is not for recording, and nothing is wrong with the camera.")}
# 2026-12-23: K16 of the kits before 0.7 set the saved scaler unit-count byte to 3 (a6700_run.py, THE SAVED 5.7K SETTING). The 5.76K put back ends with UC16, so
# that it also undoes a camera on which an earlier kit's step was applied; clear-57k-setting is UC16 alone, after the read-only check.
CLEAR57, CLEAR57_FORM = "UC16", "clear-57k-setting"
STEPS[CLEAR57_FORM] = (CLEAR57,)
UNITS_NOTES = ("  NEW FORM, NOT YET RUN ON A CAMERA (kit 0.7, emulated only): the four scaler units now come from one changed instruction in memory, not from a",
               "  setting that the camera saves. If this camera ever had the 5.76K state from a kit before 0.7 (or from the contributor's own kit): run clear_5.7k_setting once",
               "  (README, The saved 5.7K setting).")
CLEAR57_TEXT = ("The 5.76K step of kits before 0.7 (or from the contributor's own kit) set one byte (how many scaler units the camera uses) that the camera SAVES when it is",
                "  switched off. Taking the battery out does not clear it. With it left behind, a mode that runs on fewer scaler units can restart the camera:",
                "  on a tester's FX30, S&Q in HD at 240 fps did.",
                "  This writes that byte back to the camera's own 0, and only if it reads 3. If it is 0 already it says NOTHING TO DO.",
                "  Cold boot first (battery out for 10 seconds) if an open-gate state is applied: a 5.76K state of an earlier kit needs the byte.",
                "  Emulated; THIS STEP HAS NOT RUN ON A CAMERA YET. The same byte set to 0 over USB, then a switch-off with the power switch, cured that FX30",
                "  (17 December 2026).")
CLEAR57_SAVE_STEPS = ["To make it stick (the camera writes this setting to its own storage when it is switched off, and loads it at every start):",
                      "  1. Unplug the USB cable.",
                      "  2. Switch the camera off with the POWER SWITCH. Do not take the battery out to switch it off: the old value would stay saved.",
                      "  3. Wait 10 seconds with the switch at OFF.",
                      "  4. To check: take the battery out for 10 seconds, put it back, switch on, and run this once more. It must say 'nothing to do'."]
RUNNER = HERE / "a6700_run.py"
LISTER = HERE.parent / "CT1_usb_first_contact" / "ct1_stage2_service.py"
STILL = "STILL (the Still/Movie/S&Q dial on the still-camera position)"
MOVIE = "MOVIE (the Still/Movie/S&Q dial on Movie; File Format XAVC HS 4K or XAVC S 4K; 24p, or 25p on PAL)"


RESTARTED = ("If the camera stops or restarts: do NOT switch it off and do NOT take the battery out yet (either can clear its log). Set the dial to the still",
             "  position, replug USB and run dump_info: its last lines say what happened. Then send camera_private. If the camera freezes: take the battery out, there is no other way.")


def say(text=""):
    print(text, flush=True)


def sessions():
    """Saved sessions of this kit, newest first: (folder, manifest)."""
    root = c.PRIVATE_ROOT
    out = []
    if root.is_dir():
        for folder in sorted((p for p in root.iterdir() if p.is_dir() and p.name.startswith("CT6_")), reverse=True):
            try:
                out.append((folder, json.loads((folder / "manifest.json").read_text(encoding="utf8"))))
            except (OSError, ValueError):
                continue
    return out


def last_check():
    """The newest saved read-only check of this kit that fetched a result: (folder name, ready?) or None. A check that stopped before the
    camera answered says nothing and is skipped. A check made with another kit does not count: its header is not this helper's."""
    for folder, man in sessions():
        res = man.get("results", {})
        f = (res.get("ct6", {}).get("result") or {}).get("s3")
        if res.get("which") in ("check", "dump") and f:       # a dump makes every check the check makes, and gives the same verdict
            current = any(v in f.get("header", "") for v in a6700_run.READ_LABELS) and "ILCE-6700 2.00" in f.get("header", "")
            return folder.name, current and bool(f.get("ready")) and not f.get("identity_differs"), f
    return None


def last_result_sha():
    """The SHA-256 of the result the newest session fetched: the runner deletes a result left on the RAM disk only if it has this hash."""
    for _, man in sessions():
        try:
            return man["results"]["ct6"]["result"]["sha256"]
        except (KeyError, TypeError):
            continue
    return None


def usb_state():
    r = subprocess.run([sys.executable, "-I", "-B", str(LISTER), "--list"], capture_output=True, text=True, encoding="utf8", errors="replace", cwd=str(LISTER.parent))
    import re
    m = re.search(r"libusb sees: (\d+) Sony mass-storage device\(s\).*?, (\d+) Sony service device\(s\)", r.stdout)
    if not m:
        return "other"
    return "drive" if int(m.group(1)) == 1 and int(m.group(2)) == 0 else "service" if int(m.group(2)) else "other"


def wait_for_drive(first, timeout=600):
    asked, end = False, time.time() + timeout
    while usb_state() != "drive":
        if not asked:
            say()
            if first:
                say("The camera is not showing as a USB drive. Turn it on with the dial on %s, connect USB (USB Connection Mode: Mass Storage)." % STILL)
            else:
                say(">>> Unplug the USB cable from the camera and plug it in again.")
                say(">>> Do NOT power the camera off or pull the battery: that would leave the steps half done.")
            say("Waiting for the camera (Ctrl+C to stop) ...")
            asked = True
        if time.time() > end:
            return False
        time.sleep(2)
    return True


GONE = 8                                          # seconds in a row without the camera on USB that count as an unplug
AWAY = ("(A camera that restarts by itself leaves USB and comes back too. If that takes %d seconds or more, this goes on before you have unplugged "
        "anything, and the dump says so.)" % GONE)


def wait_for_replug(timeout=900, state=None, clock=time):
    """Wait until the cable was out (no camera on USB for GONE seconds in a row) and the camera shows up as a USB drive again. False on
    timeout. When a session ends, the camera leaves USB by itself and is back as a drive within 1 to 3 seconds: that is not a replug. A camera that
    restarts by itself leaves USB and comes back too; when that takes longer it looks like a replug, and the dump tells the two apart."""
    state = state or usb_state
    end, since, out = clock.time() + timeout, None, False
    while clock.time() <= end:
        seen = state()
        if seen == "other":
            since = clock.time() if since is None else since
            out = out or clock.time() - since >= GONE
        elif seen == "drive" and out:
            return True
        elif since is not None and not out:
            since = None
            say("(The camera is back on USB after a moment. After a session it does that by itself, and a camera that restarts does it too: the closing check will")
            say(" say so. Still waiting: unplug the cable and leave it out while you look.)")
        clock.sleep(1)
    return False


class FakeBus:
    """A clock and a USB bus that play a list of (seconds, state): the offline check of wait_for_replug()."""

    def __init__(self, *script):
        self.now, self.script = 0.0, script

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds

    def state(self):
        end = 0
        for seconds, seen in self.script:
            end += seconds
            if self.now < end:
                return seen
        return self.script[-1][1]


def replug_selftest():
    global say
    keep, said = say, []
    say = lambda text="": said.append(text)
    cases = []
    try:
        own = ((2, "service"), (3, "other"))                  # the end of a session: testers' A1, A1 II and A9 III were away for 0.8 to 3.1 s
        bus = FakeBus(*own, (999, "drive"))
        cases.append((not wait_for_replug(60, bus.state, bus) and len(said) == 2, "the camera's own re-connect after a session is not taken for a replug"))
        bus = FakeBus(*own, (10, "drive"), (20, "other"), (999, "drive"))
        cases.append((wait_for_replug(60, bus.state, bus) and bus.now >= 35, "a real unplug and replug after it is"))
        bus = FakeBus((1, "service"), (30, "other"), (999, "drive"))
        cases.append((wait_for_replug(60, bus.state, bus) and bus.now >= 31, "a cable pulled at once counts too"))
        bus = FakeBus((5, "drive"), (4, "other"), (10, "drive"), (15, "other"), (999, "drive"))
        cases.append((wait_for_replug(60, bus.state, bus) and bus.now >= 34, "a cable out for 4 seconds does not count, the next time does"))
        bus = FakeBus((5, "drive"), (999, "other"))
        cases.append((not wait_for_replug(60, bus.state, bus), "a camera that does not come back ends in the timeout"))
    finally:
        say = keep
    for ok, what in cases:
        say("%s  closing check: %s" % ("PASS" if ok else "FAIL", what))
    if not all(ok for ok, _ in cases):
        raise SystemExit("STOP: the replug check's self-test failed. Nothing was sent to any device.")


def movie_session(test=None):
    """The closing read-only session, taken in movie mode: whether the steps are still in place, the window the sensor is programmed with, the panel
    type, and the crash record of a camera that restarted by itself. True / False: still in place or not; None: not known."""
    say()
    say("=" * 78)
    say("One more session, and it only READS: whether the steps are still in place, the sensor's state in Movie, the memory manager's state and the rear")
    say("panel's type.")
    say(">>> 1. Unplug the USB cable. Leave it out until step 3.")
    say(">>> 2. Set %s." % MOVIE)
    if test:
        say("       Watch the rear screen for ten seconds. Write down: a picture? flashing? does the camera switch itself off and on?")
        say("       If there is a steady picture: press REC, record about five seconds, press REC again.")
        if test == "test2":
            say("       In this diagnostic the recording is EXPECTED to stop by itself after about a second (there is no encoder step). That is the correct result.")
        say("       If the camera restarts by itself: do NOT pull the battery. Wait until it is on again, leave the dial on Movie.")
    else:
        say("       Look at the rear screen for ten seconds and remember what it shows (the whole 3:2 picture? anything wrong?).")
    say(">>> 3. Plug the USB cable in again, still on Movie (after a restart too; choose Mass Storage if the camera asks).")
    say(">>> Do NOT switch the camera off: that may remove the patch.")
    say(AWAY)
    say("Waiting for the unplug and the replug (Ctrl+C to stop; that changes nothing on the camera) ...")
    if not wait_for_replug():
        say("The camera did not come back as a USB drive, so it is not known whether the steps are still in place. Run dump_info to see.")
        return None
    cmd = [sys.executable, "-I", "-B", str(RUNNER), "dump", "--go", "--firmware-shown", FIRMWARE]
    clear = last_result_sha()
    if clear:
        cmd += ["--clear-result", clear]
    rc = subprocess.run(cmd).returncode
    which, f = step_outcome()
    say()
    if rc or which != "dump" or not f:
        say("The read-only session did not finish, so it is not known whether the steps are still in place. Run dump_info to see.")
        return None
    decoded = f.get("decoded") or {}
    for line in a6700_run.movie_notes(decoded):
        say(line)
    in_place = None
    if a6700_run.all_stock(f):
        in_place = False
        say("THE STEPS ARE NOT IN PLACE ANY MORE: the camera has started again since (WHAT THIS SAYS, above). A clip you record now is an ordinary one.")
    elif a6700_run.mixed_state(f):
        in_place = False
        say("ONLY THE ENCODER SIDE IS STILL IN PLACE, the camera core is not: a mixed state (WHAT THIS SAYS, above). Do not record like this.")
    elif a6700_run.site_counts(f)[2]:
        in_place = True
        say("The steps are still in place (WHAT THIS SAYS, above).")
    say(">>> Unplug USB now.")
    return in_place


def step_outcome():
    for _, man in sessions():
        f = man.get("results", {}).get("ct6", {}).get("result", {}).get("s3")
        return (man.get("results", {}).get("which"), f) if f else (None, None)
    return None, None


def stop_hints(k, f):
    """What a step's refusal means, from its result's lines (the same lines in both ways of running)."""
    text = " ".join((f or {}).get("problem_lines", []) + [str((f or {}).get("outcome_line"))])
    if k == "L13" and "nothing is written" in text:
        say("L13 refuses while the movie memory is laid out from the present records: cold boot with the dial on the still position, then apply again.")
    if k in ("Q5", "Q6") and "nothing is written" in text:
        say("Q5 / Q6 are for a PAL camera: on NTSC the 50p drive mode's stored record is not the one the step knows, and nothing is written.")
    if k in ("L5", "T5") and "nothing is written" in text:
        say("L5 (the contributed window) and T5 (the exact 3:2 test window) change the same places: put the other one back first, or cold boot.")
    if k in ("K16", "K19", "L16", "L19", "N19", "M19") and "nothing is written" in text:
        say("The states of apply, apply50 and apply57 cannot be mixed: put the other one back first, or cold boot.")

    if k == CLEAR57:
        say("If it says 'nothing is written': the saved 5.7K setting holds neither 3 nor the camera's own 0, or its surroundings are not as expected.")


# ------------------------------------------------------------ one USB session (one_session.py, 2026-11-29)

NOT_READY_TEXT = b"a6700read a6700read_v1 check for ILCE-6700 2.00; read-only\n== summary\nVERDICT NOT READY (simulated)\n== done\n"


def check_ready(facts):
    """The read-only check as last_check() reads a saved one: this kit's helper, this camera's software, VERDICT READY. (ok, text)"""
    f = facts.get("s3") or {}
    head = f.get("header", "")
    current = any(v in head for v in a6700_run.READ_LABELS) and "ILCE-6700 2.00" in head
    ok = bool(facts.get("header_ok")) and current and bool(f.get("ready")) and not f.get("identity_differs")
    return ok, "%s%s" % (f.get("verdict", "no verdict line"), "" if ok else ": nothing is written unless the read-only check says READY")


def one_session_plan(steps, applying):
    """The read-only check first for a run that writes (nothing is written unless it says READY), then the steps."""
    return (("check",) if applying else ()) + tuple(steps)


def kit_adapter(plan):
    import one_session as osn
    return osn, osn.KitAdapter(a6700_run.R, a6700_run.c, a6700_run, check_ok=check_ready, name="a6700_one_session_%dsteps" % len(plan))


def one_session_selftest(plan):
    """The whole plan as ONE session on the simulated camera (one_session.selftest). Nothing is sent to any device."""
    osn, ad = kit_adapter(plan)
    libs = osn.libraries(plan, ad)
    good, bad = osn.selftest(plan, libs, ad)
    if plan[0] == "check":                                         # this kit's gate: a check that says NOT READY stops before any write
        keep = a6700_run.run_helper
        a6700_run.run_helper = lambda data: (NOT_READY_TEXT, "canned") if a6700_run.WHICH == "check" else keep(data)   # use() puts it in the runner
        try:
            s, sim, stopped = osn.simulate(plan, libs, ad)
        finally:
            a6700_run.run_helper = keep
        writes = [e["name"] for e in s.events if e["kind"] == "service_out"].count("SET_FILE2")
        (good if stopped and writes == 1 else bad).append("the read-only check says NOT READY: the session stops after it, no write step is sent")
    for line in good:
        say("PASS  one session: " + line)
    for line in bad:
        say("FAIL  one session: " + line)
    if bad:
        raise SystemExit("STOP: the one-session self-test failed. Nothing was sent to any device.")
    say("The %d steps in ONE session on the simulated camera: every check passed. Nothing was sent to any device." % len(plan))


def one_session_apply(what, plan, shown, applying):
    """Every step in ONE USB session: one wait for the camera, the read-only check first (a run that writes), no replug. Stops at the first
    step that is not done; a step whose undo did not complete always stops."""
    try:
        ready = wait_for_drive(True)
    except KeyboardInterrupt:
        ready = False
    if not ready:
        say()
        say("STOPPED: the camera did not show up as a USB drive. Nothing was sent.")
        raise SystemExit(1)
    osn, ad = kit_adapter(plan)
    libs = osn.libraries(plan, ad)
    say()
    say("All %d steps in ONE USB connection (no replug)%s. Each library is the pinned one; the session stops at the first step that is not"
        % (len(plan), ", the read-only check first" if plan[0] == "check" else ""))
    say("done. Before it, the whole plan runs on the simulated camera, and each library passes its own refusals and self-test.")
    import platform
    res = osn.run_live(plan, libs, ad, shown, first_clear=last_result_sha(),
                       record={"which": "one_session", "model": a6700_run.MODEL, "what": what,
                               "pc": {"platform": platform.platform(), "python": sys.version.split()[0]}})
    rec = res.get("one_session") or {}
    for n, e in enumerate(rec.get("steps", []), 1):
        say("Step %d (%s): %s." % (n, e.get("step"), e.get("text")))
    if rec.get("done") == len(plan):
        return
    n = rec.get("stopped_at")
    say()
    say("STOPPED %s: %s." % ("at step %d (%s)" % (n, plan[n - 1]) if n else "before the first step", res.get("one_session_stop") or "see the lines above"))
    last = (rec.get("steps") or [{}])[-1]
    checked = plan[0] == "check" and rec.get("done", 0) >= 1
    written = rec.get("done", 0) - (1 if checked else 0)          # write steps that passed
    if plan[0] == "check" and not checked:
        say("The read-only check did not say READY (or did not finish): NOTHING WAS WRITTEN. Its lines are above.")
        say("Start from a cold boot (battery out for 10 seconds) with the dial on %s, and run this again." % STILL)
        say("(If an open-gate state of this kit is applied in this power-on, the check says NOT READY: put it back, or pull the battery, first.)")
    else:
        if what == CLEAR57_FORM:
            say("The saved 5.7K setting was not cleared.")
        elif written == 0:
            say("No step of this run was %s. To be sure of the camera's state: cold boot it (battery out for 10 seconds)." % ("applied" if applying else "put back"))
        else:
            say("Steps before it are %s, the rest are not. To be sure of the camera's state: cold boot it (battery out for 10 seconds)."
                % ("applied" if applying else "put back"))
            say("If the camera does not take a second library in one session, run this again after a cold boot with --replug.")
        stop_hints(last.get("step"), ((last.get("ct6") or {}).get("result") or {}).get("s3"))
        say("If the camera restarted by itself: plug USB in and run dump_info BEFORE you switch it off or take the battery out. Either can clear the camera's log.")
    ct6 = last.get("ct6") or {}
    if ct6.get("library_sent") and ct6.get("library_on_camera_after") is not False:
        say("This step's library may still be on the camera's service partition (a cold boot does not remove it). It is not loaded again")
        say("  by itself, and the next run of any launcher of this kit deletes it before doing anything else.")
    say("Please send the newest folders in camera_private.")
    raise SystemExit(1)


CREDIT = ["%s %s (build %s) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern" % (c.KIT_NAME, c.KIT_VERSION, c.KIT_BUILD),
          "GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk."]


def main():
    for line in CREDIT:                                                     # Appropriate Legal Notices (GPL-3.0 section 0; NOTICE term 1b)
        say(line)
    say()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=sorted(STEPS))
    ap.add_argument("--dry-run", action="store_true", help="show the steps and what each would send; nothing is sent")
    ap.add_argument("--no-screen", action="store_true", help="with an apply or putback: without the screen step")
    ap.add_argument("--selftest", action="store_true", help="each step's self-test on the simulated camera, and the whole run as ONE simulated session; nothing is sent")
    ap.add_argument("--replug", action="store_true", help="the old way: each step in its own USB session, with an unplug and replug in between "
                                                          "(and the newest saved check_readonly must say READY first)")
    ap.add_argument("--movie-check", action="store_true", help="after an apply, screen or a test: end with the read-only dump on MOVIE (a second connection)")
    ap.add_argument("--no-movie-session", action="store_true", help="without the closing read-only session: the default since 2026-11-29 (kept for old launchers)")
    ap.add_argument("--no-meta", action="store_true", help="with apply or apply50: the encoder step without the MP4 header sizes (N19); the headers keep saying 3840x2160")
    a = ap.parse_args()
    if a.movie_check and a.no_movie_session:
        raise SystemExit("--movie-check and --no-movie-session say opposite things. Nothing was sent.")
    if a.what == CLEAR57_FORM and (a.replug or a.movie_check):
        raise SystemExit("%s goes in one USB session: leave out --replug and --movie-check. Nothing was sent." % a.what)
    steps = STEPS[a.what]
    if a.no_screen and a.what not in APPLY_SETS + PUTBACK_SETS:
        raise SystemExit("--no-screen goes with apply, apply32, applyfull, apply50, apply57 or their putbacks. Nothing was sent.")
    if a.no_meta and a.what not in ("apply", "apply32", "apply50"):
        raise SystemExit("--no-meta goes with apply, apply32 or apply50 (the put back L20 puts back either encoder step). Nothing was sent.")
    if a.no_meta:
        steps = tuple("N19" if k == "L19" else k for k in steps)
    if not a.no_screen:
        if a.what in APPLY_SETS:
            steps = steps + STEPS["screen"]
        elif a.what in PUTBACK_SETS:
            steps = STEPS["screen-putback"] + steps
    applying = a.what in APPLY_SETS + ("screen", "playback", "si") + TESTS
    closing = a.what in APPLY_SETS + ("screen",) + TESTS
    for k in steps:                                  # every library must be the pinned one before anything starts
        name, sha, _ = a6700_run.WRITE_STEPS[k]
        p = a6700_run.S3 / name
        if not p.is_file() or c.sha256(p.read_bytes()) != sha:
            raise SystemExit("%s is missing or is not the pinned build. Nothing was sent." % name)
    movie = closing and a.movie_check
    plan = one_session_plan(steps, applying or a.what == CLEAR57_FORM)
    say("A6700 2.00, %s: %d steps, %s" % (a.what, len(steps), "one USB session per step, with a replug in between" if a.replug else
                                           "all in ONE USB session" + (", after the read-only check in the same session" if plan[0] == "check" else "")))
    if not a.replug and plan[0] == "check":
        say("  0. check  %s  (library %s...)" % ("the read-only check: nothing is written unless it says VERDICT READY", a6700_run.PINS["check"][1][:16]))
    for n, k in enumerate(steps, 1):
        say("  %d. %s  %s  (library %s...)" % (n, k, a6700_run.WRITE_STEPS[k][2], a6700_run.WRITE_STEPS[k][1][:16]))
    if movie:
        say("  then one read-only session (dump) on MOVIE: whether the steps are still in place, the sensor's window and the panel type. Nothing is written in it.")
    elif a.movie_check:
        say("  (--movie-check goes with an apply, screen or a test: there is no closing session after %s)" % a.what)
    if a.dry_run or a.selftest:
        mode = "--selftest" if a.selftest else "--dry-run"
        for k in (plan if not a.replug else steps):
            say()
            say("--- %s, %s:" % (k, "its self-test on the simulated camera" if a.selftest else "what the session would send"))
            r = subprocess.run([sys.executable, "-I", "-B", str(RUNNER), k, mode], capture_output=True, text=True, encoding="utf8", errors="replace")
            out = (r.stdout.rstrip() or r.stderr.rstrip()).splitlines()
            say("\n".join(out[-4:] if a.selftest else out))
            if r.returncode or (a.selftest and not any("all checks passed" in x for x in out)):
                raise SystemExit("STOP: %s's %s failed:\n%s" % (k, mode, (r.stderr or r.stdout)[-1200:]))
        if not a.replug:
            say()
            one_session_selftest(plan)
        if movie:
            replug_selftest()
        say()
        say("Self-test only: nothing was sent to any device." if a.selftest else "Dry run only: nothing was sent to any device.")
        return
    chk = last_check()
    if a.replug and applying and (chk is None or not chk[1]):     # in one session the check runs first in the same connection instead
        raise SystemExit("The newest saved read-only check of this kit %s. Run check_readonly first and get VERDICT READY. Nothing was sent."
                         % ("does not exist" if chk is None else "(%s) does not say READY" % chk[0]))
    say()
    say("This WRITES into the running camera's memory (not its firmware%s)." % (", not its settings" if CLEAR57 not in steps else ""))
    if CLEAR57 in steps and a.what != CLEAR57_FORM:
        say("  Its last step (UC16) looks at one setting that the camera saves, which the 5.76K step of kits before 0.7 left at 3, and puts it back to 0.")
    say("NOT YET RUN ON AN A6700 by this project. The kit carries a contributor's port, whose author reports that it works on an A6700 2.00;")
    say("  every site was compared with the 2.00 update's files and each step was emulated, but these libraries have not run on a camera.")
    say("  A restart is possible and harmless (the patch is gone after it). Each step writes nothing unless its bytes are exactly the stock bytes.")
    if a.what == CLEAR57_FORM:
        for line in CLEAR57_TEXT:
            say(line)
    elif a.what in TESTS:
        say("This is DIAGNOSTIC %s (%s), NOT A STATE TO SHOOT WITH: it applies only the first steps of open gate, to show which step a camera" % (a.what[-1], " + ".join(steps)))
        say("  does not take. For open gate itself use open_gate_apply. What it does: %s" % EXPECT[a.what])
    elif a.what == "apply50":
        say("apply50 is for a camera set to PAL: step Q5 changes the 50p drive mode and writes nothing on an NTSC camera (the run then stops at Q5).")
        say("  It is the state the contributor's kit applies (its complete encoder design, M19). It cannot follow apply: put that back first, or cold boot.")
    elif a.what == "apply32":
        say("apply32 is a TEST of this project's own: the open-gate state with the exact 3:2 sensor window (5952x3968 from row 94) in the place of the")
        say("  contributed one (5952x3876 from row 214). Expected: the same as apply, with a picture that is not 2.4 % too tall, and 2.4 % more field of view in height.")
        say("  Nobody has run this window on an A6700, and the FX30 kit that uses it has not run either. If the picture is broken, black or the camera")
        say("  restarts: that is the result we need. Do not pull the battery first; follow the lines at the end.")
    elif a.what == "applyfull":
        say("applyfull is the 4K state with the contributed encoder design (M19) in the place of this project's (L19): 24p or 25p in XAVC HS, S and S-I.")
        say("  It cannot follow apply: put that back first, or cold boot. On a PAL camera 50p needs apply50 instead (its sensor step Q5).")
    elif a.what == "si":
        say("The S-I step follows apply (the 4K open-gate state): XAVC S-I 4K at 24p, or 25p on PAL. Put it back (si-putback) before putback.")
    elif a.what == "apply57":
        say("apply57 is the 5.76K state (5760x3840 files at 24p, or 25p on PAL). It cannot follow apply: put that back first, or cold boot.")
        say("  5.76K clips do not play in the camera: do NOT open playback while it is applied (the contributor reports a freeze that needs the battery out).")
        say("  The contributor recommends XAVC S-I 4K for it: long-GOP formats may drop frames.")
        for line in UNITS_NOTES:
            say(line)
    elif a.what == "playback":
        say("The playback steps follow apply or apply50 (a 4K open-gate state). Three of them change instructions of av-cam.bin in memory.")
    elif not applying:
        say("It has to follow the matching apply of this kit.")
    if a.what == CLEAR57_FORM:
        say("KEEP THE CAMERA SWITCHED ON from now until the script says it is finished.")
    else:
        say("A cold boot (battery out for 10 seconds) returns the camera to stock. The power switch alone does not: on an A6700 it left a mixed state.")
        say("So KEEP THE CAMERA SWITCHED ON from now until the script says it is finished.")
    if a.what in APPLY_SETS + TESTS:
        say("Before you go on: the dial on %s, a charged battery," % STILL)
        say("and a camera that was cold booted and has not been on Movie or S&Q since. (If it starts on Movie: set the dial to the still position,")
        say("pull the battery for 10 seconds, put it back and switch on.) Step L13 changes the memory manager and needs that state.")
        say("(If the open-gate state is already applied in this power-on, its steps will say NOTHING TO DO: that is fine.)")
    else:
        say("Before you go on: a charged battery, and the dial on %s." % STILL)
    if input("Firmware version in the camera's menu: ").strip() != FIRMWARE:
        raise SystemExit("Not %s. Nothing was sent." % FIRMWARE)
    if input("Type YES to write to the camera's memory: ").strip() != "YES":
        raise SystemExit("Not confirmed. Nothing was sent.")
    if not a.replug:
        one_session_apply(a.what, plan, FIRMWARE, applying)
    for n, k in enumerate(steps if a.replug else (), 1):
        if not wait_for_drive(n == 1):
            raise SystemExit("The camera did not show up as a USB drive. Stopped before step %d (%s)." % (n, k))
        say()
        say("=" * 78)
        say("Step %d of %d: %s, %s" % (n, len(steps), k, a6700_run.WRITE_STEPS[k][2]))
        cmd = [sys.executable, "-I", "-B", str(RUNNER), k, "--go", "--writes-memory", "--firmware-shown", FIRMWARE]
        clear = last_result_sha()
        if clear:
            cmd += ["--clear-result", clear]
        rc = subprocess.run(cmd).returncode
        which, f = step_outcome()
        if rc or which != k or not f or not f.get("ok"):
            say()
            say("STOPPED at step %d (%s): %s" % (n, k, "the session did not finish" if rc or which != k or not f else "outcome " + f["outcome"]))
            say("Steps before it are %s. To be sure of the camera's state: cold boot it (battery out for 10 seconds)." % ("applied" if applying else "put back"))
            stop_hints(k, f)
            say("If the camera restarted by itself: plug USB in and run dump_info BEFORE you switch it off or take the battery out. Either can clear the camera's log.")
            say("Please send the newest folders in camera_private.")
            raise SystemExit(1)
    say()
    say("All %d steps passed (%s)." % (len(steps), a.what))
    if applying:
        say("DONE means that every place was written, and read back from the camera, in this USB session. It holds until the camera restarts. A camera can")
        say("  restart by itself, and that is easy to miss: the screen goes dark for a moment and the camera is on again. Then the steps are gone: its next")
        say("  clip is an ordinary one, and dump_info says so.")
    if a.what == CLEAR57_FORM:
        say("The setting is at the camera's own value in memory (if UC16 said NOTHING TO DO, it was there already).")
        for line in CLEAR57_SAVE_STEPS:
            say(line)
        return
    if CLEAR57 in steps:
        say("The last step (UC16) looked at the saved 5.7K setting. If it wrote (DONE, not NOTHING TO DO), the change must still be saved by the camera:")
        for line in CLEAR57_SAVE_STEPS[1:4]:
            say(line)
    if a.what in ("apply", "apply32", "applyfull", "apply50"):
        if a.no_meta:
            say("The files' MP4 headers say 3840x2160 (--no-meta): editors may open them squeezed; a remux to 3840x2560 fixes that.")
        else:
            say("The files' MP4 headers (tkhd, stsd, Sony's PROF) now say 3840x2560: editors should open them at 3:2 without a remux.")
        say("In-camera playback of these clips needs the playback steps (playback_fix_apply). Without them: if a clip says 'Unable to display',")
        say("  do NOT try again (on an FX3 a retry froze the camera); check the clips on a computer.")
    if a.what == "apply57":
        say("The files are 5760x3840. They do not play in the camera: check them on a computer. Do not open playback while this is applied.")
    if a.what == "playback":
        say("Playback: open one 3840x2560 clip in the camera. If it says 'Unable to display', do NOT try again; run dump_info and send camera_private.")
    if "S16" in steps:
        say("The screen step: on Movie the 3:2 rear screen should now be filled with the whole picture at its true shape. A circle should look round.")
        say("  While it is applied every 16:9 picture is shown stretched to 3:2 (other movie formats look wrong on the rear screen).")
        say("  Please report whether the focus and tracking frames sit on the subject, and what the viewfinder shows.")
    if applying and not closing:
        for line in RESTARTED:
            say(line)
    if closing:
        in_place = None
        if not movie:
            say(">>> Unplug USB and set %s. Look at the rear screen." % MOVIE)
            say(">>> Then plug USB in again, still on Movie, and run dump_info BEFORE you switch the camera off or take the battery out: its last lines")
            say("    say whether the steps are still in place, or whether the camera restarted by itself.")
        else:
            in_place = movie_session(a.what if a.what in TESTS else None)
        say()
        if a.what in TESTS:
            if in_place is False:
                say("The steps were gone when the camera was read, so this diagnostic says nothing about them in place. If the camera restarted by itself, that is")
                say("  its result: the camera does not take these steps in this setup. If you switched it off or took the battery out: run the diagnostic again.")
            else:
                for line in AFTER[a.what]:
                    say(line)
                say("NEXT, for open gate itself: battery out for 10 seconds, switch on with the dial on the still position, and run open_gate_apply.")
            say("Please send the newest folders in camera_private, and what the screen did on Movie: a picture (which shape?), flashing,")
            say("  a restart? If it recorded: the clip's properties (size, frame rate), or the clip. To return to stock: battery out for 10 seconds.")
            return
        if in_place is False:
            say("Please send the newest folders in camera_private: the last one holds what was read just now. To try again: battery out for 10 seconds, switch on")
            say("  with the dial on the still position, and run this once more.")
            return
        say({"applyfull": "Use only the 4K formats (XAVC HS, S or S-I) at 24p (25p on PAL) while it is applied: other frame rates are not set up and fail. "
                          "On PAL do NOT record 50p: without the 50p sensor step its picture is a 16:9 read-out stretched to 3:2.",
             "apply50": "Use only the 4K formats (XAVC HS, S or S-I) at 25p or 50p while it is applied: other frame rates are not set up and fail.",
             "apply57": "Use only the 4K formats at 24p (25p on PAL) while it is applied (XAVC S-I 4K recommended): other frame rates are not set up and fail."}
            .get(a.what, "Use only XAVC HS 4K or XAVC S 4K at 24p (25p on PAL) while it is applied (XAVC S-I 4K after the S-I step): other formats and frame rates are not set up and fail."))
        for line in RESTARTED:
            say(line)
        say("To return to stock: battery out for 10 seconds.")


if __name__ == "__main__":
    main()
