"""Plan a release (``epm2mod release check``): check and name the next release of the pinned build.

The release workflow on GitHub (started by hand, ``workflow_dispatch``) runs
the hard checks and this, makes the zip with ``epm2mod release package``, tests it on
three systems, and then publishes the GitHub release, which creates the tag. No
person pushes a tag. This module only decides whether the repository is ready,
which version comes next, and what the notes say.

The version is a calendar version: the day of the release in UTC, and a
number. ``2026.11.25-rc.N`` is a test release, N one more than the highest
existing tag of that day (1 for the first). A test release of another
camera-tested build (``--build NAME``) is ``2026.11.25-NAME.N``. A final
release promotes a tested rc (``--final --from v2026.11.25-rc.N``): it is made
from the rc's commit, keeps the rc's date as its version (``2026.11.25``) on
any day, and installs the same firmware, which the plan checks against the
sha256 in the rc's notes.

The camera's Firmware screen shows the same date: the release holds the
camera-tested build with its label set to the day of the release
(``release.stamp``). That image is checked before it is released: it differs
from the tested one only in the date (``release.check_only_the_label_differs``),
and it passes the free-space and start-up checks. The notes give both sha256.
"""

from __future__ import annotations

import datetime
import json
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import camruns, readme, testplan
from .builds import pinned_description
from .errors import BuildError, Epm2ModError
from .fileio import read_text, write_bytes
from .hashing import sha256_bytes
from .paths import RepoPaths
from .pipeline import check_free_space, check_in_emulator, no_stabilizer_image
from .release import check_only_the_label_differs, check_version, stamp

#: The tags of the pinned build's releases (final, second of a day, rc), as git globs. A test release of a named
#: build (``vLABEL-NAME.N``) matches none, so the next release's changes are counted from the last of these.
RELEASE_TAGS = ("v????.??.??", "v????.??.??.*", "v????.??.??-rc.*")

#: An rc of the pinned build, which a final release promotes; group 1 is its date.
_RC = re.compile(r"v(\d{4}\.\d{2}\.\d{2})-rc\.[1-9]\d*")

#: The firmware line of the release notes (``release_notes``); group 1 is the sha256 that the release installs.
_FIRMWARE = re.compile(r"^Firmware: EPM2Mod [^,]+, sha256 `([0-9a-f]{64})`", re.M)

#: The type and scope of a commit subject, which the notes leave out: "fix(films): x (#13)" becomes "x (#13)".
_TYPE = re.compile(r"^[a-z]+(\([^)]*\))?!?: ")


def next_version(
    day: str, tags: list[str], final: bool, build: str | None = None
) -> str:
    """Return the next calendar version for a release made on ``day``.

    Args:
        day: the day of the release in UTC, like ``2026.11.19``.
        tags: the existing tag names, like ``v2026.11.19-rc.1``.
        final: True for a release for everyone, False for a test release.
        build: the name of the build of a test release that is not the pinned build.

    Raises:
        BuildError: if the final release of that date is already tagged.
    """
    if final:
        if f"v{day}" in tags:
            raise BuildError(f"v{day} is already tagged")
        return day
    kind = build or "rc"
    numbers = [
        int(m.group(1))
        for tag in tags
        if (m := re.fullmatch(rf"v{re.escape(day)}-{re.escape(kind)}\.(\d+)", tag))
    ]
    return f"{day}-{kind}.{max(numbers, default=0) + 1}"


def release_notes(
    label: str,
    sha256: str,
    previous: str | None,
    changes: list[str],
    tested: tuple[str, str] | None = None,
    summary: str = "",
    install: str = "",
) -> str:
    """Return the release notes: the summary (or else the changes), the firmware and the install steps.

    The release page shows the title (``Plan.title``) above them, so the notes do not repeat it.

    Args:
        label: the build's label, which the camera's Firmware screen shows.
        sha256: the firmware file's SHA-256.
        previous: the tag of the release before, if any.
        changes: the subjects of the feat and fix commits since ``previous``.
        tested: the sha256 and the label of the camera-tested build, if the release holds it with another label.
        summary: what is new, in sentences that a person writes. It comes first, in place of the list of
            changes: the commit subjects are written for developers.
        install: the install steps (the manifest's ``release_notes`` file). They come last.
    """
    lines: list[str] = []
    if summary.strip():
        lines += [summary.strip(), ""]
    elif changes:
        lines += [f"Changes since {previous}:" if previous else "Changes:", ""]
        lines += [f"- {_TYPE.sub('', change)}" for change in changes]
        lines.append("")
    firmware = f"Firmware: EPM2Mod {label}, sha256 `{sha256}`."
    if tested is not None:
        firmware += (
            f" It is the camera-tested build (sha256 `{tested[0]}`) with the release's date on the"
            " Firmware screen."
        )
    lines += [firmware, ""]
    if install:
        lines += [install.rstrip("\n"), ""]
    return "\n".join(lines)


def _git(paths: RepoPaths, *args: str) -> str:
    """Run git in the repository and return its output, stripped."""
    done = subprocess.run(
        ["git", *args],
        cwd=paths.root,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode:
        raise BuildError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout.strip()


def _gh(paths: RepoPaths, *args: str) -> str:
    """Run gh in the repository and return its output."""
    try:
        done = subprocess.run(
            ["gh", *args],
            cwd=paths.root,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        raise BuildError(f"gh cannot run: {error}") from error
    if done.returncode:
        raise BuildError(f"gh {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout


def promoted(paths: RepoPaths, rc: str, tags: list[str]) -> tuple[str, str]:
    """Return the date and the firmware sha256 of the rc that a final release promotes.

    Args:
        paths: the checkout.
        rc: the rc's tag, like ``v2026.11.29-rc.1``.
        tags: the existing tag names.

    Raises:
        BuildError: if ``rc`` is not an rc of the pinned build, is not tagged, its GitHub release is not a published
            pre-release, or its notes give no firmware sha256.
    """
    match = _RC.fullmatch(rc)
    if match is None:
        raise BuildError(
            f"{rc} is not a test release of the pinned build, like v2026.11.29-rc.1"
        )
    if rc not in tags:
        raise BuildError(f"{rc} is not tagged")
    view = json.loads(
        _gh(paths, "release", "view", rc, "--json", "isPrerelease,isDraft,body")
    )
    if not view["isPrerelease"] or view["isDraft"]:
        raise BuildError(f"the GitHub release {rc} is not a published pre-release")
    firmware = _FIRMWARE.search(view["body"])
    if firmware is None:
        raise BuildError(f"the notes of {rc} give no firmware sha256")
    return match.group(1), firmware.group(1)


@dataclass(frozen=True)
class Plan:
    """A release that is ready to make.

    Attributes:
        tag: the tag name, like ``v2026.11.19-rc.1``.
        commit: the commit to tag.
        notes: the release notes.
        sha256: the sha256 of the firmware that the release installs.
        rc_sha256: the firmware sha256 in the notes of the rc that a final release promotes, or None.
    """

    tag: str
    commit: str
    notes: str
    sha256: str
    rc_sha256: str | None = None

    @property
    def title(self) -> str:
        """The title of the release page, like ``EPM2Mod 2026.11.19-rc.1``."""
        return f"EPM2Mod {self.tag[1:]}"


def plan(
    paths: RepoPaths,
    rc: str | None = None,
    build: str | None = None,
    day: str | None = None,
    summary: str = "",
    developer_tool: bool = False,
) -> tuple[Plan | None, list[str]]:
    """Check the repository and return the release to make, or the problems.

    ``rc`` is the tag of the tested rc that a final release promotes; None makes a test release.
    ``build`` names the build of a test release in place of the pinned build.
    ``day`` is the day of a test release, like ``2026.11.25`` (default: today in UTC). A final release has the rc's.
    ``summary`` is what is new, in sentences that a person writes. The notes show it under the title.
    ``developer_tool`` allows this one release of a build whose description says ``developer_tool``.
    """
    if day is None:
        day = datetime.datetime.now(datetime.timezone.utc).strftime("%Y.%m.%d")
    problems: list[str] = []
    chosen = pinned_description(paths) if build is None else paths.build(build)
    which = "the pinned build" if build is None else "the build"
    if chosen.developer_tool and not developer_tool:
        problems.append(
            f"{which} {chosen.name} holds a developer tool and is not for a release; "
            "to release it this once, give --developer-tool"
        )
        return None, problems
    if chosen.sha256 is None or chosen.camera_tested is None:
        problems.append(f"{which} {chosen.name} has no camera test")
        return None, problems
    if chosen.label is None:
        problems.append(f"{which} {chosen.name} has no label")
        return None, problems
    if _git(paths, "status", "--porcelain", "--untracked-files=no"):
        problems.append("the working tree has changes: commit or stash them")
    _git(paths, "fetch", "--quiet", "--tags", "origin")
    tags = _git(paths, "tag", "--list", "v*").split()
    rc_sha256 = None
    if rc is not None:
        try:
            day, rc_sha256 = promoted(paths, rc, tags)
        except BuildError as error:
            return None, problems + [str(error)]
    commit = _git(paths, "rev-parse", "HEAD")
    if rc is None and commit != _git(paths, "rev-parse", "origin/main"):
        problems.append("HEAD is not origin/main: push, or check out main")
    if rc is not None and commit != _git(paths, "rev-parse", f"{rc}^{{commit}}"):
        problems.append(f"HEAD is not {rc}: check it out")
    # the plan is read from main: a final release is made from the rc's commit, and the run's result comes after it
    plan_file = paths.relative(testplan.plan_path(paths, chosen.name))
    try:
        plan_text: str | None = _git(paths, "show", f"origin/main:{plan_file}")
    except BuildError:
        plan_text = None
    # A release of the pinned build needs the sealed records of its camera runs. A final release promotes an rc that
    # this gated: it needs the same record, of the build or of the rc's firmware, and no new camera run.
    if build is None:
        shas = [str(chosen.sha256)] + ([rc_sha256] if rc_sha256 else [])
        if chosen.no_stabilizer is not None and chosen.no_stabilizer.sha256:
            shas.append(chosen.no_stabilizer.sha256)
        problems += camruns.release_problems(
            paths.location("camera_runs"),
            chosen.name,
            shas,
            testplan.covered_elsewhere(plan_text or ""),
        )
    # the plan of the build of the last final release was checked for that release: no change since
    if not testplan.released_in(paths, chosen.name):
        problems += [
            f"test plan: {p}" for p in testplan.problems(paths, chosen, plan_text, None)
        ]
    try:
        menus: str | None = _git(
            paths,
            "show",
            f"origin/main:{paths.relative(testplan.menus_path(paths, chosen.name))}",
        )
    except BuildError:
        menus = None
    problems += [f"menus: {p}" for p in testplan.menu_problems(paths, chosen, menus)]
    if not readme.is_current(paths):
        problems.append(
            "the generated documents are out of date: run 'epm2mod repo generate'"
        )
    problems += [f"feature list: {p}" for p in readme.feature_problems(paths)]
    try:
        version = next_version(day, tags, rc is not None, build)
        check_version(version)
    except BuildError as error:
        return None, problems + [str(error)]
    released, tested = chosen, None
    firmware: set[str] = (
        set()
    )  # the sha256 of the released image and of its Disable IBIS variant
    if not problems:
        # the image that is released, with the label of the day or as tested: checked here, on this computer
        try:
            released, image = stamp(paths, chosen, day)
            check_free_space(paths, released)
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / f"{released.name}.BIN"
                write_bytes(path, image, BuildError)
                check_in_emulator(paths, path)
                if released.no_stabilizer is not None:
                    variant = released.with_no_stabilizer()
                    check_free_space(paths, variant)
                    variant_image = no_stabilizer_image(paths, released)[0]
                    firmware.add(sha256_bytes(variant_image))
                    write_bytes(path, variant_image, BuildError)
                    check_in_emulator(paths, path, variant.boot_differs)
            if released.sha256 != chosen.sha256:
                tested = (chosen.sha256, chosen.label)
                # When the rc only relabels the tested build, count the camera run of the tested build (stamp checked it).
                firmware.add(str(chosen.sha256))
                if released.no_stabilizer is not None:
                    tested_variant = no_stabilizer_image(paths, chosen)[0]
                    check_only_the_label_differs(paths, tested_variant, variant_image)
                    firmware.add(sha256_bytes(tested_variant))
        except Epm2ModError as error:
            problems.append(f"the build with the label {day}: {error}")
        else:
            if rc_sha256 is not None and released.sha256 != rc_sha256:
                problems.append(
                    f"the firmware {released.sha256} is not the firmware of {rc} ({rc_sha256})"
                )
            if rc is not None and plan_text is not None and released.sha256 is not None:
                firmware.add(released.sha256)
                problems += [
                    f"test plan: {p}"
                    for p in testplan.result_problems(plan_text, firmware)
                ]
    if problems or released.sha256 is None or released.label is None:
        return None, problems
    previous: str | None = rc
    changes: list[str] = []  # a final release is the rc: no commits since it
    if rc is None:
        try:
            matches = [arg for pattern in RELEASE_TAGS for arg in ("--match", pattern)]
            previous = _git(paths, "describe", "--tags", "--abbrev=0", *matches, "HEAD")
        except BuildError:
            previous = None
        since = f"{previous}..HEAD" if previous else "HEAD"
        subjects = _git(paths, "log", "--format=%s", since).splitlines()
        changes = [s for s in subjects if re.match(r"(feat|fix)\b", s)]
    notes = release_notes(
        released.label,
        released.sha256,
        previous,
        changes,
        tested,
        summary,
        read_text(paths.release_notes, BuildError),
    )
    return Plan(f"v{version}", commit, notes, released.sha256, rc_sha256), []
