OUTPUT_ARCH(mips)
ENTRY(IntroCards_Start)
SECTIONS {
    /* KSEG1 execution avoids stale instructions after a soft reset. */
    . = 0xA0189A20;
    .text : { *(.text*) }
    IntroCards_TextEnd = .;
    .rodata : { *(.rodata*) }
    .data : { *(.data*) }
    .bss : { *(.bss*) *(COMMON) }
    . = ALIGN(16);
    IntroCards_End = .;
    /DISCARD/ : { *(.MIPS.abiflags) *(.reginfo) *(.pdr) *(.comment) *(.gnu.attributes) }
}
gMasterDisp = 0x80137E64;
gGameState = 0x80177834;
gSceneId = 0x801674F8;
gSceneSetup = 0x80177820;
RCP_SetupDL = 0xA00B8DD0;
Lib_TextureRect_IA8 = 0xA009D994;
osAiSetNextBuffer = 0xA00250A0;
