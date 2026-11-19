.set noreorder
.set noat
.text
.globl Bolse_Loader
Bolse_Loader:
    lui $t0,0x8000
    lw $t1,0x318($t0)
    lui $t2,0x0080
    bne $t1,$t2,noExpansion
    nop
    lui $t0,0x8040
    lw $t1,0($t0)
    lui $t2,0x424f
    ori $t2,$t2,0x4c53
    beq $t1,$t2,loaded
    nop
    lui $t1,(BOLSE_ROM_ADDRESS >> 16)
    ori $t1,$t1,(BOLSE_ROM_ADDRESS & 0xffff)
    lui $t2,(BOLSE_IMAGE_END >> 16)
    ori $t2,$t2,(BOLSE_IMAGE_END & 0xffff)
copy:
    lw $t3,0($t1)
    sw $t3,0($t0)
    cache 0x19,0($t0)
    cache 0x10,0($t0)
    addiu $t0,$t0,4
    bne $t0,$t2,copy
    addiu $t1,$t1,4
    sync
loaded:
    j BOLSE_LOAD_ENTRY
    nop
noExpansion:
    jr $ra
    nop
