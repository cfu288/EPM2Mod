# The card runner: a Custom Menu J row runs the allow-listed lines of C:\EPM2CMD.TXT through the shell parser, with
# the console text captured as ADJ sub-op 15 captures it, and writes C:\EPM2CMD.LOG. A developer test tool, not for
# a release (experiments/2026-12-07-card-runner/NOTES.md). mkspec.py fills the named fields and places the sections.
# A literal per-cent sign is written twice.
#
# Calls of stock code use the [regs],frame of a stock caller (the call instruction makes the callee's frame).
# Own routines: `call X,[d2,d3,a2,a3],F` and `ret [d2,d3,a2,a3],F`; (0,sp) stays free as the return slot.

.equ OUT,     0xbe4ca000         # the log text, 20,480 B, in the RAM gap after the kernel range (uncached alias); the
                                 # gap's only other user is stock-films' MATPTR, 0x7E4C9FC0-0x7E4C9FD0 (NOTES 3.4)
.equ OUTCAP,  20480
.equ OUTSOFT, 20480 - 256        # lines' text stops here; the end lines may use the rest
.equ RU,      0xbe4f6800         # after the film blocks (0x7E4D1000-0x7E4F6800), before the log's rings (0x7E4F9000)
.equ SCR,     RU                 # EPM2CMD.TXT, at most 4,096 B (4,097 read to see a longer file)
.equ SCRMAX,  4096
.equ LINE,    RU + 0x1100        # the stripped line (128 B)
.equ PBUF,    RU + 0x1180        # the copy the parser gets (it may change it)
.equ ST,      RU + 0x1200
.equ POS,     ST + 0             # u32: bytes in OUT
.equ LIMIT,   ST + 4             # u32: OUTSOFT, then OUTCAP for the end lines
.equ FULL,    ST + 8             # u8: text was cut
.equ NRUN,    ST + 9             # u8: shell lines run
.equ NREF,    ST + 10            # u8: lines refused
.equ STAT,    ST + 11            # u8: exit status (0 passed, 2 refused, 3 no file, 4 too long, 5 no live view, 6 no capture
                                 # memory, 7 the file does not read)
.equ ERRS,    ST + 12            # u8: card errors
.equ PASS,    ST + 13            # u8: 0 the check of every line (nothing runs), 1 the run
.equ NULN,    ST + 14            # u16: the number of a line with a NUL byte (0: none)
.equ LNO,     ST + 16            # u32: line number
.equ SIZE,    ST + 20            # u32: bytes read
.equ NL,      ST + 24            # u32: lines in the file
.equ RET,     ST + 28            # u32: the parser's return value
.equ PLAYED,  ST + 32            # u8: a line that opens playback passed the check (camshell.PLAYBACK)
.equ CAPW,    0x602a9b64         # the console capture's pointer (ADJ: 0x7e506460 sets it, 0x7e506488 frees it)
.equ PST,     0xbe4fd040         # the log's state block, cleared at every start by log-menu's T_BOOT
.equ LBUSY,   PST + 0            # u8: task USRTEST_B runs (the log flush, or this runner)
.equ ARMED,   PST + 84           # u8: the row was set to On; the task runs the file when live view shows
.equ RUN,     PST + 85           # u8: a run is under way
.equ LAST,    PST + 86           # u16: the last GUI state
.equ LANG,    %(lang)#x          # word: the pointer array of the loaded language
.equ CAPMAX,  16383

# ---------------------------------------------------------------------------------------------------------------
.section .rg,"ax"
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
    bne 5f
    mov %(setting)d,d0           # back to Off, as Load Looks does: setSetting(setting, 1)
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

RUNNER:
    clr d0
    movbu d0,(ARMED)
    mov ST,a0                    # the state: 36 bytes of 0
    mov 9,d1
0:  mov d0,(a0)
    inc4 a0
    add -1,d1
    bne 0b
    mov OUTSOFT,d0
    mov d0,(LIMIT)
    mov 1,d0
    movbu d0,(RUN)
    mov 1200,d2                  # wait for still-shooting live view (0x51xx), at most 120 s
1:  movhu (LAST),d0
    lsr 8,d0
    cmp 0x51,d0
    beq 2f
    mov 100,d0
    call 0x7e449605,[d2],8       # OlyTaDl(100 ms)
    add -1,d2
    bne 1b
    mov S_NOLV,a0
    mov 5,d0
    bra R_STOP
2:  mov S_HEAD,a0
    call PUTS,[d2,d3,a2,a3],32
    call CARDWAIT,[d2,d3,a2,a3],32
    mov S_PTXT,a0
    mov S_RMODE,a1
    call 0x7e5c52dc,[],20        # fileif_fopen(path, "r") -> a0 = handle or 0
    mov a0,a3
    cmp 0,a3
    bne 3f
    mov 1,d1                     # card error 1: EPM2CMD.TXT does not open
    clr d0
    call CARDERR,[d2,d3,a2,a3],32
    mov -1,d0
    mov d0,(SIZE)
    mov S_NOFILE,a0
    mov 3,d0
    bra R_STOP
3:  mov SCR,a0
    mov 1,d0
    mov SCRMAX + 1,d1
    mov a3,a1
    call 0x7e5c536f,[],24        # fileif_fread(buffer, 1, bytes, handle) -> bytes read
    mov d0,d2
    mov a3,a0
    call 0x7e5c5308,[],12        # fileif_fclose
    mov d2,(SIZE)
    cmp 0,d2
    bge 31f
    mov 6,d1                     # card error 6: EPM2CMD.TXT does not read; d0 = fread's return value
    mov d2,d0
    call CARDERR,[d2,d3,a2,a3],32
    mov S_NOREAD,a0
    mov 7,d0
    bra R_STOP
31:
    mov S_TOOBIG,a0
    mov 4,d0
    cmp SCRMAX,d2
    bhi R_STOP
    mov SCR,a0                   # NUL at the end; count the lines
    add d2,a0
    clr d0
    movbu d0,(a0)
    mov SCR,a0
    clr d1
    clr d3                       # the last byte
4:  movbu (a0),d0
    cmp 0,d0
    bne 41f
    mov SCR,d0                   # the NUL at the end, or a NUL in the file
    add d2,d0
    cmp a0,d0
    beq 5f
    mov d1,d0                    # in the file: its line is refused (code 5), the NUL becomes a 1
    inc d0
    movhu d0,(NULN)
    mov 1,d0
    movbu d0,(a0)
41: mov d0,d3
    inc a0
    cmp 10,d0
    bne 4b
    inc d1
    bra 4b
5:  cmp 0,d3
    beq 6f
    cmp 10,d3
    beq 6f
    inc d1
6:  mov d1,(NL)
    mov S_FILE,a0                # "# EPM2CMD.TXT: N bytes, M lines"
    call PUTS,[d2,d3,a2,a3],32
    mov (SIZE),d0
    call PUTD,[d2,d3,a2,a3],32
    mov S_BYTES,a0
    call PUTS,[d2,d3,a2,a3],32
    mov (NL),d0
    call PUTD,[d2,d3,a2,a3],32
    mov S_LINES,a0
    call PUTS,[d2,d3,a2,a3],32
    mov (SIZE),d1
    mov (NL),a0
    mov %(cmd_start)d,d0
    call log_put,[],0
    call 0x7e50647b,[],0         # the console capture: none may be active (ADJ's)
    cmp 0,a0
    bne 7f
    call 0x7e507325,[],4         # a 16 KiB block, as 0x7e506460 takes it
    cmp 0,a0
    beq 7f
    mov a0,(CAPW)
    mov SCR,a2
    bra R_LINE
7:  mov 2,d1                     # card error 2 (memory): no capture block
    mov a0,d0
    call CARDERR,[d2,d3,a2,a3],32
    mov S_NOCAP,a0
    mov 6,d0
R_STOP:                          # a0 = the text of why nothing (more) runs, d0 = the status
    movbu d0,(STAT)
    call PUTS,[d2,d3,a2,a3],32
    bra R_FIN

R_LINE:                          # a2 = the next line in SCR; two passes: the check of every line, then the run
    movbu (a2),d0
    cmp 0,d0
    bne 10f
    movbu (PASS),d0
    cmp 0,d0
    bne R_DONE
    inc d0                       # every line passed the check: run them from the first
    movbu d0,(PASS)
    clr d0
    mov d0,(LNO)
    movbu d0,(PLAYED)
    mov SCR,a2
    bra R_LINE
10: mov (LNO),d0
    inc d0
    mov d0,(LNO)
    mov a2,a3                    # a3 = the line's end ('\n' or NUL)
1:  movbu (a3),d0
    cmp 0,d0
    beq 2f
    cmp 10,d0
    beq 2f
    inc a3
    bra 1b
2:  mov a3,a1                    # strip spaces and CR at both ends
3:  cmp a2,a1
    beq 4f
    movbu (-1,a1),d0
    cmp 32,d0
    beq 31f
    cmp 13,d0
    bne 4f
31: add -1,a1
    bra 3b
4:  movbu (a2),d0
    cmp 32,d0
    beq 41f
    cmp 13,d0
    bne 5f
41: cmp a1,a2
    beq 5f
    inc a2
    bra 4b
5:  mov a1,d2
    sub a2,d2                    # d2 = length
    mov LINE,a0                  # copy at most 127 characters
    mov a2,a1
    mov d2,d1
    cmp 127,d1
    bls 6f
    mov 127,d1
6:  cmp 0,d1
    beq 7f
    movbu (a1),d0
    movbu d0,(a0)
    inc a0
    inc a1
    add -1,d1
    bra 6b
7:  clr d0
    movbu d0,(a0)
    mov a3,a2                    # the next line
    movbu (a2),d0
    cmp 0,d0
    beq 8f
    inc a2
8:  cmp 0,d2
    beq R_LINE                   # empty
    mov (LNO),d0
    cmp %(lines_max)d,d0
    bhi R_MANY
    movhu (NULN),d1
    cmp d1,d0
    beq R_NUL
    movbu (LINE),d0
    cmp 35,d0                    # '#': a comment, copied in the run
    bne 9f
    movbu (PASS),d0
    cmp 0,d0
    beq R_LINE
    mov LINE,a0
    call PUTS,[d2,d3,a2,a3],32
    mov S_NL,a0
    call PUTS,[d2,d3,a2,a3],32
    bra R_LINE
9:  mov LINE,a0
    mov d2,d0
    call CHECK,[d2,d3,a2,a3],32  # -> d0 code, a0 the shell line, d1 ms
    mov a0,a3
    mov d1,(RET)
    bra R_VERD
R_NUL:
    mov 5,d0
    bra 1f
R_MANY:
    mov 6,d0
1:  mov LINE,a3
R_VERD:                          # d0 = the verdict, a3 = the shell line
    mov d0,d3
    movbu (PASS),d0              # the check: only a refusal goes on (it is logged; nothing has run)
    cmp 0,d0
    bne 1f
    mov d3,d0
    and 255,d0                   # 0 runs, 0x100 waits
    beq R_LINE
1:  mov d3,d1
    asl 16,d1
    mov (LNO),d0
    add d0,d1
    mov (RET),a0
    cmp 0x100,d3
    beq 1f
    clr d0
    mov d0,a0
1:  mov %(cmd_line)d,d0
    call log_put,[],0
    cmp 0,d3
    beq R_RUN
    cmp 0x100,d3
    bne R_REF
    mov (RET),d0                 # wait
    cmp 0,d0
    beq R_LINE
    call 0x7e449605,[d2],8       # OlyTaDl(ms)
    bra R_LINE
R_REF:
    mov S_REF1,a0                # REFUSED line N 'LINE': reason
    call PUTS,[d2,d3,a2,a3],32
    mov (LNO),d0
    call PUTD,[d2,d3,a2,a3],32
    mov S_REF1B,a0
    call PUTS,[d2,d3,a2,a3],32
    mov LINE,a0
    call PUTS,[d2,d3,a2,a3],32
    mov S_REF2,a0
    call PUTS,[d2,d3,a2,a3],32
    mov REASONS,a0               # the reason's text: the d3-th of a list of NUL-ended texts, from 1
1:  add -1,d3
    beq 3f
2:  movbu (a0),d0
    inc a0
    cmp 0,d0
    bne 2b
    bra 1b
3:  call PUTS,[d2,d3,a2,a3],32
    mov S_NL,a0
    call PUTS,[d2,d3,a2,a3],32
    movbu (NREF),d0
    inc d0
    movbu d0,(NREF)
    mov 2,d0
    movbu d0,(STAT)
    bra R_DONE
R_RUN:
    call CARDWAIT,[d2,d3,a2,a3],32   # the camera's own card writes (a picture) end before each shell line
    cmp 0,d0
    beq 10f
    mov 5,d1                     # card error 5: the card stayed busy for 30 s; d0 = the line number (it runs)
    mov (LNO),d0
    call CARDERR,[d2,d3,a2,a3],32
10: mov S_GT,a0                  # > LINE
    call PUTS,[d2,d3,a2,a3],32
    mov a3,a0
    call PUTS,[d2,d3,a2,a3],32
    mov S_NL,a0
    call PUTS,[d2,d3,a2,a3],32
    mov PBUF,a0                  # the parser's copy: 128 bytes, the line, zeros
    clr d0
    mov 32,d1
1:  mov d0,(a0)
    inc4 a0
    add -1,d1
    bne 1b
    mov PBUF,a0
2:  movbu (a3),d0
    movbu d0,(a0)
    inc a0
    inc a3
    cmp 0,d0
    bne 2b
    mov (CAPW),a0                # an empty capture
    clr d0
    movbu d0,(a0)
    mov PBUF,a0
    call 0x7e503cb7,[a2],72      # the U_SHELL parser, as ADJ sub-op 15 calls it -> d0
    mov d0,(RET)
    mov (CAPW),a0                # the captured text, without trailing white space, and a newline
    clr d2
3:  movbu (a0),d0
    cmp 0,d0
    beq 4f
    inc a0
    inc d2
    cmp CAPMAX,d2
    bcs 3b
4:  mov (CAPW),a1
5:  cmp 0,d2
    beq 6f
    mov a1,a0
    add d2,a0
    movbu (-1,a0),d0
    cmp 32,d0
    bhi 6f
    add -1,d2
    bra 5b
6:  mov a1,a0
    mov d2,d0
    call PUTN,[d2,d3,a2,a3],32
    mov S_NL,a0
    call PUTS,[d2,d3,a2,a3],32
    movbu (NRUN),d0
    inc d0
    movbu d0,(NRUN)
    mov (LNO),d1                 # cmd_done: return value, output bytes | line << 16
    asl 16,d1
    add d2,d1
    mov d1,a0
    mov (RET),d1
    mov %(cmd_done)d,d0
    call log_put,[],0
    bra R_LINE

R_DONE:
    call 0x7e506488,[],4         # free the capture block (the pointer becomes 0)
R_FIN:
    mov OUTCAP,d0
    mov d0,(LIMIT)
    movbu (FULL),d0
    cmp 0,d0
    beq 1f
    mov S_CUT,a0
    call PUTS,[d2,d3,a2,a3],32
1:  mov S_EXIT,a0                # "# exit S: ran R, refused F"
    call PUTS,[d2,d3,a2,a3],32
    movbu (STAT),d0
    call PUTD,[d2,d3,a2,a3],32
    mov S_RAN,a0
    call PUTS,[d2,d3,a2,a3],32
    movbu (NRUN),d0
    call PUTD,[d2,d3,a2,a3],32
    mov S_REFD,a0
    call PUTS,[d2,d3,a2,a3],32
    movbu (NREF),d0
    call PUTD,[d2,d3,a2,a3],32
    mov S_NL,a0
    call PUTS,[d2,d3,a2,a3],32
    call WRITE,[d2,d3,a2,a3],32  # -> d0 = bytes written
    movbu (FULL),d1              # bit 24: the log was cut
    asl 24,d1
    add d1,d0
    mov d0,a0
    movbu (ERRS),d1              # cmd_end: {run, refused, status, card errors}, log bytes
    asl 8,d1
    movbu (STAT),d0
    add d0,d1
    asl 8,d1
    movbu (NREF),d0
    add d0,d1
    asl 8,d1
    movbu (NRUN),d0
    add d0,d1
    mov %(cmd_end)d,d0
    call log_put,[],0
    clr d0
    movbu d0,(RUN)
    ret [d2,d3,a2,a3],48

# WRITE: OUT to C:\EPM2CMD.LOG (replaced), padded to whole sectors with spaces and a newline -> d0 = bytes written
WRITE:
    mov (POS),d2
    mov d2,d0
    and 511,d0
    beq 2f
    mov OUT,a0
    add d2,a0
1:  mov 32,d0
    movbu d0,(a0)
    inc a0
    inc d2
    mov d2,d0
    and 511,d0
    bne 1b
    mov 10,d0
    movbu d0,(-1,a0)
2:  call CARDWAIT,[d2,d3,a2,a3],32
    cmp 0,d0
    bne 8f
    mov S_PLOG,a0
    mov S_WMODE,a1
    call 0x7e5c52dc,[],20        # fileif_fopen(path, "w")
    mov a0,a3
    cmp 0,a3
    bne 3f
    mov 3,d1                     # card error 3: EPM2CMD.LOG does not open
    clr d0
    bra 9f
3:  clr d3                       # bytes written
4:  cmp d2,d3
    bcc 7f
    mov 3,d0
    mov d0,(4,sp)                # at most 3 tries per sector, as the log flush
5:  mov OUT,a0
    add d3,a0
    mov 1,d0
    mov 512,d1
    mov a3,a1
    call 0x7e5c5339,[],24        # fileif_fwrite(buffer, 1, 512, handle) -> bytes written
    cmp 512,d0
    beq 6f
    mov (4,sp),d1
    add -1,d1
    mov d1,(4,sp)
    beq 51f
    cmp 0,d0
    bne 51f
    mov 100,d0
    call 0x7e449605,[d2],8
    bra 5b
51: mov a3,a0
    call 0x7e5c5308,[],12
    mov 4,d1                     # card error 4: a sector was not written; d0 = bytes written before it
    mov d3,d0
    bra 9f
6:  add 512,d3
    bra 4b
7:  mov a3,a0
    call 0x7e5c5308,[],12        # fileif_fclose
    mov d3,d0
    ret [d2,d3,a2,a3],32
8:  mov 5,d1                     # card error 5: the card stayed busy for 30 s
    clr d0
9:  call CARDERR,[d2,d3,a2,a3],32
    clr d0
    ret [d2,d3,a2,a3],32

# CARDWAIT: wait until the card is not written, at most 30 s -> d0 = 0, or 1 if it stayed busy
CARDWAIT:
    mov 300,d3
1:  call 0x7ecd360a,[d2],8       # the GUI's isMediaWriting(): 1 while the card is written
    cmp 0,d0
    beq 9f
    mov 100,d0
    call 0x7e449605,[d2],8
    add -1,d3
    bne 1b
    mov 1,d0
9:  ret [d2,d3,a2,a3],32

# CARDERR: d1 = what (1 open EPM2CMD.TXT, 2 no capture memory, 3 open EPM2CMD.LOG, 4 write, 5 card busy, 6 read
# EPM2CMD.TXT), d0 = value -> cmd_card(what, value)
CARDERR:
    mov d0,a0
    mov %(cmd_card)d,d0
    call log_put,[],0
    movbu (ERRS),d0
    inc d0
    movbu d0,(ERRS)
    ret [d2,d3,a2,a3],32

# PUTS: a0 = a NUL-ended text -> OUT. PUTN: a0 = text, d0 = bytes -> OUT. Both stop at LIMIT and set FULL.
PUTS:
    mov a0,a1
    clr d0
1:  movbu (a1),d1
    cmp 0,d1
    beq PUTN
    inc a1
    inc d0
    bra 1b
PUTN:
    mov (POS),d2
    mov (LIMIT),d3
    mov OUT,a1
    add d2,a1
1:  cmp 0,d0
    beq 9f
    cmp d3,d2
    bcs 2f
    mov 1,d1
    movbu d1,(FULL)
    bra 9f
2:  movbu (a0),d1
    movbu d1,(a1)
    inc a0
    inc a1
    inc d2
    add -1,d0
    bra 1b
9:  mov d2,(POS)
    ret [d2,d3,a2,a3],32

# PUTD: d0 = an unsigned number -> OUT in decimal
PUTD:
    mov sp,a0
    add 15,a0                    # the digits end at (15,sp): at most 10 digits in (5,sp) .. (14,sp)
    clr d1
    movbu d1,(a0)
1:  clr d1
    mov d1,mdr
    mov 10,d1
    divu d1,d0
    mov mdr,d1
    add 48,d1
    add -1,a0
    movbu d1,(a0)
    cmp 0,d0
    bne 1b
    call PUTS,[d2,d3,a2,a3],32
    ret [d2,d3,a2,a3],32

# ---------------------------------------------------------------------------------------------------------------
# CHECK: a0 = a stripped line, d0 = its length -> d0 = 0 run (a0 = the shell line), 0x100 wait (d1 = ms), else a
# refusal code (1 never-send, 2 not allowed, 3 setting value, 4 long, 5 not printable, 7 wait, 8 computer step,
# 9 refused on the camera, 10 magnify after playback). allow.py has the model of this routine.
CHECK:
    mov a0,a2
    mov 4,d1
    cmp 127,d0
    bhi C_RET
    mov a2,a1
1:  movbu (a1),d0
    cmp 0,d0
    beq 2f
    inc a1
    mov 5,d1
    cmp 32,d0
    bcs C_RET
    cmp 126,d0
    bhi C_RET
    bra 1b
2:  mov a2,a0
    mov S_SEND,a1
    call PFX,[d2,d3],12
    cmp 0,d0
    beq 3f
    add 5,a2
3:  mov a2,a0
    mov S_WAIT,a1
    call PFX,[d2,d3],12
    cmp 0,d0
    bne C_WAIT
    mov STEPS,a3                 # expect, save, until: a word, then a space or the end
    mov 8,d1
4:  movbu (a3),d0
    cmp 0,d0
    beq 5f
    mov a2,a0
    mov a3,a1
    call PFX,[d2,d3],12
    movbu (a3),d2
    add d2,a3
    inc a3
    cmp 0,d0
    beq 4b
    mov a2,a0
    add d2,a0
    movbu (a0),d0
    cmp 32,d0
    beq C_RET
    cmp 0,d0
    beq C_RET
    bra 4b
5:  mov NEVERT,a3                # never-send prefixes: camshell's (1), then the runner's (9)
    mov 1,d1
6:  movbu (a3),d0
    cmp 0,d0
    beq 7f
    mov a2,a0
    mov a3,a1
    call PFX,[d2,d3],12
    movbu (a3),d2
    add d2,a3
    inc a3
    cmp 0,d0
    bne C_RET
    bra 6b
7:  cmp 9,d1
    beq 8f
    mov 9,d1
    mov RNEVER,a3
    bra 6b
8:  mov a2,a0
    call MATCH,[d2,d3,a2,a3],32
    mov d0,d1
    cmp 0,d1
    bne C_RET
    mov a2,a0                    # magnify after playback (camshell.MAGNIFY, PLAYBACK): code 10
    mov MAGT,a1
    call INLIST,[d2,d3,a2,a3],32
    movbu (PLAYED),d1
    and d0,d1
    beq 81f
    mov 10,d1
    bra C_RET
81: mov a2,a0
    mov PLAYT,a1
    call INLIST,[d2,d3,a2,a3],32
    cmp 0,d0
    beq C_RET
    movbu d0,(PLAYED)
C_RET:
    mov d1,d0
    mov a2,a0
    ret [d2,d3,a2,a3],32
C_WAIT:                          # wait N or N.F (F 1 to 3 digits), 0 to 60 s -> d1 = ms
    mov a2,a0
    add 5,a0
    clr d2                       # whole seconds
    clr d3                       # digits
1:  movbu (a0),d0
    add -48,d0
    cmp 9,d0
    bhi 2f
    mov d2,d1
    asl 2,d1
    add d2,d1
    add d1,d1
    add d0,d1
    mov d1,d2
    inc a0
    inc d3
    bra 1b
2:  cmp 0,d3
    beq C_BADW
    cmp 2,d3
    bhi C_BADW
    mov 1000,d1
    mov d2,d0
    mul d1,d0
    mov d0,d2                    # ms
    movbu (a0),d0
    cmp 0,d0
    beq 5f
    cmp 46,d0                    # '.'
    bne C_BADW
    inc a0
    mov 100,d3                   # the place of the next digit, in ms
3:  movbu (a0),d0
    cmp 0,d0
    beq 4f
    add -48,d0
    cmp 9,d0
    bhi C_BADW
    cmp 0,d3
    beq C_BADW                   # a fourth digit
    mul d3,d0
    add d0,d2
    mov d3,d0
    clr d1
    mov d1,mdr
    mov 10,d1
    divu d1,d0
    mov d0,d3
    inc a0
    bra 3b
4:  cmp 100,d3
    beq C_BADW                   # a point without a digit
5:  cmp 60000,d2
    bhi C_BADW
    mov d2,d1
    mov 0x100,d0
    mov a2,a0
    ret [d2,d3,a2,a3],32
C_BADW:
    mov 7,d1
    bra C_RET

# INLIST: a0 = a text, a1 = {u8 length, characters} ... 0 -> d0 = 1 if the text equals one of them
INLIST:
    mov a0,a2
    mov a1,a3
1:  movbu (a3),d2
    cmp 0,d2
    beq 9f
    mov a2,a0
    mov a3,a1
    call PFX,[d2,d3],12          # a0 ends after the prefix when it fits
    add d2,a3
    inc a3
    cmp 0,d0
    beq 1b
    movbu (a0),d0
    cmp 0,d0
    bne 1b
    mov 1,d0
    ret [d2,d3,a2,a3],32
9:  clr d0
    ret [d2,d3,a2,a3],32

# PFX: a0 = a text, a1 = {u8 length, characters} -> d0 = 1 if the text starts with those characters (d1 kept)
PFX:
    movbu (a1),d3
    inc a1
1:  cmp 0,d3
    beq 8f
    movbu (a0),d0
    movbu (a1),d2
    cmp d2,d0
    bne 9f
    inc a0
    inc a1
    add -1,d3
    bra 1b
8:  mov 1,d0
    ret [d2,d3],12
9:  clr d0
    ret [d2,d3],12

# MATCH: a0 = a shell line -> d0 = 0 (a pattern fits), 2 (none), 3 (a setting value the list does not name)
# Patterns: {u16 size, tokens}, size 0 ends. a2 = the token in the pattern, a3 = the token in the line, d3 = its length
MATCH:
    mov a0,(4,sp)
    mov ALLOWT,a2
M_PAT:
    movbu (a2),d0
    movbu (1,a2),d1
    asl 8,d1
    add d1,d0
    cmp 0,d0
    beq M_NONE
    mov a2,d1
    add d0,d1
    mov d1,(8,sp)                # the next pattern
    add 2,a2
    mov (4,sp),a3
M_TOK:
    mov (8,sp),d0
    cmp a2,d0
    beq M_END                    # all tokens fit: the line must end here
    movbu (a2),d2                # the kind
    cmp %(SETV)d,d2
    beq M_SETV
    mov a3,a0                    # d3 = the token's length
    clr d3
2:  movbu (a0),d0
    cmp 0,d0
    beq 3f
    cmp 32,d0
    beq 3f
    inc a0
    inc d3
    bra 2b
3:  cmp 0,d3
    beq M_FAIL
    cmp %(LIT)d,d2
    beq M_LIT
    cmp %(DEC)d,d2
    beq M_DEC
    cmp %(NUM)d,d2
    beq M_NUM
    cmp %(ALT)d,d2
    beq M_ALT
    cmp %(WORD)d,d2
    beq M_WORD
    cmp %(INFO)d,d2
    bne M_DIR
M_INFO:                          # 0, or 1 to 4 digits without a leading 0, at most the token's u16
    cmp 4,d3
    bhi M_FAIL
    movbu (a3),d0
    cmp 48,d0
    bne 1f
    cmp 1,d3
    bne M_FAIL
1:  clr d1
    mov a3,a0
    mov d3,d2
2:  movbu (a0),d0
    add -48,d0
    cmp 9,d0
    bhi M_FAIL
    mov d1,a1
    asl 2,d1
    add a1,d1
    add d1,d1
    add d0,d1
    inc a0
    add -1,d2
    bne 2b
    movbu (1,a2),d0
    movbu (2,a2),d2
    asl 8,d2
    add d2,d0
    cmp d0,d1
    bhi M_FAIL
    add 3,a2
    bra M_NEXT
M_LIT:
    movbu (1,a2),d0
    cmp d3,d0
    bne M_FAIL
    mov a2,a1
    add 2,a1
    mov a3,a0
    call EQ,[d2],8
    cmp 0,d0
    beq M_FAIL
    movbu (1,a2),d0
    add 2,d0
    add d0,a2
    bra M_NEXT
M_DEC:
    movbu (1,a2),d0
    movbu d0,(13,sp)
    movbu (2,a2),d0
    movbu d0,(14,sp)
    add 3,a2
M_DECF:                          # (13,sp) .. (14,sp) digits, all digits
    movbu (13,sp),d0
    cmp d0,d3
    bcs M_FAIL
    movbu (14,sp),d0
    cmp d0,d3
    bhi M_FAIL
    mov a3,a0
    mov d3,d0
    call DIGITS,[],4
    cmp 0,d0
    beq M_FAIL
    bra M_NEXT
M_NUM:
    inc a2
    mov a3,a0
    mov d3,d0
    call DIGITS,[],4
    cmp 0,d0
    beq 1f
    cmp 5,d3
    bls M_NEXT
    bra M_FAIL
1:  cmp 3,d3                     # 0x and 1 to 4 hex digits
    bcs M_FAIL
    cmp 6,d3
    bhi M_FAIL
    movbu (a3),d0
    cmp 48,d0
    bne M_FAIL
    movbu (1,a3),d0
    cmp 120,d0
    bne M_FAIL
    mov a3,a0
    add 2,a0
    mov d3,d1
    add -2,d1
2:  movbu (a0),d0
    mov HEXCH,a1
    call INSET,[d2,a2],12
    cmp 0,d0
    beq M_FAIL
    inc a0
    add -1,d1
    bne 2b
    bra M_NEXT
M_ALT:
    movbu (1,a2),d2              # the number of words
    add 2,a2
    clr d0
    movbu d0,(12,sp)             # 1: one fits
1:  cmp 0,d2
    beq 3f
    movbu (a2),d0
    cmp d3,d0
    bne 2f
    mov a2,a1
    inc a1
    mov a3,a0
    call EQ,[d2],8
    cmp 0,d0
    beq 2f
    mov 1,d0
    movbu d0,(12,sp)
2:  movbu (a2),d0
    inc d0
    add d0,a2
    add -1,d2
    bra 1b
3:  movbu (12,sp),d0
    cmp 0,d0
    beq M_FAIL
    bra M_NEXT
M_WORD:                          # [A-Za-z0-9_.-]{1,32}
    inc a2
    cmp 32,d3
    bhi M_FAIL
    mov WORDCH,a1
    bra M_SET
M_DIR:                           # / or .. or [A-Z0-9_]{1,8}
    inc a2
    movbu (a3),d0
    cmp 1,d3
    bne 1f
    cmp 47,d0
    beq M_NEXT
1:  cmp 2,d3
    bne 2f
    cmp 46,d0
    bne 2f
    movbu (1,a3),d0
    cmp 46,d0
    beq M_NEXT
2:  cmp 8,d3
    bhi M_FAIL
    mov DIRCH,a1
M_SET:                           # every character of the token in the set a1
    mov a3,a0
    mov d3,d1
1:  movbu (a0),d0
    call INSET,[d2,a2],12
    cmp 0,d0
    beq M_FAIL
    inc a0
    add -1,d1
    bne 1b
M_NEXT:                          # the token fits: step over it and one space
    add d3,a3
    movbu (a3),d0
    cmp 32,d0
    bne M_TOK
    inc a3
    bra M_TOK
M_END:
    movbu (a3),d0
    cmp 0,d0
    bne M_FAIL
    clr d0
    ret [d2,d3,a2,a3],32
M_FAIL:
    mov (8,sp),a2
    bra M_PAT
M_NONE:
    mov 2,d0
    ret [d2,d3,a2,a3],32
M_SETV:                          # the last two tokens: a setting id (exactly as listed) and a value of 1 to 5 digits
    mov a3,a0                    # the id: digits, no leading 0, then one space
    clr d2
    clr d3
1:  movbu (a0),d0
    add -48,d0
    cmp 9,d0
    bhi 2f
    mov d2,d1
    asl 2,d1
    add d2,d1
    add d1,d1
    add d0,d1
    mov d1,d2
    inc a0
    inc d3
    bra 1b
2:  cmp 0,d3
    beq M_FAIL
    cmp 5,d3
    bhi M_FAIL
    movbu (a3),d0
    cmp 48,d0
    beq M_FAIL
    movbu (a0),d0
    cmp 32,d0
    bne M_FAIL
    inc a0                       # the value: no leading zero (camshell: 0|[1-9]...)
    movbu (a0),d0
    cmp 48,d0
    bne 21f
    movbu (1,a0),d0
    cmp 0,d0
    bne M_FAIL
21: clr d1
    mov d1,(12,sp)
    clr d3
3:  movbu (a0),d0
    add -48,d0
    cmp 9,d0
    bhi 4f
    mov (12,sp),d1
    mov d1,a1
    asl 2,d1
    add a1,d1
    add d1,d1
    add d0,d1
    mov d1,(12,sp)
    inc a0
    inc d3
    bra 3b
4:  cmp 0,d3
    beq M_FAIL
    cmp 5,d3
    bhi M_FAIL
    movbu (a0),d0
    cmp 0,d0
    bne M_FAIL
    movbu (1,a2),d3              # the settings: {u16 id, u8 n, n x u16 value}
    add 2,a2
5:  cmp 0,d3
    beq M_FAIL
    movbu (a2),d0
    movbu (1,a2),d1
    asl 8,d1
    add d1,d0
    movbu (2,a2),d1              # n
    add 3,a2
    cmp d2,d0
    beq 6f
    add d1,a2
    add d1,a2
    add -1,d3
    bra 5b
6:  cmp 0,d1                     # the id fits: the value must be in its list
    beq 8f
    movbu (a2),d0
    movbu (1,a2),d2
    asl 8,d2
    add d2,d0
    mov (12,sp),d2
    cmp d2,d0
    beq 7f
    add 2,a2
    add -1,d1
    bra 6b
7:  clr d0
    ret [d2,d3,a2,a3],32
8:  mov 3,d0
    ret [d2,d3,a2,a3],32

# EQ: a0, a1, d3 = length -> d0 = 1 if the d3 bytes are equal (d2 kept; a0, a1, d1 changed)
EQ:
    mov d3,d1
1:  cmp 0,d1
    beq 8f
    movbu (a0),d0
    movbu (a1),d2
    cmp d2,d0
    bne 9f
    inc a0
    inc a1
    add -1,d1
    bra 1b
8:  mov 1,d0
    ret [d2],8
9:  clr d0
    ret [d2],8

# DIGITS: a0 = text, d0 = length -> d0 = 1 if all are 0..9
DIGITS:
    mov d0,d1
1:  cmp 0,d1
    beq 8f
    movbu (a0),d0
    add -48,d0
    cmp 9,d0
    bhi 9f
    inc a0
    add -1,d1
    bra 1b
8:  mov 1,d0
    ret [],4
9:  clr d0
    ret [],4

# INSET: d0 = a character, a1 = a NUL-ended set -> d0 = 1 if it is in the set (a1 kept)
INSET:                           # (a0, a1, d1 kept)
    mov a1,a2
1:  movbu (a2),d2
    cmp 0,d2
    beq 9f
    cmp d2,d0
    beq 8f
    inc a2
    bra 1b
8:  mov 1,d0
    ret [d2,a2],12
9:  clr d0
    ret [d2,a2],12
