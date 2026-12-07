#!/usr/bin/env python3
"""Check the title and the body of a pull request before `gh pr create` or `gh pr edit`.

    uv run python tools/check_pr_text.py --title "feat(web): add the LUT tool" --body-file body.md

The title gets the hard check of CI's PR title workflow: exit status 1 when it fails. The body gets the warnings of
the commit-msg hook and a warning when it is over 500 words; neither changes the exit status.
`--body-file -` reads the body from standard input.
The rules: .githooks/writing.py.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".githooks"))
import writing  # noqa: E402


def main() -> int:
    """Check the title and the body; return the exit status."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--title", required=True)
    parser.add_argument("--body-file")
    args = parser.parse_args()
    problems = writing.check_title(args.title)
    for problem in problems:
        print(f"title: {problem}\n  got: {args.title}", file=sys.stderr)
    if args.body_file:
        body = sys.stdin.read() if args.body_file == "-" else Path(args.body_file).read_text(encoding="utf-8")
        writing.print_body("body", body)
        too_long = writing.length_problem(body)
        if too_long:
            print(f"body: warning: {too_long}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
