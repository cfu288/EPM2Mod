"""The ``epm2mod`` command: it parses the arguments, calls the package's functions and formats their results.

The commands are in ``COMMANDS``, grouped by who uses them; ``epm2mod --help`` shows the groups (outside a checkout
only the commands for camera owners), and ``readme.cli_reference`` writes the CLI reference page from the same
definitions. The rules that every command follows:

1. Destinations: ``--card DIR`` is the top folder of an SD card; ``-o FILE`` is always a file, and never one on a
   listed SD card.
2. Results go to stdout; progress, hints and the camera steps go to stderr.
3. ``--json`` prints one document on stdout, on success and on failure (``SCHEMA``, ``COMMON_JSON``).
4. Exit statuses: ``EXIT_STATUSES`` (``errors``).
5. ``--dry-run`` on every command that writes: what would be written; nothing is written.
6. No prompts.
7. Usage lines, examples and hints name the program as the launcher calls it (``PROG_ENV``).

This module holds no knowledge of where the data is: it asks the locator (``catalogue.locate``) for everything. The
locations come from the project manifest and from the arguments ``--project``, ``--cache``, ``--stock`` and
``--out-dir``.
"""

from __future__ import annotations

import argparse
import datetime
import contextlib
import csv
import io
import json
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import traceback
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NoReturn

from . import __version__, camera_steps, catalogue, container, readme
from .builds import (
    NO_STABILIZER,
    BuildDescription,
    check_test_date,
    description_path,
    pinned_description,
)
from .cardio import FIRMWARE, Planned, output_path
from .catalogue import Locator
from .errors import (
    DIFFERS,
    INTERNAL,
    INTERRUPTED,
    BuildCheckError,
    BuildError,
    Epm2ModError,
    FileError,
    NotFoundError,
    RepositoryError,
    UnavailableError,
    UsageError,
)
from .eventlog import Dictionary, compact, decode, expand, load_dictionary
from .fileio import (
    read_bytes,
    read_json,
    read_text,
    write_bytes,
    write_json,
    write_text,
)
from .hashing import sha256_bytes
from .logsummary import summarize
from .label import check_label, label_of_file
from .looks import records
from .looks.records import Firmware
from .paths import MANIFEST, RepoPaths
from .pipeline import (
    FileReport,
    Inspection,
    MakeResult,
    Outcome,
    check_free_space,
    build_image,
    check_in_emulator,
    clear_outputs,
    image_path,
    inspect_card,
    inspect_file,
    install,
    load_specs,
    make,
    record_test,
    restore,
    set_films,
)
from .spec import apply_specs, load_spec
from .stock import STOCK_FIRMWARE, fetch, obtain_stock, read_stock, stock_path

#: The version of the ``--json`` documents. A removed or renamed key, or a changed type, raises it; an added key
#: does not, and readers ignore keys they do not know.
SCHEMA = 2
#: The environment variable by which a launcher gives the name it is called by, for usage lines, examples and hints.
PROG_ENV = "EPM2MOD_PROG"
#: The program's name when no launcher names it.
PROG = "epm2mod"


def prog() -> str:
    """Return the program's name for usage lines, examples and hints: the launcher's (``PROG_ENV``), or ``epm2mod``."""
    return os.environ.get(PROG_ENV) or PROG


def run_name() -> str:
    """Return how the reader starts the program in a hint or message: the launcher's name, or ``uv run epm2mod``."""
    return os.environ.get(PROG_ENV) or "uv run " + PROG


def named(text: str, name: str) -> str:
    """Return ``text`` with each command line that starts with ``epm2mod`` started with ``name``."""
    if name == PROG:
        return text
    if text.startswith(PROG + " "):
        text = name + text[len(PROG) :]
    return text.replace(f"'{PROG} ", f"'{name} ")


class Context:
    """What a command gets besides its arguments: the locator, found when it is first needed."""

    def __init__(self, find: Callable[[], Locator] = catalogue.locate) -> None:
        """Keep the function that finds the locator."""
        self._find = find
        self._found: Locator | None = None
        self._locations: dict[str, Path] = {}

    @property
    def locator(self) -> Locator:
        """The locator of the data (``catalogue.locate``), with the locations that the arguments give.

        Raises:
            RepositoryError: if there is no source of the data.
        """
        if self._found is None:
            found = self._find()
            self._found = (
                found.with_locations(**self._locations) if self._locations else found
            )
        return self._found

    def use(self, **locations: str | None) -> None:
        """Use the locations that the arguments give (``cache``, ``stock``, ``out_dir``; None: the manifest's)."""
        self._locations = {
            key: Path(value) for key, value in locations.items() if value is not None
        }
        if self._found is not None and self._locations:
            self._found = self._found.with_locations(**self._locations)

    def checkout(self) -> RepoPaths:
        """Return the checkout, for a developer or release command.

        Raises:
            RepositoryError: outside a checkout (exit status 6).
        """
        return self.locator.checkout()

    def has_checkout(self) -> bool:
        """Return True if the commands run in a checkout (else ``--help`` shows the commands for camera owners only)."""
        try:
            return self.locator.kind == "checkout"
        except RepositoryError:
            return False


Handler = Callable[[argparse.Namespace, Context], int]


@dataclass(frozen=True)
class Command:
    """One command of ``epm2mod``.

    Attributes:
        name: the command's name; a sub-command is ``films set``.
        group: who uses it: one of ``GROUPS``.
        summary: one line for the list of commands.
        output: what it writes or prints by default.
        checkout: True if it needs a checkout of the repository.
        network: when it uses the network, or "" for never.
        examples: one or two command lines, which start with ``epm2mod``.
        json: the keys of its ``--json`` document beside ``COMMON_JSON``, nested keys included (``files[].path``:
            the key ``path`` of each item of the list ``files``; ``build.name``: the key ``name`` of the object
            ``build``), or {} for no ``--json``.
        exits: what each exit status other than 0 and 2 means for it.
        guide: the manifest key of its developer guide, or "" for none.
    """

    name: str
    group: str
    summary: str
    output: str
    checkout: bool
    network: str
    examples: tuple[str, ...]
    json: dict[str, str] = field(default_factory=dict)
    exits: dict[int, str] = field(default_factory=dict)
    guide: str = ""


OWNERS, DEVELOPERS, RELEASES = (
    "For camera owners",
    "For developers",
    "For releases",
)
#: The groups of commands, in the order ``--help`` shows them.
GROUPS = {
    OWNERS: "work from the release folder, no checkout",
    DEVELOPERS: "need a checkout",
    RELEASES: "need a checkout",
}
#: The exit statuses of every command: what each one means, and what a caller does.
EXIT_STATUSES: dict[int, tuple[str, str]] = {
    0: ("done (also: an empty cards list)", ""),
    1: (
        'a check found a difference or a problem (generate --check, inspect "will not work", '
        "release not ready)",
        "show it; like diff and grep",
    ),
    2: ("wrong usage", "fix the command"),
    3: (
        "not found: no such path, file not recognized, unknown build",
        "fix the name or path",
    ),
    4: (
        "refused; a named flag overrides it (--allow-untested)",
        "ask the user, then pass the flag",
    ),
    5: (
        "not safe: a checksum, read-back or download sha256 differs, firmware for another model",
        "stop; never retry with a flag",
    ),
    6: (
        "environment: no network, no checkout, the card is not a camera card, not writable or full",
        "fix the setup, then retry",
    ),
    7: (
        "failed: an input is wrong (a build description, a patch spec, a fit, a file that does not fit)",
        "fix the input",
    ),
    INTERNAL: ("internal error (an uncaught exception)", "check the traceback"),
    INTERRUPTED: ("interrupted (any signal); no file half-written", ""),
}
#: The keys of every ``--json`` document.
COMMON_JSON = {
    "schema": f"the version of the document: {SCHEMA}",
    "command": "the command, like films set (null for a usage error before the command is known)",
    "version": "the tool's version",
    "ok": "true if the command did its work (exit status 0)",
    "error": "only on failure: what went wrong",
    "error.code": "a stable name of the kind of failure",
    "error.exit": "the exit status",
    "error.message": "the message, as on stderr",
    "error.override": "the flag that overrides a refusal (exit status 4), else null",
}
_DOWNLOAD = "when original Olympus firmware is not downloaded yet"
#: The suffix of the camera log entry that `release record` writes.
_MARKDOWN = ".md"
_FILES = {
    "files": "each file written, or with --dry-run to be written",
    "files[].path": "where it goes",
    "files[].role": "firmware or films",
    "files[].size": "its size in bytes",
    "files[].sha256": "its sha256 (null for a dry run of a build that is not camera-tested)",
    "files[].replaced": "true if a different file of that name was there and is replaced",
    "files[].unchanged": "true if that file already held these bytes: it was not written again",
}
_STEPS = {
    "camera_steps": "the steps on the camera",
    "camera_steps[].id": "what the step does, for a program (eject, flash, load-films, ...)",
    "camera_steps[].text": "what the user reads",
}
_BUILD = {
    "build": "the build",
    "build.name": "its name",
    "build.what": "what it gives the user",
    "build.sha256": "the sha256 of its firmware (null if it is not camera-tested)",
    "build.tested": "true if it passed a camera test",
    "build.camera_tested": "the date of that test, or null",
    "build.label": "the label on the camera's Firmware screen, or null",
}
_FILMS = {
    "films": "the film simulations in the look pack",
    "films[].art": "the ART slot, 1 to 12",
    "films[].name": "the name the camera shows",
    "slots": "the 12 ART slots after Load Looks (an empty list if no look pack is written)",
    "slots[].art": "the slot, 1 to 12",
    "slots[].entry": "its Olympus art filter",
    "slots[].film": "the name of its film simulation, or null if it keeps its Olympus art filter",
}
_CARD_WRITE = {
    "dry_run": "true if nothing was written",
    "card": "the card, or null",
}
_EJECT = {
    "ejected": "true if the card was ejected",
    "eject_error": "why the card was not ejected after --eject (the files are written), else null",
    "kept": "the new name of the look pack that was on the card, when it holds your own LUTs that the new one lacks, else null",
}
_REMOVED = {"removed": "the extra files removed from DCOLYMP"}
_FIRMWARE = {
    "firmware": "the version of the camera's firmware that the look pack is for",
    "firmware_from": "where that version comes from: option (--firmware), camera, oldest (the camera does not give its version), card (its update file) or newest",
}
_FILMS_SET_JSON = {**_CARD_WRITE, **_FIRMWARE, **_FILES, **_FILMS, **_EJECT, **_STEPS}
_SET_EXITS = {
    4: "the camera's firmware is too old for the look pack or for a film simulation",
    6: "the card is not a camera card, not writable or full",
}

COMMANDS: dict[str, Command] = {
    command.name: command
    for command in (
        Command(
            "cards",
            OWNERS,
            "List the SD cards in this computer.",
            "a line per card: its name, size, free space and folder",
            False,
            "",
            ("epm2mod cards",),
            {
                "cards": "the cards",
                "cards[].path": "the top folder of the card",
                "cards[].name": "the card's name",
                "cards[].size": "its size in bytes",
                "cards[].free": "its free space in bytes",
                "cards[].label": "the line that the text output shows",
            },
        ),
        Command(
            "install",
            OWNERS,
            "Write EPM2Mod to the SD card, and the look pack if --film or --olympus-filters is given.",
            "the firmware on the card, the look pack if one is asked for, and what each of the 12 ART slots will "
            "hold; then the camera steps",
            False,
            _DOWNLOAD,
            (
                "epm2mod install --card /path/to/card",
                "epm2mod install --card /path/to/card --film ART1=portra-400 --film ART2=velvia",
                "epm2mod install --card /path/to/card --olympus-filters",
                "epm2mod install --card /path/to/card --build NAME --image NAME.BIN --sha256 HEX",
            ),
            {
                **_CARD_WRITE,
                **_BUILD,
                **_FILES,
                **_REMOVED,
                **_FILMS,
                **_EJECT,
                **_STEPS,
            },
            {
                3: "no build of that name",
                4: "a build without a passed camera test, without --allow-untested",
                5: "a read-back or the sha256 of the result differs, or the firmware is for another model",
                6: "no network, or the card is not a camera card, not writable or full",
            },
        ),
        Command(
            "films",
            OWNERS,
            "List the film simulations and the 12 ART slots.",
            "a line per film simulation: menu name, command-line name, film, type, and the license of a film "
            "simulation with its own terms; then a line per ART slot with its Olympus art filter",
            False,
            "",
            ("epm2mod films",),
            {
                "films": "the film simulations",
                "films[].id": "the command-line name",
                "films[].name": "the menu name",
                "films[].film": "the film",
                "films[].kind": "the type",
                "films[].medium": "the film and print stock it simulates, such as slide or negative on a named paper",
                "films[].note": "a remark, or empty text",
                "films[].license": "the license of a film simulation with its own terms, or empty text",
                "films[].revision": "its newest revision",
                "slots": "the 12 ART slots",
                "slots[].art": "the slot, 1 to 12",
                "slots[].entry": "its Olympus art filter",
            },
        ),
        Command(
            "films set",
            OWNERS,
            "Write only the look pack.",
            "the look pack on the card or at FILE, and what each of the 12 ART slots will hold; then the camera "
            "steps",
            False,
            "",
            (
                "epm2mod films set --card /path/to/card --film ART2=velvia --film ART6=double-x",
                "epm2mod films set -o EPM2LOOK.BIN --film ART1=portra-400",
                "epm2mod films set --card /path/to/card --olympus-filters",
            ),
            _FILMS_SET_JSON,
            _SET_EXITS,
        ),
        Command(
            "restore",
            OWNERS,
            "Write original Olympus firmware to remove EPM2Mod.",
            "the original firmware on the card or at FILE; then the camera steps",
            False,
            _DOWNLOAD,
            (
                "epm2mod restore --card /path/to/card",
                "epm2mod restore -o E1019999.BIN",
            ),
            {**_CARD_WRITE, **_FILES, **_REMOVED, **_EJECT, **_STEPS},
            {
                5: "the download or a read-back differs",
                6: "no network, or a card problem",
            },
        ),
        Command(
            "inspect",
            OWNERS,
            "Inspect a firmware file, look pack, or SD card.",
            "a report per file (what it is, what it holds, and its sha256) and what will not work",
            False,
            "",
            ("epm2mod inspect --card /path/to/card", "epm2mod inspect E1019999.BIN"),
            {
                "card": "the card, or null",
                "files": "a report per file",
                "files[].path": "the file",
                "files[].kind": "firmware or films",
                "files[].size": "its size in bytes",
                "files[].sha256": "its sha256",
                "files[].model": "the camera model of a firmware file, else null",
                "files[].build": "the build a firmware file is (a build name, or Olympus original), or null",
                "files[].version": "the firmware's version, or null",
                "files[].checksums_ok": "for a firmware file, true if every block's checksum is right, else null",
                "files[].films": "the film simulations in a look pack",
                "files[].films[].art": "the ART slot",
                "files[].films[].name": "the name the camera shows",
                "files[].films[].kind": "color or black-and-white",
                "files[].films[].revision": "its revision, or null: your own LUT, or an older look pack",
                "files[].problem": "what is wrong with the file, or null",
                "problems": "what will not work, in words",
            },
            {
                1: "something will not work (see problems)",
                3: "no such file, a file it does not know, or a card with neither file",
            },
        ),
        Command(
            "serve",
            OWNERS,
            "Open the installer page in the browser.",
            "the page's address; the page writes the card",
            False,
            _DOWNLOAD,
            ("epm2mod serve", "epm2mod serve --no-browser --port 8765"),
        ),
        Command(
            "build",
            DEVELOPERS,
            "Make, check and pin firmware builds (list, make, lint, check, pin, apply).",
            "nothing by itself: give an action",
            True,
            "",
            ("epm2mod build --help",),
            guide="build_guide",
        ),
        Command(
            "build make",
            DEVELOPERS,
            "Make a build into the output folder.",
            "NAME.BIN, and DCOLYMP with the firmware as on the card, in the output folder",
            True,
            _DOWNLOAD,
            (
                "epm2mod build make epm2mod-2026.11.19",
                "epm2mod build make debug-log -o E1019999.BIN",
            ),
            {
                "dry_run": "true if nothing was written",
                **_BUILD,
                "sha256": "the firmware's sha256 (null for a dry run of a candidate)",
                **_FILES,
            },
            {3: "no build of that name", 5: "the result is not the recorded build"},
        ),
        Command(
            "build list",
            DEVELOPERS,
            "List the build descriptions and the pinned one.",
            "a line per build",
            True,
            "",
            ("epm2mod build list",),
            {
                "pinned": "the name of the pinned build",
                "builds": "the builds",
                **{
                    f"builds[].{key[len('build.'):]}": text
                    for key, text in _BUILD.items()
                    if key != "build"
                },
                "builds[].specs": "the number of its patch specs",
            },
        ),
        Command(
            "repo",
            DEVELOPERS,
            "Set up and check the checkout (init, generate, check, fetch-stock).",
            "nothing by itself: give an action",
            True,
            "",
            ("epm2mod repo --help",),
            guide="repo_guide",
        ),
        Command(
            "repo init",
            DEVELOPERS,
            "Set up a checkout: MN103 binutils, Node, emulator, stock Olympus firmware, "
            "firmware map, and commit hooks.",
            "a line per item; with --check, what is present and what is missing, and nothing is changed",
            True,
            "for what is missing: stock Olympus firmware, git submodules, and a Node version through nvm",
            ("epm2mod repo init", "epm2mod repo init --check"),
            {},
            {1: "with --check: an item is missing"},
        ),
        Command(
            "build lint",
            DEVELOPERS,
            "Print what in a build may be harmful and is not proven safe.",
            "WARN lines: jumps from early-loaded to late-loaded code, first code. "
            "Warnings do not change the exit status",
            True,
            "",
            ("epm2mod build lint NAME",),
            {},
            {
                6: "the report cannot be made (stock Olympus firmware or MN103 objdump is missing)"
            },
        ),
        Command(
            "build check",
            DEVELOPERS,
            "Run free-space, load-order, boot, and update-path checks on a built firmware image in the emulator.",
            "a line per check; nothing is written",
            True,
            "",
            ("epm2mod build check NAME", "epm2mod build check NAME --disable-ibis"),
            {
                "build": "the name of the build, with the variant's ending",
                "passed": "true if every check passed",
                "checks": "the result line of each check that ran, in order",
                "problem": "the report of the check that failed, else null",
            },
            {
                1: "a check failed: do not flash the build",
                3: "no build of that name, or it is not made yet",
                6: "the emulator is not set up",
            },
        ),
        Command(
            "build pin",
            DEVELOPERS,
            "Record a passed camera test and pin the build.",
            "the build description with the test record, and the pointer to the pinned build",
            True,
            "",
            ("epm2mod build pin NAME --date 2026-11-19 --sha256 HEX",),
            {},
            {5: "the build does not give that sha256"},
        ),
        Command(
            "build apply",
            DEVELOPERS,
            "Apply patch specs without a build description.",
            "the firmware file at FILE",
            True,
            "",
            (
                "epm2mod build apply SPEC --from OLY_E_101_1600_0000_0000.BIN -o test.BIN",
            ),
            {},
            {
                3: "the --from file is missing",
                5: "the result is not the sha256 the spec states",
            },
        ),
        Command(
            "repo check",
            DEVELOPERS,
            "Run the hard checks that CI runs (the project's CI script): run it before a pull request.",
            "a heading per step, and the whole output of a step that fails",
            True,
            "for the base commit (origin's main) and, the first time, the web packages",
            (
                "epm2mod repo check",
                "epm2mod repo check python",
                "epm2mod repo check web",
            ),
            {},
            {1: "a check failed or could not run"},
        ),
        Command(
            "repo fetch-stock",
            DEVELOPERS,
            "Download stock Olympus firmware for the pinned build and verify it.",
            "the firmware in the cache folder, and its path",
            True,
            _DOWNLOAD,
            ("epm2mod repo fetch-stock",),
            {
                "path": "where the file is kept",
                "sha256": "its sha256",
                "downloaded": "true if it was downloaded now",
                "dry_run": "true if nothing was downloaded",
            },
            {5: "the download is not the right file", 6: "no network"},
        ),
        Command(
            "look",
            DEVELOPERS,
            "Make a look pack from fit files (pack).",
            "nothing by itself: give an action",
            True,
            "",
            ("epm2mod look --help",),
            guide="look_guide",
        ),
        Command(
            "look pack",
            DEVELOPERS,
            "Write a look pack from a look list of fit files for film simulations not in the catalog yet.",
            "the look pack on the card or at FILE; then the camera steps",
            True,
            "",
            ("epm2mod look pack LIST --card /path/to/card",),
            _FILMS_SET_JSON,
            _SET_EXITS,
        ),
        Command(
            "lut",
            DEVELOPERS,
            "Fit a .cube LUT or a HaldCLUT .png as a film simulation, and choose the fitter's settings (convert, tune, camera-check, refit-model).",
            "nothing by itself: give an action",
            True,
            "",
            ("epm2mod lut --help",),
            guide="lut_guide",
        ),
        Command(
            "lut convert",
            DEVELOPERS,
            "Fit a .cube LUT or a HaldCLUT .png as a film simulation, as the website does, and score it.",
            "the fit file, the score of each color group against its limit, and the warnings the website shows",
            True,
            _DOWNLOAD,
            (
                "epm2mod lut convert Look.cube",
                "epm2mod lut convert Look.cube --json",
                "epm2mod lut convert 'Kodak Portra 400 2.png'",
            ),
            {
                "name": "the LUT's file name",
                "converted": "the log curve the LUT was converted from (F-Log2C or F-Log2), or null",
                "grade": "close, approximate or poor, from the natural colors",
                "regions": "the color groups that the website shows",
                "regions[].id": "the group's id",
                "regions[].label": "its name on the website",
                "regions[].n": "how many test colors it holds",
                "regions[].mean": "the mean color difference (ΔE2000) between the camera and the LUT",
                "regions[].p95": "the 95th percentile of the same",
                "regions[].over": "true if the mean reaches 3, where colors look noticeably different",
                "highlight_shift": "how much lighter the camera makes the LUT's near-white grays (L*)",
                "at_limit": "true if the LUT asks for more saturation than the camera gives",
                "warnings": "the website's notes for this fit, then one line per group over its limit",
                "seconds": "how long the fit took",
                "fit_file": "the fit file written",
            },
            {
                1: "a color group is over its limit or the website would show a note",
                7: "the file is not a .cube LUT or a HaldCLUT, or it is made for a linear tone curve",
            },
        ),
        Command(
            "lut tune",
            DEVELOPERS,
            "Fit every test LUT with each configuration of the fitter and keep the winner by the fixed rule.",
            "the configurations and their verdicts; the fitter's settings file and its evidence table",
            True,
            _DOWNLOAD,
            ("epm2mod lut tune", "epm2mod lut tune --luts /path/to/luts --jobs 24"),
            {
                "winner": "the winning configuration, or null if none passes",
                "rows": "each configuration",
                "rows[].name": "its name",
                "rows[].passes": "true if it passes the rule",
                "rows[].sum": "its natural, skin, highlights, gray tint, bright warm and a tenth of red clip, summed over the LUTs",
                "rows[].failure": "why it fails, or an empty string",
                "rows[].seconds": "its slowest fit in the website's code path, or null if not timed",
            },
            {1: "no configuration passes the rule: the settings file is unchanged"},
        ),
        Command(
            "lut camera-check",
            DEVELOPERS,
            "Develop the test RAW on the camera with the fitted test LUTs over the USB cable, with no hands, and score the JPEGs.",
            "each ART slot's color groups: camera against model and against the LUT; the camera-log lines",
            True,
            _DOWNLOAD,
            ("epm2mod lut camera-check --log LOG",),
            {
                "natural": "the color difference of this run's Natural JPEG from the model's reading",
                "slots": "each ART slot",
                "slots[].art": "its ART entry, 1 to 12",
                "slots[].name": "its name on the camera",
                "slots[].regions": "its color groups",
                "slots[].regions[].id": "the group's id",
                "slots[].regions[].label": "its name on the website",
                "slots[].regions[].n": "how many test colors it holds",
                "slots[].regions[].camera_model": "the mean color difference of the camera from the model",
                "slots[].regions[].limit": "the most that camera_model may be",
                "slots[].regions[].camera_lut": "the mean color difference of the camera from the LUT",
                "slots[].regions[].over": "true if camera_model is over its limit",
                "slots[].failed": "the groups over their limit",
                "passed": "true if no group of any slot is over its limit",
            },
            {
                1: "a color group of a slot is over its limit",
                6: "no camera in Storage mode, no plug-in in MTP on macOS, a screen or the switch between Storage and MTP was not as expected, or the JPEGs did not all come",
            },
        ),
        Command(
            "lut refit-model",
            DEVELOPERS,
            "Refit the LUT fitter's camera model to the JPEGs of a camera check, for lut tune --model.",
            "each color group's camera-to-model difference before and after; the refitted model file",
            True,
            _DOWNLOAD,
            (
                "epm2mod lut refit-model output/lut-check/20261213-215400 -o /path/to/camera-model",
            ),
            {
                "before": "per color group, the mean color difference of the camera from the model",
                "after": "the same, with the refitted model",
                "model": "the model file written",
            },
            {7: "the folder does not hold the 13 JPEGs of a camera check"},
        ),
        Command(
            "repo generate",
            DEVELOPERS,
            "Write the generated parts of the documents and the CLI reference.",
            "the files it wrote; with --check, the files that differ",
            True,
            "",
            ("epm2mod repo generate", "epm2mod repo generate --check"),
            {},
            {1: "with --check: a file differs from the generated one"},
        ),
        Command(
            "log",
            DEVELOPERS,
            "Read camera logs and keep their dictionaries (decode, compact).",
            "nothing by itself: give an action",
            True,
            "",
            ("epm2mod log --help",),
            guide="log_guide",
        ),
        Command(
            "log decode",
            DEVELOPERS,
            "Decode a camera log file (EPM2LOG.BIN).",
            "a short report",
            True,
            "",
            ("epm2mod log decode EPM2LOG.BIN", "epm2mod log decode EPM2LOG.BIN --json"),
            {
                "events": "the events in order, each an object with the keys that the event dictionary gives it",
            },
        ),
        Command(
            "log compact",
            DEVELOPERS,
            "Compact archived event dictionaries by storing each event and table once in the definitions file.",
            "a line per file it wrote; with --dry-run, per file it would write",
            True,
            "",
            ("epm2mod log compact FILE",),
            {},
            {
                7: "a file is the current dictionary or the definitions file, or is not there"
            },
        ),
        Command(
            "camera",
            DEVELOPERS,
            "Run shell lines on a camera over USB, from a guarded list (run, snapshot, diff, restore, commands).",
            "nothing by itself: give an action (run, snapshot, diff, restore or commands)",
            True,
            "",
            ("epm2mod camera run --help",),
            guide="cam_guide",
        ),
        Command(
            "camera run",
            DEVELOPERS,
            "Run a script of allowlisted shell lines on the camera over USB (MTP, or Storage where this computer has "
            "the shell there).",
            "each line and its answer, also in the transcript file; with --dry-run, the lines it would send",
            True,
            "",
            (
                "epm2mod camera run SCRIPT --dry-run",
                "epm2mod camera run SCRIPT",
            ),
            {},
            {
                1: "an expect, save or until step failed",
                6: "no camera in USB mode MTP (or Storage), no agent on macOS, a USB error, or a line that the "
                "shell answered with an error (its text is in the transcript)",
                7: "the script has a bad step, or the guard refuses one of its lines: nothing is sent; a line "
                "with a {NAME} value can still be refused during the run, after the lines before it were sent",
            },
        ),
        Command(
            "camera snapshot",
            DEVELOPERS,
            "Save the camera's settings, counters, lens data and battery over USB to a JSON file.",
            "the JSON file; with --dry-run, the lines it would send",
            True,
            "",
            (
                "epm2mod camera snapshot BEFORE --dry-run",
                "epm2mod camera snapshot BEFORE",
            ),
            {},
            {
                6: "no camera in USB mode MTP (or Storage), no agent on macOS, a USB error, or a settings table "
                "that ends before @E",
                7: "the guard refuses one of the lines (with --dry-run too)",
            },
        ),
        Command(
            "camera diff",
            DEVELOPERS,
            "Show the settings and values that differ between two snapshots.",
            "a line per changed setting (with its name where the project has one) or value",
            True,
            "",
            ("epm2mod camera diff BEFORE AFTER",),
            {
                "differences": "a line per changed setting or value, as the text output shows them"
            },
            {1: "the snapshots differ"},
        ),
        Command(
            "camera restore",
            DEVELOPERS,
            "Put the camera's settings back to a snapshot of the same camera, save them in the camera, then read "
            "them again and compare.",
            "a line per setting that went back, that the camera changes by itself, and that is not back; with "
            "--dry-run, a line per value it would write",
            True,
            "",
            (
                "epm2mod camera restore BEFORE --dry-run",
                "epm2mod camera restore BEFORE",
            ),
            {},
            {
                1: "something is not back: its line says why",
                6: "no camera in USB mode MTP (or Storage), no agent on macOS, a USB error, or the camera did not "
                "save: run the command again",
                7: "the snapshot is of another camera, names no camera, or holds other settings than this firmware: "
                "nothing is written",
            },
        ),
        Command(
            "camera get",
            DEVELOPERS,
            "Read one of the camera's settings by its id over USB mode MTP. The ids are in the camera shell reference.",
            "one line: the setting and its value, with the stored value (the one a mode change brings back) when it "
            "differs",
            True,
            "",
            ("epm2mod camera get 6", "epm2mod camera get 6 --json"),
            {
                "id": "the setting's id",
                "name": "the setting's name, or its id when it has none",
                "current": "the value in use",
                "stored": "the value a mode change brings back; null for an id above 700",
            },
            {
                6: "no camera in USB mode MTP, no agent, or a firmware without usb-tools",
                7: "the allow-list does not hold that id",
            },
        ),
        Command(
            "camera set",
            DEVELOPERS,
            "Change camera settings by id over USB mode MTP and read them back. It takes only the ids and values of "
            "the allow-list, and the value that the camera has now. The camera saves them when it switches off or "
            "restarts.",
            "a line per setting: the new value and the old one, to put it back; with --dry-run, what it would write",
            True,
            "",
            (
                "epm2mod camera set 6 1536 --dry-run",
                "epm2mod camera set 6 1536",
                "epm2mod camera set 384 2 385 0",
            ),
            {
                "settings": "each setting: id, name, current, stored, was_current and was_stored"
            },
            {
                2: "an id without a value, or an id given twice",
                6: "no camera in USB mode MTP, no agent, a firmware without usb-tools, or a value did not read back: "
                "the old values are on stderr",
                7: "the allow-list refuses an id or a value: nothing is written",
            },
        ),
        Command(
            "camera restart",
            DEVELOPERS,
            "Restart the camera over USB mode MTP with the cable left in: it waits until the camera has finished "
            "writing to the card, saves the settings, restarts, and waits until the camera is back.",
            "one line when the camera is back",
            True,
            "",
            ("epm2mod camera restart",),
            {"usb": "the USB mode in which the camera came back: mtp"},
            {
                6: "no camera in USB mode MTP, no agent, a firmware without usb-tools, USB Mode is not MTP, the "
                "camera is still writing to the card, or it did not come back within 20 s"
            },
        ),
        Command(
            "camera usb-mode",
            DEVELOPERS,
            "Set the camera's USB Mode over USB mode MTP (no admin rights): mtp, storage or auto, read back; with "
            "no mode, read it and change nothing.",
            "the value the camera read back",
            True,
            "",
            ("epm2mod camera usb-mode", "epm2mod camera usb-mode storage"),
            {},
            {
                6: "no camera in USB mode MTP, no agent, a firmware without usb-tools, or the value did not read back"
            },
        ),
        Command(
            "camera usb-switch",
            DEVELOPERS,
            "Switch the camera between USB mode Storage and MTP with the cable left in: it saves USB Mode and "
            "restarts, then reconnects.",
            "one line: the new mode, and USB Mode as the camera read it back",
            True,
            "",
            ("epm2mod camera usb-switch mtp", "epm2mod camera usb-switch storage"),
            {},
            {
                6: "no camera in either mode, a firmware without usb-tools, the save failed, or the camera did not "
                "come back in the new mode within 20 s (on macOS, from Storage to MTP: 30 minutes for the plug-in)"
            },
        ),
        Command(
            "camera flash",
            DEVELOPERS,
            "Write a build's firmware into the camera after its start-up checks, then read its label to prove it: "
            "over USB mode MTP when the running build has the update operations there, else by its card in USB mode "
            "Storage and a card update that the owner starts on the camera. No admin rights. Over MTP it holds the "
            "screen lock, so no other program switches the camera's backlight off, sets Backlit LCD to Hold so the "
            "screen stays lit, switches the backlight on, and writes only when the camera reads its backlight as on. "
            "Press ON/OFF twice when the camera's screen shows the end of the update. It puts the camera's Backlit LCD value back at the end (after an update, "
            "once the camera is back in USB mode MTP), or prints the command that does it.",
            "a line per step on stderr; the camera log gets a row before and after",
            True,
            "",
            (
                "epm2mod camera flash next-release-4 --disable-ibis",
                "epm2mod camera flash --olympus-firmware",
            ),
            {},
            {
                3: "no such build, or its image is not made yet",
                5: "a start-up check failed on the image (hookcheck, boot-test, update-path-test or the menu "
                "comparison), the camera runs an unknown build or one without the USB operations, the battery "
                "is under 80 %, another program held the screen lock, or the backlight did not switch on "
                "(nothing was sent)",
                6: "no camera in USB mode MTP, the camera did not show its USB screen (GUI state 0x6003 to 0x6005) before the upload, the camera refused a step before the write, the card did not mount, "
                "the camera did not come back, or it came back with another label",
            },
        ),
        Command(
            "camera battery",
            DEVELOPERS,
            "Read the camera's battery over USB mode MTP: the level in % and the raw voltage (vbat16, vbat8).",
            "one line: the level, vbat16 and vbat8",
            True,
            "",
            ("epm2mod camera battery",),
            {},
            {6: "no camera in USB mode MTP, no agent, or a firmware without usb-tools"},
        ),
        Command(
            "camera screenshot",
            DEVELOPERS,
            "Save what the camera's screen shows as a PNG file, over USB mode MTP. Reads memory only and writes nothing "
            "to the card.",
            "the PNG file, 720 x 480 pixels",
            True,
            "",
            ("epm2mod camera screenshot SCREEN.png",),
            {},
            {
                6: "no camera in USB mode MTP, no agent, a firmware without usb-tools, a movie or a webcam session is "
                "running, or numpy or Pillow is missing"
            },
        ),
        Command(
            "camera record",
            DEVELOPERS,
            "Save an MP4 video of what the camera's screen shows, over USB mode MTP. Opens live view first, reads memory "
            "only, and writes nothing to the card.",
            "an MP4 file (H.264), 720 x 480 pixels shown as 16:9",
            True,
            "",
            (
                "epm2mod camera record SCREEN.mp4",
                "epm2mod camera record SCREEN.mp4 --seconds 20",
            ),
            {},
            {
                6: "no camera in USB mode MTP, no agent, a firmware without usb-tools, a movie or a webcam session is "
                "running, PyAV or numpy is missing, or the cable came out (the file has what came before)"
            },
        ),
        Command(
            "camera lens",
            DEVELOPERS,
            "Show the lens on the camera: its maker, its name, its focal length and its model code. Reads memory only, "
            "and never the lens's serial number.",
            "a line each for maker, name, focal length in mm and model; no lens when none is attached",
            True,
            "",
            ("epm2mod camera lens",),
            {},
            {6: "no camera in USB mode MTP, no agent, or a firmware without usb-tools"},
        ),
        Command(
            "camera take-off",
            DEVELOPERS,
            "Copy photos and movies from the card into a folder, compare each copy with the card's file, and then delete "
            "the file from the card. A file whose copy is not equal stays on the card. Over USB mode MTP.",
            "the path of each copy",
            False,
            "deletes the named files from the card, each one after its copy was compared",
            ("epm2mod camera take-off PC300012.JPG PC300012.ORF -o photos",),
            {},
            {
                4: "the folder has a file of that name, or a copy is not whole; the file is still on the card",
                6: "no camera in USB mode MTP, no agent, or the camera did not delete a file",
            },
        ),
        Command(
            "camera focus",
            DEVELOPERS,
            "Press the shutter button halfway and show whether the focus locked, and the ISO, the aperture and the "
            "shutter speed that the camera chose. Takes no photo.",
            "a line each for focus (locked or not locked), ISO, aperture and shutter time in seconds",
            True,
            "",
            ("epm2mod camera focus",),
            {},
            {
                6: "no camera in USB mode MTP, no agent, or the camera does not show live view"
            },
        ),
        Command(
            "camera clock",
            DEVELOPERS,
            "Show the camera's date and time. --set writes this computer's date and time to the camera first.",
            "the date and time, or not set",
            False,
            "with --set, writes the camera's date and time",
            ("epm2mod camera clock", "epm2mod camera clock --set"),
            {},
            {
                6: "no camera in USB mode MTP, no agent, or the camera did not take the time"
            },
        ),
        Command(
            "camera looks",
            DEVELOPERS,
            "Show what the 12 entries of the ART menu hold: a film simulation, or Olympus's own filter. Reads memory only.",
            "a line for each entry, ART1 to ART12, with its name",
            True,
            "",
            ("epm2mod camera looks",),
            {},
            {6: "no camera in USB mode MTP, no agent, or a firmware without usb-tools"},
        ),
        Command(
            "camera state",
            DEVELOPERS,
            "Show the camera's state: its USB mode, and over USB mode MTP the build label of its firmware (as on "
            "its Firmware screen) with the builds that have it, its screen and its battery. Reads memory only.",
            "a line each for usb, label, builds, gui and battery; with --expect-build, whether the camera runs "
            "that build",
            True,
            "",
            (
                "epm2mod camera state",
                "epm2mod camera state --expect-build next-release-4",
            ),
            {
                "usb": "the USB mode on the bus: mtp, storage, none, or 07b4:XXXX for another product id",
                "label": "the build label, like 2027.02.15; null in USB mode Storage or for a firmware without one",
                "builds": "the builds whose description has that label",
                "gui": "the screen's GUI state, like 0x5100; null in USB mode Storage",
                "battery": "the battery level in %; null in USB mode Storage",
                "power_source": "the power source word (0x200: battery); null in USB mode Storage",
            },
            {
                1: "with --expect-build: the camera runs another build, or its label cannot be read (USB mode "
                "Storage)",
                3: "--expect-build names no build, or a build without a label",
                6: "no camera on USB, no agent, or a firmware without usb-tools",
            },
        ),
        Command(
            "camera log",
            DEVELOPERS,
            "Read the Debug Log records that the camera's RAM rings hold over USB mode MTP, from a cursor on; with "
            "--expect, judge them. Reads memory only and never restarts the camera agent: during another client's "
            "session (a webcam stream) it fails and leaves that session alone.",
            "a line per record, then a cursor line (cursor: A:B) for the next --since; with --expect, only that "
            "event's records and the error records, then a CHECK PASS or CHECK FAIL line",
            True,
            "",
            (
                "epm2mod camera log",
                "epm2mod camera log --since 17269:4100 --expect usb_screen:1",
            ),
            {
                "records": "the records shown, each as `log decode --json` gives it",
                "cursor": "each ring's record count at this read (A:B), for --since",
                "lost": "the records the rings overwrote after --since",
                "check": "with --expect: pass or fail; null without it",
            },
            {
                1: "with --expect: no record of that event (and action) since the cursor, or an error record",
                3: "--build names no build, or no build has the camera's label",
                6: "no camera in USB mode MTP, another client's session holds the camera agent, or a firmware "
                "without usb-tools",
            },
        ),
        Command(
            "camera wait",
            DEVELOPERS,
            "Wait until the camera is on USB in a mode, or has left USB; looks at the bus twice a second and "
            "opens nothing.",
            "one line: the USB mode seen",
            True,
            "",
            (
                "epm2mod camera wait usb --mode mtp",
                "epm2mod camera wait usb --mode none --timeout 30",
            ),
            {},
            {
                6: "the camera was not in that mode within the timeout; the message names the mode it is in"
            },
        ),
        Command(
            "camera tether",
            DEVELOPERS,
            "Write each photo the camera takes into a folder on this computer, under its camera file name: shot "
            "with the camera's shutter button, or from this computer with --shoot (USB mode MTP, build "
            "usb-tools-6, macOS only).",
            "a line per file written; with --report, the run's report and a PASS or FAIL line per check",
            True,
            "",
            (
                "epm2mod camera tether ~/tether",
                "epm2mod camera tether ~/tether --shoot 3 --report REPORT",
            ),
            {},
            {
                1: "a check of --report failed",
                6: "no camera in USB mode MTP, or a firmware without the USB operations: the line names the fix",
            },
        ),
        Command(
            "camera agent",
            DEVELOPERS,
            "Install, remove or check the per-user macOS agent that gives the camera commands the camera in USB "
            "mode MTP from any session (no admin rights).",
            "what was done, or whether the agent answers",
            False,
            "",
            ("epm2mod camera agent install", "epm2mod camera agent status"),
            {},
            {
                6: "not macOS, no helper that macOS starts and no swiftc (the Xcode command line tools), or "
                "launchctl refused"
            },
        ),
        Command(
            "camera webcam",
            DEVELOPERS,
            "Use the camera as a 1080p webcam over USB mode MTP on macOS (no admin rights): H.264 for the EPM2Mod "
            "camera extension and a motion JPEG stream for OBS (a build with the webcam's firmware side, usb-tools-9 "
            "or later).",
            "the stream's address, then a timed line per camera action on stderr",
            True,
            "",
            (
                "epm2mod camera webcam",
                "epm2mod camera webcam --width 1280 --report REPORT",
                "epm2mod camera webcam --tether ~/tether --shoot 2 --seconds 120 --report REPORT",
            ),
            {},
            {
                1: "with --tether: a photo did not land, or the stream did not come back after one",
                6: "no camera in USB mode MTP, no agent, a firmware without usb-tools, no live view, no card, a low "
                "battery, or PyAV missing",
            },
        ),
        Command(
            "camera commands",
            DEVELOPERS,
            "List every command of the camera's shell that the stock firmware accepts, or those that match words.",
            "a line per command: the command, its status (allowed, never-send, not-yet-tested), its outcome in the "
            "emulator, its help line or how it reads its arguments",
            True,
            "",
            (
                "epm2mod camera commands --search power",
                "epm2mod camera commands --search rtc --json",
            ),
            {
                "commands": "one object per matching command: the columns of the inventory and of its status file",
            },
            {1: "no command matches"},
        ),
        Command(
            "script",
            DEVELOPERS,
            "Check, stage, list and read a camera script: a test that the camera runs from the card (check, "
            "stage, show, read).",
            "nothing by itself: give an action (check, stage, show or read)",
            True,
            "",
            ("epm2mod script check --help",),
            guide="script_guide",
        ),
        Command(
            "script check",
            DEVELOPERS,
            "Compile a script source and run it in the emulator on the build's firmware.",
            "the three emulator runs, then PASS, or REFUSED with each reason",
            True,
            _DOWNLOAD,
            (
                "epm2mod script check SOURCE",
                "epm2mod script check SOURCE --disable-ibis",
            ),
            {},
            {
                1: "refused: a line the guard or the camera's denylist refuses, a run that does not end with "
                "status 0, a destructive screen, a changed card file, Myset or setting, or an expectation "
                "that does not pass",
                6: "the emulator does not run",
                7: "the source does not compile, or the build has no card runner",
            },
        ),
        Command(
            "script stage",
            DEVELOPERS,
            "Check a script source and write it with its build checksum into a card folder.",
            "as check, then a line with the sha256 of each staged file",
            True,
            _DOWNLOAD,
            ("epm2mod script stage SOURCE CARD --disable-ibis",),
            {},
            {
                1: "refused, as check: nothing is staged",
                6: "the emulator does not run",
                7: "the source does not compile, or the build has no card runner",
            },
        ),
        Command(
            "script show",
            DEVELOPERS,
            "List the operations of a compiled script file.",
            "a line per operation: its offset in the file and its source line",
            True,
            "",
            ("epm2mod script show EPM2CMD.BIN",),
            {
                "operations": "the operations in order",
                "operations[].offset": "its offset in the file",
                "operations[].text": "its source line",
            },
            {7: "the file is not a compiled script"},
        ),
        Command(
            "script read",
            DEVELOPERS,
            "Read the last run of a script in a camera log: each source line with what the run left, and a "
            "verdict for each criterion.",
            "the transcript, then PASS, FAIL or NO RECORD for each criterion",
            True,
            "",
            (
                "epm2mod script read EPM2LOG.BIN SOURCE --disable-ibis",
                "epm2mod script read EPM2LOG.BIN SOURCE --json",
            ),
            {
                "test": "the name of the test",
                "build": "the build the source was compiled for, with the variant's ending",
                "passed": "true if the run ended with status 0, every expectation passed and the log is of "
                "this script and build",
                "status": "the status of the run's end record; null when the run was cut short",
                "criteria": "the verdict of each criterion: PASS, FAIL or NO RECORD",
                "expectations[].line": "the source line of the expectation",
                "expectations[].expect": "its text",
                "expectations[].criteria": "the criteria it proves",
                "expectations[].verdict": "PASS, FAIL or NO RECORD",
                "expectations[].found": "what the run left for it",
            },
            {
                1: "an expectation did not pass, the run did not end with status 0, or the log is of another "
                "script or build",
                7: "the source does not compile, the log has no run, or the build has no card runner",
            },
        ),
        Command(
            "release",
            RELEASES,
            "Plan the camera test of a release, check that it can be made, and make its zip "
            "(plan, record, check, package).",
            "nothing by itself: give an action",
            True,
            "",
            ("epm2mod release --help",),
            guide="release_guide",
        ),
        Command(
            "release package",
            RELEASES,
            "Write the release zip.",
            "EPM2Mod-VERSION.zip in the output folder",
            True,
            "",
            ("epm2mod release package --release-version 2026.11.19-dev",),
            {
                "dry_run": "true if nothing was written",
                "zip": "the zip's path",
                "sha256": "the zip's sha256 (null for a dry run)",
                "firmware_sha256": "the sha256 of the firmware that the zip installs",
                "contents": "the files in the zip",
            },
        ),
        Command(
            "release plan",
            RELEASES,
            "Write the test plan of a release, or check that it covers every firmware change.",
            "a new plan file with one row per change since the last release; for a plan that exists, "
            "the rows that are missing or incomplete",
            True,
            "",
            ("epm2mod release plan", "epm2mod release plan myset-panel-7 --check"),
            {
                "plan": "the plan file",
                "since": "the last final release, like v2026.11.30 (null for none)",
                "changes": "the specs that the build adds or changes since then",
                "written": "true if the plan file was written now",
                "problems": "why the plan does not cover the changes (empty if it does)",
            },
            {1: "the plan does not cover every change, or with --check it is missing"},
        ),
        Command(
            "release record",
            RELEASES,
            "Record the result of the camera run in the test plan. When every line passes, also write the "
            "plan's Tested line into a camera log entry.",
            "the plan's Result section: the firmware's sha256 and the summary lines of the sealed run records "
            "and read files; when it passes, the camera log entry DAY-NAME-release-record with the line "
            "'Tested: PLAN SHA256 PASS'",
            True,
            "",
            (
                "epm2mod release record myset-panel-7 --read read.log --firmware E1019999.BIN",
                "epm2mod release record --record RECORD --read soak.read "
                "--firmware E1019999.BIN",
            ),
            {
                "plan": "the plan file",
                "sha256": "the sha256 of the firmware",
                "problems": "why the result "
                "does not allow a release (empty if it does)",
                "tested": "the camera log entry with the plan's Tested line (null when the result does not pass)",
            },
            {1: "the result is not all PASS, or the plan does not cover every change"},
        ),
        Command(
            "release check",
            RELEASES,
            "Verify release readiness and print the next tag and release notes.",
            "the release notes and the tag's name. It creates no tag: the release workflow on GitHub "
            "runs this command, then makes, tests, tags and publishes the release",
            True,
            "the network, for the tags and main of origin",
            (
                "epm2mod release check",
                "epm2mod release check --final --from v2026.11.29-rc.1",
                "epm2mod release check --build NAME",
            ),
            {
                "ready": "true if the release can be made",
                "problems": "why not, if it cannot",
                "tag": "the tag of the release, like v2026.11.19-rc.1 (null if not ready)",
                "release_version": "the release's version: the tag without its v (null if not ready)",
                "title": "the title of the release page, like EPM2Mod 2026.11.19-rc.1 (null if not ready)",
                "prerelease": "true for a test release, false for a release for everyone (null if not ready)",
                "commit": "the commit that the release is made from (null if not ready)",
                "notes": "the release notes (null if not ready)",
                "sha256": "the sha256 of the firmware that the release installs (null if not ready)",
                "rc_sha256": "the firmware sha256 in the notes of the rc that a final release promotes "
                "(null for a test release or if not ready)",
            },
            {1: "the repository is not ready for a release"},
        ),
        Command(
            "release status",
            RELEASES,
            "List the test cases of each feature, and whether their results count for a build.",
            "the coverage table: each feature with its cases, what each last measured, what has no case, and the "
            "camera time that is left",
            True,
            "",
            ("epm2mod release status", "epm2mod release status NAME"),
            {
                "build": "the build",
                "cases": "each case in each environment where it must pass: id, on (computer, emulator or camera), sentence, "
                "state (passed, due, failed or flaky), why",
                "uncovered": "each feature or changed spec that has no case",
            },
            {1: "a case does not count, or something has no case"},
        ),
        Command(
            "release report",
            RELEASES,
            "Print a test report of a build.",
            "a Markdown page on stdout: how many tests of each feature passed in the emulator and on a camera, how hot the "
            "camera got, how much its memory use changed, what failed and why, and the totals",
            True,
            "",
            ("epm2mod release report", "epm2mod release report NAME"),
        ),
    )
}


def _progress(line: str) -> None:
    """Print a progress line on stderr."""
    print(line, file=sys.stderr, flush=True)


def _hint(text: str) -> None:
    """Print a hint on stderr, with the program's name in its command lines."""
    print(named(text, run_name()), file=sys.stderr)


def _print_steps(steps: Sequence[camera_steps.Step]) -> None:
    """Print the camera steps on stderr, numbered."""
    if steps:
        _hint("On the camera:")
        for number, item in enumerate(steps, 1):
            _hint(f"  {number}. {item.text}")


def _document(command: str | None, ok: bool, **values: Any) -> None:
    """Print a ``--json`` document on stdout."""
    document = {
        "schema": SCHEMA,
        "command": command,
        "version": __version__,
        "ok": ok,
        **values,
    }
    print(json.dumps(document, indent=1))


def _error_json(
    code: str, status: int, message: str, override: str | None = None
) -> dict[str, Any]:
    """Return the ``error`` object of a ``--json`` document."""
    return {"code": code, "exit": status, "message": message, "override": override}


def _build_json(build: BuildDescription | None) -> dict[str, Any] | None:
    """Return a build for ``--json``."""
    if build is None:
        return None
    return {
        "name": build.name,
        "what": build.what,
        "sha256": build.sha256,
        "tested": build.tested,
        "camera_tested": build.camera_tested,
        "label": build.label,
    }


def _file_lines(files: Sequence[Planned], dry_run: bool) -> list[str]:
    """Return a result line per file."""
    lines = []
    for planned in files:
        if planned.unchanged:
            verb = "unchanged"
        elif dry_run:
            verb = "would replace" if planned.replaces else "would write"
        else:
            verb = "replaced" if planned.replaces else "wrote"
        sha = planned.content.sha256 or "not known before it is made"
        lines.append(f"{verb} {planned.path} ({planned.role}, sha256 {sha})")
    return lines


def _card(text: str | None) -> Path | None:
    """Return the card folder of ``--card``.

    Raises:
        UsageError: if the text is empty.
    """
    if text is None:
        return None
    if not text:
        raise UsageError("--card needs the top folder of the SD card")
    return Path(text)


def _out(text: str | None) -> Path | None:
    """Return the file of ``-o FILE`` (``cardio.output_path``), or None."""
    return None if text is None else output_path(text)


def _camera_firmware(args: argparse.Namespace, ctx: Context) -> tuple[Firmware, str]:
    """Return the firmware that a look pack is made for, and where its version comes from (``_FIRMWARE``): the
    ``--firmware`` option, else the connected camera, else the update file on the card, else the newest version.
    """
    from . import camconnect

    releases = records.released(ctx.locator)
    own = records.firmware_of_build(ctx.locator.pinned_build())
    if args.firmware is not None:
        label, source = args.firmware, "option"
    elif found := camconnect.camera_label(ctx.locator):
        label, source = found, "camera"
    elif found == "":
        # every release reads a look pack for the first one
        label, source = releases[0].label, "oldest"
    elif args.card and (found := label_of_file(Path(args.card) / FIRMWARE)):
        label, source = found, "card"
    else:
        label, source = records.newest_firmware(releases, own).label, "newest"
    if source != "option":
        why = {
            "camera": "read from the camera",
            "card": "the update file on the card has it",
            "oldest": "the oldest version, because the connected camera does not give its version",
            "newest": "the newest version, because no camera was found",
        }[source]
        _hint(
            f"look pack for EPM2Mod {label}: {why}. For another version, add --firmware VERSION"
        )
    return records.firmware_of_label(releases, label, own), source


def _report_outcome(args: argparse.Namespace, outcome: Outcome, **more: Any) -> int:
    """Print what a command for camera owners did, and the camera steps; ``more`` goes into ``--json``."""
    if args.json:
        values: dict[str, Any] = {
            "dry_run": outcome.dry_run,
            "card": None if outcome.card is None else str(outcome.card),
            "build": _build_json(outcome.build),
            "files": [planned.to_json() for planned in outcome.files],
            "removed": [str(path) for path in outcome.removed],
            "films": [
                {"art": look.slot + 1, "name": look.name} for look in outcome.looks
            ],
            "slots": outcome.slots(),
            "ejected": outcome.ejected,
            "eject_error": outcome.eject_error,
            "kept": None if outcome.kept is None else str(outcome.kept),
            "camera_steps": [item.to_json() for item in outcome.steps],
            **more,
        }
        keys = COMMANDS[args.command_name].json
        _document(
            args.command_name,
            True,
            **{key: value for key, value in values.items() if key in keys},
        )
    else:
        verb = "would remove" if outcome.dry_run else "removed"
        lines = [f"{verb} {path}" for path in outcome.removed]
        if outcome.kept is not None:
            keeps = "would be kept" if outcome.dry_run else "is kept"
            lines.append(
                f"the look pack that was on the card {keeps} as {outcome.kept}: it holds your own LUTs"
            )
        lines += _file_lines(outcome.files, outcome.dry_run)
        lines += [
            f"  ART{slot['art']:<2} {slot['film'] or slot['entry'] + ' (Olympus art filter)'}"
            for slot in outcome.slots()
        ]
        print("\n".join(lines))
    if outcome.ejected:
        _hint(f"ejected {outcome.card}")
    if outcome.eject_error is not None:
        _hint(f"warning: {outcome.eject_error}")
    if not outcome.dry_run:
        _print_steps(outcome.steps)
    return 0


def _cards(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod cards``: the SD cards plugged into this computer."""
    from .cards import cards, describe

    found = cards()
    if args.json:
        _document(
            args.command_name,
            True,
            cards=[
                {
                    "path": str(card.path),
                    "name": card.name,
                    "size": card.size,
                    "free": card.free,
                    "label": describe(card),
                }
                for card in found
            ],
        )
    else:
        for card in found:
            print(describe(card))
    if not found:
        _hint("no SD card found: plug one in")
    return 0


def _install(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod install``."""
    image = None
    if args.image is not None or args.sha256 is not None:
        if args.image is None or args.sha256 is None:
            raise UsageError("--image and --sha256 go together")
        image = read_bytes(Path(args.image), NotFoundError)
        if sha256_bytes(image) != args.sha256.lower():
            raise BuildCheckError(
                f"{args.image}: its sha256 is {sha256_bytes(image)}, not {args.sha256}; nothing was written"
            )
    outcome = install(
        ctx.locator,
        _card(args.card),
        _choices(args),
        build=args.build,
        allow_untested=args.allow_untested,
        dry_run=args.dry_run,
        eject=args.eject,
        log=_progress,
        no_stabilizer=args.no_stabilizer,
        image=image,
    )
    if args.camera and not args.dry_run:
        files = []
        for planned in outcome.files:
            assert planned.content.data is not None  # install made the files in memory
            files.append((planned.path.as_posix(), planned.content.data))
        _write_over_usb(ctx, files)
    status = _report_outcome(args, outcome)
    if not outcome.looks and not args.olympus_filters and not args.dry_run:
        _hint(
            "This install wrote no film simulations. To put some on the card, run: epm2mod films set"
        )
    return status


def _write_over_usb(ctx: Context, files: Sequence[tuple[str, bytes]]) -> None:
    """Write each (card path, data) to the card through the camera in USB mode MTP (``camcard``).

    Raises:
        UnavailableError: no camera in MTP, a build without card writes over USB, or a write failed.
    """
    from .camera import Camera

    with Camera.connect(ctx.locator, say=_progress) as camera:
        camera.write_card(files)


def _films(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod films`` (the list) or ``films set``."""
    if args.action == "set":
        return _films_set(args, ctx)
    films = catalogue.films(ctx.locator)
    if args.json:
        _document(
            args.command_name,
            True,
            films=[
                {
                    "id": film.id,
                    "name": film.name,
                    "film": film.film,
                    "kind": film.kind,
                    "medium": film.medium,
                    "note": film.note,
                    "license": film.license,
                    "revision": len(film.looks),
                }
                for film in films.films.values()
            ],
            slots=[{"art": slot.art, "entry": slot.entry} for slot in films.slots],
        )
        return 0
    print(f"{'Menu name':<17} {'Command-line name':<18} {'Film':<34} Type")
    for film in films.films.values():
        terms = f" ({film.license})" if film.license else ""
        print(f"{film.name:<17} {film.id:<18} {film.film:<34} {film.kind}{terms}")
    print()
    print(f"{'ART slot':<9} Olympus art filter")
    for slot in films.slots:
        print(f"{'ART' + str(slot.art):<9} {slot.entry}")
    return 0


def _films_pack(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod look pack``: a film file from a look list of fit files (developers)."""
    checkout = ctx.checkout()
    try:
        from .looks import lookpack
    except ModuleNotFoundError as error:
        raise _numpy_needed(error) from None
    looks = lookpack.load_list(checkout, Path(args.list))
    firmware, source = _camera_firmware(args, ctx)
    outcome = set_films(
        ctx.locator,
        [],
        firmware,
        card=_card(args.card),
        out=_out(args.out),
        dry_run=args.dry_run,
        eject=args.eject,
        looks=looks,
    )
    return _report_outcome(args, outcome, firmware=firmware.label, firmware_from=source)


def _lut_inputs(
    ctx: Context, model_file: str | None = None
) -> tuple[Any, Any, dict[str, Any], dict[str, list[int]]]:
    """Return the LUT modules, the model data (``model_file``, or the project's) and the firmware's tone tables."""
    checkout = ctx.checkout()
    try:
        from . import lutcmd, lutfit
    except ModuleNotFoundError as error:
        raise _numpy_needed(error) from None
    model = json.loads(
        (Path(model_file) if model_file else checkout.location("lut_model")).read_text()
    )
    stock = obtain_stock(ctx.locator, ctx.locator.pinned_build().stock_firmware)
    tables = lutfit.firmware_tables(container.parse(stock).blocks[0].payload)
    return lutcmd, lutfit, model, tables


def _lut_convert(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod lut convert``: fit a LUT as the website does and score it."""
    lutcmd, lutfit, model, tables = _lut_inputs(ctx)
    settings = lutfit.load_settings(ctx.checkout().location("lut_settings"))
    lut = Path(args.lut)
    out = Path(args.out) if args.out else Path(lut.with_suffix(".npz").name)
    releases = records.released(ctx.locator)
    own = records.firmware_of_build(ctx.locator.pinned_build())
    firmware = records.firmware_of_label(
        releases,
        args.firmware or records.newest_firmware(releases, own).label,
        own,
    )
    records.check_firmware(firmware)
    result = lutcmd.convert(
        lut,
        model,
        tables,
        settings,
        out,
        finished=args.finished_pictures,
        level=firmware.level,
    )
    if args.json:
        _document(args.command_name, True, **result.to_json())
    else:
        if result.converted:
            print(
                f"{result.name} is made for {result.converted} footage: converted for sRGB pictures"
            )
        print(
            f"{result.name}: {result.grade} ({result.seconds:.0f} s), fit file {result.fit_file}"
        )
        for region in result.regions:
            mark = "  over the limit" if region.over else ""
            print(
                f"  {region.label:22s} {region.mean:5.1f} average, {region.p95:5.1f} worst 5%{mark}"
            )
        for warning in result.warnings:
            print(f"warning: {warning}")
    return DIFFERS if result.warnings else 0


def _lut_camera_check(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod lut camera-check``: develop the test RAW on the camera with the fitted test LUTs over the cable,
    with no hands, and score the JPEGs."""
    import time

    from . import camconnect, camlink, camrecipes, lutcheck

    _, _, model, tables = _lut_inputs(ctx)
    checkout = ctx.checkout()
    slots = lutcheck.test_slots(
        checkout.location("lut_test_luts"), checkout.location("lut_check_fits")
    )
    if args.score:
        jpegs = lutcheck.load_jpegs(Path(args.score))
        if len(jpegs) != lutcheck.JPEGS:
            raise FileError(
                f"{args.score} holds {len(jpegs)} JPEGs, not the {lutcheck.JPEGS} of a camera check"
            )
        return _lut_report(args, ctx, jpegs, slots, model, tables)
    raw = checkout.location("lut_test_raw").read_bytes()
    allow = camconnect.allow_list(checkout)

    def say(text: str) -> None:
        """Print a step on stderr with the time, so that --json stays one object."""
        now = time.time()
        stamp = (
            time.strftime("%H:%M:%S", time.localtime(now))
            + f".{int(now % 1 * 1000):03d}"
        )
        print(f"{stamp} {text}", file=sys.stderr, flush=True)

    def connect(mode: str) -> camlink.Transport | None:
        """Open a camera link in a USB class (the allow-list of this checkout)."""
        return camlink.connect(allow, mode)

    card: lutcheck.Card
    storage: lutcheck.Storage
    if sys.platform == "darwin":
        # macOS: the Storage shell needs root, so the owner plugs the camera in again in MTP for those steps
        card = lutcheck.DiskutilCard()
        storage = lutcheck.ReplugStorage(
            connect, lambda link: camrecipes.Cam(link, say=say), say
        )
    else:
        card = lutcheck.UdisksCard(args.device)
        storage = lutcheck.DirectStorage(
            connect, lambda link: camrecipes.Cam(link, say=say)
        )
    stamp = time.strftime("%Y%m%d-%H%M%S")
    try:
        jpegs = lutcheck.run(
            card,
            storage,
            connect,
            None if args.walk else lutcheck.pack(slots),
            raw,
            checkout.output_folder() / "lut-check-backup" / stamp,
            say,
            session=lutcheck.walk if args.walk else lutcheck.develop,
        )
    except (Epm2ModError, KeyboardInterrupt) as error:
        # a run that stops is a camera result too: its log lines say FAIL and why (the walk checks no fit)
        if not args.walk:
            _lut_log(args, ctx, False, f"stopped: {error or 'Ctrl-C'}")
        raise
    if args.walk:
        print(
            "walk: every screen as expected; the camera and the card are as they were"
        )
        return 0
    kept = checkout.output_folder() / "lut-check" / stamp
    lutcheck.save_jpegs(jpegs, kept)
    say(
        f"the JPEGs are in {kept}: lut camera-check --score and lut refit-model read them"
    )
    return _lut_report(args, ctx, jpegs, slots, model, tables)


def _lut_log(
    args: argparse.Namespace, ctx: Context, passed: bool, why: str
) -> list[str]:
    """Return the camera-log lines of a check (PASS or FAIL, the commit, and why it stopped), and add them to
    ``--log`` when it is given (a ``~`` in its path is the home folder)."""
    from . import lutcheck

    checkout = ctx.checkout()
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=checkout.root,
        capture_output=True,
        text=True,
    ).stdout.strip()
    files = [(checkout.relative(p), p) for p in lutcheck.checked_files()]
    lines = lutcheck.evidence(
        files, passed, f"commit {commit}" + (f": {why}" if why else "")
    )
    if args.log:
        with Path(args.log).expanduser().open("a", encoding="utf-8") as log:
            log.write("\n".join(lines) + "\n")
    return lines


def _lut_report(
    args: argparse.Namespace,
    ctx: Context,
    jpegs: Sequence[bytes],
    slots: Sequence[Any],
    model: dict[str, Any],
    tables: dict[str, list[int]],
) -> int:
    """Score a camera check's JPEGs and print the result and the camera-log lines."""
    from . import lutcheck, testraw

    checkout = ctx.checkout()
    layout = testraw.load_layout(checkout.location("lut_layout"))
    accuracy = lutcheck.load_accuracy(checkout.location("lut_accuracy"))
    try:
        result = lutcheck.score(jpegs, slots, layout, model, tables, accuracy)
    except (
        Epm2ModError
    ) as error:  # a JPEG that cannot be scored (lut-check run 4 wrote no --log line)
        _lut_log(args, ctx, False, f"stopped: {error}")
        raise
    lines = _lut_log(args, ctx, result.passed, "")
    if args.json:
        _document(args.command_name, result.passed, **result.to_json())
    else:
        print(f"Natural against the model's reading: {result.natural:.2f}")
        for slot in result.slots:
            verdict = (
                "passes" if not slot.failed else "fails: " + ", ".join(slot.failed)
            )
            print(f"ART {slot.art:2d} {slot.name:16s} {verdict}")
            for r in slot.regions:
                mark = "  over" if r.over else ""
                print(
                    f"    {r.label:22s} camera-model {r.camera_model:4.2f} (limit {r.limit:4.2f})"
                    f"  camera-LUT {r.camera_lut:4.2f}{mark}"
                )
        print("\n".join(lines))
    return 0 if result.passed else DIFFERS


def _lut_refit_model(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod lut refit-model``: refit the camera model to a camera check's JPEGs."""
    from . import lutcheck, testraw

    _, _, model, tables = _lut_inputs(ctx)
    checkout = ctx.checkout()
    jpegs = lutcheck.load_jpegs(Path(args.jpegs))
    if len(jpegs) != lutcheck.JPEGS:
        raise FileError(
            f"{args.jpegs} holds {len(jpegs)} JPEGs, not the {lutcheck.JPEGS} of a camera check"
        )
    slots = lutcheck.test_slots(
        checkout.location("lut_test_luts"), checkout.location("lut_check_fits")
    )
    layout = testraw.load_layout(checkout.location("lut_layout"))
    before = lutcheck.camera_error(jpegs, slots, layout, model, tables)
    refitted = lutcheck.refit_model(jpegs, slots, layout, model, tables)
    after = lutcheck.camera_error(jpegs, slots, layout, refitted, tables)
    Path(args.out).write_text(json.dumps(refitted))
    if args.json:
        _document(args.command_name, True, before=before, after=after, model=args.out)
    else:
        for group, value in before.items():
            print(f"{group:12s} camera-model {value:5.2f} -> {after[group]:5.2f}")
        print(f"wrote {args.out}: tune against it with lut tune --model {args.out}")
    return 0


def _lut_tune(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod lut tune``: choose the fitter's settings by the fixed rule over the test LUTs."""
    lutcmd, _, model, tables = _lut_inputs(ctx, args.model)
    checkout = ctx.checkout()
    folder = checkout.location("lut_test_luts")
    luts = sorted(folder.glob("*.cube"))
    corpus = f"the {len(luts)} test LUTs of {checkout.relative(folder)}"
    if args.luts:
        extra = sorted(Path(args.luts).glob("*.cube"))
        luts += extra
        corpus += f" and {len(extra)} more"
    timed = [luts[0].parent / name for name in lutcmd.TIMED]
    choice, scores, noise = lutcmd.tune(
        luts,
        model,
        tables,
        args.jobs,
        log=print,
        seconds=lambda settings: lutcmd.time_fits(
            checkout.location("node_tool"),
            checkout.location("lut_fit_script"),
            model,
            tables,
            settings,
            timed,
        ),
    )
    rows = [
        {"name": n, "passes": ok, "sum": total, "failure": fail, "seconds": t}
        for n, ok, total, fail, t in choice.rows
    ]
    if not args.dry_run:
        checkout.location("lut_tuning").write_text(
            lutcmd.evidence(choice, scores, noise, corpus)
        )
        if choice.winner is not None:
            took = next(r["seconds"] for r in rows if r["name"] == choice.winner)
            lutcmd.write_settings(
                checkout.location("lut_settings"),
                lutcmd.settings_of(choice.winner),
                took,
            )
    if args.json:
        _document(
            args.command_name,
            choice.winner is not None,
            winner=choice.winner,
            rows=rows,
        )
    else:
        for row in rows:
            took = "" if row["seconds"] is None else f"{row['seconds']:.1f} s"
            print(
                f"{row['name']:36s} {'passes' if row['passes'] else 'fails '} {row['sum']:8.2f} {took:>8s} {row['failure']}"
            )
        print(
            f"winner: {choice.winner}"
            if choice.winner
            else "no configuration passes: the settings file is unchanged"
        )
    return 0 if choice.winner else DIFFERS


def _films_set(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod films set``: write only the film file."""
    args.command_name = "films set"
    firmware, source = _camera_firmware(args, ctx)
    outcome = set_films(
        ctx.locator,
        _choices(args),
        firmware,
        card=_card(args.card),
        out=_out(args.out),
        dry_run=args.dry_run,
        eject=args.eject,
    )
    return _report_outcome(args, outcome, firmware=firmware.label, firmware_from=source)


def _restore(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod restore``: Olympus's original firmware to the card or a file."""
    outcome = restore(
        ctx.locator,
        card=_card(args.card),
        out=_out(args.out),
        dry_run=args.dry_run,
        eject=args.eject,
        log=_progress,
    )
    return _report_outcome(args, outcome)


def _report_lines(report: FileReport) -> list[str]:
    """Return the lines that describe one file."""
    lines = [
        f"{report.path}: {report.kind}, {report.size} bytes, sha256 {report.sha256}"
    ]
    if report.kind == "firmware":
        build = report.build or "not a build this folder knows"
        lines.append(
            f"  model {report.model}, build {build}, version {report.version or 'not known'}"
        )
    for film in report.films:
        lines.append(f"  ART{film['art']:<2} {film['name']} ({film['kind']})")
    return lines


def _inspect(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod inspect``: say what a file or a card holds."""
    if (args.file is None) == (args.card is None):
        raise UsageError("give a FILE or --card DIR")
    found: Inspection = (
        inspect_file(ctx.locator, Path(args.file))
        if args.file is not None
        else inspect_card(ctx.locator, Path(args.card))
    )
    ok = not found.problems
    if args.json:
        error = (
            {}
            if ok
            else {
                "error": _error_json(
                    "will_not_work", DIFFERS, "; ".join(found.problems)
                )
            }
        )
        _document(
            args.command_name,
            ok,
            card=None if found.card is None else str(found.card),
            files=[report.to_json() for report in found.files],
            problems=list(found.problems),
            **error,
        )
    else:
        print(
            "\n".join(line for report in found.files for line in _report_lines(report))
        )
        for problem in found.problems:
            print(f"will not work: {problem}")
    return 0 if ok else DIFFERS


def _serve(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod serve``: the local app, until the process is stopped."""
    from .serve import serve

    serve(
        ctx.locator,
        port=args.port,
        browser=not args.no_browser,
        background=args.background,
        width=args.width,
        mirror=args.mirror,
        tether=args.tether,
        only=args.only,
    )
    return 0


def _make(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod build make``.

    What an earlier run left is removed before the description is read: first the card folder, then the image of
    the build.
    """
    checkout = ctx.checkout()
    name = args.build + (NO_STABILIZER if args.no_stabilizer else "")
    if not args.dry_run:
        clear_outputs(checkout, None)
        clear_outputs(checkout, name)
    description = checkout.build(args.build)
    # When the variant is asked for, check it as the build: by its recorded sha256, or as a candidate.
    if args.no_stabilizer:
        description = description.with_no_stabilizer()
    result: MakeResult = make(
        checkout,
        description,
        log=_progress,
        output=_out(args.out),
        dry_run=args.dry_run,
    )
    if args.json:
        _document(
            args.command_name,
            True,
            dry_run=args.dry_run,
            build=_build_json(description),
            sha256=result.sha256,
            files=[planned.to_json() for planned in result.files],
        )
    else:
        print("\n".join(_file_lines(result.files, args.dry_run)))
    if not args.dry_run:
        tested = checkout.build(args.build).tested
        _hint(
            f"To write a card: 'epm2mod install --card DIR --build {args.build}"
            + (" --disable-ibis" if args.no_stabilizer else "")
            + ("" if tested else " --allow-untested")
            + "'"
        )
    return 0


def _builds(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod build list``."""
    checkout = ctx.checkout()
    pinned = checkout.pinned_build().name
    found = checkout.all_builds()
    if args.json:
        _document(
            args.command_name,
            True,
            pinned=pinned,
            builds=[
                {**(_build_json(build) or {}), "specs": len(build.specs)}
                for build in found
            ],
        )
        return 0
    for build in found:
        state = f"tested {build.camera_tested}" if build.tested else "candidate"
        mark = " (pinned)" if build.name == pinned else ""
        print(f"{build.name}{mark}: {build.what} [{state}, {len(build.specs)} specs]")
    return 0


def _init(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod repo init``: set up the checkout, or with ``--check`` report what is missing."""
    from .init import init

    missing = init(ctx.checkout(), args.check, print)
    if missing:
        _hint(
            "missing: " + ", ".join(missing) + ". To set them up: 'epm2mod repo init'"
        )
    return DIFFERS if missing else 0


def _lint(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod build lint``: the project's lint tool, ``TOOL DESCRIPTION``.

    Warnings do not fail the command. A report that cannot be made does (exit status 6): no warning is not the
    same as no report.
    """
    checkout = ctx.checkout()
    checkout.build(
        args.build
    )  # an unknown or malformed build is an error, not a warning
    tool = checkout.lint_tool
    path = description_path(checkout, args.build)
    try:
        done = subprocess.run(
            [sys.executable, str(tool), str(path)], cwd=checkout.root, check=False
        )
    except OSError as error:
        raise UnavailableError(f"the lint cannot run: {error}") from None
    if done.returncode != 0:
        raise UnavailableError(
            f"{args.build} is not linted: {checkout.relative(tool)} could not make its report "
            "(run 'epm2mod repo init --check')"
        )
    return 0


def _build_check(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod build check``: the hard checks on the image that ``build make`` left in the output folder."""
    checkout = ctx.checkout()
    description = checkout.build(args.build)
    if args.no_stabilizer:
        description = description.with_no_stabilizer()
    image = image_path(checkout, description.name)
    if not image.is_file():
        raise NotFoundError(
            f"{checkout.relative(image)} is not made yet: epm2mod build make {args.build}"
            + (" --disable-ibis" if args.no_stabilizer else "")
        )
    lines: list[str] = []
    problem = None
    stock_data = read_stock(checkout, description.stock_firmware)
    try:
        # When the spec files changed after build make, refuse the image: the checks would pass a stale build.
        _, digest = build_image(
            description, load_specs(checkout, description), stock_data
        )
        if digest != sha256_bytes(read_bytes(image, NotFoundError)):
            raise BuildError(
                f"{checkout.relative(image)} is not what its specs make now (sha256 {digest}): "
                f"make it again with 'epm2mod build make {args.build}"
                + (" --disable-ibis" if args.no_stabilizer else "")
                + "'"
            )
        lines.append(check_free_space(checkout, description))
        lines += check_in_emulator(checkout, image, description.boot_differs)
    except BuildError as error:
        problem = str(error)
    if args.json:
        _document(
            args.command_name,
            True,
            build=description.name,
            passed=problem is None,
            checks=lines,
            problem=problem,
        )
    else:
        print("\n".join(lines + ([problem] if problem else [])))
    return DIFFERS if problem else 0


def _pin(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod build pin``."""
    checkout = ctx.checkout()
    try:
        check_test_date(args.date, datetime.date.today())
    except BuildError as error:
        raise UsageError(str(error)) from None
    record_test(
        checkout,
        checkout.build(args.build),
        args.sha256,
        args.date,
        log=lambda line: print(named(line, run_name())),
        dry_run=args.dry_run,
        keep_pinned=args.no_pin,
    )
    return 0


def _apply(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod build apply``."""
    checkout = ctx.checkout()
    out = output_path(args.out)
    specs = [load_spec(Path(spec)) for spec in args.specs]
    source = read_bytes(Path(args.source), NotFoundError)
    applied = apply_specs(source, specs)
    if args.verbose:
        _hint("\n".join(applied.log))
    digest = sha256_bytes(applied.image)
    expected = specs[0].expected_sha256 if len(specs) == 1 else None
    if expected is not None and expected != digest:
        raise BuildCheckError(
            f"{specs[0].name}: the result has sha256 {digest}, "
            f"the spec expects {expected}; nothing was written"
        )
    try:
        is_stock = any(
            out.resolve() == stock_path(checkout, stock).resolve()
            for stock in STOCK_FIRMWARE.values()
        )
    except (OSError, RuntimeError) as error:
        raise BuildError(f"{out}: cannot be used as a path: {error}") from None
    if is_stock:
        raise UsageError(f"{out} is the stock firmware file; give another name")
    if args.dry_run:
        print(f"would write {out} (sha256 {digest})")
        return 0
    write_bytes(out, applied.image, read_back=True)
    print(f"wrote {out} ({applied.changed_bytes} bytes differ from stock)")
    print(f"sha256 {digest}")
    return 0


def _fetch_stock(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod repo fetch-stock``: the stock firmware of the pinned build."""
    checkout = ctx.checkout()
    stock = checkout.pinned_build().stock_firmware
    path = stock_path(checkout, stock)
    there = path.exists()
    if args.dry_run:
        if there:
            read_stock(checkout, stock)
    else:
        fetch(checkout, stock, log=_progress)
    if args.json:
        _document(
            args.command_name,
            True,
            path=str(path),
            sha256=stock.sha256,
            downloaded=not there and not args.dry_run,
            dry_run=args.dry_run,
        )
    else:
        verb = "would download to" if args.dry_run and not there else "kept at"
        print(f"{verb} {path}")
    return 0


def _numpy_needed(error: ModuleNotFoundError) -> UnavailableError:
    """Return the error to report when numpy is missing, or raise ``error``."""
    if error.name != "numpy":
        raise error
    return UnavailableError(
        "numpy is needed to read fit files. In a checkout, 'uv run' installs it."
    )


def _generate(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod repo generate``: write (or, with ``--check``, compare) the generated parts of the documents."""
    checkout = ctx.checkout()
    if not args.check:
        written = readme.rewrite(checkout)
        print("\n".join(f"wrote {path}" for path in written) or "documents: no change")
        return 0
    problems = readme.feature_problems(checkout)
    for problem in problems:
        print(f"feature list: {problem}")
    stale_documents = readme.stale(checkout)
    for path in stale_documents:
        print(f"{path}: the generated parts are out of date")
    if stale_documents:
        _hint("run 'epm2mod repo generate'")
    if stale_documents or problems:
        return DIFFERS
    print("the generated parts of the documents are up to date")
    return 0


def _dictionaries(args: argparse.Namespace, checkout: RepoPaths) -> list[Dictionary]:
    """Return the dictionaries for ``epm2mod log decode``, the main one first.

    Without ``--dict`` these are the locator's event dictionaries: the current one and, for the logs of older
    builds, the older ones. The art codes of the film slots get the film labels of the film list, if it is there.
    """
    sources = [Path(args.dict)] if args.dict else checkout.event_dictionaries()
    kept = checkout.event_definitions
    definitions = read_json(kept) if kept.is_file() else {}
    words = load_dictionary(expand(read_json(sources[0]), definitions))
    found = [words]
    for other in sources[1:]:
        raw = expand(read_json(other), definitions)
        found.append(load_dictionary(raw, inherit=words))
    return found


def _log(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod log decode``: print a short report on a camera log, or its events as one ``--json`` document."""
    words, *older = _dictionaries(args, ctx.checkout())
    others = {other.build_id: other for other in older}
    lines = list(decode(read_bytes(Path(args.file)), words, others))
    if args.json:
        _document(args.command_name, True, events=lines)
        return 0
    print("\n".join(summarize(lines)))
    return 0


def _log_compact(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod log compact``: move the events and tables of kept dictionaries into the definitions file.

    ``log decode`` reads both forms. A file that is compact already does not change. Name a file only when no
    generator writes it and no script reads it without ``eventlog.expand``.
    """
    checkout = ctx.checkout()
    kept = checkout.event_definitions
    definitions = read_json(kept) if kept.is_file() else {}
    current = checkout.location("events").resolve()
    verb = "would write" if args.dry_run else "wrote"
    small_files = []
    for name in args.files:  # check every file before anything is written
        path = Path(name).resolve()
        if path in (current, kept.resolve()) or not path.is_file():
            raise BuildError(f"{name} is not a kept dictionary")
        raw = read_json(path)
        small = compact(raw, definitions)
        if expand(small, definitions) != expand(raw, definitions):
            raise BuildError(f"{name}: the compact form does not expand to the file")
        small_files.append((name, path, small))
    # one definition per line: a new build adds lines and changes none
    lines = [
        f" {json.dumps(key)}: {json.dumps(definitions[key], ensure_ascii=False, separators=(',', ':'))}"
        for key in sorted(definitions)
    ]
    # Write the definitions first: a kept file must never name a definition that is not written.
    if not args.dry_run:
        write_text(kept, "{\n" + ",\n".join(lines) + "\n}\n", BuildError)
    print(f"{verb} {checkout.relative(kept)}")
    for name, path, small in small_files:
        if not args.dry_run:
            write_json(path, small)
        print(f"{verb} {name}")
    return 0


def _repo_check(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod repo check``: the project's CI script, ``TOOL [PART]``; its exit status other than 0 is 1."""
    checkout = ctx.checkout()
    tool = checkout.location("ci_tool")
    try:
        done = subprocess.run(
            [str(tool), *([args.part] if args.part else [])],
            cwd=checkout.root,
            check=False,
        )
    except OSError as error:
        raise UnavailableError(
            f"{checkout.relative(tool)} cannot run: {error}"
        ) from None
    return DIFFERS if done.returncode else 0


def _script(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod script check``, ``stage``, ``show`` or ``read`` (developers)."""
    from . import camscript, scriptlab

    checkout = ctx.checkout()
    form = camscript.Format.load(read_json(checkout.location("script_tables")))
    if args.action == "show":
        ops = [
            (offset, camscript.op_text(op, form))
            for offset, op in camscript.decode(read_bytes(Path(args.file)), form)
        ]
        if args.json:
            _document(
                args.command_name,
                True,
                operations=[{"offset": offset, "text": text} for offset, text in ops],
            )
        else:
            for offset, text in ops:
                print(f"{offset:4d}  {text}")
        return 0
    description = (
        pinned_description(checkout)
        if args.build is None
        else checkout.build(args.build)
    )
    variant = NO_STABILIZER if args.no_stabilizer else ""
    seed = scriptlab.stamp_seed(checkout, description, args.no_stabilizer)
    words, *older = _dictionaries(args, checkout)
    others = {other.build_id: other for other in older}

    def decode_log(data: bytes) -> list[dict[str, Any]]:
        """Return the decoded records of a log file."""
        return list(decode(data, words, others))

    source = read_text(Path(args.source))
    if args.action == "read":
        test = camscript.parse(source, form)
        if test.build and test.build != description.name:
            raise UsageError(
                f"the source is for the build {test.build}, not {description.name}"
            )
        data, at = camscript.compile_test(test, seed, form)
        events = camscript.last_run(decode_log(read_bytes(Path(args.log))), form)
        run = camscript.run_of(test, events, at, form)
        want = int.from_bytes(data[4:8], "little")
        same = run.stamp == want
        if not same:
            run.notes.append(
                "THE LOG IS OF ANOTHER SCRIPT OR BUILD: its stamp is "
                f"0x{run.stamp or 0:08X}, this source's is 0x{want:08X}"
            )
        rows, criteria = camscript.verdicts(test, run)
        ok = same and camscript.passed(test, run)
        if args.json:
            _document(
                args.command_name,
                True,
                test=test.name,
                build=description.name + variant,
                passed=ok,
                status=run.status,
                criteria=criteria,
                expectations=[
                    {
                        "line": e.line,
                        "expect": e.text,
                        "criteria": list(e.criteria),
                        "verdict": verdict,
                        "found": found,
                    }
                    for e, verdict, found in rows
                ],
            )
        else:
            print(camscript.report(test, run, form))
        return 0 if ok else DIFFERS
    lab = scriptlab.open_lab(checkout, description, args.no_stabilizer, decode_log)
    looks = Path(args.looks).read_bytes() if args.looks else None
    checked = scriptlab.check(source, lab, looks)
    print("\n".join(checked.lines))
    if checked.refusals:
        print("REFUSED:\n  " + "\n  ".join(checked.refusals))
        if args.action == "stage":
            print("not staged")
        return DIFFERS
    print("PASS")
    if args.action == "stage" and args.camera:
        with (
            tempfile.TemporaryDirectory() as folder
        ):  # scriptlab.stage checks the script as for a card
            scriptlab.stage(checked, Path(folder))
            data = (Path(folder) / scriptlab.SCRIPT_FILE).read_bytes()
        _write_over_usb(ctx, [(scriptlab.SCRIPT_FILE, data)])
        print(
            f"staged over USB {scriptlab.SCRIPT_FILE} {len(data)} B sha256 {sha256_bytes(data)}"
        )
    elif args.action == "stage":
        print("\n".join(scriptlab.stage(checked, Path(args.card))))
    return 0


def _cam_get(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera get``: read one setting."""
    from .camera import Camera

    with Camera.connect(ctx.checkout(), say=_hint) as camera:
        got = camera.get(args.id)
    if args.json:
        _document(
            args.command_name,
            True,
            id=got.info,
            name=got.name,
            current=got.current,
            stored=got.stored,
        )
    else:
        same = got.stored in (None, got.current)
        print(f"{got.name}: {got.current}{'' if same else f' (stored {got.stored})'}")
    return 0


def _cam_set(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera set``: write settings and show the old values."""
    from .camera import Camera

    ids, values = args.values[::2], args.values[1::2]
    if len(ids) != len(values):
        raise UsageError("give each ID a VALUE: camera set ID VALUE [ID VALUE ...]")
    if len(set(ids)) != len(ids):
        raise UsageError("give each ID once")
    with Camera.connect(ctx.checkout(), say=_hint) as camera:
        done = camera.set(dict(zip(ids, values)), args.dry_run)
        for old, new in done:
            if old != new and not camera.can_set(old):
                _hint(
                    f"{old.name}: camera set cannot put the old value back later: choose it on the camera's menu"
                )
    if args.json:
        _document(
            args.command_name,
            True,
            settings=[
                {
                    "id": new.info,
                    "name": new.name,
                    "current": new.current,
                    "stored": new.stored,
                    "was_current": old.current,
                    "was_stored": old.stored,
                }
                for old, new in done
            ],
        )
        return 0
    for old, new in done:
        stored = "" if old.stored == old.current else f" (stored {old.stored})"
        what = f"would write {new.current}" if args.dry_run else f"{new.current}"
        print(
            f"{new.name}: {what}, {'is' if args.dry_run else 'was'} {old.current}{stored}"
        )
    return 0


def _cam_restart(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera restart``: restart the camera and wait for it."""
    from .camera import Camera

    with Camera.connect(ctx.checkout(), say=_hint) as camera:
        camera.restart()
        mode = camera.usb
    if args.json:
        _document(args.command_name, True, usb=mode)
    else:
        print(f"restarted: the camera is back in USB mode {mode}")
    return 0


def _cam_usb_mode(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera usb-mode``: write USB Mode and read it back; with no mode, only read it."""
    from .camera import Camera

    with Camera.connect(ctx.checkout(), say=_hint) as camera:
        name, value = camera.usb_mode(args.mode)
    if args.mode is None:
        print(f"USB Mode {name} ({value})")
    else:
        print(
            f"USB Mode {name} ({value}): takes effect at the next plug-in; "
            f"epm2mod camera usb-switch switches now, with the cable left in"
        )
    return 0


def _cam_usb_switch(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera usb-switch``: write USB Mode, save it, restart the camera and reconnect."""
    from .camera import Camera

    value = Camera.usb_switch(ctx.checkout(), args.mode, _hint)
    if value is None:
        print(f"USB mode {args.mode}: the camera is on USB as {args.mode}")
    else:
        print(f"USB mode {args.mode}: USB Mode reads {value}")
    return 0


def _cam_flash(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera flash``: the checks, the write, the owner's presses, and the label after."""
    from . import camflash
    from .camera import Camera

    checkout = ctx.checkout()
    if args.image_on_stdin is not None:
        # the camera's side of a flash that another computer checked (--mac there)
        if args.build is None or args.olympus_firmware:
            raise UsageError("--image-on-stdin needs the image's name")
        label = None if args.image_on_stdin == "none" else args.image_on_stdin
        image = camflash.Image(args.build, sys.stdin.buffer.read(), label)
    elif args.olympus_firmware == (args.build is not None):
        raise UsageError(
            "name a build, or give --olympus-firmware for Olympus's firmware"
        )
    else:
        image = camflash.resolve(checkout, args.build, args.no_stabilizer)
    if args.mac:
        status = camflash.flash_on(checkout, image, args.mac, _hint)
        if status == 0:
            print(
                f"flashed {image.name}: the camera reads label {image.label or 'none'}"
            )
        return status
    Camera.flash(
        checkout,
        image,
        lambda: _hint(f"flash: {camflash.PRESSES}"),
        checked=args.image_on_stdin is not None,
        say=_hint,
    )
    if args.image_on_stdin is not None:
        # the camera cases on this computer ask for the pass, and the other computer has it
        camflash.keep_pass(checkout, image)
    print(f"flashed {image.name}: the camera reads label {image.label or 'none'}")
    return 0


def _cam_battery(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera battery``: read the battery."""
    from .camera import Camera

    with Camera.connect(ctx.checkout(), say=_hint) as camera:
        battery = camera.battery()
    print(
        f"level {battery.level} %, vbat16 0x{battery.vbat16:X}, vbat8 0x{battery.vbat8:X}"
    )
    return 0


def _cam_screenshot(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera screenshot``: save the camera's screen as a PNG file."""
    from .camera import Camera

    with Camera.connect(ctx.checkout(), restart=False, say=_hint) as camera:
        picture = camera.screenshot()
    picture.save(args.file, "PNG")
    print(f"wrote {args.file}")
    return 0


def _cam_record(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera record``: a video of the camera's screen until Ctrl-C or ``--seconds``."""
    from .camera import Camera

    with Camera.connect(ctx.checkout(), say=_hint) as camera:
        camera.live_view()
        with camera.record(Path(args.file)) as video:
            _hint("recording: press Ctrl-C to stop")
            with contextlib.suppress(KeyboardInterrupt):
                video.wait(args.seconds)
    print(f"{args.file}: {video.seconds:.1f} s, {video.frames} frames")
    return 0


def _cam_lens(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera lens``: the lens on the camera."""
    from .camera import Camera

    with Camera.connect(ctx.checkout(), restart=False, say=_hint) as camera:
        lens = camera.lens()
    if lens is None:
        print("no lens")
        return 0
    short, long = lens.focal
    print(f"maker  {lens.maker}")
    print(f"name   {lens.name}")
    print(f"focal  {short}{f'-{long}' if long != short else ''} mm")
    print(f"model  {lens.model.hex(' ').upper()}")
    return 0


def _cam_take_off(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera take-off``: move the named files from the card into a folder."""
    from .camera import Camera

    with Camera.connect(ctx.checkout(), say=_hint) as camera:
        listed = {file.name: file for file in camera.files()}
        if gone := [name for name in args.files if name not in listed]:
            raise NotFoundError(f"not in the camera's list of files: {', '.join(gone)}")
        # the camera deletes no file then, and a copy would stand in the way of the next try
        if (state := camera.gui()) >> 12 == 3 or state >> 8 == 0x57:
            raise UnavailableError(
                "nothing was copied or deleted, because the camera shows photos or a menu. Press the shutter button "
                "halfway, and then try again"
            )
        for name in dict.fromkeys(args.files):
            for path in camera.take_off([listed[name]], Path(args.output)):
                print(path)
    return 0


def _cam_focus(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera focus``: a half press, and what the camera chose."""
    from .camera import Camera

    with Camera.connect(ctx.checkout(), say=_hint) as camera:
        found = camera.focus()
    aperture = "unknown" if found.aperture is None else f"f/{found.aperture:g}"
    print(f"focus     {'locked' if found.locked else 'not locked'}")
    print(f"ISO       {found.iso}")
    print(f"aperture  {aperture}")
    print(f"shutter   {found.shutter:.5g} s")
    return 0


def _cam_clock(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera clock``: read the date and time, and write them first with ``--set``."""
    from datetime import datetime

    from .camera import Camera

    with Camera.connect(ctx.checkout(), say=_hint) as camera:
        now = camera.clock(datetime.now() if args.set else None)
    print("not set" if now is None else now)
    return 0


def _cam_looks(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera looks``: the names of the ART menu."""
    from .camera import Camera

    with Camera.connect(ctx.checkout(), restart=False, say=_hint) as camera:
        for n, name in enumerate(camera.looks(), 1):
            print(f"ART{n:<4} {name}")
    return 0


def _cam_state(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera state``: the USB mode from the bus, and over MTP the label, the GUI state and the
    battery, read by peek."""
    from .camera import Camera

    checkout = ctx.checkout()
    want = None
    if args.expect_build:
        want = checkout.build(args.expect_build).label
        if want is None:
            raise NotFoundError(f"the build {args.expect_build} has no label")
    state = Camera.state(checkout)
    usb, label, gui = state.usb, state.label, state.gui
    level, source, builds = state.battery, state.power_source, list(state.builds)
    if args.json:
        _document(
            args.command_name,
            True,
            usb=usb,
            label=label,
            builds=builds,
            gui=None if gui is None else f"0x{gui:04X}",
            battery=level,
            power_source=None if source is None else f"0x{source:X}",
        )
    else:
        unread = "not read in USB mode Storage" if usb == "storage" else "none"
        print(f"usb: {usb}")
        print(f"label: {label or unread}")
        print(f"builds: {', '.join(builds) or 'none'}")
        print(f"gui: {unread if gui is None else f'0x{gui:04X}'}")
        print(
            f"battery: {unread if level is None else f'{level} %, power source 0x{source:X}'}"
        )
    if want is not None and label != want:
        print(
            f"not {args.expect_build}: the camera runs label {label or 'unknown'}, not {want}",
            file=sys.stderr,
        )
        return DIFFERS
    return 0


def _log_cursor(text: str) -> tuple[int, int]:
    """The ``--since`` cursor of ``camera log`` (``camrun.parse_cursor``), as argparse wants it."""
    from . import camrun

    try:
        return camrun.parse_cursor(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"not a cursor: {text} (give the A:B of a cursor line)"
        ) from None


def _log_expect(text: str) -> tuple[str, int | None]:
    """The ``--expect`` of ``camera log``: the event name and the action number, or None for any action."""
    event, colon, action = text.partition(":")
    if not event or (colon and not action.isdigit()):
        raise argparse.ArgumentTypeError(
            f"not EVENT or EVENT:ACTION: {text} (the action is a number)"
        )
    return event, int(action) if colon else None


def _cam_log(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera log``: the rings' records from a cursor on, read by peek; with ``--expect``, a verdict.

    The link never restarts a busy agent (``restart=False``): camera run 054's read did, and broke a webcam stream.
    """
    from . import camrun
    from .camera import Camera

    checkout = ctx.checkout()
    event, action = args.expect or ("", None)
    with Camera.connect(checkout, restart=False) as camera:
        records, cursor, lost = camera.log(checkout, args.since or (0, 0), args.build)
    check, shown = None, records
    hits: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    if args.expect:
        hits, errors = camrun.expect_log(records, event, action)
        check = "pass" if hits and not errors else "fail"
        shown = [r for r in records if r["event"] == event or r in errors]
    if args.json:
        _document(
            args.command_name,
            check != "fail",
            records=shown,
            cursor=f"{cursor[0]}:{cursor[1]}",
            lost=lost,
            check=check,
        )
        return DIFFERS if check == "fail" else 0
    for r in shown:
        print(
            f"cpu {r['cpu']} {r['seq']} t={r['time_us'] / 1e6:.1f}s {r['event']} {r.get('level')} "
            f"{json.dumps(r.get('args'))}"
        )
    print(f"{len(records)} records, {lost} lost (overwritten after the cursor)")
    print(f"cursor: {cursor[0]}:{cursor[1]}")
    if check is not None:
        print(
            f"CHECK {check.upper()}: {event}{'' if action is None else f':{action}'} x{len(hits)}, "
            f"{len(errors)} error records"
        )
    return DIFFERS if check == "fail" else 0


def _cam_wait(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera wait usb``: wait until the bus shows the camera in a USB mode, or without it."""
    from . import camconnect

    print(camconnect.wait_usb(args.mode, args.timeout))
    return 0


def _cam_tether(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera tether``."""
    from . import camconnect, camtether, macptp, testplan

    checkout = ctx.checkout()
    settings = camtether.command_settings(args.raw_jpeg, args.debug_log)
    report = camtether.run(
        lambda: camconnect.open_link(checkout)[1],
        Path(args.folder).expanduser(),
        shoot=args.shoot,
        count=args.count,
        only=args.only,
        settings=settings,
        say=_hint,
        journal=macptp.JOURNAL,
    )
    print(f"{len(report.files)} files written")
    if not args.report:
        return 0
    checks = camtether.verdict(report, args.shoot, args.count)
    camtether.write_report(report, Path(args.report).expanduser(), checks)
    print("\n".join(testplan.verdict_lines(checks)))
    return 0 if all(passed for _, passed, _ in checks) else DIFFERS


def _cam_agent(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera agent``."""
    from . import macptp

    if args.what == "install":
        lines = macptp.agent_install()
    elif args.what == "uninstall":
        lines = macptp.agent_uninstall()
    else:
        lines = [macptp.agent_status()]
    print("\n".join(lines))
    return 0


def _cam_webcam(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera webcam`` until Ctrl-C, SIGTERM, SIGHUP, ``--stop-file`` or ``--seconds``."""
    import threading

    from . import camtether, camwebcam, testplan
    from .camera import Camera

    checkout = ctx.checkout()
    decoder = camwebcam.Decoder(args.width)
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: stop.set())
    if args.stop_file:
        flag = Path(args.stop_file)

        def watch() -> None:
            """Set ``stop`` when the stop file appears."""
            while not stop.wait(0.5):
                if flag.exists():
                    stop.set()

        threading.Thread(target=watch, daemon=True).start()
    report = camwebcam.Report()
    folder = Path(args.tether).expanduser() if args.tether else None
    photos = Camera.webcam(
        checkout,
        decoder,
        report,
        stop,
        args.port,
        seconds=args.seconds,
        segment=args.segment,
        folder=folder,
        shots=args.shoot,
        save=Path(args.report) if args.report else None,
        say=_hint,
    )
    if folder is None:
        return 0
    checks = list(camtether.verdict(photos, args.shoot)) if photos else []
    checks += [
        v
        for v in camwebcam.verdicts(json.loads(json.dumps(report.snapshot())))
        if v[0] == "W13"
    ]
    print(f"{len(photos.files) if photos else 0} files written")
    print("\n".join(testplan.verdict_lines(checks)))
    return 0 if photos and all(passed for _, passed, _ in checks) else DIFFERS


def _cam_commands(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera commands``: print the inventory's rows that hold every search word (developers)."""

    def table(path: Path) -> list[dict[str, str]]:
        """Return the rows of a tab-separated file as dictionaries."""
        with open(path, newline="") as fh:
            reader = csv.DictReader(
                fh, delimiter="\t", quoting=csv.QUOTE_NONE, escapechar="\\"
            )
            return list(reader)

    checkout = ctx.checkout()
    status = {r["command"]: r for r in table(checkout.cam_command_status)}
    rows = [
        {
            **r,
            **{k: v for k, v in status.get(r["command"], {}).items() if k != "command"},
        }
        for r in table(checkout.cam_commands)
    ]
    words = [w.lower() for w in args.search]
    # what the firmware shows: not the outcome or the status reason, whose own words ("powers off") would match
    fields = ("command", "help", "arguments", "answer", "handler")
    hits = [
        r
        for r in rows
        if all(w in "\t".join(r.get(k, "") for k in fields).lower() for w in words)
    ]
    if args.json:
        _document(args.command_name, True, commands=hits)
    else:
        for r in hits:
            print(
                f"{r['command']:<28} {r.get('status', '?'):<14} {r['outcome'][:24]:<24} "
                f"{r['help'] or r['arguments']}"
            )
    return 0 if hits else DIFFERS


def _cam_restore(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera restore``: write a snapshot's values back to the camera it was taken from."""
    from . import camrestore
    from .camera import Camera

    checkout = ctx.checkout()
    saved = read_json(Path(args.snapshot))
    if not isinstance(saved, dict) or not isinstance(saved.get("settings"), dict):
        raise UsageError(f"{args.snapshot}: not a snapshot")
    if camrestore.lacks_links(saved):
        _hint(camrestore.LINKS_LEFT_OUT)
    with Camera.connect(checkout, "auto", say=_hint) as camera:
        if args.dry_run:
            for change, why in camera.restore_plan(saved):
                print(
                    f"{change.what}: {why}"
                    if why
                    else f"{change.what}: would send {change.line!r} (now {change.now})"
                )
            return 0
        result = camera.restore(saved, camrestore.state_ids(checkout.cam_restore))
    for line in result.lines():
        print(line)
    print(f"{len(result.back)} restored, {len(result.left)} not back")
    return DIFFERS if result.left else 0


def _cam(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod camera run``, ``camera snapshot`` or ``camera diff`` (developers)."""
    from . import camconnect, camprim, camrestore, camshell
    from .camera import Camera

    checkout = ctx.checkout()
    allow = camconnect.allow_list(checkout)
    if args.action == "diff":
        snapshots = [read_json(Path(args.a)), read_json(Path(args.b))]
        for path, doc in zip((args.a, args.b), snapshots):
            if not isinstance(doc, dict):
                raise UsageError(f"{path}: not a snapshot (a JSON object)")
        lines = camshell.diff(snapshots[0], snapshots[1], allow.names)
        if args.json:
            _document(args.command_name, True, differences=lines)
        else:
            print("\n".join(lines), end="\n" if lines else "")
        return DIFFERS if lines else 0
    if args.action == "snapshot":
        if args.dry_run:
            camshell.take_snapshot(lambda line: "", allow, check_only=True)
            for line in camshell.SNAPSHOT_LINES:
                print(f"would send {line!r}")
            print(f"would write {args.out}")
            return 0
        with Camera.connect(checkout, "auto") as camera:
            document = camera.snapshot()
        write_json(Path(args.out), document)
        print(f"wrote {args.out}: {len(document['settings'])} settings")
        if not document["serial"]:
            _hint("the camera gave no serial number, so this file cannot be restored")
        if document["mysets"] is None and camrestore.saved_mysets(document):
            _hint(
                "the settings inside your Mysets are not in this file: take it in USB mode MTP to keep them too"
            )
        if camrestore.lacks_links(document):
            _hint(camrestore.LINKS_LEFT_OUT)
        return 0
    script = Path(args.script)
    steps = camshell.parse_script(read_text(script))
    state = Path(args.state).expanduser()
    store = read_json(state) if state.exists() else {}
    if not isinstance(store, dict):
        raise UsageError(f"{state}: not a store of saved values (a JSON object)")
    problems = camshell.refusals(steps, allow, store)
    if problems:
        raise Epm2ModError("refused, nothing sent:\n" + "\n".join(problems))
    if args.dry_run:
        for number, line in camshell.sent_lines(steps):
            print(f"line {number}: would send {line!r}")
        for step in steps:
            if step.verb == "recall":
                print(f"line {step.number}: would recall {step.rest} from {state}")
        return 0
    earlier = dict(store)
    transcript = Path(args.out) if args.out else script.with_suffix(".log")
    if transcript.resolve() == script.resolve():
        raise UsageError(f"{transcript}: the transcript would overwrite the script")
    # When no camera is found, keep the last run's transcript: open it only after the camera is.
    mode, link = camconnect.open_link(checkout, "auto")
    try:
        log = transcript.open("w", encoding="utf-8")
    except OSError as error:
        link.close()
        raise FileError(f"{transcript}: {error.strerror}") from None
    with log:

        def say(text: str) -> None:
            """Print a transcript line and write it at once: after a hang the last line is the cause."""
            print(text, flush=True)
            log.write(text + "\n")
            log.flush()

        say(f"# {script.name} {datetime.datetime.now():%Y-%m-%d %H:%M:%S}")
        try:
            try:
                status = camshell.run_script(
                    steps,
                    camshell.Guard(allow),
                    link.shell,
                    say,
                    store=store,
                    # shortcut: no serial in Storage, where GetDeviceInfo has not run on a camera; ask there too once
                    # a camera run shows that it answers
                    camera=camprim.camera_serial(link) if mode == "mtp" else "",
                )
            except UnavailableError as error:
                if str(error) == camshell.HUNG:
                    raise UnavailableError(
                        camshell.HUNG + camshell.HUNG_SCRIPT
                    ) from None
                raise
            finally:
                with contextlib.suppress(UnavailableError, OSError):
                    link.close()  # ends our live session over MTP
                state.parent.mkdir(parents=True, exist_ok=True)
                if any(earlier.get(k, v) != v for k, v in store.items()):
                    # A rerun after a failed restore would otherwise overwrite the values saved first.
                    write_json(state.with_suffix(".prev" + state.suffix), earlier)
                write_json(state, store)
        except Epm2ModError as error:
            say(f"# {error}")
            raise
    _hint(f"transcript: {transcript}")
    if status == camshell.REFUSED:
        raise Epm2ModError(
            "a line was refused during the run; the lines before it were sent"
        )
    return DIFFERS if status == camshell.FAILED else 0


def _package(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod release package``: write the release zip."""
    from .release import make_release, release_description, release_files, zip_path

    checkout = ctx.checkout()
    version = args.release_version
    firmware = release_description(checkout, version)  # refuses a bad version
    folder = Path(args.out_dir) if args.out_dir else checkout.output_folder()
    contents = [name for name, _ in release_files(checkout, version)]
    if args.dry_run:
        out, digest = zip_path(folder, version), None
    else:
        out = make_release(checkout, folder, version)
        digest = sha256_bytes(out.read_bytes())
    if args.json:
        _document(
            args.command_name,
            True,
            dry_run=args.dry_run,
            zip=str(out),
            sha256=digest,
            firmware_sha256=firmware.sha256,
            contents=contents,
        )
    elif args.dry_run:
        print(f"would write {out}: {len(contents)} files")
    else:
        print(f"wrote {out}: {out.stat().st_size} bytes, sha256 {digest}")
    return 0


def _release(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod release check``: check the repository and show the next release. The release workflow makes it."""
    from .releasing import plan

    checkout = ctx.checkout()
    if args.build is not None and args.final:
        raise UsageError(
            "--build makes a test release: a final release holds the pinned build"
        )
    if args.final != (args.rc is not None):
        raise UsageError(
            "a final release promotes a tested rc: give --final with --from TAG"
        )
    release, problems = plan(
        checkout,
        rc=args.rc,
        build=args.build,
        summary=args.summary,
        developer_tool=args.developer_tool,
    )
    if args.json:
        _document(
            args.command_name,
            True,
            ready=release is not None,
            problems=problems,
            tag=release and release.tag,
            release_version=release and release.tag[1:],
            title=release and release.title,
            prerelease=release and not args.final,
            commit=release and release.commit,
            notes=release and release.notes,
            sha256=release and release.sha256,
            rc_sha256=release and release.rc_sha256,
        )
    elif release is None:
        for problem in problems:
            print(f"not ready: {problem}")
    else:
        print(f"{release.title}\n")  # the release page shows this title above the notes
        print(release.notes)
        _hint(
            f"ready: {release.tag} on {release.commit[:7]}. To release it: "
            f"gh workflow run release -f kind={'final' if args.final else 'rc'} "
            + (f"-f from={args.rc} " if args.rc else "")
            + (f"-f build={args.build} " if args.build else "")
            + ("-f developer_tool=true " if args.developer_tool else "")
            + (f"-f summary={shlex.quote(args.summary)} " if args.summary else "")
            + "-f dry_run=false"
        )
    return DIFFERS if release is None else 0


def _release_status(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod release status``: the test cases and whether they count for a build."""
    from . import testcases

    checkout, build, _ = _plan_build(args, ctx)
    found = testcases.rows(checkout.root, build.name)
    uncovered = testcases.uncovered(checkout.root, build.name, found)
    if args.json:
        _document(
            args.command_name,
            True,
            build=build.name,
            cases=[
                {
                    "id": r.case.id,
                    "on": r.on,
                    "sentence": r.case.sentence,
                    "state": r.state,
                    "why": r.why,
                }
                for r in found
            ],
            uncovered=uncovered,
        )
    else:
        print("\n".join(testcases.table(checkout.root, build.name)))
    good = not any(r.missing for r in found)
    return 0 if good and not uncovered else DIFFERS


def _release_report(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod release report``: the test report of a build."""
    from . import testreport

    checkout, build, _ = _plan_build(args, ctx)
    print(testreport.page(checkout.root, build.name), end="")
    return 0


def _plan_build(
    args: argparse.Namespace, ctx: Context
) -> tuple[RepoPaths, BuildDescription, Path]:
    """Return the checkout, the build that ``args.build`` names (default: the pinned build) and its plan file."""
    from .testplan import plan_path

    checkout = ctx.checkout()
    build = (
        checkout.pinned_build() if args.build is None else checkout.build(args.build)
    )
    return checkout, build, plan_path(checkout, build.name)


def _release_plan(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod release plan``: write a new test plan, or check the one there is."""
    from . import testplan

    checkout, build, path = _plan_build(args, ctx)
    released = testplan.released_in(checkout, build.name) if args.check else None
    if released:
        if args.json:
            _document(
                args.command_name,
                True,
                plan=str(path),
                since=released,
                released=True,
                problems=[],
            )
        else:
            print(
                f"{build.name} is the build of {released}: its plan was checked for that release"
            )
        return 0
    since = testplan.last_release(checkout)
    specs = testplan.changes(checkout, build, since)
    written = not path.exists() and not args.check
    if written:
        write_text(path, testplan.skeleton(build.name, since, specs), BuildError)
    text = path.read_text(encoding="utf-8") if path.exists() else None
    problems = testplan.problems(checkout, build, text, None)
    if args.json:
        _document(
            args.command_name,
            True,
            plan=str(path),
            since=since,
            changes=specs,
            written=written,
            problems=problems,
        )
    else:
        if written:
            print(
                f"wrote {checkout.relative(path)}: {len(specs)} changes since {since}; fill in every row"
            )
        for problem in problems:
            print(f"not covered: {problem}")
        if not problems:
            print(
                f"{checkout.relative(path)} covers the {len(specs)} changes since {since}"
            )
    return DIFFERS if problems and not written else 0


def _release_record(args: argparse.Namespace, ctx: Context) -> int:
    """Run ``epm2mod release record``: write the run's result into the test plan."""
    from . import testplan

    checkout, build, path = _plan_build(args, ctx)
    text = read_text(path, NotFoundError)
    digest = sha256_bytes(read_bytes(Path(args.firmware), NotFoundError))
    reads = [read_text(Path(name), NotFoundError) for name in args.read or []]
    reads += [
        testplan.record_lines(read_json(Path(name)), build.name, digest)
        for name in args.records or []
    ]
    if not reads:
        raise UsageError("give the run's results: --record FILE or --read FILE")
    carried = []
    for item in args.carried or []:
        run, _, name = item.partition(":")
        if not run.isdigit() or not name:
            raise UsageError(f"--carried {item}: give RUN:FILE")
        carried.append((int(run), read_text(Path(name), NotFoundError)))
    bases = {}
    for item in args.base_firmware or []:
        name, _, file = item.partition("=")
        if not name or not file:
            raise UsageError(f"--base-firmware {item}: give BUILD=FILE")
        bases[name] = sha256_bytes(read_bytes(Path(file), NotFoundError))
    text = testplan.with_result(text, digest, reads, carried, bases)
    write_text(path, text, BuildError)
    problems = testplan.problems(checkout, build, text, {digest})
    tested = None
    if not problems:  # the plan's camera evidence, from the plan as written
        day = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
        tested = checkout.camera_log / f"{day}-{build.name}-release-record{_MARKDOWN}"
        write_text(
            tested,
            f"# {day}: the release test plan of {build.name} passed\n\n"
            f"Written by `epm2mod release record` from the plan's Result section, firmware sha256 `{digest}`.\n\n"
            f"{testplan.tested_line(checkout, build.name, text)} firmware {digest}\n",
            BuildError,
        )
    if args.json:
        _document(
            args.command_name,
            True,
            plan=str(path),
            sha256=digest,
            problems=problems,
            tested=str(tested) if tested else None,
        )
    else:
        print(
            f"wrote the result into {checkout.relative(path)}: firmware sha256 {digest}"
        )
        for problem in problems:
            print(f"not passed: {problem}")
        if tested:
            print(f"wrote the plan's Tested line into {checkout.relative(tested)}")
    return DIFFERS if problems else 0


#: The handler of each command that runs: a flat command, or an action of a namespace. ``films`` runs ``films set``.
HANDLERS: dict[str, Handler] = {
    "cards": _cards,
    "install": _install,
    "films": _films,
    "restore": _restore,
    "inspect": _inspect,
    "serve": _serve,
    "build list": _builds,
    "build make": _make,
    "build lint": _lint,
    "build check": _build_check,
    "build pin": _pin,
    "build apply": _apply,
    "repo init": _init,
    "repo generate": _generate,
    "repo check": _repo_check,
    "repo fetch-stock": _fetch_stock,
    "look pack": _films_pack,
    "lut convert": _lut_convert,
    "lut tune": _lut_tune,
    "lut camera-check": _lut_camera_check,
    "lut refit-model": _lut_refit_model,
    "log decode": _log,
    "log compact": _log_compact,
    "camera run": _cam,
    "camera restore": _cam_restore,
    "camera snapshot": _cam,
    "camera diff": _cam,
    "camera tether": _cam_tether,
    "camera agent": _cam_agent,
    "camera get": _cam_get,
    "camera set": _cam_set,
    "camera restart": _cam_restart,
    "camera usb-mode": _cam_usb_mode,
    "camera usb-switch": _cam_usb_switch,
    "camera flash": _cam_flash,
    "camera battery": _cam_battery,
    "camera screenshot": _cam_screenshot,
    "camera record": _cam_record,
    "camera lens": _cam_lens,
    "camera take-off": _cam_take_off,
    "camera focus": _cam_focus,
    "camera clock": _cam_clock,
    "camera looks": _cam_looks,
    "camera state": _cam_state,
    "camera wait": _cam_wait,
    "camera log": _cam_log,
    "camera webcam": _cam_webcam,
    "camera commands": _cam_commands,
    "script check": _script,
    "script stage": _script,
    "script show": _script,
    "script read": _script,
    "release plan": _release_plan,
    "release record": _release_record,
    "release check": _release,
    "release status": _release_status,
    "release report": _release_report,
    "release package": _package,
}
#: The first word of each command, in the order ``--help`` and the reference show them.
TOP = (
    *("cards", "install", "films", "restore", "inspect", "serve"),
    *("build", "repo", "look", "lut", "log", "camera", "script", "release"),
)
_ORDER = list(HANDLERS)
# a namespace before its actions, the actions in the order of HANDLERS; ``films set`` after ``films``
COMMANDS = dict(
    sorted(
        COMMANDS.items(),
        key=lambda item: (
            TOP.index(item[0].split()[0]),
            " " in item[0],
            _ORDER.index(item[0]) if item[0] in _ORDER else 0,
        ),
    )
)
assert set(TOP) == {name.split()[0] for name in COMMANDS}, "TOP names each first word"


def _text(command: Command) -> str:
    """Return the description of a command's ``--help``: what it does, its output and what it needs."""
    needs = "a checkout of the repository" if command.checkout else "no checkout"
    lines = [
        command.summary,
        "",
        f"Output: {command.output}.",
        f"Needs: {needs}. Network: {command.network or 'never'}.",
    ]
    if command.json:
        top = [key for key in command.json if "." not in key and "[" not in key]
        lines.append(
            "--json: one document with "
            + ", ".join([*(k for k in COMMON_JSON if "." not in k), *top])
            + "."
        )
    return "\n".join(lines)


def _epilog(command: Command, name: str) -> str:
    """Return the examples at the end of a command's ``--help``."""
    examples = command.examples
    if (
        command.name not in HANDLERS
    ):  # a namespace: the first example of each of its actions
        examples = tuple(
            COMMANDS[action].examples[0]
            for action in HANDLERS
            if action.startswith(command.name + " ")
        )
    return "examples:\n" + "\n".join(f"  {named(line, name)}" for line in examples)


def _top_help(name: str, developer: bool) -> str:
    """Return the list of commands of ``epm2mod --help``, by group; without ``developer``, the owners' group only."""
    blocks = []
    for group, note in GROUPS.items():
        if group != OWNERS and not developer:
            continue
        lines = [f"{group} ({note}):"]
        for command in COMMANDS.values():
            # of a namespace, the list shows the namespace only: its --help lists its actions
            if command.group == group and (group == OWNERS or " " not in command.name):
                lines.append(f"  {command.name:<12} {command.summary}")
        blocks.append("\n".join(lines))
    examples = [f"{name} install --card /path/to/card", f"{name} films"]
    if developer:
        examples += [f"{name} build --help", f"{name} build make NAME"]
    blocks.append("examples:\n  " + "\n  ".join(examples))
    return "\n\n".join(blocks)


class _Parser(argparse.ArgumentParser):
    """An argument parser whose usage errors become a ``UsageError`` when the run prints ``--json``."""

    json_errors = False

    def error(self, message: str) -> NoReturn:
        """Raise ``UsageError`` for ``--json``; else print the usage and the error, and exit 2."""
        if self.json_errors:
            raise UsageError(message)
        super().error(message)


def _add_json(parser: argparse.ArgumentParser) -> None:
    """Add ``--json``."""
    parser.add_argument(
        "--json",
        action="store_true",
        help=f"print one JSON document (schema {SCHEMA}) on stdout",
    )


def _add_dry_run(parser: argparse.ArgumentParser) -> None:
    """Add ``--dry-run``."""
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print what would be written and replaced; write nothing",
    )


def _add_eject(parser: argparse.ArgumentParser) -> None:
    """Add ``--eject``."""
    parser.add_argument(
        "--eject", action="store_true", help="eject the card after the write"
    )


def _add_films(parser: argparse.ArgumentParser, name: str, required: bool) -> None:
    """Add ``--film ARTn=FILM``, which can be given more than once, and ``--olympus-filters`` in its place."""
    group = parser.add_mutually_exclusive_group(required=required)
    group.add_argument(
        "--film",
        dest="films",
        action="append",
        metavar="ARTn=FILM",
        help="a film simulation for an ART slot: ART1 (Pop Art) to ART12 (Watercolor), names from "
        f"'{name} films'. Give it once per slot. ARTn=olympus keeps the slot's Olympus art filter, and so does a "
        "slot that is not named",
    )
    group.add_argument(
        "--olympus-filters",
        action="store_true",
        help="put the Olympus art filter back in each of the 12 ART slots",
    )


def _choices(args: argparse.Namespace) -> list[str]:
    """Return the choices of ``--film``; ``--olympus-filters`` is ``ARTn=olympus`` for each of the 12 slots."""
    if args.olympus_filters:
        return [f"ART{art}={records.OLYMPUS}" for art in range(1, 13)]
    return args.films or []


def _version(text: str) -> str:
    """Return the version of ``--firmware``."""
    try:
        return check_label(text, "--firmware")
    except BuildError:
        raise argparse.ArgumentTypeError(
            f"'{text}' is not a version that the camera shows, such as 2026.12.29"
        ) from None


def _add_firmware(parser: argparse.ArgumentParser) -> None:
    """Add ``--firmware VERSION``."""
    parser.add_argument(
        "--firmware",
        metavar="VERSION",
        type=_version,
        help="the version of the camera's firmware, from MENU → SETUP → wrench tab → Firmware, such as 2026.12.29; "
        "default: read from the connected camera or the update file on the card, else the newest version",
    )


def _add_no_stabilizer(parser: argparse.ArgumentParser) -> None:
    """Add ``--disable-ibis``: the build's variant for a camera whose image stabilizer is broken."""
    parser.add_argument(
        "--disable-ibis",
        dest="no_stabilizer",
        action="store_true",
        help="for a camera whose IBIS is broken: turns IBIS off everywhere on the camera",
    )


def _add_stock(parser: argparse.ArgumentParser) -> None:
    """Add ``--cache DIR`` and ``--stock FILE``: where Olympus's firmware is."""
    parser.add_argument(
        "--cache",
        metavar="DIR",
        help="the folder that caches stock Olympus firmware; default: the project's cache folder",
    )
    parser.add_argument(
        "--stock",
        metavar="FILE",
        help="use this copy of stock Olympus firmware (verified by sha256); download nothing",
    )


def _add_destination(parser: argparse.ArgumentParser) -> None:
    """Add ``--card DIR`` and ``-o FILE``, one of which is needed."""
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--card", metavar="DIR", help="the top folder of the SD card")
    where.add_argument(
        "-o",
        "--out",
        metavar="FILE",
        help="the file to write; not on an SD card (use --card)",
    )


def _add_action(actions: Any, command_name: str, name: str) -> argparse.ArgumentParser:
    """Add the parser of the two-word command ``command_name`` to the sub-commands of its first word."""
    command = COMMANDS[command_name]
    return actions.add_parser(  # type: ignore[no-any-return]
        command_name.split()[1],
        prog=f"{name} {command_name}",
        help=command.summary.replace(
            "%", "%%"
        ),  # argparse formats a help string with %
        description=_text(command),
        epilog=_epilog(command, name),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )


def _arguments(command: str, parser: argparse.ArgumentParser, name: str) -> None:
    """Add the arguments of one command."""
    if command == "cards":
        _add_json(parser)
    elif command == "install":
        where = parser.add_mutually_exclusive_group(required=True)
        where.add_argument(
            "--card", metavar="DIR", help="the top folder of the SD card"
        )
        where.add_argument(
            "--camera",
            action="store_true",
            help="write the files through the camera, connected in USB mode MTP, in place of --card",
        )
        _add_films(parser, name, required=False)
        parser.add_argument(
            "--build",
            metavar="BUILD",
            help="the name of another build; default: the pinned build",
        )
        parser.add_argument(
            "--allow-untested",
            action="store_true",
            help="allow a build that has no passed camera test",
        )
        parser.add_argument(
            "--image",
            metavar="FILE",
            help="write this firmware file of the build, made with 'epm2mod build make' on another computer, "
            "instead of making it here; needs --sha256",
        )
        parser.add_argument(
            "--sha256",
            metavar="HEX",
            help="the sha256 that the --image file must have, as 'epm2mod build make' printed it",
        )
        _add_no_stabilizer(parser)
        _add_stock(parser)
        _add_dry_run(parser)
        _add_eject(parser)
        _add_json(parser)
    elif command == "films":
        _add_json(parser)
        actions = parser.add_subparsers(dest="action", metavar="[ACTION]")
        sub = _add_action(actions, "films set", name)
        _add_destination(sub)
        _add_films(sub, name, required=True)
        _add_firmware(sub)
        _add_dry_run(sub)
        _add_eject(sub)
        _add_json(sub)
    elif command == "restore":
        _add_destination(parser)
        _add_stock(parser)
        _add_dry_run(parser)
        _add_eject(parser)
        _add_json(parser)
    elif command == "inspect":
        parser.add_argument(
            "file", nargs="?", metavar="FILE", help="a firmware file or a look pack"
        )
        parser.add_argument(
            "--card", metavar="DIR", help="the top folder of the SD card"
        )
        _add_json(parser)
    elif command == "serve":
        parser.add_argument(
            "--port",
            type=int,
            default=0,
            help="the port on 127.0.0.1; default: a free one",
        )
        parser.add_argument(
            "--no-browser",
            action="store_true",
            help="print the page's address in place of opening the browser",
        )
        parser.add_argument(
            "--background",
            action="store_true",
            help="for the menu bar app: no browser, and stop 30 s after the webcam stops unless a page is open",
        )
        parser.add_argument(
            "--width",
            type=int,
            choices=(1920, 1280, 640),
            help="the webcam's picture width when a video app starts it; default 1920",
        )
        parser.add_argument(
            "--mirror",
            action="store_true",
            help="flip the webcam's picture left to right",
        )
        parser.add_argument(
            "--tether",
            type=Path,
            metavar="DIR",
            help="copy each new photo from the camera into this folder, from the start (macOS only)",
        )
        parser.add_argument(
            "--only",
            choices=("both", "jpeg", "raw"),
            default="both",
            help="with --tether, the files to copy; default: both",
        )
    elif command == "look pack":
        parser.add_argument(
            "list", metavar="LIST", help="a look list (JSON) of fit files"
        )
        _add_destination(parser)
        _add_firmware(parser)
        _add_dry_run(parser)
        _add_eject(parser)
        _add_json(parser)
    elif command == "lut convert":
        parser.add_argument(
            "lut", metavar="LUT", help="a .cube LUT file or a HaldCLUT .png file"
        )
        parser.add_argument(
            "-o",
            "--out",
            metavar="FILE",
            help="the fit file to write; default: the LUT's name with .npz",
        )
        parser.add_argument(
            "--finished-pictures",
            action="store_true",
            help="fit a LUT that was refused for its input: you know it is made for finished pictures",
        )
        parser.add_argument(
            "--firmware",
            metavar="VERSION",
            type=_version,
            help="the version of the camera's firmware that the fit is for, such as 2026.12.29; default: the newest",
        )
        _add_json(parser)
    elif command == "lut camera-check":
        parser.add_argument(
            "--device",
            metavar="DEV",
            help="on Linux: the camera card's partition, for example /dev/sdb1; default: the FAT partition of the OLYMPUS disk",
        )
        parser.add_argument(
            "--log",
            metavar="FILE",
            help="add the camera-log lines (Tested: PATH SHA256 PASS|FAIL commit) to FILE",
        )
        parser.add_argument(
            "--walk",
            action="store_true",
            help="the dry walk: every screen of the development, with no development and no setting changed, the "
            "GUI state and cursors logged after each key",
        )
        parser.add_argument(
            "--score",
            metavar="DIR",
            help="score the JPEGs of an earlier check (the folder it printed, or the camera's 13 JPEGs of a develop) "
            "instead of running the camera",
        )
        _add_json(parser)
    elif command == "lut refit-model":
        parser.add_argument(
            "jpegs",
            metavar="DIR",
            help="the folder of a camera check's JPEGs (lut camera-check prints it)",
        )
        parser.add_argument(
            "-o", "--out", metavar="FILE", required=True, help="the model file to write"
        )
        _add_json(parser)
    elif command == "lut tune":
        parser.add_argument(
            "--model",
            metavar="FILE",
            help="the camera model to tune against (from lut refit-model); default: the project's model",
        )
        parser.add_argument(
            "--luts",
            metavar="DIR",
            help="a folder of more .cube LUTs to fit beside the test LUTs",
        )
        parser.add_argument(
            "--jobs", type=int, help="fits run side by side; default: one per CPU"
        )
        _add_dry_run(parser)
        _add_json(parser)
    elif command == "build make":
        parser.add_argument("build", metavar="NAME", help="the name of a build")
        parser.add_argument(
            "-o",
            "--out",
            metavar="FILE",
            help="also write the firmware to FILE; not on an SD card",
        )
        parser.add_argument(
            "--out-dir",
            metavar="DIR",
            help="the output folder; default: the project's output folder",
        )
        _add_no_stabilizer(parser)
        _add_stock(parser)
        _add_dry_run(parser)
        _add_json(parser)
    elif command == "build list":
        _add_json(parser)
    elif command == "repo init":
        parser.add_argument(
            "--check",
            action="store_true",
            help="change nothing; say what is present and what is missing, and exit 1 if an item is missing",
        )
    elif command == "build lint":
        parser.add_argument("build", metavar="NAME", help="the name of a build")
    elif command == "build check":
        parser.add_argument(
            "build", metavar="NAME", help="the name of a built firmware image"
        )
        _add_no_stabilizer(parser)
        _add_json(parser)
    elif command == "repo check":
        parser.add_argument(
            "part",
            nargs="?",
            choices=("python", "web"),
            metavar="PART",
            help="python or web: that part only; default: both",
        )
    elif command == "log compact":
        parser.add_argument(
            "files",
            nargs="+",
            metavar="FILE",
            help="a kept event dictionary: the dictionary of an older build",
        )
        _add_dry_run(parser)
    elif command == "build pin":
        parser.add_argument(
            "build", metavar="NAME", help="the name of the tested build"
        )
        parser.add_argument(
            "--date",
            required=True,
            metavar="YYYY-MM-DD",
            help="the day of the camera test",
        )
        parser.add_argument(
            "--sha256",
            required=True,
            metavar="HEX",
            help="the sha256 of the flashed file, from the camera log",
        )
        parser.add_argument(
            "--no-pin",
            action="store_true",
            help="record the camera test; leave the pinned build as it is",
        )
        _add_dry_run(parser)
    elif command == "build apply":
        parser.add_argument(
            "specs", nargs="+", metavar="SPEC", help="patch spec files, in order"
        )
        parser.add_argument(
            "-o",
            "--out",
            required=True,
            metavar="FILE",
            help="the firmware file to write; not on an SD card",
        )
        parser.add_argument(
            "--from",
            dest="source",
            required=True,
            metavar="FILE",
            help="the firmware to start from",
        )
        parser.add_argument(
            "-v", "--verbose", action="store_true", help="print each change"
        )
        _add_stock(parser)
        _add_dry_run(parser)
    elif command == "repo fetch-stock":
        _add_stock(parser)
        _add_dry_run(parser)
        _add_json(parser)
    elif command == "repo generate":
        parser.add_argument(
            "--check",
            action="store_true",
            help="write nothing; list the files that differ from the generated ones, and exit 1 if any does",
        )
    elif command == "log decode":
        parser.add_argument(
            "file", metavar="FILE", help="the log file from the SD card"
        )
        parser.add_argument(
            "--dict",
            metavar="FILE",
            help="the event dictionary; default: the current one, and those of older builds",
        )
        _add_json(parser)
    elif command == "camera run":
        sub = parser
        sub.add_argument(
            "script",
            metavar="SCRIPT",
            help="one step per line: send LINE, expect REGEX, save NAME REGEX, recall NAME, wait SECONDS, "
            "until SECONDS /REGEX/ LINE; # lines are copied into the transcript",
        )
        sub.add_argument(
            "--state",
            metavar="FILE",
            default="~/.local/state/epm2mod/camera-saved",
            help="the values that save steps keep for a recall in a later run; when a run changes a value "
            "the file holds, the file before the run is kept beside it, with .prev added before its suffix; default: %(default)s",
        )
        sub.add_argument(
            "--out",
            metavar="FILE",
            help="the transcript; default: SCRIPT with the suffix .log",
        )
        sub.add_argument(
            "--dry-run",
            action="store_true",
            help="check the script and print the lines it would send; send nothing",
        )
    elif command == "camera restore":
        parser.add_argument(
            "snapshot", metavar="SNAPSHOT", help="a file that camera snapshot wrote"
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="read the camera and print the values it would write; write nothing",
        )
    elif command == "camera snapshot":
        sub = parser
        sub.add_argument("out", metavar="OUT", help="the JSON file to write")
        sub.add_argument(
            "--dry-run",
            action="store_true",
            help="print the lines it would send; send and write nothing",
        )
    elif command == "camera get":
        parser.add_argument("id", metavar="ID", type=int, help="the setting's id")
        _add_json(parser)
    elif command == "camera set":
        parser.add_argument(
            "values",
            metavar="ID VALUE",
            type=int,
            nargs="+",
            help="a setting's id and its new value; more pairs change more settings",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="read the camera and print the values it would write; write nothing",
        )
        _add_json(parser)
    elif command == "camera restart":
        _add_json(parser)
    elif command == "camera usb-mode":
        parser.add_argument(
            "mode",
            nargs="?",
            choices=("mtp", "storage", "auto"),
            help="mtp: MTP at the next plug-in, no selection screen; storage: a disk at the next plug-in; auto: "
            "the camera asks; none: read the setting only",
        )
    elif command == "camera flash":
        parser.add_argument(
            "build",
            metavar="BUILD",
            nargs="?",
            help="the build whose image 'epm2mod build make' wrote",
        )
        parser.add_argument(
            "--olympus-firmware",
            action="store_true",
            help="write Olympus's firmware instead of a build",
        )
        _add_no_stabilizer(parser)
        parser.add_argument(
            "--mac",
            metavar="USER@HOST:DIR",
            help="run the start-up checks here, then send only the image over ssh to the computer the camera is on, "
            "where DIR is a checkout, and write it there",
        )
        parser.add_argument(
            "--image-on-stdin",
            metavar="LABEL",
            help="the camera's side of --mac: read the image on stdin, which the sending command checked, and "
            "prove the write by LABEL (none for Olympus's firmware)",
        )
    elif command == "camera screenshot":
        parser.add_argument("file", metavar="FILE", help="the PNG file to write")
    elif command == "camera record":
        parser.add_argument("file", metavar="FILE", help="the MP4 file to write")
        parser.add_argument(
            "--seconds",
            type=float,
            help="stop after this many seconds (default: run until Ctrl-C)",
        )
    elif command == "camera take-off":
        parser.add_argument(
            "files",
            metavar="NAME",
            nargs="+",
            help="a file's name on the card, such as PC300012.JPG",
        )
        parser.add_argument(
            "-o",
            "--output",
            metavar="FOLDER",
            default=".",
            help="the folder for the copies; default: this folder",
        )
    elif command == "camera clock":
        parser.add_argument(
            "--set",
            action="store_true",
            help="write this computer's date and time to the camera first",
        )
    elif command == "camera state":
        parser.add_argument(
            "--expect-build",
            metavar="NAME",
            help="exit 1 unless the camera runs the build NAME (its label is the description's)",
        )
        _add_json(parser)
    elif command == "camera log":
        parser.add_argument(
            "--build",
            metavar="NAME",
            help="the build on the camera, for its event dictionary; default: the build with the camera's label",
        )
        parser.add_argument(
            "--since",
            metavar="CURSOR",
            type=_log_cursor,
            help="the cursor (A:B) of an earlier read's cursor line; default: every record the rings still hold",
        )
        parser.add_argument(
            "--expect",
            metavar="EVENT[:ACTION]",
            type=_log_expect,
            help="exit 0 only when a record of EVENT (with that action field) is there since the cursor and no "
            "error record is",
        )
        _add_json(parser)
    elif command == "camera wait":
        parser.add_argument(
            "event", choices=("usb",), help="usb: the camera on the USB bus"
        )
        parser.add_argument(
            "--mode",
            choices=("mtp", "storage", "any", "none"),
            default="any",
            help="the USB mode to wait for; none: until the camera has left USB",
        )
        parser.add_argument(
            "--timeout",
            metavar="SECONDS",
            type=float,
            default=120.0,
            help="the longest wait",
        )
    elif command == "camera usb-switch":
        parser.add_argument(
            "mode",
            choices=("storage", "mtp"),
            help="storage: the card as a disk; mtp: MTP, which macOS reaches without admin rights",
        )
    elif command == "camera tether":
        parser.add_argument(
            "folder", metavar="DIR", help="the folder the photos go into"
        )
        parser.add_argument(
            "--shoot",
            metavar="N",
            type=int,
            default=0,
            help="take N photos from this computer, one after another, then stop",
        )
        parser.add_argument(
            "--count",
            metavar="N",
            type=int,
            help="stop after N photos have landed; default: run until Ctrl-C",
        )
        parser.add_argument(
            "--only",
            choices=("both", "jpeg", "raw"),
            default="both",
            help="which files of each photo to keep: %(choices)s; default: %(default)s",
        )
        parser.add_argument(
            "--raw-jpeg",
            action="store_true",
            help="set the camera to RAW+JPEG for the run over the cable, and back at the end",
        )
        parser.add_argument(
            "--debug-log",
            action="store_true",
            help="switch the camera's Debug Log On for the run over the cable, and back at the end",
        )
        parser.add_argument(
            "--report",
            metavar="FILE",
            help="write the run's report (JSON) with its checks; exit 1 if a check fails",
        )
    elif command == "camera agent":
        parser.add_argument(
            "what",
            choices=("install", "uninstall", "status"),
            help="install: load the agent with the installed app's signed helper, else with this copy's own "
            "helper (the one a release carries, else built with swiftc); uninstall: unload it; status: whether it "
            "answers",
        )
    elif command == "camera webcam":
        parser.add_argument(
            "--width",
            type=int,
            choices=(1920, 1280, 640),
            default=1920,
            help="the width of the frames served, with the camera's aspect (default 1920)",
        )
        parser.add_argument(
            "--port", type=int, default=8484, help="the local port (default 8484)"
        )
        parser.add_argument(
            "--seconds",
            type=float,
            default=0.0,
            help="stop after this many seconds (default: run until Ctrl-C)",
        )
        parser.add_argument(
            "--report", metavar="FILE", help="write what the session measured (JSON)"
        )
        parser.add_argument(
            "--segment",
            type=float,
            default=0.0,
            metavar="SECONDS",
            help="restart the recording this often, to measure the restart gap in a short run (default: once, "
            "60 s before the camera's own end at about 26 minutes)",
        )
        parser.add_argument(
            "--stop-file",
            metavar="FILE",
            help="stop as Ctrl-C does when FILE appears (for a script that started it)",
        )
        parser.add_argument(
            "--tether",
            metavar="DIR",
            help="also write each photo the camera takes into DIR, as camera tether does",
        )
        parser.add_argument(
            "--shoot",
            metavar="N",
            type=int,
            default=0,
            help="with --tether: take N photos from this computer during the stream, one after another",
        )
    elif command == "camera commands":
        parser.add_argument(
            "--search",
            metavar="WORD",
            nargs="+",
            default=[],
            help="show only the commands whose row holds every WORD (any case): a name, a help word, an address",
        )
        _add_json(parser)
    elif command == "camera diff":
        parser.add_argument("a", metavar="A", help="the earlier snapshot")
        parser.add_argument("b", metavar="B", help="the later snapshot")
        _add_json(parser)
    elif command == "script show":
        parser.add_argument("file", metavar="FILE", help="a compiled script")
        _add_json(parser)
    elif command.startswith("script "):
        action = command.split()[1]
        if action == "read":
            parser.add_argument("log", metavar="LOG", help="the camera's log file")
        parser.add_argument("source", metavar="SOURCE", help="the source of the test")
        if action == "stage":
            where = parser.add_mutually_exclusive_group(required=True)
            where.add_argument(
                "card", metavar="CARD", nargs="?", help="the card folder to write"
            )
            where.add_argument(
                "--camera",
                action="store_true",
                help="write the script through the camera, connected in USB mode MTP, in place of CARD",
            )
        if action in ("check", "stage"):
            parser.add_argument(
                "--looks",
                metavar="FILE",
                help="a look pack (EPM2LOOK.BIN) on the emulator's card for a script that uses its film simulations",
            )
        parser.add_argument(
            "--build",
            metavar="NAME",
            help="the build the script is for; default: the pinned build",
        )
        _add_no_stabilizer(parser)
        if action == "read":
            _add_json(parser)
        parser.set_defaults(dict=None)
    elif command == "release package":
        parser.add_argument(
            "--out-dir",
            metavar="DIR",
            help="the folder for the zip; default: the output folder",
        )
        parser.add_argument(
            "--release-version",
            required=True,
            metavar="V",
            help="the calendar version, like 2026.11.18 or 2026.11.18-rc.1; "
            "2026.11.18-NAME.1 holds the build NAME in place of the pinned one",
        )
        _add_dry_run(parser)
        _add_json(parser)
    elif command in ("release plan", "release record"):
        parser.add_argument(
            "build",
            nargs="?",
            metavar="NAME",
            help="the build to release; default: the pinned build",
        )
        if command == "release plan":
            parser.add_argument(
                "--check",
                action="store_true",
                help="check the plan that is there and write nothing; a missing plan is a problem",
            )
        else:
            parser.add_argument(
                "--record",
                action="append",
                dest="records",
                metavar="FILE",
                help="a sealed camera run record of the build on this firmware: its "
                "criteria and each script's end status; give it once per record",
            )
            parser.add_argument(
                "--read",
                action="append",
                metavar="FILE",
                help="the output of 'epm2mod script read' or of a check that prints PASS and FAIL lines (the "
                "webcam's .read files); give it once per file",
            )
            parser.add_argument(
                "--firmware",
                required=True,
                metavar="FILE",
                help="the firmware file that the camera ran (E1019999.BIN of the card)",
            )
            parser.add_argument(
                "--carried",
                action="append",
                metavar="RUN:FILE",
                help="a run carried over from the tested build that the plan's section Carry-over names: "
                "the output of 'epm2mod script read' or of the host checks; only that run's listed criteria count",
            )
            parser.add_argument(
                "--base-firmware",
                action="append",
                metavar="BUILD=FILE",
                help="the firmware file that the carried-over runs of the tested build BUILD ran; once per build",
            )
        _add_json(parser)
    elif command in ("release status", "release report"):
        parser.add_argument(
            "build",
            nargs="?",
            metavar="NAME",
            help="the build (default: the pinned build)",
        )
        if command == "release status":
            _add_json(parser)
    elif command == "release check":
        parser.add_argument(
            "--final",
            action="store_true",
            help="a release for everyone (vYYYY.MM.DD), made from the rc --from names; "
            "default: a test release (-rc.N)",
        )
        parser.add_argument(
            "--from",
            dest="rc",
            metavar="TAG",
            help="the tested rc that a final release promotes, like v2026.11.29-rc.1: "
            "its commit, its date and its firmware",
        )
        parser.add_argument(
            "--build",
            metavar="NAME",
            help="a test release of this camera-tested build in place of the pinned one (-NAME.N)",
        )
        parser.add_argument(
            "--developer-tool",
            action="store_true",
            help="release a build that holds a developer tool, this once; without it such a build is refused",
        )
        parser.add_argument(
            "--summary",
            default="",
            metavar="TEXT",
            help="what is new in this release, in plain sentences for users; the notes show it under the title",
        )
        _add_json(parser)


def build_parser(name: str, developer: bool) -> argparse.ArgumentParser:
    """Return the argument parser of the ``epm2mod`` command.

    Args:
        name: the program's name in usage lines and examples (``prog``).
        developer: True to list the commands for developers and releases in ``--help`` (in a checkout).
    """
    parser = _Parser(
        prog=name,
        usage=f"{name} [--version] [--project DIR] COMMAND [ARGS]",
        description="Make EPM2Mod, firmware for the Olympus PEN E-PM2, and put it on an SD card. "
        f"'{name} COMMAND --help' describes a command.",
        epilog=_top_help(name, developer),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "--project",
        metavar="DIR",
        help=f"the project folder, which holds {MANIFEST}; default: the nearest folder at or above "
        "the current folder that holds one",
    )
    commands = parser.add_subparsers(
        dest="command",
        required=True,
        metavar="COMMAND",
        help="one of the commands below",
    )
    for top in TOP:
        command = COMMANDS[top]
        sub = commands.add_parser(
            top,
            prog=f"{name} {top}",
            description=_text(command),
            epilog=_epilog(command, name),
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        if top in HANDLERS:
            sub.set_defaults(run=HANDLERS[top], command_name=top)
            _arguments(top, sub, name)
            continue
        actions = sub.add_subparsers(dest="action", metavar="ACTION", required=True)
        for command_name, handler in HANDLERS.items():
            if command_name.startswith(top + " "):
                action = _add_action(actions, command_name, name)
                action.set_defaults(run=handler, command_name=command_name)
                _arguments(command_name, action, name)
    return parser


@contextlib.contextmanager
def interruptible() -> Iterator[None]:
    """Turn termination signals into one ``KeyboardInterrupt`` for a block.

    Closing the terminal or stopping the process politely then runs the same
    clean-up as Ctrl-C. After the first signal (Ctrl-C included) further ones
    are ignored until the block ends, so the clean-up itself is not
    interrupted. The handlers that were there before are put back. Outside the
    main thread, where handlers cannot be set, nothing is changed.
    """

    def interrupt(number: int, frame: object) -> None:
        """Ignore further signals and raise the interrupt in the main thread."""
        for other in before:
            signal.signal(other, signal.SIG_IGN)
        raise KeyboardInterrupt

    names = ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK")
    signals = [getattr(signal, name) for name in names if hasattr(signal, name)]
    before: dict[int, Any] = {}
    try:
        for number in signals:
            before[number] = signal.signal(number, interrupt)
    except ValueError:
        pass
    try:
        yield
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)


def _project_of(argv: Sequence[str]) -> str | None:
    """Return the folder that ``--project`` names before the command, or None."""
    for index, word in enumerate(argv):
        if word == "--project":
            return argv[index + 1] if index + 1 < len(argv) else None
        if word.startswith("--project="):
            return word.partition("=")[2]
        if not word.startswith("-"):
            return None
    return None


def _command_of(argv: Sequence[str]) -> str | None:
    """Return the command that the arguments name (``films set`` for a sub-command), or None."""
    words = [
        word
        for index, word in enumerate(argv)
        if not word.startswith("-") and (index == 0 or argv[index - 1] != "--project")
    ]
    if not words or words[0] not in TOP:
        return None
    if len(words) > 1 and f"{words[0]} {words[1]}" in COMMANDS:
        return f"{words[0]} {words[1]}"
    return words[0]


def main(argv: Sequence[str] | None = None, context: Context | None = None) -> int:
    """Run the ``epm2mod`` command and return its exit status."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    for stream in (sys.stdout, sys.stderr):
        # A console that cannot show a character must not stop a run half-way.
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")
    if context is None:
        project = _project_of(arguments)
        context = Context(
            lambda: catalogue.locate(project=None if project is None else Path(project))
        )
    ctx = context
    name = prog()
    as_json = "--json" in arguments
    command = _command_of(arguments)

    def failed(code: str, status: int, message: str, override: str | None) -> int:
        """Report a failure on stderr and, with ``--json``, as a document; return its exit status."""
        print(f"{name}: {message}", file=sys.stderr)
        if as_json:
            _document(
                command, False, error=_error_json(code, status, message, override)
            )
        return status

    _Parser.json_errors = as_json
    try:
        try:
            args = build_parser(name, ctx.has_checkout()).parse_args(arguments)
        finally:
            _Parser.json_errors = False
        handler: Handler = args.run
        ctx.use(
            cache=getattr(args, "cache", None),
            stock=getattr(args, "stock", None),
            out_dir=args.out_dir if args.command_name == "build make" else None,
        )
        with interruptible():
            return handler(args, ctx)
    except Epm2ModError as error:
        message = named(str(error), run_name())
        return failed(error.code, error.exit_status, message, error.override)
    except KeyboardInterrupt:
        return failed(
            "interrupted",
            INTERRUPTED,
            "interrupted; no file was left half-written",
            None,
        )
    except Exception as error:  # an internal error: the caller reports it
        traceback.print_exc()
        return failed("internal", INTERNAL, f"internal error: {error!r}", None)
