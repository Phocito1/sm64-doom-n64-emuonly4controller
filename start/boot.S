/* Our own start program for the emulator, in place of the console's boot chip program, which belongs to Nintendo and is not included. Only what the program at the beginning
   of the cartridge needs: it is copied to 0xA4000000, gets the registers it expects and is started. The boot chip wants to be asked in four steps, its checksum is a number
   that everybody can look up for this kind of cartridge (6102). WAIT and the square root make
   the start exactly as long as with the console's own program in the same emulator (20,082,874 steps of 187.5 MHz until the cartridge's program begins), because the recorded start of the game needs the same moments. */
#ifndef WAIT
#define WAIT 0
#endif
    .set noreorder
    .set noat
    .set hardfloat
    .globl start
start:
    li    $t0, 0x34000000
    mtc0  $t0, $12
    li    $t0, 0x0006E463
    mtc0  $t0, $16
    lui   $s0, 0xA404           /* the sound chip's processor stands still */
1:  lw    $t0, 0x10($s0)
    andi  $t0, $t0, 1
    beqz  $t0, 1b
    nop
    li    $t0, 0x0A
    sw    $t0, 0x10($s0)
    lui   $s1, 0xA460           /* cartridge: idle */
    li    $t0, 3
    sw    $t0, 0x10($s1)
    lui   $s2, 0xA440           /* picture and sound: off */
    li    $t0, 0x3FF
    sw    $t0, 0x0C($s2)
    sw    $zero, 0x24($s2)
    sw    $zero, 0x10($s2)
    lui   $s2, 0xA450
    sw    $zero, 0x00($s2)
    sw    $zero, 0x04($s2)

    la    $t0, second           /* the boot chip hides this program after the first question, so the rest runs in the memory of the sound chip */
    la    $t1, end
    lui   $t2, 0xA400
    ori   $t2, $t2, 0x1000
2:  lw    $t3, 0($t0)
    addiu $t0, $t0, 4
    sw    $t3, 0($t2)
    bne   $t0, $t1, 2b
    addiu $t2, $t2, 4
    lui   $t2, 0xA400
    ori   $t2, $t2, 0x1000
    jr    $t2
    nop

second:
    lui   $s3, 0xBFC0           /* $s3 + 7FC: the last word of the boot chip's memory, the lowest byte is the command */
    li    $a0, 0x10
    bal   ask
    nop
    lui   $t1, 0xB000           /* how fast the cartridge may be read: its first word says it */
    lw    $t0, 0($t1)
    andi  $t2, $t0, 0xFF
    sw    $t2, 0x14($s1)
    srl   $t2, $t0, 8
    andi  $t2, $t2, 0xFF
    sw    $t2, 0x18($s1)
    srl   $t2, $t0, 16
    andi  $t3, $t2, 0xF
    sw    $t3, 0x1C($s1)
    srl   $t2, $t2, 4
    sw    $t2, 0x20($s1)
    li    $t0, 0x40             /* the first 4 KB of the cartridge without its header */
    lui   $t2, 0xA400
2:  addu  $t3, $t1, $t0
    lw    $t4, 0($t3)
    addu  $t3, $t2, $t0
    addiu $t0, $t0, 4
    slti  $t5, $t0, 0x1000
    bnez  $t5, 2b
    sw    $t4, 0($t3)

    li    $t0, 0xA536           /* the checksum, 48 bits, in the bytes 32 to 37 */
    sw    $t0, 0x7F0($s3)
    lui   $t8, 0xA480
7:  lw    $t9, 0x18($t8)
    andi  $t9, $t9, 3
    bnez  $t9, 7b
    nop
    li    $t0, 0xC0F1D859
    sw    $t0, 0x7F4($s3)
    li    $a0, 0x20
    bal   ask
    nop
4:  lw    $t0, 0x7FC($s3)       /* it has them */
    andi  $t0, $t0, 0x80
    beqz  $t0, 4b
    nop
    li    $a0, 0x40
    bal   ask
    nop
    li    $a0, 0x08             /* started */
    bal   ask
    nop

    mult  $zero, $zero          /* these three only take time, to be exactly as long */
    dmult $zero, $zero
    nop
    li    $t0, WAIT
3:  bgtz  $t0, 3b
    addiu $t0, $t0, -1
    dmtc1 $zero, $f0            /* this one takes an odd number of steps */
    sqrt.d $f0, $f0

    move  $s3, $zero            /* a cartridge, NTSC, switched on, the number of this kind of cartridge */
    li    $s4, 1
    move  $s5, $zero
    li    $s6, 0x3F
    li    $s7, 1
    lui   $sp, 0xA400
    ori   $sp, $sp, 0x1FF0
    lui   $t3, 0xA400
    ori   $t3, $t3, 0x0040
    jr    $t3
    nop

ask:                            /* sets a command bit, waits until the serial port is free */
    lui   $t8, 0xA480
5:  lw    $t9, 0x18($t8)
    andi  $t9, $t9, 3
    bnez  $t9, 5b
    nop                         /* reading the boot chip's memory while the port is busy would break off what it does */
    lw    $t9, 0x7FC($s3)
    or    $t9, $t9, $a0
    sw    $t9, 0x7FC($s3)
6:  lw    $t9, 0x18($t8)
    andi  $t9, $t9, 3
    bnez  $t9, 6b
    nop
    jr    $ra
    nop
end:
