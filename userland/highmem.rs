//! F2 fixture: high user region, anonymous `mmap`/`munmap`/`mprotect`,
//! `EFAULT` validation and `SIGSEGV` on user page faults.
//!
//! The fixture uses the native x86_64 Linux ABI (`syscall`, rax = number;
//! rdi/rsi/rdx/r10/r8/r9 = arguments; a negative return value is -errno).
//! Every unexpected result prints `highmem: fail` and exits 1; only the full
//! sequence prints `highmem: ok` and exits 0.
//!
//! Sequence:
//! 1. anonymous RW `mmap` lands in the high region and every page holds data;
//! 2. anonymous private W+X `mmap` and `mprotect` transitions (RW->RWX,
//!    RX->RW) succeed, matching Linux for libffi/ctypes/JITs;
//! 3. a child writing a read-only page dies with `SIGSEGV`;
//! 4. a child reading an unmapped page dies with `SIGSEGV`;
//! 5. `write(1, unmapped_high, 1)` returns `EFAULT`;
//! 6. `MAP_FIXED` at a fixed high address maps and unmaps one page.

#![no_std]
#![no_main]

use core::panic::PanicInfo;

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    fail()
}

const SYS_WRITE: u64 = 1;
const SYS_MMAP: u64 = 9;
const SYS_MPROTECT: u64 = 10;
const SYS_MUNMAP: u64 = 11;
const SYS_SCHED_YIELD: u64 = 24;
const SYS_FORK: u64 = 57;
const SYS_EXIT: u64 = 60;
const SYS_WAIT4: u64 = 61;

const PROT_READ: u64 = 1;
const PROT_WRITE: u64 = 2;
const PROT_EXEC: u64 = 4;

const MAP_PRIVATE: u64 = 2;
const MAP_FIXED: u64 = 0x10;
const MAP_ANONYMOUS: u64 = 0x20;

const WNOHANG: u64 = 1;

const EFAULT: i64 = 14;
const SIGSEGV: i32 = 11;

const PAGE_SIZE: u64 = 4096;
const MAP_SIZE: u64 = 64 * 1024;
const HIGH_REGION_SIZE: u64 = 4 * 1024 * 1024 * 1024;

/// Base of the high user region (64 GiB).
const USER_HIGH_BASE: u64 = 0x0000_0010_0000_0000;
/// Unmapped address inside the high region used for the `EFAULT` check.
const EFAULT_ADDRESS: u64 = USER_HIGH_BASE + 0x0200_0000;
/// Fixed mapping used by the `MAP_FIXED` check.
const FIXED_ADDRESS: u64 = USER_HIGH_BASE + 0x0100_0000;

const PATTERN_SEED: u64 = 0x9e37_79b9_7f4a_7c15;
const FIXED_PATTERN: u64 = 0xdead_beef_cafe_babe;

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    // 1. Anonymous RW mapping inside the high region; write and read back one
    //    word on every page.
    let mapping = sys_mmap(
        0,
        MAP_SIZE,
        PROT_READ | PROT_WRITE,
        MAP_PRIVATE | MAP_ANONYMOUS,
        -1,
        0,
    );
    if mapping < 0 {
        fail();
    }
    let base = mapping as u64;
    if base < USER_HIGH_BASE || base >= USER_HIGH_BASE + HIGH_REGION_SIZE {
        fail();
    }
    let pages = MAP_SIZE / PAGE_SIZE;
    for page in 0..pages {
        let address = (base + page * PAGE_SIZE) as *mut u64;
        let value = base ^ (page as u64).wrapping_mul(PATTERN_SEED);
        // SAFETY: the anonymous RW mapping spans MAP_SIZE bytes and `address`
        // points to the first word of a page inside it.
        unsafe {
            core::ptr::write_volatile(address, core::hint::black_box(value));
        }
    }
    for page in 0..pages {
        let address = (base + page * PAGE_SIZE) as *const u64;
        let expected = base ^ (page as u64).wrapping_mul(PATTERN_SEED);
        // SAFETY: same live mapping as above; the read touches an initialized
        // word at the start of a mapped page.
        let value = unsafe { core::ptr::read_volatile(address) };
        if core::hint::black_box(value) != expected {
            fail();
        }
    }

    // 2. Linux-compatible W^X: anonymous private RWX mappings are allowed.
    let wx = sys_mmap(
        0,
        PAGE_SIZE,
        PROT_READ | PROT_WRITE | PROT_EXEC,
        MAP_PRIVATE | MAP_ANONYMOUS,
        -1,
        0,
    );
    if wx < 0 {
        fail();
    }
    let wx_ptr = wx as *mut u64;
    // SAFETY: the anonymous mapping is one readable and writable page.
    unsafe {
        core::ptr::write_volatile(wx_ptr, core::hint::black_box(FIXED_PATTERN));
    }
    // SAFETY: same live one-page mapping; read back the word just written.
    let wx_value = unsafe { core::ptr::read_volatile(wx_ptr) };
    if core::hint::black_box(wx_value) != FIXED_PATTERN {
        fail();
    }
    if sys_munmap(wx as u64, PAGE_SIZE) != 0 {
        fail();
    }

    // 2b. mprotect transitions on an anonymous private VMA: RW -> RWX -> RX
    //     -> RW must all succeed.
    let transitions = sys_mmap(
        0,
        PAGE_SIZE,
        PROT_READ | PROT_WRITE,
        MAP_PRIVATE | MAP_ANONYMOUS,
        -1,
        0,
    );
    if transitions < 0 {
        fail();
    }
    let transitions_ptr = transitions as *mut u64;
    // SAFETY: the anonymous mapping is one readable and writable page.
    unsafe {
        core::ptr::write_volatile(transitions_ptr, core::hint::black_box(PATTERN_SEED));
    }
    if sys_mprotect(
        transitions as u64,
        PAGE_SIZE,
        PROT_READ | PROT_WRITE | PROT_EXEC,
    ) != 0
    {
        fail();
    }
    // SAFETY: the page is still readable and writable after mprotect(RWX).
    let value = unsafe { core::ptr::read_volatile(transitions_ptr) };
    if core::hint::black_box(value) != PATTERN_SEED {
        fail();
    }
    if sys_mprotect(transitions as u64, PAGE_SIZE, PROT_READ | PROT_EXEC) != 0 {
        fail();
    }
    if sys_mprotect(transitions as u64, PAGE_SIZE, PROT_READ | PROT_WRITE) != 0 {
        fail();
    }
    // SAFETY: the page is writable again after mprotect(RW).
    unsafe {
        core::ptr::write_volatile(transitions_ptr, core::hint::black_box(FIXED_PATTERN));
    }
    if sys_munmap(transitions as u64, PAGE_SIZE) != 0 {
        fail();
    }

    // 3. Fork a child that writes the first page after mprotect(PROT_READ):
    //    the parent must reap it as killed by SIGSEGV.
    if sys_mprotect(base, PAGE_SIZE, PROT_READ) != 0 {
        fail();
    }
    let first = base as *mut u8;
    let pid = sys_fork();
    if pid < 0 {
        fail();
    }
    if pid == 0 {
        // SAFETY: the page is mapped read-only on purpose; a correct kernel
        // must deliver SIGSEGV before the store completes, so the child never
        // reaches the failure marker as a normal exit.
        unsafe {
            core::ptr::write_volatile(first, 0xa5);
        }
        fail();
    }
    if wait_child(pid) & 0x7f != SIGSEGV {
        fail();
    }

    // 4. Drop the whole mapping and fork a child that reads the first
    //    address: the parent must reap it as killed by SIGSEGV.
    if sys_munmap(base, MAP_SIZE) != 0 {
        fail();
    }
    let pid = sys_fork();
    if pid < 0 {
        fail();
    }
    if pid == 0 {
        // SAFETY: the address is unmapped on purpose; a correct kernel must
        // deliver SIGSEGV instead of returning a value.
        let value = unsafe { core::ptr::read_volatile(first) };
        core::hint::black_box(value);
        fail();
    }
    if wait_child(pid) & 0x7f != SIGSEGV {
        fail();
    }

    // 5. A syscall with an unmapped high buffer must fail with EFAULT; the
    //    address is never dereferenced from user mode.
    let written = sys_write(1, EFAULT_ADDRESS, 1);
    if written != -EFAULT {
        fail();
    }

    // 6. MAP_FIXED at a fixed high address must map exactly one writable page.
    let fixed = sys_mmap(
        FIXED_ADDRESS,
        PAGE_SIZE,
        PROT_READ | PROT_WRITE,
        MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED,
        -1,
        0,
    );
    if fixed != FIXED_ADDRESS as i64 {
        fail();
    }
    let fixed_ptr = FIXED_ADDRESS as *mut u64;
    // SAFETY: MAP_FIXED mapped one RW page at FIXED_ADDRESS.
    unsafe {
        core::ptr::write_volatile(fixed_ptr, core::hint::black_box(FIXED_PATTERN));
    }
    // SAFETY: same live one-page mapping; read back the word just written.
    let value = unsafe { core::ptr::read_volatile(fixed_ptr) };
    if core::hint::black_box(value) != FIXED_PATTERN {
        fail();
    }
    if sys_munmap(FIXED_ADDRESS, PAGE_SIZE) != 0 {
        fail();
    }

    write(b"highmem: ok\n");
    sys_exit(0)
}

/// Reap `pid` with `wait4(WNOHANG)` + `sched_yield` and return its raw wait
/// status. Any wait error is a fixture failure.
fn wait_child(pid: i64) -> i32 {
    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            fail();
        }
        if reaped == pid {
            return status;
        }
        sys_sched_yield();
    }
}

fn fail() -> ! {
    write(b"highmem: fail\n");
    sys_exit(1)
}

fn write(bytes: &[u8]) -> i64 {
    sys_write(1, bytes.as_ptr() as u64, bytes.len() as u64)
}

fn sys_write(fd: u64, buffer: u64, len: u64) -> i64 {
    syscall3(SYS_WRITE, fd, buffer, len) as i64
}

fn sys_mmap(address: u64, length: u64, prot: u64, flags: u64, fd: i64, offset: u64) -> i64 {
    syscall6(SYS_MMAP, address, length, prot, flags, fd as u64, offset) as i64
}

fn sys_mprotect(address: u64, length: u64, prot: u64) -> i64 {
    syscall3(SYS_MPROTECT, address, length, prot) as i64
}

fn sys_munmap(address: u64, length: u64) -> i64 {
    syscall3(SYS_MUNMAP, address, length, 0) as i64
}

fn sys_fork() -> i64 {
    syscall3(SYS_FORK, 0, 0, 0) as i64
}

fn sys_wait4(pid: i64, status: &mut i32, options: u64) -> i64 {
    syscall4(SYS_WAIT4, pid as u64, status as *mut i32 as u64, options, 0) as i64
}

fn sys_sched_yield() {
    let _ = syscall3(SYS_SCHED_YIELD, 0, 0, 0);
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
    // SAFETY: `syscall` enters the kernel with the Linux x86_64 ABI and returns
    // to the next instruction; the fourth argument goes in r10 and rcx/r11 are
    // clobbered by the instruction.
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

fn syscall6(number: u64, a1: u64, a2: u64, a3: u64, a4: u64, a5: u64, a6: u64) -> u64 {
    let result: u64;
    // SAFETY: `syscall` enters the kernel with the Linux x86_64 ABI and returns
    // to the next instruction; the fourth, fifth and sixth arguments go in
    // r10, r8 and r9, and rcx/r11 are clobbered by the instruction.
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
