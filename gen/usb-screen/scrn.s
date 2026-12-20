# scrn.s: the camera's backlight over USB in MTP, run by the camera itself, written by EPM2Mod for the E-PM2 v1.6
# (our code). mkspec.py defines the addresses (.equ) and the stock calls s_XXXXXXXX.
#
# S_GUI runs at the end of usb-lcd's L_GUI (log-menu's T_GUI, task CA_MAIN: every GUI state change and key event).
# In MTP it writes SCRN into task USRTEST_C's entry (the kernel's control block) and starts that task once. SCRN looks twice a second at the PC state, our session (live_on), the
# GUI state and the stock Backlit LCD level word:
#   - MTP, no session, in the PC screens (0x6003-0x6005) or live view (0x5100): the level goes to 1 (the stock timer
#     ran out) -> backlight off (action 1); it goes back to 0 (a key: the stock wake) -> backlight on (action 2);
#   - our session in a shooting state (0x5xxx): backlight off (action 3), sent again every 5 s, as the camera lights it
#     again (#179);
#   - our session ends (live_on 1 -> 0): backlight on (action 4); usb-lcd then starts the timer again (its action 6);
#   - another GUI state (a menu, the update screens) while we hold it off: backlight on (action 5);
#   - not MTP any more (Storage, unplugged): backlight on if we held it off (action 6), and SCRN ends;
#   - the control block's entry word is neither the stock one nor SCRN: no task (action 7, result = the word).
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
        call    s_7e449541,[d2,d3],12           # OlyTaSt(USRTEST_C)
9:      mov     d2,psw
        nop
        nop
        movm    (sp),[d2,d3,other]
        jmp     R_GUI

SCRN:                                           # task USRTEST_C's entry: runs while the camera is in MTP
        movm    [d2,d3,a2,a3],(sp)
        add     -16,sp
        mov     RUN,a3                          # the flags: RUN +0, OFF +1, LIVE +3, TICKS +4 (the stock calls keep a3)
        clr     d0
        movbu   d0,(1,a3)
        movbu   d0,(3,a3)
        movbu   d0,(4,a3)
loop:   mov     500,d0
        call    s_7e449605,[d2],8               # OlyTaDl(500 ms)
        mov     (PC_STATE),d0
        cmp     2,d0
        bne     leave
        movhu   (GUI_U),d3                      # the GUI state (the card runner's copy, set at each change)
        mov     (LIVE_ON_U),d0
        cmp     1,d0
        bne     2f
        mov     1,d0                            # our session
        movbu   d0,(3,a3)
        mov     d3,d0
        lsr     12,d0
        cmp     5,d0                            # a shooting state: streaming
        bne     loop
        movbu   (4,a3),d0
        inc     d0
        movbu   d0,(4,a3)
        movbu   (1,a3),d1
        cmp     0,d1
        beq     1f                              # not off yet: now
        cmp     10,d0                           # off: again every 10 ticks (5 s)
        bcs     loop
1:      clr     d0
        movbu   d0,(4,a3)
        movbu   (1,a3),d1
        mov     1,d0
        movbu   d0,(1,a3)
        cmp     0,d1
        bne     3f                              # sent again: no record
        mov     3,d2
        clr     d0
        call    light,[d2,d3],24
        bra     loop
3:      clr     d0
        call    quiet,[d2,a2],24
        bra     loop
2:      movbu   (3,a3),d0                       # no session of ours
        cmp     0,d0
        beq     4f
        clr     d0                              # it just ended
        movbu   d0,(3,a3)
        mov     4,d2
        bra     on
4:      mov     d3,d0
        add     -0x6003,d0
        cmp     2,d0
        bls     5f                              # 0x6003-0x6005
        cmp     0x5100,d3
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
leave:  movbu   (1,a3),d1
        cmp     0,d1
        beq     8f
        clr     d0
        movbu   d0,(1,a3)
        mov     6,d2
        mov     1,d0
        call    light,[d2,d3],24
8:      clr     d0
        movbu   d0,(0,a3)
        ret     [d2,d3,a2,a3],32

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
