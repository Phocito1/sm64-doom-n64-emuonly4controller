/* The payload in the Expansion Pak. The first 16 bytes are 'COIN' and zeros. The packed levels and songs follow at 'packed', the last part of them only while the game runs (stream.c).
   Variables lie at the end of the memory, the room between is given out by arena.c. */
OUTPUT_ARCH(mips)
ENTRY(entry)
SECTIONS
{
  . = 0xFFFFFFFF80400000;
  .text : { . += 16; *(.text.entry) *(.text*) *(.rodata*) . = ALIGN(16); }
  .data : { *(.data*) *(.sdata*) *(.lit*) . = ALIGN(16); }
  packed = .;
  . = 0xFFFFFFFF807C0000;
  .bss (NOLOAD) : { bss_start = .; *(.bss*) *(.sbss*) *(COMMON) . = ALIGN(16); bss_end = .; }
  ASSERT(. <= 0xFFFFFFFF80800000, "too many variables")
  /DISCARD/ : { *(.reginfo) *(.MIPS.abiflags) *(.pdr) *(.comment) *(.gnu.attributes) *(.eh_frame) }
}
