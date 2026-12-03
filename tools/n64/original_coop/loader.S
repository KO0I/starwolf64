.set noreorder
.set noat
.text
.globl OriginalCoop_Loader
OriginalCoop_Loader:
    lui $t4,(COOP_BOOT >> 16)
    ori $t4,$t4,(COOP_BOOT & 0xffff)
    lui $t5,%hi(stockMap)
    addiu $t5,$t5,%lo(stockMap)
    b loadModule
    nop
.globl Coop_MenuLoader
Coop_MenuLoader:
    lui $t4,(COOP_MENU >> 16)
    ori $t4,$t4,(COOP_MENU & 0xffff)
    lui $t5,%hi(stockMenu)
    addiu $t5,$t5,%lo(stockMenu)
    b loadModule
    nop
.globl Coop_DrawLoader
Coop_DrawLoader:
    lui $t4,(COOP_DRAW >> 16)
    ori $t4,$t4,(COOP_DRAW & 0xffff)
    lui $t5,%hi(stockDraw)
    addiu $t5,$t5,%lo(stockDraw)
loadModule:
    lui $t0,0x8000
    lw $t1,0x318($t0)
    lui $t2,0x0080
    bne $t1,$t2,noExpansion
    nop
    lui $t0,(COOP_RAM >> 16)
    lw $t1,(COOP_RAM & 0xffff)($t0)
    lui $t2,0x4f47
    ori $t2,$t2,0x4350
    beq $t1,$t2,loaded
    nop
    lui $t0,(COOP_RAM >> 16)
    ori $t0,$t0,(COOP_RAM & 0xffff)
    lui $t1,(COOP_ROM >> 16)
    ori $t1,$t1,(COOP_ROM & 0xffff)
    lui $t2,(COOP_END >> 16)
    ori $t2,$t2,(COOP_END & 0xffff)
copyModule:
    lw $t3,0($t1)
    sw $t3,0($t0)
    cache 0x19,0($t0)
    cache 0x10,0($t0)
    addiu $t0,$t0,4
    bne $t0,$t2,copyModule
    addiu $t1,$t1,4
    sync
loaded:
    jr $t4
    nop
noExpansion:
    jr $t5
    nop
stockMap:
    .word 0x27bdffe0,0x3c038017
    j 0x8019f608
    nop
stockMenu:
    .word 0x27bdff80,0x3c08801c
    j 0x80193c54
    nop
stockDraw:
    .word 0x27bdffb0,0xafbf004c
    j 0x801944f8
    nop
