#!/usr/bin/env python3
"""Find the parts of a pull request's title and body that a reader who has never seen the work cannot understand.

    title_problems(title), body_problems(body)   each returns a list of messages; an empty list passes
    format_problems(body)                        the same, for the fixed form of a body (.github/pull_request_template.md)

The rules: file and folder names, command flags, many code spans, ids and checksums, section numbers of notes, and
the project words of plain_words.txt. A Markdown link with plain words as its text is the way to point at a detail:
its target is not checked. tools/check_pr_text.py and CI's PR title workflow refuse text with a problem.
"""

from __future__ import annotations

import re
from pathlib import Path

#: The body may have this many code spans: enough for the one command that the reader will type.
MAX_SPANS = 3
#: The body may name this many files or folders outside a link.
MAX_PATHS = 1

EXTENSIONS = "py|sh|md|json|yml|yaml|toml|ts|tsx|js|mjs|bin|txt|tsv|csv|log|html|css|s|c|h"
PATH = re.compile(rf"(?<![\w/.-])(?:[\w.-]+/)+[\w.-]*|\b[\w-]+\.(?:{EXTENSIONS})\b", re.I)
#: "and/or", "read/write": not a path in prose. shortcut: misses a bare two-word folder such as docs/guide outside
#: backticks, upgrade when one gets through.
WORD_PAIR = re.compile(r"[A-Za-z]+/[A-Za-z]+")
SPAN = re.compile(r"`[^`\n]+`")
FLAG = re.compile(r"(?<![\w-])--[A-Za-z][\w-]*")
HEX = re.compile(r"\b0x[0-9a-f]+\b|\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,}\b", re.I)
SECTION = re.compile(r"§\s*\d+(?:\.\d+)*|\bsections? \d+(?:\.\d+)*", re.I)
#: A project word passes when the text explains it once: "spec (a patch file)" or "spec, which is a patch file".
EXPLAINED = r"\s*(\(|, which\b)"
TITLE_HEADER = re.compile(r"^[a-z]+(\([^)]*\))?!?: ")


def project_words() -> dict[str, str]:
    """Return the project words of plain_words.txt, each with what to write instead."""
    words = {}
    for line in Path(__file__).with_name("plain_words.txt").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            word, _, instead = line.partition(":")
            words[word.strip()] = instead.strip()
    return words


def plain(text: str) -> str:
    """Return `text` without HTML comments, code fence lines and URLs, and with each link replaced by its text."""
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"(?m)^\s*```.*$", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"https?://\S+", " ", text)


def some(items: list[str]) -> str:
    """Return up to four of `items` for a message."""
    return ", ".join(items[:4]) + (", ..." if len(items) > 4 else "")


def problems(text: str, max_spans: int = MAX_SPANS, max_paths: int = MAX_PATHS) -> list[str]:
    """Return a message for each rule that `text` breaks; each message says what to write instead."""
    text = plain(text)
    spans = SPAN.findall(text)
    in_code = " ".join(spans)
    found = []
    paths = list(dict.fromkeys(match.group().rstrip(".") for match in PATH.finditer(text)))
    paths = [path for path in paths if not WORD_PAIR.fullmatch(path) or path in in_code]
    if len(paths) > max_paths:
        found.append(
            f"{len(paths)} file or folder names ({some(paths)}), limit {max_paths}: say in plain words what the "
            "file is for, and link it when the reader needs it: [the notes on the camera shell](docs/dev/x.md)"
        )
    flags = list(dict.fromkeys(FLAG.findall(text)))
    if flags:
        found.append(f"command flags ({some(flags)}): say what the option does, and link the page with the command")
    if len(spans) > max_spans:
        found.append(
            f"{len(spans)} code spans, limit {max_spans}: name things in plain words, and keep code for the one "
            "command that the reader will type"
        )
    ids = list(dict.fromkeys(match.group() for match in HEX.finditer(text)))
    if ids:
        found.append(f"ids or checksums ({some(ids)}): say which build or file it is, and link the record")
    sections = list(dict.fromkeys(match.group() for match in SECTION.finditer(text)))
    if sections:
        found.append(f"section numbers ({some(sections)}): say what that part says, and link it")
    prose = SPAN.sub(" ", text)
    for word, instead in project_words().items():
        pattern = r"(?<![\w-])" + re.sub(r"[ -]", "[ -]?", re.escape(word).replace(r"\ ", " ").replace(r"\-", "-"))
        pattern += r"(?:e?s)?(?![\w-])"
        if re.search(pattern, prose, re.I) and not re.search(pattern + EXPLAINED, prose, re.I):
            found.append(
                f"'{word}' is a project word: write what it is ({instead}), or explain it once where it "
                f"first appears: '{word} (...)'"
            )
    return found


def title_problems(title: str) -> list[str]:
    """Return the problems of a title: the type and the scope before the colon are not checked."""
    return problems(TITLE_HEADER.sub("", title), max_spans=0, max_paths=0)


def body_problems(body: str) -> list[str]:
    """Return the problems of a body."""
    return problems(body)


#: The four sentences that open a body, in this order, in its first paragraph.
OPENERS = ("This PR ", "This was an issue because ", "These changes enable ", "We were able to do this by ")
#: The only section headings of a body. Each is optional.
SECTIONS = ("Things to know", "Implementation details", "Instructions", "Demo")


def format_problems(body: str) -> list[str]:
    """Return where a body leaves the form of .github/pull_request_template.md. An empty body passes."""
    if not body.strip():
        return []
    first = " ".join(body.strip().split("\n\n")[0].split())
    found, at = [], 0
    for opener in OPENERS:
        index = first.find(opener, at)
        if index < 0 or (opener == OPENERS[0] and index):
            found.append(f"the first paragraph needs, in the template's order, a sentence that starts '{opener}...'")
        else:
            at = index + len(opener)
    for line in body.splitlines():
        if line.startswith("#") and line.lstrip("#").strip() not in SECTIONS:
            found.append(f"'{line.strip()}' is not a section of the template: use {', '.join(SECTIONS)}")
    return found


#: tools/check_pr_text.py prints this line when the text passes: the rules find words, a person finds the rest.
REMINDER = (
    "Read the text once as a stranger, or give it to a reader with no context and ask which words they did not "
    "understand."
)
