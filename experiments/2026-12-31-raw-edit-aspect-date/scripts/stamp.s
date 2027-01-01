# The date in the corner of the picture, before Soft Focus's place makes the small picture for the halation. It stands in the place of the first
# pass of Soft Focus: a0 = the request, a1 = the module's state. stamp.py fills the named fields.
.section .text,"ax"
STAMP:
    movm [d2,d3,a2,a3],(sp)
    add -32,sp
    mov a0,(8,sp)
    mov a1,(12,sp)
    mov (TAKE),a3
    movbu (0x4086,a3),d2         # the aspect ratio
    mov d2,d0
    clr d1
    call HEIGHT_OF,[],0
    exthu d0
    lsr 1,d0
    add %(top)d,d0               # the first line: from the lower edge of the crop
    mov %(line)d,d1
    mulu d1,d0
    mov d0,d3
    mov d2,d0
    clr d1
    call WIDTH_OF,[],0
    exthu d0                     # half the width, 2 bytes for each pixel
    add %(left)d,d0
    add d3,d0
    mov (12,sp),a1
    mov (36,a1),d1               # the picture
    add d1,d0
    mov d0,(16,sp)
    mov DIGITS,a2
    mov 6,d3
1:  movbu (a2),d0
    mov (TAKE),a3
    add 0x905,a3                 # "2026:12:31 ..." from the RAW
    movbu (d0,a3),d1
    add -48,d1
    cmp 9,d1
    bhi 6f
    mov SEGMENTS,a3
    movbu (d1,a3),d2
    movbu (1,a2),d0
    asl 3,d0
    mov (16,sp),d1
    add d1,d0
    mov d0,(20,sp)
    mov BARS,a3
2:  mov d2,d0
    and 1,d0
    beq 5f
    mov (a3),d0
    mov (20,sp),d1
    add d1,d0
    mov d0,a0
    mov COLOR,a1
    movhu (6,a3),d1
3:  movhu (4,a3),d0
4:  mov a1,(a0)
    inc4 a0
    add -1,d0
    bne 4b
    movhu (4,a3),d0
    asl2 d0
    not d0
    add %(line)d+1,d0
    add d0,a0
    add -1,d1
    bne 3b
5:  add 8,a3
    lsr 1,d2
    cmp 0,d2
    bne 2b
6:  add 2,a2
    add -1,d3
    bne 1b
    mov (8,sp),a0
    mov (12,sp),a1
    add 32,sp
    movm (sp),[d2,d3,a2,a3]
    jmp PASS1
.balign 4
%(data)s
END:
# for the check only
    .balign 4
SPY:
    mov a0,(NOTE)
    mov a1,(NOTE+4)
    mov (36,a1),d0
    mov d0,(NOTE+8)
    mov (76,a0),d0
    mov d0,(NOTE+12)
    mov (80,a0),d0
    mov d0,(NOTE+16)
    mov (a0),d0
    mov d0,(NOTE+20)
    jmp STAMP
.balign 4
TAKE: .long 0
NOTE: .long 0,0,0,0,0,0
