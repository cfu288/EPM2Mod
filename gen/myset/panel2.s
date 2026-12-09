# The Myset place of the mode screen, version 2 (GitHub issue #40): experiments/2026-12-08-myset-panel/NOTES.md
# section 9. mkspec_panel2.py places the section and gives the event id (EV_PANEL), log_put, the colours and the
# positions. The mode screen's picture holds the labels of the places, the pale strip of the chosen place and the
# letters P, A, S, M with their lines: the camera draws none of them. The view (20 widgets, table at RAM 0x602B82E0)
# has nine text labels, widgets 8 to 16, that the stock code hides and never shows. Here widgets 8-11 are the
# Mysets' cells on the strip of the place of iAUTO, 12-14 the lines between them, 15 the hint, 16 the place's label
# while the cursor is on another place. The panel keeps its copy of data slot 99 at +876: {u8 entry under the
# cursor, u8 2 on this screen, u8 help line shown, u8, u16 help text}.
# Frame rule: `call X,[regs],N` keeps the return address at the caller's (0,sp); a routine that calls another needs
# N = 4 x registers + 4 or more.

.equ PST,      0xbe4fd040      # the log's state block (gen/log-menu/mkspec_log.py)
.equ LOGON,    PST+2           # u8: 2 = the Debug Log row is Off
.equ E1,       0x7f00e0dc      # the mode screen's record of the iAUTO position: its mode is 16-19 for Myset1-4
.equ SAVED,    1004            # settings 1004-1007: 1 when Myset1-4 holds settings
.equ SLOT,     876
.equ W8,       936             # the panel's pointers to widgets 8-16
.equ W15,      28              # from W8
.equ W16,      32

.section .x,"ax"
# PANEL: in place of `call 0x7ED55B3D; mov a3,a0; call 0x7ED55C17` (the help line's update, then an empty routine) in
# the view's first refresh 0x7ED558BB and its update 0x7ED559B3. a0 = the panel. (4,sp) the Mysets listed (bit n =
# Myset n+1), (8,sp) the Myset that OK loads 0-3, (12,sp) a label, (16,sp) a cell's top, (20,sp) the cells' height,
# (24,sp) a flag.
PANEL:
    mov a0,a3
    call s_7ed55b3d,[d2,a2,a3],16
    mov W8,a2
    add a3,a2
    mov E1,a0
    mov (a0),d0
    add -16,d0
    mov d0,(8,sp)
    cmp 3,d0
    bhi NONE                     # the place is iAUTO: the row is Off or no Myset is saved
    movbu (SLOT+1,a3),d0
    cmp 2,d0
    bne NONE
    movbu (SLOT,a3),d0
    cmp 3,d0
    beq LIST

# The cursor is on another place: the label over the picture's "iAUTO".
    mov (W16,a2),a0
    call SHOWN,[],4
    mov d0,(24,sp)
    mov 8,d2
    call HIDE,[d2,a2],12
    mov (W16,a2),a0
    call MYTEXT,[],4
    clr d2                       # the picture of movie and of SETUP shows the other places' labels faded
    movbu (SLOT,a3),d0
    cmp 5,d0
    beq 1f
    cmp 10,d0
    bne 2f
1:  mov 2,d2
2:  mov (W16,a2),a0
    mov BOX,a1
    add d2,a1
    movbu (1,a1),d0
    mov a1,(12,sp)
    call s_7edc1835,[d2,a2],12   # the label's text colour
    mov (12,sp),a1
    movbu (a1),d0
    mov (W16,a2),a0
    call s_7ed2d4d9,[a2,a3],12   # the label's background colour
    mov (W16,a2),a0
    mov 1,d0
    call s_7edc1851,[d2,d3,a2],16   # show
    mov (24,sp),d0
    cmp 0,d0
    bne 0f
    mov (8,sp),d1                # myset_panel: the label
    inc d1
    asl 8,d1
    or 0x02000000,d1
    jmp 9f

NONE:
    mov (a2),a0
    call SHOWN,[],4
    mov d0,d2
    mov (W16,a2),a0
    call SHOWN,[],4
    or d2,d0
    beq 0f
    mov 9,d2
    call HIDE,[d2,a2],12
    clr d1                       # myset_panel: removed
    jmp 9f

# The cursor is on the place: the saved Mysets as cells on the strip.
LIST:
    mov (W16,a2),a0
    clr d0
    call s_7edc1851,[d2,d3,a2],16
    clr d2
    clr d3                       # how many are saved
    clr d0
    mov d0,(4,sp)
1:  mov d2,d0
    add SAVED,d0
    call s_7e67f822,[],4         # GetInfo
    cmp 1,d0
    bne 2f
    mov 1,d1
    asl d2,d1
    mov (4,sp),d0
    or d1,d0
    mov d0,(4,sp)
    inc d3
2:  inc d2
    cmp 4,d2
    bne 1b
    mov PITCH-2,a0               # the cells share the strip under the text line: their height, and the first top
    mov d3,d0
    add d0,d0
    add d0,a0
    movhu (a0),d0
    mov d0,(20,sp)
    mov BOTTOM,d1
    mov d3,d2
3:  sub d0,d1
    add -1,d2
    bne 3b
    mov d1,(16,sp)
    clr d2                       # the Myset
    clr d3                       # the cell
4:  mov (4,sp),d0
    lsr d2,d0
    btst 1,d0
    beq 6f
    mov d3,d0
    call WIDGET,[],4
    mov a0,(12,sp)
    mov (8,sp),d0
    mov d0,(24,sp)               # MYTEXT writes the Myset of (8,sp): lend it this cell's
    mov d2,(8,sp)
    call MYTEXT,[],4
    mov (24,sp),d0
    mov d0,(8,sp)
    mov (12,sp),a0
    mov ST_ROW,d0
    mov (8,sp),d1
    cmp d1,d2
    bne 5f
    mov ST_CUR,d0
5:  call s_7edc1835,[d2,a2],12
    mov (12,sp),a0
    mov (16,sp),d0
    mov 1,d1
    call s_7edc18c8,[d2,d3,a2,a3],32   # the widget's top
    mov (12,sp),a0
    mov (20,sp),d0
    call s_7edc19f4,[d2,d3,a2,a3],28   # the widget's height
    mov (12,sp),a0
    mov 1,d0
    call s_7edc1851,[d2,d3,a2],16
    inc d3
    mov (16,sp),d0
    mov (20,sp),d1
    add d1,d0
    mov d0,(16,sp)
    cmp 4,d3                     # a line on the top of the next cell, when there is one
    beq 6f
    mov d3,d0
    add 3,d0
    call WIDGET,[],4
    mov a0,(12,sp)
    mov (16,sp),d0
    add -1,d0
    mov 1,d1
    call s_7edc18c8,[d2,d3,a2,a3],32
6:  inc d2
    cmp 4,d2
    bne 4b
    mov d3,d2                    # d3 = the cells in use: hide the other cells, show the lines between cells
7:  cmp 4,d2
    beq 8f
    mov d2,d0
    call WIDGET,[],4
    clr d0
    call s_7edc1851,[d2,d3,a2],16
    inc d2
    bra 7b
8:  mov 1,d2
1:  mov d2,d0
    add 3,d0
    call WIDGET,[],4
    clr d0
    cmp d3,d2
    bcc 2f
    mov 1,d0
2:  call s_7edc1851,[d2,d3,a2],16
    inc d2
    cmp 4,d2
    bne 1b
    mov (W15,a2),a0              # the hint, for two or more
    mov HINT,a1
    call s_7ed2d510,[d2,d3,a2,a3],24
    mov (W15,a2),a0
    clr d0
    cmp 1,d3
    beq 3f
    mov 1,d0
3:  call s_7edc1851,[d2,d3,a2],16
    mov (8,sp),d0                # myset_panel: the list
    inc d0
    asl 8,d0
    mov (4,sp),d1
    or d0,d1
    asl 16,d3
    or d3,d1
    or 0x01000000,d1
9:  movbu (LOGON),d0
    cmp 2,d0
    beq 0f
    mov (SLOT,a3),a0
    mov EV_PANEL,d0
    call log_put,[],0
0:  ret [d2,d3,a2,a3],44

# WIDGET: a0 = widget 8 + d0; a2 = the panel's pointer to widget 8.
WIDGET:
    asl2 d0
    mov a2,a0
    add d0,a0
    mov (a0),a0
    ret [],4

# SHOWN: d0 = 1 when the widget a0 shows.
SHOWN:
    mov (a0),a1
    mov (80,a1),a1
    calls (a1)
    exth d0
    ret [],4

# HIDE: hide d2 widgets from widget 8.
HIDE:
1:  mov (a2),a0
    inc4 a2
    clr d0
    call s_7edc1851,[d2,d3,a2],16
    add -1,d2
    bne 1b
    ret [d2,a2],12

# MYTEXT: the label a0 gets the text "My1"-"My4" of the Myset in the caller's (8,sp).
MYTEXT:
    mov (12,sp),d0
    asl 3,d0
    mov MY,a1
    add d0,a1
    call s_7ed2d510,[d2,d3,a2,a3],24   # the label's text
    ret [],4

    .balign 2
PITCH:  .short CELL1, CELL2, CELL3, CELL4
# "My1"-"My4" are the camera's own names of the Mysets in live view; the hint's glyph is the font's up/down pair.
MY:     .short 'M', 'y', '1', 0
        .short 'M', 'y', '2', 0
        .short 'M', 'y', '3', 0
        .short 'M', 'y', '4', 0
HINT:   .short 'M', 'y', '@', 'A', '0', '6', '7', '@', 0
BOX:    .byte BG_BOX, ST_BOX, BG_BOXF, ST_BOXF   # the label's background and text colour: plain, faded

# ---------------------------------------------------------------------------------------------------------------
# In place: 11 bytes each
.section .sfirst,"ax"            # 0x7ED55963, the first refresh
    call PANEL,[d2,d3,a2,a3],44
    nop
    nop
    nop
    nop
.section .supd,"ax"              # 0x7ED559DF, the update
    call PANEL,[d2,d3,a2,a3],44
    nop
    nop
    nop
    nop
