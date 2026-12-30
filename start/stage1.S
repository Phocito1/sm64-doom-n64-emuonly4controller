# Stage 1. Written halfword by halfword, one per game frame, with controller words (tools/start.py). Position independent, changes only t registers.
# Drives the serial interface directly: starts a read of all controllers, waits, takes 4 bytes from the sticks of pads 1 and 2, and stores them uncached from the top down.
# So the loader arrives backwards, and the address itself tells when it is complete. The game has left the "read buttons" command in the PIF.
    .set noreorder
    .set noat
    .globl stage1
stage1:
    lui   $t0, 0xA480               # serial interface
    lui   $t1, 0xA036
    addiu $t1, $t1, 0x7050          # __osContPifRam: per pad FF010401, then buttons << 16 | stick
    lui   $t2, 0x1FC0
    ori   $t2, $t2, 0x07C0          # PIF RAM
    lui   $t3, 0xA01D
    addiu $t3, $t3, -0x2000         # end of the loader: 0xA01CE000, the end of the game's scratch buffer for unpacking
1:  sw    $t1, 0x00($t0)            # SI_DRAM_ADDR (only the low 24 bits count)
    sw    $t2, 0x04($t0)            # SI_PIF_AD_RD64B: talk to the controllers, then 64 bytes to memory
2:  lw    $t4, 0x18($t0)            # SI_STATUS: DMA busy, IO busy
    andi  $t4, $t4, 3
    bnez  $t4, 2b
    lhu   $t5, 0x06($t1)
    lhu   $t6, 0x0E($t1)
    addiu $t3, $t3, -4
    sh    $t5, 0($t3)
    andi  $t4, $t3, 0x3FF           # 1 KB
    bnez  $t4, 1b
    sh    $t6, 2($t3)
    jr    $t3
    nop
