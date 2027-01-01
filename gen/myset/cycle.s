# Myset Cycle, the Fn Function entry of GitHub issue 99 (experiments/2026-12-14-myset-cycle/NOTES.md). mkspec_cycle.py
# places the code in a string pool of segment 1 that nothing reads, and gives CODE, EV_CYCLE, the stock addresses
# (s_*) and the addresses of the shipped Myset code (SET, PREV: myset-button-2; M_PRESS, MLOG: myset-log-2, where
# console-restore moved them).
# The mode dial state is the API value: 9-12 = P, A, S, M; 16-19 = Myset1-4.
# Frame rule: `call X,[regs],N` keeps the return address at the caller's (0,sp); a routine that calls another needs
# N = 4 x registers + 4 or more.

.equ SAVED,    1004            # settings 1004-1007: 1 when Myset1-4 holds settings
.equ MOVIE,    0x605B03D0      # MOV_TASK's state: 0-4 idle and live view, 5 a movie starts, 6 it records, 10 and 11 it ends
                               # (camera, cli/src/epm2mod/cammovie.py; stock 0x7E4C94C1 reads it too)
.equ MYSET1,   2263            # the function code of Myset1: its start checks are the ones Myset Cycle runs

.section .x,"ax"
# CYC: the Fn dispatcher's table entry of CODE. It runs in the dispatcher's frame, as LATCH does: d0 = 1 while the key
# is down, d3 = the code, a2 = the GUI state, a3 = the key event. A step jumps to LATCH's SET with d2 = the state and
# (4,sp) = the code: SET sets the state, runs the firmware's mode-dial-change handling and marks the function active.
CYC:
    cmp 1,d0
    bne 9f
    mov d3,d0
    call s_7ecd7f6f,[d2,d3],12   # 1 while this function is marked active: this press was handled already
    cmp 1,d0
    beq 9f
    mov d3,(4,sp)                # the code, for SET's MARK
    clr d2
    # The GUI's recording states give Fn another dispatcher, which does not know CODE. But the GUI enters them only when
    # the movie runs, up to half a second after the press of the movie button.
    mov 7,d1                     # outcome 7: a movie starts, records or ends
    mov (MOVIE),d0
    cmp 4,d0
    bhi 8f
    mov MYSET1,d0                # the dispatcher has no start checks for CODE: run Myset1's, as a press of Myset1 would
    call s_7ecd167f,[d2,d3],20
    mov 6,d1                     # outcome 6: refused by the start checks
    cmp 0,d0
    beq 8f
    call s_7e99d2dd,[],4         # CameraCommon
    mov (a0),a1
    mov (68,a1),a1
    calls (a1)                   # getModeDialState
    mov d0,d3                    # d3 = the state now
    add -9,d0
    cmp 3,d0
    bls 2f                       # P, A, S, M: look from Myset1 (d2 = 0)
    mov d3,d2
    add -15,d2                   # Myset n (state 15 + n): look from the Myset after it
    mov d2,d0
    add -1,d0
    cmp 3,d0
    bls 2f
    clr d2
    mov 5,d1                     # outcome 5: iAUTO, ART, SCN, movie
    bra 8f
2:  cmp 4,d2
    bcc 4f
    mov SAVED,d0
    add d2,d0
    call s_7e67f822,[],4         # GetInfo: 1 when this Myset holds settings
    cmp 1,d0
    beq 3f
    inc d2                       # not saved: skip it
    bra 2b
3:  add 16,d2                    # the next saved Myset
    mov 1,d1                     # outcome 1: into a Myset from P, A, S, M
    cmp 16,d3
    bcs 7f
    mov 2,d1                     # outcome 2: on to the next Myset
    bra 7f
4:  clr d2
    mov 4,d1                     # outcome 4: no saved Myset, from P, A, S, M
    cmp 16,d3
    bcs 8f
    call PREV,[],4               # after the last saved Myset: the shooting mode from before (9-12)
    mov d0,d2
    mov 3,d1                     # outcome 3: back to the mode from before
7:  call LOGC,[],4
    jmp SET
8:  call LOGC,[],4
9:  ret [d2,d3,a2,a3],24

# GATE: the dispatcher's table entry of the codes of Myset1-4, before M_PRESS (myset-log-2) in the same frame. Their press
# is refused while a movie starts, records or ends, as CYC's is.
GATE:
    cmp 1,d0
    bne 1f
    mov (MOVIE),d1
    cmp 4,d1
    bls 1f
    mov d3,d2
    add -2247,d2                 # the record's target: the state of the Myset that was refused (16-19)
    mov 7,d1
    bra 8b
1:  jmp M_PRESS

# LOGC: one myset_cycle record. d1 = outcome, d2 = the state it sets (0: none), a3 = the key event. d0, d1, a0 change.
LOGC:
    mov d2,d0
    asl 8,d0
    or d0,d1
    mov (a3),d0
    asl 24,d0
    or d0,d1                     # arg1 = outcome | target << 8 | key << 24
    mov EV_CYCLE,d0
    mov 1,a0                     # the event alone: myset_mode and its rows follow the mode change
    call MLOG,[d2,d3,a2,a3],20   # arg0 = the mode dial state | the state at the Myset record before << 8
    ret [],4

# FIXG: in place of FIXA's call of the GUI's setting getter (myset-button-2's check that leaves a Myset no button
# holds). d0 = the button's setting id, d3 = the function code of the Myset that is on. A button set to Myset Cycle
# holds every Myset: it answers d3.
FIXG:
    call s_7ecd3975,[d2,a2],24
    cmp CODE,d0
    bne 1f
    mov d3,d0
1:  ret [],4

# FIXA, in place: `call 0x7ECD3975,[d2,a2],24` -> `call FIXG,[],4`
.section .sfix,"ax"
    call FIXG,[],4
