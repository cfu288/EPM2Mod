# A development with Custom1 or Custom2 of RAW Data Edit (gen/raw-edit-colors/mkspec.py fills the named fields). RUN changes words of
# tables in RAM just before it and puts them back right after it, so no other development, live view or photo has an edit.
# The steps come from gen/raw-edit-saturation/saturation.s (GAIN, PAIR) and gen/raw-edit-probe/probe.s (all others).

.section .run,"ax"
    call RUN,[d2,d3,a2,a3],64    # was `call SEND,[d2,d3],12` in play_rec_raw_edit, which waits until the development ends

.text 2                          # the places of p13 to p33
# d0, d1, a0 = the arguments of SEND; a0+4 = the number of the RAW. SEND waits without a time limit, also after an error.
RUN:
    mov d0,(8,sp)
    mov d1,(12,sp)
    mov a0,(16,sp)
    clr d0
    mov d0,(20,sp)               # the pair of gains that GAIN changed
    mov d0,(36,sp)               # what is changed: 1 the color table, 2 grain, 4 halation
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
    call GAIN,[d2,d3,a3],16
    mov a0,(20,sp)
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
    mov 36,d1
    mul d0,d1
    movhu d1,(WEIGHTS+2)
    cmp 0,d0
    beq 5f
    or 4,d3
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
    movbu d1,(1,a0)              # Soft Focus's place runs the halation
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

# Star Light's place: all passes of the grain. a0 = the request, a1 = the module's state, as in every pass
GRAIN:
    add -4,sp
    mov POINT,d0
    call PASSES,[d2,d3,a2,a3],28
    ret [],4

# Soft Focus's third pass: change the small picture (4 bytes for a pixel: Y, Cb, Cr, 0) to a red glow around its bright areas, and go
# on with Olympus's pass, which blurs and enlarges it. The start is 3/4 of the brightest pixel, 150 at least, so it follows the white
# of a film simulation and a dark picture does not glow.
GLOW:
    movm [d2,d3,a2,a3],(sp)
    add -28,sp
    mov a0,(8,sp)
    mov a1,(12,sp)
    mov (24,a1),a2
    mov (32,a1),a0
    movhu (a0),d2
    movhu (2,a0),d3
    mov d2,(16,sp)               # width
    mov d3,(24,sp)               # height
    mov d2,d0
    mul d3,d0
    mov d0,(20,sp)               # pixels
    mov d0,d3
    mov a2,a0
    clr d1
1:  movbu (a0),d0
    inc4 a0
    cmp d0,d1
    bge 2f
    mov d0,d1
2:  add -1,d3
    bne 1b
    mov d1,d2
    add d1,d1
    add d2,d1
    lsr 2,d1
    cmp 150,d1
    bge 1f
    mov 150,d1
1:  mov d1,a3                    # the start
    asl 8,d2
    or d2,d1
    mov d1,(4,sp)
    mov a2,a0                    # each pixel = the source s in the upper half, and 256 s in the lower one
    mov (20,sp),d3
    clr d2
1:  movbu (a0),d0
    mov a3,d1
    sub d1,d0
    bgt 2f
    clr d0
    bra 3f
2:  inc d2
    add d0,d0
    cmp 160,d0
    ble 3f
    mov 160,d0
3:  mov d0,d1
    asl 16,d1
    asl 8,d0
    or d1,d0
    mov d0,(a0)
    inc4 a0
    add -1,d3
    bne 1b
    mov (4,sp),d1
    mov d2,a0
    mov %(glow)d,d0
    call LOG,[],0
    mov (16,sp),d0
    asl2 d0
    mov d0,a3                    # bytes of a line
    mov a2,a0
    mov (24,sp),d3
1:  mov a0,(4,sp)
    mov (16,sp),d2
    mov 4,a1
    call SMOOTH,[d2,d3],12       # along each line
    mov (4,sp),a0
    add a3,a0
    add -1,d3
    bne 1b
    mov a2,a0
    mov (16,sp),d3
1:  mov a0,(4,sp)
    mov (24,sp),d2
    mov a3,a1
    call SMOOTH,[d2,d3],12       # along each column
    mov (4,sp),a0
    inc4 a0
    add -1,d3
    bne 1b
    mov (20,sp),d3
1:  movhu (a2),d0                # g = 3 times (the smooth source less the source), 0 to 160, so a bright area stays white
    lsr 8,d0
    movhu (2,a2),d1
    sub d1,d0
    bgt 2f
    clr d0
2:  mov d0,d1
    add d0,d0
    add d1,d0
    cmp 160,d0
    ble 3f
    mov 160,d0
3:  mov d0,d1                    # Y = g, Cb = 128 - 7/16 g, Cr = 128 + 3/4 g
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
    mov (8,sp),a0
    mov (12,sp),a1
    add 28,sp
    movm (sp),[d2,d3,a2,a3]
    jmp ENLARGE

# Smooth d2 numbers of 16 bits from a0, a1 bytes apart, there and back: each number goes halfway from the last one to its own
SMOOTH:
    clr d0
    mov d2,d3
1:  movhu (a0),d1
    sub d0,d1
    asr 1,d1
    add d1,d0
    movhu d0,(a0)
    add a1,a0
    add -1,d3
    bne 1b
    clr d0
2:  sub a1,a0
    movhu (a0),d1
    sub d0,d1
    asr 1,d1
    add d1,d0
    movhu d0,(a0)
    add -1,d2
    bne 2b
    ret [d2,d3],12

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
%(data)s
