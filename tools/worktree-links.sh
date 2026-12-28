#!/usr/bin/env bash
# tools/worktree-links.sh: prepare a git worktree for CI and menu crawls with the big set-up of a checkout.
#
#   tools/worktree-links.sh SETUP      run in the new worktree; SETUP is a checkout where 'uv run epm2mod repo init'
#                                      ran (it holds the emulator, the firmware map and the toolchain)
#
# A new worktree has no emulator (a submodule), no build/map and no build/toolchain, and 'tools/ci.sh' then reports
# the emulator as missing even when OM_EMU_DIR is set. The map and the toolchain are links: no check writes them.
# Over ssh run it in a login shell (bash -lc), so that uv and node are on the PATH. Exit status: 0 ready, 1 not.
set -euo pipefail
setup=${1:?usage: tools/worktree-links.sh SETUP}
cd "$(dirname "${BASH_SOURCE[0]}")/.."
for need in emulator/om-emu/emu build/map build/toolchain; do
  [ -e "$setup/$need" ] || { echo "tools/worktree-links.sh: $setup has no $need: run 'uv run epm2mod repo init' there" >&2; exit 1; }
done
# the emulator is a git worktree at the commit this checkout pins: SETUP's folder may be at another one
pin=$(git ls-files -s emulator/om-emu | cut -d' ' -f2)
om=$(realpath "$setup/emulator/om-emu")
[ ! -L emulator/om-emu ] || rm emulator/om-emu
if [ -e emulator/om-emu/.git ]; then
  git -C emulator/om-emu cat-file -e "$pin^{commit}" 2>/dev/null || git -C emulator/om-emu fetch -q origin
  git -C emulator/om-emu checkout -q --detach "$pin"
else
  git -C "$om" cat-file -e "$pin^{commit}" 2>/dev/null || git -C "$om" fetch -q origin
  rmdir emulator/om-emu 2>/dev/null || true
  git -C "$om" worktree prune
  git -C "$om" worktree add -q --detach "$PWD/emulator/om-emu" "$pin"
fi
mkdir -p build
for link in map toolchain; do [ -e "build/$link" ] || ln -s "$setup/build/$link" "build/$link"; done
for tool in uv node; do command -v "$tool" >/dev/null || { echo "tools/worktree-links.sh: $tool is not on the PATH: use a login shell" >&2; exit 1; }; done
echo "tools/worktree-links.sh: ready"
