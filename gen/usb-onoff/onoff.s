# The ON/OFF button with the USB cable in (gen/usb-onoff/mkspec.py fills the named field).
#
# Olympus's handler of the power events, 0x7E9E64CE, sets the word 0x602B0D10 when ON/OFF is released (code 36). While
# that word is 1 the camera takes no photo. The end of the shooting service clears it, on the way to power off. With the
# cable in the camera stays on, so nothing clears it and every later photo is refused.
# ONOFF replaces that write. With the cable in, code 36 does not set the word. Every other code sets it as before, and
# so does code 36 with no cable.

.section .site,"ax"
    call ONOFF,[],4              # was `mov 1,d0; call NOPHOTO,[],0`; d0 = the code: 3, 4, 18, 21 or 36
    nop
    nop

.section .text,"ax"
ONOFF:
    cmp 36,d0
    bne 1f
    movbu (PORTS),d0             # the power ports; bit 3 is 0 with the cable in
    btst 8,d0
    bne 1f
    movhu (GUI),d1
    mov 0,a0
    mov %(event)d,d0
    call log_put,[],0            # usb_onoff(the GUI state, 0)
    ret [],4
1:  mov 1,d0
    call NOPHOTO,[],0
    ret [],4
