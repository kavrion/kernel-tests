//! F2 fixture: blocking `poll` and `epoll_wait` over anonymous pipes.
//!
//! Phase 1 creates a pipe, forks a child that spins for a while and then writes
//! `poll ok\n`; the parent closes the write end, calls `poll(read_fd, POLLIN,
//! -1)` and must sleep in the kernel until the child writes. Phase 2 repeats
//! the same exchange with `epoll_create1`/`epoll_ctl`/`epoll_wait`. The parent
//! reads and verifies the payload before printing the success marker.
//!
//! Syscalls use the native x86_64 Linux ABI (rax = number, rdi/rsi/rdx/r10).

#![no_std]
#![no_main]

use core::panic::PanicInfo;

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    sys_exit(1)
}

/// `struct pollfd` (8 bytes on x86_64).
#[repr(C)]
struct PollFd {
    fd: i32,
    events: i16,
    revents: i16,
}

/// `struct epoll_event` (packed, 12 bytes on x86_64).
#[repr(C, packed)]
#[derive(Clone, Copy)]
struct EpollEvent {
    events: u32,
    data: u64,
}

const POLLIN: i16 = 0x0001;
const EPOLL_CTL_ADD: u64 = 1;
const EPOLL_EVENT_SIZE: usize = 12;

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    // --- poll ------------------------------------------------------------
    let mut first = [0i32; 2];
    if sys_pipe2(&mut first, 0) < 0 {
        fail();
    }
    let pid = sys_fork();
    if pid < 0 {
        fail();
    }
    if pid == 0 {
        let _ = sys_close(first[0] as i64);
        spin_before_write();
        write_fd(first[1], b"poll ok\n");
        sys_exit(0);
    }
    let _ = sys_close(first[1] as i64);

    let mut fds = [PollFd {
        fd: first[0],
        events: POLLIN,
        revents: 0,
    }];
    let ready = sys_poll(&mut fds, 1, -1);
    if ready != 1 || fds[0].revents & POLLIN == 0 {
        fail();
    }
    let mut buffer = [0u8; 8];
    if sys_read(first[0], &mut buffer) != 8 || &buffer != b"poll ok\n" {
        fail();
    }
    write(b"poll ok\n");
    let _ = sys_close(first[0] as i64);

    // --- epoll -----------------------------------------------------------
    let mut second = [0i32; 2];
    if sys_pipe2(&mut second, 0) < 0 {
        fail();
    }
    let pid = sys_fork();
    if pid < 0 {
        fail();
    }
    if pid == 0 {
        let _ = sys_close(second[0] as i64);
        spin_before_write();
        write_fd(second[1], b"epoll ok\n");
        sys_exit(0);
    }
    let _ = sys_close(second[1] as i64);

    let epfd = sys_epoll_create1(0);
    if epfd < 0 {
        fail();
    }
    let interest = EpollEvent {
        events: POLLIN as u32,
        data: 0x1234_5678,
    };
    if sys_epoll_ctl(epfd, EPOLL_CTL_ADD, second[0] as u64, &interest) < 0 {
        fail();
    }
    let mut events = [EpollEvent {
        events: 0,
        data: 0,
    }];
    let count = sys_epoll_wait(epfd, &mut events, 1, -1);
    if count != 1
        || events[0].events & POLLIN as u32 == 0
        || events[0].data != 0x1234_5678
    {
        fail();
    }
    let mut buffer = [0u8; 9];
    if sys_read(second[0], &mut buffer) != 9 || &buffer != b"epoll ok\n" {
        fail();
    }
    write(b"epoll ok\n");
    let _ = sys_close(second[0] as i64);
    let _ = sys_close(epfd);

    sys_exit(0)
}

/// Burn enough ring-3 time for the parent to reach its blocking syscall.
fn spin_before_write() {
    let mut value = 0u64;
    for index in 0..100_000_000u64 {
        value = value.wrapping_add(core::hint::black_box(index));
    }
    core::hint::black_box(value);
}

fn fail() -> ! {
    write(b"poll fail\n");
    sys_exit(1)
}

fn write(bytes: &[u8]) {
    let _ = syscall3(1, 1, bytes.as_ptr() as u64, bytes.len() as u64);
}

fn write_fd(fd: i32, bytes: &[u8]) {
    let _ = syscall3(1, fd as u64, bytes.as_ptr() as u64, bytes.len() as u64);
}

fn sys_read(fd: i32, buffer: &mut [u8]) -> i64 {
    syscall3(
        0,
        fd as u64,
        buffer.as_mut_ptr() as u64,
        buffer.len() as u64,
    ) as i64
}

fn sys_close(fd: i64) -> i64 {
    syscall3(3, fd as u64, 0, 0) as i64
}

fn sys_pipe2(fds: &mut [i32; 2], flags: u64) -> i64 {
    syscall3(293, fds.as_mut_ptr() as u64, flags, 0) as i64
}

fn sys_fork() -> i64 {
    syscall3(57, 0, 0, 0) as i64
}

/// `poll(fds, nfds, timeout_ms)`: negative timeout waits forever.
fn sys_poll(fds: &mut [PollFd; 1], nfds: u64, timeout_ms: i64) -> i64 {
    syscall3(
        7,
        fds.as_mut_ptr() as u64,
        nfds,
        timeout_ms as u64,
    ) as i64
}

fn sys_epoll_create1(flags: u64) -> i64 {
    syscall3(291, flags, 0, 0) as i64
}

fn sys_epoll_ctl(epfd: i64, op: u64, fd: u64, event: &EpollEvent) -> i64 {
    syscall4(
        233,
        epfd as u64,
        op,
        fd,
        event as *const EpollEvent as u64,
    ) as i64
}

fn sys_epoll_wait(epfd: i64, events: &mut [EpollEvent; 1], maxevents: u64, timeout_ms: i64) -> i64 {
    syscall4(
        232,
        epfd as u64,
        events.as_mut_ptr() as u64,
        maxevents,
        timeout_ms as u64,
    ) as i64
}

fn sys_exit(status: u64) -> ! {
    let _ = syscall3(60, status, 0, 0);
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

/// Keep the packed layout assertion available at compile time.
const _: () = assert!(core::mem::size_of::<EpollEvent>() == EPOLL_EVENT_SIZE);
