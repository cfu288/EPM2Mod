"""The generated parts of the documents (``epm2mod repo generate``).

Some facts in the documents repeat data that the repository holds elsewhere:
the pinned build and its SHA-256, the list of builds, the list of film looks,
the camera steps. Those parts are generated, so they cannot go out of date.
Each one sits between two marker comments, in one of the documents that the
project manifest lists (``RepoPaths.documents``)::

    <!-- BEGIN GENERATED: name -->
    ...
    <!-- END GENERATED: name -->

``update`` replaces what is between the markers. Text outside them is never
touched. Each block must be there once, in any one of the documents. A link in
a block is relative to the folder of the document that holds it.

The CLI reference (``RepoPaths.cli_reference``) is generated whole
(``cli_reference``), from the command definitions of ``cli``. A test fails if a
document is not up to date.
"""

from __future__ import annotations

import csv
import os
import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .builds import all_descriptions, pinned_description
from .errors import BuildError
from .fileio import read_json, read_text, write_text
from .looks import records
from .paths import MANIFEST, RepoPaths

_BLOCK = re.compile(
    r"(<!-- BEGIN GENERATED: (?P<name>[a-z-]+) -->\r?\n)(?P<body>.*?)"
    r"(<!-- END GENERATED: (?P=name) -->)",
    re.DOTALL,
)
_MARKER = re.compile(r"<!-- (?:BEGIN|END) GENERATED: [^>]*-->")


def cell(text: str) -> str:
    """Return ``text`` made safe for one cell of a Markdown table.

    White space becomes single spaces, ``|`` is escaped, and ``<`` and ``>``
    become entities, so the text cannot end the cell or hold a marker comment.
    """
    escaped = " ".join(text.split()).replace("&", "&amp;")
    return escaped.replace("<", "&lt;").replace(">", "&gt;").replace("|", "\\|")


def link(path: Path, folder: Path) -> str:
    """Return a Markdown link target for ``path`` from a document in ``folder``."""
    return Path(os.path.relpath(path, folder)).as_posix()


def pinned_block(paths: RepoPaths, folder: Path) -> str:
    """Return the text that names the pinned build and gives the two SHA-256 values."""
    pinned = pinned_description(paths)
    stock = pinned.stock_firmware
    released = ""
    if pinned.label is not None:
        # a release shows its own day on the Firmware screen (release.stamp), so its sha256 is another one
        released = (
            "\nA release holds this firmware with the day of the release on the Firmware screen. "
            "Its sha256 is then another one: the release notes give both.\n"
        )
    # the build's description is written for developers; users get the feature list
    features = f"{link(paths.readme, folder)}#added-features"
    return (
        f"`install` on the command line writes the firmware **`{pinned.name}`**, with every feature in the "
        f"[feature list]({features}). "
        f"It passed its camera test on {pinned.camera_tested} ([camera log]({link(paths.camera_log, folder)}/)). "
        "The installer writes the firmware of its release."
        "\n\n"
        "| | sha256 |\n|---|---|\n"
        f"| Stock firmware, `{stock.file_name}` | `{stock.sha256}` |\n"
        f"| Firmware that `install` writes, `{pinned.name}` | `{pinned.sha256}` |\n"
        + released
    )


def builds_block(paths: RepoPaths, folder: Path) -> str:
    """Return the table of all tested builds, the pinned one first."""
    pinned = pinned_description(paths)
    tested = [build for build in all_descriptions(paths) if build.tested]
    tested.sort(key=lambda build: (build.name != pinned.name, build.name))
    rows = [
        f"| `{build.name}`{' (pinned)' if build.name == pinned.name else ''} "
        f"| {cell(build.what)} | {len(build.specs)} | {build.camera_tested} "
        f"| `{build.sha256}` |"
        for build in tested
    ]
    head = (
        "| Build | What | Patch specs | Camera-tested | sha256 |\n"
        "|---|---|---|---|---|\n"
    )
    return head + "\n".join(rows) + "\n"


def films_block(paths: RepoPaths, folder: Path) -> str:
    """Return the table of every film a look file can hold.

    The firmware keeps Olympus's art filters; the films reach the camera in a look file (the film records).
    The command-line name is what ``epm2mod install --film ART1=NAME`` and ``epm2mod films set --film ART1=NAME``
    take.
    """
    films = records.load(paths)
    rows = [
        f"| {cell(film.name)} | `{film.id}` | {cell(film.film)} ({cell(film.medium)}) "
        f"| {cell(film.kind)} |"
        for film in films.films.values()
    ]
    return (
        "| Menu name | Command-line name | Film | Type |\n|---|---|---|---|\n"
        + "\n".join(rows)
        + "\n"
    )


def _code(text: str) -> str:
    """Return ``text`` as inline code for a Markdown table cell."""
    return "`" + text.replace("|", "\\|") + "`"


def cli_reference(paths: RepoPaths) -> str:
    """Return the CLI reference page: every command, its arguments and defaults, its JSON keys and exit statuses.

    It is made from the command definitions (``cli.COMMANDS`` and ``cli.build_parser``), so it cannot go out of
    date.
    """
    import argparse

    from . import cli

    parser = cli.build_parser(cli.PROG, developer=True)
    subparsers = {}
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, sub in action.choices.items():
                subparsers[name] = sub
                for inner in sub._actions:
                    if isinstance(inner, argparse._SubParsersAction):
                        for child, child_parser in inner.choices.items():
                            subparsers[f"{name} {child}"] = child_parser
    lines = [
        "# Command-line reference",
        "",
        "<!-- Generated by `epm2mod repo generate` from the command definitions. Do not edit. -->",
        "",
        "Run a command with `uv run epm2mod COMMAND` in a checkout, or with the launcher in the release folder. "
        "`epm2mod COMMAND --help` shows the same text.",
        "",
        "## Rules",
        "",
        f"- `--project DIR`, before the command, names the project folder: the folder of its `{MANIFEST}`. Without "
        "it, the project is the nearest folder at or above the current folder that holds one. With none, a "
        "command exits 6.",
        "- `--card DIR` is the top folder of an SD card. `-o FILE` is always a file, and never a file on an SD card "
        "that `epm2mod cards` lists (use `--card`).",
        "- Results go to stdout. Progress, hints and the camera steps go to stderr.",
        "- `--json` prints one document on stdout, on success and on failure (usage errors included). A file whose "
        "sha256 on the card is already right is not written again (`unchanged`).",
        "- `--dry-run` prints what would be written and replaced, and writes nothing.",
        "- No command asks a question. A refusal names the flag that overrides it (`--allow-untested`).",
        "- `--film ARTn=FILM` puts one film simulation in one ART slot: ART1 to ART12, as in the camera's ART menu "
        "(ART1 Pop Art ... ART12 Watercolor). A slot named twice is an error. A slot that is not named keeps its "
        "Olympus art filter, and so does a slot named `ARTn=olympus`. `--olympus-filters`, in place of `--film`, "
        "puts the Olympus art filter back in each of the 12 slots. With neither, `install` writes the firmware "
        "only.",
        "- In the release folder, the launcher's name takes the place of `epm2mod` "
        "in usage lines, examples and hints, and `--help` lists the commands for camera owners only.",
        "",
        "| Exit status | Means | What a caller does |",
        "|---|---|---|",
        *(
            f"| {status} | {cell(text)} | {cell(action)} |"
            for status, (text, action) in cli.EXIT_STATUSES.items()
        ),
        "",
        "## JSON documents",
        "",
        f"Every `--json` document has these keys (`schema` {cli.SCHEMA}). An added key does not change `schema`; a "
        "removed or renamed key, or a changed type, does. Ignore the keys you do not know. `a[].b` is the key `b` "
        "of each item of the list `a`; `a.b` is the key `b` of the object `a`.",
        "",
        *(f"- `{key}`: {text}" for key, text in cli.COMMON_JSON.items()),
    ]
    for group, note in cli.GROUPS.items():
        lines += ["", f"## {group}", "", f"These commands {note}."]
        for name, command in cli.COMMANDS.items():
            if command.group != group:
                continue
            sub = subparsers[name]
            usage = " ".join(sub.format_usage().split())
            usage = usage.removeprefix("usage: ")
            needs = "a checkout" if command.checkout else "no checkout"
            lines += [
                "",
                f"### {cli.PROG} {name}",
                "",
                command.summary,
                "",
                "```",
                usage,
                "```",
                "",
                f"- Output: {command.output}.",
                f"- Needs: {needs}. Network: {command.network or 'never'}.",
            ]
            if command.guide:
                guide = paths.location(command.guide)
                lines.append(
                    f"- Guide: [{guide.name}]({link(guide, paths.cli_reference.parent)})."
                )
            rows = []
            for action in sub._actions:
                if action.help == argparse.SUPPRESS or isinstance(
                    action, (argparse._HelpAction, argparse._SubParsersAction)
                ):
                    continue
                flags = ", ".join(action.option_strings) or (
                    action.metavar or action.dest
                )
                if action.option_strings and action.nargs != 0:
                    flags += f" {action.metavar or action.dest.upper()}"
                default = (
                    ""
                    if action.default in (None, False, argparse.SUPPRESS)
                    else str(action.default)
                )
                help_text = action.help or ""
                if default:
                    help_text = help_text.replace("%(default)s", default)
                rows.append(
                    f"| {_code(str(flags))} | {cell(help_text)} | {cell(default)} |"
                )
            if rows:
                lines += ["", "| Argument | What | Default |", "|---|---|---|", *rows]
            if command.json:
                lines += ["", "`--json` keys beside the keys of every document:", ""]
                lines += [f"- `{key}`: {text}" for key, text in command.json.items()]
            if command.exits:
                lines += [""] + [
                    f"- Exit {status}: {text}."
                    for status, text in command.exits.items()
                ]
            examples = [cli.named(line, cli.PROG) for line in command.examples]
            lines += ["", "Examples:", "", "```sh", *examples, "```"]
    return "\n".join(lines) + "\n"


#: What each class of the allow-list changes on the camera.
CAM_EFFECTS = {
    "READ": "none",
    "SHELL": "RAM only: a shell or debug state",
    "SETTING": "the setting's value; a setting can lead to a card file (lab: Debug Log 1, then MENU, wrote "
    "EPM2LOG.BIN)",
    "KEY": "what the hand key does: the menus may change settings or write a card file (lab)",
    "CARD": "one card file",
}
#: The fields that every entry of the allow-list's ``lines`` has, beside ``line``.
CAM_FIELDS = (
    "class",
    "what",
    "evidence",
    "args",
    "why",
    "use",
    "output",
    "returns",
    "example",
    "example_source",
)
#: The classes of the `sdk api` commands, in the order of the summary's columns.
SDK_CLASSES = ("QUERY", "ACTION-SAFE", "ACTION-DESTRUCTIVE", "NEEDS-HARDWARE", "DEAD")


def _tsv(path: Path) -> list[dict[str, str]]:
    """Return the rows of a tab-separated file with a header line, as dictionaries."""
    rows = list(
        csv.reader(read_text(path).splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE)
    )
    return [dict(zip(rows[0], row)) for row in rows[1:]]


def _cam_entries(paths: RepoPaths) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Return the allow-list and its line entries.

    Raises:
        BuildError: if an entry lacks a field of ``CAM_FIELDS`` or has a class not in ``CAM_EFFECTS``.
    """
    data = read_json(paths.cam_allow, BuildError)
    entries: list[dict[str, Any]] = data["lines"]
    for entry in entries:
        missing = [key for key in CAM_FIELDS if key not in entry]
        if missing or entry["class"] not in CAM_EFFECTS:
            raise BuildError(
                f"{paths.relative(paths.cam_allow)}: {entry.get('line')!r} lacks {missing} or has an unknown class"
            )
    return data, entries


def _example(line: str, entry: dict[str, Any]) -> list[str]:
    """Return the Markdown of one example: its source, then its text as a code block."""
    if entry["example_source"] == "unknown":
        return []
    return [
        "",
        f"`{line}`, {entry['example_source']}:",
        "",
        "```text",
        entry["example"],
        "```",
    ]


def cam_reference_block(paths: RepoPaths, folder: Path) -> str:
    """Return the reference of every line that ``epm2mod camera`` may send, grouped by family, with the SDK queries."""
    data, entries = _cam_entries(paths)
    kept = {
        row["tool_line"]: row["persists_power_off"] for row in _tsv(paths.cam_families)
    }
    families: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        families.setdefault(entry["line"].split()[0], []).append(entry)
    head = (
        "| Line | Class | Arguments | Why it exists | When to use it | What it prints | Side effects | Evidence |\n"
        "|---|---|---|---|---|---|---|---|"
    )
    out: list[str] = []
    for family, group in families.items():
        out += ["", f"### {family}", "", head]
        for entry in group:
            args = "; ".join(
                f"`{a['name']}` ({a['type']}): {a['range']}" for a in entry["args"]
            )
            effect = CAM_EFFECTS[entry["class"]]
            persists = kept.get(entry["line"], "no")
            if persists != "no" and not persists.startswith("see "):
                effect += f"; after power-off: {persists}"
            cells = [
                entry["class"],
                args or "none",
                entry["why"],
                entry["use"],
                entry["output"],
                effect,
                entry["evidence"],
            ]
            out.append(
                f"| {_code(entry['line'])} | "
                + " | ".join(cell(c) for c in cells)
                + " |"
            )
        for entry in group:
            out += _example(entry["line"], entry)
    out += _sdk_queries(paths, data, folder)
    return "\n".join(out).lstrip("\n") + "\n"


def cam_api_block(paths: RepoPaths, folder: Path) -> str:
    """Return each line that ``epm2mod camera`` may send as a call: its ``camprim`` function, its arguments with types,
    and its answer field by field."""
    from .camprim import COMMANDS

    _, entries = _cam_entries(paths)
    out: list[str] = []
    family = ""
    for entry in entries:
        if entry["line"].split()[0] != family:
            family = entry["line"].split()[0]
            out += [
                "",
                f"### {family}",
                "",
                "| Command | Python | Class | Arguments | Returns | What it does |",
                "|---|---|---|---|---|---|",
            ]
        args = "; ".join(
            f"{_code(a['name'])}: {cell(a['type'])}, {cell(a['range'])}"
            for a in entry["args"]
        )
        returns = "; ".join(
            f"{_code(r['field'])} ({cell(r['type'])}): {cell(r['meaning'])}"
            for r in entry["returns"]
        )
        cells = [
            _code(f"camprim.{COMMANDS[entry['line']].__name__}"),
            entry["class"],
            args or "none",
            returns or "nothing (an empty answer)",
            cell(entry["why"]),
        ]
        out.append(f"| {_code(entry['line'])} | " + " | ".join(cells) + " |")
    return "\n".join(out).lstrip("\n") + "\n"


#: The sections of a layer function's docstring, in their order (Google style).
SECTIONS = ("Args", "Returns", "Raises", "Example", "Camera")


def _sections(doc: str) -> tuple[str, dict[str, str]]:
    """Split the docstring ``doc`` (``inspect.getdoc``) into its prose and its ``SECTIONS``, each as the text
    under its heading with the heading's indent taken away."""
    prose: list[str] = []
    parts: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in doc.splitlines():
        heading = line.rstrip()[:-1] if line.rstrip().endswith(":") else ""
        if heading in SECTIONS and not line.startswith(" "):
            current = parts.setdefault(heading, [])
        elif current is None:
            prose.append(line)
        else:
            current.append(line[4:] if line.startswith("    ") else line)
    return "\n".join(prose).strip(), {
        k: "\n".join(v).strip("\n") for k, v in parts.items()
    }


def _entries(text: str) -> list[tuple[str, str]]:
    """Return the (name, meaning) entries of an Args or Raises section; continuation lines are indented more."""
    entries: list[tuple[str, str]] = []
    for line in text.splitlines():
        name, colon, meaning = line.strip().partition(": ")
        if not line.startswith(" ") and colon:
            entries.append((name, meaning))
        elif entries and line.strip():
            entries[-1] = (entries[-1][0], entries[-1][1] + " " + line.strip())
    return entries


def _raises(doc: str) -> list[tuple[str, str]]:
    """Return the (error, meaning) entries of the ``Raises:`` section of the docstring ``doc``."""
    return _entries(_sections(doc)[1].get("Raises", ""))


def cam_layers_block(paths: RepoPaths, folder: Path) -> str:
    """Return every public function of camera API layers 1 and 2: its signature with types, what it returns, and
    each error it raises with what the error means, all from the docstrings; then the recipes' state errors.
    """
    import inspect

    from . import camprim, camrecipes

    out: list[str] = []
    for module, title in (
        (camprim, "Layer 1, `camprim`"),
        (camrecipes, "Layer 2, `camrecipes`"),
    ):
        out += ["", f"### {title}"]
        for name, function in vars(module).items():
            if (
                name.startswith("_")
                or not inspect.isfunction(function)
                or function.__module__ != module.__name__
            ):
                continue
            signature = inspect.signature(function)
            prose, sections = _sections(
                (inspect.getdoc(function) or "").replace("``", "`")
            )
            # the annotations are strings (``from __future__ import annotations``): show them without quotes
            parameters = ", ".join(
                {"VAR_POSITIONAL": "*", "VAR_KEYWORD": "**"}.get(
                    parameter.kind.name, ""
                )
                + f"{parameter.name}: {parameter.annotation}"
                + (
                    ""
                    if parameter.default is parameter.empty
                    else f" = {parameter.default!r}"
                )
                for parameter in signature.parameters.values()
            )
            out += [
                "",
                f"#### `{name}`",
                "",
                "```python",
                f"{module.__name__.split('.')[-1]}.{name}({parameters}) -> {signature.return_annotation}",
                "```",
                "",
                " ".join(prose.split("\n\n", 1)[0].split()),
            ]
            for para in prose.split("\n\n")[1:]:
                out += ["", " ".join(para.split())]
            for title_, key in (
                ("Arguments", "Args"),
                ("Returns", "Returns"),
                ("Errors", "Raises"),
            ):
                if key == "Returns":
                    if key in sections:
                        out += ["", "Returns: " + " ".join(sections[key].split())]
                    continue
                entries = _entries(sections.get(key, ""))
                if entries:
                    out += ["", f"{title_}:", ""]
                    out += [
                        f"- `{entry}`: {' '.join(text.split())}"
                        for entry, text in entries
                    ]
            out += ["", "Example:", "", "```python", sections.get("Example", ""), "```"]
            out += ["", "Camera: " + " ".join(sections.get("Camera", "").split())]
    out += [
        "",
        "### The recipes' state errors",
        "",
        "Each is a `camrecipes.CameraStateError` (a `camlink.StartError`). Its `read` holds the words that the recipe "
        "read by peek, and its `todo` says what to do.",
        "",
        "| Error | When |",
        "|---|---|",
    ]
    for name, error in vars(camrecipes).items():
        if inspect.isclass(error) and issubclass(error, camrecipes.CameraStateError):
            summary = (
                (inspect.getdoc(error) or "").replace("``", "`").split("\n\n", 1)[0]
            )
            out.append(f"| {_code(name)} | {cell(summary)} |")
    return "\n".join(out).lstrip("\n") + "\n"


def _sdk_queries(paths: RepoPaths, data: dict[str, Any], folder: Path) -> list[str]:
    """Return the table of the ``sdk api`` queries that may be sent, and their camera examples."""
    rows = {row["name"]: row for row in _tsv(paths.cam_sdk_api)}
    examples: dict[str, dict[str, str]] = data.get("sdk_examples", {})
    source = link(paths.cam_sdk_api, folder)
    out = [
        "",
        "#### The `sdk api` queries",
        "",
        f"Method, usage text, lab run and lab answer come from [{paths.cam_sdk_api.name}]({source}). "
        "The lab answer is cut at 160 characters, and ` / ` separates its lines.",
        "",
        "| Query | Method | Arguments | Sent with | When to use it | Lab run | Lab answer |",
        "|---|---|---|---|---|---|---|",
    ]
    lab_args: dict[str, list[str]] = data.get("sdk_query_args", {})
    for name in data["sdk_queries"]:
        row = rows[name]
        usage = re.sub(rf"^usage: sdk api {name}\s*", "", row["usage"]) or "none"
        answer = (
            row["result"] if len(row["result"]) <= 160 else row["result"][:159] + "…"
        )
        use = examples.get(name, {}).get("use", "unknown")
        sent = ", ".join(["no argument"] + [f"`{a}`" for a in lab_args.get(name, [])])
        cells = [row["method"], usage, sent, use, row["ran"].replace("`", ""), answer]
        out.append(f"| `{name}` | " + " | ".join(cell(c) for c in cells) + " |")
    for name, entry in examples.items():
        out += _example(f"sdk api {name}", entry)
    return out


def cam_never_block(paths: RepoPaths, folder: Path) -> str:
    """Return the table of the lines that ``epm2mod camera`` never sends, and why each is dangerous."""
    from .camshell import NEVER

    rows = [f"| {_code(rule)} | {cell(why)} |" for rule, why in NEVER.items()]
    return (
        "| Refused lines (regular expression) | Why |\n|---|---|\n"
        + "\n".join(rows)
        + "\n"
    )


def cam_others_block(paths: RepoPaths, folder: Path) -> str:
    """Return the table of every shell sub-command that ``epm2mod camera`` does not send, with its class and effect."""
    _, entries = _cam_entries(paths)
    allowed = {entry["line"] for entry in entries}
    rows = [row for row in _tsv(paths.cam_families) if row["tool_line"] not in allowed]
    counts = Counter(row["class"] for row in rows)
    summary = ", ".join(f"{name} {count}" for name, count in sorted(counts.items()))
    lines = [
        f"{len(rows)} rows by class: {summary}.",
        "",
        "| Family | Sub-command | Arguments | Class | Effect | Evidence |",
        "|---|---|---|---|---|---|",
    ]
    for row in rows:
        cells = [row["arguments"], row["class"], row["effect"], row["evidence"]]
        lines.append(
            f"| `{row['family']}` | {cell(row['sub_command'])} | "
            + " | ".join(cell(c) for c in cells)
            + " |"
        )
    return "\n".join(lines) + "\n"


def cam_sdk_groups_block(paths: RepoPaths, folder: Path) -> str:
    """Return the ``sdk api`` commands counted by group and class, with the API class each group calls."""
    data, _ = _cam_entries(paths)
    allowed = set(data["sdk_queries"])
    groups: dict[str, list[dict[str, str]]] = {}
    for row in _tsv(paths.cam_sdk_api):
        groups.setdefault(row["name"][0], []).append(row)
    head = " | ".join(SDK_CLASSES)
    lines = [
        f"| Group | API class | Commands | {head} | Allowed |",
        "|---|---|---|" + "---|" * len(SDK_CLASSES) + "---|",
    ]
    for letter, rows in groups.items():
        # the class is the most frequent "Class::" prefix that the group's answers and usage texts print
        names = Counter(
            m[1]
            for row in rows
            for m in re.finditer(r"(\w+)::", row["result"] + " " + row["usage"])
        )
        api = names.most_common(1)[0][0] if names else "not printed"
        counts = Counter(row["class"] for row in rows)
        cells = [str(counts[name]) for name in SDK_CLASSES]
        allowed_here = sum(row["name"] in allowed for row in rows)
        lines.append(
            f"| `{letter}` | {cell(api)} | {len(rows)} | "
            + " | ".join(cells)
            + f" | {allowed_here} |"
        )
    return "\n".join(lines) + "\n"


#: Text that separates the documents when they are checked as one.
_JOIN = "\n\x00next document\x00\n"

#: The generated blocks, by marker name: each is made from the project and the folder of its document.
BLOCKS: dict[str, Callable[[RepoPaths, Path], str]] = {
    "pinned-build": pinned_block,
    "builds": builds_block,
    "films": films_block,
    "cam-reference": cam_reference_block,
    "cam-api": cam_api_block,
    "cam-layers": cam_layers_block,
    "cam-never": cam_never_block,
    "cam-others": cam_others_block,
    "cam-sdk-groups": cam_sdk_groups_block,
}


def _fresh(text: str, paths: RepoPaths, folder: Path, seen: list[str]) -> str:
    """Return one document's text with its generated blocks made fresh; add the names of its blocks to ``seen``.

    Raises:
        BuildError: if a marker names a block that does not exist.
    """

    def replace(match: re.Match[str]) -> str:
        """Return the block of one marker pair, made fresh."""
        name = match.group("name")
        if name not in BLOCKS:
            raise BuildError(f"documents: unknown generated block '{name}'")
        seen.append(name)
        return match.group(1) + BLOCKS[name](paths, folder) + match.group(4)

    return _BLOCK.sub(replace, text)


def _check_blocks(text: str, seen: list[str]) -> None:
    """Refuse documents (``text``, joined) in which a block is not there once, or a marker has no partner.

    Raises:
        BuildError: if a block has no markers or more than one pair, or a marker has no partner.
    """
    for name in BLOCKS:
        if seen.count(name) != 1:
            raise BuildError(
                f"documents: the generated block '{name}' must be there once, "
                f"found {seen.count(name)} times"
            )
    if len(_MARKER.findall(text)) != 2 * len(seen):
        raise BuildError("documents: a GENERATED marker has no partner")


def update(text: str, paths: RepoPaths, folder: Path | None = None) -> str:
    """Return document text with every generated block made fresh, for a document in ``folder`` (default: the root).

    Raises:
        BuildError: if a marker names a block that does not exist, a block has
            no markers or more than one pair, or a marker has no partner.
    """
    seen: list[str] = []
    result = _fresh(text, paths, paths.root if folder is None else folder, seen)
    _check_blocks(text, seen)
    return result


def _files(paths: RepoPaths) -> list[Path]:
    """Return the documents that hold generated blocks and are present."""
    return [path for path in paths.documents if path.exists()]


def _updated(paths: RepoPaths) -> list[tuple[Path, str, str]]:
    """Return each document with generated blocks: its path, its text and its text made fresh.

    Raises:
        BuildError: as ``generated_text`` and ``update``.
    """
    files = _files(paths)
    before = generated_text(paths).split(_JOIN)
    seen: list[str] = []
    after = [_fresh(old, paths, path.parent, seen) for path, old in zip(files, before)]
    _check_blocks(_JOIN.join(before), seen)
    return list(zip(files, before, after))


def generated_text(paths: RepoPaths) -> str:
    """Return the text of all documents with generated blocks, joined.

    Raises:
        BuildError: if none of the documents is there.
    """
    files = _files(paths)
    if not files:
        raise BuildError("none of the documents with generated parts was found")
    return _JOIN.join(read_text(path) for path in files)


def stale(paths: RepoPaths) -> list[Path]:
    """Return the documents whose generated parts are out of date."""
    found = [path for path, old, new in _updated(paths) if old != new]
    path = paths.cli_reference
    if not path.is_file() or read_text(path) != cli_reference(paths):
        found.append(path)
    return found


def is_current(paths: RepoPaths) -> bool:
    """Return True if the generated parts of all documents are up to date."""
    return not stale(paths)


def rewrite(paths: RepoPaths) -> list[Path]:
    """Bring the documents up to date. Return the files that changed."""
    changed = []
    for path, old, new in _updated(paths):
        if old != new:
            write_text(path, new)
            changed.append(path)
    path = paths.cli_reference
    text = cli_reference(paths)
    if not path.is_file() or read_text(path) != text:
        write_text(path, text)
        changed.append(path)
    return changed


#: The site's id (in the site's feature list) of each feature guide (by its
#: file name, without the suffix); None for a guide that is deliberately not on the site.
SITE_IDS: dict[str, str | None] = {
    "film-looks": "film-simulations",
    "interval-shooting": "interval-shooting",
    "level-gauge": "level-gauge",
    "focus-peaking": "focus-peaking",
    "lowest-shutter-speed": "lowest-shutter-speed",
    "spot-metering": "spot-metering",
    "light-box": "light-box",
    "art-bkt": "art-bkt",
    "snap-focus": "snap-focus",
    "mysets": "mysets",
    "disable-ibis": "disable-ibis",
    "command-line": None,
}


def feature_problems(paths: RepoPaths) -> list[str]:
    """Return what is missing between the feature guides, the README and the site.

    Every guide in the guide folder must be linked from the README and be named
    in ``SITE_IDS``; every site id there must be in the site's feature list.
    """
    guides = sorted(paths.guides.glob("*.md"))
    readme_text = read_text(paths.readme)
    readme_name = paths.relative(paths.readme)
    site_path = paths.site_features
    site_name = paths.relative(site_path)
    site_ids = (
        set(re.findall(r"\bid: '([^']+)'", read_text(site_path)))
        if site_path.exists()
        else set()
    )
    problems = []
    for path in guides:
        guide, name = path.stem, paths.relative(path)
        if f"({link(path, paths.readme.parent)})" not in readme_text:
            problems.append(f"{readme_name} does not link {name}")
        if guide not in SITE_IDS:
            problems.append(
                f"{name} is not in readme.SITE_IDS: add its site id, or None"
            )
        elif SITE_IDS[guide] is not None and SITE_IDS[guide] not in site_ids:
            problems.append(f"{site_name} has no feature '{SITE_IDS[guide]}'")
    return problems
