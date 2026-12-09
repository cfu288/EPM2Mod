# Myset button, fourth candidate: the Debug Log's Myset events and the icon fix. NOTES.md sections 3 to 5.
# mkspec_button4.py places the sections and gives the event ids (EV_*), log_put and the addresses of LATCH and FIX.
# The mode dial state in every record is prm 0x9954: 1-4 = P, A, S, M; 53-56 = Myset1-4.
# Frame rule of this firmware: `call X,[regs],N` puts the return address at the caller's (0,sp), so a routine that
# calls another needs N = 4 x registers + 4 or more. A leaf may have N = 4 x registers and ends with retf.

.equ PST,      0xbe4fd040      # the log's state block, 128 bytes, cleared at every start (gen/log-menu/mkspec_log.py)
.equ LOGON,    PST+2           # u8: 2 = the Debug Log row is Off
.equ M_LAST,   PST+120         # u8: the mode dial state at the last Myset record; 0 = none since the start
.equ M_BEFORE, PST+121         # u8: the mode dial state when the press came
.equ ICONS,    0x602b4acc      # the GUI's flag "show the shooting icons for 3 s" (1) or "icons off" (0)

.macro C16 target, regs, size  # a call inside the area, 5 bytes (the assembler takes 7; --relax would make `calls`)
    .byte 0xcd
    .short \target - . + 1
    .byte \regs, \size
.endm

# ---------------------------------------------------------------------------------------------------------------
# Segment 3, in the bytes of the GUI's debug print functions 0x7ECE64B3 and 0x7ECE64FE (dead: section .gate)
.section .ma,"ax"
# MLOG: one event record and its rows records. d0 = event, d1 = arg1, a0 = the store of a fourth rows record
# (0: the Myset that is on, when one is; 1: no rows records). Every register is kept. call MLOG,[d2,d3,a2,a3],20
MLOG0:                           # the same with arg1 = 0 and the Myset that is on (d1 and a0 are not kept)
    clr d1
    mov 0,a0
MLOG:
    movm [other],(sp)
    movbu (LOGON),d2
    cmp 2,d2
    beq 9f                       # Debug Log Off: nothing is read
    mov d0,d3
    mov d1,a3
    mov a0,a2
    C16 GETDIAL,0,4
    movbu (M_LAST),d1
    movbu d0,(M_LAST)
    asl 8,d1
    or d0,d1                     # arg0 = the mode dial state | the state at the record before << 8
    mov d0,d2
    mov a3,a0
    mov d3,d0
    call log_put,[],0
    mov a2,d3
    cmp 1,d3
    beq 9f                       # store 1: the event alone
    cmp 0,d3
    bne 1f
    cmp 53,d2
    bcs 1f
    mov d2,d3
    add -32,d3                   # Myset n is on: its bank 4 + n, as store 16 + bank
1:  clr d2
    C16 ROWS,0xf0,28             # the values the menus show
    inc d2
    C16 ROWS,0xf0,28             # the active values
    mov 16,d2
    C16 ROWS,0xf0,28             # bank 0: the settings from before a Myset
    mov d3,d2
    cmp 0,d2
    beq 9f
    C16 ROWS,0xf0,28             # the Myset's bank
9:  movm (sp),[other]
    ret [d2,d3,a2,a3],20

# ROWS: one myset_rows record. d2 = store: 0 the user values (GetUser), 1 the active values (GetInfo), 16 + b the
# bank b (0x7E67FBCC, plane 0). call ROWS,[d2,d3,a2,a3],28: (4,sp)..(10,sp) the seven values, (11,sp) the store
ROWS:
    mov IDS,a2
    mov sp,a3
    inc4 a3
    movbu d2,(7,a3)
1:  movhu (a2),d0
    cmp 0,d0
    beq 5f
    add 2,a2
    cmp 1,d2
    beq 3f
    bhi 4f
    call 0x7e67fc52,[],4         # GetUser(id)
    bra 2f
3:  call 0x7e67f822,[],4         # GetInfo(id)
    bra 2f
4:  mov d2,d1
    and 15,d1
    mov 0,a0
    call 0x7e67fbcc,[d2,d3],12   # the bank's value (id, bank, plane)
2:  movbu d0,(a3)
    inc a3
    bra 1b
5:  mov (4,sp),d1
    mov (8,sp),a0
    mov EV_ROWS,d0
    call log_put,[],0
    ret [d2,d3,a2,a3],28

# ---------------------------------------------------------------------------------------------------------------
# Segment 3, in the bytes of the GUI's debug print helpers 0x7ECE627C and 0x7ECE62DE (dead: section .gate)
.section .mb,"ax"
# M_PRESS: the Fn dispatcher's table entry of the codes 2263-2266, in place of LATCH. It runs in the dispatcher's
# frame as LATCH does (d0 = 1 while the key is down, d3 = the code, a3 = the key event) and calls LATCH with a frame
# of the same shape. One myset_press record per press that reaches LATCH, after LATCH is done; rows records
# follow it when the mode did not change.
M_PRESS:
    cmp 1,d0
    bne 9f
    mov d3,d0
    call 0x7ecd7f6f,[d2,d3],12   # 1 while this function is marked active: LATCH would return at once
    cmp 1,d0
    beq 9f
    C16 GETDIAL,0,4
    movbu d0,(M_BEFORE)
    mov 1,d0
    call LATCH,[d2,d3,a2,a3],24
    mov d3,d0
    add -1259,d0                 # setting 1004-1007: 1 when this Myset holds settings
    call 0x7e67f822,[],4
    mov d0,a2
    C16 GETDIAL,0,4              # the state now
    movbu (M_BEFORE),d2
    mov 1,a0                     # the mode changed: myset_mode and its rows are in the log already
    mov 1,d1                     # outcome 1: the Myset is on
    cmp d2,d0
    beq 2f
    cmp 53,d0
    bcc 4f
    inc d1                       # 2: the Myset is off
    bra 4f
2:  mov d3,a0
    add -2242,a0                 # no change: rows, with this Myset's bank as the fourth store (21-24)
    mov 4,d1                     # 4: refused, the mode is not P, A, S or M (or another Myset is on)
    cmp 4,d0
    bhi 4f
    add -1,d1                    # 3: refused, the Myset was never saved
    cmp 0,a2
    beq 4f
    mov 5,d1                     # 5: no change although the Myset is saved
4:  asl 4,d1
    add d3,d1
    add -2262,d1                 # the Myset's number, 1-4
    asl 8,d2
    or d2,d1                     # the state before
    asl 16,d0
    or d0,d1                     # the state after
    mov (a3),d0
    asl 24,d0
    or d0,d1                     # the key event's low byte
    mov EV_PRESS,d0
    C16 MLOG,0xf0,20
9:  ret [d2,d3,a2,a3],24

# M_FIX: in place of `call FIX` in the shooting state's handler 0x7ECD5270 (start, each return to live view, each
# function-key press). While this start has no Myset record it writes myset_start. FIX returns to the handler.
M_FIX:
    movbu (M_LAST),d0
    cmp 0,d0
    bne 1f
    mov EV_START,d0
    C16 MLOG0,0xf0,20
1:  jmp FIX

# ---------------------------------------------------------------------------------------------------------------
# Segment 3, in the dead half of the GUI's debug print function 0x7ECE6368 (section .gate)
.section .mc,"ax"
# M_CHANGED: in place of `mov 1,d0; mov d0,(ICONS)` at 0x7ECD5469, which the handler 0x7ECD5270 runs after it has
# changed the shooting mode (a press, the mode screen's OK, the check FIX).
M_CHANGED:
    mov 1,d0
    mov d0,(ICONS)
    mov EV_MODE,d0
    C16 MLOG0,0xf0,20
    ret [],4

# M_FIXACT: FIXB's `call 0x7ECD363D` (the GUI's flag "the mode dial state changed"), which runs only when the check
# FIX leaves a Myset. d2 = the mode it goes to (API value: 9-12 = P, A, S, M).
M_FIXACT:
    mov EV_CHECK,d0
    mov d2,d1
    mov 0,a0
    C16 MLOG,0xf0,20
    call 0x7ecd363d,[],0
    ret [],4

# M_RECALL: in place of `call mcon_if_load_custom` at 0x7EB927F8 (Reset/Myset, Myset n, Yes). d0 = 53-56.
M_RECALL:
    mov d0,d2
    call 0x7e6fce7c,[d2,d3],20
    mov d0,d3
    mov EV_RECALL,d0
    C16 WRAPPED,0xf0,20
    ret [d2,d3],20

# M_SAVE: in place of `call mcon_if_save_mymode` at 0x7E9E7D61 (Reset/Myset, Myset n, Set). d0 = 53-56.
M_SAVE:
    mov d0,d2
    call 0x7e6fce2e,[d2,d3],16
    mov d0,d3
    mov EV_SAVE,d0
    C16 WRAPPED,0xf0,20
    ret [d2,d3],16

WRAPPED:                         # d0 = event, d2 = the Myset (53-56), d3 = the stock result, which goes back in d0
    mov d3,d1
    asl 16,d1
    or d2,d1                     # arg1 = the Myset | the result << 16
    mov d2,a0
    add -32,a0
    C16 MLOG,0xf0,20
    mov d3,d0
    ret [d2,d3,a2,a3],20

# Segment 3, the 16 bytes of the print branch of the GUI's debug print function 0x7ECE634A (dead: section .gate)
.section .mh,"ax"
GETDIAL:                         # d0 = the mode dial state. call GETDIAL,[],4
    mov -26284,d0                # prm 0x9954 (the getter takes the low 16 bits)
    clr d1
    mov 0,a0
    call 0x7e6803bc,[],4         # prm_get2(tag, index, base)
    ret [],4

# Segment 3, data in the bytes of the held function's end that the icon fix leaves unreached (section .g2)
.section .md,"a"
IDS:                             # Peaking, Lowest S/S Setting, Spot, Spot Hilight | Spot Shadow, Preset MF
    .short 458, 653, 593, 402, 621, 451, 660, 0      # distance, the old Spot Hilight setting

# ---------------------------------------------------------------------------------------------------------------
# In place. The GUI's debug print functions never reach their print code: each gate `beq` (the test "is this log
# on" gave 0) becomes `bra`, and the `bne` of 0x7ECE6368 goes to its `ret`. The test itself still runs.
.section .gate1,"ax"
    .byte 0xca                   # 0x7ECE6327 beq -> bra
.section .gate2,"ax"
    .byte 0xca                   # 0x7ECE633D beq -> bra
.section .gate3,"ax"
    .byte 0xca                   # 0x7ECE6353 beq -> bra
.section .gate4,"ax"
    .byte 0xc9, 0x02             # 0x7ECE638A bne 0x7ECE638F -> bne 0x7ECE638C (the ret)

# In place, the end of a held function for the Myset codes (0x7ECD924A, key release). Stock: one of two log calls,
# then the handler 0x7ECD5270 with reason 7, which clears ICONS: live view comes back with the icons off. Now: the
# handler, then ICONS = 1, as the handler itself sets it after a mode change (0x7ECD5469).
.section .g2,"ax"
    bne 1f                       # 0x7ECD931A: both log texts are gone
1:  mov (4,sp),a0
    mov 7,d0
    mov a3,a1
    C16 s_7ecd5270,0xf0,80
    mov 1,d0
    mov d0,(ICONS)
    .byte 0xca, G2_END - . + 1   # bra 0x7ECD9363, the function's end

.section .sfix,"ax"              # 0x7ECD5334
    call M_FIX,[d2,d3],12
.section .schg,"ax"              # 0x7ECD5469
    call M_CHANGED,[],4
    nop
.section .sact,"ax"              # FIXB, 0x7EBF280A
    call M_FIXACT,[],4
.section .srec,"ax"              # 0x7EB927F8
    call M_RECALL,[d2,d3],20
.section .ssav,"ax"              # 0x7E9E7D61
    call M_SAVE,[d2,d3],16

# ---------------------------------------------------------------------------------------------------------------
# Segment 1, the free run of the reclaimed exp debug printers at 0x7E69ED32. set_write: every write of the user
# value of the settings 402 and 660 (SetUser 0x7E67FC78) and of the active value of 402 (Set_CameraInfo 0x7E67F882,
# after its lock test). This code calls only log_put (kernel range) and the function it is in. Another id costs
# six instructions in SetUser and three in Set_CameraInfo: the start with an empty settings store calls them
# 2,800 times, and a longer path changed the order of the start's events in the emulator (NOTES.md section 4).
.section .w1,"ax"
H_USER:                          # d0 = id, d1 = value
    mov d1,a1                    # the replaced instructions of 0x7E67FC78
    mov d0,d1
    exthu d1
    cmp 402,d1
    beq 1f
    cmp 660,d1
    beq 1f
2:  cmp 0,d1                     # the last replaced instruction
    jmp s_7e67fc7e
1:  mov (4,sp),a0                # the caller
    C16 WCOM,0xc0,12
    bra 2b
H_INFO:                          # d2 = id, d3 = value, the lock is open
    exthu d2                     # the replaced instructions of 0x7E67F88E
    cmp 402,d2
    beq 1f
2:  mov d3,d1
    mov d2,d0
    call 0x7e67f899,[d2,d3,a2],20
    ret [d2,d3],12               # Set_CameraInfo's own return
1:  mov (12,sp),a0               # the caller
    C16 WCOMI,0xc0,12
    bra 2b
WCOMI:                           # d2 = id, d3 = value, a0 = caller: store 1, the active value
    add d3,d3
    inc d3
    bra 3f
WCOM:                            # d1 = id, a1 = value, a0 = caller: store 0, the user value. d1 and a1 are kept
    mov a1,d3
    add d3,d3
    mov d1,d2
3:  asl 16,d3
    or d2,d3                     # arg0 = id | store << 16 | value << 17
    mov d3,d1
    mov EV_WRITE,d0
    call log_put,[],0            # arg1 = a0
    mov d2,d1
    ret [d2,d3],12

.section .hu,"ax"                # 0x7E67FC78, 6 bytes
    jmp H_USER
    nop
.section .hi,"ax"                # 0x7E67F88E, 8 bytes
    jmp H_INFO
    nop
    nop
    nop
