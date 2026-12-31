# The date of a RAW in the corner of its photo, and the sizes of the two new ratios. All of it is in segment 2.

.section .size,"ax"
    call SIZE_TEXT,[d2,a2,a3],16

.text 0                          # the places of T11 to T15
# The two spare codes of the camera's size tables, 7 and 8, become 21:9 and 65:24: the widths of 16:9, and heights that are multiples of 8.
# The rows stay after a development, because the camera crops the preview later. No other menu offers the codes. a3 = the take
CROP:
    mov SHARES,a2
    mov WIDTH_ROWS,a0
1:  mov WIDTHS_16_9,a1
    mov 20,d3
2:  movhu (a1),d0                # write the data cache and the memory
    movhu d0,(a0)
    movhu d0,(0x40000000,a0)
    movhu (a2),d1
    mulu d1,d0
    lsr 16,d0
    add 4,d0
    and -8,d0
    movhu d0,(HEIGHT_ROWS-WIDTH_ROWS,a0)
    movhu d0,(HEIGHT_ROWS-WIDTH_ROWS+0x40000000,a0)
    add 2,a0
    add 2,a1
    add -1,d3
    bne 2b
    add 2,a2
    cmp SHARES+4,a2
    bne 1b
    mov SOURCE_WIDTHS,a0         # the sizes of the whole picture
    mov %(source_widths)#x,d0
    mov d0,(a0)
    mov d0,(0x40000000,a0)
    mov %(source_heights)#x,d0
    mov d0,(SOURCE_HEIGHTS-SOURCE_WIDTHS,a0)
    mov d0,(SOURCE_HEIGHTS-SOURCE_WIDTHS+0x40000000,a0)
    movbu (0x4086,a3),d3         # the aspect ratio of this development
    cmp 7,d3
    bcs 9f
    cmp 8,d3
    bhi 9f
    mov d3,d1
    movhu (HEIGHT_ROWS+40),d0
    cmp 8,d3
    beq 3f
    movhu (HEIGHT_ROWS),d0
3:  mov d0,a0
    mov %(crop)d,d0
    call LOG,[],0
9:  ret [d2,d3,a2],16

# The text of the Aspect row: d0 = the ratio, d1 = the setting of the JPEG size; the width goes to a0 and the height to a1. Olympus's table
# has only its own five ratios. 21:9 and 65:24 are as wide as 16:9.
SIZE_TEXT:
    mov a0,a2
    mov a1,a3
    clr d2                       # 0 = a ratio of Olympus
    cmp 7,d0
    bcs 1f
    cmp 8,d0
    bhi 1f
    add d0,d0
    mov SHARES-14,a0
    movhu (d0,a0),d2
    mov 3,d0
    mov a2,a0
1:  call SIZE_OF,[d2,d3,a2,a3],28
    cmp 0,d2
    beq 2f
    movhu (a2),d0
    mulu d2,d0
    lsr 16,d0
    add 4,d0
    and -8,d0
    movhu d0,(a3)
2:  ret [d2,a2,a3],16
.balign 2
SHARES: .short %(shares)s
%(fixed)s

.text 1                          # the places of m01 to m08, behind BARS and the code of develop.s there
.balign 4
%(data)s

.text 2                          # the places of n13 to n25
.equ WHOLE, 4608 | 3456 << 16
.equ MARGIN, 200                 # pixels to the right of the digits and below them
# Draw the date in the lower right corner of the crop. a0 = the request, a1 = the state with the address of the picture (Y Cb Y Cr)
STAMP:
    mov 1,d2                     # why there is no date: another size of the picture, or none
    mov (36,a1),d3
    mov (80,a0),d0
SIZED:
    cmp WHOLE,d0
    bne 8f
    cmp 0,d3
    beq 8f
    call TAKE_BLOCK,[],4
    inc d2                       # or no memory
    mov a0,a3
    cmp 0,a3
    beq 8f
    mov (TAKE_AT),a2
    movbu (0x4086,a2),d0
    clr d1
    call HEIGHT_OF,[],0
    exthu d0
    lsr 1,d0
    add 3456/2-MARGIN-%(high)d-%(edge)d,d0
    mov 9216,d1
    mulu d1,d0
    add d0,d3
    movbu (0x4086,a2),d0
    clr d1
    call WIDTH_OF,[],0
    exthu d0                     # half the width, 2 bytes for each pixel
    add %(left)d,d0
    add d0,d3                    # d3 = the first pixel of the area
    mov d3,a0
    clr d1
    mov %(date)d,d0
    call LOG,[],0
    mov a2,a1
    add 0x905,a1                 # "2026:12:31 ..." from the RAW
    movbu (VALUES+27),d0
    asl 3,d0
    add ORDERS,d0
    mov d0,a2
    mov a3,a0
    calls DATE_INIT
    clr d2
1:  mov a3,a0
    mov d3,a1
    mov d2,d0
    calls DATE_LINE
    add 9216,d3
    inc d2
    cmp %(lines)d,d2
    bne 1b
    mov a3,a0
    call GIVE_BLOCK,[],4
    mov 3,d2                     # the date is ready
8:  mov d2,d1
    mov d3,a0
    mov %(date)d,d0
    call LOG,[],0
    ret [d2,d3,a2,a3],24

# The date of the RAW as light on the photo, as a film camera burns it in: the light of a pixel depends on its distance to the nearest bar of
# the digits, is added in linear light, and is clipped (film.py in experiments/2026-12-31-raw-edit-aspect-date/scripts is the target).
# The work area is one 16 KB block of Olympus's pool, a3 in all routines:
.equ LIN, 0                      # 256 x 16 bits: the linear light of a code, 0 to 8191
.equ LIGHT, 512                  # 257 x 8 bytes: the light in red, green and blue at a distance in quarters of a pixel
.equ CODES, LIGHT+257*8          # 8192 bytes: the code of a linear light
.equ LINE, CODES+8192            # 900 x 16 bits: the squared distance of each pixel of a line
.equ BARLIST, LINE+1800          # 8 bytes for each bar: x, y, width, height in quarters of a pixel; then a word of -1
# The area is 900 x 224 pixels: 64 pixels around the digits, which are 96 high.
.equ PITCH, 407                  # from one digit to the next, quarters of a pixel
.equ TALL, 384

# a0 = the work area, a1 = the date "2026:12:31", a2 = eight bytes: which characters of it to draw
DATE_INIT:
    movm [d2,d3,a2,a3],(sp)
    add -16,sp
    mov a0,a3
    mov a1,(4,sp)
    clr d2                       # LIN: a cubic, and a line for the darkest codes
1:  mov %(cubic3)d,d0
    mul d2,d0
    asr 8,d0
    add %(cubic2)d,d0
    mul d2,d0
    asr 8,d0
    add %(cubic1)d,d0
    mul d2,d0
    asr 8,d0
    mov 318,d1
    mul d2,d1
    asr 7,d1
    cmp d1,d0
    bge 2f
    mov d1,d0
2:  movhu d0,(a0)
    add 2,a0
    inc d2
    cmp 256,d2
    bne 1b
    clr d2                       # LIGHT, from the square roots in steps of 2 pixels
3:  mov 3,d3
    mov d2,d0
    lsr 3,d0
    mov d0,d1
    add d0,d0
    add d1,d0
    add ROOTS,d0
    mov d0,a1
4:  mov d2,d1
    and 7,d1
    movbu (a1),d0
    mov d0,(8,sp)
    movbu (3,a1),d0
    mul d1,d0
    mov d0,(12,sp)
    mov 8,d0
    sub d1,d0
    mov (8,sp),d1
    mul d1,d0
    mov (12,sp),d1
    add d1,d0
    lsr 3,d0
    mul d0,d0
    lsr 3,d0
    movhu d0,(a0)
    add 2,a0
    inc a1
    add -1,d3
    bne 4b
    add 2,a0
    inc d2
    cmp 256,d2
    bne 3b
    clr d0                       # and nothing at 64 pixels
    mov d0,(a0)
    inc4 a0
    mov d0,(a0)
    inc4 a0
    clr d2                       # CODES: d2 = the light, d3 = its code
    clr d3
    mov a3,a1
    add 2,a1
5:  cmp 255,d3
    beq 6f
    movhu (a1),d0
    cmp d2,d0
    bgt 6f
    inc d3
    add 2,a1
6:  movbu d3,(a0)
    inc a0
    inc d2
    cmp 8192,d2
    bne 5b
    add 1800,a0                  # BARLIST
    clr d3                       # where the digit starts
7:  movbu (a2),d0
    inc a2
    mov (4,sp),a1
    movbu (d0,a1),d1
    add -48,d1
    cmp 9,d1
    bhi 0f                       # the ":" stands for a blank
    cmp 0,d1
    bne 8f
    cmp 5,d0                     # no 0 in front of a month or a day
    beq 0f
    cmp 8,d0
    beq 0f
8:  mov SEGMENTS,a1
    movbu (d1,a1),d2
    mov STROKES,a1
9:  btst 1,d2
    beq 2f
    movbu (a1),d0
    asl2 d0
    add d3,d0
    movhu d0,(a0)
    movbu (1,a1),d0
    asl2 d0
    movhu d0,(2,a0)
    movbu (2,a1),d0
    asl2 d0
    movhu d0,(4,a0)
    movbu (3,a1),d0
    asl2 d0
    movhu d0,(6,a0)
    add 8,a0
2:  inc4 a1
    lsr 1,d2
    cmp 0,d2
    bne 9b
0:  add PITCH,d3
    cmp 8*PITCH,d3
    bne 7b
    mov -1,d0
    mov d0,(a0)
    add 16,sp
    movm (sp),[d2,d3,a2,a3]
    rets

# One line. a0 = the work area, a1 = its first pixel in the picture (Y Cb Y Cr), d0 = the line, 0 to 223
.equ F_PIC, 4                    # a call writes its return address to 0
.equ F_Y, 8                      # the line in quarters of a pixel, 0 = the top of the digits
.equ F_ROW, 12                    # the squared distance to the bar in lines
.equ F_WIDE, 16
.equ F_R, 20                     # what the color adds to the brightness for red, green and blue
.equ F_G, 24
.equ F_B, 28
.equ F_CR, 32                    # the new color, in place
.equ F_SAVE, 36
DATE_LINE:
    movm [d2,d3,a2,a3],(sp)
    add -40,sp
    mov a0,a3
    mov a1,(F_PIC,sp)
    add -64,d0
    asl2 d0
    mov d0,(F_Y,sp)
    add LINE,a0
    mov -1,d0
    mov 450,d1
1:  mov d0,(a0)
    inc4 a0
    add -1,d1
    bne 1b
    mov a0,a2                    # BARLIST
2:  mov (a2),d0
    cmp -1,d0
    beq 9f
    movhu (2,a2),d1              # the nearest point of the bar: its line d1
    mov (F_Y,sp),d0
    cmp d1,d0
    ble 3f
    movhu (6,a2),d2
    add d2,d1
    cmp d1,d0
    bge 3f
    mov d0,d1
3:  sub d1,d0
    mov d0,d2
    bge 4f
    not d2
    inc d2
4:  cmp 255,d2
    bgt 8f
    mul d0,d0
    mov d0,(F_ROW,sp)
    mov TALL,d0                  # the slant
    sub d1,d0
    mov 18,d1
    mul d1,d0
    asr 8,d0
    movhu (a2),d1
    add d1,d0
    inc d0                       # the first pixel that is less than 64 pixels from it, and how far it is, in quarters
    mov d0,d1
    add 3,d0
    and -4,d0
    mov d0,d3
    sub d1,d3
    add -255,d3
    lsr 1,d0
    add LINE,d0
    add a3,d0
    mov d0,a0
    movhu (4,a2),d1
    mov d1,(F_WIDE,sp)
5:  mov d3,d0
    cmp 0,d0
    ble 6f
    mov (F_WIDE,sp),d1
    sub d1,d0
    bge 6f
    clr d0
6:  cmp 255,d0
    bgt 8f
    mul d0,d0
    mov (F_ROW,sp),d1
    add d1,d0
    movhu (a0),d1
    cmp d1,d0
    bcc 7f
    movhu d0,(a0)
7:  add 2,a0
    add 4,d3
    bra 5b
8:  add 8,a2
    bra 2b

9:  mov a3,a2
    add LINE,a2
    mov 255,d3                   # d3 = the distance; from one pixel to the next it changes by 4 at most, so one step of Newton is enough
1:  movhu (a2),d0
    movhu (2,a2),d1
    cmp d1,d0
    bcs 2f
    mov d1,d0
2:  cmp 255*255,d0
    bcs 3f
    mov 255,d3
    mov (F_PIC,sp),a0
    inc4 a2
    bra 8f
3:  mov (F_PIC,sp),a0
    mov (a0),d2
    mov d2,(F_SAVE,sp)
    mov d2,d0
    lsr 24,d0
    add -128,d0                  # Cr
    mov 359,d1
    mul d0,d1
    asr 8,d1
    mov d1,(F_R,sp)
    mov -183,d1
    mul d1,d0
    lsr 8,d2
    extbu d2
    add -128,d2                  # Cb
    mov -88,d1
    mul d2,d1
    add d1,d0
    asr 8,d0
    mov d0,(F_G,sp)
    mov 454,d1
    mul d1,d2
    asr 8,d2
    mov d2,(F_B,sp)
    mov (F_SAVE,sp),d2
    extbu d2
    call PIXEL,[d2],8
    mov d0,(F_ROW,sp)            # free here
    mov (F_SAVE,sp),d2
    lsr 16,d2
    extbu d2
    mov (F_CR,sp),d0
    mov d0,(F_WIDE,sp)
    call PIXEL,[d2],8
    asl 16,d0
    mov (F_ROW,sp),d1
    or d1,d0
    mov (F_WIDE,sp),d1
    or d1,d0
    mov (F_PIC,sp),a0
    mov d0,(a0)
8:  inc4 a0
    mov a0,(F_PIC,sp)
    mov a3,d0
    add LINE+1800,d0
    cmp a2,d0
    bne 1b
    add 40,sp
    movm (sp),[d2,d3,a2,a3]
    rets

# d0 = the new code of the color at \from, with the light at \light of a1
.macro CHANNEL from, light
    mov (8+\from,sp),d0
    add d2,d0
    bge 1f
    clr d0
1:  cmp 255,d0
    ble 2f
    mov 255,d0
2:  add d0,d0
    mov d0,a0
    add a3,a0
    movhu (a0),d0
    movhu (\light,a1),d1
    add d1,d0
    cmp 8191,d0
    ble 3f
    mov 8191,d0
3:  mov d0,a0
    add a3,a0
    movbu (CODES,a0),d0
.endm

# d2 = the brightness of a pixel, a2 = its squared distance, d3 = the distance of the last pixel: d0 = the new brightness, F_CR = the new
# color. Moves a2 on. The frame of DATE_LINE is 8 bytes higher.
PIXEL:                           # (4,sp) = d2, which the call saves
    movhu (a2),d0
    add 2,a2
    clr d1
    mov d1,mdr
    divu d3,d0
    add d3,d0
    inc d0
    lsr 1,d0
    mov d0,d3
    asl 3,d0
    add LIGHT,d0
    add a3,d0
    mov d0,a1
    CHANNEL F_G, 2
    mov 150,d1
    mul d1,d0
    mov d0,(8+F_CR,sp)
    CHANNEL F_R, 0
    movbu d0,(8+F_CR+3,sp)       # the sum of green is less than 24 bits
    mov 77,d1
    mul d1,d0
    mov (8+F_CR,sp),d1
    and 0xFFFFFF,d1
    add d1,d0
    mov d0,(0,sp)
    CHANNEL F_B, 4
    mov d0,d2
    mov 29,d1
    mul d1,d0
    mov (0,sp),d1
    add d1,d0
    add 128,d0
    lsr 8,d0
    mov (4,sp),d1                # light never makes a pixel darker: without this the rounding draws a faint outline in a flat sky
    cmp d1,d0
    bge 4f
    mov d1,d0
4:  mov d0,(0,sp)                # the new brightness
    sub d0,d2
    mov 144,d1
    mul d1,d2
    add 128*256+128,d2
    and 0xFF00,d2
    movbu (8+F_CR+3,sp),d1
    sub d0,d1
    mov 182,d0
    mul d0,d1
    add 128*256+128,d1
    and 0xFF00,d1
    asl 16,d1
    or d1,d2
    mov d2,(8+F_CR,sp)
    mov (0,sp),d0
    ret [d2],8
DATE_END:
.balign 4
%(date_data)s
