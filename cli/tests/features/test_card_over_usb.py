"""Files that a computer writes to the card through the camera, over USB in MTP (epm2mod.camcard)."""

from __future__ import annotations

import subprocess
import sys
import time
from typing import Any

from envs import ROOT
from featurecases import WRITTEN, Bench, CameraCase, boot_lab, case

from epm2mod import camcard, camrecipes
from epm2mod.testcases import CAMERA, EMULATOR

FILE = WRITTEN[0]
#: More than one cluster of the card (128 KiB), so that the parts of a file are read in their order.
DATA = WRITTEN[1] * 33
#: The lab writes this one file: after a second one its card fails, not the firmware
#: (experiments/2026-12-19-usb-card-write/NOTES.md section 4).
LAB_FILE = "EPM2LOOK.BIN"


def lab(bench: Bench) -> list[str]:
    """The lab of the camera's card operation, on a card with a photo."""
    image = bench.folder / "usb-card.img"
    tool = ROOT / "gen" / "usb-card-write" / "mkcard.py"
    subprocess.run([sys.executable, str(tool), str(image)], check=True)
    more = {"E101_CARD_IMG": str(image), "ONLY": LAB_FILE}
    return boot_lab(bench, "usb-card-write", blocks=True, **more)


@case(
    "card over USB",
    on=EMULATOR,
    not_on_camera="it sends the camera damaged and refused requests; card over USB.write and remove run on the camera",
    tool="usb-card-write",
    lines=(f"/{LAB_FILE} on the card reads back equal",),
    covers=["card_over_usb/write"],
)
def test_written_whole(bench: Bench) -> list[str]:
    """A look pack that my computer sends in parts is on the card byte for byte."""
    return lab(bench)


@case(
    "card over USB",
    on=EMULATOR,
    not_on_camera="it sends the camera damaged and refused requests; card over USB.write and remove run on the camera",
    tool="usb-card-write",
    lines=(f"a new open of {LAB_FILE} replaces it",),
    covers=["card_over_usb/replace"],
)
def test_replaced(bench: Bench) -> list[str]:
    """A new look pack replaces the one on the card."""
    return lab(bench)


@case(
    "card over USB",
    on=EMULATOR,
    not_on_camera="it sends the camera damaged and refused requests; card over USB.write and remove run on the camera",
    tool="usb-card-write",
    lines=(
        "a path off the list",
        "a picture folder of 2 digits",
        "another file in a picture folder",
        "a folder that climbs",
        "a longer name than the list",
        "a path of 101 B",
    ),
    covers=["card_over_usb/unknown-file"],
)
def test_refuses_other_files(bench: Bench) -> list[str]:
    """The camera writes no file that it does not know."""
    return lab(bench)


@case(
    "card over USB",
    on=EMULATOR,
    not_on_camera="it sends the camera damaged and refused requests; card over USB.write and remove run on the camera",
    tool="usb-card-write",
    lines=("remove an unlisted path",),
    covers=["card_over_usb/remove-photo"],
)
def test_does_not_remove_a_photo(bench: Bench) -> list[str]:
    """The camera does not remove a photo for the computer."""
    return lab(bench)


@case(
    "card over USB",
    on=EMULATOR,
    not_on_camera="it sends the camera damaged and refused requests; card over USB.write and remove run on the camera",
    tool="usb-card-write",
    lines=("the refusals left the card as it was",),
    covers=["card_over_usb/unknown-file"],
)
def test_a_refusal_changes_nothing(bench: Bench) -> list[str]:
    """After a file that the camera refused, my card is as it was."""
    return lab(bench)


def write_and_remove(c: CameraCase) -> dict[str, Any]:
    """Write ``FILE``, read it back and remove it; what was found. The camera's file system may keep a change of the
    directory for a moment before the card has it."""
    can = camcard.can_write(c.lab.peek)
    c.require("a firmware that writes card files", can, can)
    names = c.lab.root_files()
    c.require(f"no {FILE} on the card", FILE not in map(str.upper, names), names)
    c.env.write_card_file(FILE, DATA)
    c.lab.until(lambda: FILE in c.lab.root_files())
    camrecipes.wait_card_idle(c.env.cam)
    began = time.monotonic()
    wrong = c.notes.setdefault("reads that differ", [])

    def same() -> bool:
        """The card has the bytes; a read that differs goes into the notes: its time and its bytes."""
        got = c.lab.read_file(FILE)
        if got != DATA:
            wrong.append({"s": round(time.monotonic() - began, 1), "bytes": got.hex()})
        return got == DATA

    if not c.lab.until(same):  # nobody knows whose it is: it stays
        return {
            "same": False,
            "before": sorted(names),
            "after": sorted(c.lab.root_files()),
        }
    c.lab.remove_file(FILE)
    c.lab.until(lambda: FILE not in c.lab.root_files())
    after = sorted(c.lab.root_files())
    return {"same": True, "before": sorted(names), "after": after}


@case(
    "card over USB",
    on=CAMERA,
    seconds=180,
    shares="card file",
    cable=True,
    covers=[
        "card_over_usb/write",
        "camera_api/write-card",
        "camera_api/read-file",
        "camera_api/root-files",
    ],
)
def test_write(c: CameraCase) -> None:
    """My computer puts a file on the card through the camera, byte for byte."""
    found = c.once("card file", write_and_remove)
    c.measure("the bytes read back are those written", found["same"], True)


@case(
    "card over USB",
    on=CAMERA,
    seconds=0,
    shares="card file",
    cable=True,
    covers=["card_over_usb/remove", "camera_api/remove-file"],
)
def test_remove(c: CameraCase) -> None:
    """My computer takes that file off the card again, and no other."""
    found = c.once("card file", write_and_remove)
    c.measure("the files in the card's root", found["after"], found["before"])
