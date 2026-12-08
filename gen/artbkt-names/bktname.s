# ART BKT while shooting: each JPEG records the name of the film simulation it is developed with
# (experiments/2026-12-07-artbkt-capture-names/NOTES.md). mkspec.py fills the named fields and assembles this.
# Every jump or call target is a linker symbol (--defsym): a numeric target would be assembled unrelocated.
# Frame rule: `call X,[regs],N` writes the return address at the caller's (0,sp), so (0,sp) is kept free.
    .text
    .global _start
_start:
BKNAME:                          # from 0x7E710A13 in the bracket frame copy 0x7E71099C (frame [d2,a2],8, which its
    movbu (17,a1),d0             # retf restores): a0 = the take, a1 = the frame's 18-byte entry, d1 = its index.
    movbu d0,(17144,a0)          # The two replaced instructions: the frame's last field
    movm [d3,a3],(sp)
    add -4,sp                    # (0,sp): the return slot of our calls
    mov a0,a2                    # the take
    mov d1,d2                    # d2 = index | value << 8 | entry << 16 | named << 24 (the log's frame record)
    movbu (16479,a2),d1          # the Picture Mode value the frame is developed with (the copy wrote it)
    mov d1,d0
    asl 8,d1
    or d1,d2
    add -100,d0                  # FILMNAME's lookup, on that value: its ART entry, 0xff: none
    mov 0xff,d1
    cmp 19,d0
    bcc 3f
    mov SLOTS,a0
    movbu (d0,a0),d1
3:  mov d1,d0
    asl 16,d1
    or d1,d2
    cmp 12,d0
    bcc 8f                       # no film entry
    movbu (%(storeok)#x),d1      # the loaded look pack is valid
    cmp 0,d1
    beq 8f
    mov %(store)#x,a0            # its record of that entry
    movbu (5,a0),d1
    add 32,a0
1:  cmp 0,d1
    beq 8f
    movbu (a0),d3
    cmp d0,d3
    beq 2f
    add 1708,a0
    add -1,d1
    bra 1b
2:  movbu (4,a0),d3
    cmp 0,d3
    beq 8f                       # a film without a name: Olympus's text, as FILMNAME
    mov a0,d3
    add 4,d3                     # the name, then 31 spaces and a NUL under it
    mov EMPTY,a3
    bra 7f
8:  clr d3                       # Olympus's text, as the boot writes it
    mov OLYTEXT,a3
7:  mov a2,a0
    add 0x5a8,a0                 # the take's ImageDescription, 32 B
    mov a3,a1
    mov 32,d0
    mov 1,d1
    call FILL,[d2,d3,a2,a3],20
    cmp 0,d3
    beq 9f
    mov a2,a0
    add 0x5a8,a0
    mov d3,a1
    mov 16,d0
    clr d1
    call FILL,[d2,d3,a2,a3],20
    or 0x1000000,d2
9:  mov d2,d1                    # bkt_name: the frame, and the first 4 bytes written
    mov (0x5a8,a2),a0
    mov %(ev_frame)d,d0
    call LP,[],0
    mov (0x5ac,a2),d1            # bkt_name_text: bytes 4 to 11
    mov (0x5b0,a2),a0
    mov %(ev_text)d,d0
    call LP,[],0
    add 4,sp
    movm (sp),[d3,a3]
    ret [d2,a2],8                # the host's return (not retf: our calls changed mdr)
SLOTS: .byte %(slots)s
