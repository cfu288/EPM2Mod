# Sharpness of the RAW Data Edit slots Custom1 and Custom2 (gen/raw-edit-sharpness/mkspec.py fills the named fields).
# The value of Custom1 is setting 632 (tag 0x9D39), of Custom2 setting 633 (tag 0x9D49), -2 to +2.

.section .use,"ax"
    call USE,[d2,d3],12          # was `mov d3,a0; movhu (a0),d0; mov a3,a0; call LOADER`: d3 = where the slot is, a3 = the take
    nop
    nop
    nop

.section .check,"ax"
    call CHECK,[d2],8            # was `call GETINFO,[],4`: d0 = 524 or 525, the slot's white balance in kelvin

.section .row,"ax"
    call ROW,[d2,d3],12          # was `call ALLOC,[],4`: d0 = the size, a2 = the new strip page

.section .set,"ax"
    call SET,[d3],8              # was `call CONTROLLER,[],4`: a3 = the row whose value a key just changed

.section .text,"ax"
# After Olympus's loader of the slot's values: add the slot's sharpness. The loader leaves 0 there for a film simulation,
# and the Picture Mode's own sharpness for a normal Picture Mode. At 0 nothing changes.
USE:
    mov d3,a0
    movhu (a0),d0                # 1 Custom1; every other value is Custom2, as in the loader
    mov 632,d3
    cmp 1,d0
    beq 1f
    inc d3
1:  mov a3,a0
    call LOADER,[d2,a2,a3],16
    mov %(use)d,d0
    call READ,[d2,a2],12
    movhu (0x403E,a3),d1         # the sharpness of this development
    add d0,d1
    movhu d1,(0x403E,a3)
    ret [d2,d3],12

# The change check only compares the kelvin value, a multiple of 50. With the sharpness added to it, a new sharpness
# makes a new preview.
CHECK:
    mov d0,d2
    add 108,d0                   # 524 -> 632, 525 -> 633
    call GETINFO,[],4
    extb d0
    mov d2,d1
    mov d0,d2
    mov d1,d0
    call GETINFO,[],4
    add d2,d0
    ret [d2],8

# The strip opens.
ROW:
    mov d0,d2
    mov (28,a2),d3               # the setting that keeps the strip's cursor: 528 Custom1, 529 Custom2
    add 104,d3                   # 528 -> 632, 529 -> 633
    mov %(row)d,d0
    call READ,[d2,a2],12
    mov d2,d0
    call ALLOC,[],4
    ret [d2,d3],12

# A key changed the value of a row.
SET:
    movhu (10,a3),d3
    mov %(set)d,d0
    call READ,[d2,a2],12
    call CONTROLLER,[],4
    ret [d3],8

# d0 = an event, d3 = a setting. For 632 and 633: log the event with the setting and its value, and return the value.
READ:
    cmp 632,d3
    beq 1f
    cmp 633,d3
    bne 9f
1:  mov d0,d2
    mov d3,d0
    call GETINFO,[],4
    extb d0
    mov d0,a2
    mov d3,d1
    mov a2,a0
    mov d2,d0
    call log_put,[],0
    mov a2,d0
9:  ret [d2,a2],12
