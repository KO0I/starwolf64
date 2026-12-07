/* US 1.1 Load_SceneFiles overlay-load call. The original overlay is always loaded.
 * The menu comes in before the title and again when returning from gameplay.
 * On each menu load, install that cartridge's four selected rigs in Expansion RAM.
 * Rebuild the adjacent binary with the libdragon toolchain:
 * mips64-elf-as -EB -mabi=32 -march=vr4300 -o /tmp/roster_loader.o tools/n64/roster_loader.S
 * mips64-elf-objcopy -j .text -O binary /tmp/roster_loader.o tools/n64/roster_loader.bin
 */
.set noreorder
.set noat
.text
.globl Roster_LoadOverlay
Roster_LoadOverlay:
    li      $t0, 0x00ebfbe0
    bne     $a0, $t0, stock
     lui    $t0, 0x8000
    lw      $t1, 0x318($t0)
    lui     $t0, 0x0080
    bne     $t0, $t1, stock
     nop
    addiu   $sp, $sp, -40
    sw      $ra, 36($sp)
    sw      $s0, 32($sp)
    sw      $s1, 28($sp)
    sw      $s2, 24($sp)
    sw      $s3, 20($sp)
    jal     0x80058b80              /* Load_RomFile */
     nop
    li      $s0, 0xb1ffffe0         /* Four (PI offset, byte count) pairs */
    li      $s1, 0x807b0000
    li      $s2, 0x801ada00         /* sTeamAnim: run / idle / skeleton */
    move    $s3, $zero
next:
    lw      $a0, 0($s0)
    lw      $a2, 4($s0)
    jal     0x800033e0              /* Lib_DmaRead */
     move   $a1, $s1
    lw      $t0, 0($s1)
    lw      $t1, 4($s1)
    lw      $t2, 8($s1)
    sw      $t0, 0($s2)
    sw      $t1, 4($s2)
    sw      $t2, 8($s2)
    lw      $t0, 12($s1)
    /* Faces are stored in Fox, Falco, Slippy, Peppy order. */
    sltiu   $t1, $s3, 2
    xori    $t1, $t1, 1
    xor     $t1, $t1, $s3
    sll     $t1, $t1, 2
    li      $t2, 0x800ca26c
    addu    $t1, $t1, $t2
    sw      $t0, 0($t1)
    sw      $t0, 16($t1)
    addiu   $s3, $s3, 1
    addiu   $s2, $s2, 12
    addiu   $s0, $s0, 8
    li      $t2, 0x14000
    addu    $s1, $s1, $t2
    sltiu   $t1, $s3, 4
    bnez    $t1, next
     nop
    lw      $ra, 36($sp)
    lw      $s0, 32($sp)
    lw      $s1, 28($sp)
    lw      $s2, 24($sp)
    lw      $s3, 20($sp)
    jr      $ra
     addiu  $sp, $sp, 40
stock:
    j       0x80058b80
     nop
