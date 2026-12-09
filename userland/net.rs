//! Fixture UDP: socket, bind efímero, `sendto` y `recvfrom` contra QEMU.
//!
//! Usa syscalls crudas de la ABI Linux x86_64 (rax = número; rdi/rsi/rdx/r10/
//! r8/r9 = argumentos). El servidor de `qemu/net-smoke.py` escucha en
//! `0.0.0.0:45678` del host; el guest envía `ping` a `10.0.2.2:45678` y debe
//! recibir `pong`. `sendto` tolera el ARP pendiente dentro del kernel y
//! `recvfrom` bloquea hasta que llega el datagrama; el fixture no reintenta
//! `EAGAIN`.
//!
//! Marcadores contractuales: `net: ok` y `net: status=0` (este último lo
//! imprime el builtin de la shell tras cosechar el fixture). Cualquier fallo
//! imprime `net: fail` y sale con 1.

#![no_std]
#![no_main]

use core::panic::PanicInfo;

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    sys_exit(1)
}

const AF_INET: u16 = 2;
const SOCK_DGRAM: u64 = 2;
const SERVER_PORT: u16 = 45_678;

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
    let fd = syscall3(41, u64::from(AF_INET), SOCK_DGRAM, 0) as i64;
    if fd < 0 {
        fail();
    }

    // bind(0.0.0.0:0) reserva un puerto efímero y valida el camino bind.
    let any = SockaddrIn::new([0, 0, 0, 0], 0);
    if (syscall3(49, fd as u64, address_of(&any), 16) as i64) < 0 {
        fail();
    }

    // getsockname debe devolver un puerto no nulo y la familia AF_INET.
    let mut local = SockaddrIn::new([0, 0, 0, 0], 0);
    let mut local_len: u32 = 16;
    let named = (syscall3(
        51,
        fd as u64,
        address_of(&mut local),
        address_of(&mut local_len),
    ) as i64)
        >= 0;
    if !named
        || local_len != 16
        || local.sin_family != AF_INET
        || local.sin_port == 0
    {
        fail();
    }

    // sendto tolera ARP sin resolver dentro del kernel: no hay bucle EAGAIN
    // en el fixture.
    let server = SockaddrIn::new([10, 0, 2, 2], SERVER_PORT);
    let ping = b"ping";
    let sent = syscall6(
        44,
        fd as u64,
        ping.as_ptr() as u64,
        ping.len() as u64,
        0,
        address_of(&server),
        16,
    ) as i64;
    if sent != ping.len() as i64 {
        fail();
    }

    // recvfrom bloquea hasta que llega el datagrama y debe devolver el origen
    // 10.0.2.2:45678.
    let mut buffer = [0u8; 32];
    let mut source = SockaddrIn::new([0, 0, 0, 0], 0);
    let mut source_len: u32 = 16;
    let received = syscall6(
        45,
        fd as u64,
        buffer.as_mut_ptr() as u64,
        buffer.len() as u64,
        0,
        address_of(&mut source),
        address_of(&mut source_len),
    ) as i64;
    if received != 4
        || &buffer[..4] != b"pong"
        || source.sin_port != SERVER_PORT.to_be()
        || source.sin_addr != u32::from_ne_bytes([10, 0, 2, 2])
    {
        fail();
    }

    let _ = syscall3(3, fd as u64, 0, 0);
    write(b"net: ok\n");
    sys_exit(0)
}

fn address_of<T>(value: &T) -> u64 {
    value as *const T as u64
}

fn fail() -> ! {
    write(b"net: fail\n");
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

fn syscall6(number: u64, a1: u64, a2: u64, a3: u64, a4: u64, a5: u64, a6: u64) -> u64 {
    let result: u64;
    // SAFETY: `syscall` entra al kernel con la ABI Linux x86_64 y vuelve a la
    // instrucción siguiente; rcx y r11 los clobbera la instrucción. El cuarto,
    // quinto y sexto argumento van en r10, r8 y r9 según esa ABI.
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
