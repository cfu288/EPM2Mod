# Saturation of the RAW Data Edit slots Custom1 and Custom2 (gen/raw-edit-saturation/mkspec.py fills the named fields).
# The value of Custom1 is setting 37 (tag 0x8461), of Custom2 setting 583 (tag 0x8A51), -2 to +2 as a signed byte.
# The strip's four hooks come here; each routine runs the one of Sharpness (gen/raw-edit-sharpness/sharp.s) as well.

.section .use,"ax"
    call USE,[d2,d3],12          # was `mov d3,a0; movhu (a0),d0; mov a3,a0; call LOADER`: d3 = where the slot is, a3 = the take
    nop
    nop
    nop

.section .current,"ax"
    call CURRENT,[d2,d3],12      # was `call GETTAG,[d2,d3],12`: d0, a0, d1 = the saturation of the Picture Mode in use, a3 = the take

.section .check,"ax"
    call CHECK,[d2,d3],12        # was `call GETINFO,[],4`: d0 = 524 or 525, the slot's white balance in kelvin

.section .row,"ax"
    call ROW,[d2,d3],12          # was `call ALLOC,[],4`: d0 = the size, a2 = the new strip page

.section .set,"ax"
    call SET,[d3],8              # was `call CONTROLLER,[],4`: a3 = the row whose value a key just changed

.section .gain,"ax"
    jmp GAIN                     # was `movhu (a3),d2; movhu (2,a3),d0`: a3 = the saturation gains of this development

.section .bracket,"ax"
    jmp BRACKET                  # was `movhu (6,a1),d0; movhu d0,(0x405C,a0)`: a1 = an entry of a bracket, a0 = the take
    nop
    nop

.section .found,"ax"
    beq FOUND                    # was `beq NONE`: the record is found, a0. FOUND is the `retf` behind the next hook

.section .none,"ax"
    jmp VALUES                   # was `cmp 0,a1; bne FOUND; mov a1,a0`: d0 = a setting that has no record

.section .text,"ax"
# After Olympus's loader of the slot's values and Sharpness: add the slot's saturation. The loader leaves 0 there for a
# film simulation, and the Picture Mode's own saturation for a normal Picture Mode. At 0 nothing changes.
USE:
    call SHARP_USE,[d2,d3],12
    mov d3,a0
    movhu (a0),d0                # 1 Custom1; every other value is Custom2, as in the loader
    mov 37,d3
    cmp 1,d0
    beq 1f
    mov 583,d3
1:  mov %(use)d,d0
    call READ,[d2,a2],12
    movbu (0x405F,a3),d1         # the Picture Mode of this development
    cmp 5,d1
    beq 2f                       # Monotone has no saturation in Olympus's menus: it stays as it is
    movhu (0x405C,a3),d1         # the saturation of this development
    add d0,d1
    movhu d1,(0x405C,a3)
2:  ret [d2,d3],12

# A development with [Current], and each one of the row ART BKT. ART BKT changes the Picture Mode and not the saturation, so
# an ART entry got that of the Picture Mode in use. The stage ignored it. Now that GAIN uses it, an ART entry gets 0.
CURRENT:
    call GETTAG,[d2,d3],12
    movbu (0x405F,a3),d1         # the Picture Mode of this development; from 100 on it is an ART entry
    cmp 100,d1
    bcs 1f
    clr d0
1:  ret [d2,d3],12

# The change check only compares the kelvin value, a multiple of 50. Sharpness adds -2 to +2 to it. Five times the
# saturation gives each pair of values its own number.
CHECK:
    mov 37,d3
    cmp 524,d0
    beq 1f
    mov 583,d3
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

# The strip opens.
ROW:
    mov d0,d2
    mov (28,a2),d0               # the setting that keeps the strip's cursor: 528 Custom1, 529 Custom2
    mov 37,d3
    cmp 528,d0
    beq 1f
    mov 583,d3
1:  mov %(row)d,d0
    call READ,[d2,a2],12
    mov d2,d0
    call SHARP_ROW,[d2,d3],12
    ret [d2,d3],12

# A key changed the value of a row.
SET:
    movhu (10,a3),d3
    mov %(set)d,d0
    call READ,[d2,a2],12
    call SHARP_SET,[d3],8
    ret [d3],8

# d0 = an event, d3 = a setting. For 37 and 583: log the event with the setting and its value, and return the value.
READ:
    cmp 37,d3
    beq 1f
    cmp 583,d3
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

.section .early,"ax"
# Olympus's saturation stage has just chosen the two gains (a3). It uses the saturation (24,sp) only for a normal Picture
# Mode: there a3 is in Olympus's table and the saturation is in it already. An ART entry, which is a film simulation or a
# filter of Olympus, has gains of its own, or the middle of that table when its place in the stage's jump table (a2) is
# NO_GAINS. Both ignore the saturation. Here they get Olympus's step, a tenth of the gain.
# mulqu and not mulu: the stage returns with retf, which needs mdr. d1 is free here.
GAIN:
    movhu (a3),d2
    movhu (2,a3),d0
    movbu (24,sp),d1
    extb d1
    cmp 0,d1
    beq 2f
    cmp NO_GAINS,a2
    beq 1f
    cmp PAIRS,a3
    bcs 1f
    cmp PAIRS_END,a3
    bcs 2f
1:  add 10,d1
    mulqu 205,d1                 # 205 / 2048 = 0.1001
    mulqu d1,d2
    lsr 11,d2
    mulqu d1,d0
    lsr 11,d0
2:  jmp GAIN_BACK

# ART BKT while shooting gives each ART entry the saturation of the Picture Mode in use too: 0, as in CURRENT. d2 is free
# here.
BRACKET:
    movhu (6,a1),d0
    movbu (0x405F,a0),d2         # the Picture Mode of this entry; from 100 on it is an ART entry
    cmp 100,d2
    bcs 1f
    clr d0
1:  movhu d0,(0x405C,a0)
    jmp BRACKET_BACK

# Olympus's table of the values that a setting can take has no free record. 37 and 583 use the record of 632: -2 to +2.
# Only a setting without a record comes here, so that the lookups of the start take the time that they always took.
VALUES:
    mov 0,a0
    cmp 37,d0
    beq 1f
    cmp 583,d0
    bne 2f
1:  mov RECORD_632,a0
2:  retf [],0
