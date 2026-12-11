//! TCP server fixture: socket, bind, listen, accept, read and reply.
//!
//! Uses raw Linux x86_64 ABI syscalls (rax = number; rdi/rsi/rdx/r10/r8/r9 =
//! arguments). Listens on `0.0.0.0:45679`; QEMU user-mode forwards that guest
//! port to the host `127.0.0.1:45682` with `hostfwd=tcp::45682-:45679`. The
//! fixture waits for one connection, reads a request line, replies
//! `tcp-server: hello\n`, closes, and requires the peer to have sent
//! `hello\n` before printing `tcp-server: ok`.
//!
//! `accept` blocks through `Pending::NetAccept`; `write` accepts at most one
//! MSS per call, so an `EAGAIN` yields the CPU and retries. Contract markers:
//! `tcp-server: ok` and `tcp-server: status=0` (the latter is printed by the
//! shell builtin). Any failure prints `tcp-server: fail` and exits 1.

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
const BACKLOG: u64 = 8;
const EAGAIN: i64 = 11;
const WRITE_RETRIES: u64 = 200_000;
const REQUEST_MAX: usize = 64;
const REPLY: &[u8] = b"tcp-server: hello\n";

/// `struct sockaddr_in` (16 bytes on x86_64).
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
    let listener = fd as u64;

    let local = SockaddrIn::new([0, 0, 0, 0], SERVER_PORT);
    if (syscall3(49, listener, address_of(&local), 16) as i64) < 0 {
        fail();
    }
    if (syscall3(50, listener, BACKLOG, 0) as i64) < 0 {
        fail();
    }

    // accept(43) blocks until the host completes the handshake; addr and
    // addrlen may be NULL.
    let fd = syscall3(43, listener, 0, 0) as i64;
    if fd < 0 {
        fail();
    }
    let client = fd as u64;

    let mut request = [0u8; REQUEST_MAX];
    let mut received = 0usize;
    while received < request.len() {
        let result = syscall3(
            0,
            client,
            request[received..].as_mut_ptr() as u64,
            (request.len() - received) as u64,
        ) as i64;
        if result <= 0 {
            fail();
        }
        received += result as usize;
        if request[..received].contains(&b'\n') {
            break;
        }
    }
    if !request[..received].starts_with(b"hello") {
        fail();
    }

    let mut sent = 0usize;
    for _ in 0..WRITE_RETRIES {
        let result = syscall3(
            1,
            client,
            REPLY[sent..].as_ptr() as u64,
            (REPLY.len() - sent) as u64,
        ) as i64;
        if result > 0 {
            sent += result as usize;
            if sent == REPLY.len() {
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
    if sent != REPLY.len() {
        fail();
    }

    let _ = syscall3(3, client, 0, 0);
    let _ = syscall3(3, listener, 0, 0);
    write(b"tcp-server: ok\n");
    sys_exit(0)
}

fn address_of<T>(value: &T) -> u64 {
    value as *const T as u64
}

fn fail() -> ! {
    write(b"tcp-server: fail\n");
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
    // SAFETY: `syscall` enters the kernel with the Linux x86_64 ABI and
    // returns to the next instruction; the instruction clobbers rcx and r11.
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
