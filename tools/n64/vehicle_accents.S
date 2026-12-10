/* US Rev 1 retail RMON RAM, entry 0x8002d940. Tables hold addresses written
 * into the actual Gfx commands. Earlier players' lists remain immutable. */
.set noreorder
.set noat
.text
/* The verified formation initializers call Object_SetInfo after Actor_Initialize
 * clears the actor. Retain their role argument even in silent cutscenes. */
Lower34:
    b       ordinary
     lw     $t6, 0x34($sp)
.org 0x10
Lower2c:
    b       ordinary
     lw     $t6, 0x2c($sp)
.org 0x20
Lower54:
    b       ordinary
     lw     $t6, 0x54($sp)
.org 0x30
LowerS2:
    b       ordinary
     move   $t6, $s2
.org 0x40
UpperS2:                           /* Peppy, Slippy, Falco */
    move    $t6, $s2
reverse:
    sltiu   $t7, $t6, 3
    beqz    $t7, setInfo
     li     $t7, 4
    b       saveFace
     subu   $t6, $t7, $t6
.org 0x60
SectorZ:
    lw      $t6, 0x34($sp)
swapFirst:
    sltiu   $t7, $t6, 3
    beqz    $t7, setInfo
     sltiu  $t7, $t6, 2
    xor     $t6, $t6, $t7         /* Slippy, Falco, Peppy */
    b       saveFace
     addiu  $t6, $t6, 2
.org 0x80
KatinaFlee:
    lw      $t6, 0x2c($sp)
    sltiu   $t7, $t6, 4
    beqz    $t7, setInfo
     addiu  $t6, $t6, 1
    b       saveFace
     nop
ordinary:                           /* Falco, Slippy, Peppy, then support ships */
    sltiu   $t7, $t6, 3
    beqz    $t7, setInfo
     addiu  $t6, $t6, 2
saveFace:
    sb      $t6, 0x29($a0)         /* Actor+0x45; a0 = &actor->info */
setInfo:
    j       0x800612b8
     nop

.org 0xc0
Lower6c:
    b       ordinary
     lw     $t6, 0x6c($sp)
.org 0xd0
Reverse2c:
    b       reverse
     lw     $t6, 0x2c($sp)
.org 0xe0
TitaniaStart:
    lw      $t6, 0x2c($sp)
    sltiu   $t7, $t6, 2
    beqz    $t7, setInfo
     sll    $t6, $t6, 1
    b       saveFace
     addiu  $t6, $t6, 2
.org 0x100
TitaniaEnd:
    b       swapFirst
     lw     $t6, 0x3c($sp)
.org 0x110
Macbeth:
    lw      $t6, 0x3c($sp)
    sltiu   $t7, $t6, 3
    beqz    $t7, setInfo
     addiu  $t6, $t6, 3
    sltiu   $t7, $t6, 5
    beqzl   $t7, saveFace
     li     $t6, 2
    b       saveFace
     nop
.org 0x140
PlayerRole:
    b       saveFace
     li     $t6, 1

.org 0x150
TitleRow:
    /* Byte offsets of Fox,Peppy,Slippy,Falco in retail sTeamAnim. */
    li      $t3, 0x0c241800
    sll     $t4, $s3, 3
    srlv    $t3, $t3, $t4
    andi    $t3, $t3, 255
    jr      $ra
     addu   $t3, $s2, $t3

.org 0x180
ActivatePaint:
    li      $t5, 0x8002dc80
    sw      $t8, 60($t5)            /* one-based owner, zero for an unassigned actor */
    addiu   $t6, $t5, 60
copy:
    lw      $t8, 0($t4)
    addiu   $t4, $t4, 4
    sw      $t8, 0($t5)
    addiu   $t5, $t5, 4
    bne     $t5, $t6, copy
     nop
    jr      $ra
     nop

/* Replace only the five animated Wolfen limb roots, after the game's
 * override has selected damaged or missing wings and applied wing motion. */
.org 0x1c0
RemapLimb:
    lw      $t0, 68($sp)           /* incoming Gfx** */
    lw      $t1, 0($t0)
    li      $t2, 0x8002dcc0         /* retail roots */
    addiu   $t3, $t2, 20
find:
    lw      $t4, 0($t2)
    beq     $t4, $t1, match
     nop
    addiu   $t2, $t2, 4
    bne     $t2, $t3, find
     nop
    b       done
     nop
match:
    lw      $t1, -64($t2)          /* active root for this slot */
    sw      $t1, 0($t0)
done:
    lw      $ra, 20($sp)
    j       0x8005364c
     move   $v0, $zero

.org 0x240
LoadPaint:
    addiu   $sp, $sp, -24
    sw      $ra, 20($sp)
    li      $a0, 0x01fe4000
    li      $a1, 0x80718000
    jal     0x800033e0
     ori    $a2, $zero, 0x8000
    li      $a0, 0x01fec000
    li      $a1, 0x807ab000
    jal     0x800033e0
     li     $a2, 0x4000
    lw      $ra, 20($sp)
    jr      $ra
     addiu  $sp, $sp, 24

.org 0x2a0
LoadDialogueAndPaint:
    addiu   $sp, $sp, -24
    sw      $ra, 20($sp)
    jal     0x800033e0              /* Main Game's original dialogue bank */
     nop
    lw      $ra, 20($sp)
    b       LoadPaint
     addiu  $sp, $sp, 24

/* Titania's two captive-fighter draws always depict the Slippy slot. */
.org 0x2c0
CapturedFighter:
    lui     $t7, 0x8003
    lw      $t6, -0x1cc4($t7)
    beqz    $t6, captiveStock
     nop
    li      $t7, 0x807d8000         /* Slippy is the third controller's model */
    lw      $t6, 16($t7)
    bnez    $t6, captiveDone
     nop
    lw      $t7, 20($t7)
    b       captiveDone
     lw     $t6, 20($t7)           /* planet LOD root */
captiveStock:
    li      $t6, 0x040018a0
captiveDone:
    jr      $ra
     move   $t0, $t6

.org 0x300
SelectedHead:
    /* Preserve the original cockpit visibility decision, including its forced
       draw path. A controller's face can be visible even when retail requests Fox. */
    beqz    $v0, hiddenHead
     lui    $a0, 0x8014
    lui     $t0, 0x8003
    lw      $t0, -0x2344($t0)
    beqz    $t0, visibleHead
     andi   $t1, $t0, 1
    bnez    $t1, visibleHead
     move   $v0, $t0
    li      $t1, 6                  /* one-based Falco and Peppy exchange 2 and 4 */
    subu    $v0, $t1, $t0
visibleHead:
    j       0x800537a4
     nop
hiddenHead:
    j       0x80053918
     nop
