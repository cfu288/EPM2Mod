# RAW Data Edit: the edited JPEG's ImageDescription names the film simulation the RAW is developed with
# (experiments/2026-12-01-raw-edit-film-name/design.md). mkspec.py fills the named fields and assembles this;
# every jump or call target is a linker symbol (--defsym): a numeric target would be assembled unrelocated.
    .text
    .global _start
_start:
RAWNAME:                          # from 0x7E9420CD in play_exif_get_default_raw 0x7E941BC6; a3 = the edit's EXIF work
    call EXIF_PRM,[d2,d3,a2,a3],20     # the replaced call: the source RAW's tags, ImageDescription at +0x5A8 too
    movm [d2,d3,a2,a3],(sp)
    add -8,sp                     # (0,sp) is the return slot of our calls
    movbu (0x405f,a3),d0          # the Picture Mode value the RAW is developed with
    calls RN_FILL                 # the template's ImageDescription = that value's film name, or Olympus's text
    mov %(desc)#x,a0              # copy it into the work area as 8 words
    mov a3,a1
    add 0x5a8,a1
    mov 8,d1
1:  mov (a0),d0
    mov d0,(a1)
    add 4,a0
    add 4,a1
    add -1,d1
    bne 1b
    calls FILMNAME                # FILMNAME: the template back to the selected Picture Mode's name
    add 8,sp
    movm (sp),[d2,d3,a2,a3]
    jmp BACK                      # 0x7E9420D2, after the replaced call

RN_FILL:                          # d0 = a Picture Mode value: FILMNAME from the point after its prm_get, with its
    movm [d2,d3,a2,a3],(sp)       # entry's frame, so its own end (add 12,sp; movm; rets) returns here
    add -12,sp
    jmp FN_PM
