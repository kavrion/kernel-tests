/* user-compositor.ld — imagen estática para el fixture F4.3.
 *
 * Mantiene el layout de user.ld para el código y los datos del binario:
 *   0x400000  .text/.ltext   -> PT_LOAD R-X
 *   ...       .rodata        -> mismo segmento R-X
 *   ...       .data/.bss     -> PT_LOAD RW, por debajo de la pila baja
 *
 * Añade un arena de 16 MiB en la ventana alta de usuario (64 GiB). Es una
 * sección NOBITS asignada a un PHDR PT_NULL, de modo que el cargador ELF no la
 * mapea: el fixture la materializa al arrancar con
 * mmap(MAP_FIXED|MAP_ANONYMOUS|MAP_PRIVATE). El kernel solo admite imágenes
 * estáticas en la ventana baja de 4 MiB; por eso el arena no puede vivir allí.
 *
 * El código se compila con -C code-model=large para poder referenciar el
 * símbolo del arena a 64 GiB con movabs.
 */

ENTRY(_start)
OUTPUT_ARCH(i386:x86-64)

PHDRS
{
    text PT_LOAD FLAGS(5);  /* R + X */
    data PT_LOAD FLAGS(6);  /* R + W */
    arena PT_NULL;          /* NOBITS fuera de los PT_LOAD */
}

SECTIONS
{
    . = 0x400000;

    .text : ALIGN(0x1000)
    {
        *(.text._start .ltext._start)
        *(.text .text.* .ltext .ltext.*)
    } :text

    .rodata : ALIGN(0x1000)
    {
        *(.rodata .rodata.* .lrodata .lrodata.*)
        . = ALIGN(8);
    } :text

    . = ALIGN(0x1000);

    .data :
    {
        *(.data.rel.ro .data.rel.ro.*)
        *(.data .data.* .ldata .ldata.*)
        *(.got .got.plt)
        . = ALIGN(8);
    } :data

    . = ALIGN(0x1000);
    .bss :
    {
        *(.bss .bss.* .lbss .lbss.*)
        *(COMMON)
        . = ALIGN(8);
    } :data

    _end = .;

    /* Arena de 16 MiB: NOBITS, sin PT_LOAD. El fixture hace mmap fixed aquí. */
    . = 0x0000001006000000;
    .arena (NOLOAD) :
    {
        _arena_start = .;
        KEEP(*(.arena .arena.*))
        . = ALIGN(64);
        _arena_end = .;
    } :arena

    /DISCARD/ :
    {
        *(.comment)
        *(.note .note.*)
        *(.eh_frame .eh_frame_hdr)
    }
}
