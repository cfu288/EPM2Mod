# screen.s: switch the camera's backlight on before a firmware update over USB mode MTP starts, written by EPM2Mod
# for the E-PM2 v1.6 (our code).
#
# A computer can switch the backlight off over MTP (`sdk api A11 0`). The update screen and its end screen then stay
# dark, and the owner must press ON/OFF without seeing them (2026-12-19). fwop (gen/usb-flash-mtp/fwmtp.s) calls the
# handler of its table for 0x9123 and 0x9117 only after the camera's check passed; mkspec.py points those two table
# words at SCR_UP. SCR_UP calls CameraCommon::ctrlLcdBacklight(1) as `sdk api A11 1` does (0x7E9A1E21: the instance
# from 0x7E99D2DD, its vtable +84), writes usb_fw_screen, and then calls the stock UpdateInitiate, which starts the
# update. mkspec.py defines EV_SCREEN, UPDATE (0x7F092453), log_put and the stock calls s_XXXXXXXX.
        .text
SCR_UP:                                         # fwop's `calls (a3)`: a0 = request (op u16 at +0), a1 = response
        movm    [d2,d3,a2,a3],(sp)
        add     -16,sp                          # (sp): the return address of each call below
        mov     a0,a2
        mov     a1,a3
        call    0x7e99d2dd,[],4                 # CameraCommon's instance -> a0
        mov     (a0),a1
        mov     (84,a1),a1                      # its ctrlLcdBacklight
        mov     1,d0                            # OLY_TRUE: the backlight on
        calls   (a1)
        movhu   (a2),d1                         # usb_fw_screen: op | result << 16, 1 (on)
        asl     16,d0
        or      d0,d1
        mov     1,a0
        mov     EV_SCREEN,d0
        call    log_put,[],0
        mov     a2,a0
        mov     a3,a1
        mov     UPDATE,a2
        calls   (a2)                            # the stock UpdateInitiate; its d0 is the answer
        ret     [d2,d3,a2,a3],32
