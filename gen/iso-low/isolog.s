# ISO LOW: the Debug Log's ISO events. experiments/2026-12-04-iso-low/NOTES.md section 9.
# mkspec_iso_low.py places the sections and gives the event ids (EV_*) and log_put.
# Sv, Tv and Av are the firmware's values in 1/256 EV: Sv 0x0500 = ISO 100 (LOW), 0x0600 = ISO 200.
# Frame rule of this firmware: `call X,[regs],N` puts the return address at the caller's (0,sp), so a routine that
# calls another needs N = 4 x registers + 4 or more.
# log_put (kernel range): d0 = event, d1 = arg0, a0 = arg1. It keeps every register and writes nothing with Debug
# Log Off. The routines here test the switch first, so with Debug Log Off they read nothing.

.equ PST,      0xbe4fd040      # the log's state block, 128 bytes, cleared at every start (gen/log-menu/mkspec_log.py)
.equ LOGON,    PST+2           # u8: 1 = the Debug Log row is On
.equ CALCS,    PST+122         # u8: exposure calculations logged since the last frame or ISO change

.macro C16 target, regs, size  # a call inside the area, 5 bytes (the assembler takes 7)
    .byte 0xcd
    .short \target - . + 1
    .byte \regs, \size
.endm

# ---------------------------------------------------------------------------------------------------------------
# Segment 1, 0x7E69E86F: the exposure module's debug capture (dead on a camera past its first test, NOTES.md 9.4).
.section .w,"ax"
# ISOEXP: the last call of exp_cal_still 0x7E693D00 (0x7E693E2E, `call 0x7E69E86F,[a2],8`), a0 = its argument
# block: +0 -> mode block, +4 -> set block, +20 -> result. At most three calculations are logged after a start,
# a frame or an ISO change: the routine also runs while the light changes in live view.
ISOEXP:
    mov PST,a1
    movbu (2,a1),d0              # LOGON
    cmp 1,d0
    bne 9f
    movbu (122,a1),d0            # CALCS
    cmp 3,d0
    bcc 9f
    inc d0
    movbu d0,(122,a1)
    C16 EXPREC,0xf0,20
9:  ret [a2],8

EXPREC:                          # call EXPREC,[d2,d3,a2,a3],20
    mov (20,a0),a2               # the result
    mov (4,a0),a3                # the set block
    mov (a0),a0                  # the mode block
    movbu (3,a0),d3              # the exposure program
    movhu (8,a2),d1              # av
    asl 16,d1
    movhu (2,a2),d0              # tv
    or d0,d1                     # arg0 = tv | av << 16
    movhu (2,a3),d2              # the ISO setting, 0 = Auto
    asl 16,d2
    movhu (6,a2),d0              # the ISO the program gives
    or d0,d2
    mov d2,a0                    # arg1 = that ISO | setting << 16
    mov EV_EXP,d0
    C16 LP,0,0
    movhu (4,a2),d2              # the ISO after the headroom offset: what the sensor gain is set for
    mov d2,d0
    call s_7e695262,[d2,d3,a2],16    # the sensor gain value for it
    asl 16,d0
    or d0,d2                     # arg0 = that ISO | gain value << 16
    movhu (a2),d0                # bv
    asl 4,d0
    movbu (22,a2),d1             # over_exp: 2 = the light is over the program's range
    or d1,d0
    asl 4,d0
    movbu (40,a2),d1             # 1 = the offset was taken off (ISO 200 or more)
    or d1,d0
    asl 8,d0
    or d3,d0
    mov d0,a0                    # arg1 = program | offset applied << 8 | over_exp << 12 | bv << 16
    mov d2,d1
    mov EV_EXPG,d0
    C16 LP,0,0
    ret [d2,d3,a2,a3],20

# ISOSET: the body of Set_CameraInfo 0x7E67F899, the branch of setting 6 (ISO) only: 0x7E67F8A7, in place of its
# call of 0x7E6A9359, which is `exth d0`; the body's own `exth d0` follows. d0 = d3 = the new value, sign-extended. One record when the value differs from the active one (log_put drops it with Debug Log Off).
# call ISOSET,[d2,d3],12
ISOSET:
    mov 0x810a,d0
    mov 0,a0
    clr d1
    call 0x7e457c75,[d2,d3],12  # the settings read: d0 = tag, d1 = index, a0 = 0
    exth d0
    cmp d3,d0
    beq 9f
    clr d1
    movbu d1,(CALCS)
    mov d3,d1
    asl 16,d1
    exthu d0
    or d0,d1                     # arg0 = old | new << 16
    mov (32,sp),a0               # who called the body
    cmp 0x7e67f896,a0
    bne 1f
    mov (44,sp),a0               # it was Set_CameraInfo: who called that
1:  mov EV_SET,d0
    C16 LP,0,0
9:  mov d3,d0
    ret [d2,d3],12

# ---------------------------------------------------------------------------------------------------------------
# Segment 1, 0x7E69E96F: the still printer of the debug capture (dead on a camera).
.section .x,"ax"
# ISOFRM: still recording 0x7E7107C9, where it stores the frame's ISO class (0x7E71084C), for a captured frame and
# for a RAW that RAW Data Edit develops. d0 = the class, d2 = the frame record, a2 = the context.
# call ISOFRM,[d2,d3,a2,a3],20
ISOFRM:
    movhu d0,(2436,a2)           # the replaced instruction
    movbu (LOGON),d1
    cmp 1,d1
    bne 9f
    clr d1
    movbu d1,(CALCS)
    mov d2,a3
    movhu (16556,a2),d1          # the sensor gain as an ISO value
    asl 16,d1
    movhu (122,a3),d0            # the frame's ISO
    or d0,d1                     # arg0 = frame ISO | sensor gain << 16
    movhu (4486,a2),d2           # the headroom offset taken off the digital gain (capture only)
    asl 16,d2
    movhu (120,a3),d0            # the digital gain, 256 = 1.0
    or d0,d2
    mov d2,a0                    # arg1 = digital gain | offset << 16
    mov EV_FRM,d0
    C16 LP,0,0
    movbu (16496,a2),d0          # 1 = the values come from a RAW (RAW Data Edit, with type 4099 or 4111)
    asl 4,d0
    movhu (4484,a2),d1           # the tone flag (capture only)
    or d1,d0
    asl 4,d0
    movhu (2436,a2),d1           # the class
    or d1,d0
    mov d0,d2
    call 0x7e550957,[],4         # the headroom offset f of this body
    asl 16,d0
    movhu (88,a3),d1             # the record type
    or d0,d1                     # arg0 = type | f << 16
    mov d2,a0                    # arg1 = class | tone << 4 | from RAW << 8
    mov EV_FRMT,d0
    C16 LP,0,0
9:  mov 16580,a0                 # the replaced instructions
    add a2,a0
    ret [d2,d3,a2,a3],20

.section .lp,"ax"                # 0x7E69ED17, the 5 free bytes between two pieces of snap-focus
LP: jmp log_put

# ---------------------------------------------------------------------------------------------------------------
.section .sfrm,"ax"              # 0x7E71084C, 9 bytes
    call ISOFRM,[d2,d3,a2,a3],20
    nop
    nop
.section .sset,"ax"              # 0x7E67F8A7, 7 bytes
    call ISOSET,[d2,d3],12
