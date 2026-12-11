#!/usr/bin/env python3
"""The writing rules for commit messages, pull request text and code comments. Python standard library only.

    python .githooks/writing.py title "feat(web): add the LUT tool"   hard check of a subject or PR title
    python .githooks/writing.py commit-msg FILE                       hard check of the subject, warnings on the body
    python .githooks/writing.py comments                              warnings on the comments of the staged changes
    python .githooks/writing.py body FILE                             warnings on a commit or pull request body

Rules:

1. Subject and PR title (hard): `type(scope)!: subject`. Types: feat fix docs test refactor chore build ci perf
   style revert exp. The subject starts with a verb in the imperative, in lower case ("add", not "adds", "added",
   "adding" or "the ..."), and has no full stop at its end. A merge commit ("Merge ...") passes. "fixup!",
   "squash!" and "amend!" subjects are refused: squash them before the commit is pushed. A GitHub squash suffix
   " (#12)" is ignored. `revert: <the reverted subject>` passes.
2. Prose (warnings only): commit bodies, pull request bodies and new comments. When a sentence has a condition, the
   condition comes first and the action follows in the imperative: "When X, do Y." A sentence that states what
   something does ("The hook refuses X.") gets a warning.

The verb list is fixed (VERBS). When a real imperative verb is refused, add it to VERBS.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plain_style  # noqa: E402

TYPES = ("feat", "fix", "docs", "test", "refactor", "chore", "build", "ci", "perf", "style", "revert", "exp")
HEADER = re.compile(r"^(?P<type>[a-z]+)(?P<scope>\([a-z0-9._/-]+\))?(?P<bang>!)?: (?P<rest>.*)$")
PR_SUFFIX = re.compile(r"\s+\(#\d+\)$")

# Base forms of the verbs that start a subject or an instruction. Some of them also end in -s, -ed or -ing.
VERBS = set(
    """
    abort accept access accumulate acknowledge activate adapt add address adjust adopt advance aggregate align allow
    allocate alter amend analyse analyze annotate announce answer anchor append apply approve archive arrange ask
    assert assign attach attempt audit augment authenticate authorize automate avoid back backfill backport balance
    ban base batch begin benchmark bind blank block bound box break bring broaden buffer build bump bundle bust
    cache calculate calibrate call cancel cap capture carry cast catch centre center chain change charge chart check
    choose cite clamp clarify classify clean clear clip clone close coalesce code collapse collect colour color
    combine comment commit compare compile complete compose compress compute concatenate condense configure confirm
    connect consolidate constrain construct consume contain continue control convert copy correct count cover crash
    create credit crop cross cull cut date deactivate debounce debug decide declare decode decouple decrease dedupe
    deduplicate default defer define delay delegate delete demote denote depend deploy deprecate derive describe
    design detect determine develop diagnose diff disable disallow discard disconnect discover discuss dismiss
    dispatch display distinguish distribute dither divide do document double downgrade download draft drag draw drop
    dump duplicate echo edit eject elevate eliminate embed emit emulate enable encode end enforce enhance enlarge
    ensure enter escape estimate evaluate exclude execute exercise exit expand expect explain export expose express
    extend extract fail fake favour favor feed fetch fill filter finalise finalize find finish fit fix flag flash
    flatten flip flush fold follow force forbid fork format forward free freeze gate gather generalise generalize
    generate get give go grant graph group grow guard guide halt handle harden hardcode hash help hide highlight hoist
    hold hook host identify ignore implement import improve include increase increment indent index infer inform
    initialise initialize inline inspect install instrument integrate intercept introduce invalidate invert
    investigate invoke isolate join keep key kill label launch lay layer lead leave lend let lift limit link lint list
    load localise localize lock log look loosen lower maintain make manage map mark mask match measure merge migrate
    minify minimise minimize mirror mock modernise modernize modify monitor mount move multiply mute name narrow
    navigate negate nest normalise normalize note notify number obey offer omit open optimise optimize order organise
    organize outline output overhaul override overwrite own pack pad page paint pair park parse partition pass paste
    patch pause permit persist pick pin place plan play plot plug point poll polish populate port post postpone
    prefer prefix preload prepare prepend present preserve press prevent preview print prioritise prioritize probe
    process produce profile promote prompt propagate propose protect prove provide prune publish pull purge push put
    query queue quote raise rank re-run read rebase rebuild recalibrate receive recognise recognize recommend record
    recover redact redirect redo reduce refactor refer refine refit reflow reformat refresh refuse regenerate register
    reinstall reject relabel relax release reload relocate rely remap remember remove rename render reorder reorganise
    reorganize repair repeat rephrase replace replay report reproduce request require rerun rescale research reserve
    reset reshape resize resolve respect restore restrict restructure retain rethink retry return reuse revert review
    revise reword rewrite rework rollback roll rotate round route run sample sanitise sanitize save say scale scan
    schedule scope score scroll seal search secure see seed select send separate serialise serialize serve set settle
    shade share shift ship shorten show shrink shuffle sign silence simplify simulate size skip slow smooth snapshot
    sort space spell split spot squash stabilise stabilize stage standardise standardize start state stop store
    stream strengthen stretch strip structure stub style submit subtract suggest summarise summarize supply support
    suppress swap switch sync synchronise synchronize tag take target teach tell template terminate test tidy tighten
    time toggle trace track train transform translate trap treat trigger trim truncate try tune turn tweak type unblock
    uncomment underline undo unify uninstall unlock unpack unpin unset untangle update upgrade upload use validate vary
    vendor verify version view wait walk warn watch weight widen wire word work wrap write yield zero zip zoom
    accommodate act advise aim apologise apologize arm assume await bypass categorize categorise chop collapse compact
    concede consider correlate crop customise customize deny describe disambiguate document emphasise emphasize equip
    fade fence focus fuse gauge hand harmonise harmonize hint insert keep land learn lengthen level lighten mention
    merge model nudge observe outline pare pick place prefer prepend prune quiet rate re-enable rearrange recheck
    reconcile redraw reenable reinstate relax reopen replicate retarget retire reveal revisit sharpen shed speed
    spread stash strike substitute sum swap tabulate tailor tame tap thread throttle tolerate transfer transpose
    unhide unwrap unstage vet void widen wipe withdraw like
    """.split()
)

# Irregular past forms and their base forms, for the message.
IRREGULAR = {
    "made": "make", "built": "build", "wrote": "write", "written": "write", "ran": "run", "took": "take",
    "taken": "take", "kept": "keep", "left": "leave", "found": "find", "gave": "give", "given": "give", "got": "get",
    "brought": "bring", "chose": "choose", "chosen": "choose", "drew": "draw", "drawn": "draw", "fed": "feed",
    "held": "hold", "led": "lead", "lost": "lose", "meant": "mean", "paid": "pay", "said": "say", "sent": "send",
    "shown": "show", "sold": "sell", "spent": "spend", "stood": "stand", "taught": "teach", "thought": "think",
    "told": "tell", "began": "begin", "begun": "begin", "broke": "break", "broken": "break", "came": "come",
    "did": "do", "done": "do", "fell": "fall", "forgot": "forget", "froze": "freeze", "frozen": "freeze",
    "grew": "grow", "hid": "hide", "hidden": "hide", "knew": "know", "rose": "rise", "saw": "see", "seen": "see",
    "split": "split", "went": "go", "gone": "go", "undid": "undo", "rewrote": "rewrite", "rewritten": "rewrite",
    "rebuilt": "rebuild", "reran": "rerun", "bound": "bind", "dealt": "deal", "fit": "fit", "dug": "dig",
}

DETERMINERS = set(
    """
    a an the this that these those its it his her their our my your no every each all some any one two three new
    first second last more less most other another both such
    """.split()
)
NOT_VERBS = DETERMINERS | set(
    """
    i we you he she they there here now also why what how which who better faster wip misc various initial minor
    small big typo typos stuff tweaks fixes changes updates version notes readme docs camera film films
    """.split()
)
PRONOUNS = set("it they we he she you this that these those".split())

# Sentence openers that put the context first.
CONTEXT_LEADS = set(
    """
    when whenever if unless before after once while until since because as for in on at with without during to so
    upon where wherever by from under within outside inside given now here throughout across between beyond
    instead apart besides unlike like although though even only
    """.split()
)
# Adverbs before an imperative verb: "Then run X", "Always use Y".
ADVERBS = set("then also first next finally always never only just otherwise instead again please now still".split())
# After these verbs, treat a condition as their object ("check if X"), not as the condition of the action.
OBJECT_VERBS = set("check test see ask know decide tell say show verify find determine choose learn wonder".split())
AUXILIARIES = set(
    """
    is are was were be been being has have had does did can could will would shall should may might must
    isn't aren't wasn't weren't hasn't haven't doesn't didn't can't cannot couldn't won't wouldn't shouldn't
    """.split()
)


def base_form(word: str) -> str | None:
    """Return the verb of VERBS that `word` is an -s, -ed or -ing form of, or None."""
    word = word.lower()
    if word in IRREGULAR:
        return IRREGULAR[word]
    candidates: list[str] = []
    if word.endswith("ies"):
        candidates.append(word[:-3] + "y")
    if word.endswith("es"):
        candidates.append(word[:-2])
    if word.endswith("s") and not word.endswith("ss"):
        candidates.append(word[:-1])
    if word.endswith("ied"):
        candidates.append(word[:-3] + "y")
    if word.endswith("ed"):
        candidates += [word[:-2], word[:-1], word[:-3]]
    if word.endswith("ing"):
        candidates += [word[:-3], word[:-3] + "e", word[:-4]]
    for candidate in candidates:
        if candidate in VERBS and candidate != word:
            return candidate
    return None


def is_verb(word: str) -> bool:
    """Return True if `word` (lower case) is a base form of VERBS, also with a prefix such as "re-" or "un-"."""
    if word in VERBS or word in ("don't", "do"):
        return True
    head, _, tail = word.partition("-")
    return bool(tail) and head in ("re", "pre", "un", "de", "co", "auto", "cross", "double", "over", "under") and (
        tail in VERBS
    )


def check_title(title: str) -> list[str]:
    """Return the problems of a commit subject or a pull request title. An empty list means it passes."""
    title = PR_SUFFIX.sub("", title.strip())
    if title.startswith("Merge "):
        return []
    if re.match(r"^(fixup|squash|amend)! ", title):
        return ["a fixup!, squash! or amend! commit: squash it into its target first (git rebase --autosquash)"]
    match = HEADER.match(title)
    if not match:
        return [
            "use Conventional Commits: 'type(scope): subject', e.g. 'feat(web): add the LUT tool'; "
            "types: " + " ".join(TYPES)
        ]
    if match["type"] not in TYPES:
        return [f"unknown type '{match['type']}'; types: " + " ".join(TYPES)]
    rest = match["rest"]
    if not rest.strip():
        return ["the subject after the colon is empty"]
    if rest != rest.strip():
        return ["the subject has extra spaces at its start or end"]
    if match["type"] == "revert" and HEADER.match(rest.strip("\"'")):
        return []
    problems = []
    if rest.endswith("."):
        problems.append("no full stop at the end of the subject")
    first = re.split(r"[\s,:;]", rest, maxsplit=1)[0]
    if not rest[0].islower():
        problems.append(f"start the subject with a verb in lower case, not '{first}'")
    elif not is_verb(first):
        problems.append(verb_problem(first))
    return problems


def verb_problem(word: str) -> str:
    """Return the message for a subject whose first word `word` is not an imperative verb."""
    base = base_form(word)
    if base:
        return f"use the imperative: '{base}', not '{word}'"
    if word in NOT_VERBS:
        return f"start the subject with a verb in the imperative (e.g. 'add', 'fix', 'record'), not '{word}'"
    return (
        f"'{word}' is not in the verb list: start with a verb in the imperative; "
        "if it is one, add it to VERBS in .githooks/writing.py"
    )


# Prose


def mask(text: str) -> str:
    """Return `text` with code, quoted names, bold names, links, URLs and paths replaced by the word X."""
    text = re.sub(r"`[^`]*`", " X ", text)
    text = re.sub(r"\*\*[^*]+\*\*", " X ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", " X ", text)
    text = re.sub(r"\"[^\"]*\"|“[^”]*”|(?<![A-Za-z])'[^']*'(?![A-Za-z])", " X ", text)
    text = re.sub(r"(?<!\w)[\w.-]*/[\w./-]*|\b\w+\.(py|ts|tsx|mjs|sh|md|json|bin|BIN|yml|toml)\b", " X ", text)
    text = re.sub(r"\b(e\.g|i\.e|etc|vs|cf)\.", r"\1", text)
    return text


def sentences(paragraph: str) -> list[str]:
    """Split a masked paragraph into sentences."""
    return [s.strip() for s in re.split(r"(?<=[.!?;])\s+(?=[A-Z(X])", paragraph) if s.strip()]


def words_of(sentence: str) -> list[str]:
    """Return the words of a sentence; X stands for code or a quoted name."""
    return re.findall(r"[A-Za-z][A-Za-z'’-]*", sentence)


def sentence_problems(sentence: str) -> list[str]:
    """Return the warnings for one masked sentence of prose."""
    words = words_of(sentence)
    if len(words) < 3:
        return []
    lower = [w.lower() for w in words]
    index = 0
    while index < len(lower) - 1 and lower[index] in ADVERBS and lower[index] not in CONTEXT_LEADS:
        index += 1
    first = lower[index]
    if first in CONTEXT_LEADS:
        parts = sentence.split(",")[1:]
        if not parts:
            return []
        for part in parts:
            rest = [w.lower() for w in words_of(part)]
            while rest and rest[0] in ADVERBS | {"and", "or", "but"}:
                rest = rest[1:]
            if rest and is_verb(rest[0]):
                return []
        return ["after the context, give the action in the imperative ('When X, do Y.')"]
    noun_use = index + 1 < len(lower) and lower[index + 1] in AUXILIARIES  # "Test is slow": a noun
    if is_verb(first) and not noun_use:
        for position in range(index + 2, len(lower) - 2):
            if lower[position] in ("when", "whenever", "if", "unless") and lower[position - 1] not in OBJECT_VERBS:
                if lower[position - 1] in ("even", "as", "only") or words[position - 1] == "X":
                    continue
                return [f"put the condition first: '{words[position].capitalize()} ..., {words[index].lower()} ...'"]
        return []
    base = base_form(first)
    following = lower[index + 1] if index + 1 < len(lower) else ""
    if base and (following in DETERMINERS or following in PRONOUNS or words[index + 1] == "X"):
        return [f"use the imperative: '{base.capitalize()}', not '{words[index]}'"]
    finite = any(w in AUXILIARIES or (base_form(w) and not w.endswith("ing")) for w in lower[index + 1 :])
    if finite or base:
        return ["say the context first, then the action in the imperative ('When X, do Y.'), not what something does"]
    return []


def prose_blocks(body: str) -> list[tuple[int, str]]:
    """Return the paragraphs and list items of a body as (first line number, text); code, quotes, tables, headings,
    HTML comments and trailers are left out. Line numbers start at 1."""
    lines = body.split("\n")
    end = len(lines)
    while end and not lines[end - 1].strip():
        end -= 1
    start = end
    while start and re.match(r"^[A-Za-z][A-Za-z-]*: \S", lines[start - 1]):
        start -= 1
    if start < end and (start == 0 or not lines[start - 1].strip()):
        end = start
    blocks: list[tuple[int, str]] = []
    current: list[str] = []
    current_line = 0
    fenced = False
    in_comment = False

    def flush() -> None:
        if current:
            blocks.append((current_line, " ".join(current)))
            current.clear()

    for number, line in enumerate(lines[:end], 1):
        stripped = line.strip()
        if stripped.startswith("```"):
            fenced = not fenced
            flush()
            continue
        if in_comment or stripped.startswith("<!--"):
            in_comment = "-->" not in stripped
            flush()
            continue
        if (
            fenced
            or not stripped
            or line.startswith(("    ", "\t"))
            or stripped.startswith(("#", ">", "|", "![", "<"))
            or re.fullmatch(r"\S+://\S+", stripped)
        ):
            flush()
            continue
        item = re.match(r"^([-*+]|\d+[.)])\s+(\[[ xX]\]\s+)?", stripped)
        if item:
            flush()
            stripped = stripped[item.end() :]
            stripped = re.sub(r"^(`[^`]+`|\*\*[^*]+\*\*|[A-Za-z][\w ]{0,30}):\s+", "", stripped)
        if not current:
            current_line = number
        current.append(stripped)
    flush()
    return blocks


def body_problems(body: str) -> list[tuple[int, str, str]]:
    """Return the warnings for a commit or pull request body as (line number, message, sentence)."""
    found = []
    for number, text in prose_blocks(body):
        for sentence in sentences(mask(text)):
            for problem in sentence_problems(sentence):
                found.append((number, problem, sentence))
    found += [(0, problem, "") for problem in plain_style.problems(body)]
    if re.search(r"(?im)^co-authored-by:", body):
        found.append((0, "no Co-authored-by trailers in this repository", ""))
    return found


# Comments

SKIP_COMMENT = re.compile(
    r"^(!|\s*(type|noqa|pragma|fmt|mypy|pylint|shellcheck|eslint|prettier-ignore|@ts-|istanbul|c8|-\*-|"
    r"SPDX-License-Identifier|Copyright|Licensed under|All rights reserved|shortcut:|ponytail:|<reference|"
    r"jshint|global |#region|#endregion|region\b|endregion\b))",
    re.I,
)
TASK_MARKER = re.compile(r"^(TODO|FIXME|XXX|HACK|NOTE|BUG)(\([^)]*\))?:?\s*", re.I)


def find_comment(line: str, kind: str) -> str | None:
    """Return the comment text of one source line, or None. `kind` is "hash" (Python, shell) or "slash" (TS, JS)."""
    stripped = line.strip()
    if kind == "slash" and (stripped.startswith(("/*", "*/")) or re.match(r"^\*(\s|$)", stripped)):
        text = re.sub(r"^(/\*\*?|\*/?)\s?", "", stripped)
        text = re.sub(r"\*/\s*$", "", text).strip()
        return None if text.startswith("@") else text
    quote = ""
    for position, char in enumerate(line):
        if quote:
            if char == quote and line[position - 1] != "\\":
                quote = ""
            continue
        if char in "\"'`":
            quote = char
        elif kind == "hash" and char == "#" and (position == 0 or line[position - 1] in " \t"):
            return line[position + 1 :].strip()
        elif kind == "slash" and line.startswith("//", position) and (position == 0 or line[position - 1] != ":"):
            return line[position + 2 :].strip()
        elif kind == "slash" and line.startswith("/*", position):
            return re.sub(r"\*/.*$", "", line[position + 2 :].lstrip("*")).strip()
    return None


def looks_like_code(text: str) -> bool:
    """Return True for commented-out code."""
    return bool(
        re.search(r"[;{}]\s*$", text)
        or re.match(r"^(import|from|return|const|let|var|def|class|if|for|while|await|export)\b.*[=(:{]", text)
        or re.fullmatch(r"[\w.]+\(.*\)", text)
    )


def comment_problems(text: str) -> list[str]:
    """Return the warnings for the text of one comment (its markers removed)."""
    if not text or SKIP_COMMENT.match(text) or looks_like_code(text):
        return []
    if re.search(r"[^\x00-ɏ -⁯←-⇿]", text):
        return []  # shortcut: only non-Latin scripts are recognised as not English, add a language test if needed
    text = TASK_MARKER.sub("", text)
    found = []
    for sentence in sentences(mask(text)):
        words = words_of(sentence)
        if words and words[0][0].islower():
            sentence = sentence[0].upper() + sentence[1:]
        found += sentence_problems(sentence)
    return found + [problem.split(": ", 1)[1] for problem in plain_style.problems(text)]


def staged_comment_problems(diff: str) -> list[tuple[str, int, str, str]]:
    """Return the warnings for the comments that `diff` (git diff -U0) adds, as (path, line, message, comment)."""
    kinds = {".py": "hash", ".sh": "hash", ".ts": "slash", ".tsx": "slash", ".mjs": "slash", ".js": "slash"}
    blocks: list[tuple[str, int, list[str]]] = []
    path, kind, number, last = "", None, 0, -2
    for line in diff.split("\n"):
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else ""
            kind = next((k for suffix, k in kinds.items() if path.endswith(suffix)), None)
            last = -2
        elif line.startswith("@@"):
            hunk = re.search(r"\+(\d+)", line)
            number = int(hunk.group(1)) if hunk else 0
        elif line.startswith("+") and kind:
            text = find_comment(line[1:], kind)
            if text is not None:
                if blocks and last == number - 1 and blocks[-1][0] == path and line[1:].lstrip()[:1] in "#/*":
                    blocks[-1][2].append(text)
                else:
                    blocks.append((path, number, [text]))
                last = number
            number += 1
    found = []
    for path, number, texts in blocks:
        joined = " ".join(t for t in texts if t)
        for problem in comment_problems(joined):
            found.append((path, number, problem, joined))
    return found


# Command line


def message_parts(text: str) -> tuple[str, str]:
    """Return the subject and the body of a commit message file, without git's comment lines."""
    text = text.split("# ------------------------ >8 ------------------------")[0]
    lines = [line for line in text.split("\n") if not line.startswith("#")]
    while lines and not lines[0].strip():
        lines.pop(0)
    subject = lines[0] if lines else ""
    return subject, "\n".join(lines[1:]).strip("\n")


#: A PR body longer than this gets a warning: a reviewer reads the summary, and the details belong in linked notes.
PR_BODY_MAX_WORDS = 500


def length_problem(body: str) -> str | None:
    """Return a warning when a PR body is longer than PR_BODY_MAX_WORDS words, else None."""
    count = len(body.split())
    if count <= PR_BODY_MAX_WORDS:
        return None
    return (
        f"the body has {count} words, over {PR_BODY_MAX_WORDS}: say what changed and why in a few paragraphs, "
        "and link the notes for the details"
    )


def print_body(label: str, body: str) -> None:
    """Print the warnings for a body."""
    for number, problem, sentence in body_problems(body):
        where = f" line {number}" if number else ""
        print(f"{label}: warning:{where}: {problem}" + (f": {sentence[:100]}" if sentence else ""), file=sys.stderr)


def main(argv: list[str]) -> int:
    """Run the command line; return the exit status."""
    command = argv[0] if argv else ""
    if command == "title" and len(argv) == 2:
        problems = check_title(argv[1])
        for problem in problems:
            print(f"title: {problem}\n  got: {argv[1]}", file=sys.stderr)
        return 1 if problems else 0
    if command == "commit-msg" and len(argv) == 2:
        with open(argv[1], encoding="utf-8") as handle:
            subject, body = message_parts(handle.read())
        problems = check_title(subject)
        for problem in problems:
            print(f"commit-msg: {problem}\n  got: {subject}", file=sys.stderr)
        if not problems and not subject.startswith("Merge "):
            for problem in plain_style.problems(subject):
                print(f"commit-msg: warning: subject: {problem.split(': ', 1)[1]}", file=sys.stderr)
            print_body("commit-msg", body)
            for _line, hard, message in plain_style.sentence_problems(body):
                print(f"commit-msg: body: {'' if hard else 'warning: '}{message}", file=sys.stderr)
                problems += [message] if hard else []
        return 1 if problems else 0
    if command == "body" and len(argv) == 2:
        with open(argv[1], encoding="utf-8") as handle:
            print_body("body", handle.read())
        return 0
    if command == "comments" and len(argv) == 1:
        diff = subprocess.run(
            ["git", "diff", "--cached", "-U0", "--no-color", "--no-renames", "--diff-filter=AM"],
            capture_output=True, text=True, check=False,
        ).stdout
        for path, number, problem, text in staged_comment_problems(diff):
            print(f"{path}:{number}: warning: comment: {problem}: {text[:100]}", file=sys.stderr)
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
