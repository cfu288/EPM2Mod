# Link a Myset to a lens (GitHub issue 187). The comments name the transitions of section 2 of
# experiments/2026-12-26-lens-myset/NOTES.md by their IDs, without the prefix lens_mysets/. mkspec_lens.py places the
# sections and gives EV_LENS, EV_LINK, EV_REPORT, OLDFIX (what the base build calls at the mode handler's FIX site), OLDFIXE (what
# FIXA jumps to when no button holds the Myset), log_put and the texts' ids.
# Frame rule: `call X,[regs],N` keeps the return address at the caller's (0,sp); a routine that calls another needs
# N = 4 x registers + 4 or more.

.equ LOGON,    0xbe4fd042      # u8: 2 = the Debug Log row is Off (gen/log-menu/mkspec_log.py)
.equ GUISTATE, 0xbe4fd096      # u16: the GUI state (gen/card-runner/runner.s, LAST)
.equ REASON,   0x602b4ad4      # why the mode handler runs: 1 start, 3 the lens event
# The lens driver writes the model and the focal lengths from one packet, and sets PRESENT to 1 at the end of the lens's
# start (0x7E51CBE7, the only place). When the lens goes (0x7E5323CF) it clears MOUNTED, sends the lens event, and then clears
# PRESENT, so the event can be taken while PRESENT is still 1. The rest of the data goes last.
.equ PRESENT,  0x604f651e      # u16: a lens is attached and its start is done
.equ MOUNTED,  0x604f9502      # u16: the mount's switch: 1 = a lens is in it. Stock reports "no lens" (33) while it is 0 (0x7E522647)
.equ LENSID,   0x604f67b0      # the lens model: maker (2 bytes), model, sub-model. The firmware's own lens tables use these four
.equ FOCAL,    0x604f67dc      # u16 widest, u16 longest focal length in mm
.equ LENS_EVT, 0x04060060      # the app event that the lens driver sends when a lens comes or goes
.equ LANGTAB,  0xbff3d000      # the loaded language: address of its text pointers
.equ ROW,      37              # Mysets by Lens (u8, default 0, in the full reset list): 1 = On
.equ SAVED,    1004            # settings 1004-1007: 1 when Myset1-4 holds settings
.equ T_SET,    610             # "Set"

# The store, in the settings memory's unused tail, after the look pack's areas. The camera saves it with the settings.
# Without the signature its bytes mean nothing: no link, no last lens, no Myset held.
.equ ST,       0x60404400      # 4 links of 8 B {u32 lens model, u16 widest, u16 longest}
.equ LAST,     32              # u32: the last lens the rule acted on; 0 none; WAITS = the next lens counts as just attached
.equ HELD,     36              # u32: the Myset (16-19) that a lens switched on and that is still on, else 0
.equ SIGN,     40              # u32: MAGIC
.equ MAGIC,    0x314e4c4d      # "MLN1", the layout above
.equ WAITS,    -1
.equ UNKNOWN,  -1              # SEEN: no lens since the start
.equ OFF,      -2              # SEEN: the row was Off; the next lens counts as just attached

.section .x,"ax"
SEEN:                            # the lens the rule acted on in this session; 0 = the next lens counts as just attached
    .long UNKNOWN
SHOWN:                           # the lens for which the page of a Myset shows Link Lens or Unlink Lens
    .long 0
SPARE:                           # stands for the store while it has no signature: no link was ever made (store-not-signed)
    .space SIGN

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
    mov (SIGN,a2),d0
    cmp MAGIC,d0
    beq 0f
    mov SPARE,a2
0:  mov (HELD,a2),d0
    cmp 0,d0
    beq 1f
    cmp d3,d0
    beq 1f
    clr d0                       # I left the lens's Myset (leave-on-mode-screen, leave-by-button, choose-other-myset)
    mov d0,(HELD,a2)
1:  mov ROW,d0
    call s_7e67f822,[],4         # GetInfo
    cmp 1,d0
    beq 2f
    mov OFF,d0                   # Off: nothing is written to the store or the log (attach-row-off, row-off-neutral)
    mov d0,(SEEN)
    bra 9f
2:  call LENSNOW,[],4
    mov d0,d2
    mov (SEEN),d1
    cmp 0,d2
    bne 4f
    mov 8,d0                     # no lens since the start (start-no-lens-then-same, start-no-lens-then-other follow)
    cmp UNKNOWN,d1
    beq 8f
    clr d0
    mov d0,(SEEN)
    mov 7,d0                     # no lens now
    bra 8f
4:  clr d0                       # nothing new
    cmp d1,d2
    beq 8f
    cmp UNKNOWN,d1
    bne 5f
    mov (LAST,a2),d0
    cmp d2,d0
    bne 5f
    mov d2,(SEEN)                # the lens from power-off (start-same-lens, start-no-lens-then-same)
    mov 1,d0
    bra 8f
5:  movhu (GUISTATE),d0          # not between two shots of an interval shooting (attach-in-interval)
    add -0x5b01,d0
    cmp 3,d0
    bls 51f
    mov d3,d0                    # only P, A, S, M, or a Myset that is on (attach-in-other-mode, attach-in-movie-mode)
    add -9,d0
    cmp 3,d0
    bls 6f
    add -7,d0
    cmp 3,d0
    bls 6f
51: call FORGET,[],4             # waits: the lens that is on at the next run counts (swaps-while-waiting, off-while-waiting)
    mov 5,d0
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
    mov a3,(HELD,a2)             # also when it is on already: after a restart with no power-off HELD can be 0
    mov a3,d0
    cmp d3,d0
    mov 4,d0                     # already on: my changes stay (attach-already-on)
    beq 8f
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

# LENSNOW: d0 = the attached lens's model, 0 for none (or one with no contacts), and then a0 = its focal lengths. Changes
# d0, d1 and a0 only.
LENSNOW:
    movhu (PRESENT),d0
    cmp 0,d0
    beq 1f
    mov (LENSID),d1
    mov (FOCAL),a0
    movhu (MOUNTED),d0           # still there: what was read is this lens's
    cmp 0,d0
    beq 1f
    movhu (PRESENT),d0
    cmp 0,d0
    beq 1f
    mov d1,d0
1:  ret [],4

# FIXL: FIXA found no button set to the Myset that is on (d3 = its mode dial state + 2247; frame [d2,d3],12). A Myset
# that a lens switched on stays, also with the row Off (row-off-while-on).
FIXL:
    mov ST,a0
    mov (SIGN,a0),d0
    cmp MAGIC,d0
    bne 1f
    mov (HELD,a0),d0
    add 2247,d0
    cmp d3,d0
    bne 1f
    ret [d2,d3],12
1:  jmp OLDFIXE

# OPEN: an empty, signed store.
OPEN:
    call WIPE,[],4
    mov MAGIC,d0
    mov d0,(ST+SIGN)
    ret [],4

# WIPE: the store's bytes are 0. The signature goes first.
WIPE:
    mov ST+SIGN,a0
    mov 11,d1
    clr d0
1:  mov d0,(a0)
    add -4,a0
    add -1,d1
    bne 1b
    ret [],4

# FORGET: the lens that is on counts as just attached at the next run of the rule, also after a restart.
FORGET:
    clr d0
    mov d0,(SEEN)
    mov ST,a0
    mov (SIGN,a0),d0
    cmp MAGIC,d0
    bne 1f
    mov WAITS,d0
    mov d0,(LAST,a0)
1:  ret [],4

# CAME: a lens came or went (REPORT, with the row On). The mode handler does not run in a menu, a movie or playback, so a
# lens that goes, or another one that comes, is kept here (reattach-outside-live-view). One that comes counts as just
# attached also when I switch the camera off there (off-in-playback). One that only goes changes nothing in the
# store: a power-off can take the lens away too, and the next start must find the same lens (start-same-lens).
# GUI states below 0x3000 are power off, sleep (0x2002) and the way back (0x0002, 0x100x): when the lens goes there,
# the wake works as a start (wake-same-lens, wake-other-lens).
CAME:
    call LENSNOW,[],4
    movhu (GUISTATE),d1
    lsr 12,d1
    cmp 2,d1
    bhi 1f
    cmp 0,d0
    bne 9f
    mov UNKNOWN,d0
    bra 2f
1:  mov (SEEN),d1
    cmp UNKNOWN,d1
    beq 9f
    cmp d1,d0
    beq 9f
    cmp 0,d0
    beq 2f
    call FORGET,[],4
    bra 9f
2:  mov d0,(SEEN)
9:  ret [],4

.section .z,"ax"
# RESET: in the app's Reset, Full (0x7E9E7C53), in place of its call of the settings reset 0x7E6FCF87, which answers 1
# when it did nothing. After a reset the store is empty (reset-full).
RESET:
    call s_7e6fcf87,[d2],8
    cmp 0,d0
    bne 1f
    call WIPE,[],4
    clr d0
1:  ret [d2],8

# REPORT: in the app event task (0x7E96DD58), in place of its call of the filter 0x7E96DB39 with a0 = a3 and
# a1 = d3 = the event {code, value}.
# With the row On the lens event goes to CAME and to the log. GUI states 0x1000 to 0x2FFF are a start, a power-off and sleep:
# any event there makes the wake work as a start, because the driver sends no lens event for a lens that it finds gone
# when it starts again (0x7E53245A; wake-same-lens, wake-other-lens).
REPORT:
    mov a3,a0
    mov d3,a1
    call s_7e96db39,[a2],8
    mov d0,a2
    movhu (GUISTATE),d0
    lsr 12,d0
    add -1,d0
    cmp 1,d0
    bhi 1f
    mov UNKNOWN,d0
    mov d0,(SEEN)
1:
    mov d3,a0
    mov (a0),d0
    cmp LENS_EVT,d0
    bne 9f
    mov ROW,d0
    call s_7e67f822,[],4
    cmp 1,d0
    bne 9f
    call CAME,[],4
    movbu (LOGON),d1
    cmp 2,d1
    beq 9f
    movhu (MOUNTED),d0
    asl 8,d0
    movhu (PRESENT),d1
    or d1,d0
    asl 16,d0
    movhu (LENSID+4),d1
    or d1,d0
    mov d0,a0
    mov (LENSID),d1
    mov EV_REPORT,d0
    call log_put,[],0
9:  mov a2,d0
    ret [a2],8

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
    cmp 2,d3
    beq 2f
    mov (ST+SIGN),d0
    cmp MAGIC,d0
    bne 9f
    mov (a3),d1
    cmp 0,d1
    beq 9f
    mov 3,a2                     # Reset removes the link (reset-removes-link)
    cmp 1,d3
    beq 5f
    mov d2,d0                    # Set: a saved Myset keeps its link (set-keeps-link), and one with no data has none
    add SAVED,d0
    call s_7e67f822,[],4
    cmp 1,d0
    beq 9f
    bra 5f
2:  call LENSNOW,[],4
    mov a0,a2
    mov (SHOWN),d1
    cmp d1,d0
    beq 21f
    mov 4,a2                     # refused: another lens, or none, since the page opened (swap-on-page)
    bra 8f
21: movhu (ITEM3+4),d1
    cmp T_UNLINK,d1
    bne 22f
    mov 2,a2                     # Unlink Lens (unlink-while-on)
5:  clr d0
    mov d0,(a3)
    bra 7f
22: mov (ST+SIGN),d1
    cmp MAGIC,d1
    beq 23f
    call OPEN,[],4
    mov (SHOWN),d0
23: mov ST,a0                    # Link Lens: a link of this lens elsewhere moves (link-moves)
    mov 4,d1
3:  mov (a0),a1
    cmp a1,d0
    bne 4f
    mov 0,a1
    mov a1,(a0)
4:  add 8,a0
    add -1,d1
    bne 3b
    mov d0,(a3)                  # (link-replaces)
    mov a2,(4,a3)
    call FORGET,[],4             # its Myset switches on in live view (link-attached-lens)
    mov ROW,d0
    mov 1,d1
    call s_7ee01d4e,[d2,d3,a2],32   # the GUI's setting setter: Mysets by Lens On (link)
    mov 1,a2
7:  call s_7e680272,[],48        # the settings memory goes to flash now: a restart over USB or a battery taken out does not
                                 # save it (restart-keeps-links)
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
# (92) = the third entry's state, 0 = left out; (168) = the list. It runs once, when the page opens. Link Lens needs a
# saved Myset and a lens.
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
    mov d0,(SHOWN)
    cmp 0,d0
    beq 2f
    mov 1,d3
    asl 3,d2
    mov d2,a0
    mov (ST,a0),d1
    mov T_LINK,d2
    cmp d1,d0
    bne 1f
    mov (ST+SIGN),d0
    cmp MAGIC,d0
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
# It draws the row Mysets by Lens before and after I change it: at On after Off the attached lens counts as just
# attached (row-on-attached-lens), also when I switch the camera off in the menu (start-after-row-on).
VALUE:
    mov d0,d2
    mov a0,a2
    mov d0,d3
    add -1000,d3
    cmp 3,d3
    bhi 1f
    call SETTEXT,[d2,d3,a2,a3],24
1:  cmp ROW,d2
    bne 2f
    mov ROW,d0
    call s_7e67f822,[],4
    cmp 1,d0
    beq 3f
    mov OFF,d0
    mov d0,(SEEN)
    bra 2f
3:  mov (SEEN),d0
    cmp OFF,d0
    bne 2f
    call FORGET,[],4
2:  mov d2,d0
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
2:  mov (ST+SIGN),d0
    cmp MAGIC,d0
    bne 9f
    asl 3,d3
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
.section .sreset,"ax"
    call RESET,[d2],8
.section .sreport,"ax"
    call REPORT,[a2],8
    nop
.section .srowno,"ax"
    jmp ROWNO
