//! F3.1-b fixture: relative `*at` syscalls through a real directory descriptor.
//!
//! Opens `/tmp` with `openat(AT_FDCWD, O_RDONLY|O_DIRECTORY)` and then creates,
//! stats, links, renames, chmods, chowns and touches entries relative to that
//! descriptor. Success prints `fsat: ok`; any unexpected result prints
//! `fsat: fail` and exits 1.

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
const SYS_MMAP: u64 = 9;
const SYS_MUNMAP: u64 = 11;
const SYS_EXIT: u64 = 60;
const SYS_CHDIR: u64 = 80;
const SYS_OPENAT: u64 = 257;
const SYS_MKDIRAT: u64 = 258;
const SYS_FCHOWNAT: u64 = 260;
const SYS_NEWFSTATAT: u64 = 262;
const SYS_UNLINKAT: u64 = 263;
const SYS_RENAMEAT: u64 = 264;
const SYS_LINKAT: u64 = 265;
const SYS_SYMLINKAT: u64 = 266;
const SYS_READLINKAT: u64 = 267;
const SYS_FCHMODAT: u64 = 268;
const SYS_UTIMENSAT: u64 = 280;

const AT_FDCWD: i64 = -100;
const AT_REMOVEDIR: u64 = 0x200;
const O_RDONLY: u64 = 0;
const O_RDWR: u64 = 2;
const O_CREAT: u64 = 0o100;
const O_DIRECTORY: u64 = 0o200000;
const PROT_READ_WRITE: u64 = 3;
const MAP_PRIVATE_ANON: u64 = 0x22;
const PAGE_SIZE: u64 = 4096;

const EBADF: i64 = 9;
const ENOTDIR: i64 = 20;

#[repr(C)]
struct Timespec {
    tv_sec: i64,
    tv_nsec: i64,
}

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    let dir = sys_openat(AT_FDCWD, b"/tmp\0", O_RDONLY | O_DIRECTORY, 0);
    if dir < 0 {
        fail();
    }

    // Best-effort cleanup of a previous failed run.
    let _ = sys_unlinkat(dir, b"fsat/sub/link\0", 0);
    let _ = sys_unlinkat(dir, b"fsat/moved\0", 0);
    let _ = sys_unlinkat(dir, b"fsat/hard\0", 0);
    let _ = sys_unlinkat(dir, b"fsat/a\0", 0);
    let _ = sys_unlinkat(dir, b"fsat/sub\0", AT_REMOVEDIR);
    let _ = sys_unlinkat(dir, b"fsat\0", AT_REMOVEDIR);

    // Page-crossing pathnames: a user string that starts near the end of one
    // page and ends in the next one must be copied whole, not truncated to the
    // chunk that contains the NUL.
    let mapping = sys_mmap(
        0,
        3 * PAGE_SIZE,
        PROT_READ_WRITE,
        MAP_PRIVATE_ANON,
        -1,
        0,
    );
    if mapping < 0 {
        fail();
    }
    let mapping_base = mapping as u64;
    let crossing = mapping_base + PAGE_SIZE - 8;
    let crossing_dir = mapping_base + PAGE_SIZE - 7;
    let crossing_next = mapping_base + 2 * PAGE_SIZE - 8;

    let _ = sys_unlinkat(AT_FDCWD, b"/tmp/uc/a\0", 0);
    let _ = sys_unlinkat(AT_FDCWD, b"/tmp/uc/b\0", 0);
    let _ = sys_unlinkat(AT_FDCWD, b"/tmp/uc\0", AT_REMOVEDIR);

    put(crossing_dir, b"/tmp/uc\0");
    if sys_mkdirat_raw(AT_FDCWD, crossing_dir, 0o755) != 0 {
        fail();
    }
    put(crossing, b"/tmp/uc/a\0");
    let file = sys_openat_raw(AT_FDCWD, crossing, O_CREAT | O_RDWR, 0o644);
    if file < 0 {
        fail();
    }
    if write_to(file, b"cross\n") != 6 {
        fail();
    }
    if sys_close(file) != 0 {
        fail();
    }
    // A full-path stat proves the kernel did not act on the truncated suffix
    // (for example the relative path "a" resolved to "/a").
    let mut crossing_stat = [0u64; 18];
    if sys_newfstatat(
        AT_FDCWD,
        b"/tmp/uc/a\0",
        crossing_stat.as_mut_ptr() as u64,
        0,
    ) != 0
    {
        fail();
    }
    put(crossing_next, b"/tmp/uc/b\0");
    if sys_renameat_raw(AT_FDCWD, crossing, AT_FDCWD, crossing_next) != 0 {
        fail();
    }
    put(crossing, b"/tmp/uc/b\0");
    let file = sys_openat_raw(AT_FDCWD, crossing, O_RDONLY, 0);
    if file < 0 {
        fail();
    }
    let mut readback = [0u8; 8];
    if read_from(file, &mut readback) != 6 {
        fail();
    }
    if sys_close(file) != 0 {
        fail();
    }
    for (index, byte) in b"cross\n".iter().enumerate() {
        if readback[index] != *byte {
            fail();
        }
    }
    put(crossing_dir, b"/tmp/uc\0");
    if sys_chdir_raw(crossing_dir) != 0 {
        fail();
    }
    let relative = sys_openat(AT_FDCWD, b"b\0", O_RDONLY, 0);
    if relative < 0 {
        fail();
    }
    if sys_close(relative) != 0 {
        fail();
    }
    if sys_chdir(b"/\0") != 0 {
        fail();
    }
    put(crossing, b"/tmp/uc/b\0");
    if sys_unlinkat_raw(AT_FDCWD, crossing, 0) != 0 {
        fail();
    }
    put(crossing_dir, b"/tmp/uc\0");
    if sys_unlinkat_raw(AT_FDCWD, crossing_dir, AT_REMOVEDIR) != 0 {
        fail();
    }
    if sys_munmap(mapping_base, 3 * PAGE_SIZE) != 0 {
        fail();
    }

    if sys_mkdirat(dir, b"fsat\0", 0o755) != 0 {
        fail();
    }
    let file = sys_openat(dir, b"fsat/a\0", O_CREAT | O_RDWR, 0o644);
    if file < 0 {
        fail();
    }
    if write_to(file, b"fsat\n") != 5 {
        fail();
    }
    if sys_close(file) != 0 {
        fail();
    }

    let mut stat = [0u64; 18];
    if sys_newfstatat(dir, b"fsat/a\0", stat.as_mut_ptr() as u64, 0) != 0 {
        fail();
    }
    if sys_mkdirat(dir, b"fsat/sub\0", 0o755) != 0 {
        fail();
    }
    if sys_symlinkat(b"a\0", dir, b"fsat/sub/link\0") != 0 {
        fail();
    }
    let mut target = [0u8; 16];
    let length = sys_readlinkat(
        dir,
        b"fsat/sub/link\0",
        target.as_mut_ptr() as u64,
        target.len() as u64,
    );
    if length != 1 || target[0] != b'a' {
        fail();
    }
    if sys_linkat(dir, b"fsat/a\0", dir, b"fsat/hard\0", 0) != 0 {
        fail();
    }
    if sys_renameat(dir, b"fsat/hard\0", dir, b"fsat/moved\0") != 0 {
        fail();
    }
    if sys_fchmodat(dir, b"fsat/a\0", 0o600) != 0 {
        fail();
    }
    if sys_fchownat(dir, b"fsat/a\0", 1000, 1000, 0) != 0 {
        fail();
    }
    let times = [
        Timespec {
            tv_sec: 1_234_567_890,
            tv_nsec: 0,
        },
        Timespec {
            tv_sec: 1_234_567_890,
            tv_nsec: 0,
        },
    ];
    if sys_utimensat(dir, b"fsat/a\0", times.as_ptr() as u64, 0) != 0 {
        fail();
    }

    // Closed descriptors are EBADF; regular files are not directories.
    if sys_openat(file, b"fsat/a\0", O_RDONLY, 0) != -EBADF {
        fail();
    }
    let regular = sys_openat(dir, b"fsat/a\0", O_RDONLY, 0);
    if regular < 0 {
        fail();
    }
    if sys_openat(regular, b"x\0", O_RDONLY, 0) != -ENOTDIR {
        fail();
    }
    if sys_close(regular) != 0 {
        fail();
    }

    // Absolute paths ignore the descriptor, even an invalid one.
    let absolute = sys_openat(424242, b"/hello.txt\0", O_RDONLY, 0);
    if absolute < 0 {
        fail();
    }
    if sys_close(absolute) != 0 {
        fail();
    }

    if sys_unlinkat(dir, b"fsat/sub/link\0", 0) != 0 {
        fail();
    }
    if sys_unlinkat(dir, b"fsat/moved\0", 0) != 0 {
        fail();
    }
    if sys_unlinkat(dir, b"fsat/a\0", 0) != 0 {
        fail();
    }
    if sys_unlinkat(dir, b"fsat/sub\0", AT_REMOVEDIR) != 0 {
        fail();
    }
    if sys_unlinkat(dir, b"fsat\0", AT_REMOVEDIR) != 0 {
        fail();
    }
    if sys_close(dir) != 0 {
        fail();
    }

    write(b"fsat: ok\n");
    sys_exit(0)
}

fn fail() -> ! {
    write(b"fsat: fail\n");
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

fn read_from(fd: i64, buffer: &mut [u8]) -> i64 {
    syscall6(
        SYS_READ,
        fd as u64,
        buffer.as_mut_ptr() as u64,
        buffer.len() as u64,
        0,
        0,
        0,
    ) as i64
}

fn put(address: u64, bytes: &[u8]) {
    // SAFETY: `address` points inside the anonymous mapping created in
    // `_start` and `bytes` is copied into it before any syscall uses it.
    unsafe {
        core::ptr::copy_nonoverlapping(
            bytes.as_ptr(),
            address as *mut u8,
            bytes.len(),
        );
    }
}

fn sys_mmap(addr: u64, len: u64, prot: u64, flags: u64, fd: i64, offset: u64) -> i64 {
    syscall6(
        SYS_MMAP,
        addr,
        len,
        prot,
        flags,
        fd as u64,
        offset,
    ) as i64
}

fn sys_munmap(addr: u64, len: u64) -> i64 {
    syscall6(SYS_MUNMAP, addr, len, 0, 0, 0, 0) as i64
}

fn sys_chdir(path: &[u8]) -> i64 {
    syscall6(SYS_CHDIR, path.as_ptr() as u64, 0, 0, 0, 0, 0) as i64
}

fn sys_openat(dirfd: i64, path: &[u8], flags: u64, mode: u64) -> i64 {
    syscall6(
        SYS_OPENAT,
        dirfd as u64,
        path.as_ptr() as u64,
        flags,
        mode,
        0,
        0,
    ) as i64
}

fn sys_openat_raw(dirfd: i64, path: u64, flags: u64, mode: u64) -> i64 {
    syscall6(SYS_OPENAT, dirfd as u64, path, flags, mode, 0, 0) as i64
}

fn sys_mkdirat_raw(dirfd: i64, path: u64, mode: u64) -> i64 {
    syscall6(SYS_MKDIRAT, dirfd as u64, path, mode, 0, 0, 0) as i64
}

fn sys_unlinkat_raw(dirfd: i64, path: u64, flags: u64) -> i64 {
    syscall6(SYS_UNLINKAT, dirfd as u64, path, flags, 0, 0, 0) as i64
}

fn sys_renameat_raw(olddirfd: i64, oldpath: u64, newdirfd: i64, newpath: u64) -> i64 {
    syscall6(
        SYS_RENAMEAT,
        olddirfd as u64,
        oldpath,
        newdirfd as u64,
        newpath,
        0,
        0,
    ) as i64
}

fn sys_chdir_raw(path: u64) -> i64 {
    syscall6(SYS_CHDIR, path, 0, 0, 0, 0, 0) as i64
}

fn sys_close(fd: i64) -> i64 {
    syscall6(SYS_CLOSE, fd as u64, 0, 0, 0, 0, 0) as i64
}

fn sys_newfstatat(dirfd: i64, path: &[u8], stat: u64, flags: u64) -> i64 {
    syscall6(
        SYS_NEWFSTATAT,
        dirfd as u64,
        path.as_ptr() as u64,
        stat,
        flags,
        0,
        0,
    ) as i64
}

fn sys_mkdirat(dirfd: i64, path: &[u8], mode: u64) -> i64 {
    syscall6(
        SYS_MKDIRAT,
        dirfd as u64,
        path.as_ptr() as u64,
        mode,
        0,
        0,
        0,
    ) as i64
}

fn sys_symlinkat(target: &[u8], newdirfd: i64, linkpath: &[u8]) -> i64 {
    syscall6(
        SYS_SYMLINKAT,
        target.as_ptr() as u64,
        newdirfd as u64,
        linkpath.as_ptr() as u64,
        0,
        0,
        0,
    ) as i64
}

fn sys_readlinkat(dirfd: i64, path: &[u8], buffer: u64, size: u64) -> i64 {
    syscall6(
        SYS_READLINKAT,
        dirfd as u64,
        path.as_ptr() as u64,
        buffer,
        size,
        0,
        0,
    ) as i64
}

fn sys_linkat(olddirfd: i64, oldpath: &[u8], newdirfd: i64, newpath: &[u8], flags: u64) -> i64 {
    syscall6(
        SYS_LINKAT,
        olddirfd as u64,
        oldpath.as_ptr() as u64,
        newdirfd as u64,
        newpath.as_ptr() as u64,
        flags,
        0,
    ) as i64
}

fn sys_renameat(olddirfd: i64, oldpath: &[u8], newdirfd: i64, newpath: &[u8]) -> i64 {
    syscall6(
        SYS_RENAMEAT,
        olddirfd as u64,
        oldpath.as_ptr() as u64,
        newdirfd as u64,
        newpath.as_ptr() as u64,
        0,
        0,
    ) as i64
}

fn sys_fchmodat(dirfd: i64, path: &[u8], mode: u64) -> i64 {
    syscall6(
        SYS_FCHMODAT,
        dirfd as u64,
        path.as_ptr() as u64,
        mode,
        0,
        0,
        0,
    ) as i64
}

fn sys_fchownat(dirfd: i64, path: &[u8], uid: u64, gid: u64, flags: u64) -> i64 {
    syscall6(
        SYS_FCHOWNAT,
        dirfd as u64,
        path.as_ptr() as u64,
        uid,
        gid,
        flags,
        0,
    ) as i64
}

fn sys_utimensat(dirfd: i64, path: &[u8], times: u64, flags: u64) -> i64 {
    syscall6(
        SYS_UTIMENSAT,
        dirfd as u64,
        path.as_ptr() as u64,
        times,
        flags,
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
