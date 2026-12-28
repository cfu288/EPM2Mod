# Preset MF, part 2: it survives a power-off, a Myset and SCN, and Fn does nothing while interval shooting waits.
# gen/snap-focus/mkspec_keep.py fills the named fields. PRM, DRIVE and T_PMF are in snap.s.
#
# The mark (setting %(mark)d, which a power-off keeps) is 0 while Preset MF is off. Else it is the state of the mode dial where
# Preset MF went on, plus 0x80 when the camera was in MF before the press, plus 0x40 while the camera is away in SCN or in a
# Myset. Only a press of Fn sets it, so a camera in MF without a mark is the user's own MF, and nothing here touches it.
# Dial states: 1-4 P, A, S, M; 42 SCN; 53-56 Myset1-4.
.equ SB,     PST+104         # Preset MF's state (snap.s): +0 0 off, 1 or 2 on, 3 or 4 an error; +3 1: an error goes back to AF;
                             # +6 the mode dial's state that BACK saw last (snap.s leaves it alone)
.equ LOCKED, 0x605a5b50      # u8, 1: the firmware loads a mode's settings, and Set_CameraInfo writes nothing

.section .ka,"ax"
# KEEP(d0 = 1: may switch Preset MF on again): at each refresh of the live-view panel, before snap.s reads its state.
# On, and MF has ended or the mode is another one: Preset MF is off. In SCN and in a Myset the mark stays, with 0x40.
# Off with a mark, after SCN or a Myset (P, A, S and M count as one mode) or after a start: Preset MF goes on again.
# A mode change writes the dial, then locks the settings (LOCKED) and loads them, focus mode last. A refresh can come in the
# middle: KI and KS do nothing while the settings are locked, and BACK waits until two refreshes see the same dial (after a
# start one is enough).
KEEP:
    mov d0,a3
    mov %(mark)d,d0
    call 0x7e67f822,[],4         # Get_CameraInfo
    extbu d0
    mov d0,d2                    # d2 = the mark
    cmp 0,d2
    beq 9f
    mov 0x9954,d0                # d3 = the mode dial's state
    call PRM,[],4
    mov d0,d3
    mov SB,a2
    mov d2,d1
    and 0x3f,d1                  # d1 = the mark's dial state
    movbu (a2),d0
    cmp 0,d0
    beq BACK
    cmp 3,d0
    bcc 7f                       # an error: Preset MF is not on
    cmp d3,d1
    bne 5f
    call FOC,[d2],8
    cmp 3,d0
    beq 9f                       # still on
    cmp 1,d0
    bne 5f
    btst 0x80,d2
    bne 9f                       # still on, in the user's own MF
5:  clr d0
    movbu d0,(a2)
    mov d2,d1
    and 0x3f,d1
    cmp 53,d1
    bcc 7f                       # it was on in a Myset
    cmp 42,d3
    beq 6f
    cmp 53,d3
    bcs 7f
6:  movbu d3,(6,a2)
    or 0x40,d2
    mov %(mark)d,d0
    mov d2,d1
    call SETS,[d2,d3],12
    mov 2,d0
    bra 8f
7:
KEND:                            # Preset MF is off, and no longer waits for its mode
    clr d2
    mov %(mark)d,d0
    clr d1
    call SETS,[d2,d3],12
    mov 3,d0
8:  call LOGK,[d2,d3],12
9:  ret [d2,d3,a2,a3],20

BACK:
    cmp 0,a3
    beq 9b
    movbu (6,a2),d0
    movbu d3,(6,a2)
    cmp 0,d0
    beq 2f                       # the first look after a start, which is not a mode change
    cmp d3,d0
    bne 9b                       # the mode has just changed: its focus mode may not be there yet
2:  cmp d3,d1
    beq 1f
    btst 0x40,d2
    beq 5b                       # after a start, left before Preset MF was on again (no lens yet): as if it was on
    cmp 4,d3
    bhi 9b
    cmp 4,d1
    bhi 9b
1:  jmp BACK2

.section .kb,"ax"
# First the focus mode from before, then the lens. After a start MF must still be there as Preset MF left it: else the
# user chose another AF mode before the power-off.
BACK2:
    call FOC,[d2],8
    cmp 3,d0
    beq 4f
    cmp 2,d0
    beq 6f                       # the user chose an AF mode
    btst 0x80,d2
    bne 2f
    btst 0x40,d2
    beq 6f
    cmp 1,d0
    beq 3f
    mov %(name)#x,a0             # AF, after a Myset: startMFsetting, as the stock MF function does
    call 0x7ece6d5d,[a2],12
    mov (a0),a1
    mov (92,a1),a1
    calls (a1)
    call FOC,[d2],8
    cmp 3,d0
    beq 4f
    bra 9f                       # refused: try at the next refresh
2:  cmp 1,d0
    beq 4f
6:  jmp KEND
3:  mov 667,d0                   # MF, after SCN: Olympus restored MF but not that a button had switched it on
    mov 1,d1
    call SETS,[d2,d3],12
4:  btst 0x40,d2
    beq 7f
    and 0x80,d2                  # back
    or d3,d2
    mov %(mark)d,d0
    mov d2,d1
    call SETS,[d2,d3],12
7:  clr d0
    call 0x7e51fd09,[d2],8       # lens_info_get(0): 0 when no lens answers (yet): look again at the next refresh
LG2:
    cmp 0,a0
    beq 9f
    clr d0
    btst 0x80,d2
    bne 5f
    inc d0
5:  movbu d0,(3,a2)
    mov 4,d0
    call LOGK,[d2,d3],12
    mov 1,d0
    call DRIVE,[d2,d3,a2,a3],32
9:  ret [d2,d3,a2,a3],20

# FOC -> d0: +1 the camera is in MF, +2 a button switched the focus mode (667, isMFsetting)
FOC:
    mov 0xc021,d0
    call PRM,[],4
    clr d2
    cmp 1,d0
    bne 1f
    mov 1,d2
1:  mov 667,d0
    call 0x7e67f822,[],4
    cmp 0,d0
    beq 2f
    add 2,d2
2:  mov d2,d0
    ret [d2],8

# SETS(d0 = setting, d1 = value): the current and the stored value
SETS:
    mov d0,d2
    mov d1,d3
    call 0x7e67f882,[d2,d3],12   # Set_CameraInfo
    mov d2,d0
    mov d3,d1
    call 0x7e67fc78,[],4         # Set_CameraUserInfo
    ret [d2,d3],12

# LOGK(d0 = what, d2 = the mark, d3 = the dial)
LOGK:
    asl 8,d2
    or d0,d2
    asl 16,d3
    or d3,d2
    call FOC,[d2],8
    asl 24,d0
    or d2,d0
    mov d0,d1
    mov 0,a0
    mov %(event)d,d0
    call log_put,[],0
    ret [d2,d3],12

# T_PMFK: the Fn dispatcher's entry for Preset MF, in its frame. While interval shooting waits, nothing happens.
T_PMFK:
    mov 482,d0
    call 0x7e67f822,[],4
    cmp 1,d0
    beq 1f
    jmp T_PMF
1:  clr d2
    clr d3
    mov 1,d0
    call LOGK,[d2,d3],12
    clr d0
    ret [d2,d3,a2,a3],24

# In place of T_INIT's `movbu (SB),d0`.
KI: movbu (LOCKED),d0
    cmp 0,d0
    bne 1f
    call KEEP,[d2,d3,a2,a3],20
1:  movbu (SB),d0
    jmp KI_BACK

.section .ka,"ax"
# In place of STATE's `mov SB,a2`. While the settings are locked, STATE ends here with its result, the state byte.
KS: mov SB,a2
    movbu (LOCKED),d0
    cmp 0,d0
    bne 1f
    inc d0
    call KEEP,[d2,d3,a2,a3],20
    jmp KS_BACK
1:  movbu (a2),d0
    ret [d2,d3,a2,a3],32

# The end of T_PMF, d0 or d2 = its result: set the mark.
PMFT:
    mov d0,d2
PMFE:
    mov d2,a2
    clr d2
    mov 0x9954,d0
    call PRM,[],4
    mov d0,d3
    movbu (SB),d0
    add -1,d0
    cmp 1,d0
    bhi 2f                       # off, or an error
    mov d3,d2
    call FOC,[d2],8
    cmp 3,d0
    beq 2f
    or 0x80,d2
2:  mov %(mark)d,d0
    mov d2,d1
    call SETS,[d2,d3],12
    mov 5,d0
    call LOGK,[d2,d3],12
    mov a2,d0
    ret [d2,d3,a2,a3],24
