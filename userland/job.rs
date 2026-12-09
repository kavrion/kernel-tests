//! F2.1 fixture: stop/continue semantics and `wait4` status reporting.
//!
//! A child spins forever. The parent stops it with `SIGSTOP`, expects a
//! `WUNTRACED` status, resumes it with `SIGCONT`, expects a `WCONTINUED`
//! status, stops it again and finally kills it with `SIGKILL`. Success prints
//! `job: ok`; any unexpected status prints `job: fail` and exits 1.

#![no_std]
#![no_main]

use core::panic::PanicInfo;

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    fail()
}

const SYS_WRITE: u64 = 1;
const SYS_SCHED_YIELD: u64 = 24;
const SYS_FORK: u64 = 57;
const SYS_EXIT: u64 = 60;
const SYS_SETPGID: u64 = 109;
const SYS_WAIT4: u64 = 61;
const SYS_KILL: u64 = 62;

const SIGKILL: u64 = 9;
const SIGCONT: u64 = 18;
const SIGSTOP: u64 = 19;

const WNOHANG: u64 = 1;
const WUNTRACED: u64 = 2;
const WCONTINUED: u64 = 8;

const WAIT_SPINS: usize = 500_000;

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    let pid = sys_fork();
    if pid == 0 {
        loop {
            sys_sched_yield();
        }
    }
    if pid < 0 {
        fail();
    }
    if sys_setpgid(pid, pid) < 0 {
        fail();
    }

    if sys_kill(-pid, SIGSTOP) < 0 {
        fail();
    }
    if !wait_stopped(pid, SIGSTOP) {
        fail();
    }

    if sys_kill(-pid, SIGCONT) < 0 {
        fail();
    }
    if !wait_continued(pid) {
        fail();
    }

    if sys_kill(-pid, SIGSTOP) < 0 {
        fail();
    }
    if !wait_stopped(pid, SIGSTOP) {
        fail();
    }

    if sys_kill(-pid, SIGKILL) < 0 {
        fail();
    }
    if !wait_killed(pid, SIGKILL) {
        fail();
    }

    write(b"job: ok\n");
    sys_exit(0)
}

fn fail() -> ! {
    write(b"job: fail\n");
    sys_exit(1)
}

fn wait_stopped(pid: i64, signal: u64) -> bool {
    for _ in 0..WAIT_SPINS {
        let mut status = 0i32;
        let result = sys_wait4(pid, &mut status, WNOHANG | WUNTRACED);
        if result == pid {
            return status & 0xff == 0x7f && ((status >> 8) & 0xff) as u64 == signal;
        }
        if result < 0 {
            return false;
        }
        sys_sched_yield();
    }
    false
}

fn wait_continued(pid: i64) -> bool {
    for _ in 0..WAIT_SPINS {
        let mut status = 0i32;
        let result = sys_wait4(pid, &mut status, WNOHANG | WCONTINUED);
        if result == pid {
            return status == 0xffff;
        }
        if result < 0 {
            return false;
        }
        sys_sched_yield();
    }
    false
}

fn wait_killed(pid: i64, signal: u64) -> bool {
    for _ in 0..WAIT_SPINS {
        let mut status = 0i32;
        let result = sys_wait4(pid, &mut status, WNOHANG);
        if result == pid {
            return status & 0x7f == signal as i32;
        }
        if result < 0 {
            return false;
        }
        sys_sched_yield();
    }
    false
}

fn write(bytes: &[u8]) -> i64 {
    syscall3(SYS_WRITE, 1, bytes.as_ptr() as u64, bytes.len() as u64) as i64
}

fn sys_fork() -> i64 {
    syscall3(SYS_FORK, 0, 0, 0) as i64
}

fn sys_kill(pid: i64, signal: u64) -> i64 {
    syscall3(SYS_KILL, pid as u64, signal, 0) as i64
}

fn sys_setpgid(pid: i64, pgid: i64) -> i64 {
    syscall3(SYS_SETPGID, pid as u64, pgid as u64, 0) as i64
}

fn sys_wait4(pid: i64, status: &mut i32, options: u64) -> i64 {
    syscall4(
        SYS_WAIT4,
        pid as u64,
        status as *mut i32 as u64,
        options,
        0,
    ) as i64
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
