# usb.s: the PTP operations for USB live view, written by EPM2Mod for the E-PM2 v1.6 (our code).
# The ideas of a PTP memory-read operation (0x9484 peek) and of starting shooting from the PC sub-app by sending the
# link callback's status 50 come from Mark One by Charlie Gleason (MIT, https://github.com/superhighfives/mark-one);
# no Mark One code is copied here.
#
# mkspec.py links .text in overlay B's 0xFF tail and defines EV_REG, EV_PEEK, EV_LIVE, EV_NOLIMIT, EV_CLOSE, EV_SYNC, EV_WRAP
# (event ids). Overlay B is copied from flash at every normal start, so `writes_off` is 0 after power-on; nothing in .text
# runs until a USB connection builds an op list.
#
# Card writes off: while `writes_off` is not 0 and a PTP session is open, the movie writer reports each write as done,
# writes nothing and adds 1 to `writes_off` (so `writes_off` - 1 is the number of writes skipped, which the computer
# reads with peek), and a recording started for live view leaves the card as it was. live with bit 8 of its
# parameter sets `writes_off` to 1. These set it to 0: CloseSession (.hookc), TPC_OFF, the stock handler of the USB
# task's disconnect command (.hookd), a new op list (a new USB connection), and power-off (overlay B is copied again).
# The writer's test of the session word is a second guard for a link that ends without CloseSession: TPC_ON's set-up
# and the session teardowns 0x7F093413 and 0x7F0933B0 store 0 in it.
#
# REG_A and REG_B take the place of the first 7 bytes of one registration in builder A (Storage, 0x7F089754) and
# builder B (MTP, 0x7F08993C): each registers 0x9484, 0x9487, 0x948A and 0x9489, then loads the registers those 7 bytes set and
# returns to the rest of the stock registration. Both are entered with `call ...,[d2,d3,a2,a3],20`, whose `ret`
# gives the builder back d2, d3, a2 and a3.

# Handlers are entered by the PTP dispatcher with `calls (a2)` (0x7F08ED72): a0 = request (parameters from +16),
# a1 = response (code u16 at +0, parameter count at +12).

# mkspec.py gives the call targets as linker symbols (a numeric target would be assembled unrelocated):
#   REGISTER 0x7F08E975 (d0 op, d1 phase 0 none or 1 camera to host, a1 no-session flag, a0 handler),
#   PTP_SEND 0x7F08EAF5 (a0 data, d0 this piece, d1 total),
#   PC_CALLBACK 0x7ECE0A5F (the link callback 0x7ECE0A5A after its movm, as nfPcCbk calls it at 0x7ECE0D75),
#   FWRITE 0x7E5C5339 (fileif_fwrite: a0 data, d0 1, d1 size, a1 FILE*; returns the bytes written),
#   EVPOST 0x7E880F0C (posts an event word d0 with code d1, as the stock writer's error path does).
        .equ    SESSION, 0xA06E034C             # u16: 1 while a PTP session is open (CloseSession 0x7F0937BE)
        .equ    END_SESSION, 0x200              # live's parameter that ends our session
        .equ    OPEN_ONLY, 3                    # live's parameter that opens our session and starts nothing (usb-tools-6)
        .equ    PC_OBJECT, 0x605EFEB0           # the PC object word that nfPcCbk passes to the callback
        .equ    PC_VTABLE, 0x7EED03BC           # the PC object's class (its constructor 0x7ECD11F2)
        .equ    MAXLEN, 0x200000                # 2 MiB: one 1024 x 768 x 2 video page is 0x180000
        .equ    OK, 0x2001
        .equ    BUSY, 0x2019
        .equ    BAD_PARAMETER, 0x201D
        .equ    LIMIT, 0xA05B1D44               # the recorder's frame limit, ctx+40 (uncached view of 0x605B1D44)
        .equ    NOLIMIT, 7158278                # floor((2^32 - 1) / 600): 66 h at 29.97 fps

        .text
REG_A:                                          # builder A, 0x7F0898D6: `mov 0x9117,d0; clr d1` (7 bytes)
        clr     d2                              # the log's builder: 0 = A
        bra     ours
REG_B:                                          # builder B, 0x7F089941: `mov 0x1001,d0; mov 1,d1; mov 1,a1` (7 bytes)
        mov     1,d2                            # 1 = B
ours:
        mov     a1,(saved_a1_u)                 # the stock code after the hook site keeps a1 (REGISTER sets it)
        clr     d0                              # a new connection: card writes on, no live session
        mov     d0,(writes_off_u)
        mov     d0,(live_on_u)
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
        mov     0x948A,d0                       # nolimit: no data, needs a session
        clr     d1
        mov     0,a1
        mov     nolimit,a0
        call    REGISTER,[d2,d3,a2,a3],20
        call    REG_MORE,[d2,d3,a2,a3],20      # objsync, registered in segment 2
        mov     d2,d1                           # usb_tools_reg: the builder
        mov     0,a0
        mov     EV_REG,d0
        call    log_put,[],0
        mov     (saved_a1_u),a1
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

# live: parameter 1 = 1 or 2, plus 0x100 for card writes off. In the PC sub-app, sends the link callback's status 50
# with 1 or 2 (event 0x0300004F or 0x03000050, which the connected state 0x6004 hands to startCameraControl: request
# 28, shooting), sets `writes_off` to bit 8 of the parameter and answers 0x2001. Answers 0x201D for another parameter
# and 0x2019 when the PC object word is 0 or its object is not of the PC class; both leave `writes_off` as it was.
# With 3 (usb-tools-6) it only opens our session: live_on and the factory responder's session as below, so the shell
# answers over MTP, with no status 50 (the camera does not switch to shooting) and `writes_off` as it was.
# Writes usb_live_start each time.
live:
        movm    [d2,d3,a2,a3],(sp)
        add     -8,sp
        mov     a1,a2                           # response
        mov     (16,a0),d3                      # parameter
        mov     (PC_OBJECT),a3
        mov     BAD_PARAMETER,d2
        cmp     END_SESSION,d3
        bne     4f
        call    liveend,[],4                    # the computer ends its session (ImageCaptureCore keeps its own open)
        bra     3f                              # answer 0x2001
4:      cmp     OPEN_ONLY,d3
        beq     5f                              # our session only: no shooting, the write switch as it is
        mov     d3,d0
        and     0xFFFFFEFF,d0                   # without the writes-off bit
        add     -1,d0
        cmp     1,d0
        bhi     done                            # not 1, 2, 0x101 or 0x102
        mov     BUSY,d2
        cmp     0,a3
        beq     done
        mov     (a3),d0
        cmp     PC_VTABLE,d0
        bne     done
        mov     a3,a0                           # the callback: a0 object, d0 group 2, d1 status 50, a1 parameter
        mov     50,d1
        mov     d3,d0
        and     0xFF,d0
        mov     d0,a1
        mov     2,d0
        call    PC_CALLBACK,[d2,a2],32
        mov     d3,d0
        lsr     8,d0
        mov     d0,(writes_off_u)               # 1 with 0x100 (no write skipped yet), else 0
5:      mov     (live_on_u),d0
        cmp     0,d0
        bne     3f
        mov     1,d0
        mov     d0,(live_on_u)                  # our session holds live view: the shell answers over MTP too
        mov     0x1002,d0                       # the factory responder opens its session (as for the wrapper's)
        call    adjnote,[],4
3:      mov     OK,d2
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

# nolimit (0x948A, in the place of usb-tools-2's gather 0x9488, which the computer no longer used): parameter 1 = mode
# (0; parameters 2 and 3 are 0). While `writes_off` is not 0 and a PTP session is open, stores NOLIMIT in the
# recorder's frame limit, ctx+40 (set at each recording start by 0x7E6EDE08, compared each frame by 0x7E6EE006,
# which ends the recording at count - 15), and answers 0x2001; else stores nothing and answers 0x2019, so a recording
# that goes to the card keeps its stock limit. 0x201D for another mode. NOLIMIT is the largest value that the
# remaining-time conversion 0x7E681D87 (x 600, 32 bits) does not wrap. Writes usb_nolimit: the limit after, the answer.
# (usb-tools-9's modes 1 and 2 wrote the muxer's sample counts from this CPU; the muxer, on the other CPU, kept its
# cached counts, camera 2026-12-13. usb-tools-10 wraps the counts in the muxer's own call: vgate, agate.)
nolimit:
        movm    [d2,d3,a2,a3],(sp)
        add     -8,sp
        mov     a1,a2                           # response
        mov     (16,a0),d3                      # mode
        mov     BAD_PARAMETER,d2
        cmp     0,d3
        bne     9f
        mov     BUSY,d2
        movhu   (SESSION),d0
        cmp     1,d0
        bne     8f
        mov     (writes_off_u),d0
        cmp     0,d0
        beq     8f
        mov     NOLIMIT,d0
        mov     d0,(LIMIT)
        mov     OK,d2
8:      mov     (LIMIT),d1                      # usb_nolimit: the limit after, the answer
        mov     d2,a0
        mov     EV_NOLIMIT,d0
        call    log_put,[],0
9:      mov     d2,d0
        movhu   d0,(a2)
        clr     d0
        mov     d0,(12,a2)                      # no response parameters
        ret     [d2,d3,a2,a3],24

# close: replaces CloseSession's `clr d0; movhu d0,(SESSION)` (0x7F0937D1, the handler that builders A and B both
# register for 0x1003). Does those two things, clears `writes_off` and writes usb_session_close with the value it
# had (1 + the writes skipped); returns d0 = 0 and keeps d1, a0 and a1 as the handler had them.
close:
        mov     d1,(4,sp)
        mov     a0,(8,sp)
        mov     a1,(12,sp)
        mov     (live_on_u),d0
        cmp     0,d0
        beq     1f
        mov     0x1003,d0                       # and closes it again, as it does for the wrapper's CloseSession
        call    adjnote,[],4
1:      mov     (writes_off_u),d1               # usb_session_close: writes_off before, 0
        clr     d0
        mov     d0,(writes_off_u)
        mov     d0,(live_on_u)
        mov     0,a0
        mov     EV_CLOSE,d0
        call    log_put,[],0
        mov     (4,sp),d1
        mov     (8,sp),a0
        mov     (12,sp),a1
        clr     d0
        movhu   d0,(SESSION)
        ret     [],16

# tpcoff: replaces the first 7 bytes of TPC_OFF 0x7F089442 (`mov a0,a2; mov 0x7F0D3822,a0`, the format of its
# "[TPC]TPC_OFF" print), which the USB task's command dispatcher 0x7F089208 calls for command 2. Clears `writes_off`,
# then does those two moves (a2 is the caller's register: `ret` restores none) and keeps d0.
tpcoff:
        mov     d0,(4,sp)
        clr     d0
        mov     d0,(writes_off_u)
        mov     d0,(live_on_u)
        mov     (4,sp),d0
        mov     a0,a2
        mov     0x7F0D3822,a0
        ret     [],8

# adjnote: d0 = 0x1002 or 0x1003. The factory responder keeps its own session: the dispatcher's post-step 0x7F08CE8A
# tells it of OpenSession and CloseSession (its watch list 0x7F0D4DBA holds just these two) only for operations from
# the Storage wrapper's queue, so over MTP the shell answered 0x2003 (Session Not Open, camera 2026-12-12). This tells
# it the same way, with the same message 0x7F08CE8A builds ({u16 op, u16 parameter count, u32 parameters}, session 1),
# through 0x7F08D214. Called with `call adjnote,[],4`; d0, d1, a0 and a1 are not kept.

# adjgate: the ADJ gate 0x7F08CDAC hands a vendor operation to the factory responder (and so 0x902B/0x902A to the
# shell) only when 0x7F089321 answers 2, which it does for operations from the Storage wrapper's queue. Its
# `call 0x7F089321,[],4` at 0x7F08CDAF becomes `jmp adjgate`: while `live_on` is 1 (live answered 0x2001 in this
# connection and no CloseSession or disconnect since) the answer is 2 for 0x902B and 0x902A from the MTP queue too;
# otherwise, and for every other operation, the stock call.
# Only this gate changes: the other callers of 0x7F089321 (the response paths) keep the stock answer.
adjgate:                                        # d2: the operation (0x7F08CDAE `mov d0,d2`)
        mov     (live_on_u),d0
        cmp     0,d0
        beq     1f
        mov     d2,d0
        exthu   d0
        cmp     0x902B,d0                       # the shell's two operations only: MTP's own 0x98xx keep their path
        beq     2f
        cmp     0x902A,d0
        bne     1f
2:      mov     2,d0
        jmp     ADJ_BACK
1:      call    QUEUE_IS_WRAPPER,[],4
        jmp     ADJ_BACK

        .text                                   # (the factory responder's session; the message is data in .text)
adjnote:
        mov     adjmsg,a0
        movhu   d0,(a0)
        clr     d1
        cmp     0x1002,d0
        bne     1f
        mov     1,d1                            # OpenSession has one parameter, the session id
1:      movhu   d1,(2,a0)
        mov     1,d1
        mov     d1,(4,a0)
        call    ADJ_NOTE,[a2],88
        ret     [],4

# liveend: live with END_SESSION. Over MTP, ImageCaptureCore keeps the camera's PTP session open after our client
# leaves (camera 2026-12-12: live_on and writes_off still 1 in the next client), so CloseSession does not come: the
# computer ends its session with this instead. Tells the factory responder of a CloseSession when live_on was 1,
# then clears live_on and writes_off. d0, d1, a0 and a1 are not kept.
liveend:
        mov     (live_on_u),d0
        cmp     0,d0
        beq     1f
        mov     0x1003,d0
        call    adjnote,[],4
1:      clr     d0
        mov     d0,(writes_off_u)
        mov     d0,(live_on_u)
        ret     [],4

        .balign 4
adjmsg:
        .fill   32, 1, 0

        .section .vars,"aw"                     # at a fixed place (mkspec.py VARS), which camlink.py reads with peek
live_on:                                        # 1 while our session holds live view
        .long   0
saved_a1:
        .long   0
writes_off:                                     # 0: off; n >= 1: on, n - 1 movie writes skipped
        .long   0
        .equ    saved_a1_u, saved_a1 + 0x40000000
        .equ    live_on_u, live_on + 0x40000000
        .equ    writes_off_u, writes_off + 0x40000000   # the uncached view: the USB task and the movie task share it

        .section .seg2c,"ax"                    # segment 1, 0x7E799790: a run of console-restore's string pool (mkspec.py SEG2C)
# The muxer's sample tables (usb-tools-10). Each track's add-sample (video 0x7EEAE2C0, audio 0x7EEB1166, segment 3)
# refuses a sample once its sample count +404 + 1 passes the capacity +396 or its chunk count +408 + 1 passes +400
# (sized from ulMaxRecTime, 1,800 s), and the recording ends. The tables are filled in RAM even while the card writes
# are off, and the muxer keeps the counts in its CPU's data cache, so they can be changed only from the muxer's own
# call (camera 2026-12-13, webcam-2). vgate and agate run there, at the start of each track's capacity test.
#
# vgate: from the video track's add-sample at 0x7EEAE2D8, `call vgate,[],12` and a nop in place of its
# `mov (a0),d0; mov (20,sp),d1; inc d0; add 396,d1`: a0 = trk+404, the caller's (20,sp) = trk. Does those four
# steps after wrapfull; returns d0 and d1 as they leave, and a0 and a1 as they came (add-sample reads a1, its sample
# record, at 0x7EEAE30B: a wrap that changed a1 made the add fail with 0xAB030002 in the boot lab).
vgate:
        mov     a0,(4,sp)
        mov     a1,(8,sp)
        mov     (32,sp),a0                      # trk: the caller's (20,sp)
        call    wrapfull,[],4
        mov     (8,sp),a1
        mov     (4,sp),a0
        mov     (a0),d0
        mov     (32,sp),d1
        inc     d0
        add     396,d1
        ret     [],12

# agate: from the audio track's add-sample at 0x7EEB117D, `jmp agate` and two nops in place of its
# `mov 404,a1; add a0,a1; mov a1,(8,sp)`: a0 = trk. A jump, not a call: the audio add-sample keeps its sample record at
# its own (0,sp) and leaves through `retf` (mdr), and a `call` there wrote over both (boot lab, webcam-3 first build).
# It moves sp down for its own call of wrapfull, puts add-sample's return address back in mdr, does the three steps
# and jumps back to 0x7EEB1184.
agate:
        add     -8,sp
        mov     a0,(4,sp)
        call    wrapfull,[],4
        mov     (4,sp),a0
        add     8,sp
        mov     (44,sp),d0                      # add-sample's own return address
        mov     d0,mdr
        mov     404,a1
        add     a0,a1
        mov     a1,(8,sp)
        jmp     A_BACK

# wrapfull: a0 = a track. While `writes_off` is not 0, a PTP session is open and the capacity is not 0 (usb-tools-12),
# and the next sample would not fit
# (count + 1 > capacity, or chunks + 1 > chunk capacity), sets both counts to 0, so the table is filled again from its
# start (nothing reaches the card, so what it held does not matter), and writes usb_table_wrap: the track, the sample
# count before. d0, d1, a0 and a1 are not kept (log_put may change a1).
wrapfull:
        mov     (writes_off_u),d0
        cmp     0,d0
        beq     9f
        movhu   (SESSION),d0
        cmp     1,d0
        bne     9f
        mov     (396,a0),d1
        cmp     0,d1
        beq     9f                              # capacity 0: a table not set up (track constructor 0x7EEADE66)
        mov     (404,a0),d0
        inc     d0
        cmp     d1,d0
        bhi     1f
        mov     (408,a0),d0
        inc     d0
        mov     (400,a0),d1
        cmp     d1,d0
        bls     9f
1:      mov     (404,a0),d1                     # the sample count before
        clr     d0
        mov     d0,(404,a0)
        mov     d0,(408,a0)
        mov     a0,d0
        mov     d1,a0                           # usb_table_wrap: the track, the count before
        mov     d0,d1
        mov     EV_WRAP,d0
        call    log_put,[],0
9:      ret     [],4

        .section .hookv,"ax"                    # the video track's add-sample, 0x7EEAE2D8: 8 bytes
        call    vgate,[],12
        nop

        .section .hookt,"ax"                    # the audio track's add-sample, 0x7EEB117D: 7 bytes
        jmp     agate
        nop
        nop

        .section .hookd,"ax"                    # TPC_OFF, 0x7F089442: 7 bytes
        call    tpcoff,[],8

        .section .hooke,"ax"                    # the ADJ gate's queue test, 0x7F08CDAF: 5 bytes
        jmp     adjgate

        .section .hookc,"ax"                    # CloseSession, 0x7F0937D1: 7 bytes
        call    close,[],16

# write: replaces 0x7E6D70C2-0x7E6D7104 of QT_FILE's card writer 0x7E6D70A0 (segment 1), from its call of
# fileif_fwrite to just before its `clr d0; ret`, which stay. Stock: write d2 bytes from a2 to the FILE* in a1, and on
# a short write print, post RECMOVIE_ERROR 0x04070028 code 0xFF02 and print again. Here: while `writes_off` is not 0
# and the session word is 1, add 1 to `writes_off` and take d2 as written without calling fileif_fwrite; else write as
# stock. A short write posts the same event as stock; the two debug prints go to make room. Only data in overlay B is
# read and written (no jump to it): this code runs only while a movie records, long after the overlay is loaded, and
# never on the update path.
        .section .hookw,"ax"
        mov     (writes_off_u),d1
        cmp     0,d1
        beq     2f
        movhu   (SESSION),d0
        cmp     1,d0
        bne     2f
        inc     d1                              # one more write skipped
        mov     d1,(writes_off_u)
        mov     d2,d0                           # as if all of it was written
        bra     3f
2:      mov     1,d0
        mov     d2,d1
        mov     a2,a0
        call    FWRITE,[],24
3:      mov     d0,d3
        cmp     d2,d3
        beq     4f
        mov     0x04070028,d0                   # RECMOVIE_ERROR, code 0xFF02, as stock
        mov     0xFF02,d1
        mov     0,a0
        call    EVPOST,[d2,d3],12
4:
        .section .hooka,"ax"                    # builder A, 0x7F0898D6: 7 bytes
        call    REG_A,[d2,d3,a2,a3],20

        .section .hookb,"ax"                    # builder B, 0x7F089941: 7 bytes
        call    REG_B,[d2,d3,a2,a3],20

# objsync (0x9489, usb-tools-6): no parameters. The MTP responder builds its object list (the database descriptor
# DB, its nodes in POOL; the node of handle h in slot h - first + 1; 0xDEADDEAD in the slot after the last; a node
# DeleteObject removed is a zeroed slot) once, at OpenSession, by one scan of the card, and adds nothing when the
# camera takes a photo (experiments/2026-12-11-usb-live-view/MTP-OBJECTS.md). objsync adds the photos that came since,
# and keeps every handle the computer has seen:
# 1. Refuses (0x2019, ask again) unless our session holds live view (live_on), descriptor 0 is in use in plain mode,
#    and the card is not being written (``moving``: a photo being saved, or a movie with the card writes on). It
#    checks this before it takes the list's lock (the close), again just before the scan, and again after it.
# 2. Finds the end marker within LIMIT slots, else answers 0x2002 (a list too long for the scan's half of the pool).
# 3. Keeps a copy of the descriptor, closes the list and opens it again as OpenSession 0x7F09368A does in plain mode,
#    but in the pool's upper half (SCAN), so the stock scan lists the card as it is now while the list of before
#    stays in the lower half. Then it puts the copied descriptor back: the computer's list is the one of before.
#    A scan that filled its half answers 0x2002.
# 4. Walks the scan in its order. A node with the first cluster and 8.3 name of a node of before (searched in the
#    whole list of before, from the last match round to it, skipping removed slots) is old: the list of before takes
#    its size as the card has it now, and its handle of before goes into the scan's node, for its children. A file of
#    size 0 or cluster 0 has no data yet and waits for a later objsync. If a movie started writing to the card during
#    the scan, nothing is added (0x2019). Any other node is new: it gets the handle of the end slot (0x2002 if the
#    end marker would reach the scan's half), its parent's handle of before, no links, and is added with the stock
#    insert 0x7F09165C (as SendObject's close_object 0x7F0907F9 adds a file), which links it under its parent and
#    moves the end marker; then ObjectAdded (0x4002) goes out with its handle. No handle is shifted or reused.
# It answers 0x2001 with two parameters, the first new handle (the next one when none) and how many were added, and writes
# usb_objsync. The lock 0x7F091736 is taken by the stock close, open and insert, as OpenSession takes it; it disables
# task dispatch, so it is not held across the scan, which waits for the file task. Every other user of the list is a
# PTP operation of the same USB task, so none runs while objsync does. The handler is in segment 2.
        .equ    DB, 0xA06DFD98                  # descriptor 0: +0 u16 mode, +8 u16 in use, +20 capacity, +24 count,
                                                # +32 first handle (48 bytes)
        .equ    POOL, 0xBDDD6000                # OpenSession's node pool, 0xEA660 bytes: 20,002 slots of 48 B
        .equ    SCAN, POOL + 10001 * 48         # the scan's half: 10,000 slots, then the descriptor's copy
        .equ    SCAN_BYTES, 10000 * 48
        .equ    DB_COPY, POOL + 20001 * 48
        .equ    LIMIT, 9000                     # the most slots of the list of before (it must stay below SCAN)
        .equ    OBJECT_ADDED, 0x4002
        .equ    GENERAL_ERROR, 0x2002
        .equ    MOV_STATE, 0xA05B03D0           # MOV_TASK's state number (camh264.MOV_STATE)
        .equ    MEDIA_WRITING, 0xA02B0D08       # uncached view of 0x602B0D08: set by 0x7E969EBA from 0x7EA78D8F
                                                # (send_MEDIA_ACCESS_STARTED) and cleared from 0x7EA78D22 and
                                                # 0x7EA792A7; read by 0x7E969A6A for isMediaWriting (0x7E9798BB)
        .equ    MAXNEW, 1000                    # the most objects one objsync adds (LIMIT + MAXNEW + 1 < 10,001)

        .section .seg2,"ax"
objsync:
        movm    [d2,d3,a2,a3],(sp)
        add     -64,sp                          # (4..12,sp) the open's stack arguments, (20,sp) storage id,
        mov     a1,(36,sp)                      # (24..32,sp) mode callbacks, (36,sp) response, (40,sp) the end
        clr     d3                              # slot, (44,sp) the first new handle, (48,sp) the scan's first
        mov     BUSY,d2                         # handle, (56,sp) the answer, (60,sp) the end slot's handle
        mov     (live_on_u),d0
        cmp     0,d0
        beq     oref
        call    moving,[],4                     # a movie that writes to the card: not while the scan reads it
        bne     oref
        movhu   (DB),d0                         # plain mode
        cmp     0,d0
        bne     oref
        movhu   (DB+8),d0                       # in use
        cmp     1,d0
        beq     1f
oref:   jmp     odone
1:
        mov     GENERAL_ERROR,d2
        mov     POOL+48,a0                      # the end marker within LIMIT slots (d3: the slots before it)
        mov     LIMIT,d1
2:      mov     (a0),d0
        cmp     0xDEADDEAD,d0
        beq     3f
        add     48,a0
        inc     d3
        add     -1,d1
        bne     2b
        clr     d3
        bra     oref
3:      mov     a0,(40,sp)
        mov     (DB+32),d0
        add     d3,d0
        mov     d0,(60,sp)                      # the end slot's handle: the first new one
        mov     d0,(44,sp)
        clr     d3
        mov     DB,a0                           # keep the descriptor
        mov     DB_COPY,a1
        call    copy12,[],4
        call    DB_CLOSE,[],4                   # as CloseSession 0x7F0937D8
        call    moving,[],4                     # again just before the scan: the card is not written
        beq     3f
        mov     BUSY,d0                         # the list of before back, no scan
        bra     4f
3:
        mov     23,d0                           # the drive, as OpenSession 0x7F0936DB
        call    DRIVE,[],4
        exthu   d0
        mov     d0,a2
        mov     sp,a0
        add     20,a0
        call    STORAGE_ID,[d2,d3],8            # (20,sp): the storage id, as OpenSession 0x7F093704
        clr     d0
        mov     d0,(24,sp)                      # plain mode: no callbacks (OpenSession 0x7F09375E)
        mov     d0,(28,sp)
        mov     d0,(32,sp)
        mov     3,d0
        call    FILTER_SET,[],0                 # as OpenSession 0x7F09376D
        mov     SCAN_BYTES,d0
        mov     d0,(4,sp)
        mov     (20,sp),d0
        mov     d0,(8,sp)
        mov     sp,a0
        add     24,a0
        mov     a0,(12,sp)
        mov     a2,d1
        clr     d0
        mov     SCAN,a0
        mov     FILTER,a1
        call    DB_OPEN,[d2,d3,a2,a3],32        # as OpenSession 0x7F093792, in the upper half
        mov     (DB+32),d0
        mov     d0,(48,sp)
        mov     (DB+24),d2                      # the scan's nodes
        mov     (DB+20),d1
        mov     OK,d0
        cmp     d1,d2
        bcs     5f
        mov     GENERAL_ERROR,d0                # the scan filled its half
4:      clr     d2                              # nothing to walk
5:      mov     d0,(56,sp)
        mov     DB_COPY,a0                      # the list of before again
        mov     DB,a1
        call    copy12,[],4
        call    moving,[],4                     # a movie that started writing during the scan: no inserts
        beq     5f
        mov     BUSY,d0
        mov     d0,(56,sp)
        clr     d2
5:      mov     SCAN+48,a2                      # the scan's slot 1
        mov     POOL+48,a3                      # where the search of before goes on
owalk:  cmp     0,d2
        beq     oend
        mov     (44,a2),d0                      # a folder is never still being written
        btst    0x10000,d0
        bne     6f
        mov     (20,a2),d0                      # size
        cmp     0,d0
        beq     onext
        mov     (16,a2),d0                      # first cluster
        cmp     0,d0
        beq     onext
6:      mov     a3,a0                           # the slot after the last match first, then the whole list of before
        mov     (40,sp),d0
        cmp     d0,a0
        bcc     ofull
        call    match,[],4
        cmp     0,d0
        bne     ofound
ofull:  mov     POOL+48,a0
oscan:  mov     (40,sp),d0
        cmp     d0,a0
        bcc     onew                            # not in the list of before
        call    match,[],4
        cmp     0,d0
        bne     ofound
        add     48,a0
        bra     oscan
ofound: mov     (20,a2),d0                      # old: the size as the card has it now,
        mov     d0,(20,a0)
        mov     (a0),d0                         # and its handle, for its children
        mov     d0,(a2)
        add     48,a0
        mov     a0,a3
        bra     onext
onew:   mov     (4,a2),d0                       # the parent's handle of before
        cmp     0,d0
        beq     7f
        mov     (48,sp),d1
        sub     d1,d0
        inc     d0
        mov     d0,d1                           # its slot in the scan * 48
        asl     5,d0
        asl     4,d1
        add     d1,d0
        add     SCAN,d0
        mov     d0,a0
        mov     (a0),d0
7:      mov     d0,(4,a2)
        clr     d0
        mov     d0,(8,a2)                       # no links: the insert links it under its parent
        mov     d0,(12,a2)
        cmp     MAXNEW,d3                       # at most MAXNEW: the end marker stays below the scan's half
        bcs     7f
        mov     GENERAL_ERROR,d0
        mov     d0,(56,sp)
        bra     oend
7:      mov     (60,sp),d0
        mov     d0,(a2)                         # the handle of the end slot
        mov     DB,a0
        mov     a2,a1
        call    INSERT,[d2,d3,a2,a3],28         # as close_object 0x7F0907F9; 1 when added
        cmp     0,d0
        beq     onext
        mov     (60,sp),d1
        mov     OBJECT_ADDED,d0
        mov     0,a0
        mov     a0,a1
        call    EVENT,[],4                      # as 0x7F093354 sends 0x4009
        inc     d3
        mov     (60,sp),d0
        inc     d0
        mov     d0,(60,sp)
        mov     (40,sp),d0
        add     48,d0
        mov     d0,(40,sp)
onext:  add     48,a2
        add     -1,d2
        bra     owalk
oend:   mov     (56,sp),d2
odone:
        mov     d3,d1                           # usb_objsync: answer | new nodes << 16
        asl     16,d1
        or      d2,d1
        mov     0,a0
        mov     EV_SYNC,d0
        call    log_put,[],0
        mov     (36,sp),a1
        mov     d2,d0
        movhu   d0,(a1)
        clr     d0
        cmp     OK,d2
        bne     9f
        mov     (44,sp),d1                      # the first new handle (the next one when none was added)
        mov     d1,(16,a1)
        mov     d3,(20,a1)                      # how many
        mov     2,d0
9:      mov     d0,(12,a1)
        ret     [d2,d3,a2,a3],80

# moving: d0 = 1 and the Z flag clear while the card is written (`ret` keeps the flags, so the caller branches at
# once): while RecordController writes a photo (MEDIA_WRITING, the word that
# MediaCtrl::isMediaWriting and `sdk api F20 2` read), or while MOV_TASK starts, records or ends a movie (state 5 to
# 10) with the card writes on; else 0.
moving:
        mov     (MEDIA_WRITING),d0              # 1 from RecordController's MEDIA_ACCESS_STARTED to its FINISHED
        cmp     0,d0
        bne     2f
        mov     (writes_off_u),d0
        cmp     0,d0
        bne     1f
        mov     (MOV_STATE),d0
        add     -5,d0
        cmp     5,d0
        bhi     1f
2:      mov     1,d0
        cmp     0,d0
        ret     [],4
1:      clr     d0
        cmp     0,d0
        ret     [],4

# match: d0 = 1 when the slot at a0 holds a node (not a removed slot) with the first cluster (+16) and 8.3 name
# (+24, 11 bytes) of the scan's node at a2, else 0; the size is not compared, so a file that grew is the same file.
# a0 and a2 are kept.
match:
        mov     (a0),d0
        cmp     0,d0
        beq     1f
        mov     (16,a0),d0
        mov     (16,a2),d1
        cmp     d0,d1
        bne     1f
        mov     (24,a0),d0
        mov     (24,a2),d1
        cmp     d0,d1
        bne     1f
        mov     (28,a0),d0
        mov     (28,a2),d1
        cmp     d0,d1
        bne     1f
        movhu   (32,a0),d0                      # name bytes 8 and 9
        movhu   (32,a2),d1
        cmp     d0,d1
        bne     1f
        movbu   (34,a0),d0                      # name byte 10
        movbu   (34,a2),d1
        cmp     d0,d1
        bne     1f
        mov     1,d0
        ret     [],4
1:      clr     d0
        ret     [],4


# REG_MORE: from REG_A and REG_B (`call REG_MORE,[d2,d3,a2,a3],20`): registers objsync. It enters REGISTER with the
# frame of that call, which REGISTER's `ret [d2,d3,a2,a3],20` (0x7F08E9BF) ends, back in REG_A or REG_B.
REG_MORE:
        mov     0x9489,d0                       # objsync: no data, needs a session
        clr     d1
        mov     0,a1
        mov     objsync,a0
        jmp     REGISTER

        .section .seg2b,"ax"                    # segment 2's blank tail (mkspec.py SEG2B)
# copy12: 12 words from a0 to a1 (a descriptor). d0, d1, a0, a1 are not kept.
copy12:
        mov     12,d1
1:      mov     (a0),d0
        mov     d0,(a1)
        inc4    a0
        inc4    a1
        add     -1,d1
        bne     1b
        ret     [],4


