#!/bin/bash
# PostToolUse hook: when a tool call changes a README file, remind Claude to check the text against the
# Google developer documentation style guide kept in third_party/google-dev-style/.
in=$(cat)
tool=$(jq -r '.tool_name // ""' <<<"$in")
case "$tool" in
  Write|Edit|MultiEdit) jq -r '.tool_input.file_path // ""' <<<"$in" | grep -qiE '(^|/)readme[^/]*\.md$' || exit 0 ;;
  Bash) jq -r '.tool_input.command // ""' <<<"$in" | grep -qiE 'readme[^ /]*\.md' || exit 0 ;;
  *) exit 0 ;;
esac
msg="You changed a README. Before you report or commit, read the changed text top to bottom as a first-time reader, against the Google developer documentation style guide in third_party/google-dev-style/ (README.md there lists the pages; start with highlights.md, tone.md, voice.md, sentence-structure.md and code-syntax.md). Check: second person, active voice, present tense; the goal or condition before the instruction; one term for each thing; transitions so each sentence follows from the last; plain words, no coined labels. Fix what fails, then run the repo's writing checks."
jq -n --arg m "$msg" '{hookSpecificOutput:{hookEventName:"PostToolUse",additionalContext:$m}}'
