"""The first USB firmware probe: upload the camera's own image and let the camera check it, with no write op sent.

    uv run python experiments/2026-12-14-usb-flash-check/scripts/flashcheck.py to-storage          # MTP, no root
    flashcheck.py read NAME IMAGE                    # Storage (root on macOS): label, block 0 in RAM, settings
    flashcheck.py check NAME IMAGE SHA256 LABEL      # Storage: read, then 0x911C, 0x9125, 0x9119 x n, 0x9121, polls

``check`` sends only the ops in ``ALLOW``. ``CheckLink.request`` refuses 0x9123 and 0x9117 (UpdateInitiate: they
write the flash) and every op not in ``ALLOW``, before anything reaches the cable; ``selftest`` proves that at each
start. ``check`` refuses to send when IMAGE's sha256 is not SHA256 or the camera's build label is not LABEL.
Results: experiments/2026-12-14-usb-flash-check/results/NAME.json, and a summary on stdout. See ../NOTES.md.
"""

import hashlib
import json
import struct
import sys
import time
from pathlib import Path
from typing import Any

from epm2mod import camshell, container
from epm2mod.camlink import peek_allowed

#: The ops ``check`` may send: code -> (parameter count, data phase "send", "receive" or None).
ALLOW = {
    0x911C: (0, None),  # GetFirmwareUpdateMode: answers 1, nothing else
    0x9125: (
        1,
        "send",
    ),  # SendFirmDataInfo: magic, type, size; sets the buffer 0xA08F3200
    0x9119: (
        2,
        "send",
    ),  # SendObjectSplit: offset, length; copies a chunk into the buffer
    0x9121: (
        0,
        None,
    ),  # FirmwareCheck: FIRMUP_SRV type 3, the package worker in mode 2 (no write)
    0x9122: (0, None),  # CheckStatus
    0x9484: (2, "receive"),  # peek (usb-tools): reads RAM
}
#: UpdateInitiate: writes the flash. Never sent.
WRITES = {0x9123, 0x9117}
RESULTS = Path(__file__).resolve().parent.parent / "results"
RUNTIME = 0x7E421020  # block 0 offset 0 at run time; +0x40000000 is its uncached view, which peek reads
PAGE = 0x10000
LABEL = 0xBEBB300A  # the build label's UTF-16 text (cammovie.LABEL)
TPC_VARS = 0xA06E02D4  # 0x9125-0x9122's variables, to 0xA06E0304: state at +0x2C, check passed (02EE) at +0x1A
AREAS = 0xA0515000  # the memory manager's table of areas (allow.json memdump H)
CHUNK = 0xF800
MAGIC, BODY = 0x80000001, 0xB001


class CheckLink:
    """The PTP link for this probe: only ``ALLOW``'s ops, with their parameter counts and data phases."""

    def __init__(self, wrap: Any) -> None:
        """Send through ``wrap`` (``camshell.Wrap``)."""
        self.wrap = wrap

    def request(
        self, code: int, params: list[int], send: bytes | None = None, limit: int = 0
    ) -> tuple[int, list[int], bytes]:
        """Send one op after the checks; return its response code, parameters and data.

        Raises:
            PermissionError: for 0x9123, 0x9117, any op not in ``ALLOW``, a wrong parameter count or data phase, or a
                peek outside its range. Nothing is sent.
        """
        if code in WRITES:
            raise PermissionError(f"0x{code:04X} writes the flash: never sent")
        if code not in ALLOW:
            raise PermissionError(f"0x{code:04X} is not a check op")
        count, phase = ALLOW[code]
        if len(params) != count or (send is not None) != (phase == "send"):
            raise PermissionError(
                f"0x{code:04X} {params}: wrong parameters or data phase"
            )
        if code == 0x9484 and not peek_allowed(params[0], params[1]):
            raise PermissionError(f"peek {params}: outside its range")
        return self.wrap.request(
            code, params, send=send, receive=phase == "receive", limit=max(limit, 64)
        )

    def peek(self, address: int, length: int) -> bytes:
        """Read camera RAM; raise RuntimeError unless the camera answers 0x2001 with ``length`` bytes."""
        code, _, data = self.request(0x9484, [address, length], limit=length)
        if code != 0x2001 or len(data) != length:
            raise RuntimeError(
                f"peek 0x{address:08X} {length}: 0x{code:04X}, {len(data)} bytes"
            )
        return data


def selftest() -> None:
    """Prove that ``CheckLink`` refuses the write ops and unknown ops without sending (no wrap is given)."""
    link = CheckLink(None)
    for code, params in ((0x9123, []), (0x9117, []), (0x9124, []), (0x911C, [1])):
        try:
            link.request(code, params)
        except PermissionError:
            continue
        raise AssertionError(f"0x{code:04X} was not refused")


def label(link: CheckLink) -> str:
    """The build label in the camera's RAM (``2027.02.07``), or '' for none."""
    text = link.peek(LABEL, 20).decode("utf-16-le", "replace").split("\0")[0]
    return text.strip()


def block0_pages(link: CheckLink, image: bytes) -> list[str]:
    """Compare block 0 in camera RAM with IMAGE's block 0, page by page; return the pages that differ (hex offsets).

    Pages that the camera writes at run time, or does not load, differ every time; a page whose flash bytes changed
    would differ after the next start (``read`` after a restart).
    """
    payload = container.parse(image).blocks[0].payload
    out = []
    for off in range(0, len(payload), PAGE):
        want = payload[off : off + PAGE]
        if link.peek(RUNTIME + 0x40000000 + off, len(want)) != want:
            out.append(f"0x{off:06X}")
    return out


def tpc_vars(link: CheckLink) -> dict[str, int]:
    """The firmware-update variables: state 0xA06E0300 and the check-passed flag 0xA06E02EE."""
    raw = link.peek(TPC_VARS, 0x30)
    return {
        "state": struct.unpack_from("<I", raw, 0x2C)[0],
        "passed": struct.unpack_from("<H", raw, 0x1A)[0],
        "complete": struct.unpack_from("<H", raw, 0x18)[0],
        "size": struct.unpack_from("<I", raw, 0x0C)[0],
    }


def read_state(
    session: camshell.Session, link: CheckLink, image: bytes
) -> dict[str, Any]:
    """Label, block-0 pages that differ from IMAGE, the TPC variables, the area table and the settings snapshot."""
    allow = camshell.AllowList.load(json.loads(Path("data/cam/allow.json").read_text()))
    return {
        "label": label(link),
        "block0_differs": block0_pages(link, image),
        "tpc": tpc_vars(link),
        "areas": link.peek(AREAS, 4096).hex(),
        "snapshot": camshell.take_snapshot(session.run, allow),
    }


def check(link: CheckLink, image: bytes) -> dict[str, Any]:
    """The upload and the check. Returns each op's answer and the polls."""
    out: dict[str, Any] = {}
    out["911C"] = link.request(0x911C, [])[:2]
    info = struct.pack("<IHHI", MAGIC, BODY, 0, len(image))
    out["9125"] = link.request(0x9125, [MAGIC], send=info)[:2]
    if out["9125"][0] != 0x2001:
        return out
    t0, bad = time.monotonic(), []
    for off in range(0, len(image), CHUNK):
        part = image[off : off + CHUNK]
        code, _, _ = link.request(0x9119, [off, len(part)], send=part)
        if code != 0x2001:
            bad.append([off, code])
            break
    out["9119"] = {
        "chunks": -(-len(image) // CHUNK),
        "refused": bad,
        "seconds": round(time.monotonic() - t0, 1),
    }
    out["before_check"] = tpc_vars(link)
    if bad or out["before_check"]["complete"] != 1:
        return out
    out["9121"] = link.request(0x9121, [])[:2]
    polls = []
    t0 = time.monotonic()
    while time.monotonic() - t0 < 180:
        code, params, _ = link.request(0x9122, [])
        tv = tpc_vars(link)
        polls.append(
            {"s": round(time.monotonic() - t0, 1), "9122": [code, params], **tv}
        )
        if tv["passed"] == 1 or (params and params[0] != 1) or tv["state"] != 1:
            break
        time.sleep(1)
    out["polls"] = polls
    return out


def main(argv: list[str]) -> int:
    """Run one subcommand; exit 0 when it passed."""
    selftest()
    if argv[:1] == ["to-storage"]:
        return to_storage()
    if not (
        (argv[:1] == ["read"] and len(argv) == 3)
        or (argv[:1] == ["check"] and len(argv) == 5)
    ):
        print(__doc__)
        return 2
    image = Path(argv[2]).read_bytes()
    sha = hashlib.sha256(image).hexdigest()
    if argv[0] == "check" and sha != argv[3]:
        print(f"refused: {argv[2]} has sha256 {sha}, not {argv[3]}")
        return 2
    session, close = camshell.open_camera()
    link = CheckLink(session.wrap)
    result: dict[str, Any] = {"image": argv[2], "sha256": sha}
    try:
        result["before"] = read_state(session, link, image)
        print(
            "label",
            result["before"]["label"],
            "| block 0 pages that differ:",
            len(result["before"]["block0_differs"]),
        )
        if argv[0] == "check":
            if result["before"]["label"] != argv[4]:
                print(
                    f"refused: the camera's label is {result['before']['label']!r}, not {argv[4]!r}"
                )
                return 2
            result["check"] = check(link, image)
            result["after"] = read_state(session, link, image)
    finally:
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / f"{argv[1]}.json").write_text(json.dumps(result, indent=1) + "\n")
        close()
    if argv[0] == "read":
        print("pages:", " ".join(result["before"]["block0_differs"]))
        return 0
    c, a, b = result["check"], result["after"], result["before"]
    for k in ("911C", "9125", "9119", "before_check", "9121"):
        print(k, c.get(k))
    for p in c.get("polls", [])[-3:]:
        print("poll", p)
    passed = bool(c.get("polls")) and c["polls"][-1]["passed"] == 1
    same = a["label"] == b["label"] and a["block0_differs"] == b["block0_differs"]
    print("settings changed:", camshell.diff(b["snapshot"], a["snapshot"], {}))
    print(f"check passed: {passed}; label and block 0 unchanged in RAM: {same}")
    return 0 if passed and same else 1


def to_storage() -> int:
    """MTP, no root: USB Mode Storage in both values with read-back, save the MODE bank, restart (no replug)."""
    from epm2mod import camprim, camrecipes, macptp

    allow = camshell.AllowList.load(json.loads(Path("data/cam/allow.json").read_text()))
    link = macptp.open_mtp(allow)
    try:
        cam = camrecipes.Cam(link, say=print)
        camrecipes.open_session(cam)
        camrecipes.write_setting(cam, 82, 0)
        saved = camprim.shell(link, "prm psave 8")
        print("prm psave 8:", saved.strip())
        if "status=0000" not in saved:
            return 1
        try:
            camprim.shell(link, "file reboot")
        except (
            Exception
        ) as error:  # the restart answers nothing (usb-reboot camera runs 1 and 2)
            print("file reboot:", error)
    finally:
        link.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
