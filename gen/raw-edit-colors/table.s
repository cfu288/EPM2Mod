# The color table of an edit (gen/raw-edit-colors/mkspec.py). experiments/2026-12-30-raw-edit-colors/scripts/arcs.py is the same in
# Python and has the reasons. Of each group of six regions the camera takes only the first one that a color is in, and it adds the two
# groups. Natural's regions go into the first group, and the edit into the second one, cut into arcs of the hue circle in which
# neither hue, saturation nor lightness changes its sign.

.text 6                          # the places of p13 to p33
# a3 = the take. Fill TABLE from VALUES.
EDITED:
    mov a3,a0
    call ART_CODE,[],4
    mov d0,a0
    clr d0
    mov d0,(4,sp)
    movbu (MODE,a3),d0           # Vivid, Muted and Portrait have their own tables
    mov d0,a1
    lsr 6,d0                     # 1 for the filters, 100 to 120: they take the table for sRGB in Adobe RGB too
    movbu (SPACE,a3),d1          # 1 = Adobe RGB
    call SELECT,[d2,d3,a2,a3],20 # Olympus's choice for this Picture Mode, filter or film simulation
    cmp FILM,a0
    beq 1f                       # a film simulation without regions; for one that keeps them SELECT gives Natural's descriptor
    mov (a0),a2
    mov (3024,a2),d0
    or 8,d0                      # Muted has no region 3
    cmp 0x38F,d0                 # the seven regions of Natural; two filters have others, and an edit replaces those
    beq 2f
1:  sub a2,a2
2:  call POINTS,[d2,d3,a2,a3],24
    call ARCS,[d2,d3,a2,a3],36
    clr d1
    mov d1,(8,sp)                # the event's word: the way, the arcs, why not
    movbu d0,(9,sp)
    mov 3,d3                     # the way: 1 Natural's regions stay, 2 region 9 goes first, 3 there are none, 4 they go
    mov 6,a3                     # places for arcs
    cmp 0,a2
    beq 4f
    mov 13,d2                    # does the edit reach the hues of Natural's region 9?
3:  mov d2,d0
    call SIGNS,[d2],8
    mov 2,d3
    cmp 0,d0
    bne 4f
    inc d2
    cmp 20,d2
    bne 3b
    mov 1,d3
    mov 5,a3
4:  movbu (9,sp),d0
    mov 1,d2                     # why not: 1 too many arcs, 2 a border, 3 each arc has to come behind the one before it
    cmp a3,d0
    bgt 2f
    call MISFIT,[d2,d3,a2,a3],32
    mov d0,d2
2:  mov TABLE,a0
    mov 757,d1
    clr d0
1:  mov d0,(a0)
    inc4 a0
    add -1,d1
    bne 1b
    movbu d2,(10,sp)
    cmp 0,d2
    beq 3f
    mov 4,d3                     # region 0 has all pluses and region 6 all minuses
    movbu d3,(8,sp)
    sub a2,a2
    mov a2,a3
    clr d2
    clr d3
    call REGION,[d2,d3,a2,a3],36
    mov 6,d2
    mov 56,a2
    call REGION,[d2,d3,a2,a3],36
    mov 0x41,d1
    bra 9f
3:  movbu d3,(8,sp)
    movbu (9,sp),d0
    call PLACES,[d2,d3,a2,a3],36
    movbu (9,sp),d2              # regions of the second group
    cmp 3,d3
    beq 8f
    mov COPIES,a3                # pairs: a region, and its place
    cmp 1,d3
    bne 5f
    add 12,a3
    mov 6,d3                     # region 9 comes behind the arcs
    add d2,d3
    mov 9,d2
    call MOVED,[d2,d3,a2,a3],28
    movbu (9,sp),d2
    inc d2
5:  mov d2,(20,sp)
6:  movbu (a3),d2
    movbu (1,a3),d3
    add 2,a3
    call MOVED,[d2,d3,a2,a3],28
    cmp 5,d3
    bne 6b
    mov (20,sp),d2
    mov 0x3F,d3
    mov (3024,a2),d0
    and 8,d0
    bne 7f
    mov 0x37,d3                  # region 3 is off, in its place 3 or 4
    movbu (8,sp),d0
    cmp 1,d0
    beq 7f
    mov 0x2F,d3
    bra 7f
8:  clr d3
7:  mov 1,d1                     # the regions that are on
    asl d2,d1
    add -1,d1
    asl 6,d1
    or d3,d1
9:  mov d1,(TABLE+3024)
    mov (8,sp),a0
    mov %(table)d,d0
    call LOG,[],0
    ret [d2,d3,a2,a3],44

.text 5                          # the places of p05 to p11
# POINT = 32 points of hue, saturation and lightness, -84 to 84. Where the sign changes, the smaller one of the two points there becomes
# 0. The way goes once around and starts at 0 four points before POINT, in LEVELS: from the second one on the points are right. It ends
# two points behind POINT, in ARCLIST.
POINTS:
    mov POINT-12,a2
    mov VALUES,a3
1:  mov 14,d3
    clr d2
2:  inc d3
    call NODE,[d2,d3],12
    add d0,d0
    sub d2,d0
    asr 1,d0
    mov d0,a1                    # half the way to the next node
3:  add a1,d2                    # this point, twice for each node
    movbu (a2),d0
    extb d0                      # the one before it
    add 3,a2
    movbu d2,(a2)
    mov d2,d1
    add d0,d1
    mul d1,d0
    mul d2,d1
    mov a2,a0
    cmp 0,d1
    ble 4f                       # the sum has the other sign: this one is the smaller one
    add -3,a0
    cmp 0,d0
    bgt 5f
4:  clr d1
    movbu d1,(a0)
5:  not d3
    blt 3b
    cmp 33,d3
    bne 2b
    add -113,a2
    inc a3
    cmp VALUES+3,a3
    bne 1b
    ret [d2,d3,a2,a3],24

# d3 = one of 16 nodes, a3 = the first color's value. d0 = -42 to 42; keeps a2, a3
NODE:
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
    ret [d2,d3],12

# d0 = a point: d0 = its signs: 4, 2, 1 for a plus and 32, 16, 8 for a minus in hue, saturation, lightness
SIGNS:
    call AT,[],0
    clr d0
    mov 3,d1
1:  add d0,d0
    movbu (a0),d2
    inc a0
    extb d2
    cmp 0,d2
    beq 3f
    bgt 2f
    or 8,d0
    bra 3f
2:  or 1,d0
3:  add -1,d1
    bne 1b
    ret [d2],8

# ARCLIST = up to 6 arcs of 4 bytes: first point, points, signs. d0 = how many, 7 = more
ARCS:
    clr d3                       # start where all is 0
1:  mov d3,d0
    call SIGNS,[d2],8
    cmp 0,d0
    beq 4f
    inc d3
    cmp 32,d3
    bne 1b
    clr d3
4:  mov d3,d2                    # the point
    add 32,d3
    mov d3,(16,sp)               # the end
    mov ARCLIST,a2
1:  mov (16,sp),d0
    cmp d0,d2
    bge 9f
    mov d2,d0
    call SIGNS,[d2],8
    mov d0,d3                    # the arc's signs
    mov d2,d0
    inc d0
    call SIGNS,[d2],8
    or d3,d0
    bne 2f
    inc d2
    bra 1b
2:  cmp ARCLIST+24,a2
    beq 8f
    mov d2,a3
3:  mov (16,sp),d0
    cmp d0,d2
    bge 5f
    mov d2,d0
    sub a3,d0
    cmp 12,d0
    bge 5f
    mov d2,d0
    inc d0
    call SIGNS,[d2],8
    mov d0,(12,sp)
    mov d0,d1
    lsr 3,d0
    asl 3,d1
    or d1,d0
    and d3,d0
    bne 5f                       # a sign changes
    mov (12,sp),d0
    or d0,d3
    inc d2
    cmp 0,d0
    bne 3b
5:  mov a3,d0
    and 31,d0
    movbu d0,(a2)
    mov d2,d0
    sub a3,d0
    movbu d0,(1,a2)
    movbu d3,(2,a2)
    inc4 a2
    bra 1b
8:  mov 7,d0
    bra 1f
9:  mov a2,d0
    sub ARCLIST,d0
    lsr 2,d0
1:  ret [d2,d3,a2,a3],36

# d0 = a cut. d0 = 1 when colors turn upward there to a point with lightness, -1 when they turn downward to one, else 0
SIDE:
    mov d0,d2
    call AT,[],0
    mov 1,d3
    cmp 0,d0
    beq 9f
    bgt 1f
    mov -1,d3
1:  mov 3,a1
2:  mov d2,d0
    call AT,[],0
    movbu (2,a0),d0
    cmp 0,d0
    bne 3f
    add d3,d2
    add -1,a1
    cmp 0,a1
    bne 2b
    clr d3
3:  mov d3,d0
9:  ret [d2,d3],12

.text 6                          # the places of p13 to p33
# d0 = a point: a0 = its hue, saturation and lightness, d0 = its hue; changes d1
AT:
    and 31,d0
    mov d0,d1
    add d0,d0
    add d1,d0
    mov d0,a0
    add POINT,a0
    movbu (a0),d0
    extb d0
    retf [],0

# d0 = the arcs. d0 = 0, or why they cannot stand next to Natural's regions
MISFIT:
    mov d0,(12,sp)
    mov ARCLIST,a2
    mov 3,d2
1:  movbu (2,a2),d0
    mov d0,a3
    movbu (a2),d0
    mov -1,d1
    call END,[d2,d3],20
    cmp 0,d0
    bne 7f
    movbu (a2),d0
    movbu (1,a2),d1
    add d1,d0
    mov 1,d1
    call END,[d2,d3],20
    cmp 0,d0
    bne 7f
    movbu (a2),d0
    call SIDE,[d2,d3],12
    cmp 0,d0
    blt 2f
    clr d2
2:  inc4 a2
    mov (12,sp),d0
    add -1,d0
    mov d0,(12,sp)
    bne 1b
    mov d2,d0
    ret [d2,d3,a2,a3],32
7:  mov 2,d2
    mov d2,d0
    ret [d2,d3,a2,a3],32

# d0 = the end of an arc, d1 = 1 or -1 away from it, a3 = its signs. d0 = 1 when a border of more than 6 codes shows there
END:
    mov d0,d2
    mov d1,d3
    call AT,[],0
    mul d3,d0
    cmp 0,d0
    blt 8f
    beq 4f
    mov d0,(8,sp)
    mov 2,a1                     # colors turn to a lightness of the other sign, one or two points away
1:  add d3,d2
    mov d2,d0
    call AT,[],0
    movbu (2,a0),d1
    extb d1
    mov a3,d0
    cmp 0,d1
    blt 2f
    and 8,d0
    bra 3f
2:  not d1
    inc d1
    and 1,d0
3:  beq 3f
    mov (8,sp),d0
    mul d1,d0
    cmp 800,d0
    bgt 9f
3:  add -1,a1
    cmp 0,a1
    bne 1b
    bra 8f
4:  mov d2,d0                    # the hue shift ends here faster than colors can turn
    sub d3,d0
    call AT,[],0
    mul d3,d0
    cmp 47,d0
    ble 8f
    mov d0,(8,sp)
    mov d2,d0
    call AT,[],0
    movbu (2,a0),d0
    extb d0
    cmp 0,d0
    bge 5f
    not d0
    inc d0
5:  mov (8,sp),d1
    mul d1,d0
    cmp 800,d0
    bgt 9f
8:  clr d0
9:  ret [d2,d3],20
# d0 = the arcs. Write their regions to the places from 6 on. Where colors turn upward past the end of an arc, the next arc comes first.
PLACES:
    mov d0,(8,sp)
    asl2 d0
    mov d0,(RING)                # bytes of the list
    sub a2,a2                    # the first arc that need not come behind the one before it
1:  mov a2,a0
    add ARCLIST,a0
    movbu (a0),d0
    call SIDE,[d2,d3],12
    cmp 0,d0
    bge 2f
    inc4 a2
    bra 1b
2:  mov 6,d2                     # the place
    mov (8,sp),d3                # arcs to do
3:  mov a2,a3
4:  add -1,d3
    beq 5f
    mov a3,d0
    call ARC,[],0
    movbu (a0),d0
    movbu (1,a0),d1
    add d1,d0
    call SIDE,[d2,d3],12
    cmp 0,d0
    ble 5f
    inc4 a3
    bra 4b
5:  mov a3,d0
    mov d0,(12,sp)
6:  call WIDEN,[d2,d3,a2,a3],36
    inc d2
    cmp a2,a3
    beq 7f
    add -4,a3
    bra 6b
7:  mov (12,sp),a2
    inc4 a2
    cmp 0,d3
    bne 3b
9:  ret [d2,d3,a2,a3],36

# d0 = a place in the list, which goes around: a0 = the arc
ARC:
    mov (RING),a0
    cmp 0,d0
    bge 2f
    add a0,d0
2:  cmp a0,d0
    blt 3f
    sub a0,d0
    bra 2b
3:  mov d0,a0
    add ARCLIST,a0
    retf [],0

# a3 = the arc's place in the list, d2 = the region's
WIDEN:
    mov a3,d0
    call ARC,[],0
    mov a0,a2
    mov -1,d3
    mov a3,d0
    add -4,d0
    call ARC,[],0
    movbu (a2),d0
    call BEYOND,[d2,d3,a2],24
    mov d0,(8,sp)
    mov d1,(12,sp)
    mov 1,d3
    mov a3,d0
    add 4,d0
    call ARC,[],0
    movbu (a2),d0
    movbu (1,a2),d1
    add d1,d0
    call BEYOND,[d2,d3,a2],24
    mov (12,sp),d3
    or d1,d3                     # a value that is 0 in the arc takes its sign from the two points on each side
    mov (8,sp),d1
    add d1,d0
    mov d1,(8,sp)
    movbu (1,a2),d1
    add d1,d0
    mov d0,a3                    # points
    movbu (2,a2),d0
    mov d0,d1
    asl 3,d1
    or d0,d1                     # a minus or a plus in the arc
    not d1
    and d1,d3
    or d3,d0
    and 56,d0
    movbu (a2),d3
    mov (8,sp),d1
    sub d1,d3                    # the first one
    mov d0,a2
    call REGION,[d2,d3,a2,a3],36
    ret [d2,d3,a2,a3],36

# d0 = an end of an arc, d3 = 1 or -1 away from it, a0 = the next arc there. d0 = how many points the region goes on: two if its
# colors turn to that arc, or one if that has one point and the arc behind it does not come earlier too. d1 = the signs of two points
BEYOND:
    mov d0,d2
    mov a0,a2
    add d3,d0
    call SIGNS,[d2],8
    mov d0,(8,sp)
    mov d2,d0
    add d3,d0
    add d3,d0
    call SIGNS,[d2],8
    mov (8,sp),d1
    or d0,d1
    mov d1,(8,sp)
    mov d2,d0
    call SIDE,[d2,d3],12
    mul d3,d0
    cmp 0,d0
    bgt 1f
    clr d0
    bra 9f
1:  mov 2,d2
    movbu (1,a2),d0
    cmp 1,d0
    bgt 8f
    add d3,d0                    # its far end
    lsr 1,d0
    movbu (a2),d1
    add d1,d0
    call SIDE,[d2,d3],12
    mul d3,d0
    cmp 0,d0
    bgt 8f
    mov 1,d2
8:  mov d2,d0
9:  mov (8,sp),d1
    ret [d2,d3,a2],24

# Write a region: d2 = its place, d3 = its first point, a3 = its points, or 0 for the whole circle; a2 = 32, 16, 8 for the minuses of
# hue, saturation and lightness
REGION:
    mov d2,(8,sp)
    clr d2
1:  mov d3,d0
    call AT,[],0
    mov LEVELS,a1
    add d2,a1
    mov a2,d1
2:  mov d1,(12,sp)
    movbu (a0),d0
    inc a0
    extb d0
    and 32,d1
    beq 3f
    not d0
    inc d0
3:  cmp 0,d0
    bge 4f
    clr d0
4:  mov 192,d1                   # 84 is the level 63
    mul d1,d0
    add 128,d0
    asr 8,d0
    movbu d0,(a1)
    add 17,a1
    mov (12,sp),d1
    add d1,d1
    cmp LEVELS+51,a1
    bcs 2b
    mov RISES,a0                 # the curves over chroma and luma are the same for every edit
5:  movbu (1,a0),d1
    mul d2,d1
    movbu (a0),d0
    add 2,a0
    add d1,d0
    cmp 63,d0
    ble 6f
    mov 63,d0
6:  movbu d0,(a1)
    add 17,a1
    cmp LEVELS+119,a1
    bcs 5b
    inc d3
    cmp 0,a3
    bne 7f
    inc d3
7:  inc d2
    cmp 17,d2
    bne 1b
    mov (8,sp),d2
    mov 28,d0
    mul d2,d0
    mov d0,a1
    add TABLE,a1
    mov a1,(12,sp)
    mov HEAD,a0
    mov 28,d1
    call WORDS,[],0
    mov (12,sp),a1
    mov 3,d1                     # behind HEAD: the effects of the minuses
    mov a2,d2
2:  mov d2,d0
    and 32,d0
    beq 3f
    movhu (a0),d0
    movhu d0,(12,a1)
3:  add 2,a0
    add 2,a1
    add d2,d2
    add -1,d1
    bne 2b
    cmp 0,a3
    beq 5f
    mov (12,sp),a1
    mov d3,d0
    add -17,d0
    and 31,d0
    asl 10,d0
    movhu d0,(a1)
    mov a3,d0
    asl 10,d0
    cmp 16383,d0
    ble 4f
    mov 16383,d0
4:  movhu d0,(2,a1)
    mov 13,d0                    # 16 points are half the circle
    movbu d0,(21,a1)
5:  mov OFFSETS,a2               # the seven curves of LEVELS
    mov LEVELS,a1
6:  movhu (a2),d3                # odd: 2 bytes from point to point, and not 4
    add 2,a2
    mov (8,sp),d0
    cmp 6,d0
    blt 1f
    add -6,d0
    add 1344,d3
1:  asl 5,d0
    mov 2,d2
    mov d3,d1
    and 1,d1
    bne 2f
    add d0,d0
    mov 4,d2
    inc d3
2:  add d3,d0
    mov d0,a0
    add TABLE-1,a0
    call CURVE,[d2],12
    cmp LEVELS+119,a1
    bne 6b
    ret [d2,d3,a2,a3],36

.text 4                          # the place of p03
# Write 16 points, each a level and the way to the next one, from the 17 levels at a1 to a0, d2 bytes apart. a1 goes on.
CURVE:
    add 16,a1
    mov a1,(4,sp)
    add -16,a1
1:  movbu (a1),d0
    mov d0,d1
    asl 8,d0
    inc a1
    not d1
    inc d1
    movhu d0,(a0)
    movbu (a1),d0
    add d1,d0
    movbu d0,(a0)
    add d2,a0
    mov (4,sp),d0
    cmp a1,d0
    bne 1b
    inc a1
    ret [d2],12

.text 6                          # the places of p13 to p33
# Region d2 of the table a2 becomes region d3 of TABLE
MOVED:
    mov BLOCKS,a3
1:  mov d2,d0
    call WHERE,[],4
    mov d0,a0
    add a2,a0
    mov d3,d0
    call WHERE,[],4
    mov d0,a1
    add TABLE,a1
    movhu (2,a3),d1
2:  movhu (a0),d0
    movhu d0,(a1)
    add 2,a0
    add 2,a1
    add -2,d1
    bne 2b
    add 6,a3
    cmp BLOCKS+36,a3
    bne 1b
    ret [d2,d3,a2,a3],28
WHERE:
    movhu (a3),d1
    mov d1,a1
    movhu (2,a3),d1
    cmp 6,d0
    blt 1f
    add -6,d0
    mul d1,d0
    movhu (4,a3),d1
    add d1,d0
    bra 2f
1:  mul d1,d0
2:  add a1,d0
    ret [],4                     # mul changes what retf reads
