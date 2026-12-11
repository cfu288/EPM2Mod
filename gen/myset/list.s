# The Myset place of the mode screen shows the list of saved Mysets wherever the cursor is, with the Myset that is on
# marked (myset-panel-14; experiments/2026-12-10-myset-touch/NOTES.md section 7). mkspec_list.py places the code (a
# string pool of segment 1), gives the event id (EV_LIST), log_put and the stock addresses (s_*), and makes the
# other changes: PANEL takes its LIST path for every cursor place, and TOUCH picks a row for every cursor place.
#
# PANEL (panel2.s, moved by console-restore) draws the cells only with the cursor on the place; with the cursor on
# another place it drew a label. Now LIST runs for every place. COLOR sets each cell's colours, HINTL shows the hint
# only with the cursor on the place and writes myset_list.
#   the cursor on the place: the strip's white (4); the row that OK loads blue (30), the Myset that is on black (16),
#                            the others gray blue (20)
#   the cursor elsewhere:    myset-panel-1's list (camera-tested 2026-12-09): a row dark gray 0x44474C (11) with
#                            white text (22); the Myset that is on: that list's "row in use", pale blue white 0xDAE4FD
#                            (19) with black text (16). No blue and no white strip: those are the cursor's
# Frame rule: `call X,[],N` keeps the return address at the caller's (0,sp); the callee's (N+k,sp) is the caller's
# (k,sp), and its (0,sp) is overwritten by the calls it makes.

.equ PST,      0xbe4fd040      # the log's state block (gen/log-menu/mkspec_log.py)
.equ LOGON,    PST+2           # u8: 2 = the Debug Log row is Off
.equ E1,       0x7f00e0dc      # the mode screen's record of the iAUTO position: its mode is 16-19 for Myset1-4
.equ SLOT,     876             # the panel's copy of data slot 99: +0 the entry under the cursor (3 = the place)
.equ BG_CELL,  4
.equ ST_ROW,   20
.equ ST_CUR,   30
.equ ST_ON,    16
.equ BG_OFF,   11
.equ ST_OFF,   22
.equ BG_ONX,   19

.section .x,"ax"
# COLOR: in place of PANEL's choice of a cell's text colour. d2 = the cell's Myset 0-3; the caller's (8,sp) = the
# Myset that OK loads, (12,sp) = the cell's widget. Sets the cell's background; returns d0 = the text colour.
# (4,sp) the Myset that is on, 0-3, else another value.
COLOR:
    call ONNOW,[],4
    mov d0,(4,sp)
    movbu (SLOT,a3),d0
    cmp 3,d0
    bne 2f
    mov BG_CELL,d0               # the cursor on the place
    mov (24,sp),a0
    call s_7ed2d4d9,[a2,a3],12   # the background
    mov ST_CUR,d0
    mov (20,sp),d1
    cmp d1,d2
    beq 9f
    mov ST_ON,d0
    mov (4,sp),d1
    cmp d1,d2
    beq 9f
    mov ST_ROW,d0
    bra 9f
2:  mov (4,sp),d1                # the cursor elsewhere
    cmp d1,d2
    bne 3f
    mov BG_ONX,d0
    mov (24,sp),a0
    call s_7ed2d4d9,[a2,a3],12
    mov ST_ON,d0
    bra 9f
3:  mov BG_OFF,d0
    mov (24,sp),a0
    call s_7ed2d4d9,[a2,a3],12
    mov ST_OFF,d0
9:  ret [],12

# ONNOW: d0 = the Myset that is on, 0-3 (getModeDialState 16-19), else 0xFFFFFFF0 or more.
ONNOW:
    call s_7e99d2dd,[],4         # CameraCommon
    mov (a0),a1
    mov (68,a1),a1
    calls (a1)                   # getModeDialState
    add -16,d0
    ret [],4

# HINTL: in place of PANEL's `clr d0; cmp 1,d3; beq; mov 1,d0` before it shows or hides the hint (widget 15, the
# panel's pointer at (28,a2)). d3 = the cells drawn; the caller's (4,sp) = the Mysets listed. Returns d0 = 1 (show)
# with the cursor on the place and two or more cells, else 0, and a0 = the hint. Writes myset_list.
# (4,sp) the result, (8,sp) arg0 while ONNOW runs.
HINTL:
    clr d0
    movbu (SLOT,a3),d1
    cmp 3,d1
    bne 1f
    cmp 1,d3
    beq 1f
    mov 1,d0
1:  mov d0,(4,sp)
    movbu (LOGON),d0
    cmp 2,d0
    beq 2f
    mov d3,d1                    # arg0: the mode dial state | the entry << 8 | E1's mode << 16 | the cells << 24
    asl 8,d1
    mov (E1),d0
    extbu d0
    or d0,d1
    asl 8,d1
    movbu (SLOT,a3),d0
    or d0,d1
    asl 8,d1
    mov d1,(8,sp)
    call ONNOW,[],4
    add 16,d0
    extbu d0
    mov (8,sp),d1
    or d0,d1
    mov (16,sp),a0               # arg1: the Mysets listed
    mov EV_LIST,d0
    call log_put,[],0
2:  mov (28,a2),a0
    mov (4,sp),d0
    ret [],12

# ---------------------------------------------------------------------------------------------------------------
.section .scolor,"ax"            # PANEL: `mov (12,sp),a0; mov 20,d0; mov (8,sp),d1; cmp d1,d2; bne; mov 30,d0`, 11 B
    call COLOR,[],12
    mov (12,sp),a0
    nop
    nop
.section .shint,"ax"             # PANEL: `clr d0; cmp 1,d3; beq; mov 1,d0`, 7 B
    call HINTL,[],12
