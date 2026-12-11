#!/bin/sh
# mkblob.sh OUT.BIN: assemble ramtools.s at 0x7F092180 into the RAM test's 512-byte EPM2RAM.BIN. Run from the
# repository root after `uv run epm2mod repo init` (the MN10300 binutils in build/toolchain). The sha256 must equal
# the target usb-peek-1 in data/cam/allow.json, or `epm2mod camera run --allow-ram-write` refuses the file.
set -eu
out=${1:?usage: mkblob.sh OUT.BIN}
t=build/toolchain/bin/mn10300-elf
tmp=$(mktemp -d)
trap 'rm -rf "${tmp:?}"' EXIT
"$t-as" -o "$tmp/r.o" experiments/2026-12-11-usb-live-view/scripts/ramtools.s
"$t-ld" -Ttext=0x7F092180 -e peek --defsym ptp_send=0x7F08EAF5 -o "$tmp/r.elf" "$tmp/r.o"
"$t-objcopy" -O binary "$tmp/r.elf" "$out"
sha256sum "$out"
