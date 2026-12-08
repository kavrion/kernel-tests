// hello.rs — fixture mínimo de userland para L0 (x86_64, no_std, sin libc).
//
// Escribe "hello from userland\n" por stdout mediante write(1, ...) y sale
// con exit(0), ambos con la ABI i386 de `int 0x80`:
//
//   eax = número de syscall (1 = write, 60 = exit)
//   ebx/ecx/edx = argumentos (32 bits)
//   eax = valor de retorno (negativo = -errno)
//
// Los mensajes van terminados en NUL por comodidad, pero write recibe la
// longitud explícita (MSG_LEN, etc.), de modo que el kernel use la longitud
// y no dependa de la terminación en NUL.
//
// Además del mensaje, el fixture ejercita el cargador del kernel:
//   * .data: debe cargarse desde el archivo y ser escribible (DATA_MAGIC).
//   * .bss : no ocupa bytes en el archivo y debe llegar a cero (BSS_AREA).
// Si .bss no está a cero, se avisa por stderr y se sale con 1.

#![no_std]
#![no_main]

use core::arch::asm;
use core::panic::PanicInfo;

const SYS_WRITE: u32 = 1;
const SYS_EXIT: u32 = 60;

/// 'hello from userland\n' (20 bytes de mensaje + NUL).
#[unsafe(link_section = ".rodata")]
static MSG: [u8; 21] = *b"hello from userland\n\0";
const MSG_LEN: u32 = 20;

/// Mensaje de error por stderr (24 bytes de mensaje + NUL).
#[unsafe(link_section = ".rodata")]
static FAIL_MSG: [u8; 25] = *b"userland: .bss not zero\n\0";
const FAIL_LEN: u32 = 24;

/// Mensaje del panic handler (15 bytes de mensaje + NUL).
#[unsafe(link_section = ".rodata")]
static PANIC_MSG: [u8; 16] = *b"userland panic\n\0";
const PANIC_LEN: u32 = 15;

const DATA_MAGIC: u32 = 0xC001_D00D;

/// Sección .data: debe cargarse desde el archivo y ser escribible.
#[unsafe(link_section = ".data")]
static mut DATA: u32 = DATA_MAGIC;

/// Sección .bss: NO ocupa bytes en el archivo y el cargador debe zerarla.
#[unsafe(link_section = ".bss")]
static mut BSS_AREA: [u8; 64] = [0; 64];

/// write(fd, buf, count) vía `int 0x80`. Retorna el valor de eax sin
/// interpretarlo (negativo = -errno en complemento a dos de 32 bits).
///
/// # Safety
/// `buf` debe apuntar a memoria válida y mapeada en modo usuario durante
/// al menos `count` bytes.
unsafe fn sys_write(fd: u32, buf: *const u8, count: u32) -> i32 {
    let ret: i32;
    unsafe {
        asm!(
            "mov ebx, {fd:e}",
            "mov ecx, {buf:e}",
            "mov edx, {len:e}",
            "int 0x80",
            fd  = in(reg) fd,
            buf = in(reg) buf,
            len = in(reg) count,
            in("eax") SYS_WRITE,
            lateout("eax") ret,
            // La ABI i386 preserva ebx/ecx/edx/esi/edi/ebp al volver de la
            // interrupción, así que no se declaran como clobbers. El buffer
            // de usuario es leído por el kernel: sin `nomem` el compilador
            // asume el efecto de memoria.
            options(nostack),
        );
    }
    ret
}

/// exit(status) vía `int 0x80`. No retorna jamás; `ud2` solo existe por
/// si el kernel devolviera el control por error.
///
/// # Safety
/// Termina el proceso; el llamador no debe asumir ningún efecto posterior.
unsafe fn sys_exit(status: u32) -> ! {
    unsafe {
        asm!(
            "mov ebx, {code:e}",
            "int 0x80",
            "ud2",
            code = in(reg) status,
            in("eax") SYS_EXIT,
            options(nostack, noreturn),
        );
    }
}

/// Lectura de 32 bits con asm: evita que el compilador resuelva el valor
/// de forma estática y no arrastra las comprobaciones de `read_volatile`.
#[inline(always)]
unsafe fn load32(p: *const u32) -> u32 {
    let v: u32;
    unsafe {
        asm!(
            "mov {v:e}, dword ptr [{p}]",
            v = lateout(reg) v,
            p = in(reg) p,
            options(nostack, readonly),
        );
    }
    v
}

/// Escritura de 32 bits con asm (prueba de que .data es escribible).
#[inline(always)]
unsafe fn store32(p: *mut u32, v: u32) {
    unsafe {
        asm!(
            "mov dword ptr [{p}], {v:e}",
            p = in(reg) p,
            v = in(reg) v,
            options(nostack),
        );
    }
}

#[unsafe(no_mangle)]
#[unsafe(link_section = ".text._start")]
pub extern "C" fn _start() -> ! {
    unsafe {
        // 1) Mensaje de la prueba.
        let _ = sys_write(1, MSG.as_ptr(), MSG_LEN);

        // 2) .bss debe haber llegado a cero.
        if load32(core::ptr::addr_of!(BSS_AREA) as *const u32) != 0 {
            let _ = sys_write(2, FAIL_MSG.as_ptr(), FAIL_LEN);
            sys_exit(1);
        }

        // 3) .data debe ser legible con su valor inicial y escribible.
        let data = load32(core::ptr::addr_of!(DATA));
        if data != DATA_MAGIC {
            let _ = sys_write(2, FAIL_MSG.as_ptr(), FAIL_LEN);
            sys_exit(1);
        }
        store32(core::ptr::addr_of_mut!(DATA), data ^ 0xFFFF_FFFF);
        if load32(core::ptr::addr_of!(DATA)) != (data ^ 0xFFFF_FFFF) {
            let _ = sys_write(2, FAIL_MSG.as_ptr(), FAIL_LEN);
            sys_exit(1);
        }

        sys_exit(0);
    }
}

#[panic_handler]
fn panic(_info: &PanicInfo) -> ! {
    // Un panic no debería ocurrir en el camino feliz; si ocurre, se intenta
    // avisar por stderr y se sale con estado 1 en lugar de quedarse colgado.
    unsafe {
        let _ = sys_write(2, PANIC_MSG.as_ptr(), PANIC_LEN);
        sys_exit(1);
    }
}
