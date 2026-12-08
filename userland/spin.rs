//! Timer-preemption fixture for the L0 userland (x86_64, no_std).
//!
//! `_start` burns a long, optimizer-resistant loop entirely in ring 3: no
//! syscalls, no allocation and no external crates. Only after the loop does it
//! write `spin done\n` to stdout and exit with status 0. The `spin` builtin of
//! the shell forks it and prints `spin: parent alive` right after `fork`, so
//! the parent keeps making progress while the child is still spinning once the
//! kernel's timer hook preempts ring-3 tasks. Without preemption the child
//! keeps the CPU until the loop finishes and the parent only runs afterwards.

#![no_std]
#![no_main]

use core::panic::PanicInfo;

const SYS_WRITE: u64 = 1;
const SYS_EXIT: u64 = 60;

/// Iterations of the userspace busy loop.
///
/// Large enough to span many timer ticks on the kernel quantum and small
/// enough to finish in bounded time. The kernel configures a short,
/// uncalibrated LAPIC tick (`TIMER_INITIAL_COUNT = 100_000`, divide-by-16), so
/// the loop exceeds it comfortably even on fast QEMU/TCG hosts. Tune this
/// constant if the timer period changes again.
const SPIN_ITERS: u64 = 300_000_000;

/// Naked entry point kept at the start of `.text` by the linker script.
///
/// The loop deliberately contains no syscalls: only a timer interrupt can
/// deschedule this task while it runs.
#[unsafe(naked)]
#[unsafe(no_mangle)]
#[unsafe(link_section = ".text._start")]
pub extern "C" fn _start() -> ! {
    core::arch::naked_asm!(
        "xor ebp, ebp",
        "and rsp, -16",
        "call {spin_main}",
        "ud2",
        spin_main = sym spin_main,
    )
}

extern "C" fn spin_main() -> ! {
    let mut counter: u64 = 0;
    while counter < SPIN_ITERS {
        // `black_box` makes every iteration observable to the compiler, so the
        // loop cannot be folded away or hoisted out of the spin. This is the
        // whole body: no syscall, no yield, no shared state.
        counter = core::hint::black_box(counter).wrapping_add(1);
    }
    // Keep the final value live so the loop result is not considered dead.
    core::hint::black_box(counter);

    write(b"spin done\n");
    sys_exit(0)
}

/// Writes `bytes` to stdout (fd 1), ignoring short writes: the fixture only
/// checks that the marker reaches the console.
fn write(bytes: &[u8]) {
    let _ = syscall3(SYS_WRITE, 1, bytes.as_ptr() as u64, bytes.len() as u64);
}

fn sys_exit(status: u64) -> ! {
    let _ = syscall3(SYS_EXIT, status, 0, 0);
    loop {
        core::hint::spin_loop();
    }
}

/// Issues one syscall with three arguments.
///
/// The call sites only pass `write`/`exit` with valid pointers and lengths, so
/// the wrapper stays safe and confines the inline assembly here.
fn syscall3(number: u64, a1: u64, a2: u64, a3: u64) -> u64 {
    let result: u64;
    // SAFETY: `syscall` enters the kernel with the Linux x86_64 ABI and
    // returns to the next instruction; rcx and r11 are clobbered.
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

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    sys_exit(1)
}
