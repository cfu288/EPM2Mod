# adj.s: a trampoline for the boot lab (adjrun.mjs). It runs the ADJ handlers of PTP op 0x902B sub-op 15 (shell line)
# and op 0x902A sub-op 47 (read the captured console text) as the ADJ dispatchers call them, from the S_SHELL task
# (the lab jumps here from the entry of the console's RX-status read 0x7e44b0da, a `call ...,[],0` callee).
        .am33_2
        .text
        .global _start
_start:
        mov     mdr,d0
        mov     0x00015ffc,a1
        mov     d0,(a1)  # the RX-status read's return address
        mov     0x00015000,a0  # request 1: sub-op 15
        call    adj_shell,[d2,d3,a2,a3],28
        mov     0x00015200,a0  # request 2: sub-op 47
        call    adj_readback,[d2,d3,a2],16
        mov     0x00015ffc,a1
        mov     (a1),d0
        mov     d0,mdr
        clr     d0
        retf    [],0
# link: ld -Ttext=0x00014000 --defsym adj_shell=0x7f08433a --defsym adj_readback=0x7f083cbc
