# The card runner, version 3: a Custom Menu J row, or the row's stored value 2 written over the USB cable (the stored
# arm), runs the compiled test script C:\EPM2CMD.BIN. A developer test tool, not for a release
# (experiments/2026-12-08-runner-2/NOTES.md, experiments/2026-12-08-armed-start/NOTES.md). The computer checks a script and stamps it
# (`epm2mod script`); the camera verifies the stamp, refuses the shell lines of the deny-list (data/cam/script-deny.json)
# and runs the operations. Its only output is records in the Debug Log's stream. mkspec.py fills the named fields;
# the operation codes, the key table, the magic and the size come from data/cam/script.json, which `epm2mod script` reads too.
# A literal per-cent sign is written twice.
#
# The file: {u32 magic "EPC" 2, u32 stamp, u16 bytes of operations, u16 number of operations}, then the operations:
#   0x00-0x07       press and release key K of KEYT (the event post 0x7E880EFF), then the pace wait
#   0x30 u16        wait N ms                  0x31 u16       the pace wait is N ms
#   0x32 u16 u16    set setting ID to VALUE in the current and the stored bank (0x7E67F882, 0x7E67FC78)
#   0x33 u16 u16    the same in the current bank only
#   0x34 u16        get setting ID (0x7E67F822)
#   0x80+n, n bytes a shell line of n characters, through the shell parser with the console capture
# The stamp is h over the bytes from offset 8: h = SEED + the byte at VARB, then h = h * 33 + byte (SEED is this
# build's; the byte at VARB differs between the build and its Disable IBIS variant).
#
# Calls of stock code use the [regs],frame of a stock caller (the call instruction makes the callee's frame).
# Own routines: `call X,[d2,d3,a2,a3],F` and `ret [d2,d3,a2,a3],F`; (0,sp) stays free as the return slot. The parser
# and the flush are called from RUNNER itself, not from a routine of its own: the task's stack has 2 KiB.

.equ RU,      0xbe4f6800         # after the film blocks (0x7E4D1000-0x7E4F6800), before the log's rings (0x7E4F9000)
.equ SCR,     RU                 # EPM2CMD.BIN, at most 2,048 B (2,049 read to see a longer file)
.equ SCRMAX,  %(scrmax)d
.equ PBUF,    RU + 0x900         # the shell line the parser gets (128 B; it may change it)
.equ ST,      RU + 0x980         # the state, 24 B, cleared at each run
.equ PASS,    ST + 0             # u8: 0 the check of every operation (nothing runs), 1 the run
.equ CAPON,   ST + 1             # u8: the console capture block is the runner's
.equ OFF,     ST + 4             # u32: the file offset of the operation
.equ ARG1,    ST + 8             # u32: its first operand; a shell line's return value
.equ ARG2,    ST + 12            # u32: its second operand
.equ PACE,    ST + 16            # u32: the wait after a key, ms
.equ MAGICV,  %(magic)#x          # the file's first four bytes
.equ SEED,    %(seed)#x
.equ VARB,    %(varb)#x
.equ CAPW,    0x602a9b64         # the console capture's pointer (ADJ: 0x7e506460 sets it, 0x7e506488 frees it)
.equ CAPMAX,  16383
.equ PST,     0xbe4fd040         # the log's state block, cleared at every start by log-menu's T_BOOT
.equ LBUSY,   PST + 0            # u8: task USRTEST_B runs (the log flush, or this runner)
.equ LOGON,   PST + 2            # u8: log-menu's switch: 1 the row Debug Log is On
.equ ARMED,   PST + 84           # u8: the row was set to On; the task runs the file when live view shows
.equ RUN,     PST + 85           # u8: a run is under way
.equ LAST,    PST + 86           # u16: the last GUI state
.equ BYARM,   PST + 101          # u8: the armed run comes from the stored arm; RUNNER saves the cleared value
.equ RING0,   0xbe4f9000         # the log's rings: +4 records written, +8 records in the file
.equ RING1,   0xbe4fb020
.equ CUR_TAB, 0x602be48c         # u8: the menu's tab (NOTES section 2)
.equ CUR_ROW, 0x602be490         # u8: the row in the tab's page
.equ LANG,    %(lang)#x          # word: the pointer array of the loaded language
.equ CL_FLAGS, %(cl_flags)#x      # card-looks' flags (uncached): byte 0 is 1 while its task reads or writes the card

# ---------------------------------------------------------------------------------------------------------------
.section .rp,"ax"
# R_GUI: from the end of log-menu's T_GUI (task CA_MAIN, d0 = the new GUI state, every register as at the hook);
# it ends with the jump that was there, to card-looks' T_GUI. Every register and the flags are kept.
R_GUI:
    movm [d2,d3,other],(sp)
    mov psw,d2
    mov d0,d3
    movhu d3,(LAST)
    mov (LANG),a0                # the row's texts into the loaded language's table, once per language
    mov a0,d0
    add %(lang_neg)#x,d0
    cmp %(lang_span)#x,d0
    bcc 2f
    mov (%(off_label)d,a0),d0
    cmp S_LABEL,d0
    beq 2f
    mov S_LABEL,d0
    mov d0,(%(off_label)d,a0)
    mov S_HELP,d0
    mov d0,(%(off_help)d,a0)
2:  mov d3,d0
    lsr 12,d0
    cmp 2,d0                     # 0x2xxx: power off, sleep
    beq 9f
    mov %(tag)#x,d0              # setting %(setting)d, the row: 1 Off, 0 On
    mov 0,a0
    clr d1
    call 0x7e457c75,[d2,d3],12   # prm_get(tag, 0, 0)
    cmp 0,d0
    beq 3f
    cmp 2,d0                     # 2: the stored arm, written over the USB cable. It waits for still-shooting
    bne 5f                       # live view (0x51xx) and for a run that is armed or under way; any other value
    mov d3,d0                    # is Off
    lsr 8,d0
    cmp 0x51,d0
    bne 5f
    movbu (RUN),d0
    cmp 0,d0
    bne 5f
    movbu (ARMED),d0
    cmp 0,d0
    bne 5f
    inc d0
    movbu d0,(BYARM)
3:  mov %(setting)d,d0           # back to Off, as Load Looks does: setSetting(setting, 1)
    mov 1,d1
    call 0x7ee01d4e,[d2,d3,a2],32
    mov 3,a0                     # 3: On at a session's first GUI state (left from before): not run
    mov d3,d0
    lsr 12,d0
    cmp 1,d0
    beq 4f
    mov 2,a0                     # 2: a run is armed or under way: not run again
    movbu (RUN),d0
    cmp 0,d0
    bne 4f
    movbu (ARMED),d0
    cmp 0,d0
    bne 4f
    mov 1,d0
    movbu d0,(ARMED)
    mov 1,a0                     # 1: armed
    movbu (BYARM),d0
    cmp 0,d0
    beq 4f
    mov 4,a0                     # 4: armed by the stored arm
4:  mov d3,d1
    mov %(cmd_arm)d,d0
    call log_put,[],0
5:  movbu (ARMED),d0             # start the task when it is free (a flush in progress runs the file after it)
    cmp 0,d0
    beq 9f
    movbu (LBUSY),d0
    cmp 0,d0
    bne 9f
    mov 1,d0
    movbu d0,(LBUSY)
    mov 0x91,d0
    call 0x7e449541,[d2,d3],12   # OlyTaSt(USRTEST_B)
9:  mov d2,psw
    nop
    nop
    movm (sp),[d2,d3,other]
    jmp %(cl_tgui)#x

# ---------------------------------------------------------------------------------------------------------------
.section .rp,"ax"
# R_TASK: task USRTEST_B's entry (the jump at the log flush's first byte). Not armed: the flush, as before. Then,
# armed: the runner. The flush returns here with `ret [d2,d3,a2,a3],80`.
R_TASK:
    movm [d2,d3,a2,a3],(sp)
    add -16,sp
    movbu (ARMED),d0
    cmp 0,d0
    bne 1f
    call F_ORIG,[],0
1:  movbu (ARMED),d0
    cmp 0,d0
    beq 9f
    mov 1,d0
    movbu d0,(LBUSY)
    call RUNNER,[d2,d3,a2,a3],48
    clr d0
    movbu d0,(LBUSY)
9:  ret [d2,d3,a2,a3],32
F_ORIG:                          # the flush's first two instructions, then the flush
    movm [d2,d3,a2,a3],(sp)
    add -64,sp
    jmp %(flush5)#x

RUNNER:                          # d3 = the status wherever a jump to R_END is taken
    mov 1,d0                     # RUN before ARMED is cleared: R_GUI sees one of them set at every moment, so a
    movbu d0,(RUN)               # quick second arm cannot start a second run
    clr d0
    movbu d0,(ARMED)
    mov ST,a0
    mov 6,d1
0:  mov d0,(a0)
    inc4 a0
    add -1,d1
    bne 0b
    movbu (BYARM),d0             # the stored arm: before anything else the stored value goes back to Off and the
    cmp 0,d0                     # bank to flash, so that a run that hangs cannot start again at the next start
    beq 4f
    clr d0
    movbu d0,(BYARM)
    mov %(setting)d,d0
    mov 1,d1
    call 0x7e67fc78,[],4         # the stored value: Off (R_GUI's setSetting wrote it too)
    call 0x7e680272,[],48        # the bank save API -> d0 = its result
    mov d0,d2
    mov %(setting)d,d0
    call 0x7e67fc52,[],4         # the stored value, read back
    mov d0,d1
    mov d2,a0
    mov %(cmd_armrun)d,d0
    call log_put,[],0            # cmd_armrun(stored value, save result)
    mov 3000,d0                  # the camera has just started: let live view settle
    call 0x7e449605,[d2],8
4:  mov 5,d3                     # 5: no still-shooting live view (0x51xx) within 120 s
    mov 1200,d2
1:  movhu (LAST),d0
    lsr 8,d0
    cmp 0x51,d0
    beq 2f
    mov 100,d0
    call 0x7e449605,[d2],8       # OlyTaDl(100 ms)
    add -1,d2
    bne 1b
    jmp R_END
2:  mov 447,d0                   # Debug Log On, for the run and after it: the records are the run's only output
    mov 1,d1
    call 0x7ee01d4e,[d2,d3,a2],32
    mov 1,d0
    movbu d0,(LOGON)
    call CARDWAIT,[d2,d3,a2,a3],32
    mov S_PATH,a0
    mov S_RMODE,a1
    call 0x7e5c52dc,[],20        # fileif_fopen(path, "r") -> a0 = handle or 0
    mov a0,a3
    mov 3,d3                     # 3: no EPM2CMD.BIN
    cmp 0,a3
    beq R_ENDJ
    mov SCR,a0
    mov 1,d0
    mov SCRMAX + 1,d1
    mov a3,a1
    call 0x7e5c536f,[],24        # fileif_fread(buffer, 1, bytes, handle) -> bytes read
    mov d0,d2
    mov a3,a0
    call 0x7e5c5308,[],12        # fileif_fclose
    mov 7,d3                     # 7: the file does not read, or is shorter than its header
    cmp 12,d2
    blt R_ENDJ
    mov 4,d3                     # 4: longer than 2,048 B
    cmp SCRMAX,d2
    bgt R_ENDJ
    mov 8,d3                     # 8: not a script of this format, or an operation is malformed
    mov (SCR),d0
    cmp MAGICV,d0
    bne R_ENDJ
    movhu (SCR + 8),d0
    add 12,d0
    cmp d2,d0
    bne R_ENDJ
STAMP:
    mov SCR,a3
    add d2,a3                    # a3 = the end of the operations, for the whole run
    mov SCR + 8,a0
    mov SEED,d0
    movbu (VARB),d1              # a byte that the Disable IBIS variant changes (its menus have one row less): a
    add d1,d0                    # script checked on one variant does not run on the other
3:  mov d0,d1
    asl 5,d1
    add d1,d0
    movbu (a0),d1
    add d1,d0
    inc a0
    cmp a3,a0
    bne 3b
    mov 9,d3                     # 9: the stamp is not this build's stamp of these bytes
    mov (SCR + 4),d1
    cmp d1,d0
    bne R_ENDJ
R_PASS0:
    mov d0,a0
    mov d2,d1
    mov %(cmd_start)d,d0
    call log_put,[],0            # cmd_start(size, stamp)
R_PASS:
    mov SCR + 12,a2
R_OP:                            # a2 = the next operation
    cmp a3,a2
    bcc R_PEND
    mov 8,d3
    mov a2,d0
    sub SCR,d0
    mov d0,(OFF)
    movbu (a2),d2                # d2 = the operation's first byte
    inc a2
    cmp %(op_shell)#x,d2
    bcc OP_SHELL
    cmp %(n_keys)d,d2
    bcs OP_GO                    # a key: no operand
    cmp %(op_wait)#x,d2
    bcs R_ENDJ
    cmp %(op_end)#x,d2
    bcc R_ENDJ
    call RD16,[],4
    mov d0,(ARG1)
    cmp %(op_set)#x,d2
    bcs OP_GO
    cmp %(op_get)#x,d2
    beq OP_GO
    call RD16,[],4
    mov d0,(ARG2)
OP_GO:
    cmp a3,a2
    bhi R_ENDJ                   # the operands end after the file
    movbu (PASS),d0
    cmp 0,d0
    beq R_OP
    cmp %(op_wait)#x,d2
    beq OP_WAIT
    cmp %(op_pace)#x,d2
    beq OP_PACE
R_REC:                           # an operation with a record. First the flush, when a ring has 128 records that are
    mov (RING0 + 4),d0           # not in the file: a run that is cut short keeps its records
    mov (RING0 + 8),d1
    sub d1,d0
    cmp 128,d0
    bcc 1f
    mov (RING1 + 4),d0
    mov (RING1 + 8),d1
    sub d1,d0
    add -128,d0
    cmp 384,d0
    bhi 2f                       # fewer than 128, or more than a ring holds (a ring that was never started)
1:  call CARDWAIT,[d2,d3,a2,a3],32
    call F_ORIG,[],0
    mov 1,d0                     # the flush cleared the busy byte: the task is still the run's
    movbu d0,(LBUSY)
2:  movbu (CUR_TAB),d0           # cmd_op(offset | first byte << 16, GUI state | menu tab << 24 | row << 16)
    asl 8,d0
    movbu (CUR_ROW),d1
    add d1,d0
    asl 16,d0
    movhu (LAST),d1
    add d1,d0
    mov d0,a0
    mov d2,d1
    asl 16,d1
    mov (OFF),d0
    add d0,d1
    mov %(cmd_op)d,d0
    call log_put,[],0
    cmp %(n_keys)d,d2
    bcs OP_KEY
    cmp %(op_shell)#x,d2
    beq SH_RUN
    cmp %(op_get)#x,d2
    beq OP_GET
OP_SET:
    mov (ARG1),d0                # set
    mov (ARG2),d1
    call 0x7e67f882,[d2,d3],12   # the current bank
    cmp %(op_setc)#x,d2
    beq R_OP
    mov (ARG1),d0
    mov (ARG2),d1
    call 0x7e67fc78,[],4         # the stored bank
    bra R_OP
OP_GET:
    mov (ARG1),d0
    call 0x7e67f822,[],4
    mov d0,a0
    clr d1
    call VALREC,[],4
    bra R_OP
OP_KEY:
    mov KEYT,a0
    add d2,a0
    add d2,a0
    movbu (a0),d2
    movbu (1,a0),d0
    asl 8,d0
    add d0,d2                    # d2 = the key code
    mov 0x02000000,d0            # the press word, then the release word
    add d2,d0
    clr d1
    call 0x7e880eff,[d2],8
    mov 0x02010000,d0
    add d2,d0
    clr d1
    call 0x7e880eff,[d2],8
    mov (PACE),d0
    bra OP_DELAY
OP_PACE:
    mov (ARG1),d0
    mov d0,(PACE)
    bra R_OP
OP_WAIT:
    mov (ARG1),d0
OP_DELAY:
    cmp 0,d0
    beq R_OP
    call 0x7e449605,[d2],8       # OlyTaDl(ms)
R_OPJ:
    jmp R_OP
R_ENDJ:
    jmp R_END
OP_SHELL:                        # 0x80 + n, n characters: in both passes the line goes to PBUF
    and 0x7f,d2
    beq R_ENDJ
    mov a2,a1
    add d2,a2
    cmp a3,a2
    bhi R_ENDJ
    mov d2,d1
    call SETLINE,[],4
    movbu (PASS),d0
    cmp 0,d0
    bne 1f
    call DENY,[d2,d3,a2,a3],32   # the check: a line of the deny-list ends the run before anything ran
    mov 2,d3                     # 2: a shell line is on the deny-list
    cmp 0,d0
    bne R_ENDJ
    bra R_OPJ
1:  mov %(op_shell)#x,d2
    jmp R_REC
SH_RUN:
    call CARDWAIT,[d2,d3,a2,a3],32   # the camera's own card writes (a picture) end before each shell line
    mov (CAPW),a0                # an empty capture
    clr d0
    movbu d0,(a0)
    mov PBUF,a0
    call 0x7e503cb7,[a2],72      # the U_SHELL parser, as ADJ sub-op 15 calls it -> d0
    mov d0,(ARG1)
    mov (CAPW),a1                # the answer's length
    mov a1,a0
    clr d2
3:  movbu (a0),d0
    cmp 0,d0
    beq 4f
    inc a0
    inc d2
    cmp CAPMAX,d2
    bcs 3b
4:  mov (ARG1),a0                # cmd_val(offset | length << 16, return value)
    mov d2,d1
    call VALREC,[],4
    cmp 96,d2
    bls 5f
    mov 96,d2
5:  cmp 0,d2                     # cmd_data(8 bytes of the answer), its first 96 bytes
    ble R_OPJ
    mov (a1),d1
    mov (4,a1),a0
    mov %(cmd_data)d,d0
    call log_put,[],0
    add 8,a1
    add -8,d2
    bra 5b

R_PEND:                          # a pass ended
    movbu (PASS),d0
    cmp 0,d0
    bne 1f
    inc d0                       # every operation passed the check: run them from the first
    movbu d0,(PASS)
    mov 6,d3                     # 6: the console capture is in use, or no memory for it
    call 0x7e50647b,[],0         # the console capture: none may be active (ADJ's)
    cmp 0,a0
    bne R_END
    call 0x7e507325,[],4         # a 16 KiB block, as 0x7e506460 takes it
    cmp 0,a0
    beq R_END
    mov a0,(CAPW)
    mov 1,d0
    movbu d0,(CAPON)
    jmp R_PASS
1:  clr d3                       # 0: every operation ran
R_END:                           # cmd_end(status | offset of the last operation << 16, GUI state)
    movhu (LAST),d0
    mov d0,a0
    mov (OFF),d1
    asl 16,d1
    add d3,d1
    mov %(cmd_end)d,d0
    call log_put,[],0
    call CARDWAIT,[d2,d3,a2,a3],32
    call F_ORIG,[],0             # the flush: every record of the run is in EPM2LOG.BIN before the end signal
    mov 1,d0
    movbu d0,(LBUSY)
    mov 3,d3                     # the end signal: three half presses of the shutter button (autofocus)
6:  mov 48,d2                    # "ui key skey 256 0" presses, "... 1" releases
7:  mov S_HALF,a1
    mov 16,d1
    call SETLINE,[],4
    movbu d2,(PBUF + 16)
    mov PBUF,a0
    call 0x7e503cb7,[a2],72
    mov 1000,d0
    call 0x7e449605,[d2],8
    inc d2
    cmp 50,d2
    bne 7b
    add -1,d3
    bne 6b
    movbu (CAPON),d0
    cmp 0,d0
    beq 8f
    call 0x7e506488,[],4         # free the capture block (the pointer becomes 0)
8:  clr d0
    movbu d0,(RUN)
    ret [d2,d3,a2,a3],48

# RD16: a2 -> d0 = the u16 at a2 (low byte first), a2 += 2
RD16:
    movbu (a2),d0
    movbu (1,a2),d1
    asl 8,d1
    add d1,d0
    add 2,a2
    ret [],4

# VALREC: a0 = a value, d1 = 16 bits more -> the record cmd_val(offset | d1 << 16, value)
VALREC:
    asl 16,d1
    mov (OFF),d0
    add d0,d1
    mov %(cmd_val)d,d0
    call log_put,[],0
    ret [],4

# SETLINE: a1 = characters, d1 = their number (1 to 127) -> PBUF: the characters, then zeros to 128 bytes
SETLINE:
    mov PBUF,a0
    clr d0
1:  mov d0,(a0)
    inc4 a0
    cmp PBUF + 128,a0
    bne 1b
    mov PBUF,a0
2:  movbu (a1),d0
    movbu d0,(a0)
    inc a0
    inc a1
    add -1,d1
    bne 2b
    ret [],4

# DENY: the line in PBUF -> d0 = 1 if it starts with an entry of DENYT, or, after the entry "sdk api " (SDKP, the last
# of DENYT), with an entry of the table that follows it. An entry is {u8 length, characters}; a 0 ends a table.
DENY:
    mov PBUF,a0
    mov DENYT,a1
1:  movbu (a1),d1
    cmp 0,d1
    beq 8f
    inc a1
    mov a1,a3                    # a3 = the entry's characters
    mov a0,a2
2:  movbu (a2),d0
    movbu (a1),d2
    cmp d2,d0
    bne 4f
    inc a2
    inc a1
    add -1,d1
    bne 2b
    cmp SDKP,a3
    bne 9f
    mov a2,a0                    # "sdk api ": the rest of the line against the second table
    inc a1
    bra 1b
4:  add d1,a1
    bra 1b
8:  clr d0
    ret [d2,d3,a2,a3],32
9:  mov 1,d0
    ret [d2,d3,a2,a3],32

# CARDWAIT: wait until neither card-looks' task nor the camera writes the card (as the log flush checks), at most
# 30 s -> d0 = 0, or 1 if it stayed busy
CARDWAIT:
    mov 300,d3
1:  movbu (CL_FLAGS),d0
    cmp 0,d0
    bne 2f
    call 0x7ecd360a,[d2],8       # the GUI's isMediaWriting(): 1 while the card is written
    cmp 0,d0
    beq 9f
2:  mov 100,d0
    call 0x7e449605,[d2],8
    add -1,d3
    bne 1b
    mov 1,d0
9:  ret [d2,d3,a2,a3],32

