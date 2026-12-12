# ramtools.s: the RAM test's 512-byte blob, written by EPM2Mod for the E-PM2 v1.6 (our code).
# The idea of a PTP memory-read operation comes from Mark One by Charlie Gleason (MIT,
# https://github.com/superhighfives/mark-one); no Mark One code is copied here.
#
# `file memload EPM2RAM.BIN 7f092180 512` copies the blob over overlay B's three firmware-update handlers in RAM:
#   +0x000  0x7F092180  was 0x9124 GetLanguageCode (camera to host)  -> peek
#   +0x0F4  0x7F092274  was 0x9119 SendObjectSplit (host to camera)  -> answers 0x2005 (not supported)
#   +0x1A2  0x7F092322  was 0x9121 FirmwareCheck (no data)            -> answers 0x2005 (not supported)
# The op list keeps each operation's number and data phase; only the code behind the three pointers changes.
# A power-off undoes it: a normal start copies overlay B from flash again.
#
# peek: parameter 1 = address, parameter 2 = length. Sends `length` bytes from `address` and answers 0x2001.
# It answers 0x201D (invalid parameter) and sends nothing when the address is odd, is not in the uncached view
# 0x80000000-0xBFFFFFFF, the length is 0 or over MAXLEN, or the range runs past 0xC0000000.
# Handlers are entered by the PTP dispatcher with `calls (a2)` (0x7F08ED72): a0 = request (parameters from +16),
# a1 = response (code u16 at +0, parameter count at +12).

        .am33_2
        .text
        .global peek

        .set    MAXLEN, 0x200000                # 2 MiB: one 1024 x 768 x 2 video page is 0x180000
        .set    OK, 0x2001
        .set    NOT_SUPPORTED, 0x2005
        .set    BAD_PARAMETER, 0x201D

peek:
        movm    [d2,d3,a2,a3],(sp)
        add     -8,sp
        mov     a1,a2                           # response (the send keeps a2: it is in the call's list)
        mov     (16,a0),d2                      # address
        mov     (20,a0),d3                      # length
        mov     BAD_PARAMETER,a3
        mov     d2,d0
        and     0xC0000001,d0                   # top two bits 10 and even
        cmp     0x80000000,d0
        bne     answer
        cmp     0,d3
        beq     answer
        cmp     MAXLEN,d3
        bhi     answer
        mov     d2,d0
        add     d3,d0                           # end of the range
        bcs     answer                          # wrapped past 0xFFFFFFFF
        cmp     0xC0000000,d0
        bhi     answer
        mov     d2,a0                           # data
        mov     d3,d0                           # this piece: all of it
        mov     d3,d1                           # total
        call    ptp_send,[d2,d3,a2,a3],24
        mov     OK,a3
answer:
        mov     a3,d0
        movhu   d0,(a2)
        clr     d0
        mov     d0,(12,a2)                      # no response parameters
        ret     [d2,d3,a2,a3],24

        .org    0xF4
split:                                          # 0x9119: refused while the blob is loaded
        movm    [d2],(sp)
        mov     NOT_SUPPORTED,d2
        movhu   d2,(a1)
        clr     d2
        mov     d2,(12,a1)
        ret     [d2],4

        .org    0x1A2
check:                                          # 0x9121: refused while the blob is loaded
        movm    [d2],(sp)
        mov     NOT_SUPPORTED,d2
        movhu   d2,(a1)
        clr     d2
        mov     d2,(12,a1)
        ret     [d2],4

        .org    0x200
