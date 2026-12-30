.set noreorder
.set noat
.text
.globl Bolse_OriginalDrawLaser
Bolse_OriginalDrawLaser:
    addiu $sp,$sp,-128
    sw $ra,36($sp)
    j 0x80039218
    nop

.globl Bolse_FriendlyShotGuard
Bolse_FriendlyShotGuard:
    lui $t8,0x8018
    lw $t8,-0x7dcc($t8)
    addiu $t8,$t8,-17
    bnez $t8,original
    nop
    lw $t8,0x68($s1)
    addiu $t8,$t8,-101
    sltiu $t8,$t8,6
    beqz $t8,original
    nop
    j 0x800388ac
    nop
original:
    lui $t8,0x8017
    lw $t8,0x7880($t8)
    j 0x80038534
    nop

.globl Bolse_BrakeGate
Bolse_BrakeGate:
    # The stock tail uses t2 as the boost-button table base at 0x800b2d78.
    lui $t2,0x8017
    lui $at,0x8018
    lw $at,-0x7dcc($at)
    addiu $at,$at,-17
    bnez $at,legacyBrake
    nop
    j 0x800b2d48
    addiu $a3,$zero,5
legacyBrake:
    j 0x8017a090
    nop

.globl Bolse_BoostGate
Bolse_BoostGate:
    lui $at,0x8018
    lw $at,-0x7dcc($at)
    addiu $at,$at,-17
    bnez $at,legacyBoost
    nop
    j 0x800b273c
    nop
legacyBoost:
    j 0x8017a090
    nop
