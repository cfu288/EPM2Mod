# The two messages of RAW Data Edit's box (gen/baking-message/mkspec.py gives the addresses).

.section .progress,"ax"
    jmp PROGRESS                 # was `mov 1364,d0; movhu d0,(40,sp)`: the text of the box, at each step of the bar
    nop

.section .save,"ax"
    jmp SAVE                     # was `mov 1364,d0; movhu d0,(a2)`: the text of the box when the save page opens

.section .fix,"ax"
    jmp M_FIX

.text
PROGRESS:                        # in RawEditProcessCallback: (80,sp) = the page
    movhu (80,sp),d1
    mov T_BAKE,d0
    cmp PAGE_ASK,d1              # 611, 614, 615 make the preview; 618, 619 save
    bcs 1f
    mov T_OUT,d0
1:  call TEXT,[d2],8
    movhu d0,(40,sp)
    jmp PROGRESS_BACK

SAVE:
    mov T_OUT,d0
    call TEXT,[d2],8
    movhu d0,(a2)
    jmp SAVE_BACK

# TEXT(d0 = one of our texts) -> d0: that text, or Olympus's with the row Off
TEXT:
    mov d0,d2
    mov SETTING,d0
    call GETINFO,[],4
    cmp OFF,d0
    mov d2,d0
    bne 1f
    mov T_BUSY,d0
1:  ret [d2],8

# myset-log-2's M_FIX with myset-button-2's FIX, which was in the middle of the item table's new place
M_FIX:
    movbu (0xbe4fd0b8),d0
    cmp 0,d0
    bne 1f
    mov 2820,d0
    call MLOG,[d2,d3,a2,a3],20
1:  call FIX_GET,[],4
    mov (a0),a1
    jmp FIXA
