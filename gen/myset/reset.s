# Reset/Myset, Reset, Basic with a Myset on: mkspec_reset.py places the sections and gives EV_RESET, log_put, LOGON and
# PREV (button2.s). Stock Basic (mcon_if_standard_reset 0x7E6FCF58) resets the settings in use only. With a Myset on
# these are the Myset's, so bank 0 (the settings from before the Myset) kept its values and came back later.

.section .x,"ax"
# RESET: in place of the call of 0x7E6FCF58 in SettingController::resetSetting 0x7E9E7C53 (a3 = its object). With a
# Myset on it first goes back to the mode and settings from before it, as a mode change does: the settings in use are then
# bank 0's, and Basic resets them.
RESET:
    call s_7e68eb00,[],4         # the mode dial state, 53-56 = Myset1-4
    mov d0,d2
    add -53,d0
    cmp 3,d0
    bhi 9f
    call PREV,[],4               # the shooting mode of bank 0, 9-12 = P, A, S, M
    add -8,d0
    mov d0,d3                    # as the mode dial state, 1-4
    mov d3,d1
    mov 0x2021901,d0
    call s_7e68eabd,[d2],8       # the mode dial state := d3, as setModeDialState 0x7E9E88E2 writes it
    mov a3,a0
    mov d3,d0
    call s_7e9e7445,[],12        # changeMode's own step: mcon_if_camera_set(d3) loads bank 0
    call s_7ecd363d,[],0         # the GUI's flag "the mode dial state changed", as FIXB sets it
    movbu (LOGON),d0
    cmp 2,d0
    beq 9f
    mov 41,d0
    call s_7e67f822,[],4         # GetInfo: the bank in use
    exthu d0
    mov d0,a0
    mov d3,d1
    asl 8,d1
    or d2,d1
    mov EV_RESET,d0
    call log_put,[],0
9:  call s_7e6fcf58,[d2],8       # the stock Basic reset
    ret [d2,d3],12

.section .site,"ax"              # 0x7E9E7C7A in resetSetting: `call 0x7E6FCF58,[d2],8`
    call RESET,[d2,d3],12
