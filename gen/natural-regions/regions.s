# A film simulation of a look pack keeps Natural's 12-region table when byte 161 of its record is not 0
# (gen/natural-regions/mkspec.py).

.section .site,"ax"              # OFFCASE of stock-films-structure, the case of every film simulation
    jmp CASE

.section .case,"ax"
# In the worker 0x7E56E495 of the table's selector: d3 = the art code less 8, a3 = Natural's descriptor for sRGB, d0, d1, (sp) and
# (24,sp) = what the worker's default case reads. The return takes d2, d3, a2 and a3 from the stack.
CASE:
    movm [other],(sp)            # d0, d1 and mdr: the worker returns with retf, which goes to mdr, and a call changes it
    add -12,sp                   # a call writes its return address to (sp)
    mov d3,d0
    add 8,d0
    call HAS_TABLE,[],0
    mov d0,d3
    mov d3,a0
    mov %(event)d,d0
    call log_put,[],0
    add 12,sp
    movm (sp),[other]
    cmp 0,d3
    bne 1f
    jmp OFF
1:  mov a3,a0
    jmp DEFAULT                  # Natural's descriptor, for sRGB or Adobe RGB
CODES:
    .byte %(codes)s, 0

.section .has,"ax"
# d0 = an art code: d0 = not 0 when it is a film simulation that keeps Natural's table, else 0. d1 = the code. Changes a0 and a1.
# For other features: call HAS_TABLE,[],0
HAS_TABLE:
    mov d0,d1
    mov CODES,a0
    mov FLAGS,a1
1:  movbu (a0),d0
    cmp 0,d0
    beq 3f
    cmp d0,d1
    beq 2f
    inc a0
    add %(block)d,a1
    bra 1b
2:  asl2 d0                      # the loader keeps the flag of an entry that goes back to its Olympus filter, but not the entry's
    mov SAT_HIGH,a0              # handlers: bits 16 to 23 of the saturation handler are 0x56 for the filter
    movbu (d0,a0),d0
    cmp 0x60,d0
    mov 0,d0
    bcs 3f
    movbu (a1),d0
3:  retf [],0
OFF:
    mov OFFDESC,a0
    retf [d2,d3,a2,a3],20
