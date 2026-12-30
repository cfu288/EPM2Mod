# Prototype for the emulator (labcheck.py): the HSL edit of a RAW Data Edit slot, as two more records in a copy of the
# 12-region table that the development would use. Not a build for the camera.

# where 0x7E56B92A calls the stage's selector: d0 = the ISO index, a1 = the job, a2 = the key of the block now, and the
# stage block is on the stack
.section .site,"ax"
    mov (12,sp),d1
    call STAGE,[d2,d3,a2,a3],40
    .byte 0xCA, 0x0A              # bra 0x7E56B945
    nop

# the call of the loader of a slot's values in RAW Data Edit: d3 = where the slot is, a3 = the take
.section .use,"ax"
    call USE,[d2,d3,a2],32
    nop
    nop
    nop

# must be in the code that starts first (segment 1): live view runs it before the other segments are loaded
.section .early,"ax"
STAGE:
    mov d0,d2
    mov d1,d3
    mov a2,a3
    mov a1,a2
    mov (96,a2),a1
    cmp 0,a1
    beq 1f
    mov (a1),a1                  # the take of this job
    mov (TAKE),d0
    cmp d0,a1
    bne 1f
    mov (0x4208,a1),d0           # and its serial number, which every development gets anew
    mov (SERIAL),d1
    cmp d1,d0
    bne 1f
    mov 1,d0
    bra 2f
1:  mov d3,a0
    mov (884,a0),d1
    clr d0
    cmp TABLE+336,d1             # the block still has the last edit: build Olympus's again
    beq 2f
    mov d0,(8,sp)
    bra 3f
2:  mov d0,(8,sp)
    mov (a3),d0                  # without the bit "same as before", the selector builds the block
    mov d0,(12,sp)
    and 0xFFFFFF7F,d0
    mov d0,(a3)
    clr d0
    mov d3,a0
    mov d0,(884,a0)
    call select,[],4
    mov (12,sp),d1
    mov d1,(a3)
    mov (8,sp),d1
    cmp 0,d1
    beq 4f
    mov d3,a0
    mov (884,a0),d1
    cmp 0,d1                     # an art filter without this stage
    beq 4f
    mov a2,a0
    mov d3,d0
    call APPLY,[d2,d3,a2,a3],48
    mov 1,d0
    bra 4f
3:  call select,[],4
4:  ret [d2,d3,a2,a3],40
select:
    mov d2,d0
    mov d3,d1
    mov a2,a0
    mov a3,a1
    call SELECTOR,[d2,d3,a2,a3],40
    ret [],4

.section .text,"ax"
# After Olympus's loader: keep the slot's 24 values and mark the take, or mark none when all are 0.
USE:
    mov d3,a0
    movhu (a0),d0
    mov a3,a0
    mov d0,(8,sp)
    call LOADER,[d2,a2,a3],16
    clr d0
    mov d0,(TAKE)
    mov (8,sp),d0
    mov TAG1,d2                  # 1 Custom1; every other value is Custom2, as in the loader
    cmp 1,d0
    beq 1f
    mov TAG2,d2
1:  mov VALUES,a2
    clr d3
    mov d3,(12,sp)
2:  mov d2,d0
    mov d3,d1
    mov 0,a0
    call PRMGET,[d2,d3],12
    extb d0
    movbu d0,(a2)
    inc a2
    mov (12,sp),d1
    or d0,d1
    mov d1,(12,sp)
    inc d3
    cmp 24,d3
    bne 2b
    mov (12,sp),d1
    cmp 0,d1
    beq 3f
    mov (COUNTER),d0                # the serial number that this take gets next
    mov d0,(SERIAL)
    mov a3,(TAKE)
3:  ret [d2,d3,a2],32

# d0 = the stage block that Olympus's code just filled, a0 = the job: copy its table, add the two records, fill it again.
APPLY:
    mov d0,(8,sp)
    mov a0,(12,sp)
    mov d0,a0
    mov (884,a0),a1
    add -336,a1
    mov TABLE,a2
    mov 757,d1
1:  mov (a1),d0
    mov d0,(a2)
    inc4 a1
    inc4 a2
    add -1,d1
    bne 1b
    mov DESC,a0                  # a descriptor: the table, and 12 lists that give each ISO value the factor 256
    mov TABLE,d0
    mov d0,(a0)
    mov FLAT,d0
    mov 12,d1
2:  inc4 a0
    mov d0,(a0)
    add -1,d1
    bne 2b
    clr d2                       # the record
    clr d3                       # 0 the pluses, 1 the minuses
3:  mov (TABLE+3024),d0
    mov 1,d1
    asl d2,d1
    mov d0,a0
    and d1,d0
    bne 4f                       # Olympus's
    mov a0,d0
    or d1,d0
    mov d0,(TABLE+3024)
    call RECORD,[d2,d3],36
    inc d3
    cmp 2,d3
    beq 5f
4:  inc d2
    cmp 12,d2
    bne 3b
5:  mov (8,sp),d0
    mov (12,sp),a0
    mov DESC,a1
    call BUILDER,[d2,d3,a2,a3],128
    ret [d2,d3,a2,a3],48

# d2 = the record, d3 = 0 the pluses, 1 the minuses
RECORD:
    mov d3,(8,sp)
    mov 28,d0
    mul d2,d0
    mov d0,a2
    add TABLE,a2
    mov HEAD,a1
    mov 7,d1
1:  mov (a1),d0
    mov d0,(a2)
    inc4 a1
    inc4 a2
    add -1,d1
    bne 1b
    cmp 0,d3
    beq 2f
    mov (MINUS),d0               # the hue shift and the saturation, then the lightness
    mov d0,(-16,a2)
    movhu (MINUS+4),d0
    movhu d0,(-12,a2)
2:  clr d1                       # the record's curves: group (of 1344 B) and place (of 16 points)
    cmp 6,d2
    blt 3f
    add -6,d2
    mov 1344,d1
3:  asl 5,d2
    mov d1,a1
    add TABLE+336,a1
    add d2,a1
    mov a1,(12,sp)               # the arrays of 2-byte points are at +768, +960 and +1152 of this
    add d2,a1
    mov a1,(16,sp)               # those of 4 bytes at 0 and +384
    clr d2
4:  mov WIDE,a0                  # the curves over chroma and luma are the same for every edit
    mov d2,d0
    cmp 8,d0
    ble 5f
    mov 8,d0
5:  asl2 d0
    mov (d0,a0),d1
    mov d2,d0
    asl2 d0
    mov (16,sp),a1
    add d0,a1
    mov d1,(384,a1)
    mov NARROW,a0
    mov d2,d0
    cmp 2,d0
    ble 6f
    mov 2,d0
6:  add d0,d0
    movhu (d0,a0),d1
    mov d2,d0
    add d0,d0
    mov (12,sp),a1
    add d0,a1
    movhu d1,(768,a1)
    mov 0x3F00,d1
    movhu d1,(960,a1)
    inc d2
    cmp 16,d2
    bne 4b
    mov (8,sp),d2
    mov (16,sp),a0
    mov VALUES+1,a1
    mov 4,d0
    call CURVE,[d2,d3,a2,a3],40  # saturation over hue
    mov (16,sp),a0
    add 2,a0
    mov VALUES,a1
    mov 4,d0
    call CURVE,[d2,d3,a2,a3],40  # hue shift over hue
    mov (12,sp),a0
    add 1152,a0
    mov VALUES+2,a1
    mov 2,d0
    call CURVE,[d2,d3,a2,a3],40  # lightness over hue
    ret [d2,d3],36

# a0 = the first point, d0 = bytes between points, a1 = the first color's value, d2 = 1 for the minuses
CURVE:
    mov d0,(8,sp)
    mov a0,a2
    mov a1,a3
    mov d2,(12,sp)
    clr d3
    call LEVEL,[d2,d3],20
    mov d0,d2
1:  inc d3
    call LEVEL,[d2,d3],20
    mov d0,d1                    # the next level
    sub d2,d0
    and 255,d0
    asl 8,d2
    or d2,d0
    movhu d0,(a2)
    mov (8,sp),d0
    add d0,a2
    mov d1,d2
    cmp 16,d3
    bne 1b
    ret [d2,d3,a2,a3],40

# d3 = a node, a3 = the first color's value; (12) of CURVE's frame = the sign. d0 = the level, 0 to 63; keeps a2, a3
LEVEL:
    mov (32,sp),d0
    mov d0,(8,sp)
    and 15,d3
    mov NODES,a0
    movbu (d3,a0),d3             # two colors and the share of the second in sixths
    mov d3,d0
    and 7,d0
    mov 3,d1
    mul d0,d1
    movbu (d1,a3),d0
    extb d0
    mov d3,d1
    lsr 6,d1
    beq 1f
    inc d1
1:  mov d1,d2
    mov 6,d1
    sub d2,d1
    mul d1,d0
    lsr 3,d3
    and 7,d3
    mov 3,d1
    mul d3,d1
    movbu (d1,a3),d1
    extb d1
    mul d2,d1
    add d1,d0
    mov (8,sp),d1
    cmp 0,d1
    beq 2f
    not d0
    inc d0
2:  cmp 0,d0
    bge 3f
    clr d0
3:  mov 538,d1
    mul d1,d0
    add 128,d0
    asr 8,d0
    ret [d2,d3],20

.balign 4
%(data)s
