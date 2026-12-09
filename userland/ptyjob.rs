//! F2.1 fixture: bash job control over a pseudo-terminal.
//!
//! The fixture opens `/dev/ptmx`, unlocks the slave with `TIOCSPTLCK`, gets the
//! slave number with `TIOCGPTN`, opens `/dev/pts/<N>`, forks, and runs
//! `bash -i` on the slave after `setsid` + `TIOCSCTTY` + `dup2`. The parent
//! then validates `SIGWINCH`, Ctrl-Z stop, `jobs`, `bg`, `fg`, a second stop,
//! killing the resumed job and `exit`. Success prints `ptyjob: ok\n`; failures print
//! `ptyjob: fail <step> [<errno>]\n`.
//!
//! Syscalls use the native x86_64 Linux ABI (rax = number, rdi/rsi/rdx/r10).

#![no_std]
#![no_main]

use core::panic::PanicInfo;

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    sys_exit(1)
}

const AT_FDCWD: i64 = -100;
const O_RDWR: u64 = 2;
const POLLIN: i16 = 0x0001;
const TIOCSCTTY: u64 = 0x540e;
const TIOCSWINSZ: u64 = 0x5414;
const TIOCGPTN: u64 = 0x8004_5430;
const TIOCSPTLCK: u64 = 0x4004_5431;
const WNOHANG: u64 = 1;
const SIGKILL: u64 = 9;

const PATH_MAX: usize = 64;
const PATH_PREFIX: &[u8] = b"/dev/pts/";
const POLL_ATTEMPTS: usize = 600;
const POLL_TIMEOUT_MS: i64 = 100;
const WAIT_SPINS: usize = 500_000;

/// `struct pollfd` (8 bytes on x86_64).
#[repr(C)]
struct PollFd {
    fd: i32,
    events: i16,
    revents: i16,
}

/// `struct winsize` used by `TIOCSWINSZ`.
#[repr(C)]
struct WinSize {
    ws_row: u16,
    ws_col: u16,
    ws_xpixel: u16,
    ws_ypixel: u16,
}

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    let master = sys_open(b"/dev/ptmx", O_RDWR);
    if master < 0 {
        fail(b"open-master", master);
    }

    let mut unlock: i32 = 0;
    let result = sys_ioctl(master, TIOCSPTLCK, &mut unlock as *mut i32 as u64);
    if result < 0 {
        fail(b"unlock", result);
    }

    let mut number: u32 = 0;
    let result = sys_ioctl(master, TIOCGPTN, &mut number as *mut u32 as u64);
    if result < 0 {
        fail(b"ptnum", result);
    }

    let mut path = [0u8; PATH_MAX];
    let mut index = PATH_PREFIX.len();
    path[..index].copy_from_slice(PATH_PREFIX);
    let mut digits = [0u8; 10];
    let mut digit_count = 0;
    let mut value = number;
    loop {
        digits[digit_count] = b'0' + (value % 10) as u8;
        value /= 10;
        digit_count += 1;
        if value == 0 {
            break;
        }
    }
    if index + digit_count >= path.len() {
        fail_step(b"path");
    }
    for offset in 0..digit_count {
        path[index] = digits[digit_count - 1 - offset];
        index += 1;
    }

    let slave = sys_open(&path[..index], O_RDWR);
    if slave < 0 {
        fail(b"open-slave", slave);
    }

    let pid = sys_fork();
    if pid < 0 {
        fail(b"fork", pid);
    }
    if pid == 0 {
        child(master, slave);
    }

    parent(master, slave, pid)
}

/// Child side: become a session leader, claim the slave as controlling tty,
/// redirect stdio and replace the image with `bash -i`.
fn child(master: i64, slave: i64) -> ! {
    let result = syscall3(112, 0, 0, 0) as i64;
    if result < 0 {
        fail(b"setsid", result);
    }

    let result = sys_ioctl(slave, TIOCSCTTY, 0);
    if result < 0 {
        fail(b"ctty", result);
    }

    for target in 0..=2u64 {
        let result = syscall3(33, slave as u64, target, 0) as i64;
        if result < 0 {
            fail(b"dup2", result);
        }
    }

    let _ = sys_close(master);
    let _ = sys_close(slave);

    let path = b"/usr/bin/bash\0";
    let arg0 = b"bash\0";
    let arg1 = b"-i\0";
    let env0 = b"TERM=dumb\0";
    let env1 = b"PS1=job$ \0";
    let argv: [u64; 3] = [arg0.as_ptr() as u64, arg1.as_ptr() as u64, 0];
    let envp: [u64; 3] = [env0.as_ptr() as u64, env1.as_ptr() as u64, 0];
    let result = syscall3(
        59,
        path.as_ptr() as u64,
        argv.as_ptr() as u64,
        envp.as_ptr() as u64,
    ) as i64;
    fail(b"exec", result)
}

/// Parent side: drive the terminal and verify the echoed command and output.
fn parent(master: i64, slave: i64, pid: i64) -> ! {
    let _ = sys_close(slave);

    if !expect(master, b"job$ ", 200) {
        fail_step(b"prompt");
    }
    if !command_expect(master, b"echo r1'ea'dy\n", b"r1eady", 200) {
        fail_step(b"ready");
    }

    // Install a SIGWINCH handler and verify it before changing the size.
    if !command_expect(
        master,
        b"trap 'echo w4\"in\"ch' WINCH; echo t5'ra'p-ok\n",
        b"t5rap-ok",
        200,
    ) {
        fail_step(b"trap");
    }
    let size = WinSize {
        ws_row: 40,
        ws_col: 120,
        ws_xpixel: 0,
        ws_ypixel: 0,
    };
    let result = sys_ioctl(master, TIOCSWINSZ, &size as *const WinSize as u64);
    if result < 0 {
        fail(b"winsz", result);
    }
    if !expect(master, b"w4inch", 200) {
        fail_step(b"winch");
    }

    // Stop a foreground job with Ctrl-Z and list it. A bash child spinning in
    // userspace stays alive long enough to exercise every job-control path.
    if !command_expect(master, b"bash -c 'while :; do :; done'\n", b"while", 200) {
        fail_step(b"start");
    }
    drain(master, 20);
    let _ = write_all(master, &[0x1a]);
    if !expect(master, b"Stopped", 200) {
        fail_step(b"stop");
    }
    if !command_expect(
        master,
        b"jobs | grep -q Stopped && echo s3'top'-listed\n",
        b"s3top-listed",
        200,
    ) {
        fail_step(b"jobs");
    }

    // Move it to the background and require a Running entry.
    if !command_expect(master, b"bg\n", b"bg", 200) {
        fail_step(b"bg");
    }
    if !command_expect(
        master,
        b"jobs | grep -q Running && echo r4'un'-listed\n",
        b"r4un-listed",
        200,
    ) {
        fail_step(b"running");
    }

    // Foreground it again, stop it once more and kill the stopped job.
    if !command_expect(master, b"fg\n", b"fg", 200) {
        fail_step(b"fg");
    }
    drain(master, 30);
    let _ = write_all(master, &[0x1a]);
    if !expect(master, b"Stopped", 200) {
        fail_step(b"fg-stop");
    }
    // Resume the stopped job, kill it and reap it from the shell.
    if !command_expect(master, b"bg\n", b"bg", 200) {
        fail_step(b"fg-bg");
    }
    if !command_expect(
        master,
        b"kill -9 %1; wait %1; echo k1''lled\n",
        b"k1lled",
        200,
    ) {
        fail_step(b"fg-kill");
    }

    let _ = write_all(master, b"exit\n");
    let mut status: i32 = 0;
    let mut reaped = false;
    for _ in 0..WAIT_SPINS {
        let result = sys_wait4(pid, &mut status, WNOHANG);
        if result < 0 {
            fail(b"wait", result);
        }
        if result == pid {
            reaped = true;
            break;
        }
        sys_sched_yield();
    }
    if !reaped {
        let _ = syskill(pid, SIGKILL);
        for _ in 0..WAIT_SPINS {
            let result = sys_wait4(pid, &mut status, WNOHANG);
            if result == pid {
                reaped = true;
                break;
            }
            sys_sched_yield();
        }
    }
    if !reaped {
        fail_step(b"wait");
    }

    let code = (status >> 8) & 0xff;
    let signal = status & 0x7f;
    if code == 0 && (signal == 0 || signal == 0x7f) {
        write(b"ptyjob: ok\n");
        sys_exit(0)
    }
    fail_raw(b"status", status)
}

/// Send `command` and wait for `marker` in new output.
fn command_expect(master: i64, command: &[u8], marker: &[u8], attempts: usize) -> bool {
    if write_all(master, command) < 0 {
        return false;
    }
    expect(master, marker, attempts)
}

/// Read new output until `marker` appears; mirror the transcript to stdout.
fn expect(master: i64, marker: &[u8], attempts: usize) -> bool {
    let mut received = [0u8; 512];
    let mut matched = 0usize;
    for _ in 0..attempts {
        let mut fds = [PollFd {
            fd: master as i32,
            events: POLLIN,
            revents: 0,
        }];
        let ready = sys_poll(&mut fds, 1, POLL_TIMEOUT_MS);
        if ready < 0 {
            return false;
        }
        if ready == 0 || fds[0].revents & POLLIN == 0 {
            continue;
        }
        let read = sys_read(master, &mut received);
        if read <= 0 {
            return false;
        }
        let read = read as usize;
        let _ = syscall3(1, 1, received.as_ptr() as u64, read as u64);
        for &byte in &received[..read] {
            if byte == marker[matched] {
                matched += 1;
                if matched == marker.len() {
                    return true;
                }
            } else {
                matched = usize::from(byte == marker[0]);
            }
        }
    }
    false
}

/// Discard available output for a short grace period.
fn drain(master: i64, iterations: usize) {
    let mut received = [0u8; 512];
    for _ in 0..iterations {
        let mut fds = [PollFd {
            fd: master as i32,
            events: POLLIN,
            revents: 0,
        }];
        let ready = sys_poll(&mut fds, 1, POLL_TIMEOUT_MS);
        if ready <= 0 || fds[0].revents & POLLIN == 0 {
            continue;
        }
        let read = sys_read(master, &mut received);
        if read <= 0 {
            return;
        }
        let _ = syscall3(1, 1, received.as_ptr() as u64, read as u64);
    }
}

fn fail(step: &[u8], result: i64) -> ! {
    write(b"ptyjob: fail ");
    write(step);
    write(b" ");
    write_u64(result.unsigned_abs());
    write(b"\n");
    sys_exit(1)
}

fn fail_step(step: &[u8]) -> ! {
    write(b"ptyjob: fail ");
    write(step);
    write(b"\n");
    sys_exit(1)
}

fn fail_raw(step: &[u8], status: i32) -> ! {
    write(b"ptyjob: fail ");
    write(step);
    write(b" ");
    write_u64((status as u32) as u64);
    write(b"\n");
    sys_exit(1)
}

fn write(bytes: &[u8]) {
    let _ = syscall3(1, 1, bytes.as_ptr() as u64, bytes.len() as u64);
}

fn write_all(fd: i64, bytes: &[u8]) -> i64 {
    let mut offset = 0usize;
    while offset < bytes.len() {
        let result = syscall3(
            1,
            fd as u64,
            bytes[offset..].as_ptr() as u64,
            (bytes.len() - offset) as u64,
        ) as i64;
        if result < 0 {
            return result;
        }
        if result == 0 {
            return -5;
        }
        offset += result as usize;
    }
    0
}

fn write_u64(mut value: u64) {
    if value == 0 {
        write(b"0");
        return;
    }
    let mut digits = [0u8; 20];
    let mut len = 0;
    while value > 0 {
        digits[len] = b'0' + (value % 10) as u8;
        value /= 10;
        len += 1;
    }
    let mut out = [0u8; 20];
    for index in 0..len {
        out[index] = digits[len - 1 - index];
    }
    write(&out[..len]);
}

fn sys_open(path: &[u8], flags: u64) -> i64 {
    if path.len() >= PATH_MAX {
        return -36;
    }
    let mut buffer = [0u8; PATH_MAX];
    buffer[..path.len()].copy_from_slice(path);
    // The remaining zero at buffer[path.len()] terminates the path, which
    // stays valid in this frame for the duration of the syscall.
    syscall3(257, AT_FDCWD as u64, buffer.as_ptr() as u64, flags) as i64
}

fn sys_ioctl(fd: i64, request: u64, arg: u64) -> i64 {
    syscall3(16, fd as u64, request, arg) as i64
}

fn sys_close(fd: i64) -> i64 {
    syscall3(3, fd as u64, 0, 0) as i64
}

fn sys_read(fd: i64, buffer: &mut [u8]) -> i64 {
    syscall3(
        0,
        fd as u64,
        buffer.as_mut_ptr() as u64,
        buffer.len() as u64,
    ) as i64
}

fn sys_fork() -> i64 {
    syscall3(57, 0, 0, 0) as i64
}

fn sys_poll(fds: &mut [PollFd; 1], nfds: u64, timeout_ms: i64) -> i64 {
    syscall3(7, fds.as_mut_ptr() as u64, nfds, timeout_ms as u64) as i64
}

fn sys_wait4(pid: i64, status: &mut i32, options: u64) -> i64 {
    syscall4(61, pid as u64, status as *mut i32 as u64, options, 0) as i64
}

fn syskill(pid: i64, signal: u64) -> i64 {
    syscall3(62, pid as u64, signal, 0) as i64
}

fn sys_sched_yield() {
    let _ = syscall3(24, 0, 0, 0);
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
