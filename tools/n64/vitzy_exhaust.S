/* US 1.1. These draw hooks occupy the unused RMON GetSRegs/SetSRegs routines.
 * mips64-elf-as -EB -mabi=32 -march=vr4300 -o /tmp/exhaust.o tools/n64/vitzy_exhaust.S
 * mips64-elf-ld -EB -Ttext=0x8002cde4 -e playerZ -o /tmp/exhaust.elf /tmp/exhaust.o
 * mips64-elf-objcopy -j .text -O binary /tmp/exhaust.elf tools/n64/vitzy_exhaust.bin
 */
.set noreorder
.set noat
.text
.align 2
.globl playerZ
playerZ:
    b       playerPosition
     lw     $t0, 0x1c4($s0)         /* Player.num */
actorZ:
    b       actorPosition
     move   $t9, $ra
playerColor:
    b       playerPalette
     lw     $t0, 0x1c4($a0)
actorColor:
    b       actorPalette
     move   $t9, $ra
titleGlow:
    b       titleOverride
     move   $t9, $ra

/* t0 = controller, v1 = Vitzy. No Expansion RAM access until the installed
 * Original or Reverse roster loader publishes its ready value. */
selected:
    sltiu   $v1, $t0, 4
    beqz    $v1, done
     lui    $t1, 0x8003
    lw      $t2, -0x1cc4($t1)       /* roster_loader.S: dialogueEntry/modelReady */
    li      $t1, 4
    beq     $t2, $t1, bank
     lui    $t1, 0xa07a
    bne     $t2, $t1, expert
     nop
bank:
    sll     $t1, $t0, 16
    sll     $t2, $t0, 14
    addu    $t1, $t1, $t2
    lui     $t2, 0x807b
    addu    $t1, $t1, $t2
    lw      $t2, 16($t1)            /* optional custom hull */
    beqz    $t2, expert
     nop
    /* A linked Vitzy ship begins with a hull display-list call. Bill and
       Katt begin with their retail geometry setup (checked by the linker). */
    lui     $t1, 0x8000
    or      $t2, $t2, $t1
    lw      $t1, 0($t2)
    lui     $t2, 0x0600
    xor     $v1, $t1, $t2
    jr      $ra
     sltiu  $v1, $v1, 1
expert:
    lui     $t1, 0x8017
    lw      $t2, 0x78e8($t1)        /* gVersusMode */
    or      $t2, $t2, $t0
    sltiu   $v1, $t2, 1
    lbu     $t2, 0x79f8($t1)        /* gExpertMode */
    sltu    $t2, $zero, $t2
    and     $v1, $v1, $t2
done:
    jr      $ra
     nop

/* A saved caller identifies the ship draw when unrelated actors also use
 * this effect. The roster renderer just recorded the owner of that ship. */
actor:
    lw      $t0, 0x24($sp)
    li      $t1, 0x8004ff90          /* James cutscene */
    beq     $t0, $t1, done
     li     $v1, 1
    li      $t1, 0x8005b694          /* ActorTeamArwing_Draw */
    beq     $t0, $t1, team
     nop
    li      $t1, 0x80075648          /* teammate event */
    bne     $t0, $t1, done
     li     $v1, -1                 /* unrelated actor, always green */
team:
    lw      $t1, 0x60($sp)
    lw      $t0, 0x88($t1)          /* retail TEAM_FACE */
owner:
    lui     $t1, 0x8003
    lw      $t2, -0x1cc4($t1)
    li      $t3, 4
    beq     $t2, $t3, rosterOwner
     lui    $t3, 0xa07a
    bne     $t2, $t3, selected
     addiu  $t0, $t0, -1           /* only retail face 1 can be the Expert pilot */
rosterOwner:
    lw      $t0, -0x2344($t1)       /* vehicle_accents.S records one-based controller */
    b       selected
     addiu  $t0, $t0, -1

playerPosition:
    move    $t9, $ra
    jal     selected
     nop
    beqz    $v1, playerZDone
     lui    $at, 0xc270             /* -60 before the retail boost displacement */
    lui     $at, 0xc290             /* -72 */
playerZDone:
    jr      $t9
     mtc1   $at, $f16
actorPosition:
    jal     actor
     nop
    blez    $v1, translate
     lui    $a3, 0xc270
    lui     $a3, 0xc290
translate:
    j       0x80005b00              /* Matrix_Translate */
     move   $ra, $t9

playerPalette:
    bnez    $t1, otherForm          /* t1 = Player.form */
     move   $t9, $ra
    jal     selected
     nop
    b       shipColor
     nop
otherForm:
    li      $t0, 1                  /* Landmaster */
    beq     $t0, $t1, pink
     nop
    b       green
     nop
actorPalette:
    jal     actor
     nop
    bltz    $v1, green
     nop
shipColor:
    bnez    $v1, draw
     li     $a0, 1                  /* EG_BLUE */
    lui     $t0, 0x8017
    lbu     $t0, 0x7c98($t0)
    beqz    $t0, green
     nop
pink:
    b       draw
     li     $a0, 4
green:
    li      $a0, 2
draw:
    j       0x8005465c              /* Display_DrawEngineGlow */
     move   $ra, $t9

titleOverride:
    jal     owner
     lw     $t0, 0x34($s0)          /* sTitleArwing[teamIdx].drawFace */
    beqz    $v1, titleDone
     nop
    li      $t1, 0x3f99999a         /* preserve the two retail launch phases */
    mtc1    $t1, $f4
    mul.s   $f12, $f12, $f4
    ori     $t4, $zero, 0xffff      /* blue environment color */
titleDone:
    jr      $t9
     nop
