# The Myset list on the mode screen (GitHub issue #40): experiments/2026-12-08-myset-panel/NOTES.md. mkspec_panel.py
# places the section and gives the event id (EV_PANEL), log_put, the texts and styles and the rows' positions.
# The mode screen's view is the panel of 20 widgets built from the table at RAM 0x602B82E0 (builder 0x7ED557C1). Its
# widgets 8 to 16 are nine text labels that the stock code hides when it builds the panel and never shows. Here
# widget 8 is the list's background, 9 and 10 the cues above and below it, 12 to 15 the rows. The panel keeps its
# copy of data slot 99 at +876: {u8 entry under the cursor, u8, u8 help line shown, u8, u16 help text}.
# Frame rule: `call X,[regs],N` keeps the return address at the caller's (0,sp); a routine that calls another needs
# N = 4 x registers + 4 or more.

.equ PST,      0xbe4fd040      # the log's state block (gen/log-menu/mkspec_log.py)
.equ LOGON,    PST+2           # u8: 2 = the Debug Log row is Off
.equ E1,       0x7f00e0dc      # the mode screen's record of the iAUTO position: its mode is 16-19 for Myset1-4
.equ SAVED,    1004            # settings 1004-1007: 1 when Myset1-4 holds settings
.equ SLOT,     876
.equ W8,       936             # the panel's pointers to widgets 8-16

.section .x,"ax"
# PANEL: in place of `call 0x7ED55B3D; mov a3,a0; call 0x7ED55C17` (the help line's update, then an empty routine) in
# the view's first refresh 0x7ED558BB and its update 0x7ED559B3. a0 = the panel. (4,sp) the Mysets listed (bit n =
# Myset n+1), (8,sp) the Myset under the cursor 0-3, (12,sp) a row's label.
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
    bhi 7f                       # the iAUTO position is iAUTO: the row is Off or no Myset is saved
    movbu (SLOT,a3),d0
    cmp 3,d0
    bne 7f                       # the cursor is on another position
    clr d2                       # the Myset tried
    clr d3                       # rows filled
    clr d0
    mov d0,(4,sp)
1:  mov d2,d0
    add SAVED,d0
    call s_7e67f822,[],4         # GetInfo
    cmp 1,d0
    bne 3f
    mov d3,d0
    call ROW,[],4
    mov a0,(12,sp)
    mov d2,d0
    asl 4,d0
    mov G_MY,a1
    add d0,a1
    call s_7ed2d510,[d2,d3,a2,a3],24   # the label's text: the Myset's badge
    mov (12,sp),a0
    mov ST_ROW,d0
    mov (8,sp),d1
    cmp d1,d2
    bne 2f
    mov ST_CUR,d0
2:  call s_7edc1835,[d2,a2],12   # the label's text style
    mov (12,sp),a0
    mov BG_ROW,d0
    mov (8,sp),d1
    cmp d1,d2
    bne 2f
    mov BG_CUR,d0
2:  call s_7ed2d4d9,[a2,a3],12   # the label's background colour
    mov (12,sp),a0
    mov 1,d0
    call s_7edc1851,[d2,d3,a2],16   # show
    mov 1,d1
    asl d2,d1
    mov (4,sp),d0
    or d1,d0
    mov d0,(4,sp)
    inc d3
3:  inc d2
    cmp 4,d2
    bne 1b
    mov d3,d2
4:  cmp 4,d2                     # the rows after the last saved Myset
    beq 5f
    mov d2,d0
    call ROW,[],4
    clr d0
    call s_7edc1851,[d2,d3,a2],16
    inc d2
    bra 4b
5:  mov (4,a2),a0                # the cues' glyphs
    mov G_UP,a1
    call s_7ed2d510,[d2,d3,a2,a3],24   # the label's text
    mov (8,a2),a0
    mov G_DOWN,a1
    call s_7ed2d510,[d2,d3,a2,a3],24
    mov d3,d2                    # d2 = 71 x rows: the rows' pitch is P/A/S/M's
    asl 3,d2
    sub d3,d2
    mov d3,d0
    asl 6,d0
    add d0,d2
    mov ROW_Y,d0                 # two or more: the column stands where P/A/S/M's does, with a cue above and below
    mov d0,(12,sp)
    mov 1,d0
    mov d0,(16,sp)
    cmp 1,d3
    bne 6f
    mov ONE_Y,d0                 # one Myset: its row lies on the iAUTO picture's place, without cues
    mov d0,(12,sp)
    clr d0
    mov d0,(16,sp)
6:  clr d0
    call ROW,[],4
    mov (12,sp),d0
    mov 1,d1
    call s_7edc18c8,[d2,d3,a2,a3],32   # the first row's top
    mov (8,a2),a0
    mov d2,d0
    add ROW_Y-1,d0
    mov 1,d1
    call s_7edc18c8,[d2,d3,a2,a3],32   # the lower cue's top: under the last row
    mov (4,a2),a0
    mov (16,sp),d0
    call s_7edc1851,[d2,d3,a2],16
    mov (8,a2),a0
    mov (16,sp),d0
    call s_7edc1851,[d2,d3,a2],16
    mov (a2),a0                  # the background: around the cues and rows, or around the one row
    mov BACK_Y,d0
    cmp 1,d3
    bne 6f
    mov ONE_Y-PAD,d0
6:  mov 1,d1
    call s_7edc18c8,[d2,d3,a2,a3],32
    mov (a2),a0
    mov d2,d0
    add ROW_Y-1+CUE_H+PAD-BACK_Y,d0
    cmp 1,d3
    bne 6f
    mov ROW_H+2*PAD,d0
6:  call s_7edc19f4,[d2,d3,a2,a3],28   # the widget's height
    mov (a2),a0
    mov 1,d0
    call s_7edc1851,[d2,d3,a2],16
    mov (8,sp),d0                # myset_panel: shown
    inc d0
    asl 8,d0
    mov (4,sp),d1
    or d0,d1
    asl 16,d3
    or d3,d1
    or 0x01000000,d1
    bra 9f
7:  mov (a2),a0                  # not on a Myset entry: hide the list if it shows
    mov (a0),a1
    mov (80,a1),a1
    calls (a1)                   # is the background shown?
    exth d0
    cmp 0,d0
    beq 0f
    clr d2
8:  mov (a2),a0
    inc4 a2
    clr d0
    call s_7edc1851,[d2,d3,a2],16
    inc d2
    cmp 8,d2
    bne 8b
    clr d1                       # myset_panel: hidden
9:  movbu (LOGON),d0
    cmp 2,d0
    beq 0f
    mov (SLOT,a3),a0
    mov EV_PANEL,d0
    call log_put,[],0
0:  ret [d2,d3,a2,a3],36

# ROW: a0 = the label of row d0 (widgets 12-15); a2 = the panel's pointer to widget 8.
ROW:
    asl2 d0
    mov a2,a0
    add d0,a0
    mov (16,a0),a0
    ret [],4

    .balign 2
# Texts made of the font's inline glyphs, which need no translation. My1-My4 are the badges live view shows while a
# Myset is on (the Myset's name is longer than a row in 25 of the 34 languages); the triangles are the stock menus'
# own ("\u25bc Function").
G_MY:   .short '@', 'A', '0', '2', 'B', '@', 0, 0
        .short '@', 'A', '0', '2', 'C', '@', 0, 0
        .short '@', 'A', '0', '2', 'D', '@', 0, 0
        .short '@', 'A', '0', '2', 'E', '@', 0, 0
G_UP:   .short '@', 'A', '0', '3', '7', '@', 0
G_DOWN: .short '@', 'A', '0', '3', '9', '@', 0

# ---------------------------------------------------------------------------------------------------------------
# In place: 11 bytes each
.section .sfirst,"ax"            # 0x7ED55963, the first refresh
    call PANEL,[d2,d3,a2,a3],36
    nop
    nop
    nop
    nop
.section .supd,"ax"              # 0x7ED559DF, the update
    call PANEL,[d2,d3,a2,a3],36
    nop
    nop
    nop
    nop
