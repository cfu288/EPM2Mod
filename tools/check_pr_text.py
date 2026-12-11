#!/usr/bin/env python3
"""Check the title and the body of a pull request before `gh pr create` or `gh pr edit`.

    uv run python tools/check_pr_text.py --title "feat(web): add the LUT tool" --body-file body.md

Exit status 1 when the title breaks the subject rule of the commit-msg hook (.githooks/writing.py), when the
title or the body has text that a reader who has never seen the work cannot understand (.githooks/plain_words.py),
or when a sentence of the body has more than one comma or more than 35 words (.githooks/plain_style.py).
A body over 500 words gets a warning, which does not change the exit status.
`--body-file -` reads the body from standard input. CI's PR title workflow runs this script on each pull request.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".githooks"))
import plain_words  # noqa: E402
import plain_style  # noqa: E402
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
    errors = [f"title: {problem}" for problem in plain_words.title_problems(args.title)]
    if args.body_file:
        body = sys.stdin.read() if args.body_file == "-" else Path(args.body_file).read_text(encoding="utf-8")
        errors += [f"body: {problem}" for problem in plain_words.body_problems(body) + plain_words.format_problems(body)]
        sentences = plain_style.sentence_problems(body)
        errors += [f"body: {message}" for _line, hard, message in sentences if hard]
        for _line, hard, message in sentences:
            if not hard:
                print(f"body: warning: {message}", file=sys.stderr)
        too_long = writing.length_problem(body)
        if too_long:
            print(f"body: warning: {too_long}", file=sys.stderr)
    style = [
        f"title: warning: {p.split(': ', 1)[1]}"
        for p in plain_style.problems(args.title) + plain_style.colon_problems(args.title)
    ]
    if args.body_file:
        style += [f"body: warning: {p}" for p in plain_style.problems(body) + plain_style.colon_problems(body)]
    for line in style:
        print(line, file=sys.stderr)
    for error in errors:
        print(error, file=sys.stderr)
    if problems or errors:
        return 1
    print(plain_words.REMINDER)
    return 0


if __name__ == "__main__":
    sys.exit(main())
