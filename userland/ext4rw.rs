//! ext4 read-write acceptance fixture.
//!
//! The boot path mounts the virtio-blk ext4 image read-only at `/mnt` like
//! always. This fixture unmounts it, remounts it read-write with
//! `mount(2)` without `MS_RDONLY`, and then exercises the VFS write path:
//! data reads/writes, create, mkdir, rename, append, `O_TRUNC`, hard link,
//! symlink/readlink, unlink and rmdir.
//!
//! It prints `ext4rw: ok` on success. Any failed step prints
//! `ext4rw: fail step=<n> errno=<n>` and exits 1. The host smoke verifies the
//! final image with `debugfs` and `e2fsck -fn`.

#![no_std]
#![no_main]

use core::panic::PanicInfo;

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    fail(0)
}

const SYS_READ: u64 = 0;
const SYS_WRITE: u64 = 1;
const SYS_CLOSE: u64 = 3;
const SYS_EXIT: u64 = 60;
const SYS_MOUNT: u64 = 165;
const SYS_UMOUNT2: u64 = 166;
const SYS_OPENAT: u64 = 257;
const SYS_MKDIRAT: u64 = 258;
const SYS_UNLINKAT: u64 = 263;
const SYS_RENAMEAT: u64 = 264;
const SYS_LINKAT: u64 = 265;
const SYS_SYMLINKAT: u64 = 266;
const SYS_READLINKAT: u64 = 267;

const AT_FDCWD: i64 = -100;
const AT_REMOVEDIR: u64 = 0x200;

const O_RDONLY: u64 = 0;
const O_WRONLY: u64 = 1;
const O_CREAT: u64 = 0o100;
const O_TRUNC: u64 = 0o1000;
const O_APPEND: u64 = 0o2000;

const EROFS: i64 = 30;

fn main() -> i64 {
    // 0. The boot mount must still be read-only: creating a file fails EROFS.
    let probe = sys_openat(AT_FDCWD, b"/mnt/ro-probe\0", O_WRONLY | O_CREAT, 0o644);
    if probe >= 0 {
        let _ = sys_close(probe);
        fail_errno(0, probe);
    }
    if probe != -EROFS {
        fail_errno(0, probe);
    }

    // 1. Detach the read-only mount and mount the same device read-write.
    if sys_umount2(b"/mnt\0", 0) != 0 {
        return 1;
    }
    if sys_mount(b"/dev/vda\0", b"/mnt\0", b"ext4\0", 0, 0) != 0 {
        return 2;
    }

    // 2. The mkfs fixture content is intact through the read-write mount.
    if !read_file_is(b"/mnt/hello.txt\0", b"hello from ext4\n") {
        return 3;
    }

    // 3. Create and write a new regular file.
    if !write_file(b"/mnt/new.txt\0", b"kavrion rw smoke\n", false) {
        return 4;
    }

    // 4. Create a directory and a file inside it.
    if sys_mkdirat(AT_FDCWD, b"/mnt/newdir\0", 0o755) != 0 {
        return 5;
    }
    if !write_file(b"/mnt/newdir/child.txt\0", b"child data\n", false) {
        return 6;
    }

    // 5. Rename the file and verify the old name is gone.
    if sys_renameat(
        AT_FDCWD,
        b"/mnt/new.txt\0",
        AT_FDCWD,
        b"/mnt/renamed.txt\0",
    ) != 0
    {
        return 7;
    }
    if sys_openat(AT_FDCWD, b"/mnt/new.txt\0", O_RDONLY, 0) >= 0 {
        return 8;
    }

    // 6. Append through O_APPEND; the adapter rewrites the whole file.
    if !write_file(b"/mnt/renamed.txt\0", b"appended\n", true) {
        return 9;
    }
    if !read_file_is(b"/mnt/renamed.txt\0", b"kavrion rw smoke\nappended\n") {
        return 10;
    }

    // 7. Truncate the child with O_TRUNC and replace its contents.
    if !write_file(b"/mnt/newdir/child.txt\0", b"truncated\n", false) {
        return 11;
    }
    if !read_file_is(b"/mnt/newdir/child.txt\0", b"truncated\n") {
        return 12;
    }

    // 8. Hard link and symlink to the renamed file.
    if sys_linkat(
        AT_FDCWD,
        b"/mnt/renamed.txt\0",
        AT_FDCWD,
        b"/mnt/hard\0",
        0,
    ) != 0
    {
        return 13;
    }
    if sys_symlinkat(b"/mnt/renamed.txt\0", AT_FDCWD, b"/mnt/link\0") != 0 {
        return 14;
    }
    let mut target = [0u8; 64];
    let read = sys_readlinkat(AT_FDCWD, b"/mnt/link\0", &mut target);
    if read < 0 || &target[..read as usize] != b"/mnt/renamed.txt" {
        return 15;
    }
    if !read_file_is(b"/mnt/hard\0", b"kavrion rw smoke\nappended\n") {
        return 16;
    }

    // 9. Unlink a file and remove an empty directory.
    if !write_file(b"/mnt/gone.txt\0", b"delete me\n", false) {
        return 17;
    }
    let removed = sys_unlinkat(AT_FDCWD, b"/mnt/gone.txt\0", 0);
    if removed != 0 {
        fail_errno(18, removed);
    }
    if sys_mkdirat(AT_FDCWD, b"/mnt/emptydir\0", 0o755) != 0 {
        return 19;
    }
    if sys_unlinkat(AT_FDCWD, b"/mnt/emptydir\0", AT_REMOVEDIR) != 0 {
        return 20;
    }

    write(b"ext4rw: ok\n");
    0
}

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    let status = main();
    if status == 0 {
        sys_exit(0)
    }
    fail(status as u64)
}

fn fail(step: u64) -> ! {
    write(b"ext4rw: fail step=");
    write_u64(step);
    write(b"\n");
    sys_exit(1)
}

/// Report a failed syscall with its negative errno.
fn fail_errno(step: u64, result: i64) -> ! {
    write(b"ext4rw: fail step=");
    write_u64(step);
    write(b" errno=");
    write_u64(result.unsigned_abs());
    write(b"\n");
    sys_exit(1)
}

fn read_file_is(path: &[u8], expected: &[u8]) -> bool {
    let fd = sys_openat(AT_FDCWD, path, O_RDONLY, 0);
    if fd < 0 {
        return false;
    }
    let mut buffer = [0u8; 128];
    let read = sys_read(fd, &mut buffer);
    if sys_close(fd) != 0 {
        return false;
    }
    read == expected.len() as i64 && buffer.get(..expected.len()) == Some(expected)
}

/// Create/truncate `path` and write `data`, optionally in append mode.
fn write_file(path: &[u8], data: &[u8], append: bool) -> bool {
    let flags = if append {
        O_WRONLY | O_APPEND
    } else {
        O_WRONLY | O_CREAT | O_TRUNC
    };
    let fd = sys_openat(AT_FDCWD, path, flags, 0o644);
    if fd < 0 {
        return false;
    }
    let written = sys_write(fd, data);
    sys_close(fd) == 0 && written == data.len() as i64
}

fn write(bytes: &[u8]) {
    let _ = sys_write(1, bytes);
}

fn write_u64(value: u64) {
    let mut buffer = [0u8; 20];
    let mut index = buffer.len();
    let mut value = value;
    loop {
        index -= 1;
        buffer[index] = b'0' + (value % 10) as u8;
        value /= 10;
        if value == 0 {
            break;
        }
    }
    write(&buffer[index..]);
}

fn sys_write(fd: i64, bytes: &[u8]) -> i64 {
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

fn sys_read(fd: i64, buffer: &mut [u8]) -> i64 {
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

fn sys_close(fd: i64) -> i64 {
    syscall6(SYS_CLOSE, fd as u64, 0, 0, 0, 0, 0) as i64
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

fn sys_linkat(
    olddirfd: i64,
    oldpath: &[u8],
    newdirfd: i64,
    newpath: &[u8],
    flags: u64,
) -> i64 {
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

fn sys_readlinkat(dirfd: i64, path: &[u8], buffer: &mut [u8]) -> i64 {
    syscall6(
        SYS_READLINKAT,
        dirfd as u64,
        path.as_ptr() as u64,
        buffer.as_mut_ptr() as u64,
        buffer.len() as u64,
        0,
        0,
    ) as i64
}

fn sys_mount(source: &[u8], target: &[u8], fstype: &[u8], flags: u64, data: u64) -> i64 {
    syscall6(
        SYS_MOUNT,
        source.as_ptr() as u64,
        target.as_ptr() as u64,
        fstype.as_ptr() as u64,
        flags,
        data,
        0,
    ) as i64
}

fn sys_umount2(target: &[u8], flags: u64) -> i64 {
    syscall6(
        SYS_UMOUNT2,
        target.as_ptr() as u64,
        flags,
        0,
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
    // SAFETY: `syscall` enters the kernel through the Linux x86_64 ABI and
    // returns to the next instruction. rcx and r11 are clobbered by it.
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
