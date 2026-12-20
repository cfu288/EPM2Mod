# fwmtp.s: the stock firmware-update operations in USB mode MTP, written by EPM2Mod for the E-PM2 v1.6 (our code).
#
# Builder A (Storage, 0x7F089754) registers the update ops; builder B (MTP, 0x7F08993C) does not. REG_F takes the
# place of builder B's 7 bytes `mov 0x1004,d0; mov 1,d1; mov 0,a1` (0x7F089975) and registers the same ops, with
# builder A's phases and session flags, to fwop. fwop calls the stock handler of the op and writes a Debug Log
# record. It runs 0x9123 and 0x9117 (the write) only after a passed camera check of the data now in the buffer.
# mkspec.py defines EV_REG, EV_OP, EV_CHECK, EV_REFUSED and the symbols REGISTER (0x7F08E975: d0 op, d1 phase, a1
# no-session flag, a0 handler) and log_put (d0 event, d1 and a0 the two words).
# Handlers are entered by the PTP dispatcher with `calls (a2)` (0x7F08ED72): a0 = request (op u16 at +0, parameters
# from +16), a1 = response (code u16 at +0, parameter count at +12, parameters from +16).
        .equ    OK, 0x2001
        .equ    GENERAL_ERROR, 0x2002
        .equ    RECEIVED, 0xA06E02E8            # bytes the upload received (0x9119 adds each chunk)
        .equ    TOTAL, 0xA06E02E0               # the size 0x9125 announced
        .equ    PASSED, 0xA06E02EE              # u16: 1 after a passed check (TPC reply 0x7F091F5F); 0x9121 clears it
        .equ    STATE, 0xA06E0300               # the check state 0x9122 reports
        .equ    NOPS, 9

        .text
REG_F:                                          # entered with `call REG_F,[d2,d3,a2,a3],20`
        mov     1,d0                            # a new op list: no check yet
        mov     d0,(dirty_u)
        mov     -1,d0
        mov     d0,(last_u)
        mov     table,a2
        mov     NOPS,d3
1:      movhu   (a2),d0                         # op
        movhu   (2,a2),d1                       # phase
        mov     0,a1                            # needs a session
        mov     fwop,a0
        call    REGISTER,[d2,d3,a2,a3],20
        add     8,a2
        add     -1,d3
        bne     1b
        mov     NOPS,d1                         # usb_fw_reg: count, 0
        mov     0,a0
        mov     EV_REG,d0
        call    log_put,[],0
        mov     0x1004,d0                       # the 7 bytes of the hook site
        mov     1,d1
        mov     0,a1
        ret     [d2,d3,a2,a3],20

fwop:
        movm    [d2,d3,a2,a3],(sp)
        add     -8,sp                           # (sp): the stock handler's return address; (4,sp): its d0
        mov     a0,d2                           # request
        mov     a1,a2                           # response
        movhu   (a0),d3                         # op
        mov     table,a3
        mov     NOPS,d1
1:      movhu   (a3),d0
        cmp     d3,d0
        beq     2f
        add     8,a3
        add     -1,d1
        bne     1b
        clr     d1                              # not in the table (not reached: only these ops lead here)
        bra     refuse
2:      mov     (4,a3),a3                       # the stock handler
        cmp     0x9123,d3
        beq     3f
        cmp     0x9117,d3
        bne     4f
3:      mov     1,d1                            # reason 1: no 0x9121 since the op list or the last data
        mov     (dirty_u),d0
        cmp     0,d0
        bne     refuse
        mov     2,d1                            # reason 2: the check has not passed
        movhu   (PASSED),d0
        cmp     1,d0
        bne     refuse
        bra     run
4:      cmp     0x9125,d3
        beq     5f
        cmp     0x9119,d3
        bne     6f
5:      mov     1,d0
        mov     d0,(dirty_u)
        bra     run
6:      cmp     0x9121,d3
        bne     run
        clr     d0                              # the check that follows reads the data as it is now
        mov     d0,(dirty_u)
run:
        mov     d2,a0
        mov     a2,a1
        calls   (a3)
        mov     d0,(4,sp)
        cmp     0x9122,d3
        bne     7f
        mov     (16,a2),d1                      # 0x9122's parameter
        mov     (last_u),d0
        cmp     d0,d1
        beq     done
        mov     d1,(last_u)
        movhu   (PASSED),d0                     # usb_fw_check: parameter | passed << 16, state
        asl     16,d0
        or      d0,d1
        mov     (STATE),a0
        mov     EV_CHECK,d0
        call    log_put,[],0
        bra     done
7:      cmp     0x9119,d3
        bne     8f
        movhu   (a2),d0                         # a chunk: log a refused one, the first and the last
        cmp     OK,d0
        bne     8f
        mov     d2,a0
        mov     (16,a0),d0                      # its offset
        cmp     0,d0
        beq     8f
        mov     (RECEIVED),d0
        mov     (TOTAL),d1
        cmp     d1,d0
        bne     done
8:      movhu   (a2),d1                         # usb_fw_op: op | answer << 16, bytes received
        asl     16,d1
        or      d3,d1
        mov     (RECEIVED),a0
        mov     EV_OP,d0
        call    log_put,[],0
done:
        mov     (4,sp),d0
        ret     [d2,d3,a2,a3],24
refuse:                                         # d1: the reason
        asl     16,d1                           # usb_fw_refused: op | reason << 16, passed word
        or      d3,d1
        movhu   (PASSED),d0
        mov     d0,a0
        mov     EV_REFUSED,d0
        call    log_put,[],0
        mov     GENERAL_ERROR,d0
        movhu   d0,(a2)
        clr     d0
        mov     d0,(12,a2)                      # no response parameters
        ret     [d2,d3,a2,a3],24

        .align  4
table:                                          # {u16 op, u16 phase, u32 stock handler}, builder A's order
        .short  0x911C, 0
        .long   0x7F09205A                      # GetFirmwareUpdateMode (stub)
        .short  0x9121, 0
        .long   0x7F092322                      # FirmwareCheck
        .short  0x9122, 0
        .long   0x7F09207E                      # check status
        .short  0x9123, 0
        .long   0x7F092453                      # UpdateInitiate
        .short  0x9117, 0
        .long   0x7F092453                      # UpdateInitiate
        .short  0x9120, 1
        .long   0x7F09210B                      # GetVersions (camera to host)
        .short  0x9119, 2
        .long   0x7F092274                      # SendObjectSplit (host to camera)
        .short  0x9124, 1
        .long   0x7F092180                      # GetLanguageCode (camera to host)
        .short  0x9125, 2
        .long   0x7F0924FB                      # SendFirmDataInfo (host to camera)
dirty:                                          # 1 when 0x9125 or 0x9119 came after the last 0x9121
        .long   1
last:                                           # 0x9122's last parameter logged
        .long   -1
        .equ    dirty_u, dirty + 0x40000000     # the uncached view: data in a code page
        .equ    last_u, last + 0x40000000

        .section .hookf,"ax"                    # builder B, 0x7F089975: 7 bytes
        call    REG_F,[d2,d3,a2,a3],20
