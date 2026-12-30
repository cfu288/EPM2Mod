# Saturation of the RAW Data Edit slots Custom1 and Custom2 (gen/raw-edit-saturation/mkspec.py fills the named fields).
# The value of Custom1 is setting 446 (tag 0xD781), of Custom2 setting 550 (tag 0x8471). Both are 1 by default, so they hold
# the Saturation plus 1: 255, 0, 1, 2, 3 for -2 to +2. All of this is in segment 2.
# The strip's four hooks come here; each routine runs the one of Sharpness (gen/raw-edit-sharpness/sharp.s) as well.

.section .use,"ax"
    call USE,[d2,d3],12          # was `mov d3,a0; movhu (a0),d0; mov a3,a0; call LOADER`: d3 = where the slot is, a3 = the take
    nop
    nop
    nop

.section .check,"ax"
    call CHECK,[d2,d3],12        # was `call GETINFO,[],4`: d0 = 524 or 525, the slot's white balance in kelvin

.section .row,"ax"
    call ROW,[d2,d3],12          # was `call ALLOC,[],4`: d0 = the size, a2 = the new strip page

.section .set,"ax"
    call SET,[d3],8              # was `call CONTROLLER,[],4`: a3 = the row whose value a key just changed

.section .run,"ax"
    call RUN,[d2,d3,a2,a3],36    # was `call SEND,[d2,d3],12` in play_rec_raw_edit, which waits until the development ends

.section .text,"ax"
# After Olympus's loader of the slot's values and Sharpness: add the slot's saturation. The loader leaves 0 there for a
# film simulation, and the Picture Mode's own saturation for a normal Picture Mode. At 0 nothing changes.
USE:
    call SHARP_USE,[d2,d3],12
    mov d3,a0
    movhu (a0),d0                # 1 Custom1; every other value is Custom2, as in the loader
    mov 446,d3
    cmp 1,d0
    beq 1f
    mov 550,d3
1:  mov %(use)d,d0
    call READ,[d2,a2],12
    movbu (0x405F,a3),d1         # the Picture Mode of this development
    cmp 5,d1
    beq 2f                       # Monotone has no saturation in Olympus's menus: it stays as it is
    movhu (0x405C,a3),d1         # the saturation of this development
    add d0,d1
    movhu d1,(0x405C,a3)
2:  ret [d2,d3],12

# The change check only compares the kelvin value, a multiple of 50. Sharpness adds -2 to +2 to it. Five times the
# saturation gives each pair of values its own number.
CHECK:
    mov 446,d3
    cmp 524,d0
    beq 1f
    mov 550,d3
1:  call SHARP_CHECK,[d2],8
    mov d0,d2
    mov d3,d0
    call GETINFO,[],4
    extb d0
    mov d0,d1
    asl2 d0
    add d1,d0
    add d2,d0
    ret [d2,d3],12

# The strip opens. Olympus's table of the values that a setting can take has no record for 446 and 550. The camera made
# lists of the records in RAM when it started: the first time, put the two records of this file in front of theirs.
ROW:
    mov d0,d2
    mov 446,d0
    call RECORD_OF,[],0
    cmp 0,a0
    bne 2f
    mov NODES,a0
    mov LISTS+4*(446&127),a1
    call LINK,[],0
    mov LISTS+4*(550&127),a1
    call LINK,[],0
2:  mov (28,a2),d0               # the setting that keeps the strip's cursor: 528 Custom1, 529 Custom2
    mov 446,d3
    cmp 528,d0
    beq 1f
    mov 550,d3
1:  mov %(row)d,d0
    call READ,[d2,a2],12
    mov d2,d0
    call SHARP_ROW,[d2,d3],12
    ret [d2,d3],12

# a0 = a node {record, next}: make it the first of the list a1; a0 = the next node
LINK:
    mov (a1),d0
    mov d0,(4,a0)
    mov a0,(a1)
    add 8,a0
    retf [],0

# A key changed the value of a row.
SET:
    movhu (10,a3),d3
    mov %(set)d,d0
    call READ,[d2,a2],12
    call SHARP_SET,[d3],8
    ret [d3],8

# d0 = an event, d3 = a setting. For 446 and 550: log the event with the setting and its Saturation, and
# return the Saturation.
READ:
    cmp 446,d3
    beq 1f
    cmp 550,d3
    bne 9f
1:  mov d0,d2
    mov d3,d0
    call GETINFO,[],4
    extb d0
    add -1,d0
    mov d0,a2
    mov d3,d1
    mov a2,a0
    mov d2,d0
    call log_put,[],0
    mov a2,d0
9:  ret [d2,a2],12

# A development of RAW Data Edit, for the preview and for the JPEG. d0, d1 and a0 are the arguments of SEND, a2 = the job.
# For a slot with an ART entry, which is a film simulation or a filter of Olympus: the saturation stage takes a fixed pair of
# gains and ignores the saturation. Scale that pair by Olympus's step, a tenth, and put it back when SEND returns. SEND waits
# without a time limit until the development ends, also after an error.
RUN:
    mov d0,(8,sp)
    sub a3,a3
    mov 527,d0                   # the row that develops: 0 [Current], 1 Custom1, 2 Custom2
    call GETINFO,[],4
    add -1,d0
    cmp 1,d0
    bhi 3f
    mov (4,a2),d0
    call TAKEOF,[d2],8
    movbu (0x405F,a0),d0         # the Picture Mode; from 100 on it is an ART entry
    cmp 100,d0
    bcs 3f
    movhu (0x405C,a0),d2         # the Saturation that USE added to Olympus's 0
    exth d2                      # sets no flags
    cmp 0,d2
    beq 3f
    call ART_CODE,[],4
    asl2 d0
    mov STAGE_JUMP-4*69,a0
    mov (d0,a0),a0               # where the stage goes for this ART entry
    mov DEFAULT_PAIR,a3
    movbu (1,a0),d0
    cmp 0xDF,d0                  # `mov PAIR,a3`? If not, the entry has the default pair
    bne 2f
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
    mov d1,(16,sp)
    mulqu d2,d1
    lsr 11,d1
    movhu (a3),d0
    mov d0,(12,sp)
    mulqu d2,d0
    lsr 11,d0
    call PAIR,[],0
3:  mov (8,sp),d0
    mov 16,d1
    mov a2,a0
    call SEND,[d2,d3],12
    cmp 0,a3
    beq 4f
    mov d0,d2
    movhu (a3),d3
    mov (12,sp),d0
    mov (16,sp),d1
    call PAIR,[],0
    movhu (a3),d0
    mov d0,a0
    mov d3,d1
    mov %(gain)d,d0
    call log_put,[],0
    mov d2,d0
4:  ret [d2,d3,a2,a3],36

# Write d0 and d1 to the pair a3, in the data cache and in the memory, as Load Looks does. The stage keeps its result while
# the ART entry and the saturation stay the same, and [Current] can have the same ones. 0xFF is Olympus's own mark for "never
# built", so the next development runs the stage.
PAIR:
    movhu d0,(a3)
    movhu d1,(2,a3)
    mov a3,a0
    add 0x40000000,a0
    movhu d0,(a0)
    movhu d1,(2,a0)
    mov 0xFF,d0
    movbu d0,(STAGE_KEY)
    retf [],0
