# Mysets on the mode screen (GitHub issue #40): NOTES.md section 3. mkspec_issue40.py places the sections and gives
# the event ids (EV_*), log_put and the addresses of the base build's routines.
# The mode screen's entry table 0x7F00E0D0 (segment 3, RAM): 9 records of 12 B {u32 API mode, u16 help text, u16
# picture, u8 entry id, u8 flag, u16}. Record 1 (E1) is iAUTO: {2, 1328, 348, entry 3, flag 1}. With the row
# "Mysets for iAUTO" (setting 442) On and a saved Myset, E1 is that Myset: {16-19, text 604-607 "Myset1"-
# "Myset4", picture 348, entry 3, flag 0}. The screen's own OK code (jump-table path 0x7EDFDD57) calls
# setModeDialState with the record's API mode, so OK on the entry loads the Myset (16-19 -> mode dial state 53-56).
# Frame rule: `call X,[regs],N` keeps the return address at the caller's (0,sp); a routine that calls another needs
# N = 4 x registers + 4 or more.

.equ PST,      0xbe4fd040      # the log's state block (gen/log-menu/mkspec_log.py)
.equ LOGON,    PST+2           # u8: 2 = the Debug Log row is Off
.equ E1,       0x7f00e0dc      # the mode screen's record of the iAUTO position
.equ ROW,      442             # setting 442 (prm 0x6901, u8, full-reset default 0): the row, 1 = On
.equ SAVED,    1004            # settings 1004-1007: 1 when Myset1-4 holds settings (banks 5-8)
.equ T_MYSET,  604             # texts 604-607: "Myset1"-"Myset4" (stock, every language)

.section .x,"ax"
# OPEN: in place of `call GMD2,[],4` in the mode screen's open routine 0x7EDFDA2A (a0 = CameraCommon, a2 = the
# entry table). E1 is set for the row and the saved Mysets, then GMD2 gives the mode the cursor goes to. When that
# is iAUTO (2) and E1 is a Myset, the cursor goes to the Myset's entry, which then stands where iAUTO stood.
OPEN:
    call SETE1,[d2,d3,a2,a3],20
    call GMD2,[],4
    cmp 2,d0
    bne 9f
    mov E1,a1
    mov (a1),d0
9:  ret [],4

# SETE1: E1 := the Myset shown, or stock iAUTO (row Off, or no Myset saved). The Myset shown: the one that is on, else
# the one shown last time, else Myset1; the first saved one from there. Every register is kept.
SETE1:
    movm [other],(sp)
    mov E1,a2
    mov ROW,d0
    call s_7e67f822,[],4         # GetInfo
    cmp 1,d0
    bne 5f
    call s_7ece6355,[],4         # GETDIAL: the mode dial state, 53-56 = Myset1-4
    add -53,d0
    cmp 3,d0
    bls 1f
    mov (a2),d0
    add -16,d0
    cmp 3,d0
    bls 1f
    clr d0
1:  mov d0,d3                    # d3 = the Myset tried, 0-3
    mov 4,d2
2:  mov d3,d0
    add SAVED,d0
    call s_7e67f822,[],4
    cmp 1,d0
    beq 6f
    inc d3
    and 3,d3
    add -1,d2
    bne 2b
5:  mov 2,d0                     # stock iAUTO
    mov d0,(a2)
    mov 1328,d0
    movhu d0,(4,a2)
    mov 1,d0
    movbu d0,(9,a2)
    bra 7f
6:  mov d3,d0                    # Myset d3 + 1
    add 16,d0
    mov d0,(a2)
    add T_MYSET,d3
    movhu d3,(4,a2)
    clr d0
    movbu d0,(9,a2)
7:  mov 1,d0                     # myset_screen: open
    clr d1
    call SLOG,[d2,d3,a2,a3],20
    movm (sp),[other]
    ret [d2,d3,a2,a3],20

# STEP: in place of `movbu (a3),d1; mov d3,d0; extbu d0; cmp d1,d0; beq 0x7EDFDCB1` in the arrow handler 0x7EDFDBD2
# (a2 = the screen, a3 = a2 + 16 holds the entry under the cursor, d3 = the entry the key goes to, a1 = the key:
# 0 up, 1 down, 2 left, 3 right). The stock iAUTO record goes to itself for up and down, so these keys did nothing
# there. On a Myset entry they now step to the saved Myset before or after it.
STEP:
    movbu (a3),d1
    mov d3,d0
    extbu d0
    cmp d1,d0
    beq 1f
    jmp s_7edfdc7d               # another entry: the stock move
1:  cmp 3,d1
    bne 8f
    cmp 1,a1
    bhi 8f
    mov E1,a0
    mov (a0),d0
    cmp 16,d0
    bcs 8f
    mov a1,d0
    call MSTEP,[d2,d3,a2,a3],24
8:  jmp s_7edfdcb1               # the handler's end, as the stock `beq`

# MSTEP: d0 = 0 (up: the saved Myset before) or 1 (down: the one after); a2 = the screen.
MSTEP:
    mov a2,a3
    mov E1,a2
    mov (a2),d3
    add -16,d3
    mov 1,d2
    cmp 0,d0
    bne 1f
    mov 3,d2
1:  mov 3,d0
    mov d0,(4,sp)                # at most three other Mysets
2:  add d2,d3
    and 3,d3
    mov d3,d0
    add SAVED,d0
    call s_7e67f822,[],4
    cmp 1,d0
    beq 3f
    mov (4,sp),d0
    add -1,d0
    mov d0,(4,sp)
    bne 2b
    bra 9f                       # no other Myset is saved: nothing changes
3:  mov d3,d0
    add 16,d0
    mov d0,(a2)
    add T_MYSET,d3
    movhu d3,(4,a2)
    mov a3,a0
    call s_7edfdb2e,[d2,d3,a2,a3],24   # the screen's own update: the entry's picture and text
    mov 0x302,d0                 # myset_screen: step, cursor on entry 3
    clr d1
    call SLOG,[d2,d3,a2,a3],20
9:  ret [d2,d3,a2,a3],24

# CHOOSE: in place of `mov (a0),a1; mov d2,d0; mov (116,a1),a1; calls (a1)` (OK on an entry of the table path,
# 0x7EDFDD6F): now `mov d2,d0; call CHOOSE`. a0 = CameraCommon, d0 = the API mode, a2 = the screen.
CHOOSE:
    call CHLOG,[d2,d3,a2,a3],20
    mov (a0),a1
    mov (116,a1),a1
    calls (a1)                   # setModeDialState, as stock
    ret [],4
CHLOG:
    movm [other],(sp)
    mov d0,d1                    # the mode chosen
    movbu (16,a2),d0
    asl 8,d0
    or 3,d0                      # myset_screen: choice, the entry under the cursor
    call SLOG,[d2,d3,a2,a3],20
    movm (sp),[other]
    ret [d2,d3,a2,a3],20

# SLOG: one myset_screen record. d0 = kind | entry << 8; d1 = the mode chosen (0: E1's). arg0 = kind | entry << 8 |
# mode << 16 | row << 24; arg1 = E1's text | E1's picture << 16.
SLOG:
    movbu (LOGON),d2
    cmp 2,d2
    beq 9f
    mov d0,d2
    mov d1,d3
    mov E1,a2
    cmp 0,d3
    bne 1f
    mov (a2),d3
1:  mov ROW,d0
    call s_7e67f822,[],4
    asl 24,d0
    asl 16,d3
    or d3,d0
    or d2,d0
    mov d0,d1
    movhu (6,a2),d0
    asl 16,d0
    movhu (4,a2),d3
    or d3,d0
    mov d0,a0
    mov EV_SCREEN,d0
    call log_put,[],0
9:  ret [d2,d3,a2,a3],20

# FIXE: FIXA (base build) found no button set to the Myset that is on (frame [d2,d3],12). With the row On the mode
# screen offers the Mysets, so the Myset stays; with it Off, FIXA's own way on: PREV, then FIXB.
FIXE:
    mov ROW,d0
    call s_7e67f822,[],4
    cmp 1,d0
    bne 1f
    ret [d2,d3],12
1:  call PREV,[],4
    mov d0,d2
    jmp FIXB

# VROWS: in place of ROWS's first instruction `mov IDS,a2` (myset-log). It runs in ROWS's frame ([d2,d3,a2,a3],28;
# d2 = the store) and writes three records from one store: myset_rows (as before), myset_vals and myset_vals2.
VROWS:
    mov L0,a2
    call RB,[d2,d3,a2,a3],28
    mov L1,a2
    call RB,[d2,d3,a2,a3],28
    mov L2,a2
    call RB,[d2,d3,a2,a3],28
    ret [d2,d3,a2,a3],28

# RB: one record. a2 = {event, up to 7 setting ids, 0}; d2 = the store: 0 the user values (GetUser), 1 the active
# values (GetInfo), 16 + b the bank b. (4,sp)..(10,sp) the values (low byte), (11,sp) the store.
RB:
    movhu (a2),d3
    add 2,a2
    mov sp,a3
    inc4 a3
    clr d0
    mov d0,(a3)
    mov d0,(4,a3)
    movbu d2,(7,a3)
1:  movhu (a2),d0
    cmp 0,d0
    beq 5f
    add 2,a2
    and 0x7fff,d0                # 0x8000: the value takes two bytes
    cmp 1,d2
    beq 3f
    bhi 4f
    call s_7e67fc52,[],4         # GetUser(id)
    bra 2f
3:  call s_7e67f822,[],4         # GetInfo(id)
    bra 2f
4:  mov d2,d1
    and 15,d1
    mov 0,a0
    call s_7e67fbcc,[d2,d3],12   # the bank's value (id, bank, plane 0)
2:  movbu d0,(a3)
    inc a3
    movhu (-2,a2),d1
    and 0x8000,d1
    beq 1b
    lsr 8,d0
    movbu d0,(a3)
    inc a3
    bra 1b
5:  mov (4,sp),d1
    mov (8,sp),a0
    mov d3,d0
    call log_put,[],0
    ret [d2,d3,a2,a3],28

    .balign 2                    # the lists are read with movhu
L0: .short EV_ROWS, 458, 653, 593, 402, 621, 451, 660, 0      # myset-log's list, unchanged
L1: .short EV_VALS, 43, 111, 623, 9, 85, 384, 385, 0         # shooting mode, Picture Mode, ART entry, WB, AF target,
                                                             # highlight, shadow
L2: .short EV_VALS2, 0x8002, 39, 91, 132, 133, 24, 0         # exposure compensation (two bytes); WB shift: 39, 91
                                                             # A, 132, 133 G (of Auto WB and of the WB in use; I);
                                                             # the exposure mode in use
    .balign 4
KIDS114:                         # panel 114 (Button Function): its child list with the row's entry (list 652,
    .long 184, 47, 186, 48, 187, 53, 188, 51, 602, 158, 605, 56, 652, ROW, 0, 0   # setting 442) before the end

# ---------------------------------------------------------------------------------------------------------------
# In place
.section .sopen,"ax"             # 0x7EDFDA58, the open routine
    call OPEN,[],4
.section .sstep,"ax"             # 0x7EDFDC76, the arrow handler, 7 bytes
    jmp STEP
    nop
    nop
.section .schoose,"ax"           # 0x7EDFDD6F, the OK handler, 8 bytes
    mov d2,d0
    call CHOOSE,[],4
.section .sfixa,"ax"             # 0x7EBF2F5C, FIXA: `call PREV,[],4` (5 bytes)
    jmp FIXE
.section .srows,"ax"             # 0x7ECE6519, ROWS: `mov IDS,a2` (6 bytes)
    jmp VROWS
    nop
