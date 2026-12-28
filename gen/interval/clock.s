# A start with Time Lapse Settings On and no clock (gen/interval/mkspec_clock.py fills the named fields).
#
# Olympus's start decides in the wake handler 0x7ECDFC0F how the camera starts. With Time Lapse Settings (482) On it
# chooses the start that goes on with interval shooting, and that start leaves the shooting mode to a later step. When
# the clock is not set, a later check sets 482 Off, so that step never comes: the camera stays with iAUTO in use.
# CLK runs first in that handler. With 482 On and no clock it calls the firmware's own cancel for a start, so the
# handler chooses the normal start. In every other case it changes nothing.
#
# The clock check is the one that Olympus's start uses later. It reads the clock's hardware registers (0x98E00000 and
# 0x98E00098) at each call. Only a change of the date and a failed read write them, so an earlier read gives the same
# answer: a camera with a good clock keeps 482.

.section .site,"ax"
    call CLK,[],4                # was `call BOOTCHK,[],4`

.section .text,"ax"
CLK:
    call LAPSE_ON,[d2],12        # 1: setting 482 is On
    cmp 1,d0
    bne 9f
    call CLOCK_OK,[d2,a2],28     # 0: the clock's read failed and gave no date
    cmp 0,d0
    bne 9f
    call CANCEL,[],12            # 482 = 0, and resetIntervalShooting
    mov 43,d0
    call GETSET,[],4
    mov d0,d1
    mov 0,a0
    mov %(event)d,d0
    call log_put,[],0            # iv_no_clock(the shooting mode, 0)
9:  call BOOTCHK,[],4
    ret [],4
