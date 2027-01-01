# A development with Custom1 or Custom2 of RAW Data Edit (gen/raw-edit-colors/mkspec.py fills the named fields). RUN changes words of
# tables in RAM just before it and puts them back right after it, so no other development, live view or photo has an edit.
# The steps come from gen/raw-edit-saturation/saturation.s (GAIN, PAIR) and gen/raw-edit-probe/probe.s (all others).

.section .run,"ax"
    call RUN,[d2,d3,a2,a3],64    # was `call SEND,[d2,d3],12` in play_rec_raw_edit, which waits until the development ends

.text 6                          # the places of p13 to p33
# d0, d1, a0 = the arguments of SEND; a0+4 = the number of the RAW. SEND waits without a time limit, also after an error.
RUN:
    mov d0,(8,sp)
    mov d1,(12,sp)
    mov a0,(16,sp)
    clr d0
    mov d0,(20,sp)               # the pair of gains that GAIN changed
    mov d0,(36,sp)               # what is changed: 1 the color table, 2 grain, 4 mist
    mov 527,d0                   # the row that develops: 0 [Current], 1 Custom1, 2 Custom2
    call GET,[],4
    extbu d0
    mov d0,d2
    add -1,d0
    cmp 1,d0
    bhi 7f
    mov (16,sp),a0
    mov (4,a0),d0
    call TAKEOF,[d2],8
    mov a0,a3
    call CROP,[d2,d3,a2],16
    call GAIN,[d2,d3,a3],16
    mov a0,(20,sp)
    mov a3,(TAKE_AT)
    mov 20,d0                    # the order of the date in the camera's menu
    call GET,[],4
    movbu d0,(VALUES+27)
    mov d2,d0
    add DATE-1,d0
    call GET,[],4
    movbu d0,(VALUES+26)
    mov d2,d0
    call LOAD,[d2,d3,a2],16
    mov VALUES,a0
    clr d3
    mov 24,d1
1:  movbu (a0),d0
    inc a0
    cmp 0,d0
    beq 2f
    mov 1,d3
2:  add -1,d1
    bne 1b
    cmp 0,d3
    beq 3f
    mov a3,a0
    call ART_CODE,[],4
    movbu (MODE,a3),d1
    call NO_STAGE,[],0
    cmp 0,d0
    beq 3f
    clr d3
    mov d2,a0
    mov %(off)d,d0
    call LOG,[],0
3:  movbu (VALUES+24),d0
    mov 12,d1
    mul d0,d1
    movhu d1,(WEIGHTS)
    cmp 0,d0
    beq 4f
    or 2,d3
4:  movbu (VALUES+25),d0
    clr d1
    cmp 0,d0
    beq 1f
    call MIST_ROW,[],0
    or 4,d3
1:  movhu d1,(WEIGHTS+2)
    movbu (VALUES+26),d0
    cmp 0,d0
    beq 5f
    or 8+2,d3                    # the date is drawn in the place of the grain
5:  cmp 0,d3
    beq 7f
    mov d3,(36,sp)
    movbu (MODE,a3),d1
    asl 8,d1
    or d2,d1
    asl 8,d1
    or d3,d1
    mov (WEIGHTS),d0
    mov d0,a0
    mov %(start)d,d0
    call LOG,[],0
    mov d3,d0
    and 1,d0
    beq 6f
    call EDITED,[d2,d3,a2,a3],44
    mov SAVED,a0
    mov TABLE,d0
    mov 33,d1
1:  mov d0,(a0)
    inc4 a0
    add -1,d1
    bne 1b
    call EXCHANGE,[d2,a2],12
6:  mov STAR_PASSES,a0           # Star Light's passes with NOISE_ADD and NOISE_TAKE in place of Olympus's two
    mov POINT,a1
    mov 124,d1
    call WORDS,[],0
    mov NOISE_ADD,d0
    mov d0,(POINT+68)
    mov NOISE_TAKE,d0
    mov d0,(POINT+80)
    mov EFFECTS,a0               # the six bytes of the photo's art effects
    add a3,a0
    mov sp,a1
    add 24,a1
    call SIX,[],0
    mov (36,sp),d3
    mov 4,d2                     # the new words
    call PASS,[d2,d3,a2],16
    mov EFFECTS,a0
    add a3,a0
    mov 1,d1
    mov d3,d0
    and 6,d0
    beq 1f
    movbu d1,(a0)
1:  mov d3,d0
    and 2,d0
    beq 1f
    movbu d1,(5,a0)              # Star Light's place runs the grain
1:  mov d3,d0
    and 4,d0
    beq 1f
    movbu d1,(1,a0)              # Soft Focus's place runs the mist
1:  call STALE,[],0
7:  mov (8,sp),d0
    mov (12,sp),d1
    mov (16,sp),a0
    call SEND,[d2,d3],12
    mov d0,(8,sp)
    mov (20,sp),d0
    cmp 0,d0
    beq 1f
    mov d0,a3
    movhu (a3),d3
    movhu (PAIR0),d0
    movhu (PAIR0+2),d1
    call PAIR,[],0
    movhu (a3),d0
    mov d0,a0
    mov d3,d1
    mov %(sat_gain)d,d0
    call LOG,[],0
1:  mov (36,sp),d3
    cmp 0,d3
    beq 9f
    mov d3,d0
    and 1,d0
    beq 3f
    call EXCHANGE,[d2,a2],12
3:  mov 8,d2                     # Olympus's words
    call PASS,[d2,d3,a2],16
    mov (16,sp),a0
    mov (4,a0),d0
    call TAKEOF,[d2],8
    mov EFFECTS,a1
    add a0,a1
    mov sp,a0
    add 24,a0
    call SIX,[],0
    call STALE,[],0
    mov (STANDARD),a0
    mov (8,sp),d1
    mov %(end)d,d0
    call LOG,[],0
9:  mov (8,sp),d0
    ret [d2,d3,a2,a3],64

# Exchange SAVED with the words that name a color table: one for every Picture Mode in sRGB and in Adobe RGB, and one for film simulations
EXCHANGE:
    mov SAVED,a2
    mov STANDARD,a1
1:  mov (a1),d2
    mov (a2),d0
    mov d2,(a2)
    inc4 a2
    mov a1,a0
    call PUT,[],4
    cmp FILM,a1
    beq 3f
    add 52,a1
    cmp STANDARD+52*32,a1
    bne 1b
    mov FILM,a1
    bra 1b
3:  ret [d2,a2],12

# Copy six bytes from a0 to a1
SIX:
    mov 6,d1
1:  movbu (a0),d0
    movbu d0,(a1)
    inc a0
    inc a1
    add -1,d1
    bne 1b
    retf [],0

# Write d0 to a0 in the memory and in the data cache, as Load Looks does; keeps a1, d1
PUT:
    mov d0,(a0)
    add 0x40000000,a0
    mov d0,(a0)
    ret [],4

# Olympus's selector builds the stage again for the next job: its own mark for "never built"
STALE:
    mov 0xFF,d0
    movbu d0,(STAGE_KEY)
    retf [],0

# Write the pass tables of Star Light (d3 has 2) and Soft Focus (d3 has 4): d2 = 4 the new words, 8 Olympus's
PASS:
    mov SWAPS,a2
    mov 6,d1
1:  mov d3,d0
    cmp 2,d1
    bgt 2f
    lsr 1,d0
2:  and 2,d0
    beq 3f
    mov (a2),a0
    mov (d2,a2),d0
    call PUT,[],4
3:  add 12,a2
    add -1,d1
    bne 1b
    ret [d2,d3,a2],16

# a3 = the take. An ART entry, which is a film simulation or a filter of Olympus, has a fixed pair of gains for the saturation
# stage, which ignores the saturation that USE added to Olympus's 0. Scale that pair by a tenth for each step. a0 = the pair, or 0.
GAIN:
    movbu (MODE,a3),d0           # from 100 on it is an ART entry
    cmp 100,d0
    bcs 9f
    movhu (0x405C,a3),d2
    exth d2                      # sets no flags
    cmp 0,d2
    beq 9f
    mov a3,a0
    call ART_CODE,[],4
    asl2 d0
    mov STAGE_JUMP-4*69,a0
    mov (d0,a0),a0               # where the stage goes for this ART entry
    mov DEFAULT_PAIR,a3
    movbu (1,a0),d0
    cmp 0xDF,d0                  # `mov PAIR,a3`? If not, the entry has the default pair
    bne 2f
    clr d0
    mov 4,d3
1:  asl 8,d0                     # the operand is not aligned
    movbu (5,a0),d1
    or d1,d0
    add -1,a0
    add -1,d3
    bne 1b
    mov d0,a3
2:  add 10,d2
    mulqu 205,d2                 # 205 / 2048 = 0.1001
    movhu (2,a3),d1
    movhu d1,(PAIR0+2)
    mulqu d2,d1
    lsr 11,d1
    movhu (a3),d0
    movhu d0,(PAIR0)
    mulqu d2,d0
    lsr 11,d0
    call PAIR,[],0
    mov a3,a0
    ret [d2,d3,a3],16
9:  sub a0,a0
    ret [d2,d3,a3],16

# Write d0 and d1 to the pair a3, in the data cache and in the memory, and let the next development run the stage.
PAIR:
    movhu d0,(a3)
    movhu d1,(2,a3)
    mov a3,a0
    add 0x40000000,a0
    movhu d0,(a0)
    movhu d1,(2,a0)
    bra STALE

# Star Light's place: all passes of the grain, then the date, so the mist that follows sees its light. a0 = the request, a1 = the
# module's state, as in every pass. The answer is that of Olympus's Star Light: 0 = it waits for the image hardware, and the camera calls
# it again; 2 = it is finished. With another answer the camera waits for the hardware, so the date alone must answer 2 too.
GRAIN:
    add -12,sp
    mov a0,(4,sp)
    mov a1,(8,sp)
    movhu (WEIGHTS),d0
    cmp 0,d0
    beq 1f
    mov POINT,d0
    call PASSES,[d2,d3,a2,a3],28
    cmp 2,d0
    bne 9f
1:  movbu (VALUES+26),d0
    cmp 0,d0
    beq 2f
    mov (4,sp),a0
    mov (8,sp),a1
    call STAMP,[d2,d3,a2,a3],24
2:  mov 2,d0
9:  ret [],12

# Soft Focus's third pass: change the small picture (4 bytes for a pixel: Y, Cb, Cr, 0) to the light that a mist filter adds: a glow around each
# lamp, in its color, and a weak veil beside everything bright. Go on with Olympus's pass, which enlarges it. mist.py in
# experiments/2026-12-31-raw-edit-aspect-date/scripts is the same in Python, glow.py has the numbers. The work area has 8 numbers of 16 bits for a
# pixel. First: one not used, R, G and B to smooth, the strongest of them to smooth, and R, G and B. Then: the light of a lamp, its R, G and B, one not used,
# and R, G and B as light.
.equ G_REQUEST, 12
.equ G_STATE, 16
.equ G_AREA, 20
.equ G_PIXELS, 24
.equ G_WIDTH, 28
.equ G_TOP, 32                   # the brightest pixel, then the strength
GLOW:
    movm [d2,d3,a2,a3],(sp)
    add -40,sp
    mov a0,(G_REQUEST,sp)
    mov a1,(G_STATE,sp)
    mov (24,a1),a2
    mov (32,a1),a1
    movhu (a1),d2
    mov d2,(G_WIDTH,sp)
    movhu (2,a1),d3
    mul d2,d3
    mov d3,(G_PIXELS,sp)
    movhu (2,a0),d2
    mov d2,d0
    call PICTURE_KIND,[d2,d3],12
    mov d0,d1
    mov d2,(4,sp)
    mov 546,d0                   # the line of Olympus's own call
    mov d0,(8,sp)
    mov d3,d0
    asl 4,d0
    mov sp,a0
    add G_AREA,a0
    mov FILE_NAME,a1
    call TAKE_PICTURE,[d2,d3,a2,a3],32
    exthu d0
    cmp 0,d0
    beq 2f
    mov 0x00808000,d0            # no memory: no glow
1:  mov d0,(a2)
    inc4 a2
    add -1,d3
    bne 1b
    mov -1,a0
    clr d1
    mov %(glow)d,d0
    call LOG,[],0
    bra 9f
2:  mov (G_AREA,sp),a3
    clr d2
1:  call SPLIT,[d2,d3],16
    movbu d0,(3,a2)              # how bright the pixel is: its strongest channel
    cmp d0,d2
    bge 3f
    mov d0,d2
3:  movhu d0,(8,a3)
    inc4 a2
    add 16,a3
    add -1,d3
    bne 1b
    mov d2,(G_TOP,sp)
    mov (G_STATE,sp),a0
    mov (24,a0),a2
    mov 10,d3                    # first the place itself (2 to 6) and its wide surroundings (8)
1:  clr d2
2:  mov (G_AREA,sp),a0
    add d2,a0
    mov (MIST_AT),a1
    cmp 8,d2
    blt 3f
    add 2,a1
3:  call BLUR,[d2,d3,a2,a3],40
    add 2,d2
    cmp d3,d2
    bne 2b
    cmp 16,d2
    beq 5f
    mov (G_AREA,sp),a3
    mov (G_PIXELS,sp),d2
    clr d3
3:  call TINT,[d2,d3],12
    movhu (a3),d0
    cmp 0,d0
    beq 4f
    inc d3
4:  inc4 a2
    add 16,a3
    add -1,d2
    bne 3b
    mov (MIST_AT),d1             # the row of the table, for the log
    add -MIST,d1
    asl 8,d1
    mov (G_TOP,sp),d0
    or d0,d1
    mov d3,a0
    mov %(glow)d,d0
    call LOG,[],0
    mov 16,d3                    # then the eight numbers of TINT
    bra 1b
5:
    mov (G_PIXELS,sp),d2         # a2 and a3 are behind the last pixel
1:  add -4,a2
    add -16,a3
    call SHINE,[d2,d3,a2,a3],40
    add -1,d2
    bne 1b
    mov (G_AREA,sp),d0
    mov (G_REQUEST,sp),a0
    movhu (2,a0),d1
    call FREE_PICTURE,[d2,d3],12
9:  mov (G_REQUEST,sp),a0
    mov (G_STATE,sp),a1
    add 40,sp
    movm (sp),[d2,d3,a2,a3]
    jmp ENLARGE

# Scale the light R, G and B at a0 down, less where the place is bright itself, and add the veil: what the wide surroundings have more than the
# smoothed place, as light. d2 counts how many steps brighter that makes the place: each step from n on takes 2 n of the light.
VEIL:
    clr d3                       # the strongest of the smoothed R, G and B
    mov a2,a1
    mov 3,d1
1:  movbu (a1),d0
    inc a1
    cmp d0,d3
    bge 2f
    mov d0,d3
2:  add -1,d1
    bne 1b
    add %(mist_toe)d,d3
    add d3,d3
    mov d3,(4,sp)
1:  movbu (a2),d0
    mul d0,d0
    movhu (10,a3),d1
    add 2,a3
    sub d0,d1
    mov %(mist_veil)d,d0
    mul d0,d1
    asr 7,d1
    mov (4,sp),d3
    clr d2
2:  sub d3,d1
    blt 3f
    add 2,d3
    inc d2
    bra 2b
3:  asl 4,d2
    mov 255,d0
    movbu (a1),d1                # a1 is at the last byte of the pixel
    mov (a0),d3
    sub d1,d0
    mul d3,d0
    lsr 16,d0
    add d2,d0
    cmp 254*16,d0                # the most that Cb and Cr can hold
    ble 2f
    mov 254*16,d0
2:  mov d0,(a0)
    inc4 a0
    inc a2
    cmp a1,a2
    bne 1b
    ret [d2,d3,a2,a3],24

.text 2                          # the places of n13 to n25, which date.s has too
# The pixel a2 with its numbers at a3: is it a lamp, and how colored? A lamp that is white in its middle has its color only at its edge. The smoothed
# R, G and B go to the small picture.
TINT:
    movbu (3,a2),d1
    movhu (8,a3),d0              # a sky or a flower has as much around it, so it is no lamp
    add d0,d0
    cmp %(mist_start)d,d0
    bge 1f
    mov %(mist_start)d,d0
1:  sub d0,d1
    bge 2f
    clr d1
2:  mov %(mist_gain)d,d0
    mul d0,d1
    lsr 6,d1
    cmp 255,d1
    ble 3f
    mov 255,d1
3:  mov d1,d0
    asl 8,d0
    movhu d0,(a3)
    cmp 0,d1
    beq 4f
    movbu (3,a2),d2              # the largest and the smallest
    mov d2,d3
    mov a3,a0
    mov 3,d1
1:  add 2,a0
    movhu (8,a0),d0
    cmp d3,d0
    bge 2f
    mov d0,d3
2:  add -1,d1
    bne 1b
    mov d2,d0
    sub d3,d0
    mov %(mist_pure)d,d3
    mul d3,d0
    mov d1,mdr
    divu d2,d0
    add %(mist_pale)d,d0
    movbu (1,a3),d1
    mul d0,d1
    lsr 8,d1
4:  mov 255,d3
    movbu (1,a3),d0
    sub d0,d3
    mov a3,a0
    mov a2,a1
1:  add 2,a0
    movhu (a0),d0
    movbu d0,(a1)
    inc a1
    movhu (8,a0),d0
    mov d0,d2
    mul d1,d0
    movhu d0,(a0)
    mul d2,d2                    # as light, and less of a lamp: it has its glow
    mul d3,d2
    lsr 8,d2
    movhu d2,(8,a0)
    mov a0,d0
    sub a3,d0
    cmp 6,d0
    bne 1b
    ret [d2,d3],12

# The pixel a2 of the light to add, from the numbers at a3
SHINE:
    clr d0
    mov d0,(4,sp)                # R, G and B of the added light
    mov d0,(8,sp)
    mov d0,(12,sp)
    mov (MIST_AT),a1
    movhu (a3),d3
    movbu (5,a1),d2
    asl 4,d2
    mul d3,d2
    movbu (6,a1),d0
    asl 8,d0
    add d0,d3
    clr d0
    mov d0,mdr
    divu d3,d2
    mov sp,a0
    add 4,a0
    call LAYER,[d2,d3,a2,a3],20
    call VEIL,[d2,d3,a2,a3],24
    mov FROM_RGB,a1
    mov 1024,d3
    mov 3,d2
1:  mov sp,a0
    add 4,a0
    mov d2,(16,sp)
    mov 3,d2
2:  movbu (a1),d1
    inc a1
    extb d1
    mov (a0),d0
    inc4 a0
    mul d0,d1
    add d1,d3
    add -1,d2
    bne 2b
    lsr 11,d3
    mov (16,sp),d2
    movbu d3,(a2)
    inc a2
    mov 128*2048+1024,d3
    add -1,d2
    bne 1b
    movbu d2,(a2)
    ret [d2,d3,a2,a3],40

.text 1                          # the places of m01 to m08: BARS of the strip, then code and constants
.org %(constants)d
# Add light of the strength d2 to R, G and B at a0, in the color of the numbers at a3, whose largest one counts as 1: color to the power 4. Keeps a0, a1.
LAYER:
    clr d3
    mov a3,a2
    mov 3,d1
1:  add 2,a2
    movhu (a2),d0
    cmp d0,d3
    bge 2f
    mov d0,d3
2:  add -1,d1
    bne 1b
    cmp 0,d3
    beq 9f
    mov 3,a2
1:  add 2,a3
    movhu (a3),d0
    asl 8,d0
    clr d1
    mov d1,mdr
    divu d3,d0
    mul d0,d0
    lsr 8,d0
    mul d0,d0
    lsr 8,d0
    mul d2,d0
    mov (a0),d1
    add d1,d0
    mov d0,(a0)
    inc4 a0
    add -1,a2
    cmp 0,a2
    bne 1b
    add -12,a0
9:  ret [d2,d3,a2,a3],20

.text 0                          # the places of T11 to T15
# The numbers R, G and B of the pixel a2, from 0 to 255, to a3; d0 = the largest
SPLIT:
    mov TO_RGB,a0
    mov a3,a1
    clr d2
1:  movbu (a0),d1
    extb d1
    movbu (1,a2),d0
    add -128,d0
    mul d1,d0
    movbu (1,a0),d3
    extb d3
    movbu (2,a2),d1
    add -128,d1
    mul d3,d1
    add d1,d0
    asr 5,d0
    movbu (a2),d1
    add d1,d0
    bge 2f
    clr d0
2:  cmp 255,d0
    ble 2f
    mov 255,d0
2:  add 2,a1
    movhu d0,(a1)
    cmp d0,d2
    bge 2f
    mov d0,d2
2:  movhu d0,(8,a1)
    add 2,a0
    cmp TO_RGB+6,a0
    bne 1b
    mov d2,d0
    ret [d2,d3],16

# Find the row of the table MIST for the focal length of the take a3, a fraction of two numbers as in the RAW. d1 = the weight of the step in
# VALUES+25: 1 Low, 2 High. A value of an older build, up to 7, is High.
MIST_ROW:
    mov MIST,a0
    mov (0x954,a3),d1
    cmp 0,d1
    beq 9f
    clr d0
    mov d0,mdr
    mov (0x950,a3),d0
    divu d1,d0
    cmp %(mist_long)d,d0
    bcs 9f
    add %(mist_row)d,a0
    cmp %(mist_longer)d,d0
    bcs 9f
    add %(mist_row)d,a0
9:  mov a0,(MIST_AT)
    movbu (VALUES+25),d0
    cmp 1,d0
    beq 1f
    inc a0
1:  movbu (7,a0),d1
    ret [],0                     # not retf: the division changed the register that has its way back

.text 3                          # the place of n27
# Smooth the numbers from a0 on, 16 bytes apart, along the lines and the columns, there and back, once for each number at a1 up to a 0
BLUR:
    mov a0,(4,sp)
1:  mov a1,(20,sp)
    movbu (a1),d3                # how much of the next number, in 1/32
    cmp 0,d3
    beq 7f
    mov 16,a1
    mov (40+G_WIDTH,sp),d0
    asl2 d0
    asl2 d0
    mov d0,(8,sp)                # bytes from the first number of a line or column to behind its last one
    mov d0,(12,sp)               # and to the next one
    mov (40+G_PIXELS,sp),d0
    asl2 d0
    asl2 d0
2:  mov (4,sp),a3
    add a3,d0
    mov d0,(16,sp)
3:  mov a3,a0
    mov (8,sp),a2
    add a3,a2
    mov 2,d2
4:  movhu (a0),d0                # the last number, with 8 more bits: with 16 bits alone a white glow gets a tint. It goes on past the border
    asl 8,d0
5:  movhu (a0),d1
    asl 8,d1
    sub d0,d1
    mul d3,d1
    asr 5,d1
    add d1,d0
    mov d0,d1
    add 128,d1
    asr 8,d1
    movhu d1,(a0)
    add a1,a0
    cmp a2,a0
    bne 5b
    mov a1,d1
    not d1
    inc d1
    mov d1,a1
    add a1,a0
    mov a3,a2
    add a1,a2
    add -1,d2
    bne 4b
    mov (12,sp),d0
    add d0,a3
    mov (16,sp),a0
    cmp a0,a3
    bne 3b
    cmp 16,a1
    bne 6f
    mov (8,sp),a1
    mov (40+G_PIXELS,sp),d0
    asl2 d0
    asl2 d0
    mov d0,(8,sp)
    mov 16,d0
    mov d0,(12,sp)
    mov a1,d0
    bra 2b
6:  mov (20,sp),a1
    inc a1
    bra 1b
7:  ret [d2,d3,a2,a3],40
%(orders)s

.text 6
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
# the picture does not get brighter or paler (camera, 2026-12-30).
NOISE_TAKE:
    movm [d2,d3,a2,a3],(sp)
    add -48,sp
    mov a0,a2
    mov a1,a3
    mov (28,a3),d3
    add 64,d3
    movhu (WEIGHTS),d2
    not d2
    inc d2
    mov 0x400000,d0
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
    call LOG,[],0
    mov 0x10000000,d0
    call ADDER,[d2,a2],12
    mov a0,(20,sp)
    mov 0x10000000,d0
    mov d0,(12,a0)
    clr d0
    movbu d0,(37,a0)
    mov (24,sp),d1
    mov 256,d0
    movhu d0,(32,a0)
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
%(text_data)s
