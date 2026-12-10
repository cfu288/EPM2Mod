#!/usr/bin/env bash
# tools/worktree-links.sh: prepare a git worktree for CI and menu crawls by linking the big set-up of a checkout.
#
#   tools/worktree-links.sh SETUP      run in the new worktree; SETUP is a checkout where 'uv run epm2mod repo init'
#                                      ran (it holds the emulator, the firmware map and the toolchain)
#
# A new worktree has no emulator (a submodule), no build/map and no build/toolchain, and 'tools/ci.sh' then reports
# the emulator as missing even when OM_EMU_DIR is set. Links are enough: none of the three is written by a check.
# Over ssh run it in a login shell (bash -lc), so that uv and node are on the PATH. Exit status: 0 ready, 1 not.
set -euo pipefail
setup=${1:?usage: tools/worktree-links.sh SETUP}
cd "$(dirname "${BASH_SOURCE[0]}")/.."
for need in emulator/om-emu/emu build/map build/toolchain; do
  [ -e "$setup/$need" ] || { echo "tools/worktree-links.sh: $setup has no $need: run 'uv run epm2mod repo init' there" >&2; exit 1; }
done
[ -L emulator/om-emu ] || { rmdir emulator/om-emu 2>/dev/null || true; ln -s "$setup/emulator/om-emu" emulator/om-emu; }
mkdir -p build
for link in map toolchain; do [ -e "build/$link" ] || ln -s "$setup/build/$link" "build/$link"; done
for tool in uv node; do command -v "$tool" >/dev/null || { echo "tools/worktree-links.sh: $tool is not on the PATH: use a login shell" >&2; exit 1; }; done
echo "tools/worktree-links.sh: ready"
