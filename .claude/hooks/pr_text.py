"""Check a pull request's title and body before `gh pr create` or `gh pr edit` runs (a Claude Code PreToolUse hook).

    .claude/settings.json runs:  python3 .claude/hooks/pr_text.py   (stdin: the hook's JSON)

Reads the Bash command from the hook input. For `gh pr create` and `gh pr edit` it takes the title (--title, -t) and
the body (--body, -b, or --body-file, -F) and runs the rules of tools/check_pr_text.py on them: the title's hard check
and the body's warnings, among them a warning when the body is over 500 words. It reports the result as a warning to
the agent and the person. It never blocks and never fails the tool call: on any problem it prints nothing.

    python3 .claude/hooks/pr_text.py --command 'gh pr create --title "..." --body-file body.md'   the same check by hand
"""

from __future__ import annotations

import io
import json
import shlex
import sys
from contextlib import redirect_stderr
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".githooks"))
import writing  # noqa: E402

TITLE_FLAGS = ("--title", "-t")
BODY_FLAGS = ("--body", "-b")
BODY_FILE_FLAGS = ("--body-file", "-F")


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


def warnings(title: str | None, body: str | None) -> list[str]:
    """Return the warning lines for a title and a body (either may be missing)."""
    lines = (
        [f"title: {problem}" for problem in writing.check_title(title)] if title else []
    )
    if body:
        stream = io.StringIO()
        with redirect_stderr(stream):
            writing.print_body("body", body)
        lines += [line for line in stream.getvalue().splitlines() if line]
        too_long = writing.length_problem(body)
        if too_long:
            lines.append(f"body: warning: {too_long}")
    return lines


def main() -> int:
    """Read the hook input (or --command), print a PreToolUse result with the warnings; always return 0."""
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "--command":
            command, cwd = sys.argv[2], Path.cwd()
        else:
            data = json.load(sys.stdin)
            command = data.get("tool_input", {}).get("command", "")
            cwd = Path(data.get("cwd") or Path.cwd())
        found = pr_text(command, cwd)
        if not found:
            return 0
        lines = warnings(*found)
        if lines:
            text = "PR text check:\n" + "\n".join(lines)
            print(
                json.dumps(
                    {
                        "systemMessage": text,
                        "hookSpecificOutput": {
                            "hookEventName": "PreToolUse",
                            "additionalContext": text,
                        },
                    }
                )
            )
    except Exception:  # a hook must never break the tool call
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
