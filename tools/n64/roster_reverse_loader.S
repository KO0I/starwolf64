/* Load the selected crew for Reverse co-op, including direct Versus launches.
 * The co-op campaign owns the Expansion RAM below the model banks.
 * Assemble with -EB -mabi=32 -march=vr4300 and objcopy -j .text -O binary. */
.set noreorder
.set noat
.text
.globl Roster_ReverseLoadOverlay
Roster_ReverseLoadOverlay:
    lui     $t0, 0x8000
    lw      $t1, 0x318($t0)
    lui     $t0, 0x0080
    bne     $t0, $t1, stock
     lui    $t0, 0x8003
    lw      $t1, -0x1cc4($t0)       /* modelReady */
    li      $t0, 0x00ebfbe0         /* menu overlay */
    xor     $t0, $a0, $t0
    beqz    $t0, load
     nop
    bnez    $t1, stock
     nop
load:
    addiu   $sp, $sp, -40
    sw      $ra, 36($sp)
    sw      $s0, 32($sp)
    sw      $s1, 28($sp)
    sw      $s2, 24($sp)
    sw      $s3, 20($sp)
    sw      $s4, 16($sp)
    jal     0x80058b80              /* Load_RomFile */
     move   $s4, $t0                /* zero when sTeamAnim is loaded */
    jal     0x8002db80              /* LoadPaint */
     nop
    li      $s0, 0xb1ffffe0
    lui     $s1, 0x807b
    li      $s2, 0x801ada00         /* sTeamAnim */
    move    $s3, $zero
next:
    lw      $a0, 0($s0)
    lw      $a2, 4($s0)
    jal     0x800033e0              /* Lib_DmaRead */
     move   $a1, $s1
    bnez    $s4, head
     nop
    jal     0x8002da90              /* retail title row for this controller */
     lw     $t0, 0($s1)
    lw      $t1, 4($s1)
    lw      $t2, 8($s1)
    sw      $t0, 0($t3)
    sw      $t1, 4($t3)
    sw      $t2, 8($t3)
head:
    lw      $t0, 12($s1)
    andi    $t1, $s3, 1
    sll     $t1, $t1, 1
    xor     $t1, $t1, $s3
    sll     $t1, $t1, 2
    li      $t2, 0x800ca26c         /* normal and expert player head tables */
    addu    $t1, $t1, $t2
    sw      $t0, 0($t1)
    sw      $t0, 16($t1)
    addiu   $s3, $s3, 1
    addiu   $s0, $s0, 8
    li      $t2, 0x14000
    addu    $s1, $s1, $t2
    sltiu   $t1, $s3, 4
    bnez    $t1, next
     nop
    lui     $t0, 0x8003
    sw      $s3, -0x1cc4($t0)
    lw      $ra, 36($sp)
    lw      $s0, 32($sp)
    lw      $s1, 28($sp)
    lw      $s2, 24($sp)
    lw      $s3, 20($sp)
    lw      $s4, 16($sp)
    jr      $ra
     addiu  $sp, $sp, 40
stock:
    j       0x80058b80
     nop
.org 0x13c
modelReady:
    .word   0
