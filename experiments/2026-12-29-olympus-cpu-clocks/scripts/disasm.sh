#!/bin/bash
# Disassemble the start (kernel and drivers) of every unpacked main block at its run-time address.
# Usage: disasm.sh OBJDUMP WORK [LENGTH=0x140000]   reads WORK/blocks/E*.bin, writes WORK/dis/E*.s
set -euo pipefail
objdump=$1 work=$2 length=$(( ${3:-0x140000} ))
declare -A base=(
  [E100]=0x7e421020 [E101]=0x7e421020 [E112]=0x7e421020 [E108]=0x7e101020 [E109]=0x6daf1020
  [E113]=0x7d991020 [E115]=0x7d971020 [E142]=0x60020020 )  # docs/model-survey.md; every other body 0x60021020
mkdir -p "$work/dis"
for block in "$work"/blocks/E*.bin; do
  body=$(basename "$block" .bin) vma=$(( ${base[$(basename "$block" .bin)]:-0x60021020} ))
  "$objdump" -D -b binary -m am33-2 -EL --insn-width=8 --adjust-vma=$vma --start-address=$vma \
    --stop-address=$(( vma + length )) "$block" | tail -n +8 > "$work/dis/$body.s"
done
