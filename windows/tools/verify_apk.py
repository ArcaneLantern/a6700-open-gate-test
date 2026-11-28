"""Check android/A6700-OpenGate.apk against this repository. Reads only; needs no camera and no packages.

  python verify_apk.py [path/to/A6700-OpenGate.apk]

  1. the APK's SHA-256 is the one README.md publishes ("APK SHA-256: `...`")
  2. every kit file the app carries (assets/payload.zip) is byte for byte the file of the same name in windows/tools (or, for a
     file fixed after the app was built, the earlier version named by its hash in OLDER_IN_APK), and every file in
     windows/tools is in the app, apart from the two offline checks added after the app was built
  3. every kit file the app carries is listed with that hash in its own payload_manifest.json

This proves the APK, README.md and windows/tools agree with each other, not who built the APK. The app's own Python
(og_a6700, og_android and its usb/Cryptodome stand-ins, assets/chaquopy/app.imy) and its Java code ship compiled, without
source in this repository; they are listed, not checked.
"""
import hashlib
import io
import json
import re
import sys
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APK = ROOT / "android" / "A6700-OpenGate.apk"
NOT_IN_APK = {"tools/selftest_all.py", "tools/verify_apk.py"}
OS_LITTER = {"Thumbs.db", "desktop.ini"}
# Fixed in windows/tools after app 0.2 was built: the app must still carry exactly the earlier file, by this hash.
OLDER_IN_APK = {
    "tools/camera_tests/CT1_usb_first_contact/ct1_common.py": "1f7b2a6552487ad83f7b49fae551e3d4ef2fe5efc1f79a573967134b86dabcd1",
    "tools/camera_tests/CT6_memory_read_check/a6700_apply.py": "9b3eded75d35ebbe8a89ef49584e3e91953b08b19ba7c65fb90a24ff5cf42811",
    "tools/camera_tests/CT6_memory_read_check/a6700_run.py": "40809f190692df08f859fd189b7d1cacd6361120df255527bf6640557b54286a",
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def published_sha256():
    m = re.search(r"APK SHA-256: `([0-9a-f]{64})`", (ROOT / "README.md").read_text(encoding="utf8"))
    return m.group(1) if m else None


def verify(apk_path):
    problems = []
    try:
        return check(apk_path, problems)
    except (OSError, EOFError, RuntimeError, zipfile.BadZipFile, zlib.error, KeyError, ValueError, TypeError, AttributeError) as e:
        return 0, [], problems + [f"not an APK of this kit: {e!r}"]


def check(apk_path, problems):
    data = apk_path.read_bytes()
    actual, published = sha256(data), published_sha256()
    if actual != published:
        problems.append(f"APK SHA-256 is {actual}, README.md publishes {published}")
    with zipfile.ZipFile(io.BytesIO(data)) as apk:
        payload = zipfile.ZipFile(io.BytesIO(apk.read("assets/payload.zip")))
        compiled = [n for n in zipfile.ZipFile(io.BytesIO(apk.read("assets/chaquopy/app.imy"))).namelist() if n.endswith(".pyc")]
        compiled += [n for n in apk.namelist() if n.endswith(".dex")]
    manifest = json.loads(payload.read("payload_manifest.json"))["files"]
    tools = ROOT / "windows" / "tools"
    # Names Python cannot import (dot paths, backups, logs) are local litter; a stray .py or .pyc outside __pycache__ is not.
    here = {"tools/" + r.as_posix(): p for p in tools.rglob("*") for r in [p.relative_to(tools)]
            if p.is_file() and "__pycache__" not in r.parts and not any(x.startswith(".") for x in r.parts)
            and p.name not in OS_LITTER and not p.name.endswith("~") and p.suffix not in (".log", ".tmp", ".swp")}
    kit = [n for n in payload.namelist() if not n.endswith("/") and n != "payload_manifest.json"]
    if len(kit) != len(set(kit)):
        problems.append("the payload names a file more than once")
    for name in sorted(set(kit) | set(manifest)):
        if name not in kit:
            problems.append(f"{name}: in payload_manifest.json but not in the payload")
            continue
        body = payload.read(name)
        if name not in here:
            problems.append(f"{name}: no such file in windows/tools")
        elif name in OLDER_IN_APK:
            if sha256(body) != OLDER_IN_APK[name]:
                problems.append(f"{name}: not the earlier version this APK was built with")
            elif here[name].read_bytes() == body:
                problems.append(f"{name}: windows/tools holds the APK's copy again; remove it from OLDER_IN_APK")
        elif here[name].read_bytes() != body:
            problems.append(f"{name}: differs from windows/{name}")
        if manifest.get(name) != sha256(body):
            problems.append(f"{name}: hash differs from payload_manifest.json")
    problems += [f"{name}: in windows/tools but not in the APK" for name in sorted(set(here) - set(kit) - NOT_IN_APK)]
    return len(kit), compiled, problems


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else APK
    count, compiled, problems = verify(path)
    print(f"{path.name}: {count} kit files compared with windows/tools")
    print("Shipped compiled, no source here (not checked): " + ", ".join(compiled))
    for p in problems:
        print("MISMATCH  " + p)
    print("VERDICT MISMATCH" if problems else "VERDICT MATCH")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
