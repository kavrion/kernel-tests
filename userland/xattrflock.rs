//! F3.1-b fixture: extended attributes and advisory `flock` locks.
//!
//! Exercises fsetxattr/fgetxattr/flistxattr/fremovexattr and the path variants,
//! then checks LOCK_SH/LOCK_EX/LOCK_NB/LOCK_UN, dup sharing and a blocking
//! wake-up between a parent and a forked child. Success prints `xattrflock: ok`.

#![no_std]
#![no_main]

use core::panic::PanicInfo;

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    fail()
}

const SYS_READ: u64 = 0;
const SYS_WRITE: u64 = 1;
const SYS_CLOSE: u64 = 3;
const SYS_PIPE: u64 = 22;
const SYS_SCHED_YIELD: u64 = 24;
const SYS_DUP: u64 = 32;
const SYS_FORK: u64 = 57;
const SYS_EXIT: u64 = 60;
const SYS_WAIT4: u64 = 61;
const SYS_FLOCK: u64 = 73;
const SYS_SETXATTR: u64 = 188;
const SYS_GETXATTR: u64 = 191;
const SYS_LISTXATTR: u64 = 194;
const SYS_REMOVEXATTR: u64 = 197;
const SYS_OPENAT: u64 = 257;
const SYS_MKDIRAT: u64 = 258;
const SYS_UNLINKAT: u64 = 263;

const AT_FDCWD: i64 = -100;
const AT_REMOVEDIR: u64 = 0x200;
const O_RDWR: u64 = 2;
const O_CREAT: u64 = 0o100;

const EAGAIN: i64 = 11;
const EEXIST: i64 = 17;
const ENODATA: i64 = 61;

const LOCK_SH: u64 = 1;
const LOCK_EX: u64 = 2;
const LOCK_NB: u64 = 4;
const LOCK_UN: u64 = 8;

const XATTR_CREATE: u64 = 1;
const XATTR_REPLACE: u64 = 2;

const FILE: &[u8] = b"/tmp/xafl/f\0";
const LOCK: &[u8] = b"/tmp/xafl/lock\0";
const NAME: &[u8] = b"user.k\0";
const PATH_NAME: &[u8] = b"user.p\0";

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    cleanup();
    if sys_mkdir(b"/tmp/xafl\0", 0o755) != 0 {
        fail();
    }

    let fd = sys_open(FILE, O_CREAT | O_RDWR);
    if fd < 0 {
        fail();
    }
    if sys_setxattr_fd(fd, NAME, b"v1", 0) != 0 {
        fail();
    }
    if sys_getxattr_fd(fd, NAME, 0, 0) != 2 {
        fail();
    }
    let mut value = [0u8; 2];
    if sys_getxattr_fd(fd, NAME, value.as_mut_ptr() as u64, 2) != 2 || &value != b"v1" {
        fail();
    }
    let list_len = sys_listxattr_fd(fd, 0, 0);
    if list_len != 7 {
        fail();
    }
    let mut names = [0u8; 7];
    if sys_listxattr_fd(fd, names.as_mut_ptr() as u64, 7) != 7 || &names != b"user.k\0" {
        fail();
    }
    if sys_setxattr_fd(fd, NAME, b"v2", XATTR_REPLACE) != 0 {
        fail();
    }
    if sys_setxattr_fd(fd, NAME, b"v3", XATTR_CREATE) != -EEXIST {
        fail();
    }
    if sys_removexattr_fd(fd, NAME) != 0 {
        fail();
    }
    if sys_getxattr_fd(fd, NAME, 0, 0) != -ENODATA {
        fail();
    }

    if sys_setxattr_path(FILE, PATH_NAME, b"p", 0) != 0 {
        fail();
    }
    if sys_getxattr_path(FILE, PATH_NAME, 0, 0) != 1 {
        fail();
    }
    if sys_listxattr_path(FILE, 0, 0) != 7 {
        fail();
    }
    if sys_removexattr_path(FILE, PATH_NAME) != 0 {
        fail();
    }
    if sys_close(fd) != 0 {
        fail();
    }

    let a = sys_open(LOCK, O_CREAT | O_RDWR);
    let b = sys_open(LOCK, O_CREAT | O_RDWR);
    if a < 0 || b < 0 {
        fail();
    }
    if sys_flock(a, LOCK_EX | LOCK_NB) != 0 {
        fail();
    }
    if sys_flock(b, LOCK_EX | LOCK_NB) != -EAGAIN {
        fail();
    }
    if sys_flock(a, LOCK_UN) != 0 {
        fail();
    }
    if sys_flock(b, LOCK_EX | LOCK_NB) != 0 {
        fail();
    }
    if sys_flock(b, LOCK_UN) != 0 {
        fail();
    }
    // A dup shares the open-file-description owner: closing the original does
    // not release the shared lock.
    if sys_flock(a, LOCK_SH) != 0 {
        fail();
    }
    let duplicate = sys_dup(a);
    if duplicate < 0 || sys_close(a) != 0 {
        fail();
    }
    if sys_flock(b, LOCK_EX | LOCK_NB) != -EAGAIN {
        fail();
    }
    if sys_close(duplicate) != 0 {
        fail();
    }
    if sys_flock(b, LOCK_EX | LOCK_NB) != 0 {
        fail();
    }

    // Parent keeps LOCK_EX on b; the child opens its own description and
    // blocks until the parent unlocks.
    let mut pipe = [0i32; 2];
    if sys_pipe(pipe.as_mut_ptr() as u64) != 0 {
        fail();
    }
    let pid = sys_fork();
    if pid == 0 {
        let _ = sys_close(pipe[0] as i64);
        let child = sys_open(LOCK, O_RDWR);
        if child < 0 || sys_flock(child, LOCK_EX | LOCK_NB) != -EAGAIN {
            child_fail(pipe[1]);
        }
        if write_to(pipe[1] as i64, b"t") != 1 {
            child_fail(pipe[1]);
        }
        if sys_flock(child, LOCK_EX) != 0 {
            child_fail(pipe[1]);
        }
        let _ = write_to(pipe[1] as i64, b"g");
        sys_exit(0)
    }
    if pid < 0 {
        fail();
    }
    let _ = sys_close(pipe[1] as i64);
    let mut byte = [0u8; 1];
    if sys_read(pipe[0] as i64, byte.as_mut_ptr() as u64, 1) != 1 || byte[0] != b't' {
        fail();
    }
    for _ in 0..50_000 {
        sys_sched_yield();
    }
    if sys_flock(b, LOCK_UN) != 0 {
        fail();
    }
    if sys_read(pipe[0] as i64, byte.as_mut_ptr() as u64, 1) != 1 || byte[0] != b'g' {
        fail();
    }
    let _ = sys_close(pipe[0] as i64);
    let mut status = 0i32;
    if sys_wait4(pid, &mut status, 0) != pid || status != 0 {
        fail();
    }

    if sys_close(b) != 0 {
        fail();
    }
    cleanup();
    write(b"xattrflock: ok\n");
    sys_exit(0)
}

fn cleanup() {
    let _ = sys_unlink(FILE);
    let _ = sys_unlink(LOCK);
    let _ = sys_unlinkat(AT_FDCWD, b"/tmp/xafl\0", AT_REMOVEDIR);
}

fn fail() -> ! {
    write(b"xattrflock: fail\n");
    sys_exit(1)
}

fn child_fail(write_fd: i32) -> ! {
    let _ = write_to(write_fd as i64, b"f");
    sys_exit(1)
}

fn write(bytes: &[u8]) -> i64 {
    write_to(1, bytes)
}

fn write_to(fd: i64, bytes: &[u8]) -> i64 {
    syscall6(
        SYS_WRITE,
        fd as u64,
        bytes.as_ptr() as u64,
        bytes.len() as u64,
        0,
        0,
        0,
    ) as i64
}

fn sys_read(fd: i64, buffer: u64, len: u64) -> i64 {
    syscall6(SYS_READ, fd as u64, buffer, len, 0, 0, 0) as i64
}

fn sys_open(path: &[u8], flags: u64) -> i64 {
    syscall6(
        SYS_OPENAT,
        AT_FDCWD as u64,
        path.as_ptr() as u64,
        flags,
        0o644,
        0,
        0,
    ) as i64
}

fn sys_close(fd: i64) -> i64 {
    syscall6(SYS_CLOSE, fd as u64, 0, 0, 0, 0, 0) as i64
}

fn sys_mkdir(path: &[u8], mode: u64) -> i64 {
    syscall6(
        SYS_MKDIRAT,
        AT_FDCWD as u64,
        path.as_ptr() as u64,
        mode,
        0,
        0,
        0,
    ) as i64
}

fn sys_unlink(path: &[u8]) -> i64 {
    syscall6(
        SYS_UNLINKAT,
        AT_FDCWD as u64,
        path.as_ptr() as u64,
        0,
        0,
        0,
        0,
    ) as i64
}

fn sys_unlinkat(dirfd: i64, path: &[u8], flags: u64) -> i64 {
    syscall6(
        SYS_UNLINKAT,
        dirfd as u64,
        path.as_ptr() as u64,
        flags,
        0,
        0,
        0,
    ) as i64
}

fn sys_setxattr_fd(fd: i64, name: &[u8], value: &[u8], flags: u64) -> i64 {
    syscall6(
        190,
        fd as u64,
        name.as_ptr() as u64,
        value.as_ptr() as u64,
        value.len() as u64,
        flags,
        0,
    ) as i64
}

fn sys_getxattr_fd(fd: i64, name: &[u8], value: u64, size: u64) -> i64 {
    syscall6(
        193,
        fd as u64,
        name.as_ptr() as u64,
        value,
        size,
        0,
        0,
    ) as i64
}

fn sys_listxattr_fd(fd: i64, list: u64, size: u64) -> i64 {
    syscall6(196, fd as u64, list, size, 0, 0, 0) as i64
}

fn sys_removexattr_fd(fd: i64, name: &[u8]) -> i64 {
    syscall6(199, fd as u64, name.as_ptr() as u64, 0, 0, 0, 0) as i64
}

fn sys_setxattr_path(path: &[u8], name: &[u8], value: &[u8], flags: u64) -> i64 {
    syscall6(
        SYS_SETXATTR,
        path.as_ptr() as u64,
        name.as_ptr() as u64,
        value.as_ptr() as u64,
        value.len() as u64,
        flags,
        0,
    ) as i64
}

fn sys_getxattr_path(path: &[u8], name: &[u8], value: u64, size: u64) -> i64 {
    syscall6(
        SYS_GETXATTR,
        path.as_ptr() as u64,
        name.as_ptr() as u64,
        value,
        size,
        0,
        0,
    ) as i64
}

fn sys_removexattr_path(path: &[u8], name: &[u8]) -> i64 {
    syscall6(
        SYS_REMOVEXATTR,
        path.as_ptr() as u64,
        name.as_ptr() as u64,
        0,
        0,
        0,
        0,
    ) as i64
}

fn sys_listxattr_path(path: &[u8], list: u64, size: u64) -> i64 {
    syscall6(SYS_LISTXATTR, path.as_ptr() as u64, list, size, 0, 0, 0) as i64
}

fn sys_flock(fd: i64, operation: u64) -> i64 {
    syscall6(SYS_FLOCK, fd as u64, operation, 0, 0, 0, 0) as i64
}

fn sys_dup(fd: i64) -> i64 {
    syscall6(SYS_DUP, fd as u64, 0, 0, 0, 0, 0) as i64
}

fn sys_pipe(pipe: u64) -> i64 {
    syscall6(SYS_PIPE, pipe, 0, 0, 0, 0, 0) as i64
}

fn sys_fork() -> i64 {
    syscall6(SYS_FORK, 0, 0, 0, 0, 0, 0) as i64
}

fn sys_wait4(pid: i64, status: &mut i32, options: u64) -> i64 {
    syscall6(
        SYS_WAIT4,
        pid as u64,
        status as *mut i32 as u64,
        options,
        0,
        0,
        0,
    ) as i64
}

fn sys_sched_yield() {
    let _ = syscall6(SYS_SCHED_YIELD, 0, 0, 0, 0, 0, 0);
}

fn sys_exit(status: u64) -> ! {
    let _ = syscall6(SYS_EXIT, status, 0, 0, 0, 0, 0);
    loop {
        core::hint::spin_loop();
    }
}

fn syscall6(number: u64, a1: u64, a2: u64, a3: u64, a4: u64, a5: u64, a6: u64) -> u64 {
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
