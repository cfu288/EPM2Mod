"""stage1check.py STEP OUT [MINUTES]: the camera runs of the stage 1 test plan (docs/release-tests/usb-tools-3.md).

    uv run python experiments/2026-12-11-usb-live-view/scripts/stage1check.py session OUT 12
    uv run python experiments/2026-12-11-usb-live-view/scripts/stage1check.py unplug OUT 4
    uv run python experiments/2026-12-11-usb-live-view/scripts/stage1check.py hour OUT 62
    uv run python experiments/2026-12-11-usb-live-view/scripts/stage1check.py start OUT
    uv run python experiments/2026-12-11-usb-live-view/scripts/stage1check.py handmovie OUT [battery]
    uv run python experiments/2026-12-11-usb-live-view/scripts/stage1check.py session OUT 3 --fake  # no camera
    uv run python experiments/2026-12-11-usb-live-view/scripts/stage1check.py mtp OUT 2    # macOS, USB mode MTP
    uv run python experiments/2026-12-11-usb-live-view/scripts/stage1check.py tether OUT   # macOS, USB mode MTP

Linux, camera in USB mode Storage on this computer, firmware usb-tools-3. Each step writes OUT/STEP-*.{json,log} and
prints one PASS or FAIL line per criterion; the exit status is the number of FAILs.

- session: card state and settings snapshot; `camera live --report` for MINUTES with the delay page open for the
  first 40 s (the camera faces this computer's screen); at 2 min the controls (white balance, exposure compensation,
  focus, one photo, the values put back); then Ctrl-C (SIGINT); snapshot and card state again. Q1, L1, D1, D2, C1, F1.
- unplug: `camera live` for MINUTES; the owner pulls the cable when the line says so and plugs it back 10 s later.
  F1: the link loss is seen, frames come again, the old recording is stopped, the card stays as it was.
- hour: `camera live --report` for MINUTES on mains power; R1.
- mtp: on macOS with the camera in USB mode MTP (no root): one session of MINUTES (default 2) through ImageCaptureCore,
  with the controls and a photo at 1 min; the card is listed through PTP before and after. live op, Q1, R1, C1, D1,
  D2, F1.
- tether: on macOS in USB mode MTP: `camera tether OUT/tether-stream` beside a running `camera live`, one photo
  from the computer and one with the shutter button (the owner presses it when the line says so); then the same with
  `camera tether OUT/tether-alone` and no stream. T1, T2, T3, T4 (with Q1 and R1 of the stream outside the photos'
  pauses). Each file line says which sign found the photo (event, item or list): that answers whether the camera
  sends ObjectAdded and whether its object list grows.
- start: `camera live` once as the camera is (for F2 with the card out, or USB Mode Auto); prints its one line.
- handmovie: a 30 s session, then the owner pulls the cable (or, with `battery`, the battery) without Ctrl-C; with no
  computer attached the owner records 10 s with the movie button and plugs the cable in again. D3: that movie has
  data on the card.

Research code: it drives the production command and judges its report.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
CLI = [sys.executable, "-m", "epm2mod"]  # no uv wrapper between the signal and the command
PORT = 8484
FAILS: list[str] = []
#: With --fake: the folder that stands for the card (fakecam.py writes its movies and photos there).
FAKE: list[Path] = []


def verdict(name: str, passed: bool | None, text: str) -> None:
    """Print one criterion's line; None is SKIP (the run could not judge it, with the reason)."""
    print(f"{'SKIP' if passed is None else 'PASS' if passed else 'FAIL'} {name}: {text}", flush=True)
    if passed is False:
        FAILS.append(name)


def raw_usage(device: str) -> dict[str, Any]:
    """The FAT clusters of every file and folder (fatcount.py), or the reason they could not be read."""
    sys.path.insert(0, str(HERE))
    import fatcount

    try:
        return fatcount.device_usage(device)
    except (OSError, ValueError) as error:
        return {"error": f"{device}: {error}"}


def card_device() -> str | None:
    """The camera card's partition (the USB disk whose vendor is OLYMPUS)."""
    out = json.loads(subprocess.run(["lsblk", "-J", "-o", "NAME,VENDOR,MODEL,TYPE"], capture_output=True,
                                    text=True).stdout or "{}")
    for disk in out.get("blockdevices", []):
        if "OLYMPUS" in (disk.get("vendor") or "").upper() or "E-PM2" in (disk.get("model") or ""):
            parts = disk.get("children") or [disk]
            return "/dev/" + parts[0]["name"]
    return None


def mac_card_point() -> tuple[Path, str] | None:
    """macOS: mount the camera's card (the USB disk whose media name is E-PM2) and return its mount point."""
    listing = subprocess.run(["diskutil", "list", "external", "physical"], capture_output=True, text=True).stdout
    for disk in re.findall(r"^(/dev/disk\d+) ", listing, re.M):
        info = subprocess.run(["diskutil", "info", disk], capture_output=True, text=True).stdout
        if re.search(r"Device / Media Name:\s+E-PM2\s*$", info, re.M):
            part = disk + "s1"
            subprocess.run(["diskutil", "mount", part], capture_output=True)
            time.sleep(2)
            found = re.search(r"Mount Point:\s+(\S.*)$",
                              subprocess.run(["diskutil", "info", part], capture_output=True, text=True).stdout, re.M)
            return (Path(found.group(1)), "/dev/r" + part[5:]) if found else None
    return None


def card_state() -> dict[str, Any]:
    """Mount the card, list every file (path and size) and the free bytes, unmount it, then read the FAT."""
    if FAKE:
        point = FAKE[0]
        point.mkdir(parents=True, exist_ok=True)
        files = {str(p.relative_to(point)): p.stat().st_size for p in sorted(point.rglob("*")) if p.is_file()}
        return {"free": shutil.disk_usage(point).free, "files": files, "fat": {"error": "a folder, not a card (--fake)"}}
    if sys.platform == "darwin":
        for _ in range(30):
            found = mac_card_point()
            if found:
                break
            time.sleep(2)
        else:
            raise SystemExit("the camera's card is not seen on USB: is the camera on, in Storage mode?")
        point, raw = found
        files = {str(p.relative_to(point)): p.stat().st_size for p in sorted(point.rglob("*")) if p.is_file()}
        state = {"free": shutil.disk_usage(point).free, "files": files}
        subprocess.run(["diskutil", "unmount", str(point)], capture_output=True)
        state["fat"] = raw_usage(raw)
        return state
    for _ in range(30):
        device = card_device()
        if device:
            break
        time.sleep(2)
    else:
        raise SystemExit("the camera's card is not seen on USB: is the camera on, in Storage mode?")
    answer = subprocess.run(["udisksctl", "mount", "-b", device], capture_output=True, text=True)
    mounted = re.search(r" at (\S+)", answer.stdout)
    point = Path(mounted.group(1).rstrip(".")) if mounted else None
    if point is None:  # already mounted
        found = subprocess.run(["findmnt", "-n", "-o", "TARGET", device], capture_output=True, text=True).stdout
        point = Path(found.strip())
    files = {str(p.relative_to(point)): p.stat().st_size for p in sorted(point.rglob("*")) if p.is_file()}
    state = {"free": shutil.disk_usage(point).free, "files": files}
    subprocess.run(["udisksctl", "unmount", "-b", device], capture_output=True)
    state["fat"] = raw_usage(device)
    return state


#: Files that may change on the card while the session writes nothing: the Debug Log's file, when it is On.
LOG_FILES = ("EPM2LOG.BIN",)


def compare_cards(before: dict[str, Any], after: dict[str, Any], photos: int) -> None:
    """D1 and D2 from two card states, with the exact cluster accounting of the FAT when it could be read.

    Pass rule of D1: nothing removed; new files are only photos (JPG, ORF) and MOVs; each new MOV has 0 bytes and
    holds no cluster; nothing else changed except a folder that grew and the Debug Log's file; and the clusters the
    card lost equal, one for one, the clusters that those new files and grown folders hold.
    """
    new = {k: v for k, v in after["files"].items() if k not in before["files"]}
    gone = [k for k in before["files"] if k not in after["files"]]
    movies = {k: v for k, v in new.items() if k.upper().endswith(".MOV")}
    stills = [k for k in new if k.upper().endswith((".JPG", ".ORF"))]
    other = [k for k in new if k not in movies and k not in stills]
    changed = [k for k, v in after["files"].items() if k in before["files"] and before["files"][k] != v
               and Path(k).name not in LOG_FILES]
    jpgs = [k for k in stills if k.upper().endswith(".JPG")]
    verdict("D2", len(jpgs) == photos, f"{len(jpgs)} new JPEG for {photos} photos taken: {stills}")
    fa, fb = before.get("fat", {}), after.get("fat", {})
    if "entries" not in fa or "entries" not in fb:
        verdict("D1 card", None if not (gone or other or changed or any(movies.values())) else False,
                f"no FAT accounting ({fa.get('error') or fb.get('error')}); new movies {movies}, removed {gone}, "
                f"other new {other}, changed {changed}")
        return
    ea, eb, cluster = fa["entries"], fb["entries"], fb["cluster"]
    held = {p: eb[p][2] - (ea[p][2] if p in ea else 0) for p in eb if eb[p][2] != (ea[p][2] if p in ea else 0)}
    lost_clusters = fa["free"] - fb["free"]
    explained = sum(held.values()) - sum(ea[p][2] for p in ea if p not in eb)
    mov_clusters = {p: eb[p][2] for p in eb if p not in ea and p.upper().endswith(".MOV")}
    unexplained = {p: n for p, n in held.items() if not (
        eb[p][3] or p.upper().endswith((".JPG", ".ORF")) and p not in ea or Path(p).name in LOG_FILES)}
    ok = (not gone and not other and not changed and all(v == 0 for v in movies.values())
          and not any(mov_clusters.values()) and not unexplained and lost_clusters == explained)
    verdict("D1 card", ok,
            f"cluster {cluster} B; the card lost {lost_clusters} clusters ({before['free'] - after['free']} B), the "
            f"new and grown files and folders hold {explained} more: {held}; new MOVs {movies} holding clusters "
            f"{mov_clusters}; not explained {unexplained}; removed {gone}; other new {other}; changed {changed}")


def snapshot(path: Path) -> None:
    """``camera snapshot`` into path (none with --fake: the made-up camera has no settings table)."""
    if not FAKE:
        subprocess.run(CLI + ["camera", "snapshot", str(path)], check=True)


def api(path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """One request to the running ``camera live``."""
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method="GET" if body is None else "POST",
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        result: dict[str, Any] = json.loads(answer.read())
        return result


def live(out: Path, name: str, extra: list[str]) -> subprocess.Popen[str]:
    """Start ``camera live`` with its output in OUT/NAME.log; wait for its pages."""
    log = (out / f"{name}.log").open("w")
    proc = subprocess.Popen(CLI + ["camera", "live", "--report", str(out / f"{name}.json"), *extra],
                            stdout=log, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    for _ in range(60):
        time.sleep(1)
        if "frame" in (out / f"{name}.log").read_text() or proc.poll() is not None:
            break
    return proc


def stop(proc: subprocess.Popen[str], out: Path, name: str) -> str:
    """Ctrl-C, then the log."""
    os.killpg(proc.pid, signal.SIGINT)  # its own session: the whole group, whatever wraps the command
    proc.wait(60)
    return (out / f"{name}.log").read_text()


def judge_f1(text: str) -> None:
    """F1 from a log: the stop (`mov exec 2`, or the movie button on the fallback) is printed with its time and the
    encoder was seen to stop."""
    stop = r"\d\d:\d\d:\d\d (movie task \(stop\): mov exec 2|movie button \(stop\): ui key skey 4617 1)"
    verdict("F1 stop", bool(re.search(stop, text)) and "recording stopped" in text,
            "stop logged and the encoder stopped")


def session(out: Path, minutes: float) -> None:
    """Q1, L1, D1, D2, C1 and F1 (Ctrl-C)."""
    before = card_state()
    snapshot(out / "before.json")
    proc = live(out, "session", [])
    if sys.platform != "darwin" and not FAKE:  # on the owner's Mac the camera films a tab that is already open; never open another
        webbrowser.open(f"http://127.0.0.1:{PORT}/latency")
    time.sleep(40)
    if sys.platform != "darwin" and not FAKE:
        webbrowser.open(f"http://127.0.0.1:{PORT}/")
    time.sleep(80)
    offer = {c["id"]: c for c in api("/api/controls")["settings"]}
    checks = []
    for info, value in ((9, 1), (2, 170)):
        answer = api("/api/setting", {"id": info, "value": value})
        checks.append(answer["read"] == value)
    api("/api/focus", {})
    api("/api/photo", {})
    for info in (9, 2):  # put the values back, so D1's snapshot compares like with like
        api("/api/setting", {"id": info, "value": offer[info]["current"]})
    verdict("C1", all(checks), f"white balance and exposure compensation read back as sent: {checks}")
    time.sleep(max(0.0, minutes * 60 - 130))
    text = stop(proc, out, "session")
    judge_f1(text)
    snapshot(out / "after.json")
    if FAKE:
        verdict("D1 settings", None, "--fake: no settings snapshot")
    else:
        diff = subprocess.run(CLI + ["camera", "diff", str(out / "before.json"), str(out / "after.json")],
                              capture_output=True, text=True).stdout.splitlines()
        unexpected = [line for line in diff if not re.search(r"vbat|level|tmp|counter|shutter|l06|count", line, re.I)]
        verdict("D1 settings", not unexpected, f"{len(diff)} differences, outside counters and battery: {unexpected}")
    compare_cards(before, card_state(), photos=1)
    report = json.loads((out / "session.json").read_text())["summary"]
    skips = report["writes_skipped"]
    verdict("D1 skips", bool(skips) and all(n and n > 0 for n in skips), f"movie writes the camera skipped: {skips}")
    pauses = sorted(set(report["restart_gaps"]))  # the photo's pause (criteria: "A photo pauses the stream")
    streamed = report["seconds"] - sum(pauses)
    fps = (report["frames"] - 1) / streamed if streamed > 0 else 0.0
    verdict("Q1", report["size"] == ([640, 360] if FAKE else [1920, 1080]) and fps >= 29.5
            and report["dropped_share"] is not None and report["dropped_share"] < 0.01,
            f"{report['size']}, {fps:.2f} fps outside the photo's pause {pauses} s, dropped share "
            f"{report['dropped_share']}")
    delay = report["delay_median"]
    if not report["delays"]:
        verdict("L1", None, "no screen change was reported: the delay page /latency was not shown in front of the "
                "camera during the run")
    else:
        verdict("L1", delay is not None and delay + 1 / 30 <= 0.3 and report["delays"] >= 20,
                f"median {delay} s + one frame over {report['delays']} screen changes")
    (out / "session-verdicts.json").write_text(json.dumps({"fails": FAILS, "summary": report}, indent=1))


def unplug(out: Path, minutes: float) -> None:
    """F1 with a pulled cable."""
    before = card_state()
    proc = live(out, "unplug", [])
    print(">>> pull the USB cable now; plug it back in 10 s later", flush=True)
    for _ in range(int(minutes * 60)):
        time.sleep(1)
        if "waiting for the camera" in (out / "unplug.log").read_text():
            break
    print(">>> link loss seen; plug the cable back in", flush=True)
    for _ in range(120):
        time.sleep(1)
        text = (out / "unplug.log").read_text()
        if text.count("following the") >= 2:
            break
    time.sleep(30)
    text = stop(proc, out, "unplug")
    verdict("F1 unplug", "link was lost" in text and text.count("following the") >= 2,
            "the loss was seen and the stream came back with no restart of the computer")
    judge_f1(text)
    compare_cards(before, card_state(), photos=0)


def hour(out: Path, minutes: float) -> None:
    """R1 on mains power."""
    proc = live(out, "hour", [])
    time.sleep(minutes * 60)
    stop(proc, out, "hour")
    report = json.loads((out / "hour.json").read_text())["summary"]
    verdict("R1", report["seconds"] >= 3600 and report["gaps_over_2s"] == 0 and report["restarts"] >= 2,
            f"{report['seconds']} s, longest gap {report['longest_gap']} s, restarts {report['restarts']} "
            f"(gaps {report['restart_gaps']} s)")


def start(out: Path) -> None:
    """F2: one start as the camera is."""
    answer = subprocess.run(CLI + ["camera", "live", "--frames", "1", "--out", str(out / "start")],
                            capture_output=True, text=True, timeout=120)
    lines = [line for line in answer.stderr.splitlines() if line.startswith("epm2mod: ")]
    verdict("F2", answer.returncode == 6 and len(lines) == 1, f"exit {answer.returncode}: {lines}")


def handmovie(out: Path, battery: bool) -> None:
    """D3: a movie recorded by hand after a session that ended without CloseSession is written to the card."""
    before = card_state()
    proc = live(out, "handmovie", [])
    time.sleep(30)
    print(f">>> pull the {'battery' if battery else 'USB cable'} now", flush=True)
    for _ in range(300):
        time.sleep(1)
        if "waiting for the camera" in (out / "handmovie.log").read_text():
            break
    os.killpg(proc.pid, signal.SIGKILL)  # no stop press and no CloseSession: the link ended as a pulled cable ends it
    print(">>> with no cable: " + ("put the battery back, switch the camera on, " if battery else "")
          + "record 10 s with the movie button, stop it, then plug the cable in and choose Storage", flush=True)
    time.sleep(20)
    after = card_state()
    movies = {k: v for k, v in after["files"].items() if k not in before["files"] and k.upper().endswith(".MOV")}
    verdict("D3" + (" battery" if battery else ""), any(v > 1_000_000 for v in movies.values()),
            f"new movies {movies}: the hand-recorded one must be over 1 MB")


def ptp_files() -> dict[str, Any]:
    """The card through PTP (`camera files --transport mtp`): free bytes and each file's size; the camera keeps the
    card in MTP mode, so it is never mounted."""
    answer = subprocess.run(CLI + ["camera", "files", "--transport", "mtp", "--json"], capture_output=True, text=True,
                            timeout=600)
    if answer.returncode:
        raise SystemExit(f"camera files failed: {answer.stderr.strip()}")
    doc: dict[str, Any] = json.loads(answer.stdout)
    return {"free": doc["free"], "files": doc["files"]}


def shutter_count() -> int:
    """The camera's shutter count (`sdk api l06`, release), through a short MTP session of its own: over MTP the shell
    answers only after live, so this sends live, reads the count and ends the session (live 0x200)."""
    code = (
        "import json, re, sys\n"
        "from epm2mod import macptp, camshell\n"
        "allow = camshell.AllowList.load(json.load(open('data/cam/allow.json')))\n"
        "link = macptp.open_mtp(allow)\n"
        "try:\n"
        "    link.live(1)\n"
        "    print(int(re.search(r'RELEASE\\s+0x([0-9A-F]+)', link.shell('sdk api l06')).group(1), 16))\n"
        "finally:\n"
        "    link.close()\n"
    )
    answer = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                            cwd=HERE.parents[2])
    if answer.returncode:
        raise SystemExit(f"the shutter count could not be read: {answer.stderr.strip()[-300:]}")
    return int(answer.stdout.split()[-1])


def mtp(out: Path, minutes: float) -> None:
    """One session over MTP (macOS, ImageCaptureCore, no root): the live op, the H.264 stream with its rate and gaps,
    the C1 shell commands and a photo, a clean stop, and D1 and D2 from the card's PTP object list."""
    before = ptp_files()
    shots = 0 if FAKE else shutter_count()
    proc = live(out, "mtp", ["--transport", "mtp"])
    time.sleep(60)
    offer = {c["id"]: c for c in api("/api/controls")["settings"]}
    checks = [api("/api/setting", {"id": info, "value": value})["read"] == value for info, value in ((9, 1), (2, 170))]
    api("/api/focus", {})
    api("/api/photo", {})
    for info in (9, 2):
        api("/api/setting", {"id": info, "value": offer[info]["current"]})
    verdict("C1", all(checks), f"white balance and exposure compensation read back as sent over MTP: {checks}")
    time.sleep(max(0.0, minutes * 60 - 65))
    text = stop(proc, out, "mtp")
    verdict("live op", "asked the camera to start shooting" in text, "0x9487 live answered 0x2001 over MTP")
    judge_f1(text)
    after = ptp_files()
    report = json.loads((out / "mtp.json").read_text())["summary"]
    # the photo ends the movie, and the camera records again only once it has saved the photo (4-8 s on the
    # camera, 2026-12-12): that pause is measured and listed, and Q1 and R1 are judged on the rest of the run
    pauses = sorted(set(report["restart_gaps"]))  # a gap that two restarts share is one pause
    pause = sum(pauses)
    streamed = report["seconds"] - pause
    fps = (report["frames"] - 1) / streamed if streamed > 0 else 0.0
    verdict("Q1", report["size"] == ([640, 360] if FAKE else [1920, 1080]) and fps >= 29.5
            and report["dropped_share"] is not None and report["dropped_share"] < 0.01,
            f"{report['size']}, {fps:.2f} fps over the {streamed:.0f} s outside the photo's pause, dropped share "
            f"{report['dropped_share']}")
    outside = report["gaps_over_2s"] - sum(p > 2 for p in pauses)
    verdict("R1 gaps", outside == 0,
            f"gaps over 2 s outside the photo's pause: {outside}; the photo's pause (from the photo until the "
            f"recording runs again): {pauses} s")
    skips = report["writes_skipped"]
    verdict("D1 skips", bool(skips) and all(n and n > 0 for n in skips), f"movie writes the camera skipped: {skips}")
    new = {k: v for k, v in after["files"].items() if k not in before["files"]}
    gone = [k for k in before["files"] if k not in after["files"]]
    changed = [k for k, v in after["files"].items() if k in before["files"] and before["files"][k] != v
               and Path(k).name not in LOG_FILES]
    movies = {k: v for k, v in new.items() if k.upper().endswith(".MOV")}
    stills = {k: v for k, v in new.items() if k.upper().endswith((".JPG", ".ORF"))}
    other = [k for k in new if k not in movies and k not in stills]
    if not FAKE:
        # the camera's MTP object list is the one it built at the connection: files written during the session
        # appear after a reconnect (camera 2026-12-12: a photo's free space went, its files were not listed)
        shots_after = shutter_count()
        verdict("D2", shots_after == shots + 1 and before["free"] > after["free"],
                f"shutter count {shots} -> {shots_after}; free space {before['free'] - after['free']} B less")
        verdict("D1 card", None, "the object list over MTP shows files of the connection only: unplug and plug in, "
                "then `camera files --transport mtp` shows this session's files (0-byte MOVs, the photo)")
        (out / "mtp-verdicts.json").write_text(json.dumps({"fails": FAILS, "summary": report}, indent=1))
        return
    verdict("D1 card", not gone and not changed and not other and all(v == 0 for v in movies.values()),
            f"new movies {movies}; removed {gone}; changed {changed}; other new {other}; free space "
            f"{before['free'] - after['free']} B less, {sum(stills.values())} B of them photos (PTP gives no cluster "
            "size, so the bytes are listed, not judged)")
    jpgs = [k for k in stills if k.upper().endswith(".JPG")]
    verdict("D2", len(jpgs) == 1, f"{len(jpgs)} new JPEG for 1 photo: {sorted(stills)}")
    (out / "mtp-verdicts.json").write_text(json.dumps({"fails": FAILS, "summary": report}, indent=1))


#: T2: the longest wait from the photo control's answer until the photo's files are in the folder (seconds).
TETHER_MAX = 5.0


def tether_run(out: Path, name: str, extra: list[str]) -> tuple[subprocess.Popen[str], Path, Path]:
    """Start ``camera tether OUT/NAME`` with its output in OUT/NAME.log; wait until it tethers."""
    folder, stop_file = out / name, out / f"{name}.stop"
    stop_file.unlink(missing_ok=True)
    log = (out / f"{name}.log").open("w")
    proc = subprocess.Popen(CLI + ["camera", "tether", str(folder), "--stop-file", str(stop_file), *extra],
                            stdout=log, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    for _ in range(60):
        time.sleep(1)
        if "tethering" in (out / f"{name}.log").read_text() or proc.poll() is not None:
            break
    time.sleep(3)  # its first poll: the card as it is
    return proc, folder, stop_file


def arrived(folder: Path, known: set[str], wait: float) -> tuple[list[str], float]:
    """Wait up to ``wait`` s for a new JPEG in ``folder`` and then up to 10 s for its ORF; return the new files and
    the seconds until the last of them came."""
    start = time.monotonic()
    new: list[str] = []
    while time.monotonic() - start < wait:
        new = sorted(p.name for p in folder.glob("*") if p.name not in known and not p.name.endswith(".part"))
        if any(n.upper().endswith(".JPG") for n in new):
            break
        time.sleep(0.1)
    took = time.monotonic() - start
    stem = next((Path(n).stem for n in new if n.upper().endswith(".JPG")), None)
    end = time.monotonic() + 10
    while stem and time.monotonic() < end:
        if (folder / f"{stem}.ORF").exists():
            took = time.monotonic() - start
            new = sorted(set(new) | {f"{stem}.ORF"})
            break
        time.sleep(0.1)
    return new, took


def shots(folder: Path, log: str) -> list[dict[str, Any]]:
    """One computer photo and one shutter-button photo into ``folder``: each one's new files and wait."""
    taken = []
    known: set[str] = set()
    api("/api/photo", {})
    new, took = arrived(folder, known, 60)
    taken.append({"by": "computer", "files": new, "seconds": round(took, 2)})
    known |= set(new)
    time.sleep(8)  # the camera back in live view after the photo
    if FAKE:
        print(f"SKIP {log} button: --fake has no shutter button", flush=True)
    else:
        print(">>> press the shutter button on the camera once now", flush=True)
        new, took = arrived(folder, known, 90)
        taken.append({"by": "button", "files": new, "seconds": round(took, 2)})
        time.sleep(8)
    return taken


def tether(out: Path) -> None:
    """T1 to T4: tethering beside a stream and on its own."""
    before = ptp_files()
    count = 0 if FAKE else shutter_count()
    proc = live(out, "tether-live", ["--transport", "mtp"])
    time.sleep(20)
    t, folder, stop_file = tether_run(out, "tether-stream", [])
    taken = [dict(x, stream=True) for x in shots(folder, "tether-stream")]
    stop_file.touch()
    t.wait(30)
    text = stop(proc, out, "tether-live")
    judge_f1(text)
    report = json.loads((out / "tether-live.json").read_text())["summary"]
    t, alone, stop_file = tether_run(out, "tether-alone", ["--transport", "mtp"])
    taken += [dict(x, stream=False) for x in shots(alone, "tether-alone")]
    stop_file.touch()
    t.wait(30)
    after = ptp_files()
    for shot in taken:
        print(f"shot {shot}", flush=True)
    files = [f for shot in taken for f in shot["files"]]
    sizes = {f: (folder / f if (folder / f).exists() else alone / f).stat().st_size for f in files}
    whole = all((folder / f if (folder / f).exists() else alone / f).read_bytes()[-2:] == b"\xff\xd9"
                for f in files if f.upper().endswith(".JPG"))
    jpgs = [s for s in taken if sum(f.upper().endswith(".JPG") for f in s["files"]) == 1]
    raws = [s for s in taken if any(f.upper().endswith(".ORF") for f in s["files"])]
    count_after = len(taken) if FAKE else shutter_count()
    verdict("T1", count_after - count == len(taken) and len(jpgs) == len(taken) and len(raws) in (0, len(taken))
            and whole, f"shutter count +{count_after - count} for {len(taken)} photos; a JPEG for {len(jpgs)}, an "
            f"ORF for {len(raws)}; every JPEG ends with FF D9: {whole}")
    computer = [s["seconds"] for s in taken if s["by"] == "computer"]
    verdict("T2", all(x <= TETHER_MAX for x in computer),
            f"from the photo control's answer to the last file: {computer} s (at most {TETHER_MAX} s); the button "
            f"photos (from the prompt, not judged): {[s['seconds'] for s in taken if s['by'] == 'button']} s")
    gone = [k for k in before["files"] if k not in after["files"]]
    if FAKE:
        kept = all(any(k.endswith("/" + f) for k in after["files"]) for f in files)
    else:  # the object list over MTP is the one of the connection: the free space shows that the photos stayed
        kept = before["free"] - after["free"] >= sum(sizes.values())
    verdict("T3", not gone and kept, f"removed {gone}; the {sum(sizes.values())} B written here are still on the "
            f"card (free space {before['free'] - after['free']} B less): {kept}")
    pauses = sorted(set(report["restart_gaps"]))
    streamed = report["seconds"] - sum(pauses)
    fps = (report["frames"] - 1) / streamed if streamed > 0 else 0.0
    outside = report["gaps_over_2s"] - sum(p > 2 for p in pauses)
    during = [s for s in taken if s["stream"]]
    verdict("T4", all(s["files"] for s in during) and fps >= 29.5 and outside == 0
            and (report["dropped_share"] or 0) < 0.01,
            f"{len(during)} photos during the stream all came; {fps:.2f} fps over {streamed:.0f} s outside the "
            f"photos' pauses {pauses} s, {outside} gaps over 2 s, dropped share {report['dropped_share']}")
    found = sorted({m for log in ("tether-stream", "tether-alone")
                    for m in re.findall(r"found by (\w+)", (out / f"{log}.log").read_text())})
    print(f"signs that found the photos: {found}", flush=True)
    (out / "tether-verdicts.json").write_text(json.dumps({"fails": FAILS, "shots": taken, "found": found,
                                                          "summary": report}, indent=1))


def main() -> int:
    """Run one step."""
    if "--fake" in sys.argv:  # a made-up camera (fakecam.py) and a folder for the card: no camera needed
        sys.argv.remove("--fake")
        FAKE.append(Path(sys.argv[2]) / "fakecard")
        CLI[:] = [sys.executable, str(HERE / "fakecam.py"), str(FAKE[0]), "--project", str(HERE.parents[2])]
    step, out = sys.argv[1], Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    minutes = float(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] != "battery" else 0.0
    {"session": lambda: session(out, minutes or 12), "unplug": lambda: unplug(out, minutes or 4),
     "hour": lambda: hour(out, minutes or 62), "start": lambda: start(out),
     "handmovie": lambda: handmovie(out, sys.argv[3:] == ["battery"]), "mtp": lambda: mtp(out, minutes or 2),
     "tether": lambda: tether(out)}[step]()
    return len(FAILS)


if __name__ == "__main__":
    sys.exit(main())
