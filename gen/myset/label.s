# The label of the Myset place on the mode screen names the Myset that is on, and only then (myset-panel-13;
# experiments/2026-12-10-myset-touch/NOTES.md section 5). mkspec_label.py places the code (a string pool of segment 1)
# and gives the event id (EV_LABEL), log_put, MY (panel2.s's "My1"-"My4", where console-restore moved it) and the
# stock addresses (s_*).
#
# With the cursor on another place, PANEL (panel2.s) writes the place's Myset (E1: the one OK loads, which the open
# keeps from the last visit) into the label over the picture's "iAUTO" and shows it. So after a Myset was left, the
# label still read "My1". SHOWL runs in place of PANEL's call that shows the label: with a Myset on (the mode dial
# state 16-19) it writes that Myset's name and shows the label; with none on it hides the label, so the picture's own
# "iAUTO" shows. The firmware has no text "Myset" alone in its 34 languages (only "Myset1"-"Myset4" and "Reset/Myset").
# Frame rule: `call X,[regs],N` keeps the return address at the caller's (0,sp).

.equ PST,      0xbe4fd040      # the log's state block (gen/log-menu/mkspec_log.py)
.equ LOGON,    PST+2           # u8: 2 = the Debug Log row is Off

.section .x,"ax"
# SHOWL: in place of `call 0x7EDC1851,[d2,d3,a2],16` (show; a0 = widget 16, the label; d0 = 1) in PANEL. It ends
# with a jump there, with d0 = 1 (show) or 0 (hide), so that routine's ret returns to PANEL.
SHOWL:
    mov a0,a2                    # the label
    call s_7e99d2dd,[],4         # CameraCommon
    mov (a0),a1
    mov (68,a1),a1
    calls (a1)                   # getModeDialState: 16-19 = Myset1-4 on
    mov d0,d2
    add -16,d0
    clr d3                       # hide
    cmp 3,d0
    bhi 1f
    asl 3,d0
    mov MY,a1
    add d0,a1
    mov a2,a0
    call s_7ed2d510,[d2,d3,a2,a3],24   # the label's text: the Myset that is on
    mov 1,d3                     # show
1:  movbu (LOGON),d0
    cmp 2,d0
    beq 2f
    mov d2,d1                    # myset_label: shown | the mode dial state << 8
    asl 8,d1
    or d3,d1
    mov 0,a0
    mov EV_LABEL,d0
    call log_put,[],0
2:  mov d3,d0
    mov a2,a0
    jmp s_7edc1851

.section .shook,"ax"             # PANEL's show of the label
    call SHOWL,[d2,d3,a2],16
