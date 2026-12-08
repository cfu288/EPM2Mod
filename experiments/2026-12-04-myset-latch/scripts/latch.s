# Myset latch: experiments/2026-12-04-myset-latch/NOTES.md, section 3. mkspec_latch.py places the sections.
# LATCH takes the place of the stock stub 0x7ECD7AFC in the Fn dispatcher's table (codes 2263-2266). It runs in the
# dispatcher's frame, as the stub does: d0 = 1 while the key is down, d3 = the function code, a2 = the GUI state,
# a3 = the key event. The mode dial state is the API value: 9-12 = P, A, S, M; 16-19 = Myset1-4.

# J16: a jump between two of the runs, 3 bytes (jmp with a 16-bit displacement from the instruction's own address).
# The assembler would take 5 bytes, and the linker's --relax also turns `call` into `calls`, which saves no registers.
.macro J16 target
    .byte 0xcc
    .short \target - . + 1
.endm

.section .la,"ax"
LATCH:
    cmp 1,d0
    bne 9f
    mov d3,d0
    call 0x7ecd7f6f,[d2,d3],12   # 1 while this function is marked active: this press was handled already. After the
    cmp 1,d0                     # mode change the GUI looks at the keys again and comes here with the key still down
    beq 9f
    mov d3,(4,sp)                # the code, for MARK
    mov d3,d2
    add -2247,d2                 # this Myset's mode dial state, 16-19
    J16 CUR
9:  ret [d2,d3,a2,a3],24

.section .lb,"ax"
CUR:
    call 0x7e99d2dd,[],4         # CameraCommon
    mov (a0),a1
    mov (68,a1),a1
    calls (a1)                   # getModeDialState
    mov d0,d3
    cmp d2,d3
    bne 1f
    J16 LEAVE
1:  J16 ENTER

.section .ld,"ax"
LEAVE:                           # latched on this Myset: back to the shooting mode from before. The mode
    mov 43,d0                    # controller keeps it as setting 43 of bank 0 (3-6 = P, A, S, M) when a Myset loads
    clr d1
    mov 0,a0
    call 0x7e67fbcc,[d2,d3],12
    add 6,d0
    mov d0,d2
    J16 SET

.section .lc,"ax"
ENTER:
    add -9,d3                    # only from P, A, S, M
    cmp 3,d3
    bhi 9f
    mov 988,d0                   # the guard: setting 1004-1007, 1 when this Myset holds settings
    add d2,d0
    J16 EN2
9:  ret [d2,d3,a2,a3],24

.section .le,"ax"
EN2:
    call 0x7e67f822,[],4
    cmp 1,d0
    beq 1f
    ret [d2,d3,a2,a3],24
1:  J16 SET

.section .lk,"ax"
SET:                             # d2 = the mode dial state to set
    call 0x7ecd363d,[],0         # the GUI's flag "the mode dial state changed" (as its return to shooting sets it)
    J16 SETB

.section .lg,"ax"
SETB:
    call 0x7e99d2dd,[],4
    mov (a0),a1
    mov d2,d0
    mov (116,a1),a1
    J16 SETC

.section .lh,"ax"
SETC:
    calls (a1)                   # setModeDialState
    mov a3,a1
    mov a2,a0
    call 0x7ecd364d,[a2,a3],12   # the firmware's own handling of a mode dial change in the shooting state
    J16 MARK

.section .lf,"ax"
MARK:                            # mark the function active for this key, as the stock function does; the firmware's
    mov (4,sp),d0                # release handling clears the mark
    mov (a3),d1
    call 0x7ecd7eec,[d2,d3],12
    ret [d2,d3,a2,a3],24
