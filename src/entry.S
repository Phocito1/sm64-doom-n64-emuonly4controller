/* Called by the loader on the main game thread, $a0 = struct Header *. Takes that thread's whole stack and clears our variables. */
    .set noreorder
    .section .text.entry, "ax"
    .globl entry
entry:
    lui   $sp, %hi(gThread5Stack + 0x2000 - 32)
    addiu $sp, $sp, %lo(gThread5Stack + 0x2000 - 32)
    lui   $t0, %hi(bss_start)
    addiu $t0, $t0, %lo(bss_start)
    lui   $t1, %hi(bss_end)
    addiu $t1, $t1, %lo(bss_end)
1:  sd    $zero, 0($t0)
    addiu $t0, $t0, 8
    bne   $t0, $t1, 1b
    nop
    j     boot
    nop
