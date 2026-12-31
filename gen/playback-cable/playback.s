# playback.s: playback over USB, and a list of photos that is right after the computer changed the card. Written by EPM2Mod
# for the E-PM2 v1.6 (our code). mkspec.py defines the names that are not here; PLAN.md has the design.
#
# The camera keeps a list of the card's photos. Olympus reads it again (MOUNT) at a start, at a card change, after a format
# and at each MTP OpenSession, but not after an MTP DeleteObject: with the cable in, stock never opens playback. Our
# playback does, so P_DEL and P_CW set `flag`, and playback or a menu reads the list again before it opens.
        .equ    PC_STATE, 0x605EFE80            # the USB mode that the PC sub-app chose: 2 = MTP
        .equ    WRITES_OFF_U, 0xBF0EB7FC        # overlay B, loaded in mode 2: not 0 in a webcam session
        .equ    GUI_U, 0xBE4FD096               # the GUI state
        .equ    LIST_U, 0xA053C688              # the list's state: 2 = open, 3 = a photo is being added
        .equ    TOTAL, 0x6053C4E4               # the number of photos in the list
        .equ    OWNER_U, 0xA06E02AC             # the task that holds MTP's card lock, or 0
        .equ    TRIES, 20                       # how often PLAY tries, 100 ms apart

        .section .play,"ax"
P_PLAY:                                         # a2 = the handler's output; startPlay's `ret` restores a2 and a3
        mov     (PC_STATE),d1
        mov     0,a0
        cmp     2,d1
        bne     1f
        mov     (WRITES_OFF_U),a0
        cmp     0,a0
        bne     1f
        mov     TRIES,d0
        call    REBUILD,[d2,d3,a2,a3],28
        mov     0,a0
        mov     2,d1
        cmp     0,d0
        bne     1f                              # the list is old: no photos
        mov     0x102,d1                        # MTP and no webcam session: no event 99, so the photos
        bra     2f
1:      extbu   d1
        mov     99,d0
        mov     d0,(52,a2)
2:      mov     EV_PLAY,d0
        call    log_put,[],0
        jmp     BACK

P_GUI:                                          # d0 = the GUI state; the hook after it needs d0, a0 and a1
        mov     (PC_STATE),d1
        cmp     2,d1
        bne     3f
        mov     (flag_u),d1
        cmp     0,d1
        beq     3f
        jmp     P_OPEN
3:      jmp     CHAIN

        .section .site,"ax"
        jmp     P_PLAY
        .section .gui,"ax"
        jmp     P_GUI

        .section .ops,"ax"
P_DEL:                                          # DeleteObject in MTP: a0 = the request, a1 = the answer
        movhu   (GUI_U),d0
        lsr     8,d0
        cmp     0x57,d0
        beq     4f
        lsr     4,d0
        cmp     3,d0
        beq     4f
        add     -4,sp
        call    s_DELETE,[],0
        bra     changed
4:      mov     0x2019,d0                       # busy: nothing is deleted
        movhu   d0,(a1)
        clr     d0
        mov     d0,(12,a1)
        mov     (16,a0),d1
        movhu   (GUI_U),d0
        mov     d0,a0
        mov     EV_REFUSED,d0
        add     -4,sp
        call    log_put,[],0
        ret     [],4

P_CW:                                           # cardwrite: mode 3 closes a file, and 4 removes one
        add     -4,sp
        call    CARDW,[],0
changed:
        mov     1,d0
        mov     d0,(flag_u)
        ret     [],4

        .section .open,"ax"
# P_OPEN: P_GUI's way when the card has changed: read the list again when a menu or playback shows, without waiting
P_OPEN:
        mov     d0,d1
        lsr     8,d1
        cmp     0x57,d1
        beq     1f
        lsr     4,d1
        cmp     3,d1
        bne     2f
1:      add     -16,sp
        mov     d0,(4,sp)
        mov     a0,(8,sp)
        mov     a1,(12,sp)
        clr     d0
        call    REBUILD,[d2,d3,a2,a3],28
        mov     (4,sp),d0
        mov     (8,sp),a0
        mov     (12,sp),a1
        add     16,sp
2:      jmp     CHAIN

        .section .rebuild,"ax"
# REBUILD: d0 = how often to try again when a file is being written. Returns 0 when the list is right.
REBUILD:
        mov     d0,d3
        mov     d0,a3
        mov     (TOTAL),d2
        mov     (flag_u),d0
        cmp     0,d0
        beq     9f
1:      movhu   (LIST_U),d0
        cmp     2,d0
        bne     5f
        mov     (HANDLE_U),d0                   # cardwrite's open file: MOUNT would close it
        mov     (OWNER_U),d1
        or      d1,d0
        bne     5f
        mov     -1,d0
        call    s_LOCK,[d2,d3,a2],20
        clr     d0
        mov     d0,(flag_u)
        call    s_MOUNT,[d2,d3,a2],16
        exthu   d0
        mov     d0,(8,sp)
        cmp     0,d0
        bne     3f
        call    s_CLEAR,[],4                    # else a power-off saves this list, and the next start does not scan
        bra     4f
3:      mov     d0,(flag_u)                     # not 0: try again at the next key
4:      call    s_UNLOCK,[],8
7:      jmp     LIST_LOG
5:      cmp     0,d3
        beq     6f
        add     -1,d3
        mov     100,d0
        call    s_SLEEP,[d2],8
        bra     1b
6:      mov     0xffff,d0
        mov     d0,(8,sp)
        cmp     0,a3                            # P_GUI comes here at each key: only PLAY writes that
        bne     7b
9:      ret     [d2,d3,a2,a3],28                # d0 as it is

        .section .listlog,"ax"
LIST_LOG:                                       # REBUILD's end: d2 = the photos before it, (8,sp) = the result
        mov     (TOTAL),d0
        asl     16,d0
        exthu   d2
        or      d2,d0
        mov     d0,a0
        mov     (8,sp),d1
        mov     EV_LIST,d0
        call    log_put,[],0
        mov     (8,sp),d0
        ret     [d2,d3,a2,a3],28

        .balign 4
flag:   .long   0                               # not 0: the card changed over USB since the list was read
        .equ    flag_u, flag + 0x40000000       # the uncached view: data in a code page
