# Preset MF: gen/snap-focus/mkspec.py fills the named fields. experiments/2026-11-28-snap-focus/design.md section 5.
.equ OBJDST, 0x604f6588      # lens state +12: obj_dst (mm, -1 = far end)
.equ LENSW,  0x604f67dc      # focal_length_w, u16, mm
.equ SB,     PST+104         # 16 bytes of the log's state block, cleared at every start:
                             # +0 u8 0 Preset MF off, 1 driven (check pending), 2 at the distance, 3 no lens,
                             # 4 lens not supported (3 and 4 show the error; in AF until a press, a menu or playback)
                             # +3 u8 1: the last press switched to MF (an error switches back)
                             # +1 u8 refreshes left before the check; +2 u8 the row value driven
                             # +4 u16 setting 3001 when driven; +8 u32 the target (mm); +12 u32 obj_dst at the reply
                             # (-2 before it)

.section .sn,"ax"
PRM:                             # d0 = prm tag -> d0 = its value, low byte
    mov 0,a0
    clr d1
    call 0x7e457c75,[d2,d3],12
    extbu d0
    ret [],4

.section .so,"ax"
# DRIVE(d0 = 1: always): with the camera in MF, send the lens to the Preset MF distance (or the hyperfocal distance).
# Without d0, a drive to the value already reached is skipped.
DRIVE:
    mov d0,d3
    mov SB,a3
    mov %(tag)d,d0
    call PRM,[],4
    mov d0,d2
    cmp %(vmax)d,d2
    bhi 7f
    mov 0xc021,d0                # the focus mode in use: 1 = MF
    call PRM,[],4
    cmp 1,d0
    bne 7f
    cmp 0,d3
    bne 1f
    movbu (a3),d0
    cmp 2,d0
    bne 1f
    movbu (2,a3),d0
    cmp d2,d0
    beq 9f
1:  movbu d2,(2,a3)
    mov 3001,d0                  # the aperture set, Av x 256
    call 0x7e67f822,[],4
    movhu d0,(4,a3)
    cmp %(vh)d,d2
    bne 2f
    call HCM,[],4                # H: the hyperfocal distance, cm
    bra 3f
2:  mov DIST,a0                  # the row's distance, cm (INF: 100 m)
    mov d2,d0
    add d0,d0
    movhu (d0,a0),d0
3:  mov 10,d1
    mulu d1,d0
    mov d0,(8,a3)
    mov -1,d3                    # for the event: no request
    cmp 0,d0
    beq 5f
    clr d0
    call 0x7e51fd09,[d2],8       # lens_info_get(0): 0 when no lens answers
LG: cmp 0,a0                     # (LG: the emulator script's hook)
    beq 6f
    mov 104,d0
    call 0x7e533ab3,[d2,d3,a2],16    # a request from the lens message pool
    jmp DRV2                     # the rest is in .sn (no room here)
5:  mov 4,d0                     # no focal length for H: not supported
    jmp DRV61
6:  mov 3,d0                     # no lens
    jmp DRV61
7:  clr d0
    movbu d0,(a3)
9:  ret [d2,d3,a2,a3],32

.section .sn,"ax"
DRV2:                            # DRIVE, continued: a0 = the request, or 0
    cmp 0,a0
    beq 5f
    mov a0,a2
    mov CB,d0
    mov d0,(a2)                  # +0 the callback
    clr d0
    mov d0,(4,a2)
    mov d0,(52,a2)
    mov 3,d0
    movhu d0,(8,a2)              # +8 LENS_FOCUS_MODE_DST_ABS
    mov (8,a3),d0
    mov d0,(12,a2)               # +12 the distance, mm
    mov 1,d0
    movbu d0,(a3)
    mov %(checkn)d,d0
    movbu d0,(1,a3)
    mov -2,d0
    mov d0,(12,a3)
    mov (OBJDST),d3
    mov a2,a0
    call 0x7e531c9f,[a2,a3],12   # post it to the lens task
    bra 8f
5:  mov 4,d0                     # no request: not supported
DRV61:
    movbu d0,(a3)
8:  mov (8,a3),d1
    mov d3,a0
    mov %(snap_drive)d,d0
    call log_put,[],0            # keeps every register
    ret [d2,d3,a2,a3],32

.section .sd,"ax"
# DM: d0 = cm -> d0 = whole metres, d1 = tenths
DM:
    add 5,d0
    clr d1
    mov d1,mdr
    mov 10,d1
    divu d1,d0
    clr d1
    mov d1,mdr
    mov 10,d1
    divu d1,d0
    mov mdr,d1
    ret [],4

.section .sn,"ax"

# The label: the end of the live-view panel's two refresh functions, in place of their last call.
.section .st,"ax"
# TXT (segment 1: a leaf, called only from T_UPD): the row's texts into the loaded language's pointer array (as the film loader writes its own)
TXT:
    mov (%(lang)#x),a0
    mov a0,d0
    add %(lang_neg)#x,d0
    cmp %(lang_span)#x,d0
    bcc 9f
%(txt_stores)s
9:  ret [],4

.section .sn,"ax"
T_INIT:                          # end of the first refresh 0x7ED60A95: the panel is in d2
    mov d2,a2
    add -112,sp                  # (4) format, (8..16) three strings, (20..71) text, (72..83) (84..95) two numbers,
    call 0x7ecede74,[],8         # (96) H, (100) s, (104) H s, (108) the replaced call's result
    mov d0,(108,sp)
    movbu (SB),d0                # a drive again only while Preset MF is on (after playback or a menu)
    cmp 0,d0
    beq 8f
    cmp 3,d0
    bcs 1f
    clr d0                       # an error ends here
    movbu d0,(SB)
    bra 8f
1:  clr d0
    call DRIVE,[d2,d3,a2,a3],32
8:  jmp C                        # T_UPD's label, in .sn

.section .sn,"ax"
T_UPD:                           # end of the data-update refresh 0x7ED60F27: the panel is in a2
    add -112,sp
    call 0x7ecede74,[],8
    mov d0,(108,sp)
C:  call TXT,[],4
    mov (792,a2),a3              # child slot 0: the label
    cmp 0,a3
    beq 9f
    call STATE,[d2,d3,a2,a3],32
    mov d0,d2
    clr d3
    cmp 0,d2
    beq 8f
    mov (1076,a2),a0             # child 71, the shutter speed: the label shows when it does
    mov (a0),a1
    mov (80,a1),a1
    calls (a1)                   # isVisible
    mov d0,d3
    exth d3
    cmp 0,d3
    beq 8f
    mov F_NL,d0
    cmp 3,d2
    beq 7f
    mov F_NS,d0
    cmp 4,d2
    beq 7f
    call HCM,[],4
    mov d0,(96,sp)               # H, cm (0: no focal length)
    movbu (SB+2),d0
    cmp %(vh)d,d0
    bne 1f
    mov (96,sp),d0               # H: s = H, sharp from H/2 to infinity
    mov sp,a0
    add 72,a0
    mov a0,(8,sp)
    call NS,[],8
    mov (96,sp),d0
    lsr 1,d0
    mov sp,a0
    add 84,a0
    mov a0,(12,sp)
    call NS,[],8
    mov F_H,d0
    bra 7f
1:  mov NAMEP,a0                 # the row's value as the menu shows it
    asl2 d0
    mov (d0,a0),d0
    mov d0,(8,sp)
    mov F_NOZ,d0
    mov (96,sp),d1
    cmp 0,d1
    beq 7f
    mov (SB+8),d0
    clr d1
    mov d1,mdr
    mov 10,d1
    divu d1,d0                   # s, cm
    mov d0,(100,sp)
    mov (96,sp),d1
    mulu d1,d0                   # H s
    mov d0,(104,sp)
    clr d0
    mov d0,mdr
    mov (96,sp),d1
    mov (100,sp),d0
    add d0,d1                    # H + s
    mov (104,sp),d0
    divu d1,d0                   # near
    mov sp,a0
    add 72,a0
    mov a0,(12,sp)
    call NS,[],8
    mov (96,sp),d1
    mov (100,sp),d0
    cmp d1,d0
    bcc 2f                       # s >= H: sharp to infinity
    sub d0,d1                    # H - s
    clr d0
    mov d0,mdr
    mov (104,sp),d0
    divu d1,d0                   # far
    cmp 10000,d0
    bcc 2f                       # 100 m or more: written as +
    mov sp,a0
    add 84,a0
    mov a0,(16,sp)
    call NS,[],8
    mov F_STD,d0
    bra 7f
2:  mov F_FAR,d0
7:  mov d0,(4,sp)
    mov sp,a0
    add 20,a0
    call 0x7ed37429,[d2,d3,a2,a3],116    # wide-character sprintf(a0 = text, (4,sp) = format, ...)
    mov sp,a1
    add 20,a1
    mov a3,a0
    call 0x7ed2d510,[d2,d3,a2,a3],24     # setText(label, text)
8:  mov a3,a0
    mov d3,d0
    call 0x7edc1851,[d2,d3,a2],16        # setVisible(label, d0)
9:  mov (108,sp),d0
    ret [],120

.section .sb,"ax"
# The request's callback, on the lens task: a0 = the request, d0 = the status.
CB:
    movm [d2,a2,a3],(sp)
    add -4,sp
    mov a0,a3
    mov SB,a2
    exthu d0
    mov d0,d2
    cmp 0,d2
    beq 1f
    mov 4,d1
    movbu d1,(a2)
    bra 2f
1:  mov (OBJDST),d1
    mov d1,(12,a2)
2:  mov d2,a0
    mov (52,a3),d1
    mov %(snap_reply)d,d0
    call log_put,[],0
    mov a3,a0
    call 0x7e533b84,[d2,a2],12   # free the request
    ret [d2,a2,a3],16

.section .sb,"ax"
# HRD: in H, at the distance (d2 = 2), a new drive when the aperture moved a quarter stop or more. a2 = SB.
HRD:
    cmp 2,d2
    bne 9f
    movbu (2,a2),d0
    cmp %(vh)d,d0
    bne 9f
    mov 3001,d0
    call 0x7e67f822,[],4
    exthu d0
    movhu (4,a2),d1
    sub d1,d0
    bge 6f
    not d0
    inc d0
6:  cmp 64,d0
    bcs 9f
    mov 1,d0
    call DRIVE,[d2,d3,a2,a3],32
9:  ret [],4

.section .sh,"ax"
# HCM: the hyperfocal distance in cm for the aperture set and the lens's focal length (CoC 0.015 mm):
# f^2 x 1000 / (15 x N10); 0 when the lens gives no focal length.
HCM:
    movhu (LENSW),d0
    cmp 0,d0
    beq 9f
    mov 3001,d0
    call 0x7e67f822,[],4
    exthu d0
    mov 3,d1
    mulu d1,d0                   # Av x 256 x 3
    add 128,d0
    lsr 8,d0                     # k = third stops from f/1
    cmp 30,d0
    bls 1f
    mov 30,d0
1:  add d0,d0
    mov NT,a0
    movhu (d0,a0),d1             # N x 10
    mov 15,d0
    mulu d0,d1                   # 15 N10
    mov d1,a1
    movhu (LENSW),d0
    mulu d0,d0                   # f^2
    mov 1000,d1
    mulu d1,d0                   # f^2 x 1000
    clr d1
    mov d1,mdr
    mov a1,d1
    divu d1,d0
    ret [],4
9:  clr d0
    ret [],4

.section .sc,"ax"
# STATE: leave Preset MF when MF ends (MFX); the check of A6 once the lens replied; a new drive in H when the aperture moved.
# -> d0 = the state byte
STATE:
    mov SB,a2
    movbu (a2),d2
    cmp 0,d2
    beq 9f
    call MFX,[],4
    cmp 1,d0
    beq 9f
    bhi 4f
    cmp 1,d2
    bne 5f
    mov (12,a2),d0
    cmp -2,d0
    beq 9f                       # no reply yet
    movbu (1,a2),d1
    add -1,d1
    movbu d1,(1,a2)
    cmp 0,d1
    bne 9f                       # the lens settles in well under one refresh (probes 1-3)
    mov (OBJDST),d3
    mov (8,a2),d1
    mov 2,d2
    cmp 20000,d1
    bcs 32f
    cmp 10000,d3                 # INF: 10 m or more, or the far end (-1, unsigned)
    bcc 41f
    bra 40f
32: mov d3,d0
    sub d1,d0
    bge 31f
    not d0
    inc d0
31: asl2 d0
    cmp d1,d0                    # off by more than a quarter
    bls 41f
40: mov 4,d2
41: mov d2,d0
    asl 28,d0
    or d1,d0
    mov d0,a0
    mov d3,d1
    mov %(snap_check)d,d0
    call log_put,[],0
4:  movbu d2,(a2)
    bra 9f
5:  call HRD,[],4
9:  movbu (a2),d0
    ret [d2,d3,a2,a3],32

.section .rs,"a"
    .balign 4
RES:                             # resource record of the label (the probes' record)
    .short 0x8010, 211
    .long RECT
    .short 9, 0
    .long ZERO8
    .long 2
    .long 0, 0x16, 0x0f, 0x0f
    .long 0x100
    .long 0, 0, 1, 0xffff, 7, 1, 0, 0, 0, 100, 1, 0, 0
RECT:
    .short %(x)d, %(y)d, %(w)d, %(h)d
    .short %(x)d, %(y)d, %(w)d, %(h)d
ZERO8:
    .long 0, 0

.section .tb,"a"
DIST:
    .short %(dist)s
NT:
    .short %(nt)s
    .balign 4
NAMEP:
    .long %(namep)s

.section .dn,"a"
    .balign 2
%(names)s
%(numfmts)s

.section .dl,"a"
    .balign 2
%(nl)s

.section .dt,"a"
    .balign 2
%(strings)s

# NS(d0 = cm, a0 = buffer): the distance in metres as text, "%%d.%%d" below 10 m and "%%d" from 10 m (the label must
# clear the face-detection icon).
NS:
    add -16,sp
    mov a0,(16,sp)
    call DM,[],4
    mov d0,(8,sp)
    mov d1,(12,sp)
    mov F_N1,d1
    cmp 10,d0
    bcs 1f
    mov (12,sp),d1               # from 10 m: whole metres, rounded
    cmp 5,d1
    bcs 2f
    inc d0
    mov d0,(8,sp)
2:  mov F_N0,d1
1:  mov d1,(4,sp)
    mov (16,sp),a0
    call 0x7ed37429,[d2,d3,a2,a3],116
    ret [],24

.section .sn,"ax"
# K88: the code of the pressed key's function (0x7ecd14f9, d0 = the key), with Preset MF read as MF (88).
K88:
    call 0x7ecd14f9,[d2,d3,a2],16
    cmp %(code_pmf)d,d0
    bne 1f
    mov 88,d0
1:  ret [],4

.section .se,"ax"
# The stock MF toggle starts the GUI's MF state. Its key-release handlers end that state only for the function MF
# (88): REL1 and REL2 are copies of them (0x7ECD8FD2, 0x7ECD9029) that read Preset MF as MF, so the GUI leaves the
# state and takes keys again. Entered by `calls` from the state's event table: a0 = the state, a1 = the event.
REL1:
    movm [a2,a3],(sp)
    add -4,sp
    mov a0,a3
    mov a1,a2
    mov (a2),d0
    call K88,[],4
    cmp 88,d0
    bne 9f
    mov 8,d0
    mov a2,a1
    mov a3,a0
    call 0x7ecd5270,[d2,d3,a2,a3],80
9:  ret [a2,a3],12

.section .sf,"ax"
REL2:
    movm [a2],(sp)
    add -4,sp
    mov a1,a2
    mov (a2),d0
    call K88,[],4
    cmp 88,d0
    bne 9f
    mov 139,d0
    mov d0,(28,a2)
9:  ret [a2],8

.section .sg,"ax"
# The Preset MF entry of the Fn dispatcher 0x7ECD7A61 jumps here, in that function's frame (a2, a3 as for the stock MF
# stub). In MF with the label shown (Preset MF on, or its error): back to the AF mode before. Otherwise apply the
# preset: switch to MF with the stock toggle (or stay in MF, e.g. after a restart) and drive. Returns the toggle's result.
T_PMF:
    mov 0xc021,d0
    call PRM,[],4
    mov d0,d3                    # 1 = MF
    cmp 1,d3
    bne 1f
    movbu (SB),d0
    cmp 0,d0
    bne 5f                       # in MF with the label: back to AF
    jmp PMF4                     # in MF without it (e.g. after a restart): apply without the toggle
1:  call TOG,[],4
    mov d0,d2
    mov 1,d0
    movbu d0,(SB+3)
    jmp PMF2
5:  jmp PMF5

.section .si,"ax"
PMF2:
    mov 1,d0
    call DRIVE,[d2,d3,a2,a3],32
    mov SB,a1
    movbu (a1),d0                # an error at once (no lens, no request): back to the AF mode before
    cmp 3,d0
    bcs 9f
    movbu (3,a1),d0
    cmp 0,d0
    beq 9f
    jmp PMF3
9:  jmp PMF9

.section .dt,"a"
PMF5:
    clr d0                       # Preset MF ends
    movbu d0,(SB)
PMF3:
    call TOG,[],4
    mov d0,d2
PMF9:
    mov d2,d0
    ret [d2,d3,a2,a3],24

.section .dt,"a"
TOG:                             # the stock MF toggle with the dispatcher's a2, a3
    mov a3,a1
    mov a2,a0
    call 0x7ecd8f7d,[a2],8
    ret [],4

PMF4:                            # already in MF (after a restart): the toggle's GUI update, without the switch
    mov a3,a0
    call 0x7ecd8659,[a2],12
    mov d0,d2
    clr d0
    movbu d0,(SB+3)
    jmp PMF2

# MFX(a2 = SB, d2 = state, not 0) -> d0: 0 in MF, go on; 1 nothing to do; 2 leave (d2 = 0). Out of MF, Preset MF ends
# and an error stays shown. In MF, an error after a press that switched to MF switches back to AF.
MFX:
    mov 0xc021,d0
    call PRM,[],4
    cmp 1,d0
    beq 1f
    mov 1,d0
    cmp 3,d2
    bcc 9f
    clr d2
    mov 2,d0
    bra 9f
1:  clr d0
    cmp 3,d2
    bcs 9f
    movbu (3,a2),d1
    cmp 0,d1
    beq 8f
    movbu d0,(3,a2)
    call 0x7ecd9042,[],4         # d0 = 0: back to AF, as the stock toggle does
8:  mov 1,d0
9:  ret [],4
