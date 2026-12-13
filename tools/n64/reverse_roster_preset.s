# Replacement for the shipped Reverse co-op module's 268-byte preset routine.
# gCoopPilotColors and gCoopPilotIds immediately precede the 12-byte CPIL record.
.set noreorder
.set noat
.text
.globl ReverseRoster_ApplyPreset
ReverseRoster_ApplyPreset:
    lui     $t0, 0x807b
    addiu   $t0, $t0, -28736
    lw      $t1, 0($t0)
    lui     $a0, 0x4350
    ori     $a0, $a0, 0x494c
    xor     $t1, $t1, $a0
    lw      $a0, 4($t0)
    xori    $a0, $a0, 1
    or      $t1, $t1, $a0      # nonzero if signature or version is invalid
    move    $t2, $zero
    move    $t3, $zero         # reserve all selected base hues first
    li      $t4, 1
    li      $t5, 4
1:  addu    $a0, $t0, $t2
    lbu     $a1, 8($a0)
    sltiu   $a2, $a1, 7
    beqzl   $a2, 3f
     move   $a1, $t2
    bnezl   $t1, 3f
     move   $a1, $t2
3:  sb      $a1, -4($a0)
    sllv    $a2, $t4, $a1
    or      $t3, $t3, $a2
    addiu   $t2, $t2, 1
    bne     $t2, $t5, 1b
     move   $t6, $zero         # already assigned base hues
    sltiu   $a0, $t3, 16
    beqz    $a0, 4f
     li     $t7, 7
    li      $t7, 4             # four-color wrap for old saved lineups
4:  addiu   $t2, $t0, -4
    addiu   $t9, $t0, -16
    lui     $t8, %hi(ReverseRoster_Colors)
    addiu   $t8, $t8, %lo(ReverseRoster_Colors)
5:  lbu     $a1, 0($t2)
    sllv    $a2, $t4, $a1
    and     $a0, $t6, $a2
    beqz    $a0, 7f
     or     $t6, $t6, $a2
6:  addiu   $a1, $a1, 1
    divu    $zero, $a1, $t7
    mfhi    $a1
    sllv    $a2, $t4, $a1
    and     $a0, $t3, $a2
    bnez    $a0, 6b
     nop
    or      $t3, $t3, $a2
7:  sll     $a0, $a1, 1
    addu    $a0, $a0, $a1
    addu    $a0, $a0, $t8
    lbu     $a1, 0($a0)
    sb      $a1, 0($t9)
    lbu     $a1, 1($a0)
    sb      $a1, 1($t9)
    lbu     $a1, 2($a0)
    sb      $a1, 2($t9)
    addiu   $t2, $t2, 1
    bne     $t2, $t0, 5b
     addiu  $t9, $t9, 3
    jr      $ra
     nop
ReverseRoster_Colors:
    .byte 255,30,0, 90,90,255, 0,220,160, 255,220,0, 101,181,121, 230,143,185, 231,128,208
