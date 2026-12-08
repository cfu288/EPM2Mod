"""Run a test script on an E-PM2 over USB: shell lines through the factory PTP responder (ADJ), one session.

The camera must be in USB mode Storage. Run with root on macOS (it takes the mass-storage interface):

    sudo env PYTHONDONTWRITEBYTECODE=1 "$(command -v uv)" run --no-project --with pyusb --with libusb-package \
        python epm2usb.py SCRIPT [--out TRANSCRIPT]

(--no-project and PYTHONDONTWRITEBYTECODE: root writes nothing into the checkout.) It runs in a checkout, or from a folder that holds a copy of
epm2usb.py, usbprobe.py, data/cam/family.tsv and data/cam/allow.json.
    uv run python epm2usb.py SCRIPT --dry-run        # check the script and print what it would send; no USB

A script is one step per line (`#` lines are copied into the transcript):

    send LINE                   run LINE, print its answer
    expect REGEX                the last answer must contain REGEX, else stop (exit 1)
    save NAME REGEX             keep group 1 of REGEX in the last answer as {NAME}; later lines may use {NAME}
    wait SECONDS                sleep (at most 60)
    until SECONDS /REGEX/ LINE  send LINE every 0.5 s until its answer contains REGEX; stop after SECONDS (exit 1)

Guards, all checked before anything is sent, and again for each line after {NAME} is filled in:
  - a line must match a `tool_line` of family.tsv (next to this script, else data/cam/family.tsv; rows run in the emulator, classes READ, SHELL, SETTING, KEY);
    the placeholders are defined in PLACEHOLDERS below;
  - `app Set_CameraInfo ID VALUE` and `app Set_CameraUserInfo ID VALUE`: ID is 6 (ISO) or 447 (Debug Log), and VALUE
    is one the lab showed for that id or one this camera answered to the Get of the same store earlier in the run;
  - NEVER (NOTES 4.5, 10, 17) is checked first and refused even if a pattern would match; magnify is on it;
  - `file memdump`: only `file memdump EPM2MEM.BIN ADR LEN` after `file cd /` (the card root), once per run, with
    ADR..ADR+LEN inside block 0's RAM (MEMDUMP_RANGE, read in the lab) and LEN one that ran in the lab;
  - PTP: only OpenSession, CloseSession, 0x902B sub-op 15 with flag 1, 0x902A sub-op 47.

Exit status: 0 every step passed, 1 an expect or until failed, 2 a line was refused (before the session: nothing
sent; during the run, after a {NAME} was filled in: the lines before it were sent), 3 USB error.
"""

import argparse
import csv
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from usbprobe import CLOSE, OPEN, PID, READBACK, SHELL, VID, Wrap  # noqa: E402

# family.tsv next to this script (a copied folder), else the checkout's data/cam/family.tsv
def _data(name):
    return next((p for p in (os.path.join(HERE, name), os.path.join(HERE, "..", "..", "..", "data", "cam", name))
                 if os.path.exists(p)), os.path.join(HERE, name))


FAMILY_TSV, ALLOW_JSON = _data("family.tsv"), _data("allow.json")
with open(ALLOW_JSON) as _f:  # the 736 info ids and the memdump lengths that ran (too long to copy here)
    _ALLOW = json.load(_f)
INFO_IDS, MEMDUMP_LENGTHS = _ALLOW["info_ids"], _ALLOW["memdump"]["lengths"]
ALLOWED_CLASSES = {"READ", "SHELL", "SETTING", "KEY", "CARD", "see sdk-api.tsv"}  # CARD: only the memdump row has a tool_line

# Key ids (UI_IN and app event words 0x0200xxxx press / 0x0201xxxx release); the lab posted each of these through
# 0x7E880F0C exactly as the hand key. Left out: 0x0C power, 0x84 erase, 0x160A (no such key on this body).
KEYS = {0x04: "OK", 0x05: "up", 0x06: "down", 0x07: "left", 0x08: "right", 0x89: "MENU", 0x1205: "INFO",
        0x0B: "Fn", 0x1209: "movie", 0x100: "shutter half", 0x101: "shutter full"}
ISO = {0} | {1536 + 256 * k // 3 for k in range(22)}  # AUTO, ISO 200 ... 25600 (lab: 1536 = 200, 1621 = 250 ...)
SETTINGS = {6: ISO, 447: {0, 1}}  # info id -> values the lab showed; 6 ISO, 447 Debug Log
# the arguments each query ran with in the lab (no entry: no argument); data/cam/allow.json sdk_query_args
SDK_QUERY_ARGS = {"A06": ["1 1"], "A22": ["1"], "B02": ["1"], "B08": ["1"], "B22": ["0", "1"], "F06": ["1"],
                  "F13": ["1 1"], "F19": ["1", "2"], "F20": ["1", "2"], "M09": ["1"]}
SDK_QUERIES = ("l01 l04 l05 l06 l07 l08 A06 A07 A08 A12 A13 A20 A21 A22 A27 A29 A34 B02 B08 B22 B27 E01 F01 F02 F03 "
               "F06 F13 F19 F20 M03 M09 M12 M16 M17 M30 M35 M37 M39 M57 M71 M75 M77").split()
PLACEHOLDERS = {
    "<n>": r"\d{1,5}",
    "<num>": r"(?:3505|0x0db1)",
    "<bit>": r"[01]",
    "<word>": r"[A-Za-z0-9_.-]{1,32}",
    "<info>": "(?:%s)" % "|".join(map(str, INFO_IDS)),
    "<query>": "(?:%s)" % "|".join(n + "(?: (?:%s))?" % "|".join(map(re.escape, SDK_QUERY_ARGS[n]))
                                   if n in SDK_QUERY_ARGS else n for n in SDK_QUERIES),
    "<keyword>": r"(?:%s)" % "|".join(f"{0x02000000 | s | k:x}" for k in KEYS for s in (0, 0x10000)),
    "<skey>": r"(?:%s)" % "|".join(str(k) for k in KEYS),
    "<setting>": r"(?:6|447) (?:0|[1-9]\d{0,4})",  # one spelling per value: no leading zeros
    "<lba>": r"\d{1,10}",
    "<memaddr>": r"[0-9a-f]{8}",
    "<memlen>": "(?:%s)" % "|".join(map(str, MEMDUMP_LENGTHS)),
    "<sector>": r"[0-7]",
}
# Magnify after playback did not give the lab's shell back (NOTES 13, 14): refused after a playback line in the run
# file memdump: block 0's runtime span (base 0x7E421020, 0xD7FFC0 bytes); the lab read its first, middle and last bytes
MEMDUMP_RANGE, MEMDUMP_MAX, MEMDUMP_FILE = (0x7E421020, 0x7F1A0FE0), 4096, "EPM2MEM.BIN"
NAME = r"\{([A-Za-z_]\w*)\}"  # {NAME}: a name starts with a letter, so {8} stays a regex quantifier
# NOTES 4.5 and 10: never sent, whatever a pattern says
NEVER = [r"^file (memload|mount|umount|format|rm|rmdir|mkdir|chmod|perf|chdev)\b",
         rf"^file memdump(?! {re.escape(MEMDUMP_FILE)} [0-9a-f]{{8}} \d{{1,4}}\Z)",
         r"^(rec (write|dump)|play (yc|load))\b",
         r"^sdk api (F07|F10|N10|O14|B12|B13|B19|B20|G01|J05|i0[12]|j01|k0[12]|l09|l1[01]|A0[12]|q)",
         r"^prm (setval|setstr|set_def|clear|psave|pload|erase|fmem)", r"^flash", r"^:",
         r"^(bas|shell|pwr off|pwr standby)\b", r"^mcon if (standard_reset|full_reset|save_|clear_)",
         r"^(app key (zu|q)|ui key skey (10|135) [01]|app evstat 20[01]00(0a|87))\Z"]  # playback, magnify (NOTES 19)


def load_patterns(path=FAMILY_TSV):
    """Return the compiled allow-list: one full-match regex per tool_line of family.tsv whose class is allowed."""
    pats = []
    with open(path, newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            line = row["tool_line"].strip()
            if not line or row["class"] not in ALLOWED_CLASSES:
                continue
            rx = re.escape(line)
            for name, sub in PLACEHOLDERS.items():
                rx = rx.replace(re.escape(name), sub)
            pats.append(re.compile(rx + r"\Z"))
    return pats


class Guard:
    """Decide whether a shell line may go to the camera; remember the values the camera reported."""

    def __init__(self, patterns):
        self.patterns, self.seen, self.cwd, self.dumps = patterns, {}, None, 0

    def check(self, line):
        """Return None if LINE may be sent, else the reason it is refused."""
        if len(line) > 127 or not line.isascii() or not line.isprintable():
            return "longer than 127 characters or not printable ASCII"
        if any(re.search(n, line) for n in NEVER):
            return "on the never-send list (NOTES 4.5)"
        if not any(p.match(line) for p in self.patterns):
            return "not in the allow-list (family.tsv tool_line)"
        m = re.fullmatch(r"app Set_Camera(User)?Info (\d+) (\d+)", line)
        if m:
            info, value = int(m[2]), int(m[3])
            if value not in SETTINGS.get(info, set()) | self.seen.get((m[1] or "", info), set()):
                return f"value {value} for info {info} was neither seen in the lab nor read from this camera"
        m = re.fullmatch(r"file memdump \S+ ([0-9a-f]{8}) (\d+)", line)
        if m:
            start, size = int(m[1], 16), int(m[2])
            if self.cwd != "/":
                return "memdump writes into the shell's folder: send `file cd /` first"
            if self.dumps:
                return "one memdump per run (a second card write in one boot failed in the lab)"
            if not (0 < size <= MEMDUMP_MAX and MEMDUMP_RANGE[0] <= start and start + size <= MEMDUMP_RANGE[1]):
                return f"memdump range outside 0x{MEMDUMP_RANGE[0]:X}-0x{MEMDUMP_RANGE[1]:X} or longer than {MEMDUMP_MAX}"
        return None

    def learn_template(self, template):
        """Note a line with {NAME} that the pre-check cannot fill: assume the worst it may do."""
        if template.startswith("file cd "):
            self.cwd = None
        self.dumps += template.startswith("file memdump ")

    def learn(self, line, answer=""):
        """Note a line that was sent: the shell's folder, the memdump count, and after `app Get_Camera(User)Info ID`
        the answered value as a value to restore later."""
        cd = re.fullmatch(r"file cd (\S+)", line)
        if cd:  # after an error status the folder is unknown
            self.cwd = None if re.search(r"status = 0x(?!0000)", answer) else cd[1]
        self.dumps += line.startswith("file memdump ")
        m = re.fullmatch(r"(?:app|mcon) Get_Camera(User)?Info (\d+)", line)
        v = re.search(r"value:(-?\d+)", answer)
        if m and v:  # keyed by store ("" or "User") and id: a value goes back only to the store it came from
            self.seen.setdefault((m[1] or "", int(m[2])), set()).add(int(v[1]))


def parse(text):
    """Return the steps of a script as (line number, verb, rest); raise ValueError on a bad line."""
    steps, saved = [], set()
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if not s:
            continue
        if s.startswith("#"):
            steps.append((n, "#", s))
            continue
        verb, _, rest = s.partition(" ")
        if verb not in ("send", "expect", "save", "wait", "until") or not rest:
            raise ValueError(f"line {n}: unknown step {s!r}")
        if verb == "save" and not re.fullmatch(r"[A-Za-z_]\w* .+", rest):
            raise ValueError(f"line {n}: save NAME REGEX")
        if verb == "wait" and not (re.fullmatch(r"\d+(\.\d+)?", rest) and float(rest) <= 60):
            raise ValueError(f"line {n}: wait SECONDS (at most 60)")
        if verb == "until" and not split_until(rest):
            raise ValueError(f"line {n}: until SECONDS /REGEX/ LINE")
        unset = sorted(set(re.findall(NAME, rest)) - saved)
        if unset and verb != "wait":
            raise ValueError(f"line {n}: {unset} not set by an earlier save step")
        rx = {"save": rest.partition(" ")[2], "expect": rest, "until": (split_until(rest) or ("", "", ""))[1]}.get(verb)
        if rx is not None:
            try:
                groups = re.compile(rx).groups
            except re.error as e:
                raise ValueError(f"line {n}: /{rx}/ is not a regular expression ({e})") from None
            if verb == "save" and not groups:
                raise ValueError(f"line {n}: /{rx}/ has no group ( ) to save")
        if verb == "save":
            saved.add(rest.partition(" ")[0])
        steps.append((n, verb, rest))
    return steps


def split_until(rest):
    """Return (seconds, regex, line) of an until step, or None."""
    m = re.fullmatch(r"(\d{1,3}) /(.+)/ (.+)", rest)
    return m.groups() if m else None


def refusals(steps, patterns):
    """Return (line number, line, why) for each line that the guard refuses before the session opens."""
    guard, bad = Guard(patterns), []
    repeated = {n for n, verb, _ in steps if verb == "until"}
    for n, line in lines_of(steps):  # in order: the folder and the memdump count depend on the lines before
        why = None
        if n in repeated and line.startswith("file memdump"):
            why = "until repeats its line, and memdump is sent once per run"
        elif re.search(NAME, line):
            why = "on the never-send list" if any(re.search(r, line) for r in NEVER) else None
            guard.learn_template(line)
        else:
            why = guard.check(line)
        if why:
            bad.append((n, line, why))
        else:
            guard.learn(line)
    return bad


def lines_of(steps):
    """Return (line number, shell line) for every line a script sends."""
    out = []
    for n, verb, rest in steps:
        if verb == "send":
            out.append((n, rest))
        elif verb == "until":
            out.append((n, split_until(rest)[2]))
    return out


class Session:
    """One ADJ session. `request` sends only the operations listed in OPS."""

    OPS = {OPEN: None, CLOSE: None, SHELL: (15, 1), READBACK: (47,)}

    def __init__(self, wrap):
        self.w = wrap

    def request(self, code, params, send=None, receive=False):
        """Send one PTP operation after checking it against OPS."""
        want = self.OPS.get(code, "refused")
        if want == "refused" or (want is not None and tuple(params) != want):
            raise PermissionError(f"op 0x{code:04X} params {params} is not allowed")
        return self.w.request(code, params, send=send, receive=receive)

    def run(self, line):
        """Run one shell line, return its captured console text."""
        rc, rp, _ = self.request(SHELL, [15, 1], send=line.encode("ascii"))
        back, _, data = self.request(READBACK, [47], receive=True)  # always: it frees the capture block (NOTES 4.2)
        text = data.rstrip(b"\0").decode("latin-1")
        if rc != 0x2001 or (rp and rp[0] != 0):
            raise RuntimeError(f"0x902B/15 {line!r} -> 0x{rc:04X} params {rp}; its text: {text.rstrip()!r}")
        if back != 0x2001:
            raise RuntimeError(f"0x902A/47 -> 0x{back:04X}")
        return text


def execute(steps, guard, shell, say):
    """Run STEPS; SHELL(line) returns the answer. Return 0 if all passed, 1 on a failed expect/until, 2 if refused."""
    env, last = {}, ""

    def fill(s, regex=False):
        return re.sub(NAME, lambda m: re.escape(env[m[1]]) if regex else env[m[1]], s)

    def send(line):
        why = guard.check(line)
        if why:
            say(f"REFUSED {line!r}: {why}")
            return None
        answer = shell(line)
        guard.learn(line, answer)
        return answer

    for n, verb, rest in steps:
        if verb == "#":
            say(rest)
        elif verb == "send":
            line = fill(rest)
            say(f"> {line}")
            last = send(line)
            if last is None:
                return 2
            say(last.rstrip())
        elif verb == "expect":
            ok = re.search(fill(rest, regex=True), last) is not None
            say(f"  expect /{rest}/: {'ok' if ok else 'FAILED'}")
            if not ok:
                return 1
        elif verb == "save":
            name, rx = rest.split(" ", 1)
            m = re.search(fill(rx, regex=True), last)
            if not m:
                say(f"  save {name}: /{rx}/ not found: FAILED")
                return 1
            env[name] = m[1]
            say(f"  save {name} = {m[1]}")
        elif verb == "wait":
            time.sleep(float(rest))
        elif verb == "until":
            secs, rx, line = split_until(rest)
            rx, line, end = fill(rx, regex=True), fill(line), time.monotonic() + int(secs)
            say(f"> {line}")  # before the first send: a hang leaves it as the last line
            while True:
                last = send(line)
                if last is None:
                    return 2
                if re.search(rx, last):
                    say(f"{last.rstrip()}\n  until /{rx}/: ok")
                    break
                if time.monotonic() > end:
                    say(f"{last.rstrip()}\n  until /{rx}/: FAILED after {secs} s")
                    return 1
                time.sleep(0.5)
    return 0


def open_camera():
    """Find the camera, take its interface, return (Session, closer)."""
    import usb.core  # pyusb
    import usb.util

    try:  # a bundled libusb: pyusb does not search Homebrew's folder on Apple silicon
        import libusb_package

        backend = libusb_package.get_libusb1_backend()
    except ImportError:
        backend = None
    dev = usb.core.find(idVendor=VID, idProduct=PID, backend=backend)
    if dev is None:
        raise RuntimeError("no camera 07b4:012e: choose Storage on the camera's USB screen")
    taken, detached = [], []

    def release():
        for number in taken:
            try:
                usb.util.release_interface(dev, number)
            except Exception:  # noqa: BLE001 - after a hang, keep the error that says what to do
                pass
        for number in detached:  # give the card's disk back to the computer
            try:
                dev.attach_kernel_driver(number)
            except Exception:  # noqa: BLE001 - not every libusb build can re-attach; unplugging also does
                pass
        usb.util.dispose_resources(dev)

    try:
        intf = dev.get_active_configuration()[(0, 0)]
        number = intf.bInterfaceNumber
        if dev.is_kernel_driver_active(number):
            dev.detach_kernel_driver(number)
            detached.append(number)
        usb.util.claim_interface(dev, number)
        taken.append(number)
        eps = {usb.util.endpoint_direction(e.bEndpointAddress): e for e in intf}
        s = Session(Wrap(dev, intf, eps[usb.util.ENDPOINT_OUT], eps[usb.util.ENDPOINT_IN]))
        rc, _, _ = s.request(OPEN, [1])
        if rc != 0x2001:
            raise RuntimeError(f"OpenSession -> 0x{rc:04X}")
    except BaseException:
        release()
        raise

    def close():
        try:
            s.request(CLOSE, [])
        except Exception:  # noqa: BLE001 - a hung camera does not close; the cable must come out anyway
            pass
        finally:
            release()

    return s, close


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("script")
    ap.add_argument("--out", help="transcript file (default: SCRIPT with .log)")
    ap.add_argument("--dry-run", action="store_true", help="check the script, print what would be sent, send nothing")
    a = ap.parse_args(argv)
    try:
        with open(a.script) as f:
            steps = parse(f.read())
    except ValueError as e:
        print(f"refused: {e}")
        return 2
    patterns = load_patterns()
    bad = refusals(steps, patterns)
    guard = Guard(patterns)
    for n, line, why in bad:
        print(f"refused: line {n} {line!r}: {why}")
    if bad:
        return 2
    if a.dry_run:
        for n, line in lines_of(steps):
            note = " (checked again when {NAME} is filled in)" if "{" in line else ""
            print(f"line {n}: 0x902B sub-op 15 flag 1 {line!r}, then 0x902A sub-op 47{note}")
        print(f"{len(lines_of(steps))} lines in one session (OpenSession ... CloseSession); nothing sent")
        return 0
    out_path = a.out or os.path.splitext(a.script)[0] + ".log"
    if os.path.abspath(out_path) == os.path.abspath(a.script):
        print("refused: the transcript would overwrite the script")
        return 2
    out = open(out_path, "w")

    def say(s):
        print(s)
        out.write(s + "\n")
        out.flush()

    say(f"# {os.path.basename(a.script)} {time.strftime('%Y-%m-%d %H:%M:%S')}")
    try:
        s, close = open_camera()
    except Exception as e:  # noqa: BLE001 - report any USB failure as one line
        say(f"USB: {e}")
        return 3
    try:
        status = execute(steps, guard, s.run, say)
    except Exception as e:  # noqa: BLE001
        say(f"USB: {e}")
        status = 3
    finally:
        close()
    say(f"# exit {status}")
    out.close()
    return status


if __name__ == "__main__":
    sys.exit(main())
