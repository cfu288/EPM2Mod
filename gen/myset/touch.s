# A touch on a Myset row of the mode screen picks that row (myset-panel-12; experiments/2026-12-10-myset-touch/NOTES.md).
# mkspec_touch.py places the code (a string pool of segment 1) and gives the event id (EV_TOUCH), log_put and the stock addresses (s_*).
#
# The stock touch path of the mode screen (GuiTouch panel 24): a press on a place posts event 0x9A45 with the place's
# code (41 ART, 42 iAUTO, ... 49 SETUP); the state's slot 0x7EDB3239 calls 0x7EDFDE77 (d0 = the code, a0 = the
# screen), which moves the cursor to the place. The tap that ends the touch posts OK, which loads the entry under the
# cursor. The place of iAUTO is one column (720 x 480: x 120-239, y 0-479), so a press on any Myset row gave code 42
# and OK loaded the Myset that E1 already held. TOUCH runs in place of that call: with the cursor already on the place
# (the list shows), it picks the row under the press point and makes its Myset E1's, as the arrow keys do; then the
# stock routine runs and OK loads that Myset. Any other case is the stock path.
# Frame rule: `call X,[regs],N` keeps the return address at the caller's (0,sp); (4,sp)-(23,sp) are TOUCH's.

.equ PST,      0xbe4fd040      # the log's state block (gen/log-menu/mkspec_log.py)
.equ LOGON,    PST+2           # u8: 2 = the Debug Log row is Off
.equ E1,       0x7f00e0dc      # the mode screen's record of the iAUTO position (myset-modescreen: the Myset shown)
.equ SAVED,    1004            # settings 1004-1007: 1 when Myset1-4 holds settings
.equ T_MYSET,  604             # texts 604-607: "Myset1"-"Myset4"
.equ TPNL,     0x602b5eb4      # the touch panel object; +26 x, +28 y of the last press (0x7ECED894), 720 x 480
.equ IAUTO,    42              # the code of the place of iAUTO (table 0x7EFEDC9C: area 28 -> 42)

.section .x,"ax"
# TOUCH: in place of `call 0x7EDFDE77,[d2,d3,a2,a3],24` at 0x7EDB3248. d0 = the code, a0 = the screen.
# (4,sp) the code, (8,sp) the cell, (12,sp) y, (16,sp) the saved Mysets (bit n = Myset n+1), (20,sp) how many.
# d2 = the result: 0 a row picked, 1 the cursor was not on the place, 2 E1 is not a Myset, 3 fewer than two saved,
# 4 no press point, 5 another place.
TOUCH:
    mov a0,a3                    # the screen
    mov d0,(4,sp)
    clr d1
    mov d1,(8,sp)
    mov d1,(12,sp)
    mov d1,(16,sp)
    mov d1,(20,sp)
    mov 5,d2
    cmp IAUTO,d0
    bne 8f
    mov 1,d2
    movbu (16,a3),d0             # the entry under the cursor: 3 = the place
    cmp 3,d0
    bne 8f
    mov 2,d2
    mov E1,a2
    mov (a2),d0
    add -16,d0
    cmp 3,d0
    bhi 8f                       # E1 is iAUTO (2): the row is Off or nothing is saved
    clr d2                       # the saved Mysets: mask in d3
    clr d3
1:  mov d2,d0
    add SAVED,d0
    call s_7e67f822,[],4         # GetInfo
    cmp 1,d0
    bne 2f
    mov 1,d1
    asl d2,d1
    or d1,d3
2:  inc d2
    cmp 4,d2
    bne 1b
    mov d3,(16,sp)
    clr d1                       # how many
    mov d3,d0
3:  btst 1,d0
    beq 4f
    inc d1
4:  lsr 1,d0
    bne 3b
    mov d1,(20,sp)
    mov 3,d2
    cmp 2,d1
    bcs 8f                       # one saved: one cell, nothing to pick
    mov 4,d2
    mov (TPNL),a0
    cmp 0,a0
    beq 8f
    movhu (28,a0),d0
    mov d0,(12,sp)               # y
    clr d0                       # the cells' height h = 394 / n; their top = 480 - n h (panel2.s, mkspec_panel2.py)
    mov d0,mdr
    mov 394,d0
    divu d1,d0
    mov d0,d3                    # h
    mul d3,d1                    # n h
    mov 480,d0
    sub d1,d0                    # the top
    mov (12,sp),d1
    clr d2                       # the cell: 0 above the top (the text line)
    cmp d0,d1
    bcs 5f
    sub d0,d1
    clr d0
    mov d0,mdr
    mov d1,d0
    divu d3,d0
    mov d0,d2
    mov (20,sp),d0
    cmp d0,d2
    bcs 5f
    add -1,d0
    mov d0,d2
5:  mov d2,(8,sp)
    mov (16,sp),d3               # the Myset of the cell: the cell-th saved one, from Myset1
    clr d1
6:  mov d3,d0
    lsr d1,d0
    btst 1,d0
    beq 7f
    cmp 0,d2
    beq 9f
    add -1,d2
7:  inc d1
    bra 6b
9:  clr d2
    mov (a2),d0
    add -16,d0
    cmp d1,d0
    beq 8f                       # the row OK loads already
    mov d1,d0
    add 16,d0
    mov d0,(a2)
    add T_MYSET,d1
    movhu d1,(4,a2)
    mov a3,a0
    call s_7edfdb2e,[d2,d3,a2,a3],24   # the screen's own update: the text line and the list
8:  mov (4,sp),d0                # the stock press
    mov a3,a0
    call s_7edfde77,[d2,d3,a2,a3],24
    movbu (LOGON),d0
    cmp 2,d0
    beq 0f
    mov (20,sp),d1               # arg0: result | code << 8 | cell << 16 | rows << 24
    asl 8,d1
    mov (8,sp),d0
    or d0,d1
    asl 8,d1
    mov (4,sp),d0
    or d0,d1
    asl 8,d1
    or d2,d1
    mov (E1),d0                  # arg1: y | mysets << 16 | E1's mode << 24
    asl 8,d0
    mov (16,sp),a0
    mov a0,d3
    or d3,d0
    asl 16,d0
    mov (12,sp),d3
    or d3,d0
    mov d0,a0
    mov EV_TOUCH,d0
    call log_put,[],0
0:  ret [d2,d3,a2,a3],40

.section .shook,"ax"             # 0x7EDB3248, the state's touch slot 0x7EDB3239, 7 bytes
    call TOUCH,[d2,d3,a2,a3],40
