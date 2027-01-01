"""The steps on the camera after a write: the one source for the command line, the installer page and the documents.

Each step is a ``Step``: an id that does not change and the text a user reads. The command line prints the texts
(``epm2mod install``, ``films set``, ``restore``) and puts them in ``--json``; the installer page gets them from the
server (``serve.Job.state``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

#: The menu path that resets the camera's settings, for the steps after Olympus's original firmware is installed.
RESET = (
    "Note that this also resets your own settings. To reset the settings that EPM2Mod added, go to "
    "MENU → SETUP → camera 1 tab → Reset/Myset → set Reset to Full → OK → Yes → OK."
)

#: The menu path that loads the look pack into the camera, in the camera's menu names. The site shows the same
#: path; a lint test checks that every copy matches.
LOAD_LOOKS_PATH = "MENU → SETUP → Custom Menu → J. Utility → Load Looks → Load → OK"

#: The step that loads the look pack, with the way to show the Custom Menu tab first.
LOAD_LOOKS = (
    "If MENU → SETUP has no Custom Menu tab (gears icon), turn it on first: "
    "MENU → SETUP → Setup Menu (wrench tab) → Menu Display → Custom Menu → On. "
    f"Then go to {LOAD_LOOKS_PATH}. The row reads Loaded."
)


@dataclass(frozen=True)
class Step:
    """One step on the camera.

    Attributes:
        id: what the step does, for a program: ``copy``, ``eject``, ``insert``, ``flash``, ``wait``, ``restart``,
            ``check-firmware``, ``reset-settings``, ``load-films``, ``check-art``.
        text: what the user reads.
    """

    id: str
    text: str

    def to_json(self) -> dict[str, Any]:
        """Return the step for ``--json`` and the installer page."""
        return {"id": self.id, "text": self.text}


def _start(copy: str | None, ejected: bool) -> list[Step]:
    """Return the steps that get the card from the computer into the camera's hands."""
    steps = [Step("copy", copy)] if copy is not None else []
    if ejected:
        steps.append(Step("eject", "Take the card out of the computer."))
    else:
        steps.append(
            Step(
                "eject",
                "Eject the card (Mac: ⏏ in Finder. Windows: right-click → Eject. Linux: ⏏ in the file manager) and take it out.",
            )
        )
    return steps


def copy_text(names: list[str], source: str | None = None) -> str:
    """Return the copy step for files that were not written to a card: their names (and where they are), to the top
    of the card."""
    where = f" from {source}" if source else ""
    return f"Copy {' and '.join(names)}{where} to the top of the SD card."


def firmware_reads(label: str | None) -> str:
    """Return what the camera's Firmware screen reads after the flash: the build's label, or ``Body : 1.6``.

    Args:
        label: the build's label (``BuildDescription.label``), or None for a build without one and for Olympus's
            original firmware.
    """
    return "Body : 1.6" if label is None else f"Body : 1.6  EPM2Mod {label}"


def flash_steps(
    *,
    films: bool,
    firmware: str,
    art_shows: str,
    copy: str | None = None,
    ejected: bool = False,
    reset: bool = False,
) -> list[Step]:
    """Return the steps that install a firmware file on the camera.

    Args:
        films: True if a film file goes with the firmware: then the steps load it.
        firmware: what the Firmware screen reads after the flash (``firmware_reads``).
        art_shows: what the ART menu shows at the end (``catalogue.art_check``); the step is left out when
            neither a film file nor Olympus's firmware is written.
        copy: the text of a first step that copies the files to the card, or None if they are on the card.
        ejected: True if the card was ejected already.
        reset: True for Olympus's original firmware: then a step resets the settings that EPM2Mod stored.
    """
    steps = _start(copy, ejected) + [
        Step(
            "insert",
            "Open the cover on the bottom of the camera, insert a charged battery and the SD card, and close the cover.",
        ),
        Step(
            "flash",
            "Press and hold OK (the center of the arrow pad). While holding OK, press and hold ON/OFF too. "
            "Keep holding both until the orange light on the front stays lit, then let go of both.",
        ),
        Step(
            "wait",
            "Wait 1 to 2 minutes until the light blinks. Do not touch or turn off the camera while the light is lit.",
        ),
        Step(
            "restart",
            "Press ON/OFF to turn the camera off, then press it again to turn it back on.",
        ),
        Step(
            "check-firmware",
            "Find the MENU button at the lower left of the arrow pad. "
            f"Go to MENU → SETUP → wrench tab → Firmware and check that it reads {firmware}.",
        ),
    ]
    if reset:
        steps.append(Step("reset-settings", RESET))
    if films:
        steps.append(Step("load-films", LOAD_LOOKS))
    # A firmware-only install keeps the film simulations the camera already holds, so the ART menu is not known here.
    if films or reset:
        steps.append(Step("check-art", f"Check that MENU → ART shows {art_shows}"))
    return steps


def film_steps(
    *,
    art_shows: str,
    copy: str | None = None,
    ejected: bool = False,
) -> list[Step]:
    """Return the steps that load a film file into a camera that runs EPM2Mod (``films set``)."""
    return _start(copy, ejected) + [
        Step("insert", "Put the card in the camera and switch it on."),
        Step("load-films", LOAD_LOOKS),
        Step("check-art", f"Check that MENU → ART shows {art_shows}"),
    ]
