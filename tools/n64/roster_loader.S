/* US 1.1 Load_SceneFiles overlay-load call. The original overlay is always loaded.
 * The menu comes in before the title and again when returning from gameplay.
 * On each menu load, install that cartridge's four selected rigs in Expansion RAM.
 * Rebuild the adjacent binary with the libdragon toolchain:
 * mips64-elf-as -EB -mabi=32 -march=vr4300 -o /tmp/roster_loader.o tools/n64/roster_loader.S
 * mips64-elf-objcopy -j .text -O binary /tmp/roster_loader.o tools/n64/roster_loader.bin
 * mips64-elf-objcopy -j .dialogue -O binary /tmp/roster_loader.o tools/n64/roster_dialogue.bin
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
    lui     $a0, 0x01ff             /* Selected text bank in ROM */
    lui     $a1, 0x807a
    jal     0x8002dbe0              /* LoadDialogueAndPaint */
     ori    $a2, $zero, 0x8000
    lui     $t0, 0x8003
    lui     $t1, 0xa07a             /* Execute fresh DMA'd code through KSEG1. */
    sw      $t1, -0x1cc4($t0)       /* dialogueEntry, 0x8002e33c */
    li      $s0, 0xb1ffffe0         /* Four (PI offset, byte count) pairs */
    li      $s1, 0x807b0000
    li      $s2, 0x801ada00         /* sTeamAnim: run / idle / skeleton */
    move    $s3, $zero
next:
    lw      $a0, 0($s0)
    lw      $a2, 4($s0)
    jal     0x800033e0              /* Lib_DmaRead */
     move   $a1, $s1
    jal     0x8002da90              /* retail title row for this controller */
     lw     $t0, 0($s1)
    lw      $t1, 4($s1)
    lw      $t2, 8($s1)
    sw      $t0, 0($t3)
    sw      $t1, 4($t3)
    sw      $t2, 8($t3)
    lw      $t0, 12($s1)
    /* Faces are stored in Fox, Falco, Slippy, Peppy order. */
    andi    $t1, $s3, 1
    sll     $t1, $t1, 1
    xor     $t1, $t1, $s3
    sll     $t1, $t1, 2
    li      $t2, 0x800ca26c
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

/* Patched into US v1.1 Message_IdFromPtr, after its original lui v0,0x8018.
 * The stock entry also works before the menu loads or without Expansion RAM. */
.org 0x110
Roster_MessageEntry:
    lui     $t0, 0x8003
    lw      $t1, -0x1cc4($t0)
    beqz    $t1, messageStock
     nop
    jr      $t1
     nop
messageStock:
    j       0x800c2898
     addiu  $v0, $v0, 0x5cbc
.org 0x13c
dialogueEntry:
    .word   0

/* Called only after the bank has loaded. gRadioMsg is set by gameplay, title
 * and map callers before each reverse lookup. Keep the canonical lookup key
 * for voice/priority handling while the caption advances through selected text. */
.section .dialogue,"ax"
    srl     $t1, $a0, 16
    ori     $t2, $zero, 0x807a
    bne     $t1, $t2, findActive
     lui    $t0, 0x8018
    b       lookup
     lw     $a0, -4($a0)            /* Original key of an already displayed caption */
findActive:
    lw      $t1, -0x7cf8($t0)       /* gRadioMsg */
    bne     $t1, $a0, lookup
     lui    $t2, 0x807a
    addiu   $t2, $t2, 0x100         /* (original pointer, selected pointer) pairs */
scan:
    lw      $t1, 0($t2)
    beqz    $t1, lookup
     lw     $t3, 4($t2)
    beq     $t1, $a0, match
     addiu  $t2, $t2, 8
    b       scan
     nop
match:
    lw      $t1, -4($t3)            /* Zero selects the original text. */
    beqz    $t1, lookup
     nop
    sw      $t3, -0x7cf8($t0)
lookup:
    li      $t0, 0x800c2898         /* Return from uncached KSEG1 to the stock code. */
    jr      $t0
     addiu  $v0, $v0, 0x5cbc
