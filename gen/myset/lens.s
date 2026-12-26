# Link a Myset to a lens (GitHub issue 187). The comments name the transitions of section 2 of
# experiments/2026-12-26-lens-myset/NOTES.md by their IDs, without the prefix lens_mysets/. mkspec_lens.py places the
# sections and gives EV_LENS, EV_LINK, OLDFIX (what the base build calls at the mode handler's FIX site), OLDFIXE (what
# FIXA jumps to when no button holds the Myset), log_put and the texts' ids.
# Frame rule: `call X,[regs],N` keeps the return address at the caller's (0,sp); a routine that calls another needs
# N = 4 x registers + 4 or more.

.equ LOGON,    0xbe4fd042      # u8: 2 = the Debug Log row is Off (gen/log-menu/mkspec_log.py)
.equ REASON,   0x602b4ad4      # why the mode handler runs: 1 start, 3 the lens event
.equ PRESENT,  0x604f651e      # u16: a lens is attached and answers
.equ LENSID,   0x604f67b0      # the lens model: maker, sub-type and model bytes, as exiftool's LensType
.equ FOCAL,    0x604f67dc      # u16 widest, u16 longest focal length in mm
.equ LANGTAB,  0xbff3d000      # the loaded language: address of its text pointers
.equ ROW,      37              # Mysets by Lens (u8, default 0, in the full reset list): 1 = On
.equ SAVED,    1004            # settings 1004-1007: 1 when Myset1-4 holds settings
.equ T_SET,    610             # "Set"

# The store, in the settings memory's unused tail, after the look pack's areas. The camera saves it with the settings.
# Zeros mean: no link, no last lens.
.equ ST,       0x60404400      # 4 links of 8 B {u32 lens model, u16 widest, u16 longest}
.equ LAST,     32              # u32: the last lens; 0 also while a lens waits for P, A, S or M
.equ HELD,     36              # u32: the Myset (16-19) that a lens switched on and that is still on, else 0

.section .x,"ax"
SEEN:                            # the lens acted on in this session: 1 = none since the start, 0 = none now or not yet
    .long 1

# LENS: in place of the base build's check in the mode handler 0x7ECD5270, which runs at the start, at each return to
# live view and at the lens event. The lens rule first, then the check.
LENS:
    call TICK,[d2,d3,a2,a3],24
    jmp OLDFIX

# TICK: the lens rule. d3 = the mode dial state (9-12 P, A, S, M; 16-19 Myset1-4), d2 = the lens attached or 0.
TICK:
    call s_7e99d2dd,[],4         # CameraCommon
    mov (a0),a1
    mov (68,a1),a1
    calls (a1)                   # getModeDialState
    mov d0,d3
    mov ST,a2
    mov (HELD,a2),d0
    cmp d3,d0
    beq 1f
    clr d0                       # I left the lens's Myset (leave-on-mode-screen, leave-by-button, choose-other-myset)
    mov d0,(HELD,a2)
1:  call LENSNOW,[],4
    mov d0,d2
    mov (SEEN),d1
    cmp 0,d2
    bne 3f
    mov 8,d0                     # no lens yet since the start (start-no-lens-then-same, start-no-lens-then-other follow)
    cmp 1,d1
    beq 8f
    cmp 0,d1
    beq 9f
    clr d0
    mov d0,(SEEN)
    mov 7,d0                     # the lens was taken off
    bra 8f
3:  cmp d1,d2
    beq 9f
    mov ROW,d0
    call s_7e67f822,[],4         # GetInfo
    cmp 1,d0
    beq 4f
    clr d0                       # Off (attach-row-off). Switched On later, the lens counts as just attached (row-on-attached-lens)
    mov d0,(SEEN)
    mov (LAST,a2),d0
    cmp d2,d0
    beq 9f
    mov d2,(LAST,a2)
    mov 6,d0
    bra 8f
4:  mov (SEEN),d1
    cmp 1,d1
    bne 5f
    mov (LAST,a2),d0
    cmp d2,d0
    bne 5f
    mov d2,(SEEN)                # the lens from power-off (start-same-lens, start-no-lens-then-same)
    mov 1,d0
    bra 8f
5:  mov d3,d0                    # only P, A, S, M, or a Myset that is on (attach-in-other-mode, attach-in-movie-mode)
    add -9,d0
    cmp 3,d0
    bls 6f
    add -7,d0
    cmp 3,d0
    bls 6f
    mov (LAST,a2),d0
    cmp 0,d0
    beq 9f
    clr d0
    mov d0,(LAST,a2)
    mov 5,d0                     # waits
    bra 8f
6:  mov d2,(SEEN)
    mov d2,(LAST,a2)
    mov a2,a0
    mov 0,a3
7:  mov (a0),d0
    cmp d2,d0
    beq 71f
    add 8,a0
    inc a3
    cmp 4,a3
    bne 7b
72: mov 2,d0                     # no link (attach-unlinked, start-other-unlinked): nothing changes
    bra 8f
71: mov a3,d0
    add SAVED,d0
    call s_7e67f822,[],4
    cmp 1,d0
    bne 72b
    add 16,a3
    mov a3,d0
    cmp d3,d0
    mov 4,d0                     # already on: my changes stay (attach-already-on)
    beq 8f
    mov a3,(HELD,a2)
    call s_7ecd363d,[],0         # the GUI's flag "the mode dial state changed": the handler goes on and changes the mode
    call s_7e99d2dd,[],4
    mov (a0),a1
    mov a3,d0
    mov (116,a1),a1
    calls (a1)                   # setModeDialState
    mov 3,d0
8:  movbu (LOGON),d1
    cmp 2,d1
    beq 9f
    asl 8,d3
    or d3,d0
    mov (HELD,a2),d1
    asl 16,d1
    or d1,d0
    movbu (REASON),d1
    asl 24,d1
    or d1,d0
    mov d0,a0
    mov d2,d1
    mov EV_LENS,d0
    call log_put,[],0
9:  ret [d2,d3,a2,a3],24

# LENSNOW: d0 = the attached lens's model, 0 for none (or one with no contacts).
LENSNOW:
    movhu (PRESENT),d0
    cmp 0,d0
    beq 1f
    mov (LENSID),d0
1:  ret [],4

# FIXL: FIXA found no button set to the Myset that is on (d3 = its mode dial state + 2247; frame [d2,d3],12). A Myset
# that a lens switched on stays.
FIXL:
    mov (ST+HELD),d0
    add 2247,d0
    cmp d3,d0
    bne 1f
    ret [d2,d3],12
1:  jmp OLDFIXE

# ACT: OK on the Set / Reset / Link Lens page (d2 = the Myset 0-3, d1 = the entry; frame [d2],8).
ACT:
    mov d1,d0
    call LINKS,[d2,d3,a2,a3],24
    cmp 0,d0
    bne 1f
    jmp s_7eded377               # stock: Set
1:  cmp 1,d0
    bne 2f
    jmp s_7eded386               # stock: Reset
2:  jmp s_7eded395

# LINKS: what the entry d0 does to the link of Myset d2. Returns d0 = the entry. a3 = the Myset's link.
LINKS:
    mov d0,d3
    mov d2,d0
    asl 3,d0
    add ST,d0
    mov d0,a3
    cmp 0,d3
    bne 1f
    mov d2,d0                    # Set: a saved Myset keeps its link (set-keeps-link). A link left by Reset, Full goes (reset-full)
    add SAVED,d0
    call s_7e67f822,[],4
    cmp 1,d0
    beq 9f
    clr d0
    mov d0,(a3)
    bra 9f
1:  call LENSNOW,[],4
    mov (a3),d1
    cmp 1,d3
    beq 5f                       # Reset removes the link (reset-removes-link)
    cmp 0,d0
    mov 4,a2                     # refused: the lens was taken off while the page was open
    beq 8f
    cmp d1,d0
    beq 5f
    mov ST,a0                    # Link Lens: a link of this lens elsewhere moves (link-moves)
    mov 4,d1
2:  mov (a0),a1
    cmp a1,d0
    bne 3f
    mov 0,a1
    mov a1,(a0)
3:  add 8,a0
    add -1,d1
    bne 2b
    mov d0,(a3)                  # (link-replaces)
    mov (FOCAL),d1
    mov d1,(4,a3)
    clr d0                       # the lens counts as just attached: its Myset switches on in live view (link-attached-lens)
    mov d0,(SEEN)
    mov d0,(ST+LAST)
    mov ROW,d0
    mov 1,d1
    call s_7ee01d4e,[d2,d3,a2],32   # the GUI's setting setter: Mysets by Lens On (link)
    mov 1,a2
    bra 8f
5:  clr d0
    mov d0,(a3)
    mov 2,a2                     # Unlink Lens (unlink-while-on)
    cmp 1,d3
    bne 8f
    cmp 0,d1
    beq 9f
    mov 3,a2                     # Reset
8:  movbu (LOGON),d0
    cmp 2,d0
    beq 9f
    mov d2,d1
    asl 8,d1
    mov a2,d0
    or d0,d1
    mov d1,a0
    mov (LENSID),d1
    mov EV_LINK,d0
    call log_put,[],0
9:  mov d3,d0
    ret [d2,d3,a2,a3],24

.section .y,"ax"
# ITEMS: in place of 0x7EDC8F19 (which entries can be chosen) for the pages of Myset1-4, lists 96-99; a0 = the page:
# (92) = the third entry's state, 0 = left out; (168) = the list. Link Lens needs a saved Myset and a lens.
ITEMS:
    movm [d2,d3,a2,a3],(sp)
    add -4,sp
    mov a0,a2
    clr d3
    movhu (168,a2),d2
    add -96,d2
    mov d2,d0
    add SAVED,d0
    call s_7e67f822,[],4
    cmp 1,d0
    bne 2f
    call LENSNOW,[],4
    cmp 0,d0
    beq 2f
    mov 1,d3
    asl 3,d2
    mov d2,a0
    mov (ST,a0),d1
    mov T_LINK,d2
    cmp d1,d0
    bne 1f
    mov T_UNLINK,d2
1:  mov ITEM3,a0
    movhu d2,(4,a0)
    add 2,d2                     # its help text
    movhu d2,(a0)
2:  mov d3,d0
    movhu d0,(92,a2)
    ret [d2,d3,a2,a3],20

# VALUE: in place of the sub-item page's `call 0x7EE01D38,[d2,a2],12`, the read of a row's setting (d0 = its id, a0 =
# where the value goes). For the rows Myset1-4 it first writes the row's value text: "Set", or "Set 17mm" with a link.
VALUE:
    mov d0,d2
    mov a0,a2
    mov d0,d3
    add -1000,d3
    cmp 3,d3
    bhi 1f
    call SETTEXT,[d2,d3,a2,a3],24
1:  mov d2,d0
    mov a2,a0
    call s_7ee01d38,[d2,a2],12
    ret [d2,d3,a2,a3],24

# SETTEXT: the text of Myset d3's row: the language's own "Set" (at most 14 characters), then the focal length. The field
# holds about 14 characters, so with a word of more than 4 (as in German) a linked Myset shows the focal length alone.
SETTEXT:
    mov d3,d0
    mov 52,d1
    mulu d1,d0
    mov BUF,a2
    add d0,a2
    mov a2,d2
    mov (LANGTAB),a0
    mov (4*T_SET,a0),a0
    mov 14,d1
1:  movhu (a0),d0
    cmp 0,d0
    beq 2f
    movhu d0,(a2)
    add 2,a0
    add 2,a2
    add -1,d1
    bne 1b
2:  asl 3,d3
    mov ST,a3
    add d3,a3
    mov (a3),d0
    cmp 0,d0
    beq 9f
    movhu (4,a3),d3
    cmp 0,d3
    beq 9f
    cmp 10,d1
    bge 4f
    mov d2,a2
    bra 5f
4:  mov 32,d0
    movhu d0,(a2)
    add 2,a2
5:  mov d3,d0
    call NUM,[d2,d3],12
    movhu (6,a3),d0
    cmp d3,d0
    beq 3f
    mov 45,d1                    # "-"
    movhu d1,(a2)
    add 2,a2
    call NUM,[d2,d3],12
3:  mov 109,d0                   # "mm"
    movhu d0,(a2)
    movhu d0,(2,a2)
    add 4,a2
9:  clr d0
    movhu d0,(a2)
    ret [d2,d3,a2,a3],24

# NUM: writes d0 (below 1000) in decimal at a2, which moves on.
NUM:
    mov 100,d1
    clr d2
1:  ext d0
    div d1,d0                    # d0 = the digit, mdr = the rest
    cmp 0,d0
    bne 2f
    cmp 0,d2
    bne 2f
    cmp 1,d1
    bne 3f
2:  mov 1,d2
    add 48,d0
    movhu d0,(a2)
    add 2,a2
3:  mov mdr,d3
    mov d1,d0
    ext d0
    mov 10,d1
    div d1,d0                    # the next place: 100, 10, 1, end
    mov d0,d1
    mov d3,d0
    cmp 0,d1
    bne 1b
    ret [d2,d3],12

# ROWNO: in the Reset/Myset page's opening code, panel 9: the index of the row (0-5) from the index of the page left
# (0-5 the row's own page, 6-11 its Yes / No page). Stock: 5 rows. a3 = the index.
ROWNO:
    movhu (a3),d0
    cmp 5,d0
    bls 1f
    add -6,d0
    movhu d0,(a3)
1:  jmp s_7ede2089

# The call sites
.section .slens,"ax"
    call LENS,[d2,d3],12
.section .sfixl,"ax"
    jmp FIXL
.section .sact,"ax"
    jmp ACT
.section .svalue,"ax"
    call VALUE,[d2,d3,a2,a3],24
.section .srowno,"ax"
    jmp ROWNO
