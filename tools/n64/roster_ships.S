/* US v1.1 crew draw hooks in the unused retail RMON region before the co-op
 * loader. The selected model's fifth word holds its linked ship display list.
 * mips64-elf-as -EB -mabi=32 -march=vr4300 -o /tmp/roster_ships.o tools/n64/roster_ships.S
 * mips64-elf-objcopy -j .text -O binary /tmp/roster_ships.o tools/n64/roster_ships.bin
 */
.set noreorder
.set noat
.text
wings:
    b       resolveWings
     li     $t7, 0
.org 0x10
team:
    b       resolveActor
     li     $t7, 1
.org 0x20
eventTeam:
    move    $a0, $s1
    b       resolveActor
     li     $t7, 2
.org 0x30
versus:
    lw      $t0, 0x1c4($a3)        /* Player.num */
    b       resolveSlot
     li     $t7, 3

resolveWings:
    li      $t1, 0x80053f6c         /* Display_Arwing: the cockpit face can be hidden */
    bne     $ra, $t1, wingsFace
     nop
    b       resolveSlot
     lw     $t0, -0x2d8($a0)        /* Player.num from Player.arwing */
wingsFace:
    li      $t1, 0x8005b5dc         /* ActorTeamArwing_Draw already resolved its owner */
    beq     $ra, $t1, stockWings
     lbu    $t0, 0x2c($a0)
    b       faceNumber
     nop

resolveActor:
    lh      $t1, 2($a0)
    addiu   $t2, $t1, -197          /* ALLRANGE (197) and TEAM_BOSS (198) use aiType */
    sltiu   $t2, $t2, 2
    bnez    $t2, teamNumber
     lh     $t0, 0xe4($a0)
    li      $t2, 203                /* Sector X rescue fighter */
    beql    $t1, $t2, teamNumber
     li     $t0, 2                  /* AI360_SLIPPY */
    li      $t2, 200                /* OBJ_ACTOR_EVENT */
    beq     $t1, $t2, eventRole
     lw     $t0, 0x88($a0)          /* Cutscene TEAM_FACE */
    li      $t2, 195                /* OBJ_ACTOR_CUTSCENE */
    bne     $t1, $t2, faceNumber
     nop
    lbu     $t1, 0x45($a0)          /* owner even when the cockpit face is hidden */
    bnezl   $t1, faceNumber
     move   $t0, $t1
    b       faceNumber
     nop
eventRole:
    lw      $t1, 0x80($a0)          /* Event team ID; zero is an unassigned event actor */
    addiu   $t2, $t1, -1
    sltiu   $t2, $t2, 3
    bnezl   $t2, teamNumber
     move   $t0, $t1
    lh      $t2, 0xb4($a0)
    li      $t1, 2                  /* EVID_ME_SLIPPY */
    beql    $t2, $t1, teamNumber
     li     $t0, 2
faceNumber:
    addiu   $t0, $t0, -1
teamNumber:
    /* Retail face/AI order is Fox,Falco,Slippy,Peppy. Swap Falco and Peppy
       to address the controller's Fox,Peppy,Slippy,Falco model banks. */
    andi    $t1, $t0, 1
    sll     $t1, $t1, 1
    xor     $t0, $t0, $t1
resolveSlot:
    li      $t4, 0x8002dcc0         /* original display-list table */
    move    $t3, $zero
    move    $t8, $zero
    sltiu   $t1, $t0, 4
    beqz    $t1, selectPaint
     lui    $t2, 0x8003
    lw      $t1, -0x1cc4($t2)
    beqz    $t1, selectPaint
     sll    $t1, $t0, 16
    sll     $t2, $t0, 14
    addu    $t1, $t1, $t2
    lui     $t2, 0x807b
    addu    $t1, $t1, $t2
    lw      $t3, 16($t1)
    lw      $t4, 20($t1)
    addiu   $t8, $t0, 1             /* owner of a visible cockpit face */
selectPaint:
    move    $t9, $ra
    jal     0x8002dac0
     nop
    move    $ra, $t9
    li      $t0, 4
    beq     $t7, $t0, stockTank
     nop
    beqz    $t3, fallback
     nop
    addiu   $sp, $sp, -32
    sw      $ra, 16($sp)
    sw      $t7, 20($sp)
    sw      $a0, 24($sp)
    sw      $t3, 28($sp)
    li      $a0, 0x80137e64
    jal     0x80006eb8              /* Matrix_SetGfxMtx(&gMasterDisp) */
     nop
    lw      $t3, 28($sp)
    lw      $a0, 24($sp)
    lw      $t7, 20($sp)
    lw      $ra, 16($sp)
    addiu   $sp, $sp, 32
    li      $t0, 0x80137e64
    lw      $t1, 0($t0)
    addiu   $t2, $t1, 8
    sw      $t2, 0($t0)
    lui     $t2, 0x0600
    sw      $t2, 0($t1)
    sw      $t3, 4($t1)
    beqz    $t7, wingsDone
     li     $t0, 1
    beq     $t7, $t0, teamDone
     li     $t0, 2
    beq     $t7, $t0, eventDone
     nop
    j       0x80053f6c              /* Display_Arwing epilogue */
     nop
wingsDone:
    lui     $t0, 0x800d
    jr      $ra
     sw     $zero, -0x5dd4($t0)     /* D_display_800CA22C */
teamDone:
    addiu   $sp, $sp, -72
    sw      $ra, 20($sp)
    j       0x8005b68c              /* Original contrails, engine glow and epilogue */
     move   $a3, $a0
eventDone:
    j       0x80075640              /* Original event contrails and engine glow */
     nop

fallback:
    beqz    $t7, stockWings
     li     $t0, 1
    beq     $t7, $t0, stockTeam
     li     $t0, 2
    beq     $t7, $t0, stockEvent
     nop
    lbu     $v0, 0x49c($a3)
    j       0x80053e24
     li     $v1, 2
stockEvent:
    lui     $t2, 0x0600
    lui     $t6, 0x8017
    j       0x800755f4
     lbu    $t6, 0x7c98($t6)
stockTeam:
    addiu   $sp, $sp, -72
    j       0x8005b390
     sw     $ra, 20($sp)
stockWings:
    addiu   $sp, $sp, -464
    j       0x80053660
     sw     $ra, 44($sp)

stockTank:
    addiu   $sp, $sp, -104
    j       0x8005288c
     sw     $s1, 32($sp)
.org 0x250
tank:
    lw      $t0, 0x1c4($a0)
    b       resolveSlot
     li     $t7, 4
