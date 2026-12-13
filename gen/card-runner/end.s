# The card runner's end, version 2 (gen/card-runner/mkspec_end.py fills the named fields): after cmd_end and the
# flush, the camera opens the Firmware screen in place of the three half presses of the shutter button. The owner
# (2026-12-10): "instead of the 3 autofocus ... at the end of each run, open up the firmware screen". The screen shows
# that the run is over, and nothing focuses. R_END jumps here inside RUNNER's frame, so this code ends RUNNER.
#
#   1. MENU, one press at a time, until still-shooting live view (GUI state 0x51xx), at most 8 presses.
#   2. Only in P, A, S or M (setting 43 = 3 to 6): the top menu opens at the shooting mode, and SETUP is one RIGHT
#      from P/A/S/M only. The menu's cursor bytes to tab 0, row 0, then the walk WALK: MENU RIGHT OK opens the menu
#      on the tab column, UP wraps to its last tab, Setup Menu, whichever tabs Menu Display shows.
#   3. The record cmd_shown(MENU presses, the GUI state after the walk) and a second flush.
# No walk: presses = 8 when live view did not show after 8 presses, 9 in another shooting mode.

.equ LBUSY,   0xbe4fd040         # u8: task USRTEST_B runs (the log flush, or this runner)
.equ RUN,     0xbe4fd095         # u8: a run is under way (PST + 85)
.equ LAST,    0xbe4fd096         # u16: the last GUI state (PST + 86)
.equ CAPON,   0xbe4f7181         # u8: the console capture block is the runner's (ST + 1)
.equ CUR_TAB, 0x602be48c         # u8: the menu's tab (experiments/2026-12-08-runner-2/NOTES.md section 2)
.equ CUR_ROW, 0x602be490         # u8: the row in the tab's page

.section .site,"ax"
    jmp ENDW                     # R_END, after `movbu d0,(LBUSY)`: was `mov 3,d3`, the half presses' loop

.section .text,"ax"
ENDW:
    clr d3                       # d3 = MENU presses
1:  movhu (LAST),d0
    lsr 8,d0
    cmp 0x51,d0
    beq 2f
    cmp 8,d3
    beq 5f
    mov %(menu)d,d0
    call KP,[d2,d3,a2,a3],32
    inc d3
    bra 1b
2:  mov 43,d0
    call 0x7e67f822,[],4         # the shooting mode (setting 43)
    add -3,d0
    cmp 3,d0
    bls 4f                       # unsigned: 3 to 6
    mov 9,d3                     # 9: not P, A, S or M
    bra 5f
4:  clr d0                       # the menu opens at tab 0, row 0, as at a start
    movbu d0,(CUR_TAB)
    movbu d0,(CUR_ROW)
    mov WALK,a2
3:  movbu (a2),d0
    cmp 0,d0
    beq 5f
    call KP,[d2,d3,a2,a3],32
    inc a2
    bra 3b
5:  movhu (LAST),d0              # cmd_shown(presses, state)
    mov d0,a0
    mov d3,d1
    mov %(cmd_shown)d,d0
    call log_put,[],0
    call CARDWAIT,[d2,d3,a2,a3],32
    call F_ORIG,[],0
    movbu (CAPON),d0
    cmp 0,d0
    beq 8f
    call 0x7e506488,[],4         # free the capture block (the pointer becomes 0)
8:  clr d0
    movbu d0,(RUN)
    ret [d2,d3,a2,a3],48         # RUNNER's own return

# KP: d0 = a key code -> its press and release through the event post, then the pace wait
KP:
    mov d0,d2
    mov 0x02000000,d0
    add d2,d0
    clr d1
    call 0x7e880eff,[d2],8
    mov 0x02010000,d0
    add d2,d0
    clr d1
    call 0x7e880eff,[d2],8
    mov %(pace)d,d0
    call 0x7e449605,[d2],8       # OlyTaDl(ms)
    ret [d2,d3,a2,a3],32

WALK:                            # %(walk_text)s
    .byte %(walk)s,0
