//! Fixture de aceptación de `mknod`/`mknodat` y FIFOs con nombre.
//!
//! Crea `/tmp/mknod`, una FIFO y un fichero regular con `mknodat` (y otro
//! regular con `mknod` absoluto), comprueba los bits de tipo con
//! `newfstatat`, abre la FIFO en modo no bloqueante, escribe y lee un byte y
//! verifica el EOF al cerrar el último escritor. Imprime `mknod: ok` o
//! `mknod: fail` y sale con 0 o 1.

#![no_std]
#![no_main]

use core::panic::PanicInfo;

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    fail()
}

const SYS_READ: u64 = 0;
const SYS_WRITE: u64 = 1;
const SYS_CLOSE: u64 = 3;
const SYS_EXIT: u64 = 60;
const SYS_MKNOD: u64 = 133;
const SYS_OPENAT: u64 = 257;
const SYS_MKDIRAT: u64 = 258;
const SYS_MKNODAT: u64 = 259;
const SYS_NEWFSTATAT: u64 = 262;
const SYS_UNLINKAT: u64 = 263;

const AT_FDCWD: i64 = -100;
const AT_REMOVEDIR: u64 = 0x200;

const O_RDONLY: u64 = 0;
const O_WRONLY: u64 = 1;
const O_DIRECTORY: u64 = 0o200000;
const O_NONBLOCK: u64 = 0o4000;

const S_IFIFO: u64 = 0o010000;
const S_IFREG: u64 = 0o100000;
const S_IFMT: u64 = 0o170000;

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    let dir = sys_openat(AT_FDCWD, b"/tmp\0", O_RDONLY | O_DIRECTORY, 0);
    if dir < 0 {
        fail();
    }

    // Limpieza de una ejecución anterior fallida.
    let _ = sys_unlinkat(dir, b"mknod/fifo\0", 0);
    let _ = sys_unlinkat(dir, b"mknod/reg\0", 0);
    let _ = sys_unlinkat(dir, b"mknod/abs\0", 0);
    let _ = sys_unlinkat(dir, b"mknod\0", AT_REMOVEDIR);

    if sys_mkdirat(dir, b"mknod\0", 0o755) != 0 {
        fail();
    }

    // FIFO con nombre y comprobación del tipo en `st_mode`.
    if sys_mknodat(dir, b"mknod/fifo\0", S_IFIFO | 0o600, 0) != 0 {
        fail();
    }
    let mut stat = [0u64; 18];
    if sys_newfstatat(dir, b"mknod/fifo\0", stat.as_mut_ptr() as u64, 0) != 0 {
        fail();
    }
    if stat_mode(&stat) != S_IFIFO {
        fail();
    }

    // Lectura no bloqueante primero: el escritor se abre después y comparte el
    // mismo Pipe del inodo.
    let reader = sys_openat(dir, b"mknod/fifo\0", O_RDONLY | O_NONBLOCK, 0);
    if reader < 0 {
        fail();
    }
    let writer = sys_openat(dir, b"mknod/fifo\0", O_WRONLY | O_NONBLOCK, 0);
    if writer < 0 {
        fail();
    }
    if sys_write(writer, b"F") != 1 {
        fail();
    }
    let mut byte = [0u8; 1];
    if sys_read(reader, &mut byte) != 1 || byte[0] != b'F' {
        fail();
    }
    // Cerrar el último escritor deja el buffer vacío: la siguiente lectura es
    // EOF (0) y no debe bloquear.
    if sys_close(writer) != 0 {
        fail();
    }
    if sys_read(reader, &mut byte) != 0 {
        fail();
    }
    if sys_close(reader) != 0 {
        fail();
    }

    // Fichero regular vía mknodat.
    if sys_mknodat(dir, b"mknod/reg\0", S_IFREG | 0o640, 0) != 0 {
        fail();
    }
    if sys_newfstatat(dir, b"mknod/reg\0", stat.as_mut_ptr() as u64, 0) != 0 {
        fail();
    }
    if stat_mode(&stat) != S_IFREG {
        fail();
    }

    // Fichero regular vía mknod con ruta absoluta.
    if sys_mknod(b"/tmp/mknod/abs\0", S_IFREG | 0o600, 0) != 0 {
        fail();
    }
    if sys_newfstatat(dir, b"mknod/abs\0", stat.as_mut_ptr() as u64, 0) != 0 {
        fail();
    }
    if stat_mode(&stat) != S_IFREG {
        fail();
    }

    if sys_unlinkat(dir, b"mknod/fifo\0", 0) != 0 {
        fail();
    }
    if sys_unlinkat(dir, b"mknod/reg\0", 0) != 0 {
        fail();
    }
    if sys_unlinkat(dir, b"mknod/abs\0", 0) != 0 {
        fail();
    }
    if sys_unlinkat(dir, b"mknod\0", AT_REMOVEDIR) != 0 {
        fail();
    }
    if sys_close(dir) != 0 {
        fail();
    }

    write(b"mknod: ok\n");
    sys_exit(0)
}

fn fail() -> ! {
    write(b"mknod: fail\n");
    sys_exit(1)
}

/// Extrae los bits de tipo de `struct stat.st_mode`.
///
/// En x86_64 `st_mode` es el `u32` bajo de la cuarta palabra de 8 bytes.
fn stat_mode(stat: &[u64; 18]) -> u64 {
    (stat[3] as u32 as u64) & S_IFMT
}

fn write(bytes: &[u8]) -> i64 {
    sys_write(1, bytes)
}

fn sys_write(fd: i64, bytes: &[u8]) -> i64 {
    syscall6(
        SYS_WRITE,
        fd as u64,
        bytes.as_ptr() as u64,
        bytes.len() as u64,
        0,
        0,
        0,
    ) as i64
}

fn sys_read(fd: i64, buffer: &mut [u8]) -> i64 {
    syscall6(
        SYS_READ,
        fd as u64,
        buffer.as_mut_ptr() as u64,
        buffer.len() as u64,
        0,
        0,
        0,
    ) as i64
}

fn sys_openat(dirfd: i64, path: &[u8], flags: u64, mode: u64) -> i64 {
    syscall6(
        SYS_OPENAT,
        dirfd as u64,
        path.as_ptr() as u64,
        flags,
        mode,
        0,
        0,
    ) as i64
}

fn sys_close(fd: i64) -> i64 {
    syscall6(SYS_CLOSE, fd as u64, 0, 0, 0, 0, 0) as i64
}

fn sys_newfstatat(dirfd: i64, path: &[u8], stat: u64, flags: u64) -> i64 {
    syscall6(
        SYS_NEWFSTATAT,
        dirfd as u64,
        path.as_ptr() as u64,
        stat,
        flags,
        0,
        0,
    ) as i64
}

fn sys_mkdirat(dirfd: i64, path: &[u8], mode: u64) -> i64 {
    syscall6(
        SYS_MKDIRAT,
        dirfd as u64,
        path.as_ptr() as u64,
        mode,
        0,
        0,
        0,
    ) as i64
}

fn sys_mknod(path: &[u8], mode: u64, dev: u64) -> i64 {
    syscall6(SYS_MKNOD, path.as_ptr() as u64, mode, dev, 0, 0, 0) as i64
}

fn sys_mknodat(dirfd: i64, path: &[u8], mode: u64, dev: u64) -> i64 {
    syscall6(
        SYS_MKNODAT,
        dirfd as u64,
        path.as_ptr() as u64,
        mode,
        dev,
        0,
        0,
    ) as i64
}

fn sys_unlinkat(dirfd: i64, path: &[u8], flags: u64) -> i64 {
    syscall6(
        SYS_UNLINKAT,
        dirfd as u64,
        path.as_ptr() as u64,
        flags,
        0,
        0,
        0,
    ) as i64
}

fn sys_exit(status: u64) -> ! {
    let _ = syscall6(SYS_EXIT, status, 0, 0, 0, 0, 0);
    loop {
        core::hint::spin_loop();
    }
}

fn syscall6(number: u64, a1: u64, a2: u64, a3: u64, a4: u64, a5: u64, a6: u64) -> u64 {
    let result: u64;
    // SAFETY: `syscall` entra en el kernel con la ABI Linux x86_64 y regresa a
    // la instrucción siguiente; rcx y r11 los destruye la instrucción.
    unsafe {
        core::arch::asm!(
            "syscall",
            inlateout("rax") number => result,
            in("rdi") a1,
            in("rsi") a2,
            in("rdx") a3,
            in("r10") a4,
            in("r8") a5,
            in("r9") a6,
            lateout("rcx") _,
            lateout("r11") _,
            options(nostack),
        );
    }
    result
}
