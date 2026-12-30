.set noreorder
.set noat
.text
.globl TitaniaN64_OriginalLevelStart
TitaniaN64_OriginalLevelStart:
    addiu $sp,$sp,-104
    sw $s0,40($sp)
    j 0x801876a4
    nop
.globl TitaniaN64_OriginalGorasDraw
TitaniaN64_OriginalGorasDraw:
    addiu $sp,$sp,-296
    sw $s3,80($sp)
    j 0x801982b0
    nop
