#!/usr/bin/env python3
"""Find three kinds of roundabout sentence in prose: commit and pull request text, comments and documents.

    problems(text)   returns a list of messages; an empty list passes
    python3 .githooks/plain_style.py FILE ...   print the messages for each file (exit status 1 when there are any)

The kinds, each with the fixed phrases of RULES:

- circumlocution: several words where one says it ("in order to" for "to").
- personification: a thing with a mind ("the section has something to say", "the script knows the path").
- hedge: a verb that does not commit ("could potentially fail", "seems to work").
- possessive: a stack of possessives ("each picture's own film simulation name").
- compound: a hyphenated word that plain_style_compounds.txt does not list ("one-press Mysets"). A new compound is
  often a coined name for something that has a plain description ("switch with one button press"). When the word is
  standard, add it to that file.

colon_problems(text) asks, for a pull request title or body, whether each colon inside a sentence is the best way
to write it.

sentence_problems(text) returns, for prose or Markdown, each sentence with more than one point or more than
SOFT_WORDS words, as (line, hard, message). A comma after an opening condition or goal ("When X, do Y.") is not a
point, and the commas of a series of short items ("select A, open B, and select C") only warn. A hard one fails the
check: more than one point, alone or in a sentence over HARD_WORDS words. A long sentence with one point only warns,
and so does a sentence with one comma: the part after it is often a fact the reader does not need. The owner's
release notes in release/examples/ are the test of what must pass.

Each rule has an example of the fault and of the plain form. The rules find fixed phrases only: a roundabout
sentence in other words passes. When one gets through, add its phrase and an example here.
shortcut: no grammar, so a person as the subject of a hedge or a quoted phrase is also reported; add a parser when
the false reports cost more than the misses.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

#: People have minds: "the owner decides" is not personification.
PEOPLE = "owner|user|reader|developer|photographer|person|reviewer|agent|maintainer|author|people|you|we|they|who"
MIND = "knows|wants|thinks|believes|understands|cares|decides|hopes|has something to say"

#: (kind, pattern, what to write, the fault, the plain form)
RULES: list[tuple[str, str, str, str, str]] = [
    ("circumlocution", r"\bin order to\b", "'to'", "Run it in order to check.", "Run it to check."),
    ("circumlocution", r"\bdue to the fact that\b", "'because'", "It fails due to the fact that X.", "It fails because X."),
    ("circumlocution", r"\bin the event that\b", "'if'", "In the event that it fails, stop.", "If it fails, stop."),
    ("circumlocution", r"\bat this point in time\b", "'now'", "At this point in time it works.", "It works now."),
    ("circumlocution", r"\b(is|are) able to\b|\bha(s|ve) the ability to\b", "'can'", "The tool is able to read it.", "The tool can read it."),
    ("circumlocution", r"\bfor the purpose of\b", "'to' or 'for'", "A row for the purpose of testing.", "A row for testing."),
    ("circumlocution", r"\bwith (regard|respect) to\b|\bin terms of\b", "'about' or 'for'", "Fast in terms of start-up.", "Fast at start-up."),
    ("circumlocution", r"\b(make|makes|made|making) use of\b", "'use'", "It makes use of the table.", "It uses the table."),
    ("circumlocution", r"\bit (is|should be) (important|worth) (to note|noting|to mention|mentioning)\b|\bnote that\b", "the fact alone", "Note that the row is off.", "The row is off."),
    ("circumlocution", r"\b(each|only|and) only when (it|they) (has|have)\b|\bwhen there is something to\b", "'optional'", "Three sections may follow, each only when it has something to say.", "There are three optional sections below."),
    ("circumlocution", r"\ba (large |small |great )?number of\b", "the number, or 'several' or 'many'", "A number of files changed.", "Four files changed."),
    ("circumlocution", r"\bprior to\b|\bsubsequent to\b", "'before' or 'after'", "Prior to the flash, unplug.", "Before the flash, unplug."),
    ("personification", rf"\b(it|(the|this|that|each|a|an) (?!(?:{PEOPLE})\b)[a-z]+) ({MIND})\b", "what the thing does, or name the person", "The script knows the path.", "The script has the path."),
    ("hedge", r"\b(could|may|might|can) (potentially|possibly|perhaps)\b|\b(potentially|possibly) (could|may|might)\b", "what happens and when", "It could potentially fail.", "It fails when the card is full."),
    ("hedge", r"\bmay or may not\b", "which one, or 'unknown'", "It may or may not start.", "Whether it starts is unknown."),
    ("hedge", r"\b(seems?|appears?) to\b", "the fact, or 'inferred' with the reason", "It seems to work.", "It works in the emulator."),
    ("hedge", r"\bsomewhat\b|\bmore or less\b|\barguably\b", "the plain word", "It is somewhat slow.", "It takes 6 s."),
    ("hedge", r"\bshould (probably|perhaps|maybe)\b|\bit is possible that\b", "the decision or the condition", "We should probably check.", "Check it."),
    ("possessive", r"\b[a-z]+['’]s own\b", "'its' or 'the Y of X', or say the result", "Record each picture's own film simulation name.", "Record the right film simulation name in each picture."),
    ("possessive", r"\b[a-z]+['’]s [a-z]+['’]s\b", "'the Z of the Y of X', or two sentences", "Read the build's script's stamp.", "Read the stamp of the script."),
    ("hedge", r"\bmay follow\b|\bmay be found\b", "'there are' or 'is in'", "Three sections may follow.", "There are three sections below."),
]
COMPILED = [(kind, re.compile(pattern, re.I), fix, bad, good) for kind, pattern, fix, bad, good in RULES]
COMPOUND = re.compile(r"(?<![\w/.@#-])[A-Za-z]+(?:-[A-Za-z]+)+(?![\w/.-])")
KNOWN_COMPOUNDS = set(Path(__file__).with_name("plain_style_compounds.txt").read_text(encoding="utf-8").split())
#: Code spans, quoted text and links are not prose.
NOT_PROSE = re.compile(r"```.*?```|`[^`\n]*`|\"[^\"\n]*\"|“[^”\n]*”|(?<![A-Za-z])'[^'\n]{3,}'(?![A-Za-z])|\([^)\n]*://[^)\n]*\)", re.S)


def markdown_prose(text: str) -> str:
    """Return Markdown with everything that is not prose blanked; line numbers stay the same.

    Blanked: generated blocks, fenced code, HTML comments, pictures, link targets (the link text stays), inline code,
    words in bold (button and menu names as the camera shows them), table rows and headings.
    """

    def blank(match: re.Match[str]) -> str:
        return re.sub(r"[^\n]", " ", match.group(0))

    text = re.sub(r"<!-- BEGIN GENERATED: ([a-z-]+) -->.*?<!-- END GENERATED: \1 -->", blank, text, flags=re.S)
    text = re.sub(r"```.*?```", blank, text, flags=re.S)
    text = re.sub(r"<!--.*?-->", blank, text, flags=re.S)
    text = re.sub(r"<img[^>]*>|!\[[^\]]*\]\([^)]*\)", blank, text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1) + " " * (len(m.group(0)) - len(m.group(1))), text)
    text = re.sub(r"`[^`\n]*`", blank, text)
    text = re.sub(r"\*\*[^*\n]*\*\*", blank, text)
    lines = [" " * len(line) if line.lstrip().startswith(("|", "#")) else line for line in text.split("\n")]
    return "\n".join(lines)


#: The house rule: a sentence under SOFT_WORDS words, never over HARD_WORDS, and with one comma at most.
SOFT_WORDS, HARD_WORDS, MAX_COMMAS = 25, 35, 1
#: A sentence that opens with its condition or goal ("When the LUT is empty, show the hint.") keeps its one comma
#: without a warning: that is the order the style guide asks for.
LEAD_CLAUSE = re.compile(r"(When|If|To|After|Before|While|Once|Unless|Because|Although|Since|For|On|In|With|Without)\b")
#: A list item, a quote or a table row starts a new block: a sentence never runs across it.
NEW_BLOCK = re.compile(r"\s*(([-*+>]|\d+\.)\s|\|)")


def _blocks(prose: str) -> list[tuple[int, str]]:
    """Return (first line number, paragraph) for each paragraph and each list item of `prose`."""
    found: list[tuple[int, str]] = []
    start, buf = 0, list[str]()
    for number, line in enumerate(prose.split("\n"), 1):
        if (not line.strip() or NEW_BLOCK.match(line)) and buf:
            found.append((start, "\n".join(buf)))
            buf = []
        if line.strip():
            start = start if buf else number
            buf.append(line)
    if buf:
        found.append((start, "\n".join(buf)))
    return found


#: An item that opens with its own subject and has a verb after it ("the camera runs it") is a clause.
VERB = r"(?:is|are|was|were|has|have|had|does|do|did|can|could|will|would|must|\w+s|\w+ed)\b"
CLAUSE = re.compile(
    rf"\s*(?:(?:the|a|an|this|that|these|those)\s+\w+(?:\s+\w+)?\s+{VERB}|(?:it|we|you|they|he|she|i|there)\s+{VERB})",
    re.I,
)
#: The items of a series are short; a longer piece between commas is a clause, not an item.
SERIES_ITEM_WORDS = 8


def is_series(sentence: str) -> bool:
    """Return whether the commas of `sentence` separate a series ("select A, open B, and select C").

    shortcut: no grammar, so a short clause between commas ("We read it, which took a day, and sent it.") also counts
    as an item; add a parser when such a sentence gets through often.
    """
    pieces = re.split(r",(?!\d)", sentence)
    # the series ends at its "and"/"or" item; one main clause may follow it ("For A, B, and C, see X.")
    end = next((i for i in range(2, len(pieces)) if re.match(r"\s+(and|or)\s", pieces[i])), len(pieces) - 1)
    if end < len(pieces) - 2:
        return False
    if len(pieces) < 3 or not re.search(r"\b(and|or)\b", pieces[end]):
        return False
    last = re.sub(r"^\s+(and|or)\s", " ", pieces[end])  # "A, B, and C" or "A, B and C"
    if len(re.findall(r"\w+", last)) > 2 * SERIES_ITEM_WORDS:
        return False
    lead = 1 if LEAD_CLAUSE.match(sentence.lstrip("-*0123456789. ")) and end == len(pieces) - 1 else 0
    items = pieces[lead + 1 : end]
    short = all(len(re.findall(r"\w+", item)) <= SERIES_ITEM_WORDS for item in items)
    return short and not any(CLAUSE.match(item) for item in items + [last])


def sentence_problems(text: str) -> list[tuple[int, bool, str]]:
    """Return (line, hard, message) for each sentence of `text` with too many commas or words.

    `text` is Markdown or plain prose; code, links, bold names, tables, headings and quoted text do not count.
    """
    prose = NOT_PROSE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), markdown_prose(text))
    found = []
    for start, para in _blocks(prose):
        offset = 0
        for sentence in re.split(r"(?<=[.!?])\s+", para):
            at = para.find(sentence, offset)
            offset = at + len(sentence)
            line = start + para.count("\n", 0, at)
            short = " ".join(sentence.split())[:50]
            commas = len(re.findall(r",(?!\d)", sentence))  # a comma inside a number (1,000) does not count
            words = len(re.findall(r"\w+", sentence))
            lead = bool(LEAD_CLAUSE.match(sentence.lstrip("-*0123456789. ")))
            points = commas - (1 if lead and commas else 0)  # the comma after an opening condition is not a point
            series = points > 1 and is_series(sentence)
            if points > MAX_COMMAS and not series:
                found.append((line, True, f"line {line}: commas: {commas} commas in '{short}...': one point per "
                              "sentence; split it, cut the clause that restates, or make a list a bulleted list"))
            elif series:
                found.append((line, False, f"line {line}: list: '{short}...': a list of short items passes; if "
                              "the items are clauses, split the sentence, and write a long list as a bulleted list"))
            elif points == 1 and not lead:
                found.append((line, False, f"line {line}: comma: '{short}...': does the part after the comma add "
                              "something the reader needs? If not, cut it; if it is a second point, make it a sentence"))
            if words > HARD_WORDS and points > MAX_COMMAS and not series:
                found.append((line, True, f"line {line}: long: {words} words in '{short}...': split it "
                              f"(under {SOFT_WORDS}, never over {HARD_WORDS} with more than one point)"))
            elif words > SOFT_WORDS:
                found.append((line, False, f"line {line}: long: {words} words in '{short}...': split it "
                              f"(under {SOFT_WORDS})"))
    return found


def problems(text: str) -> list[str]:
    """Return one message for each roundabout phrase of `text`, with what to write and an example."""
    prose = NOT_PROSE.sub(lambda match: re.sub(r"[^\n]", " ", match.group(0)), text)
    found = []
    for kind, pattern, fix, bad, good in COMPILED:
        for match in pattern.finditer(prose):
            line = prose.count("\n", 0, match.start()) + 1
            phrase = " ".join(match.group(0).split())
            found.append(f"line {line}: {kind}: '{phrase}': write {fix} (not \"{bad}\" but \"{good}\")")
    for match in COMPOUND.finditer(prose):
        word = match.group(0)
        if word.lower() not in KNOWN_COMPOUNDS and not any(part[:1].isupper() for part in word.split("-")[1:]):
            line = prose.count("\n", 0, match.start()) + 1
            found.append(
                f"line {line}: compound: '{word}' is not a listed compound: describe it in plain words "
                '(not "one-press Mysets" but "switch to a Myset with one button press"), or add a standard word to '
                "plain_style_compounds.txt"
            )
    return sorted(found, key=lambda message: int(message.split()[1].rstrip(":")))


#: A colon in a sentence. Not: a time or a ratio (12:30), and a line that ends with a colon before a list.
COLON = re.compile(r"(?<!\d):(?!\d)(?!\s*$)(?!//)", re.M)
COLON_EXAMPLE = '(not "Do not merge yet: the screen is unclear." but "Do not merge yet, because the screen is unclear.")'


def colon_problems(text: str) -> list[str]:
    """Return one question for each colon inside a sentence of a pull request title or body.

    The type and scope of a title ("feat(web): ") are not checked. shortcut: a colon at the end of a line passes
    also when no list follows it, tighten when one gets through.
    """
    prose = NOT_PROSE.sub(lambda match: re.sub(r"[^\n]", " ", match.group(0)), text)
    found = []
    for match in COLON.finditer(prose):
        start = prose.rfind("\n", 0, match.start()) + 1
        if re.fullmatch(r"[a-z]+(\([^)]*\))?!?", prose[start : match.start()]):
            continue
        line = prose.count("\n", 0, match.start()) + 1
        before = " ".join(prose[start : match.start()].split())[-40:]
        found.append(
            f"line {line}: colon: after '{before}': is a colon the best way to write this? "
            f"Try two sentences, or 'because' or 'so' {COLON_EXAMPLE}"
        )
    return found


def main(argv: list[str]) -> int:
    """Print the messages for each file; return 1 when there are any."""
    count = 0
    for name in argv:
        with open(name, encoding="utf-8") as handle:
            for message in problems(handle.read()):
                print(f"{name}: {message}")
                count += 1
    return 1 if count else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
