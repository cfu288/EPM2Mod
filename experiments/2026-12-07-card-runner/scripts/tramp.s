# tramp.s: the lab calls the runner's CHECK from the S_SHELL task (checklab.mjs jumps here from the entry of the
# console's RX-status read 0x7e44b0da, a `call ...,[],0` callee). Research code.
        .am33_2
        .text
_start:
        mov     mdr,d0
        mov     0x00015ffc,a1
        mov     d0,(a1)
        mov     0x00015100,a0
        mov     0x00015ff0,a1
        mov     (a1),d0
        call    check,[d2,d3,a2,a3],32
        mov     0x00015fe0,a1
        mov     d0,(a1)
        mov     d1,(4,a1)
        mov     a0,(8,a1)
done:
        mov     0x00015ffc,a1
        mov     (a1),d0
        mov     d0,mdr
        clr     d0
        retf    [],0
