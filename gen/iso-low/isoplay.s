# ISO LOW: playback information shows "ISO LOW" for a LOW photo. experiments/2026-12-04-iso-low/NOTES.md section 12.
# mkspec_iso_low.py places the sections and gives EV_PLAY and log_put.
# log_put (kernel range): d0 = event, d1 = arg0, a0 = arg1. It keeps every register.

.equ LOGON,    0xbe4fd042        # PST+2 of the log's state block, u8: 1 = the Debug Log row is On
.equ BACK,     0x7ed0c5b1        # the instruction after the site: `movbu d0,(483,sp)` stores the display state

# ---------------------------------------------------------------------------------------------------------------
# Segment 2, 0x7E9B9BF4: the bytes of the `sdk api` handler n27 (changeSize), whose table word now points at a stub.
.section .pb,"ax"
# PLAYISO: from CPlaySingleFrame::showDispDetail_Entry 0x7ED0C0FD (segment 3), in place of its choice of the ISO
# display state. (264,sp) = the photo's ISO number, (292,sp) = 0 for a file without the camera's own details.
# Result d0: 0 = Auto, 2 = a number, 3 = LOW (ISO number 100), as the E-PL6 1.4 chooses at 0x7ED0CA38 but for 100 only. d1 and the flags are dead at
# BACK (the stock code loads d1 at 0x7ED0C5B9 before it reads it). Every other register is kept.
PLAYISO:
    movhu (264,sp),d0
    cmp 0,d0
    beq 9f                       # ISO 0: state 0
    mov (292,sp),d1
    cmp 0,d1
    beq 2f
    cmp 100,d0                   # LOW writes 100. The E-PL6 tests `cmp 200; bge`: other cameras' files at ISO 64,
    bne 2f                       # 80, 125 or 160 would read LOW too. Here every number but 100 keeps its text.
    movbu (LOGON),d1
    cmp 1,d1
    bne 3f
    add -8,sp                    # (0,sp) takes the call's return address
    mov a0,(4,sp)
    mov d0,d1                    # arg0 = the ISO number read
    mov 1,a0                     # arg1 = the viewer: 1 = playback information
    mov EV_PLAY,d0
    call log_put,[],0
    mov (4,sp),a0
    add 8,sp
3:  mov 3,d0
    bra 9f
2:  mov 2,d0
9:  jmp s_7ed0c5b1

# ---------------------------------------------------------------------------------------------------------------
.section .site,"ax"              # 0x7ED0C5A4, 13 bytes
    jmp PLAYISO
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
