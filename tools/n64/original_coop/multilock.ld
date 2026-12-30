OUTPUT_ARCH(mips)
ENTRY(ML_Dispatch)
SECTIONS {
  . = 0x8015B320;
  .ml_state : { KEEP(*(.data.ML_State)) }
  . = ALIGN(16);
  .text : { *(.text.entry) *(.text*) }
  .rodata : { *(.rodata*) }
  .data : { *(.data*) *(.sdata*) }
  . = ALIGN(16);
  .bss (NOLOAD) : {
    ML_BssStart = .;
    *(.bss*) *(.sbss*) *(COMMON)
    ML_BssEnd = .;
  }
  . = ALIGN(32);
  ML_End = .;
  ASSERT(ML_State == 0x8015B320, "Multilock state must start the loaded image")
  ASSERT(ML_End <= 0x8015F310, "Multilock exceeds the unused RMON stack")
  /DISCARD/ : { *(.MIPS.abiflags) *(.reginfo) *(.comment) *(.pdr) *(.eh_frame*) *(.gnu.attributes) *(.mdebug*) }
}
INCLUDE tools/n64/original_coop/symbols.ld
