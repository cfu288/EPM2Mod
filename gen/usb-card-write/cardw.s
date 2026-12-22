# cardw.s: card file writes over USB mode MTP, written by EPM2Mod for the E-PM2 v1.6 (our code).
#
# Stock firmware has no operation that writes a card file over USB: SendObjectInfo and SendObject (0x100C, 0x100D)
# are registered only in builders C (PictBridge) and D (X3C), whose handlers pass DPS and X3C requests to their
# protocol tasks, and builder B (MTP) has neither (experiments/2026-12-19-usb-card-write/NOTES.md). REG_C takes the place
# of builder B's 7 bytes `mov 0x1005,d0; mov 1,d1; mov 0,a1` (0x7F089987) and registers 0x948B cardwrite (host to
# camera, needs a session). cardwrite writes the file through the camera's own file system (fileif_*), so the camera
# stays the only writer of the card.
#
# 0x948B, parameter 1 = mode, data = the mode's bytes:
#   1 open:  data = a path (at most 64 B, ASCII); it must match an entry of `allow`. Makes C:\DCOLYMP for entry 0,
#            closes a file left open, removes the path's file and opens the path with "w" (a new file). Answers 0x2001 [entry].
#   2 write: data = the next bytes of the open file, written in pieces of BUFSZ. Answers 0x2001 [bytes so far].
#   3 close: no data needed. Closes the file. Answers 0x2001 [bytes written].
#   4 remove: data = a path of `allow`; removes that file. Answers 0x2001 [entry] (also when there was no such file:
#            fileif_remove answers 0 then, lab), or 0x2002 when the file system refuses (a locked card).
# Refusals answer 0x201D and change nothing: no allow-list match, no open file, another mode. Errors answer 0x2002:
# no buffer, the open failed (no card, card locked or full), a short write or a failed receive (the file is closed
# then). The data phase is always read to its end. Debug Log: usb_card_open, usb_card_close, usb_card_refused,
# usb_card_remove, usb_card_error.
#
# The data phase is received into a buffer of the stock PTP data pool (0x7F08EAA5: two 256 KiB buffers from 0xBDEC0000,
# released with 0x7F08EACE), as the stock data-phase handlers 0x7F08B56E, 0x7F08CFB0, 0x7F0924FB and 0x7F0943E2 do. The
# stock receive helper 0x7F08EC2E (through 0x7F08F226) takes only a buffer at an even address with bit 30 clear
# (0x7F08F4AB); for any other it moves nothing and answers 0. A `scheap` block (0x7E507325, 0x600B26C0 on the camera)
# has bit 30 set: webcam-9 to webcam-14 received nothing and refused every path (usb_card_refused reason 1, bytes 0).
# mkspec.py defines EV_OPEN, EV_CLOSE, EV_REFUSED, EV_ERROR, REGISTER, log_put and the stock calls s_XXXXXXXX.
        .equ    OK, 0x2001
        .equ    GENERAL_ERROR, 0x2002
        .equ    BAD_PARAMETER, 0x201D
        .equ    BUFSZ, 16384                    # the bytes received and written per piece (the buffer has 256 KiB)
        .equ    PATHMAX, 64                     # even: 0x7F08EC2E takes an odd length only for the last bytes

        .text
REG_C:                                          # entered with `call REG_C,[d2,d3,a2,a3],20`
        mov     0x948B,d0                       # cardwrite: host to camera, needs a session
        mov     2,d1
        mov     0,a1
        mov     cardw,a0
        call    REGISTER,[d2,d3,a2,a3],20
        call    closef,[],4                     # a file left open by a link that ended
        mov     0x1005,d0                       # the 7 bytes of the hook site
        mov     1,d1
        mov     0,a1
        ret     [d2,d3,a2,a3],20

# cardw: d2 = mode, d3 = bytes left in the data phase, a2 = response, a3 = the buffer; (0,sp) the answer code,
# (4,sp) the answer's parameter, (8,sp) a refusal or error reason
cardw:
        movm    [d2,d3,a2,a3],(sp)
        add     -16,sp
        mov     a1,a2
        mov     (16,a0),d2                      # mode
        call    0x7f08ebb8,[d2,a2],16           # the data phase's length
        mov     d0,d3
        call    0x7f08eaa5,[],0                 # a buffer of the PTP data pool, or 0
        mov     a0,a3
        cmp     0,a3
        bne     1f
        mov     6,d0                            # error 6: no buffer (the data stays unread: nowhere to put it)
        bra     error_nobuf
1:      cmp     1,d2
        beq     open
        cmp     4,d2                            # remove reads and matches its path as open does
        beq     open
        cmp     2,d2
        beq     write
        cmp     3,d2
        beq     close
        call    drain,[],4
        mov     5,d0                            # refusal 5: another mode
        bra     refuse

open:
        mov     d3,d0                           # read at most PATHMAX bytes of the path
        cmp     PATHMAX,d0
        bls     1f
        mov     PATHMAX,d0
1:      mov     d0,(4,sp)
        call    rx,[],4                         # d0 bytes to a3
        cmp     0,d0
        beq     rxfail
        mov     (4,sp),d0
        mov     a3,a0
        add     d0,a0
        clr     d1
        movbu   d1,(a0)                         # end the path
        call    drain,[],4
        mov     allow,a0                        # match: (8,sp) = the entry
        clr     d0
        mov     d0,(8,sp)
2:      movbu   (a0),d0
        cmp     0,d0
        beq     3f                              # end of the list: no match
        call    match,[d2,a2],12                # a0 = pattern, a3 = path; d0 = 1 when they match; a0 = next pattern
        cmp     0,d0
        bne     4f
        mov     (8,sp),d0
        inc     d0
        mov     d0,(8,sp)
        bra     2b
3:      mov     1,d0                            # refusal 1: not an allowed path
        bra     refuse
4:      mov     (8,sp),d0
        mov     d0,(4,sp)
        cmp     4,d2
        beq     remove
        call    closef,[],4                     # a file left open
        mov     (4,sp),d0
        cmp     0,d0
        bne     6f
        mov     dcolymp,a0                      # entry 0 is in C:\DCOLYMP, which a card may not have yet
        clr     d0
        call    0x7e5c5407,[],16                # fileif_mkdir; an existing folder answers an error, which is fine
6:      mov     a3,a0                           # the file system's "w" does not open a file that exists (lab):
        call    0x7e5c53d8,[],12                # fileif_remove it first; no file answers an error, which is fine
        mov     a3,a0
        mov     wmode,a1
        call    0x7e5c52dc,[],20                # fileif_fopen(path, "w") -> a0 = handle or 0
        mov     a0,d0
        mov     d0,(handle_u)
        cmp     0,d0
        bne     7f
        mov     3,d0                            # error 3: the open failed
        bra     error
7:      clr     d0
        mov     d0,(total_u)
        mov     (4,sp),d1                       # usb_card_open: entry | answer << 16, handle
        mov     OK << 16,d0
        or      d0,d1
        mov     (handle_u),a0
        mov     EV_OPEN,d0
        call    log_put,[],0
        bra     answer

write:
        mov     (handle_u),d0
        cmp     0,d0
        bne     1f
        call    drain,[],4
        mov     2,d0                            # refusal 2: no open file
        bra     refuse
1:      cmp     0,d3
        beq     3f
        mov     d3,d0                           # this piece
        cmp     BUFSZ,d0
        bls     2f
        mov     BUFSZ,d0
2:      mov     d0,(8,sp)
        call    rx,[],4
        cmp     0,d0
        beq     6f
        mov     a3,a0
        mov     1,d0
        mov     (8,sp),d1
        mov     (handle_u),a1
        call    0x7e5c5339,[],24                # fileif_fwrite(buffer, 1, bytes, handle) -> bytes written
        mov     (total_u),d1
        add     d0,d1
        mov     d1,(total_u)
        mov     (8,sp),d1
        cmp     d1,d0
        beq     1b
        mov     4,d0                            # error 4: a short write (the card is full)
        bra     7f
6:      mov     7,d0                            # error 7: the receive failed (nothing is written)
7:      mov     d0,(4,sp)
        call    drain,[],4
        call    closef,[],4
        mov     (4,sp),d0
        bra     error
3:      mov     (total_u),d0
        mov     d0,(4,sp)
        bra     answer

# remove: the path matched entry (4,sp). A file open on that path is closed first. fileif_remove's result 0 answers
# 0x2001 [entry] (a missing file too); any other (a locked card) answers 0x2002. Writes usb_card_remove either way.
remove:
        call    closef,[],4
        mov     a3,a0
        call    0x7e5c53d8,[],12                # fileif_remove(path) -> 0 when removed
        mov     d0,a0                           # usb_card_remove: entry | answer << 16, the file system's result
        mov     d0,(8,sp)
        mov     (4,sp),d1
        cmp     0,d0
        bne     2f
        mov     OK << 16,d0
        bra     3f
2:      mov     GENERAL_ERROR << 16,d0
3:      or      d0,d1
        mov     EV_REMOVE,d0
        call    log_put,[],0
        mov     (8,sp),d0
        cmp     0,d0
        beq     answer
        mov     GENERAL_ERROR,d0
        bra     reply

close:
        call    drain,[],4
        mov     (handle_u),d0
        cmp     0,d0
        bne     1f
        mov     2,d0                            # refusal 2: no open file
        bra     refuse
1:      mov     d0,a0
        call    0x7e5c5308,[],12                # fileif_fclose
        clr     d0
        mov     d0,(handle_u)
        mov     (total_u),d1                    # usb_card_close: bytes written, answer
        mov     d1,(4,sp)
        mov     OK,a0
        mov     EV_CLOSE,d0
        call    log_put,[],0
        bra     answer

rxfail:                                         # error 7: the receive of the path failed; nothing changes
        mov     7,d0
        bra     error
refuse:                                         # d0 = reason
        mov     d0,d1                           # usb_card_refused: mode | reason << 16, bytes of the data phase
        asl     16,d1
        or      d2,d1
        mov     d3,a0
        mov     EV_REFUSED,d0
        call    log_put,[],0
        mov     BAD_PARAMETER,d0
        bra     reply
error:                                          # d0 = reason
        mov     d0,(8,sp)
        call    drain,[],4
        mov     (8,sp),d0
error_nobuf:
        mov     d0,d1                           # usb_card_error: mode | reason << 16, bytes written so far
        asl     16,d1
        or      d2,d1
        mov     (total_u),a0
        mov     EV_ERROR,d0
        call    log_put,[],0
        mov     GENERAL_ERROR,d0
        bra     reply
answer:
        mov     (4,sp),d0                       # one response parameter
        mov     d0,(16,a2)
        mov     1,d0
        mov     d0,(12,a2)
        mov     OK,d0
        movhu   d0,(a2)
        bra     free
reply:
        movhu   d0,(a2)
        clr     d0
        mov     d0,(12,a2)                      # no response parameters
free:
        cmp     0,a3
        beq     1f
        mov     a3,a0
        call    0x7f08eace,[a2],4               # release the pool buffer
1:      clr     d0
        ret     [d2,d3,a2,a3],32

# closef: close the open file, if any (fileif_fclose), and clear the handle. Changes d0, d1, a0, a1.
closef:
        mov     (handle_u),d0
        cmp     0,d0
        beq     1f
        mov     d0,a0
        call    0x7e5c5308,[],12                # fileif_fclose
        clr     d0
        mov     d0,(handle_u)
1:      ret     [],4

# rx: read d0 bytes of the data phase to a3; d3 -= d0; d0 = 1 when received, 0 when not (0x7F08EC2E's answer).
# drain: read the rest in pieces, keep nothing.
rx:
        sub     d0,d3
        mov     a3,a0
        call    0x7f08ec2e,[d2,d3,a2],20
        ret     [],4
drain:
        cmp     0,d3
        beq     2f
        mov     d3,d0
        cmp     BUFSZ,d0
        bls     1f
        mov     BUFSZ,d0
1:      call    rx,[],4
        bra     drain
2:      ret     [],4

# match: a0 = a pattern (0-terminated), a3 = the path. '#' takes a digit, '?' a character other than '\' and 0; any
# other character itself. Returns d0 = 1 on a match, else 0; a0 = the next pattern. Changes d1; keeps d2, d3, a2, a3
# (entered with `call match,[d2,a2],12`).
match:
        mov     a3,a2
        mov     1,d2                            # a match until a character differs
1:      movbu   (a0),d0
        inc     a0
        cmp     0,d0
        beq     5f
        movbu   (a2),d1
        inc     a2
        cmp     '#',d0
        bne     2f
        cmp     '0',d1
        bcs     4f
        cmp     '9',d1
        bhi     4f
        bra     1b
2:      cmp     '?',d0
        bne     3f
        cmp     0,d1
        beq     4f
        cmp     '\\',d1
        beq     4f
        bra     1b
3:      cmp     d0,d1
        beq     1b
4:      clr     d2                              # differs: skip the rest of the pattern
        bra     1b
5:      movbu   (a2),d1                         # the path must end with the pattern
        cmp     0,d1
        beq     6f
        clr     d2
6:      mov     d2,d0
        ret     [d2,a2],12

allow:                                          # entry 0 must stay C:\DCOLYMP\... (open makes its folder)
        .asciz  "C:\\DCOLYMP\\E1019999.BIN"     # 0: the firmware update file
        .asciz  "C:\\EPM2LOOK.BIN"              # 1: the look pack (Load Looks)
        .asciz  "C:\\EPM2CMD.BIN"               # 2: a card runner script (Run Custom Script)
        .asciz  "C:\\DCIM\\###?????\\LUTC9999.ORF"  # 3: the LUT check's test RAW in a picture folder
        .byte   0
dcolymp:
        .asciz  "C:\\DCOLYMP"
wmode:
        .asciz  "w"
        .balign 4
handle:                                         # the open file, or 0
        .long   0
total:                                          # bytes written to it
        .long   0
        .equ    handle_u, handle + 0x40000000   # the uncached view: data in a code page
        .equ    total_u, total + 0x40000000

        .section .hookc,"ax"                    # builder B, 0x7F089987: 7 bytes
        call    REG_C,[d2,d3,a2,a3],20
