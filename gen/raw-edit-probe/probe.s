# The probe of the per-color edits, the grain and the halation in RAW Data Edit (gen/raw-edit-probe/mkspec.py fills the named
# fields). Setting 293 chooses the variant; 0 and unknown values change nothing. All of this is in segment 2. It changes 13
# words of tables in RAM just before a RAW development with Custom1 or Custom2 and puts them back right after it.

.section .run,"ax"
    call RUN,[d2,d3,a2,a3],64    # was `call SEND,[d2,d3],12` in play_rec_raw_edit, which waits for the development

.section .check,"ax"
    call CHECK,[d2],8            # was `call GETINFO,[],4`: d0 = 524 or 525, the slot's white balance in kelvin

.section .text,"ax"
# The change check of the preview only compares the kelvin value, a multiple of 50. With the variant added, a new variant
# makes a new preview.
CHECK:
    call GETINFO,[],4
    mov d0,d2
    mov VARIANT,d0
    call GETINFO,[],4
    extbu d0
    add d2,d0
    ret [d2],8

# d0, d1, a0 = the arguments of SEND; a0+4 = the number of the RAW
RUN:
    mov d0,(8,sp)
    mov d1,(12,sp)
    mov a0,(16,sp)
    mov VARIANT,d0
    call GETINFO,[],4
    extbu d0
    mov d0,d2
    cmp 0,d2
    beq 9f
    cmp %(last)d,d2
    bhi 9f                       # 60 is the default of setting 293
    mov ROW,d0                   # the row that develops: 1 Custom1, 2 Custom2
    call GETINFO,[],4
    extbu d0
    mov d0,d3
    cmp 0,d3
    beq 9f
    cmp 2,d3
    bhi 9f
    mov (16,sp),a0
    mov (4,a0),d0
    call TAKEOF,[d2],8
    mov a0,a3
    mov 12,d0
    mul d2,d0
    mov LIST-12,a2
    add d0,a2                    # the variant's values
    mov (a2),d0
    mov d0,(EDIT)
    mov (4,a2),d0
    mov d0,(WEIGHTS)
    mov (8,a2),d1
    mov d1,(PICTURE)             # the weight of the picture, and the threshold in the upper half
    movbu (MODE,a3),d1           # variant, row, Picture Mode
    asl 8,d1
    or d3,d1
    asl 8,d1
    or d2,d1
    mov d0,a0
    mov %(start)d,d0
    call log_put,[],0
    mov STANDARD,a2              # the descriptor of the 12-region stage: of a normal Picture Mode or a film simulation
    movbu (MODE,a3),d0
    cmp 100,d0
    blt 1f
    mov FILM,a2
1:  mov (a2),d0
    mov d0,(20,sp)               # Olympus's or the film simulation's table
    mov d0,a0
    call EDITED,[d2,d3,a2,a3],40
    mov TABLE,d0
    mov a2,a0
    call PUT,[],4
    mov SWAPS,a1
    mov 6,d2
2:  mov (a1),a0                  # the pass tables of two art effects
    mov (4,a1),d0
    call PUT,[],4
    add 12,a1
    add -1,d2
    bne 2b
    mov EFFECTS,a0
    add a3,a0
    mov sp,a1
    add 24,a1
    mov 6,d1
3:  movbu (a0),d0                # the six bytes of the photo's art effects
    movbu d0,(a1)
    clr d0
    movbu d0,(a0)
    inc a0
    inc a1
    add -1,d1
    bne 3b
    mov EFFECTS,a0
    add a3,a0
    movbu (EDIT+3),d1
    mov d1,d0
    lsr 2,d0
    and 1,d0
    movbu d0,(5,a0)              # Star Light's place runs the grain
    mov d1,d0
    lsr 3,d0
    and 1,d0
    movbu d0,(1,a0)              # Soft Focus's place runs the halation
    and 12,d1
    beq 4f
    mov 1,d0
    movbu d0,(a0)
4:  call STALE,[],4
    mov (8,sp),d0
    mov (12,sp),d1
    mov (16,sp),a0
    call SEND,[d2,d3],12
    mov d0,d2
    mov (20,sp),d0
    mov a2,a0
    call PUT,[],4
    mov SWAPS,a1
    mov 6,d3
5:  mov (a1),a0
    mov (8,a1),d0
    call PUT,[],4
    add 12,a1
    add -1,d3
    bne 5b
    mov EFFECTS,a0
    add a3,a0
    mov sp,a1
    add 24,a1
    mov 6,d1
6:  movbu (a1),d0
    movbu d0,(a0)
    inc a0
    inc a1
    add -1,d1
    bne 6b
    call STALE,[],4
    mov (a2),a0                  # the table that the next job gets
    mov d2,d1
    mov %(end)d,d0
    call log_put,[],0
    mov d2,d0
    ret [d2,d3,a2,a3],64
9:  mov (8,sp),d0
    mov (12,sp),d1
    mov (16,sp),a0
    call SEND,[d2,d3],12
    ret [d2,d3,a2,a3],64

# Write d0 to a0 in the memory and in the data cache, as Load Looks does; keeps a1, d1
PUT:
    mov d0,(a0)
    add 0x40000000,a0
    mov d0,(a0)
    ret [],4

# Olympus's selector builds the stage again for the next job: its own mark for "never built"
STALE:
    mov KEY+0xAA,a0
    mov 0xFF,d0
    movbu d0,(a0)
    ret [],4

# a0 = a table: copy it to TABLE and add the two records of the variant's edit
EDITED:
    mov TABLE,a2
    mov 757,d1
1:  mov (a0),d0
    mov d0,(a2)
    inc4 a0
    inc4 a2
    add -1,d1
    bne 1b
    mov (TABLE+3024),d0
    mov d0,(8,sp)
    clr d3
    mov (EDIT),d0
    and 0x00FFFFFF,d0
    beq 8f                       # no edit of a color
    clr d2                       # the eight colors
    mov VALUES,a2
2:  movbu (EDIT+3),d1
    and 3,d1                     # 0 all colors, 1 every second one with the other sign, 2 only blue
    cmp 2,d1
    bne 3f
    clr d1
    cmp %(blue)d,d2
    beq 3f
    mov 2,d1
3:  cmp 1,d1
    bne 4f
    mov d2,d1
    and 1,d1
4:  mov EDIT,a1
    mov 3,a3
5:  movbu (a1),d0
    extb d0
    cmp 0,d1
    beq 7f
    cmp 1,d1
    bne 6f
    not d0
    inc d0
    bra 7f
6:  clr d0
7:  movbu d0,(a2)
    inc a1
    inc a2
    add -1,a3
    cmp 0,a3
    bne 5b
    inc d2
    cmp 8,d2
    bne 2b
# Regions 0 to 5 are one group and 6 to 11 the other. Of each group the hardware takes only the first region that a color is in,
# and it adds the two (camera, raw-edit-probe-1). So the pluses are in one group and the minuses in the other.
    movbu (EDIT+3),d0
    and 64,d0
    beq 3f
    mov (TABLE+3024),d0          # one record for both signs, and Olympus's first group stays
    and 0x3F,d0
    or 0x40,d0
    mov d0,(TABLE+3024)
    mov 6,d2
    mov 2,d3
    bra 4f
3:  mov 0x41,d0
    mov d0,(TABLE+3024)
    clr d2
    clr d3
    call RECORD,[d2,d3],36
    mov 6,d2
    mov 1,d3
4:  call RECORD,[d2,d3],36
8:  mov TABLE,a0
    clr d0
    mov 757,d1
1:  mov (a0),d2
    add d2,d0
    inc4 a0
    add -1,d1
    bne 1b
    mov d0,a0                    # the sum of the table's words, to compare with the emulator's
    mov (8,sp),d1
    exthu d1
    mov (TABLE+3024),d0
    asl 16,d0
    or d0,d1                     # the records in use before and after
    mov %(table)d,d0
    call log_put,[],0
    ret [d2,d3,a2,a3],40

# d2 = the record, d3 = 0 the pluses, 1 the minuses, 2 both with signed levels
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
    cmp 2,d3
    bne 1f
    mov 512,d0                   # the saturation of the minuses; LEVEL halves the pluses
    movhu d0,(-14,a2)
    bra 2f
1:  mov (MINUS),d0               # the hue shift and the saturation, then the lightness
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

# a0 = the first point, d0 = bytes between points, a1 = the first color's value, d2 = as d3 of RECORD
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

# d3 = a node, a3 = the first color's value; (12) of CURVE's frame = the sign. d0 = the level, 0 to 63 or -63 to 63; keeps a2, a3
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
    cmp 2,d1
    beq 3f
    not d0
    inc d0
2:  cmp 0,d0
    bge 3f
    clr d0
3:  mov 538,d1
    mul d1,d0
    add 128,d0
    asr 8,d0
    mov (8,sp),d1
    cmp 2,d1
    bne 4f
    cmp 0,d0
    ble 4f
    mov VALUES+1,a0
    cmp a0,a3
    bne 4f
    asr 1,d0
4:  ret [d2,d3],20


# Star Light's place: all passes of the grain. a0 = the request, a1 = the module's state, as in every pass
GRAIN:
    add -4,sp
    mov GRAIN_PASSES,d0
    call PASSES,[d2,d3,a2,a3],28
    ret [],4

# Soft Focus's third pass: change the small blurred picture (4 bytes for a pixel: Y, Cb, Cr, 0) to a red glow of its bright
# areas, and go on with Olympus's pass
GLOW:
    movm [d2,d3,a2,a3],(sp)
    add -16,sp
    mov a0,(8,sp)
    mov a1,(12,sp)
    movbu (EDIT+3),d0
    and 16,d0
    beq 9f
    mov (24,a1),a2
    mov (32,a1),a0
    movhu (a0),d3
    movhu (2,a0),d0
    mul d0,d3                    # pixels
    mov (38720,a2),d0       # the pixel in the middle, as the camera made it
    mov d0,a3
    movhu (PICTURE+2),d0
    mov d0,a0
    mov 0,a1
1:  movbu (a2),d0
    sub a0,d0
    bgt 2f
    clr d0
    bra 3f
2:  inc a1
    add d0,d0                    # s = twice the brightness over the threshold, 160 at most
    cmp 160,d0
    ble 3f
    mov 160,d0
3:  mov d0,d1                    # Y = s, Cb = 128 - 7/16 s, Cr = 128 + 3/4 s
    asl 3,d1
    sub d0,d1
    lsr 4,d1
    asl 8,d1
    mov d0,d2
    add d2,d2
    add d0,d2
    lsr 2,d2
    asl 16,d2
    sub d1,d2
    add d2,d0
    add 0x00808000,d0
    mov d0,(a2)
    inc4 a2
    add -1,d3
    bne 1b
    mov a1,d1
    mov a3,a0
    mov %(glow)d,d0
    call log_put,[],0
9:  mov (8,sp),a0
    mov (12,sp),a1
    add 16,sp
    movm (sp),[d2,d3,a2,a3]
    jmp ENLARGE

# The last pass of the grain: picture + weight * noise, into the picture's own memory. Olympus's pass writes to a new one,
# and one more pass with a steep curve and constant color copies it back.
NOISE_ADD:
    movm [d2,d3,a2,a3],(sp)
    add -48,sp
    mov a0,a2
    mov a1,a3
    mov (28,a3),d3
    movhu (WEIGHTS),d2
    mov 0x200000,d0
    bra ADD

# In place of that copy: the same noise again, 32 pixels to the side, with the negative weight. The two have the same mean, so
# the picture does not get brighter. Without the flag the weight is 0. U: whether the adder takes a negative weight.
NOISE_TAKE:
    movm [d2,d3,a2,a3],(sp)
    add -48,sp
    mov a0,a2
    mov a1,a3
    mov (28,a3),d3
    add 64,d3
    clr d2
    movbu (EDIT+3),d0
    and 128,d0
    beq 1f
    movhu (WEIGHTS),d2
    not d2
    inc d2
1:  mov 0x400000,d0
    bra ADD

# Soft Focus's fourth pass, with weights that add
GLOW_ADD:
    movm [d2,d3,a2,a3],(sp)
    add -48,sp
    mov a0,a2
    mov a1,a3
    mov (32,a3),d0
    cmp 0,d0
    beq 1f
    mov d0,a0
    call FREE,[],4
    clr d0
    mov d0,(32,a3)
1:  mov (20,a3),d0
    cmp 0,d0
    beq 2f
    movhu (2,a2),d1
    call FREE_PICTURE,[d2,d3],12
    clr d0
    mov d0,(20,a3)
2:  mov (24,a3),d3
    movhu (WEIGHTS+2),d2
    mov 0x80000,d0
# a2 = the request, a3 = the state, d3 = the picture to add, d2 = its weight, d0 = the pass
ADD:
    mov d0,(24,sp)
    mov 2,d0
    call ADDER_FREE,[d2,d3],12
    exthu d0
    cmp 1,d0
    beq 1f
    mov 1,d0
    bra 9f
1:  mov (24,sp),d1
    mov d2,a0
    mov %(add)d,d0
    call log_put,[],0
    mov 0x10000000,d0
    call ADDER,[d2,a2],12
    mov a0,(20,sp)
    mov 0x10000000,d0
    mov d0,(12,a0)
    clr d0
    movbu d0,(37,a0)
    mov (24,sp),d1
    mov 256,d0
    cmp 0x200000,d1
    bne 1f
    movhu (PICTURE),d0
1:  movhu d0,(32,a0)
    movhu d2,(34,a0)
    cmp 0x200000,d1
    blt 2f
    mov 16,d0                    # only in Olympus's grain pass
    movbu d0,(36,a0)
2:  mov a2,a0
    add 80,a0
    mov sp,a1
    add 28,a1
    call SIZE,[a2,a3],12
    mov (76,a2),d0
    mov d0,(4,sp)
    mov sp,a1
    add 28,a1
    mov a1,(8,sp)
    mov (36,a3),d0
    mov d3,d1
    mov (20,sp),a0
    call ADDER_SET,[d2,d3,a2,a3],20
    mov FILE_NAME,d0
    mov d0,(4,sp)
    mov (24,sp),d0
    mov 412,d1
    mov (20,sp),a0
    mov a2,a1
    call ADDER_RUN,[d2,d3,a2,a3],64
    mov (76,a2),d1
    mov d1,(36,a3)
9:  ret [d2,d3,a2,a3],64

.balign 4
%(data)s
