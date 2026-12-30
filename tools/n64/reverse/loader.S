.set noreorder
.set noat
.text
.globl Reverse_Loader
Reverse_Loader:
    lui $t4,(REVERSE_BOOT >> 16)
    ori $t4,$t4,(REVERSE_BOOT & 0xffff)
    b loadModules
    nop
.globl Coop_Loader
Coop_Loader:
    lui $t4,(COOP_MENU >> 16)
    ori $t4,$t4,(COOP_MENU & 0xffff)
    b loadModules
    nop
.globl Coop_DrawLoader
Coop_DrawLoader:
    lui $t4,(COOP_DRAW >> 16)
    ori $t4,$t4,(COOP_DRAW & 0xffff)
loadModules:
    lui $t0,0x8000
    lw $t1,0x318($t0)
    lui $t2,0x0080
    bne $t1,$t2,noExpansion
    nop
    lui $t0,(REVERSE_RAM >> 16)
    lw $t1,(REVERSE_RAM & 0xffff)($t0)
    lui $t2,0x5256
    ori $t2,$t2,0x5253
    beq $t1,$t2,loaded
    nop
    lui $t0,0x8040
    lui $t1,(BOLSE_ROM >> 16)
    ori $t1,$t1,(BOLSE_ROM & 0xffff)
    lui $t2,(BOLSE_END >> 16)
    ori $t2,$t2,(BOLSE_END & 0xffff)
copyBolse:
    lw $t3,0($t1)
    sw $t3,0($t0)
    cache 0x19,0($t0)
    cache 0x10,0($t0)
    addiu $t0,$t0,4
    bne $t0,$t2,copyBolse
    addiu $t1,$t1,4
    lui $t0,(REVERSE_RAM >> 16)
    ori $t0,$t0,(REVERSE_RAM & 0xffff)
    lui $t1,(REVERSE_ROM >> 16)
    ori $t1,$t1,(REVERSE_ROM & 0xffff)
    lui $t2,(REVERSE_END >> 16)
    ori $t2,$t2,(REVERSE_END & 0xffff)
copyReverse:
    lw $t3,0($t1)
    sw $t3,0($t0)
    cache 0x19,0($t0)
    cache 0x10,0($t0)
    addiu $t0,$t0,4
    bne $t0,$t2,copyReverse
    addiu $t1,$t1,4
    sync
loaded:
    jr $t4
    nop
noExpansion:
    jr $ra
    nop
