# The rows of RAW Data Edit's Custom1 and Custom2 strips: Aspect with two more ratios, then Sharpness, Saturation, Color, Hue,
# Saturation of that color, Luminance, Grain, Mist, Date Stamp and All Edits (gen/raw-edit-colors/mkspec.py fills the named fields
# and gives the addresses).
# Each slot keeps its edits in one of two arrays of 63 bytes that nothing else uses, the info ids from SLOT1 and SLOT2:
#   0-23 hue, saturation and luminance of each color, 24 grain, 25 mist (0 Off, 1 Low, 2 High), 26 = 1 when All Edits is Off,
#   27-55 the values to bring back: those 26, Sharpness, Saturation and Date Stamp.
# The first array ends with the seven values that the rows show and change: SHOWN = the color, then hue, saturation, luminance,
# grain and mist plus 7, then All Edits (1 = On). The rows of both slots use them, because only one strip is open. The second array
# ends with DATE, the Date Stamp of Custom1, and that of Custom2.

.section .use,"ax"
    call USE,[d2,d3],12          # was `mov d3,a0; movhu (a0),d0; mov a3,a0; call LOADER`: d3 = where the slot is, a3 = the take
    nop
    nop
    nop

.section .check,"ax"
    call CHECK,[d2,d3],12        # was `call GETINFO,[],4`: d0 = 524 or 525, the slot's white balance in kelvin

.section .row,"ax"
    call ROW,[d2,d3,a2,a3],56    # was `call ALLOC,[],4`: d0 = the size, a2 = the new strip page

.section .set,"ax"
    call SET,[d2,d3,a2],16       # was `call CONTROLLER,[],4`: a3 = the row whose value a key just changed

.text 4                          # the place of p03
# After Olympus's loader of the slot's values: add the slot's Sharpness and Saturation. The loader leaves 0 there for a film
# simulation, and the Picture Mode's own value for a normal Picture Mode. At 0 nothing changes.
USE:
    mov d3,a0
    movhu (a0),d2                # 1 Custom1; every other value is Custom2, as in the loader
    mov d2,d0
    mov a3,a0
    call LOADER,[d2,a2,a3],16
    mov 632,d3
    cmp 1,d2
    beq 1f
    inc d3
1:  mov %(sharp_use)d,d0
    call READ,[d2,a2],12
    movhu (0x403E,a3),d1         # the sharpness of this development
    add d0,d1
    movhu d1,(0x403E,a3)
    mov 446,d3
    cmp 1,d2
    beq 1f
    mov 550,d3
1:  mov %(sat_use)d,d0
    call READ,[d2,a2],12
    movbu (0x405F,a3),d1         # the Picture Mode of this development
    cmp 5,d1
    beq 2f                       # Monotone has no saturation in Olympus's menus: it stays as it is
    movhu (0x405C,a3),d1         # the saturation of this development
    add d0,d1
    movhu d1,(0x405C,a3)
2:  ret [d2,d3],12

# d0 = an event, d3 = a setting of Sharpness (632, 633) or Saturation (446, 550, which hold the value plus 1): log the event with
# the setting and its value, and return the value.
READ:
    mov d0,d2
    mov d3,d0
    call GET,[],4
    extb d0
    cmp 632,d3
    bge 1f
    add -1,d0
1:  mov d0,a2
    mov d3,d1
    mov a2,a0
    mov d2,d0
    call LOG,[],0
    mov a2,d0
    ret [d2,a2],12

# The change check compares one number of 16 bits. With all values of the slot in it, a change of one value always gives another number.
CHECK:
    mov d0,d3
    call GET,[],4
    mov d0,d2
    mov d3,d0
    add 632-524,d0
    call GET,[],4
    extb d0
    add d0,d2
    mov 446,d0
    cmp 524,d3
    beq 1f
    mov 550,d0
1:  call GET,[],4
    extb d0
    mov d0,d1
    asl2 d0
    add d1,d0
    add d0,d2
    mov d3,d0
    add DATE-524,d0
    call GET,[],4
    asl 7,d0                     # more than Sharpness and Saturation can add up to
    add d0,d2
    mov d3,d0
    add -523,d0
    call LOAD,[d2,d3,a2],16
    mov VALUES,a0
    mov 26,d3
1:  mov d2,d0
    asl 5,d2
    sub d0,d2
    movbu (a0),d0
    add d0,d2
    inc a0
    add -1,d3
    bne 1b
    mov d2,d0
    ret [d2,d3],12

# d0 = 1 Custom1, 2 Custom2: copy the slot's 26 values to VALUES
LOAD:
    mov 63,d1
    mul d1,d0
    add SLOT1-63,d0
    mov d0,d2
    call FRESH,[d2],8
    mov VALUES,a2
    mov 26,d3
1:  mov d2,d0
    call GET,[],4
    movbu d0,(a2)
    inc a2
    inc d2
    add -1,d3
    bne 1b
    ret [d2,d3,a2],16

# Reset Full sets setting 293 to 60 and leaves the two arrays: clear them then.
FRESH:
    mov 293,d0
    call GET,[],4
    extbu d0
    cmp 60,d0
    bne 2f
    mov SLOT1,d2
1:  mov d2,d0
    clr d1
    call STORE,[d2,d3],12
    inc d2
    cmp SLOT1+126,d2
    bne 1b
    mov 293,d0
    clr d1
    call STORE,[d2,d3],12
2:  ret [d2],8

# The strip opens: a2 = its page, d0 = the size to reserve.
ROW:
    mov d0,(8,sp)
    mov (28,a2),d2               # the setting that keeps the strip's cursor: 528 Custom1, 529 Custom2
    add -528,d2
    mov 63,d0
    mul d2,d0
    add SLOT1,d0
    mov d0,(SLOT)
    call FRESH,[d2],8
    mov d2,d3
    add 632,d3
    mov %(sharp_row)d,d0
    call READ,[d2,a2],12
    mov 104,d3                   # 446 or 550
    mul d2,d3
    add 446,d3
    mov %(sat_row)d,d0
    call READ,[d2,a2],12
    mov SHOWN,d0
    call RECORD_OF,[],0
    cmp 0,a0
    bne 1f
    call LINK,[d2,d3,a2,a3],24
1:  call TABLES,[d2,d3,a2,a3],56
    call SHOW,[d2,d3],12
    call TEXT,[d2,d3,a2,a3],28
    mov (8,sp),d0
    call ALLOC,[],4
    ret [d2,d3,a2,a3],56

GET:
    jmp GETINFO
STORE:
    jmp SETINFO

# Copy d1 bytes from a0, or for Custom2 (d2 = 1) from a0 + d1, to a1; a1 = the end of the copy
COPY:
    cmp 0,d2
    beq 1f
    add d1,a0
1:  bra WORDS

.text 5                          # the places of p05 to p11
# Olympus's table of the values that a setting can take has no record for these settings. The camera made lists of the records in
# RAM when it started: put a record for each new row in front of them.
LINK:
    mov ROWS,a2
    mov RECORDS,a3
1:  clr d2
2:  mov a2,a0
    add d2,a0
    movhu (4,a0),d3              # the row's setting for the slot
    cmp 0,d2
    beq 3f
    movhu (4,a2),d0
    cmp d0,d3
    beq 5f                       # both slots use the same
3:  mov a3,a0                    # the node {record, next}, then the record
    add 8,a0
    mov a0,(a3)
    mov d3,d0
    and 127,d0
    asl2 d0
    mov LISTS_OF,a1
    add d0,a1
    mov (a1),d0
    mov d0,(4,a3)
    mov a3,(a1)
    mov d3,d0
    or 0x800000,d0
    mov d0,(8,a3)
    mov (a2),d0
    mov d0,(12,a3)
    clr d0
    mov d0,(16,a3)
    movbu (8,a2),d0
    or 0x10000,d0
    mov d0,(20,a3)
    mov d3,d0
    add -515,d0
    cmp 1,d0
    mov 0x201,d0
    bhi 4f
    mov 0x100,d0                 # as in Olympus's record of the aspect ratio
4:  mov d0,(24,a3)
    add 28,a3
5:  add 2,d2
    cmp 4,d2
    bne 2b
    add ROW_BYTES,a2
    cmp ROWS_END,a2
    bne 1b
    ret [d2,d3,a2,a3],24

# d2 = 0 Custom1, 1 Custom2: build the strip's four tables in RAM, Olympus's rows and the new ones.
TABLES:
    mov ORDER,a1
    mov 36,d0
    mul d2,d0
    mov STOCK_ORDER,a0
    add d0,a0
    mov 9,d1
1:  mov (a0),d0
    mov d0,(a1)
    inc4 a0
    inc4 a1
    cmp 515,d0                   # the aspect ratio of Custom1, 516 of Custom2: the first new row takes its place, and the others follow
    beq 2f
    cmp 516,d0
    bne 4f
2:  add -4,a1
    mov ROWS,a2
3:  mov a2,a3
    mov d2,d0
    add d0,d0
    add d0,a3
    movhu (4,a3),d0
    mov d0,(a1)
    inc4 a1
    add ROW_BYTES,a2
    cmp ROWS_END,a2
    bne 3b
4:  add -1,d1
    bne 1b
    mov ICONS,d0                 # where the next row of each table goes
    mov d0,(8,sp)
    mov LABELS,d0
    mov d0,(12,sp)
    mov BARS,d0
    mov d0,(16,sp)
    clr d0
    mov d0,(20,sp)               # the values of the last list for a slider
    mov ROWS,a2
    mov LISTS,a3
5:  mov a2,a0
    mov d2,d0
    add d0,d0
    add d0,a0
    movhu (4,a0),d3
    mov (8,sp),a0                # pictures: {setting, 0, list, list when selected, values, 0}
    mov d3,(a0)
    mov a3,(4,a0)
    movbu (8,a2),d0
    mov d0,(12,a0)
    mov (12,a2),a1
    movbu (10,a2),d0
    call LIST,[d2,d3],20
    mov (8,sp),a0
    mov a3,(8,a0)
    mov (16,a2),a1
    movbu (10,a2),d0
    call LIST,[d2,d3],20
    mov (8,sp),a1
    mov a1,a0
    add 16,a0
    mov a0,(8,sp)
    mov (16,sp),a0               # bars: {setting, 1 slider or 0 pictures, kind, 0, list, list when selected, values, 0}
    movbu (11,a2),d0
    asl 16,d0
    or d3,d0
    mov d0,(a0)
    movbu (9,a2),d0
    mov d0,(4,a0)
    mov (4,a1),d0
    mov d0,(8,a0)
    mov (8,a1),d0
    mov d0,(12,a0)
    movbu (8,a2),d0
    mov d0,(16,a0)
    add 20,a0
    mov a0,(16,sp)
    movbu (11,a2),d0
    cmp 0,d0
    beq 6f
    mov (a2),d0                  # a slider: {text, list of signs, list of numbers}; Hue, Saturation and Luminance share the lists
    mov (20,sp),d1
    cmp d1,d0
    beq 7f
    mov d0,(20,sp)
    mov a3,(24,sp)
    mov (24,a2),a1
    mov 8,d0
    call LIST,[d2,d3],20
    mov a3,(28,sp)
    mov (24,a2),a1
    add HI_VALUE-HI_KIND,a1
    mov 8,d0
    call LIST,[d2,d3],20
7:  mov (12,sp),a0               # labels: {setting, 1, slider, values, 0}
    mov d3,d0
    or 0x10000,d0
    mov d0,(a0)
    mov a3,(4,a0)
    mov (20,a2),d0
    mov d0,(a3)
    mov (24,sp),d0
    mov d0,(4,a3)
    mov (28,sp),d0
    mov d0,(8,a3)
    add 12,a3
    bra 8f
6:  mov (12,sp),a0               # labels: {setting, 0, list of texts, values, 0}
    mov d3,(a0)
    mov a3,(4,a0)
    mov (20,a2),a1
    mov (24,a2),d0
    call LIST,[d2,d3],20
8:  mov (12,sp),a0
    movbu (8,a2),d0
    mov d0,(8,a0)
    add 12,a0
    mov a0,(12,sp)
    add ROW_BYTES,a2
    cmp ROWS_END,a2
    bne 5b
    mov STOCK_ICONS,a0           # Olympus's rows come last: the camera takes the first row of a setting, so its own Aspect is not used
    mov (8,sp),a1
    mov 144,d1
    call COPY,[],0
    mov STOCK_LABELS,a0
    mov (12,sp),a1
    mov 72,d1
    call COPY,[],0
    mov STOCK_BARS,a0
    mov (16,sp),a1
    mov 180,d1
    call COPY,[],0
    ret [d2,d3,a2,a3],56

.text 0                          # the places of T11 to T15
# a2 = a row: for each of its values, add {value, word} to a3; the words are 16-bit numbers at a1, d0 bytes apart
LIST:
    mov d0,(8,sp)
    mov (a2),a0
    movbu (8,a2),d2
1:  movbu (a0),d3
    movhu (4,a2),d1
    cmp 632,d1
    bne 2f                       # only Sharpness has a signed setting
    extb d3
2:  mov d3,(a3)
    movhu (a1),d0
    mov d0,(4,a3)
    add 8,a3
    inc a0
    mov (8,sp),d0
    add d0,a1
    add -1,d2
    bne 1b
    ret [d2,d3],20

.text 6                          # the places of p13 to p33
# Copy d1 bytes from a0 to a1
WORDS:
    mov (a0),d0
    mov d0,(a1)
    inc4 a0
    inc4 a1
    add -4,d1
    bne WORDS
    retf [],0

# A call to these three is 2 bytes shorter than one to the far routine.
LOG:
    jmp log_put

# d0 = 0 to 4, hue to mist: the info id of the value that its row shows, for the open slot and the chosen color
PLACE:
    mov d0,d2
    cmp 3,d2
    bge 1f
    mov SHOWN,d0
    call GET,[],4
    and 7,d0
    mov 3,d1
    mul d1,d0
    add d0,d2
    bra 2f
1:  add 21,d2
2:  mov (SLOT),d0
    add d2,d0
    ret [d2],8

# Give the rows the values of the open slot and the chosen color.
SHOW:
    clr d3
1:  mov d3,d0
    call PLACE,[d2],8
    call GET,[],4
    extb d0
    add 7,d0
    mov d0,d1
    cmp 4,d3
    bne 2f
    cmp 7+2,d1
    ble 2f
    mov 7+2,d1                   # a Mist of an older build, up to 7, is High
2:  mov SHOWN+1,d0
    add d3,d0
    call STORE,[d2,d3],12
    inc d3
    cmp 5,d3
    bne 1b
    mov (SLOT),d0
    add 26,d0
    call GET,[],4
    mov 1,d1
    sub d0,d1
    mov SHOWN+6,d0
    call STORE,[d2,d3],12
    ret [d2,d3],12

# A key changed the value of a row. A new value while All Edits is Off brings all values back first, and the step counts from the old one.
SET:
    movhu (10,a3),d3
    mov 26,a2                    # the value's place: 0-25 as in the array, 26 Sharpness, 27 Saturation, 28 Date Stamp
    mov %(sharp_set)d,d0
    cmp 632,d3
    beq 1f
    cmp 633,d3
    beq 1f
    inc a2
    mov %(sat_set)d,d0
    cmp 446,d3
    beq 1f
    cmp 550,d3
    beq 1f
    inc a2
    mov %(set)d,d0
    cmp DATE,d3
    bcc 1f
    add -SHOWN,d3
    bcc 9f                       # an id under SHOWN: a row of Olympus
    cmp 6,d3
    beq 6f
    cmp 0,d3
    beq 5f                       # another color: its three values
    add -1,d3
    mov d3,d0
    call PLACE,[d2],8
    mov d0,a2
    mov SHOWN+1,d0
    add d3,d0
    call GET,[],4
    add -7,d0
    mov d0,d3
    and 255,d0
    mov d0,d1
    mov a2,d0
    call STORE,[d2,d3],12
    mov a2,d1
    mov d3,a0
    mov %(set)d,d0
    call LOG,[],0
    mov (SLOT),d0
    sub d0,a2
    bra 4f
1:  call READ,[d2,a2],12
    mov d0,d3
4:  mov (SLOT),d0                # d3 = the new value, 0 = no edit
    add 26,d0
    call GET,[],4
    cmp 0,d0
    beq 5f                       # All Edits is On
    mov 7,d2                     # the largest value: 7, 2 from Mist on, 1 for Date Stamp
    cmp 25,a2
    blt 3f
    mov 2,d2
    cmp 28,a2
    bne 3f
    mov 1,d2
3:  mov (SLOT),d0
    add 27,d0
    add d0,a2
    mov a2,d0
    call GET,[],4
    extb d0
    add d0,d3
    cmp d2,d3
    bgt 2f
    not d2
    cmp d2,d3
    ble 2f                       # past the end of the row: the old value stays
    and 255,d3
    mov d3,d1
    mov a2,d0
    call STORE,[d2,d3],12
2:  mov SHOWN+6,d0
    mov 1,d1
    call STORE,[d2,d3],12
6:  call ALL,[d2,d3,a2,a3],28
5:  call SHOW,[d2,d3],12
    call TEXT,[d2,d3,a2,a3],28
9:  call CONTROLLER,[],4
    ret [d2,d3,a2],16

# The row All Edits. Off keeps the slot's values in the second part of the array and sets them to 0. On brings them back.
ALL:
    mov SHOWN+6,d0
    call GET,[],4
    mov d0,a2                    # 1 On, 0 Off
    mov (SLOT),d0
    add 26,d0
    call GET,[],4
    add a2,d0
    cmp 1,d0
    beq 9f                       # no change: the end of the row
    clr d2
1:  mov (SLOT),d0
    add d2,d0
    cmp 26,d2
    blt 3f
    mov OTHERS-2*26,a0           # Sharpness, Saturation and Date Stamp have their own settings
    mov (SLOT),d1
    cmp SLOT1,d1
    beq 2f
    add 6,a0
2:  add d2,a0
    add d2,a0
    movhu (a0),d0
3:  mov d0,a3                    # the value's info id; d3 = its neutral value
    clr d3
    cmp 27,d2
    bne 4f
    mov 1,d3
4:  mov (SLOT),d0
    add d2,d0
    add 27,d0
    cmp 0,a2
    beq 5f
    call GET,[],4            # On
    add d3,d0
    and 255,d0
    mov d0,d1
    mov a3,d0
    call STORE,[d2,d3],12
    bra 6f
5:  mov d0,(8,sp)                # Off
    mov a3,d0
    call GET,[],4
    sub d3,d0
    and 255,d0
    mov d0,d1
    mov (8,sp),d0
    call STORE,[d2,d3],12
    mov a3,d0
    mov d3,d1
    call STORE,[d2,d3],12
6:  inc d2
    cmp 29,d2
    bne 1b
    mov (SLOT),d0
    add 26,d0
    mov 1,d1
    sub a2,d1
    call STORE,[d2,d3],12
    mov (SLOT),d1
    mov a2,a0
    mov %(all)d,d0
    call LOG,[],0
9:  ret [d2,d3,a2,a3],28

# Write the texts of the rows to their seven places of 64 bytes.
TEXT:
    mov SHOWN,d0
    call GET,[],4
    and 7,d0
    mov d0,d3
    mov NAMES,a2                 # the name of the chosen color
1:  cmp 0,d0
    beq 3f
2:  movbu (a2),d1
    inc a2
    cmp 0,d1
    bne 2b
    add -1,d0
    bra 1b
3:  mov CELLS,a0
    mov a2,a1
    call PUTS,[],0
    mov PARTS,a1
    mov 3,d1
    mul d1,d3
    mov (SLOT),d0
    add d0,d3
    mov 3,d2
4:  call PUTS,[],0               # ": H", " S", " L" and the values
    mov a0,a3
    mov a1,(8,sp)
    mov d3,d0
    call GET,[],4
    extb d0
    mov a3,a0
    mov (8,sp),a1
    cmp 0,d0
    beq 6f
    mov 43,d1                    # +
    bge 5f
    mov 45,d1                    # -
    not d0
    inc d0
5:  movhu d1,(a0)
    add 2,a0
6:  add 48,d0                    # 0 to 7
    movhu d0,(a0)
    add 2,a0
    inc d3
    add -1,d2
    bne 4b
    clr d0
    movhu d0,(a0)
    mov CELLS+64,a3
    mov 3,d2
7:  mov a3,a0                    # "Blue Hue", "Blue Saturation", "Blue Luminance"
    mov a1,(8,sp)
    mov a2,a1
    call PUTS,[],0
    mov (8,sp),a1
    call PUTS,[],0
    add 64,a3
    add -1,d2
    bne 7b
    mov 3,d2
8:  mov a3,a0                    # "Grain", "All Edits Off", "All Edits On"
    call PUTS,[],0
    add 64,a3
    add -1,d2
    bne 8b
    mov a1,a2
    mov (SLOT),d0                # the Picture Mode of the slot
    add -SLOT1,d0
    beq 1f
    mov 1,d0
1:  add 509,d0
    call GET,[],4
    mov d0,d2
    mov 1,d1
    call CODE_OF,[d2,d3],12
    mov d2,d1
    call NO_STAGE,[],0
    cmp 0,d0
    beq 9f
    mov CELLS,a0
    mov a2,a1
    call PUTS,[],0               # "No effect in this mode"
9:  ret [d2,d3,a2,a3],28

# Copy the text a1 as UTF-16 to a0, with its end; a0 = that end, a1 = behind the text
PUTS:
    movbu (a1),d0
    inc a1
    movhu d0,(a0)
    cmp 0,d0
    beq 1f
    add 2,a0
    bra PUTS
1:  retf [],0

# d0 = an art code, d1 = the Picture Mode: 1 when no table of ours is used, else 0. The selector of the color tables 0x7E56E661
# switches the stage off for Dramatic Tone, and i-Enhance (7) makes its table later in RAM. Keeps d1
NO_STAGE:
    cmp 7,d1
    beq 1f
    extbu d0
    add -96,d0
    cmp 1,d0
    bls 1f                       # 96, 97
    add -69,d0
    cmp 1,d0
    bls 1f                       # 165, 166
    clr d0
    retf [],0
1:  mov 1,d0
    retf [],0
