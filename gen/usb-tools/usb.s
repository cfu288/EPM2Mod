# usb.s: two PTP operations for USB live view, written by EPM2Mod for the E-PM2 v1.6 (our code).
# The ideas of a PTP memory-read operation (0x9484 peek) and of starting shooting from the PC sub-app by sending the
# link callback's status 50 come from Mark One by Charlie Gleason (MIT, https://github.com/superhighfives/mark-one);
# no Mark One code is copied here.
#
# mkspec.py links this file in overlay B's 0xFF tail and defines EV_REG, EV_PEEK, EV_LIVE, EV_GATHER (event ids).
# Overlay B is copied from flash at every normal start; nothing here runs until a USB connection builds an op list.
#
# REG_A and REG_B take the place of the first 7 bytes of one registration in builder A (Storage, 0x7F089754) and
# builder B (MTP, 0x7F08993C): each registers 0x9484, 0x9487 and 0x9488, then loads the registers those 7 bytes set and
# returns to the rest of the stock registration. Both are entered with `call ...,[d2,d3,a2,a3],20`, whose `ret`
# gives the builder back d2, d3, a2 and a3.

# Handlers are entered by the PTP dispatcher with `calls (a2)` (0x7F08ED72): a0 = request (parameters from +16),
# a1 = response (code u16 at +0, parameter count at +12).

# mkspec.py gives the call targets as linker symbols (a numeric target would be assembled unrelocated):
#   REGISTER 0x7F08E975 (d0 op, d1 phase 0 none or 1 camera to host, a1 no-session flag, a0 handler),
#   PTP_SEND 0x7F08EAF5 (a0 data, d0 this piece, d1 total),
#   PC_CALLBACK 0x7ECE0A5F (the link callback 0x7ECE0A5A after its movm, as nfPcCbk calls it at 0x7ECE0D75).
        .equ    PC_OBJECT, 0x605EFEB0           # the PC object word that nfPcCbk passes to the callback
        .equ    PC_VTABLE, 0x7EED03BC           # the PC object's class (its constructor 0x7ECD11F2)
        .equ    MAXLEN, 0x200000                # 2 MiB: one 1024 x 768 x 2 video page is 0x180000
        .equ    OK, 0x2001
        .equ    BUSY, 0x2019
        .equ    BAD_PARAMETER, 0x201D
        .equ    PAGE0, 0xBD73E000               # the two video pages (uncached view), 0x180000 bytes each
        .equ    PAGE1, 0xBD8BE000
        .equ    IMAGE, 0xF0000                  # lines 0-479 of a page (2,048 bytes each); gather reads only these
        .equ    SPARE, 0x90000                  # lines 480-767: gather's copy, sent from there

        .text
REG_A:                                          # builder A, 0x7F0898D6: `mov 0x9117,d0; clr d1` (7 bytes)
        clr     d2                              # the log's builder: 0 = A
        bra     ours
REG_B:                                          # builder B, 0x7F089941: `mov 0x1001,d0; mov 1,d1; mov 1,a1` (7 bytes)
        mov     1,d2                            # 1 = B
ours:
        mov     0x9484,d0                       # peek: camera to host, needs a session
        mov     1,d1
        mov     0,a1
        mov     peek,a0
        call    REGISTER,[d2,d3,a2,a3],20
        mov     0x9487,d0                       # live: no data, needs a session
        clr     d1
        mov     0,a1
        mov     live,a0
        call    REGISTER,[d2,d3,a2,a3],20
        mov     0x9488,d0                       # gather: camera to host, needs a session
        mov     1,d1
        mov     0,a1
        mov     gather,a0
        call    REGISTER,[d2,d3,a2,a3],20
        mov     d2,d1                           # usb_tools_reg: the builder
        mov     0,a0
        mov     EV_REG,d0
        call    log_put,[],0
        cmp     0,d2
        bne     1f
        mov     0x9117,d0                       # builder A's 7 bytes
        clr     d1
        ret     [d2,d3,a2,a3],20
1:      mov     0x1001,d0                       # builder B's 7 bytes
        mov     1,d1
        mov     1,a1
        ret     [d2,d3,a2,a3],20

# peek: parameter 1 = address, parameter 2 = length. Sends `length` bytes from `address` and answers 0x2001.
# It answers 0x201D, sends nothing and writes usb_peek_refused when the address is odd, is not in the uncached view
# 0x80000000-0xBFFFFFFF, the length is 0 or over MAXLEN, or the range runs past 0xC0000000.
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
        bne     refuse
        cmp     0,d3
        beq     refuse
        cmp     MAXLEN,d3
        bhi     refuse
        mov     d2,d0
        add     d3,d0                           # end of the range
        bcs     refuse                          # wrapped past 0xFFFFFFFF
        cmp     0xC0000000,d0
        bhi     refuse
        mov     d2,a0                           # data
        mov     d3,d0                           # this piece: all of it
        mov     d3,d1                           # total
        call    PTP_SEND,[d2,d3,a2,a3],24
        mov     OK,a3
        bra     answer
refuse:
        mov     d2,d1                           # usb_peek_refused: address, length
        mov     d3,a0
        mov     EV_PEEK,d0
        call    log_put,[],0
answer:
        mov     a3,d0
        movhu   d0,(a2)
        clr     d0
        mov     d0,(12,a2)                      # no response parameters
        ret     [d2,d3,a2,a3],24

# live: parameter 1 = 1 or 2. In the PC sub-app, sends the link callback's status 50 with that parameter (event
# 0x0300004F or 0x03000050, which the connected state 0x6004 hands to startCameraControl: request 28, shooting) and
# answers 0x2001. Answers 0x201D for another parameter, and 0x2019 when the PC object word is 0 or its object is not
# of the PC class. Writes usb_live_start each time.
live:
        movm    [d2,d3,a2,a3],(sp)
        add     -8,sp
        mov     a1,a2                           # response
        mov     (16,a0),d3                      # parameter
        mov     (PC_OBJECT),a3
        mov     BAD_PARAMETER,d2
        mov     d3,d0
        add     -1,d0
        cmp     1,d0
        bhi     done                            # not 1 or 2
        mov     BUSY,d2
        cmp     0,a3
        beq     done
        mov     (a3),d0
        cmp     PC_VTABLE,d0
        bne     done
        mov     a3,a0                           # the callback: a0 object, d0 group 2, d1 status 50, a1 parameter
        mov     2,d0
        mov     50,d1
        mov     d3,a1
        call    PC_CALLBACK,[d2,a2],32
        mov     OK,d2
done:
        mov     d2,d1                           # usb_live_start: answer | parameter << 16, the object word
        mov     d3,d0
        asl     16,d0
        or      d0,d1
        mov     a3,a0
        mov     EV_LIVE,d0
        call    log_put,[],0
        mov     d2,d0
        movhu   d0,(a2)
        clr     d0
        mov     d0,(12,a2)
        ret     [d2,d3,a2,a3],24

# gather: parameter 1 = address, 2 = rows, 3 = row bytes, 4 = stride. Copies `rows` rows of `row bytes` bytes, one
# every `stride` bytes from `address`, into lines 480-767 of the same video page (which live view does not fill), then
# sends them as one block and answers 0x2001. The copy takes a few milliseconds, so the frame sent is one picture
# even while the camera writes the page. It answers 0x201D, copies and sends nothing, and writes usb_gather_refused
# unless: the address lies in lines 0-479 of a video page; address, row bytes and stride are multiples of 4; rows is
# 1 to 480; row bytes is 4 to the stride; the stride is at most 2,048; the last row ends in line 479; and the block
# fits in lines 480-767.
gather:
        movm    [d2,d3,a2,a3],(sp)
        add     -20,sp                          # (8,sp) stride, (12,sp) page, (16,sp) offset, then the total
        mov     a1,a2                           # response
        mov     (16,a0),a3                      # address
        mov     (20,a0),d2                      # rows
        mov     (24,a0),d3                      # row bytes
        mov     (28,a0),d0                      # stride
        mov     d0,(8,sp)
        mov     a3,d1
        or      d3,d1
        or      d0,d1
        and     3,d1
        bne     grefuse
        cmp     0,d2
        beq     grefuse
        cmp     480,d2
        bhi     grefuse
        cmp     0,d3
        beq     grefuse
        cmp     d0,d3                           # row bytes over the stride
        bhi     grefuse
        cmp     2048,d0
        bhi     grefuse
        mov     PAGE0,d1
        mov     a3,d0
        sub     d1,d0                           # offset in page 0
        cmp     IMAGE,d0
        bcs     1f
        mov     PAGE1,d1
        mov     a3,d0
        sub     d1,d0                           # offset in page 1
        cmp     IMAGE,d0
        bcc     grefuse
1:      mov     d1,(12,sp)                      # the page
        mov     d0,(16,sp)                      # the offset
        mov     d2,d1
        add     -1,d1
        mov     (8,sp),d0
        mul     d0,d1                           # (rows - 1) * stride
        add     d3,d1
        mov     (16,sp),d0
        add     d0,d1                           # where the last row ends
        cmp     IMAGE,d1
        bhi     grefuse
        mov     d2,d1
        mul     d3,d1                           # the total
        cmp     SPARE,d1
        bhi     grefuse
        mov     d1,(16,sp)
        mov     (12,sp),d0
        add     IMAGE,d0
        mov     d0,a1                           # the copy's start
        mov     a3,a0
grow:   mov     d3,d0
gword:  mov     (a0),d1
        mov     d1,(a1)
        inc4    a0
        inc4    a1
        add     -4,d0
        bne     gword
        mov     (8,sp),d0
        add     d0,a3                           # the next row
        mov     a3,a0
        add     -1,d2
        bne     grow
        mov     (12,sp),d0
        add     IMAGE,d0
        mov     d0,a0                           # data
        mov     (16,sp),d0                      # this piece: all of it
        mov     d0,d1                           # total
        call    PTP_SEND,[d2,d3,a2,a3],24
        mov     OK,d0
        bra     ganswer
grefuse:
        mov     a3,d1                           # usb_gather_refused: address, rows << 16 | row bytes
        mov     d2,d0
        asl     16,d0
        or      d3,d0
        mov     d0,a0
        mov     EV_GATHER,d0
        call    log_put,[],0
        mov     BAD_PARAMETER,d0
ganswer:
        movhu   d0,(a2)
        clr     d0
        mov     d0,(12,a2)
        ret     [d2,d3,a2,a3],36

        .section .hooka,"ax"                    # builder A, 0x7F0898D6: 7 bytes
        call    REG_A,[d2,d3,a2,a3],20

        .section .hookb,"ax"                    # builder B, 0x7F089941: 7 bytes
        call    REG_B,[d2,d3,a2,a3],20
