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

const SYS_READ: u64 = 0;
const SYS_WRITE: u64 = 1;
const SYS_CLOSE: u64 = 3;
const SYS_MMAP: u64 = 9;
const SYS_MPROTECT: u64 = 10;
const SYS_MUNMAP: u64 = 11;
const SYS_FORK: u64 = 57;
const SYS_EXIT: u64 = 60;
const SYS_WAIT4: u64 = 61;
const SYS_MOUNT: u64 = 165;
const SYS_OPENAT: u64 = 257;

const AT_FDCWD: i64 = -100;
const O_RDONLY: u64 = 0;

const PROT_READ: u64 = 1;
const PROT_WRITE: u64 = 2;
const PROT_EXEC: u64 = 4;

const MAP_SHARED: u64 = 1;
const MAP_PRIVATE: u64 = 2;

const ENOENT: i64 = 2;
const EBUSY: i64 = 16;
const EINVAL: i64 = 22;

const PAGE_SIZE: u64 = 4096;

const HELLO_PATH: &[u8] = b"/hello.txt\0";
const HELLO_CONTENT: &[u8] = b"hello from tmpfs\n";
const DYNAMIC_PATH: &[u8] = b"/usr/bin/hello-dyn\0";
const MEMINFO_PATH: &[u8] = b"/proc/meminfo\0";
const PROC_SOURCE: &[u8] = b"proc\0";
const PROC_TARGET: &[u8] = b"/proc\0";
const PROC_FSTYPE: &[u8] = b"proc\0";
const REFS_KEY: &[u8] = b"PageCacheRefs:";
const ELF_MAGIC: &[u8; 4] = b"\x7fELF";

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    // /proc is mounted on demand; the sharing phase reads the page-cache pin
    // counters from it.
    if !mount_proc() {
        fail();
    }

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
        // MAP_SHARED read-only is supported through the same pinned cache
        // pages; granting write access later must stay EINVAL because there is
        // no writeback.
        let shared_mapping = sys_mmap(
            0,
            PAGE_SIZE,
            PROT_READ,
            MAP_SHARED,
            fd,
            0,
        );
        if shared_mapping < 0 {
            fail();
        }
        if sys_mprotect(shared_mapping as u64, PAGE_SIZE, PROT_READ | PROT_WRITE) != -EINVAL {
            fail();
        }
        if sys_munmap(shared_mapping as u64, PAGE_SIZE) != 0 {
            fail();
        }

        let Some(baseline) = read_page_cache_refs() else {
            fail();
        };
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
        // The read-only CpioFs page must be pinned by this mapping.
        if read_page_cache_refs() != Some(baseline + 1) {
            fail();
        }

        // The child inherits the shared PTE. If fork duplicated the pin, the
        // global refcount is baseline + 2 while both processes are alive.
        let pid = sys_fork();
        if pid == 0 {
            if read_page_cache_refs() == Some(baseline + 2) {
                sys_exit(0);
            }
            fail();
        }
        if pid < 0 {
            fail();
        }
        let mut status = 0i32;
        if sys_wait4(pid, &mut status, 0) != pid || status != 0 {
            fail();
        }
        if read_page_cache_refs() != Some(baseline + 1) {
            fail();
        }

        if sys_munmap(mapping as u64, PAGE_SIZE) != 0 {
            fail();
        }
        if read_page_cache_refs() != Some(baseline) {
            fail();
        }
        sys_close(fd);
        write(b"filemap: share ok\n");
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

fn mount_proc() -> bool {
    let result = sys_mount(PROC_SOURCE, PROC_TARGET, PROC_FSTYPE);
    result == 0 || result == -EBUSY
}

fn read_page_cache_refs() -> Option<u64> {
    let fd = sys_open(MEMINFO_PATH);
    if fd < 0 {
        return None;
    }
    let mut buffer = [0u8; 2048];
    let mut used = 0usize;
    while used < buffer.len() {
        let count = sys_read(fd, &mut buffer[used..]);
        if count < 0 {
            sys_close(fd);
            return None;
        }
        if count == 0 {
            break;
        }
        used += count as usize;
    }
    sys_close(fd);
    parse_refs(&buffer[..used])
}

fn parse_refs(data: &[u8]) -> Option<u64> {
    let mut index = 0usize;
    while index + REFS_KEY.len() <= data.len() {
        if &data[index..index + REFS_KEY.len()] == REFS_KEY {
            let mut cursor = index + REFS_KEY.len();
            while cursor < data.len() && data[cursor] == b' ' {
                cursor += 1;
            }
            let start = cursor;
            let mut value = 0u64;
            while cursor < data.len() && data[cursor].is_ascii_digit() {
                value = value
                    .saturating_mul(10)
                    .saturating_add(u64::from(data[cursor] - b'0'));
                cursor += 1;
            }
            return (cursor > start).then_some(value);
        }
        index += 1;
    }
    None
}

fn sys_write(fd: u64, buffer: u64, len: u64) -> i64 {
    syscall3(SYS_WRITE, fd, buffer, len) as i64
}

fn sys_read(fd: i64, buffer: &mut [u8]) -> i64 {
    syscall3(
        SYS_READ,
        fd as u64,
        buffer.as_mut_ptr() as u64,
        buffer.len() as u64,
    ) as i64
}

fn sys_mount(source: &[u8], target: &[u8], fstype: &[u8]) -> i64 {
    syscall5(
        SYS_MOUNT,
        source.as_ptr() as u64,
        target.as_ptr() as u64,
        fstype.as_ptr() as u64,
        0,
        0,
    ) as i64
}

fn sys_fork() -> i64 {
    syscall3(SYS_FORK, 0, 0, 0) as i64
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

fn sys_mprotect(address: u64, length: u64, prot: u64) -> i64 {
    syscall3(SYS_MPROTECT, address, length, prot) as i64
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

fn syscall5(number: u64, a1: u64, a2: u64, a3: u64, a4: u64, a5: u64) -> u64 {
    let result: u64;
    // SAFETY: `syscall` enters the kernel with the Linux x86_64 ABI and returns
    // to the next instruction; the fourth and fifth arguments go in r10 and r8,
    // and rcx/r11 are clobbered by the instruction.
    unsafe {
        core::arch::asm!(
            "syscall",
            inlateout("rax") number => result,
            in("rdi") a1,
            in("rsi") a2,
            in("rdx") a3,
            in("r10") a4,
            in("r8") a5,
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
