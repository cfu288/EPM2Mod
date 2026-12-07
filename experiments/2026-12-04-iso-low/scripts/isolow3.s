# ISO LOW, third candidate: LOW with ISO 200's sensor gain, and the Debug Log's ISO events. NOTES.md section 10.
# mkspec_iso_low3.py places the sections and gives the event ids (EV_*) and log_put.
# Sv, Tv and Av are the firmware's values in 1/256 EV: Sv 0x0500 = ISO 100 (LOW), 0x0600 = ISO 200.
# Frame rule of this firmware: `call X,[regs],N` puts the return address at the caller's (0,sp), so a routine that
# calls another needs N = 4 x registers + 4 or more.
# log_put (kernel range): d0 = event, d1 = arg0, a0 = arg1. It keeps every register and writes nothing with Debug
# Log Off.

.equ PST,      0xbe4fd040      # the log's state block, 128 bytes, cleared at every start (gen/log-menu/mkspec_log.py)
.equ CALCS,    PST+122         # u8: exposure calculations logged since the last frame or ISO change
.equ P0,       0x6050e088      # u16: where the tone curve of set 0 (no tone flag) reaches 472; 646 (0x7E562751)

.macro C16 target, regs, size  # a call inside the area, 5 bytes (the assembler takes 7)
    .byte 0xcd
    .short \target - . + 1
    .byte \regs, \size
.endm

# ---------------------------------------------------------------------------------------------------------------
# Segment 1, 0x7E69E86F: the exposure module's debug capture (iso-low-2's code ran here on the camera).
.section .w,"ax"
# ISOEXP: the last call of exp_cal_still 0x7E693D00 (0x7E693E2E, `call 0x7E69E86F,[a2],8`), a0 = its argument
# block: +0 -> mode block, +4 -> set block, +20 -> result. Three calculations are logged after a start or an ISO
# change and one after a frame: the routine also runs while the light changes in live view.
ISOEXP:
    mov PST,a1
    movbu (2,a1),d0              # 1 = the Debug Log row is On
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
    mov (20,a0),a2               # the result: +0 bv, +2 tv, +4 the sensor ISO value, +6 the ISO, +8 av
    mov (4,a0),a3                # the set block
    mov (a0),a0                  # the mode block
    movbu (3,a0),d3              # the exposure program
    mov (a2),d1                  # arg0 = bv | tv << 16
    mov (4,a2),a0                # arg1 = the sensor ISO value | the ISO the program gives << 16
    mov EV_EXP,d0
    C16 LP,0,0
    call 0x7e550957,[],4         # the headroom offset f
    asl 16,d0
    movhu (2,a3),d2              # the ISO setting, 0 = Auto
    or d0,d2                     # arg0 = setting | f << 16
    movhu (8,a2),d0              # av
    asl 8,d0
    movbu (22,a2),d1             # over_exp: 2 = the light is over the program's range
    or d1,d0
    asl 8,d0
    or d3,d0
    mov d0,a0                    # arg1 = program | over_exp << 8 | av << 16
    mov d2,d1
    mov EV_EXPG,d0
    C16 LP,0,0
    ret [d2,d3,a2,a3],20

# ISOSET: the body of Set_CameraInfo 0x7E67F899, the branch of setting 6 (ISO) only: 0x7E67F8A7, in place of its
# call of 0x7E6A9359, which is `exth d0`; the body's own `exth d0` follows. d0 = d3 = the new value, sign-extended.
# One record when the value differs from the active one (log_put drops it with Debug Log Off).
# call ISOSET,[d2,d3],12
ISOSET:
    mov 0x810a,d0
    mov 0,a0
    clr d1
    call 0x7e457c75,[d2,d3],12   # the settings read: d0 = tag, d1 = index, a0 = 0
    exth d0
    cmp d3,d0
    beq 9f
    clr d1
    movbu d1,(CALCS)
    mov d3,d1
    asl 16,d1
    exthu d0
    or d0,d1                     # arg0 = old | new << 16
    mov (32,sp),a0               # arg1 = who called the body
    mov EV_SET,d0
    C16 LP,0,0
9:  mov d3,d0
    ret [d2,d3],12

# SCAL: the stage routine 0x7E562715 where it chooses SensorCalibration's second number (context +4490), 0x7E562778.
# d0 = the number of curve set 1 (256), d1 = the stage flags, a2 -> them, a3 = the frame context. Stock gives P0
# (646) when bit 0 of the flags is clear (no tone flag: below ISO 200). This gives P0 x 256 / digital gain, so that
# the number says how far the RAW values are from the picture: 513 for LOW with ISO 200's sensor gain (one stop,
# where ISO 200 has 256), and 646 as stock when the digital gain is 1.0.
# call SCAL,[],4
SCAL:
    btst 1,d1
    bne 9f
    movhu (P0),d0
    movhu (4358,a3),d1           # the frame's digital gain, 256 = 1.0 (0x7E710774)
    cmp 0,d1
    beq 8f
    asl 8,d0
    ext d0
    div d1,d0
8:  mov (20,a2),d1               # the flags again, as stock leaves them in d1
9:  ret [],4

# ---------------------------------------------------------------------------------------------------------------
# Segment 1, 0x7E69E96F: the still printer of the debug capture (iso-low-2's code ran here on the camera).
.section .x,"ax"
# ISOFRM: still recording 0x7E7107C9, where it stores the frame's GainControl class (0x7E71084C), for a captured
# frame and for a RAW that RAW Data Edit develops. d0 = the class, d2 = the frame record, a2 = the context.
# call ISOFRM,[d2,d3,a2,a3],20
ISOFRM:
    movhu d0,(2436,a2)           # the replaced instruction
    mov 2,d1
    movbu d1,(CALCS)             # one exposure calculation is logged after a frame
    mov d2,a1                    # log_put keeps a1
    mov (16556,a2),a0            # arg1 = the sensor ISO value | the context's next field << 16
    mov (120,a1),d1              # arg0 = digital gain (256 = 1.0) | the frame's ISO << 16
    mov EV_FRM,d0
    C16 LP,0,0
    movhu (88,a1),d0             # the record type
    asl 8,d0
    movbu (16496,a2),d1          # 1 = the values come from a RAW (RAW Data Edit, with type 4099 or 4111)
    or d1,d0
    asl 8,d0
    movbu (2436,a2),d1           # the class
    or d1,d0
    mov d0,a0                    # arg1 = class | from RAW << 8 | type << 16
    mov (4484,a2),d1             # arg0 = tone flag | the offset taken off before the digital gain << 16
    mov EV_FRMT,d0
    C16 LP,0,0
    mov 16580,a0                 # the replaced instructions
    add a2,a0
    ret [d2,d3,a2,a3],20

# ISOOFF: the offset function 0x7E69553A, which exp_cal_still calls once (0x7E693E99) when ISO BKT is off; its
# first instruction jumps here. a0 -> the result's sensor ISO value, which holds the ISO. Returns d0 = 1 when the
# ISO is 200 or more, as stock.
# Stock: at ISO 200 or more (0x7E69555A: Sv >= 0x0600 and settings tag 0xC222 != 2) take f off; else nothing.
# Here: below ISO 200 take off what is left of f after the distance to ISO 200, f - (0x0600 - Sv), and nothing
# when that is negative. So LOW (0x0500) gets 0x0600 - f, ISO 200's sensor value, when f is one stop or more, and
# stays at 0x0500 when f is less. With tag 0xC222 = 2 nothing is taken off at any ISO, as stock.
# ret [d2,a2],12
ISOOFF:
    mov a0,a2
    mov 1536,d0
    call 0x7e69555a,[],4         # 1 unless settings tag 0xC222 is 2
    cmp 0,d0
    beq 9f
    call 0x7e550957,[],4         # the headroom offset f
    movhu (a2),d1
    exth d1
    mov d1,d2
    add -1536,d2                 # Sv - 0x0600
    bge 1f
    add d2,d0                    # f - (0x0600 - Sv)
    bge 1f
    clr d0
1:  sub d0,d1
    movhu d1,(a2)
    asr 31,d2                    # -1 below ISO 200
    mov d2,d0
    inc d0
9:  ret [d2,a2],12

.section .lp,"ax"                # 0x7E69ED17, the 5 free bytes between two pieces of snap-focus
LP: jmp log_put

# ---------------------------------------------------------------------------------------------------------------
.section .sfrm,"ax"              # 0x7E71084C, 9 bytes
    call ISOFRM,[d2,d3,a2,a3],20
    nop
    nop
.section .sset,"ax"              # 0x7E67F8A7, 7 bytes
    call ISOSET,[d2,d3],12
.section .soff,"ax"              # 0x7E69553A, the first 5 bytes of the offset function
    jmp ISOOFF
.section .stag,"ax"              # 0x7E562778, 15 bytes: `btst 1,d1; bne; movhu (P0),d0; movhu d0,(4490,a3)`
    call SCAL,[],4
    movhu d0,(4490,a3)
    nop
    nop
    nop
    nop
