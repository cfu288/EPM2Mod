# scrn.s: the camera's backlight over USB in MTP, run by the camera itself, written by EPM2Mod for the E-PM2 v1.6
# (our code). mkspec.py defines the addresses (.equ) and the stock calls s_XXXXXXXX.
#
# S_GUI runs at the end of usb-lcd's L_GUI (log-menu's T_GUI, task CA_MAIN: every GUI state change and key event).
# In MTP it writes SCRN into task USRTEST_D's entry (the kernel's control block) and starts that task once. SCRN looks twice a second at the PC state, usb-tools'
# writes_off, the GUI state and the stock Backlit LCD level word. The computer says with live's parameter what its session
# is for: 0x101 keeps the movie off the card (writes_off not 0), a webcam session; 1 (tethered shooting, writes_off 0)
# leaves the screen to the stock timer, as with no session:
#   - MTP, no webcam session, in the PC screens (0x6003-0x6005) or a shooting state (0x5xxx): the level goes to 1 (the
#     stock timer ran out) -> backlight off (action 1); it goes back to 0 (a key: the stock wake) -> backlight on
#     (action 2). In a tethered session these records have live_on 1;
#   - a webcam session in a shooting state (0x5xxx): backlight off (action 3), sent again every 5 s, as the camera lights
#     it again (#179);
#   - a key while the webcam session streams (0x5302): backlight on (action 11) until the stock timer runs out, then off
#     (action 3). ARM starts the timer and sets the level to 1 (dimmed), so the stock wake of a key, level 0, shows
#     here. The computer's own movie key ends or starts a recording the same way, so a photo may light it too;
#   - the webcam session ends (writes_off back to 0): backlight on (action 4); usb-lcd then starts the timer again (its action 6);
#   - another GUI state (a menu, the update screens) while we hold it off: backlight on (action 5);
#   - not MTP any more (Storage, unplugged): backlight on if we held it off (action 6), and SCRN ends;
#   - the control block's entry word is neither the stock one nor SCRN: no task (action 7, result = the word);
#   - OlyTaSt refuses (the task still runs): S_GUI tries again at each GUI
#     event and records the first refusal (action 10, result = OlyTaSt's answer);
#   - a firmware update's first operation (F_MODE, 0x911C): backlight on (action 8), and nothing switches it off
#     until the camera leaves MTP;
#   - the computer's wake request (W_OP, our MTP operation 0x948C): backlight on (action 9); the stock timer starts again, or,
#     in a webcam session, as a key there. With Backlit LCD at Hold the off comes after 127 s in a webcam session.
# The backlight call is CameraCommon::ctrlLcdBacklight, as `sdk api A11` and SCR_UP use it. Every transition writes
# usb_screen.

        .text
S_GUI:                                          # from L_GUI's end: every register and the flags as there
        movm    [d2,d3,other],(sp)
        mov     psw,d2
        mov     (PC_STATE),d0
        cmp     2,d0                            # MTP
        bne     9f
        movbu   (RUN),d0
        cmp     0,d0
        bne     9f
        mov     1,d0
        movbu   d0,(RUN)                        # once per stay in MTP, also after a refusal
        mov     (TCB_ENTRY),d0                  # the kernel's copy of the task's entry (its control block): written
        cmp     TASK_OLD,d0                     # here, so no early-loaded byte points at segment 2
        beq     1f                              # (docs/dev/load-order.md, section 2)
        cmp     SCRN,d0
        beq     2f
        mov     d0,a0                           # another word: start nothing, record it (action 7)
        mov     0x70000,d1
        mov     EV_SCREEN,d0
        call    log_put,[],0
        bra     9f
1:      mov     SCRN,d0
        mov     d0,(TCB_ENTRY)
2:      mov     TASK,d0
        call    s_7e449541,[d2,d3],12           # OlyTaSt(USRTEST_D)
        cmp     0,d0
        bge     9f
        clr     d1                              # refused: the task still runs; try again at the next GUI event
        movbu   d1,(RUN)
        movbu   (HOLD),d1                       # record the first refusal only (HOLD is SCRN's, free until it runs)
        cmp     0,d1
        bne     9f
        mov     1,d1
        movbu   d1,(HOLD)
        mov     d0,a0                           # action 10, result = OlyTaSt's answer
        mov     0xA0000,d1
        mov     EV_SCREEN,d0
        call    log_put,[],0
9:      mov     d2,psw
        nop
        nop
        movm    (sp),[d2,d3,other]
        jmp     R_GUI

SCRN:                                           # task USRTEST_D's entry: runs while the camera is in MTP
        movm    [d2,d3,a2,a3],(sp)
        add     -16,sp
        mov     RUN,a3                          # the flags: RUN +0, OFF +1, LIVE +3, TICKS +4, FLASH +5, WAKE +6,
        clr     d0                              # HOLD +7 (the stock calls keep a3). LIVE: 1 a webcam session,
                                                # 2 and ARM ran; HOLD: the most ticks a lit screen has left
        movbu   d0,(1,a3)
        movbu   d0,(3,a3)
        movbu   d0,(4,a3)
        movbu   d0,(7,a3)
loop:   mov     500,d0
        call    s_7e449605,[d2],8               # OlyTaDl(500 ms)
        mov     (PC_STATE),d0
        cmp     2,d0
        bne     leave
        movhu   (GUI_U),d3                      # the GUI state (the card runner's copy, set at each change)
        call    STEP,[d2,d3],24                 # the flash and wake step: d0 = 1 when it handled this tick
        cmp     0,d0
        bne     loop
        mov     (WRITES_OFF_U),d0
        cmp     0,d0
        beq     nolv
        movbu   (3,a3),d0                       # a webcam session: its first tick sends the off with a record
        cmp     0,d0                            # (action 3) also when the timer had the screen off already
        bne     3f
        movbu   d0,(1,a3)                       # OFF = 0
        movbu   d0,(7,a3)                       # HOLD = 0
        mov     1,d0
        movbu   d0,(3,a3)
3:      mov     d3,d0
        lsr     12,d0
        cmp     5,d0                            # a shooting state: streaming
        bne     loop
        call    KEY,[d2,d3],24                  # d0 = 1: a key holds the screen on
        cmp     0,d0
        bne     loop
        movbu   (4,a3),d0
        inc     d0
        movbu   d0,(4,a3)
        movbu   (1,a3),d1
        cmp     0,d1
        beq     2f                              # not off yet: now
        cmp     10,d0                           # off: again every 10 ticks (5 s)
        bcs     loop
2:      call    ARM,[d2,d3],24                  # before the off: it sets the LCD's brightness
        clr     d0
        movbu   d0,(4,a3)
        movbu   (1,a3),d1
        mov     1,d2
        movbu   d2,(1,a3)
        cmp     0,d1
        bne     3f                              # sent again: no record
        mov     3,d2
        call    light,[d2,d3],24
        bra     loop
3:      call    quiet,[d2,a2],24
        bra     loop
nolv:   movbu   (3,a3),d0                       # no webcam session
        cmp     0,d0
        beq     4f
        mov     1,d0                            # it just ended: always a record
        movbu   d0,(1,a3)
        clr     d0
        movbu   d0,(3,a3)
        call    s_7e68d7e2,[d2],8               # Set_Save_Brightness_Mode(0): bright; L_GUI starts the timer
        mov     4,d2
        bra     on
4:      mov     d3,d0
        add     -0x6003,d0
        cmp     2,d0
        bls     5f                              # 0x6003-0x6005
        mov     d3,d0
        lsr     12,d0
        cmp     5,d0                            # live view, also in a tethered session (0x5100, 0x5300, 0x5302)
        beq     5f
        mov     5,d2                            # another state: lit
        bra     on
5:      movbu   (LEVEL_U),d0
        movbu   (1,a3),d1
        cmp     1,d0
        bne     6f
        cmp     0,d1                            # the timer ran out
        bne     loop
        mov     1,d0
        movbu   d0,(1,a3)
        mov     1,d2
        clr     d0
        call    light,[d2,d3],24
        bra     loop
6:      mov     2,d2                            # a key woke the level
on:     movbu   (1,a3),d1
        cmp     0,d1
        beq     loop
        clr     d0
        movbu   d0,(1,a3)
        mov     1,d0
        call    light,[d2,d3],24
        bra     loop
leave:  call    LEAVE,[d2,d3],24
        ret     [d2,d3,a2,a3],32

        .section .scrx,"ax"
# LEAVE: the camera left MTP (a3 = the flags): the screen back on if SCRN held it off (action 6), and the flags clear.
LEAVE:  movbu   (1,a3),d1
        cmp     0,d1
        beq     8f
        clr     d0
        movbu   d0,(1,a3)
        mov     6,d2
        mov     1,d0
        call    light,[d2,d3],24
8:      clr     d0
        movbu   d0,(5,a3)                       # a flash or a wake request ends with the stay in MTP
        movbu   d0,(6,a3)
        movbu   d0,(0,a3)
        ret     [d2,d3],24

# STEP: in MTP, before SCRN's other rules (a3 = the flags). A firmware update (FLASH) lights the screen once and then
# holds it; a wake request (WAKE) lights it and starts the stock timer again (or, in a webcam session, holds the off).
STEP:
        movbu   (5,a3),d0                       # FLASH: 1 once F_MODE ran (a firmware update's first op), 2 seen
        cmp     0,d0
        beq     nofl
        cmp     2,d0
        beq     done                            # a flash holds the screen on: nothing else runs
        mov     2,d0
        movbu   d0,(5,a3)
        mov     8,d2
        bra     lit
STEP2:
nofl:   movbu   (6,a3),d0                       # WAKE: 1 the computer's request (W_OP), 3 a key (KEY)
        cmp     0,d0
        beq     nowk
        mov     d0,d2
        add     8,d2                            # action 9 or 11
        clr     d0
        movbu   d0,(6,a3)
        mov     (WRITES_OFF_U),d0
        cmp     0,d0
        bne     wks
        movbu   (MODE_U),d0                     # the stock timer armed (usb-lcd): start it again, as a key does
        cmp     1,d0
        bne     lit
        bra     wkt
wks:    mov     2,d0                            # a webcam session: on until the timer runs out, or 254 ticks (Hold)
        movbu   d0,(3,a3)
        mov     254,d0
        movbu   d0,(7,a3)
wkt:    mov     1,d0
        call    s_7e68d7e2,[d2],8               # Set_Save_Brightness_Mode(1): bright, the timer runs for setting 161
lit:    clr     d0
        movbu   d0,(1,a3)
        mov     1,d0
        call    light,[d2,d3],24
done:   mov     1,d0
        ret     [d2,d3],24
nowk:   clr     d0
        ret     [d2,d3],24

# KEY: in a webcam session (a3 = the flags): d0 = 1 while a key or the wake request holds the screen on. KEY and ARM read
# the mode and the level through the cache, as the stock code writes them there: memory may still hold the old value.
KEY:    movbu   (3,a3),d0
        cmp     2,d0
        bne     nowk                            # ARM has not run
        movbu   (7,a3),d1
        cmp     0,d1
        bne     1f
        movbu   (LEVEL_C),d0                    # dark: the stock wake of a key sets the level to 0
        cmp     0,d0
        bne     nowk
key:    mov     3,d0
        movbu   d0,(6,a3)
        bra     STEP2
1:      movbu   (MODE_C),d0                     # lit: a key in a shooting state stops the timer (stock)
        cmp     1,d0
        bne     key
        movbu   (LEVEL_C),d0                    # 1: the timer ran out
        cmp     1,d0
        beq     2f
        add     -1,d1
        movbu   d1,(7,a3)
        cmp     0,d1
        bne     done
        mov     1,d0                            # Hold: ARM again
        movbu   d0,(3,a3)
        bra     nowk
2:      clr     d0
        movbu   d0,(7,a3)
        ret     [d2,d3],24

# light: ctrlLcdBacklight(d0) and the record usb_screen (d2 = action). quiet: the call only. Both are entered by
# `call ...,[regs],24`, so (sp) holds room for the stock calls' return address.
light:  call    quiet,[d2,a2],24
        mov     d2,d1                           # what: gui | action << 16 | live_on << 24
        asl     16,d1
        movhu   (GUI_U),d2
        or      d2,d1
        movbu   (LIVE_ON_U),d2
        asl     24,d2
        or      d2,d1
        mov     d0,a0                           # ctrlLcdBacklight's result
        mov     EV_SCREEN,d0
        call    log_put,[],0
        ret     [d2,d3],24
quiet:  mov     d0,d2
        call    s_7e99d2dd,[],4                 # CameraCommon's instance -> a0
        mov     (a0),a1
        mov     (84,a1),a2                      # its ctrlLcdBacklight
        mov     d2,d0
        calls   (a2)
        ret     [d2,a2],24

# F_MODE: fwop's handler for 0x911C (GetFirmwareUpdateMode), the first operation of a firmware update over MTP. It
# marks the update for SCRN and runs the stock handler (entered with `calls (a3)`: a0 request, a1 response).
F_MODE: movbu   (FLASH),d0
        cmp     0,d0
        bne     1f
        mov     1,d0
        movbu   d0,(FLASH)
1:      jmp     FW_MODE

# REG_W: builder B (MTP) runs it in the place of its 7 bytes `mov 0x1007,d0; mov 1,d1; mov 0,a1` (0x7F0899AA); it
# registers 0x948C, our wake request (no data, needs a session), and sets d0, d1 and a1 as before.
REG_W:  mov     0x948C,d0
        clr     d1
        mov     0,a1
        mov     W_OP,a0
        call    REGISTER,[d2,d3,a2,a3],20
        mov     0x1007,d0                       # the 7 bytes of the hook site
        mov     1,d1
        mov     0,a1
        ret     [d2,d3,a2,a3],20

# W_OP: 0x948C, the computer's wake request, entered by the PTP dispatcher
# with `calls (a2)`: a0 = request, a1 = response. It marks the wake for SCRN's next tick and answers 0x2001 with one
# parameter: CHCTR (0x8070, 16 bits) of the core that runs it, read as the stock cache routines read it.
W_OP:   movm    [d2,d3,a2,a3],(sp)
        add     -8,sp
        mov     1,d0
        movbu   d0,(WAKE)
        mov     0x2001,d0
        movhu   d0,(a1)
        movhu   (0x8070),d0                     # CHCTR, this core's cache control (stock code reads it in loops)
        mov     d0,(16,a1)                      # as the one response parameter
        mov     1,d0
        mov     d0,(12,a1)
        clr     d0
        ret     [d2,d3,a2,a3],24

# L_WEB: usb-lcd's L_GUI in a 0x5xxx or 0x6xxx state (.hookl): in a webcam session it stops the timer (its label 6), but
# leaves it alone once ARM ran.
L_WEB:  mov     (WRITES_OFF_U),d0
        cmp     0,d0
        beq     1f
        movbu   (LIVE),d0
        cmp     2,d0
        beq     2f
        jmp     L_STOP
1:      jmp     L_NOWEB
2:      jmp     L_END

        .section .seg3,"ax"                     # segment 3, after frame-list's code
# ARM: a webcam session streams (d3 = the GUI state 0x5302) and LIVE is 1: start the stock timer and set the level to 1,
# so the next key shows as level 0. LIVE stays 1 when the camera refuses the level (setting 4013 not 1 or 4).
ARM:    cmp     0x5302,d3
        bne     1f
        movbu   (3,a3),d0
        cmp     1,d0
        bne     1f
        call    s_7e68d7e2,[d2],8               # Set_Save_Brightness_Mode(1)
        mov     1,d0
        call    s_7e68d92d,[d2,d3,a2,a3],24     # the level
        movbu   (LEVEL_C),d0
        cmp     1,d0
        bne     1f
        inc     d0
        movbu   d0,(3,a3)
1:      ret     [d2,d3],24

        .section .hookl,"ax"                    # L_GUI's second `mov (live_on),d0; cmp 1,d0; beq 6f`
        jmp     L_WEB

        .section .hookw,"ax"                    # builder B, 0x7F0899AA: 7 bytes
        call    REG_W,[d2,d3,a2,a3],20
