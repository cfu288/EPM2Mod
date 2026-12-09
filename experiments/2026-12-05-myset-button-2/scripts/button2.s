# Myset button, second candidate: the code added to the first candidate's (../../2026-12-04-myset-latch/scripts/latch.s,
# unchanged). NOTES.md section 3. mkspec_button2.py places the sections.
# The mode dial state is the API value: 9-12 = P, A, S, M; 16-19 = Myset1-4.

# J16: a jump between two runs, 3 bytes. C16: a call inside the area, 5 bytes. (The assembler takes the long forms,
# and the linker's --relax turns `call` into `calls`, which saves no registers.)
.macro J16 target
    .byte 0xcc
    .short \target - . + 1
.endm
.macro C16 target, regs, size
    .byte 0xcd
    .short \target - . + 1
    .byte \regs, \size
.endm

# The mode screen's open routine 0x7EDFDA2A, in place: it asked getModeDialState and put the cursor on the entry of
# that mode. No entry has a Myset, so with a Myset on the screen had no cursor and no way to choose.
.section .s1,"ax"
    mov 0x7f00e0d0,a2            # the entry table (stock instruction, moved up)
    call GMD2,[],4               # a0 = CameraCommon, from the call before

# The mode-change handler of the shooting state 0x7ECD5270, in place of a log call ("isEndingService... == false"),
# just before it reads the flag "the mode dial state changed". It runs at the start, at each return to live view and
# at a function-key press.
.section .s2,"ax"
    call FIX,[d2,d3],12

.section .ga,"ax"
GMD2:                            # a0 = CameraCommon. d0 = the mode dial state; with a Myset on, the mode from before
    mov (a0),a1
    mov (68,a1),a1
    calls (a1)                   # getModeDialState
    cmp 16,d0
    bcs 9f
PREV:                            # d0 = the shooting mode of the settings from before the Myset (setting 43 of bank 0,
    mov 43,d0                    # 3-6 = P, A, S, M, as the first candidate's LEAVE reads it); P when it is none of them
    clr d1
    mov 0,a0
    call 0x7e67fbcc,[d2,d3],12
    add -3,d0
    cmp 3,d0
    bls 1f
    clr d0
1:  add 9,d0
9:  ret [],4

.section .ge,"ax"
FIX:                             # a Myset is on and no button is set to it: leave it
    call 0x7e99d2dd,[],4         # CameraCommon
    mov (a0),a1
    J16 FIXA

.section .fa,"ax"
FIXA:
    mov (68,a1),a1
    calls (a1)                   # getModeDialState
    cmp 16,d0
    bcs 9f
    mov d0,d3
    add 2247,d3                  # the button function of this Myset, 2263-2266
    mov 47,d2                    # the settings 47-56 hold the function of each button (table 0x7EED0500)
1:  mov d2,d0
    call 0x7ecd3975,[d2,a2],24   # the GUI's setting getter, as the key handler 0x7ECD14F9 calls it
    cmp d3,d0
    beq 9f
    inc d2
    cmp 57,d2
    bne 1b
    C16 PREV,0,4
    mov d0,d2
    J16 FIXB
9:  ret [d2,d3],12

.section .fb,"ax"
FIXB:
    call 0x7ecd363d,[],0         # the GUI's flag "the mode dial state changed": the handler goes on and changes the mode
    J16 FIXC

.section .fc,"ax"
FIXC:
    call 0x7e99d2dd,[],4
    J16 FIXD

.section .fd,"ax"
FIXD:
    mov (a0),a1
    mov d2,d0
    mov (116,a1),a1
    calls (a1)                   # setModeDialState
    ret [d2,d3],12
