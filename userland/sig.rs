//! POSIX signal fixture for the L0 userland (x86_64, no_std).
//!
//! Exercises the basic signal path without libc:
//!
//! * `rt_sigaction` (13) installs `handler` for `SIGUSR1` with the kernel
//!   `struct sigaction` (`[u64; 4]`: handler, flags, restorer, mask) and a
//!   `sigsetsize` of 8 bytes.
//! * `kill(getpid(), SIGUSR1)` must deliver the signal on the way back from the
//!   syscall: `handler` records the signal number in `HANDLED` and returns to
//!   `restorer`, which issues `rt_sigreturn` (15) so the interrupted context
//!   resumes right after `kill`.
//! * `SIGTERM` is set to `SIG_IGN`; `kill(getpid(), SIGTERM)` must leave the
//!   process alive.
//!
//! Markers: `sig handler ok` and `sig ignore ok`; success exits 0. On failure
//! the fixture prints `sig handler fail` (or the failing syscall path) plus
//! `sig: fail` and exits 1.

#![no_std]
#![no_main]

use core::panic::PanicInfo;
use core::sync::atomic::{AtomicI32, Ordering};

const SYS_WRITE: u64 = 1;
const SYS_RT_SIGACTION: u64 = 13;
const SYS_RT_SIGRETURN: u64 = 15;
const SYS_GETPID: u64 = 39;
const SYS_EXIT: u64 = 60;
const SYS_KILL: u64 = 62;

const SIGUSR1: u64 = 10;
const SIGTERM: u64 = 15;
const SIG_IGN: u64 = 1;

/// `sigsetsize` accepted by `rt_sigaction` for the 64-bit kernel sigset.
const SIGSET_SIZE: u64 = 8;

/// Signal number recorded by `handler`; 0 means no signal was delivered.
static HANDLED: AtomicI32 = AtomicI32::new(0);

/// Kernel view of `struct sigaction` on x86_64: four `u64` words.
///
/// `handler` is a function pointer, `restorer` is executed when the handler
/// returns, and `mask` is the signal set blocked while the handler runs.
/// `flags = 0` selects no `SA_*` modifier; this kernel reads `restorer`
/// unconditionally.
#[repr(C)]
struct KernelSigAction {
    handler: u64,
    flags: u64,
    restorer: u64,
    mask: u64,
}

const _: () = assert!(core::mem::size_of::<KernelSigAction>() == 32);

/// Naked signal restorer installed by `rt_sigaction`.
///
/// The kernel returns from `handler` into this stub with `rsp` pointing at the
/// saved `InterruptFrame` (the restorer word was already popped by `ret`).
/// `rt_sigreturn` (15) rebuilds the interrupted context from that frame.
#[unsafe(naked)]
#[unsafe(no_mangle)]
pub extern "C" fn restorer() -> ! {
    core::arch::naked_asm!(
        "mov eax, {nr}",
        "syscall",
        "ud2",
        nr = const SYS_RT_SIGRETURN,
    )
}

/// Signal handler: records the delivered signal number and returns.
///
/// Returning lands in [`restorer`], not in the interrupted code, so the kernel
/// frame is restored through `rt_sigreturn`.
extern "C" fn handler(sig: i32) {
    HANDLED.store(sig, Ordering::SeqCst);
}

/// Naked entry point: align the stack, call the Rust body and trap if it ever
/// returns.
#[unsafe(naked)]
#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    core::arch::naked_asm!(
        "xor ebp, ebp",
        "and rsp, -16",
        "call {main}",
        "ud2",
        main = sym sig_main,
    )
}

/// Installs the handler, delivers `SIGUSR1`, checks `SIG_IGN` and exits.
extern "C" fn sig_main() -> ! {
    let action = KernelSigAction {
        handler: handler as *const () as u64,
        flags: 0,
        restorer: restorer as *const () as u64,
        mask: 0,
    };
    // rt_sigaction(13, SIGUSR1, &action, NULL, 8).
    let result = syscall4(
        SYS_RT_SIGACTION,
        SIGUSR1,
        &action as *const KernelSigAction as u64,
        0,
        SIGSET_SIZE,
    ) as i64;
    if result < 0 {
        fail();
    }

    let pid = sys_getpid();
    if pid < 0 {
        fail();
    }
    if sys_kill(pid, SIGUSR1) < 0 {
        fail();
    }
    // The kernel delivers pending signals on the exit hook of the syscall, so
    // the handler (and its rt_sigreturn) must have run before kill returns.
    if HANDLED.load(Ordering::SeqCst) != SIGUSR1 as i32 {
        write(b"sig handler fail\n");
        fail();
    }
    write(b"sig handler ok\n");

    let ignore = KernelSigAction {
        handler: SIG_IGN,
        flags: 0,
        restorer: 0,
        mask: 0,
    };
    // rt_sigaction(13, SIGTERM, &ignore, NULL, 8).
    let result = syscall4(
        SYS_RT_SIGACTION,
        SIGTERM,
        &ignore as *const KernelSigAction as u64,
        0,
        SIGSET_SIZE,
    ) as i64;
    if result < 0 {
        fail();
    }
    // If SIG_IGN is honored the process survives and reaches the marker; a
    // kernel that kills on SIGTERM never prints it.
    if sys_kill(pid, SIGTERM) < 0 {
        fail();
    }
    write(b"sig ignore ok\n");

    sys_exit(0)
}

/// Reports a fixture failure and exits with status 1.
fn fail() -> ! {
    write(b"sig: fail\n");
    sys_exit(1)
}

/// Writes `bytes` to stdout (fd 1), ignoring short writes.
fn write(bytes: &[u8]) {
    let _ = syscall3(SYS_WRITE, 1, bytes.as_ptr() as u64, bytes.len() as u64);
}

fn sys_exit(status: u64) -> ! {
    let _ = syscall3(SYS_EXIT, status, 0, 0);
    loop {
        core::hint::spin_loop();
    }
}

fn sys_getpid() -> i64 {
    syscall3(SYS_GETPID, 0, 0, 0) as i64
}

fn sys_kill(pid: i64, signal: u64) -> i64 {
    syscall3(SYS_KILL, pid as u64, signal, 0) as i64
}

/// Issues one syscall with three arguments.
///
/// The call sites only pass valid pointers and small integers, so the wrapper
/// stays safe and confines the inline assembly here.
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

/// Issues one syscall with four arguments; `rt_sigaction` needs `sigsetsize`
/// in `r10`, per the Linux x86_64 ABI.
fn syscall4(number: u64, a1: u64, a2: u64, a3: u64, a4: u64) -> u64 {
    let result: u64;
    // SAFETY: `syscall` enters the kernel with the Linux x86_64 ABI and returns
    // to the next instruction; rcx and r11 are clobbered by the instruction.
    // The fourth argument goes in r10, per that ABI.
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

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    sys_exit(1)
}
