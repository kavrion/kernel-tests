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
//! 3. reject a writable `MAP_SHARED` file mapping over an inode that is not
//!    `shared_writable` with `EINVAL`;
//! 4. map `/hello.txt` (tmpfs, `shared_writable`) with `MAP_SHARED|PROT_WRITE`,
//!    check sharing with a second read-only `MAP_SHARED` mapping, flush with
//!    `msync` (valid flags) and verify the inode contents while mapped,
//!    promote the read-only shared mapping with `mprotect` RO->RW and write
//!    back the original contents;
//! 5. map `/usr/bin/hello-dyn` from the initramfs CpioFs mounted on `/usr`
//!    and check the ELF magic; a missing file prints `filemap: cpio skip`;
//! 6. success prints `filemap: ok`.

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
const SYS_PREAD64: u64 = 17;
const SYS_MSYNC: u64 = 26;
const SYS_FORK: u64 = 57;
const SYS_EXIT: u64 = 60;
const SYS_WAIT4: u64 = 61;
const SYS_MOUNT: u64 = 165;
const SYS_OPENAT: u64 = 257;

const AT_FDCWD: i64 = -100;
const O_RDONLY: u64 = 0;
const O_RDWR: u64 = 2;

const PROT_READ: u64 = 1;
const PROT_WRITE: u64 = 2;
const PROT_EXEC: u64 = 4;

const MAP_SHARED: u64 = 1;
const MAP_PRIVATE: u64 = 2;

const MS_ASYNC: u64 = 0x01;
const MS_INVALIDATE: u64 = 0x02;
const MS_SYNC: u64 = 0x04;

const ENOENT: i64 = 2;
const EBUSY: i64 = 16;
const EINVAL: i64 = 22;

const PAGE_SIZE: u64 = 4096;

const HELLO_PATH: &[u8] = b"/hello.txt\0";
const HELLO_CONTENT: &[u8] = b"hello from tmpfs\n";
const WRITE_PATTERN: &[u8] = b"shared-write";
const MPROTECT_PATTERN: &[u8] = b"mprotect-rw";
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
    let fd = sys_open(HELLO_PATH, O_RDWR);
    if fd < 0 {
        fail();
    }

    let mapping = sys_mmap(0, PAGE_SIZE, PROT_READ, MAP_PRIVATE, fd, 0);
    if mapping < 0 {
        fail();
    }
    if !read_bytes(mapping as *const u8, HELLO_CONTENT) {
        fail();
    }
    if sys_munmap(mapping as u64, PAGE_SIZE) != 0 {
        fail();
    }

    // 2. An unaligned file offset must be rejected before touching the cache.
    let unaligned = sys_mmap(0, PAGE_SIZE, PROT_READ, MAP_PRIVATE, fd, 1);
    if unaligned != -EINVAL {
        fail();
    }

    // 3. Tmpfs inodes are `shared_writable`: a writable MAP_SHARED mapping
    //    pins the page-cache page and shares it through a SHARED PTE.
    let shared_rw = sys_mmap(
        0,
        PAGE_SIZE,
        PROT_READ | PROT_WRITE,
        MAP_SHARED,
        fd,
        0,
    );
    if shared_rw <= 0 || (shared_rw as u64) & (PAGE_SIZE - 1) != 0 {
        fail();
    }
    let shared_rw_ptr = shared_rw as *mut u8;
    if !read_bytes(shared_rw as *const u8, HELLO_CONTENT) {
        fail();
    }

    // A second, read-only MAP_SHARED mapping shares the same pinned page.
    let second = sys_mmap(0, PAGE_SIZE, PROT_READ, MAP_SHARED, fd, 0);
    if second <= 0 || (second as u64) & (PAGE_SIZE - 1) != 0 {
        fail();
    }
    let second_ptr = second as *mut u8;

    // Write through the writable mapping; the read-only shared mapping must
    // observe it immediately because both PTEs point at the cache page.
    write_bytes(shared_rw_ptr, WRITE_PATTERN);
    if !read_bytes(second as *const u8, WRITE_PATTERN) {
        fail();
    }

    // msync accepts the valid Linux flag combinations and writes the dirty
    // shared page back to the inode while the mapping stays alive.
    if sys_msync(shared_rw as u64, PAGE_SIZE, MS_SYNC) != 0 {
        fail();
    }
    if !file_starts_with(fd, WRITE_PATTERN) {
        fail();
    }
    if sys_msync(shared_rw as u64, PAGE_SIZE, MS_ASYNC) != 0 {
        fail();
    }
    if sys_msync(shared_rw as u64, PAGE_SIZE, MS_ASYNC | MS_INVALIDATE) != 0 {
        fail();
    }
    if sys_msync(shared_rw as u64, PAGE_SIZE, 0) != -EINVAL {
        fail();
    }
    if sys_msync(shared_rw as u64, PAGE_SIZE, MS_SYNC | MS_ASYNC) != -EINVAL {
        fail();
    }

    // A read-only MAP_SHARED VMA over a `shared_writable` inode can gain write
    // permission with mprotect without losing the pin or the shared page.
    if sys_mprotect(second as u64, PAGE_SIZE, PROT_READ | PROT_WRITE) != 0 {
        fail();
    }
    write_bytes(second_ptr, MPROTECT_PATTERN);
    if !read_bytes(shared_rw as *const u8, MPROTECT_PATTERN) {
        fail();
    }
    if sys_msync(second as u64, PAGE_SIZE, MS_SYNC) != 0 {
        fail();
    }
    if !file_starts_with(fd, MPROTECT_PATTERN) {
        fail();
    }

    // Restore the original contents through the shared page and flush them so
    // later checks in the same boot still see /hello.txt unchanged.
    write_bytes(second_ptr, HELLO_CONTENT);
    if !read_bytes(shared_rw as *const u8, HELLO_CONTENT) {
        fail();
    }
    if sys_msync(second as u64, PAGE_SIZE, MS_SYNC) != 0 {
        fail();
    }
    if !file_starts_with(fd, HELLO_CONTENT) {
        fail();
    }

    if sys_munmap(shared_rw as u64, PAGE_SIZE) != 0 {
        fail();
    }
    if sys_munmap(second as u64, PAGE_SIZE) != 0 {
        fail();
    }
    sys_close(fd);
    write(b"filemap: shared rw ok\n");

    // 4. The initramfs is mounted as CpioFs on /usr; map the dynamic ELF
    //    header read-only and executable. A kernel without that mount reports
    //    ENOENT, which is accepted as a skip so the smoke still validates the
    //    tmpfs path.
    let fd = sys_open(DYNAMIC_PATH, O_RDONLY);
    if fd == -ENOENT {
        write(b"filemap: cpio skip\n");
    } else if fd < 0 {
        fail();
    } else {
        // CpioFs does not declare `shared_writable`: a writable MAP_SHARED
        // mapping must stay EINVAL.
        let writable_shared = sys_mmap(
            0,
            PAGE_SIZE,
            PROT_READ | PROT_WRITE,
            MAP_SHARED,
            fd,
            0,
        );
        if writable_shared != -EINVAL {
            fail();
        }

        // MAP_SHARED read-only is supported through the same pinned cache
        // pages; granting write access later must stay EINVAL because there is
        // no writeback for this inode.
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

fn read_bytes(base: *const u8, expected: &[u8]) -> bool {
    for (index, expected_byte) in expected.iter().enumerate() {
        // SAFETY: the caller passes a live mapping that covers `expected`;
        // the checked prefix fits inside the mapped page.
        let byte = unsafe { core::ptr::read_volatile(base.add(index)) };
        if core::hint::black_box(byte) != *expected_byte {
            return false;
        }
    }
    true
}

fn write_bytes(base: *mut u8, bytes: &[u8]) {
    for (index, byte) in bytes.iter().enumerate() {
        // SAFETY: the caller passes a writable mapping that covers `bytes`;
        // the checked prefix fits inside the mapped page.
        unsafe {
            core::ptr::write_volatile(base.add(index), *byte);
        }
    }
}

fn file_starts_with(fd: i64, expected: &[u8]) -> bool {
    let mut buffer = [0u8; 64];
    if expected.len() > buffer.len() {
        return false;
    }
    let count = sys_pread64(fd, &mut buffer[..expected.len()], 0);
    if count != expected.len() as i64 {
        return false;
    }
    &buffer[..expected.len()] == expected
}

fn mount_proc() -> bool {
    let result = sys_mount(PROC_SOURCE, PROC_TARGET, PROC_FSTYPE);
    result == 0 || result == -EBUSY
}

fn read_page_cache_refs() -> Option<u64> {
    let fd = sys_open(MEMINFO_PATH, O_RDONLY);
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

fn sys_pread64(fd: i64, buffer: &mut [u8], offset: u64) -> i64 {
    syscall4(
        SYS_PREAD64,
        fd as u64,
        buffer.as_mut_ptr() as u64,
        buffer.len() as u64,
        offset,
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

fn sys_open(path: &[u8], flags: u64) -> i64 {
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
        flags,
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

fn sys_msync(address: u64, length: u64, flags: u64) -> i64 {
    syscall3(SYS_MSYNC, address, length, flags) as i64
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
