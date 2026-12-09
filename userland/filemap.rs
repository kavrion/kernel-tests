//! F2 fixture: file-backed `mmap` over tmpfs and the initramfs `CpioFs`.
//!
//! The fixture uses the native x86_64 Linux ABI (`syscall`, rax = number;
//! rdi/rsi/rdx/r10/r8/r9 = arguments; a negative return value is -errno).
//! Every unexpected result prints `filemap: fail` and exits 1; only the full
//! sequence prints `filemap: ok` and exits 0.
//!
//! Sequence:
//! 1. map `/hello.txt` (tmpfs) read-only and check the `hello from tmpfs\n`
//!    prefix;
//! 2. reject an unaligned file offset with `EINVAL`;
//! 3. reject a writable `MAP_SHARED` file mapping with `EINVAL`;
//! 4. map `/usr/bin/hello-dyn` from the initramfs CpioFs mounted on `/usr`
//!    and check the ELF magic; a missing file prints `filemap: cpio skip`;
//! 5. success prints `filemap: ok`.

#![no_std]
#![no_main]

use core::panic::PanicInfo;

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    fail()
}

const SYS_WRITE: u64 = 1;
const SYS_CLOSE: u64 = 3;
const SYS_MMAP: u64 = 9;
const SYS_MUNMAP: u64 = 11;
const SYS_EXIT: u64 = 60;
const SYS_OPENAT: u64 = 257;

const AT_FDCWD: i64 = -100;
const O_RDONLY: u64 = 0;

const PROT_READ: u64 = 1;
const PROT_WRITE: u64 = 2;
const PROT_EXEC: u64 = 4;

const MAP_SHARED: u64 = 1;
const MAP_PRIVATE: u64 = 2;

const ENOENT: i64 = 2;
const EINVAL: i64 = 22;

const PAGE_SIZE: u64 = 4096;

const HELLO_PATH: &[u8] = b"/hello.txt\0";
const HELLO_CONTENT: &[u8] = b"hello from tmpfs\n";
const DYNAMIC_PATH: &[u8] = b"/usr/bin/hello-dyn\0";
const ELF_MAGIC: &[u8; 4] = b"\x7fELF";

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    // 1. /hello.txt on tmpfs: a read-only private mapping must expose the
    //    file contents through the page cache.
    let fd = sys_open(HELLO_PATH);
    if fd < 0 {
        fail();
    }

    let mapping = sys_mmap(0, PAGE_SIZE, PROT_READ, MAP_PRIVATE, fd, 0);
    if mapping < 0 {
        fail();
    }
    let base = mapping as *const u8;
    for (index, expected) in HELLO_CONTENT.iter().enumerate() {
        // SAFETY: the kernel mapped one readable page of /hello.txt at
        // `base`; the checked prefix fits in that page and inside the file.
        let byte = unsafe { core::ptr::read_volatile(base.add(index)) };
        if core::hint::black_box(byte) != *expected {
            fail();
        }
    }
    if sys_munmap(mapping as u64, PAGE_SIZE) != 0 {
        fail();
    }

    // 2. An unaligned file offset must be rejected before touching the cache.
    let unaligned = sys_mmap(0, PAGE_SIZE, PROT_READ, MAP_PRIVATE, fd, 1);
    if unaligned != -EINVAL {
        fail();
    }

    // 3. Writable MAP_SHARED is out of scope for F2: EINVAL, not a silent
    //    copy.
    let shared = sys_mmap(
        0,
        PAGE_SIZE,
        PROT_READ | PROT_WRITE,
        MAP_SHARED,
        fd,
        0,
    );
    if shared != -EINVAL {
        fail();
    }

    sys_close(fd);

    // 4. The initramfs is mounted as CpioFs on /usr; map the dynamic ELF
    //    header read-only and executable. A kernel without that mount reports
    //    ENOENT, which is accepted as a skip so the smoke still validates the
    //    tmpfs path.
    let fd = sys_open(DYNAMIC_PATH);
    if fd == -ENOENT {
        write(b"filemap: cpio skip\n");
    } else if fd < 0 {
        fail();
    } else {
        let mapping = sys_mmap(
            0,
            PAGE_SIZE,
            PROT_READ | PROT_EXEC,
            MAP_PRIVATE,
            fd,
            0,
        );
        if mapping < 0 {
            fail();
        }
        let base = mapping as *const u8;
        for (index, expected) in ELF_MAGIC.iter().enumerate() {
            // SAFETY: the kernel mapped one readable/executable page of the
            // ELF at `base`; only the four magic bytes at offset 0 are read.
            let byte = unsafe { core::ptr::read_volatile(base.add(index)) };
            if core::hint::black_box(byte) != *expected {
                fail();
            }
        }
        if sys_munmap(mapping as u64, PAGE_SIZE) != 0 {
            fail();
        }
        sys_close(fd);
        write(b"filemap: cpio ok\n");
    }

    write(b"filemap: ok\n");
    sys_exit(0)
}

fn fail() -> ! {
    write(b"filemap: fail\n");
    sys_exit(1)
}

fn write(bytes: &[u8]) -> i64 {
    sys_write(1, bytes.as_ptr() as u64, bytes.len() as u64)
}

fn sys_write(fd: u64, buffer: u64, len: u64) -> i64 {
    syscall3(SYS_WRITE, fd, buffer, len) as i64
}

fn sys_open(path: &[u8]) -> i64 {
    let mut buffer = [0u8; 64];
    if path.len() > buffer.len() {
        return -EINVAL;
    }
    buffer[..path.len()].copy_from_slice(path);
    // The path literal already ends in NUL; keep the copy aligned with it and
    // valid for the duration of the syscall.
    syscall3(
        SYS_OPENAT,
        AT_FDCWD as u64,
        buffer.as_ptr() as u64,
        O_RDONLY,
    ) as i64
}

fn sys_close(fd: i64) {
    let _ = syscall3(SYS_CLOSE, fd as u64, 0, 0);
}

fn sys_mmap(
    address: u64,
    length: u64,
    prot: u64,
    flags: u64,
    fd: i64,
    offset: u64,
) -> i64 {
    syscall6(
        SYS_MMAP,
        address,
        length,
        prot,
        flags,
        fd as u64,
        offset,
    ) as i64
}

fn sys_munmap(address: u64, length: u64) -> i64 {
    syscall3(SYS_MUNMAP, address, length, 0) as i64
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
