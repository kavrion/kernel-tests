//! F4.2b virtio-input evdev acceptance fixture.
//!
//! Opens `/dev/input/event0`, verifies `EVIOCGVERSION`, `EVIOCGID`,
//! `EVIOCGNAME(256)`, the `EV_BITS(EV_SYN)` type bitmap and the
//! `EV_BITS(EV_KEY)` key bitmap, then waits in `poll(POLLIN)` for a key and
//! scans the 24-byte `input_event` records for `EV_KEY`/`KEY_A`/press.
//!
//! Markers consumed by `qemu/input-smoke.py`:
//! `input: name=<name>`, `input: bits ok`, `input: key ok`, `input: ok`.
//! A failed step prints `input: fail step=<n>` and exits 1.

#![no_std]
#![no_main]

use core::panic::PanicInfo;

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    fail(0)
}

const SYS_READ: u64 = 0;
const SYS_CLOSE: u64 = 3;
const SYS_POLL: u64 = 7;
const SYS_IOCTL: u64 = 16;
const SYS_WRITE: u64 = 1;
const SYS_EXIT: u64 = 60;
const SYS_OPENAT: u64 = 257;

const AT_FDCWD: i64 = -100;
const O_RDONLY: u64 = 0;
const POLLIN: i16 = 0x0001;
const POLL_TIMEOUT_MS: i32 = 15_000;
const EVENT_BYTES: usize = 24;
const KEY_A: u16 = 30;
const EV_KEY: u16 = 1;
const KEY_PRESS: i32 = 1;
const EV_VERSION: i32 = 0x0001_0001;

const EVIOCGVERSION: u64 = 0x8004_4501;
const EVIOCGID: u64 = 0x8008_4502;
const EVIOCGNAME_256: u64 = 0x8100_4506;
const EVIOCGBIT_EV: u64 = 0x8004_4520;
const EVIOCGBIT_KEY: u64 = 0x8060_4521;

/// x86_64 `struct pollfd`.
#[repr(C)]
struct PollFd {
    fd: i32,
    events: i16,
    revents: i16,
}

/// x86_64 Linux `struct input_event`.
#[repr(C)]
#[derive(Clone, Copy, Default)]
struct InputEvent {
    sec: i64,
    usec: i64,
    type_: u16,
    code: u16,
    value: i32,
}

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    let path = b"/dev/input/event0\0";
    let fd = sys_openat(AT_FDCWD, path, O_RDONLY, 0);
    if fd < 0 {
        fail(1);
    }

    let mut version: i32 = 0;
    if sys_ioctl(fd, EVIOCGVERSION, &mut version as *mut i32 as u64) < 0
        || version != EV_VERSION
    {
        fail(2);
    }

    let mut ids = [0u8; 8];
    if sys_ioctl(fd, EVIOCGID, ids.as_mut_ptr() as u64) < 0 {
        fail(3);
    }

    let mut name = [0u8; 256];
    if sys_ioctl(fd, EVIOCGNAME_256, name.as_mut_ptr() as u64) < 0 {
        fail(4);
    }
    let mut name_len = 0;
    while name_len < name.len() && name[name_len] != 0 {
        name_len += 1;
    }
    if name_len == 0 {
        fail(4);
    }
    write(b"input: name=");
    write(&name[..name_len]);
    write(b"\n");

    // EV_SYN (0) and EV_KEY (1) must be advertised.
    let mut ev_bits = [0u8; 4];
    if sys_ioctl(fd, EVIOCGBIT_EV, ev_bits.as_mut_ptr() as u64) < 0
        || ev_bits[0] & 0x03 != 0x03
    {
        fail(5);
    }
    // KEY_A = 30 must be supported: byte 3, bit 6.
    let mut key_bits = [0u8; 96];
    if sys_ioctl(fd, EVIOCGBIT_KEY, key_bits.as_mut_ptr() as u64) < 0
        || key_bits[KEY_A as usize / 8] & (1 << (KEY_A % 8)) == 0
    {
        fail(6);
    }
    write(b"input: bits ok\n");

    let mut fds = [PollFd {
        fd: fd as i32,
        events: POLLIN,
        revents: 0,
    }];
    let ready = sys_poll(&mut fds, 1, POLL_TIMEOUT_MS);
    if ready <= 0 || fds[0].revents & POLLIN == 0 {
        fail(7);
    }

    let mut buffer = [0u8; EVENT_BYTES * 8];
    let mut found = false;
    let mut attempts = 0;
    while attempts < 16 && !found {
        let read = sys_read(fd, &mut buffer);
        if read < EVENT_BYTES as i64 {
            fail(8);
        }
        let count = read as usize / EVENT_BYTES;
        for index in 0..count {
            let start = index * EVENT_BYTES;
            let event = decode(&buffer[start..start + EVENT_BYTES]);
            if event.type_ == EV_KEY && event.code == KEY_A && event.value == KEY_PRESS {
                found = true;
            }
        }
        attempts += 1;
    }
    if !found {
        fail(9);
    }
    write(b"input: key ok\n");
    let _ = sys_close(fd);
    write(b"input: ok\n");
    sys_exit(0)
}

fn decode(bytes: &[u8]) -> InputEvent {
    InputEvent {
        sec: i64::from_le_bytes([
            bytes[0], bytes[1], bytes[2], bytes[3], bytes[4], bytes[5], bytes[6], bytes[7],
        ]),
        usec: i64::from_le_bytes([
            bytes[8], bytes[9], bytes[10], bytes[11], bytes[12], bytes[13], bytes[14], bytes[15],
        ]),
        type_: u16::from_le_bytes([bytes[16], bytes[17]]),
        code: u16::from_le_bytes([bytes[18], bytes[19]]),
        value: i32::from_le_bytes([bytes[20], bytes[21], bytes[22], bytes[23]]),
    }
}

fn fail(step: u64) -> ! {
    write(b"input: fail step=");
    write_u64(step);
    write(b"\n");
    sys_exit(1)
}

fn write(bytes: &[u8]) {
    let _ = syscall3(SYS_WRITE, 1, bytes.as_ptr() as u64, bytes.len() as u64);
}

fn write_u64(value: u64) {
    let mut digits = [0u8; 20];
    let mut cursor = digits.len();
    let mut rest = value;
    loop {
        cursor -= 1;
        digits[cursor] = b'0' + (rest % 10) as u8;
        rest /= 10;
        if rest == 0 {
            break;
        }
    }
    write(&digits[cursor..]);
}

fn sys_openat(dirfd: i64, path: &[u8], flags: u64, mode: u64) -> i64 {
    syscall4(
        SYS_OPENAT,
        dirfd as u64,
        path.as_ptr() as u64,
        flags,
        mode,
    ) as i64
}

fn sys_read(fd: i64, buffer: &mut [u8]) -> i64 {
    syscall3(
        SYS_READ,
        fd as u64,
        buffer.as_mut_ptr() as u64,
        buffer.len() as u64,
    ) as i64
}

fn sys_ioctl(fd: i64, request: u64, arg: u64) -> i64 {
    syscall3(SYS_IOCTL, fd as u64, request, arg) as i64
}

fn sys_poll(fds: &mut [PollFd], nfds: u64, timeout_ms: i32) -> i64 {
    syscall3(
        SYS_POLL,
        fds.as_mut_ptr() as u64,
        nfds,
        timeout_ms as i64 as u64,
    ) as i64
}

fn sys_close(fd: i64) -> i64 {
    syscall3(SYS_CLOSE, fd as u64, 0, 0) as i64
}

fn sys_exit(status: u64) -> ! {
    let _ = syscall3(SYS_EXIT, status, 0, 0);
    loop {
        core::hint::spin_loop();
    }
}

fn syscall3(number: u64, a1: u64, a2: u64, a3: u64) -> u64 {
    let result: u64;
    // SAFETY: `syscall` enters the kernel with the Linux x86_64 ABI and returns
    // to the next instruction; rcx and r11 are clobbered by the instruction.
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

fn syscall4(number: u64, a1: u64, a2: u64, a3: u64, a4: u64) -> u64 {
    let result: u64;
    // SAFETY: as in `syscall3`; the fourth argument goes in r10 per the ABI.
    unsafe {
        core::arch::asm!(
            "syscall",
            inlateout("rax") number => result,
            in("rdi") a1,
            in("rsi") a2,
            in("rdx") a3,
            in("r10") a4,
            lateout("rcx") _,
            lateout("r11") _,
            options(nostack),
        );
    }
    result
}
