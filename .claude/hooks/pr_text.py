"""Check a pull request's title and body before `gh pr create` or `gh pr edit` runs (a Claude Code PreToolUse hook).

    .claude/settings.json runs:  python3 .claude/hooks/pr_text.py   (stdin: the hook's JSON)

Reads the Bash command from the hook input. For `gh pr create` and `gh pr edit` it takes the title (--title, -t) and
the body (--body, -b, or --body-file, -F) and runs the rules of tools/check_pr_text.py on them. When the title or the
body has text that a reader who has never seen the work cannot understand (.githooks/plain_words.py), it refuses the
command. The other results (the form of the title, a body over 500 words) are warnings to the agent and the person.
When the hook itself fails, it prints nothing and the command runs.

    python3 .claude/hooks/pr_text.py --command 'gh pr create --title "..." --body-file body.md'   the same check by hand

For `gh release create|edit` and `gh workflow run release...` it checks nothing and points to the example release notes
in release/examples/.
"""

from __future__ import annotations

import json
import re
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".githooks"))
import plain_style  # noqa: E402
import plain_words  # noqa: E402
import writing  # noqa: E402

TITLE_FLAGS = ("--title", "-t")
BODY_FLAGS = ("--body", "-b")
BODY_FILE_FLAGS = ("--body-file", "-F")
RELEASE_COMMAND = re.compile(r"\bgh\s+(release\s+(create|edit)|workflow\s+run\s+release)\b")
RELEASE_NOTE = (
    "Release notes: read release/examples/release-notes-2026.12.11.txt first. It holds a draft and the owner's rewrite,"
    " and says what the rewrite does: compare with the stock camera, state the limit a user meets, drop detail nobody asked for."
)


def pr_text(command: str, cwd: Path) -> tuple[str | None, str | None] | None:
    """Return (title, body) of a `gh pr create|edit` command, or None when the command is not one."""
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    for start in range(len(words) - 2):
        if (
            words[start] == "gh"
            and words[start + 1] == "pr"
            and words[start + 2] in ("create", "edit")
        ):
            break
    else:
        return None
    title = body = None
    rest = words[start + 3 :]
    for index, word in enumerate(rest):
        flag, _, inline = word.partition("=")
        value = (
            inline if inline else (rest[index + 1] if index + 1 < len(rest) else None)
        )
        if value is None:
            continue
        if flag in TITLE_FLAGS:
            title = value
        elif flag in BODY_FLAGS:
            body = value
        elif flag in BODY_FILE_FLAGS and value != "-":
            path = Path(value) if Path(value).is_absolute() else cwd / value
            try:
                body = path.read_text(encoding="utf-8")
            except OSError:
                pass
    return title, body


def errors(title: str | None, body: str | None) -> list[str]:
    """Return the lines that refuse the command: text that a reader without context cannot understand."""
    lines = [f"title: {p}" for p in plain_words.title_problems(title)] if title else []
    return lines + (
        [f"body: {p}" for p in plain_words.body_problems(body) + plain_words.format_problems(body)] if body else []
    )


def warnings(title: str | None, body: str | None) -> list[str]:
    """Return the warning lines for a title and a body (either may be missing)."""
    lines = (
        [f"title: {problem}" for problem in writing.check_title(title)] if title else []
    )
    too_long = writing.length_problem(body) if body else None
    if too_long:
        lines.append(f"body: warning: {too_long}")
    lines += [f"title: warning: {p.split(': ', 1)[1]}" for p in plain_style.problems(title or "") + plain_style.colon_problems(title or "")]
    lines += [f"body: warning: {p}" for p in plain_style.problems(body or "") + plain_style.colon_problems(body or "")]
    return lines


def main() -> int:
    """Read the hook input (or --command) and print a PreToolUse result; always return 0."""
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "--command":
            command, cwd = sys.argv[2], Path.cwd()
        else:
            data = json.load(sys.stdin)
            command = data.get("tool_input", {}).get("command", "")
            cwd = Path(data.get("cwd") or Path.cwd())
        if RELEASE_COMMAND.search(command):
            # Release notes get no check, only the example of what the owner wants.
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": RELEASE_NOTE}}))
            return 0
        found = pr_text(command, cwd)
        if not found:
            return 0
        refused, lines = errors(*found), warnings(*found)
        text = "PR text check:\n" + "\n".join(refused + lines)
        result: dict[str, str] = {"hookEventName": "PreToolUse"}
        if refused:
            # The project's hooks only warn. This rule refuses: it is the first rule for PRs and is cheap to fix.
            result["permissionDecision"] = "deny"
            result["permissionDecisionReason"] = text
        else:
            result["additionalContext"] = (
                text + "\n" if lines else "PR text check: "
            ) + plain_words.REMINDER
        output: dict[str, object] = {"hookSpecificOutput": result}
        if refused or lines:
            output["systemMessage"] = text
        print(json.dumps(output))
    except Exception:  # a hook must never break the tool call
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
