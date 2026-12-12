"""writesoff.py OUT BLOB [CARD]: record 60 s with the movie card writes switched off in RAM (usb-tools-2, card in).

The camera probe of ENCODER-NO-CARD.md section 4. Nothing is flashed; switching the camera off undoes it.
BLOB is P1.BIN from ``noblob.py`` (target ``movie-writes-off-1`` in data/cam/allow.json); a copy named EPM2RAM.BIN
must be in the card's root. CARD is the card's mount point (on macOS found by itself: the volume under /Volumes that holds DCIM).

The camera must be freshly switched on, with no movie recorded or played since: ``file memload`` does not clear the
instruction cache (it reads the card into the uncached alias), so it may patch only code that has not run.

1. With the card mounted on the computer: notes its free bytes and its MOV files, checks EPM2RAM.BIN against BLOB,
   then unmounts it.
2. Through the guard (camshell.Guard, the pinned target): ``file cd /``, ``file memload EPM2RAM.BIN 7e6d70a0 512``.
3. Reads the 512 bytes back through ``peek`` (0xBE6D70A0); stops before any key press unless they equal BLOB.
4. Starts live view, presses the movie button as ``camera live --source h264`` does (camh264.recording: only once
   live view runs, the stop press whatever happens), and for 60 s samples every 5 s: the recorder's frame count
   (0x605B1D7C), its limit (0x605B1D44), the stream's pool word (0x605B25A4), the QT_FILE and MOV_FILE file handles
   (0x605B1304, 0x605B2204) and ``sdk api F20 2`` (card being written); at 30 s it checks that the stream changes.
5. After the session: waits up to 60 s for the card to mount again, then notes its free bytes and MOV files.

Writes OUT/writesoff.json and prints a verdict per question. Research code.
"""

import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from epm2mod import camh264, camlive, camshell

ROOT = Path(__file__).resolve().parents[3]
ADDRESS, LENGTH, UNCACHED = 0x7E6D70A0, 512, 0xBE6D70A0
WORDS = {
    "frames": 0xA05B1D7C,
    "limit": 0xA05B1D44,
    "pool89": 0xA05B25A4,
    "qt_file": 0xA05B1304,
    "mov_file": 0xA05B2204,
}
SECONDS, EVERY = 60, 5


def camera_volume() -> Path | None:
    """On macOS, mount the camera's card (the disk whose media name is E-PM2) and return its mount point."""
    listing = subprocess.run(
        ["diskutil", "list", "external", "physical"], capture_output=True, text=True
    ).stdout
    for disk in re.findall(r"^(/dev/disk\d+) ", listing, re.M):
        info = subprocess.run(["diskutil", "info", disk], capture_output=True, text=True).stdout
        if re.search(r"Device / Media Name:\s+E-PM2\s*$", info, re.M):
            part = disk + "s1"
            subprocess.run(["diskutil", "mount", part], capture_output=True)
            time.sleep(2)
            point = re.search(
                r"Mount Point:\s+(\S.*)$",
                subprocess.run(["diskutil", "info", part], capture_output=True, text=True).stdout,
                re.M,
            )
            return Path(point.group(1)) if point else None
    return None


def card_mount(given: str | None) -> Path | None:
    """The card's mount point: CARD, or on macOS the camera's own card, mounted here if the helper unmounted it."""
    if given:
        return Path(given) if Path(given, "DCIM").is_dir() else None
    if sys.platform == "darwin":
        return camera_volume()
    return None


def card_state(mount: Path) -> dict[str, Any]:
    """Free bytes and every MOV file with its size."""
    movs = {
        str(p.relative_to(mount)): p.stat().st_size
        for p in sorted(mount.glob("DCIM/*/*.MOV"))
    }
    return {"free": shutil.disk_usage(mount).free, "movs": movs}


def unmount(mount: Path) -> None:
    """Give the card's disk to the camera (macOS diskutil, Linux udisksctl)."""
    if sys.platform == "darwin":
        subprocess.run(["diskutil", "unmount", str(mount)], capture_output=True)
        return
    device = subprocess.run(
        ["findmnt", "-no", "SOURCE", str(mount)], capture_output=True, text=True
    ).stdout.strip()
    if device:
        subprocess.run(["udisksctl", "unmount", "-b", device], capture_output=True)


def main(out: Path, blob_path: Path, given: str | None) -> int:
    """Run the probe; 0 when every step ran (the verdicts are printed), 2 when a precondition fails."""
    out.mkdir(parents=True, exist_ok=True)
    blob = blob_path.read_bytes()
    allow = camshell.AllowList.load(
        json.loads((ROOT / "data/cam/allow.json").read_text())
    )
    target = camshell.ram_target(blob, allow.ram_targets)
    if (target.name, target.address, target.length) != (
        "movie-writes-off-1",
        ADDRESS,
        LENGTH,
    ):
        print(f"BLOB is pinned as {target.name}, not movie-writes-off-1: nothing sent")
        return 2
    record: dict[str, Any] = {"blob_sha256": hashlib.sha256(blob).hexdigest()}

    mount = card_mount(given)
    if mount is None:
        print("the card is not mounted on this computer: mount it (or give CARD), then run again")
        return 2
    if Path(mount, "EPM2RAM.BIN").read_bytes() != blob:
        print(f"{mount}/EPM2RAM.BIN is not a copy of {blob_path}: nothing sent")
        return 2
    record["before"] = card_state(mount)
    print(f"card before: {record['before']['free']} bytes free, {len(record['before']['movs'])} MOV files")
    unmount(mount)

    session, close = camshell.open_camera()
    guard = camshell.Guard(allow, ram=target)

    def send(line: str) -> str:
        """Send one shell line through the guard, as `epm2mod camera run` does."""
        why = guard.check(line)
        if why:
            raise SystemExit(f"refused: {line}: {why}")
        answer = session.run(line)
        guard.learn(line, answer)
        print(f"> {line}\n{answer.strip()}")
        return answer

    try:
        if "status = 0x0000" not in send("file cd /") + send(
            f"file memload EPM2RAM.BIN {ADDRESS:08x} {LENGTH}"
        ):
            print("memload did not answer status = 0x0000: switch the camera off and on; nothing else sent")
            return 2
        live = camlive.LiveSession(session.wrap)
        back = live.peek(UNCACHED, LENGTH)
        record["readback_equal"] = back == blob
        print(f"read back through peek: {'EQUAL' if back == blob else 'DIFFER'}")
        if back != blob:
            print("the patch is not in RAM: switch the camera off and on; no key was pressed")
            return 2
        print(camlive.start_shooting(live))
        samples: list[dict[str, Any]] = []
        with camh264.recording(session, live) as base:
            record["ring_base"] = base
            start = time.monotonic()
            while (elapsed := time.monotonic() - start) < SECONDS:
                sample: dict[str, Any] = {"t": round(elapsed, 1)}
                for name, word in WORDS.items():
                    sample[name] = struct.unpack("<I", live.peek(word, 4))[0]
                sample["writing"] = send("sdk api F20 2").strip().splitlines()[-1]
                if not record.get("stream_changes") and elapsed >= SECONDS / 2:
                    record["stream_changes"] = camh264.encoder_writes(live, base)
                samples.append(sample)
                print(json.dumps(sample))
                time.sleep(max(0.0, EVERY - (time.monotonic() - start - elapsed)))
        record["samples"] = samples
    finally:
        close()

    for _ in range(60):  # the computer mounts the card again after the session
        time.sleep(1)
        mount = card_mount(given)
        if mount is not None:
            break
    if mount is not None:
        record["after"] = card_state(mount)
    (out / "writesoff.json").write_text(json.dumps(record, indent=1))

    frames = [s["frames"] for s in record.get("samples", [])]
    print(f"encoder: frame count {frames[:1]} -> {frames[-1:]}, stream changes at 30 s: {record.get('stream_changes')}")
    print(f"MOV_FILE handle stayed 0 (second writer unused for MOV): {all(s['mov_file'] == 0 for s in record['samples'])}")
    if "after" in record:
        new = {k: v for k, v in record["after"]["movs"].items() if k not in record["before"]["movs"]}
        print(f"free bytes before {record['before']['free']}, after {record['after']['free']}, "
              f"difference {record['before']['free'] - record['after']['free']}")
        print(f"new MOV files and sizes: {new}")
    else:
        print("the card did not mount again within 60 s: mount it and compare by hand with OUT/writesoff.json")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else None))
