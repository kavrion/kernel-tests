//! Fixture TCP cliente: socket, connect activo, `write`/`read` y close.
//!
//! Usa syscalls crudas de la ABI Linux x86_64 (rax = número; rdi/rsi/rdx/r10/
//! r8/r9 = argumentos). El servidor de `qemu/tcp-smoke.py` escucha en
//! `0.0.0.0:45679` del host; el guest conecta a `10.0.2.2:45679`, escribe
//! `ping` y exige el eco `pong`. `connect` se reintenta ante `EAGAIN` porque
//! es un bucle acotado del kernel; la `read` bloquea hasta que llegan los
//! cuatro bytes y la `write` sigue siendo no bloqueante (el kernel envía un
//! MSS), así que un `EAGAIN` de escritura cede la CPU y reintenta.
//!
//! Marcadores contractuales: `tcp: ok` y `tcp: status=0` (este último lo
//! imprime el builtin de la shell tras cosechar el fixture). Cualquier fallo
//! imprime `tcp: fail` y sale con 1.

#![no_std]
#![no_main]

use core::panic::PanicInfo;

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    sys_exit(1)
}

const AF_INET: u16 = 2;
const SOCK_STREAM: u64 = 1;
const SERVER_PORT: u16 = 45_679;
const EAGAIN: i64 = 11;
const CONNECT_RETRIES: u64 = 2_000;
const IO_RETRIES: u64 = 200_000;

/// `struct sockaddr_in` (16 bytes en x86_64).
#[repr(C)]
struct SockaddrIn {
    sin_family: u16,
    sin_port: u16,
    sin_addr: u32,
    sin_zero: [u8; 8],
}

impl SockaddrIn {
    const fn new(ip: [u8; 4], port: u16) -> Self {
        Self {
            sin_family: AF_INET,
            sin_port: port.to_be(),
            sin_addr: u32::from_ne_bytes(ip),
            sin_zero: [0; 8],
        }
    }
}

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    let fd = syscall3(41, u64::from(AF_INET), SOCK_STREAM, 0) as i64;
    if fd < 0 {
        fail();
    }
    let fd = fd as u64;

    let server = SockaddrIn::new([10, 0, 2, 2], SERVER_PORT);
    let mut connected = false;
    for _ in 0..CONNECT_RETRIES {
        let result = syscall3(42, fd, address_of(&server), 16) as i64;
        if result == 0 {
            connected = true;
            break;
        }
        if result == -EAGAIN {
            let _ = syscall3(24, 0, 0, 0);
            continue;
        }
        fail();
    }
    if !connected {
        fail();
    }

    let ping = b"ping";
    let mut sent = 0usize;
    for _ in 0..IO_RETRIES {
        let result = syscall3(
            1,
            fd,
            ping[sent..].as_ptr() as u64,
            (ping.len() - sent) as u64,
        ) as i64;
        if result > 0 {
            sent += result as usize;
            if sent == ping.len() {
                break;
            }
            continue;
        }
        if result == -EAGAIN {
            let _ = syscall3(24, 0, 0, 0);
            continue;
        }
        fail();
    }
    if sent != ping.len() {
        fail();
    }

    // Blocking read: no EAGAIN loop. Positive short reads are fine; EOF or
    // an error is fatal.
    let mut buffer = [0u8; 8];
    let mut received = 0usize;
    while received < 4 {
        let result = syscall3(
            0,
            fd,
            buffer[received..].as_mut_ptr() as u64,
            (buffer.len() - received) as u64,
        ) as i64;
        if result <= 0 {
            fail();
        }
        received += result as usize;
    }
    if received != 4 || &buffer[..4] != b"pong" {
        fail();
    }

    let _ = syscall3(3, fd, 0, 0);
    write(b"tcp: ok\n");
    sys_exit(0)
}

fn address_of<T>(value: &T) -> u64 {
    value as *const T as u64
}

fn fail() -> ! {
    write(b"tcp: fail\n");
    sys_exit(1)
}

fn write(bytes: &[u8]) {
    let _ = syscall3(1, 1, bytes.as_ptr() as u64, bytes.len() as u64);
}

fn sys_exit(status: u64) -> ! {
    let _ = syscall3(60, status, 0, 0);
    loop {
        core::hint::spin_loop();
    }
}

fn syscall3(number: u64, a1: u64, a2: u64, a3: u64) -> u64 {
    let result: u64;
    // SAFETY: `syscall` entra al kernel con la ABI Linux x86_64 y vuelve a la
    // instrucción siguiente; rcx y r11 los clobbera la instrucción.
    unsafe {
        core::arch::asm!(
            "syscall",
            inlateout("rax") number => result,
            in("rdi") a1,
            in("rsi") a2,
            in("rdx") a3,
            lateout("rcx") _,
            lateout("r11") _,
            options(nostack),
        );
    }
    result
}
