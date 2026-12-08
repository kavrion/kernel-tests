/* user.ld — imagen de usuario estática para L0.
 *
 * Layout en memoria:
 *   0x400000  .text          -> PT_LOAD R-X (p_filesz == p_memsz)
 *   0x401000  .rodata        -> mismo segmento R-X
 *   0x402000  .data + .got   -> PT_LOAD RW  (p_filesz = 8)
 *   0x403000  .bss           -> cola NOBITS del mismo PT_LOAD RW
 *                               (p_memsz = 0x1040, gap zerado por el cargador)
 *   _end                       fin de la imagen (útil para brk/heap)
 *
 * Con .bss al final del segmento RW (después de .data, que absorbe .got),
 * el linker emite p_memsz > p_filesz y el cargador debe zerar la cola. Los
 * dos segmentos se declaran con PHDRS para que el kernel pueda aplicar W^X:
 * R-X nunca escribible, RW nunca ejecutable.
 *
 * Nota: .data contiene al menos un valor a propósito (DATA en hello.rs).
 * Sin datos inicializados, lld puede colapsar el segmento RW; con ese
 * valor el layout es estable y el fixture también prueba los flags PHDR.
 */

ENTRY(_start)
OUTPUT_ARCH(i386:x86-64)

PHDRS
{
    text PT_LOAD FLAGS(5);  /* R + X */
    data PT_LOAD FLAGS(6);  /* R + W */
}

SECTIONS
{
    . = 0x400000;

    .text : ALIGN(0x1000)
    {
        *(.text._start)
        *(.text .text.*)
    } :text

    .rodata : ALIGN(0x1000)
    {
        *(.rodata .rodata.*)
        . = ALIGN(8);
    } :text

    . = ALIGN(0x1000);

    .data :
    {
        *(.data .data.*)
        *(.got .got.plt)
        . = ALIGN(8);
    } :data

    /* .bss al final, en su propia página: NOBITS -> p_memsz > p_filesz. */
    . = ALIGN(0x1000);
    .bss :
    {
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(8);
    } :data

    _end = .;

    /DISCARD/ :
    {
        *(.comment)
        *(.note .note.*)
        *(.eh_frame .eh_frame_hdr)
    }
}
