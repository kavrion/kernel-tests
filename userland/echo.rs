//! Minimal `echo` userland program for the L0 fixture (x86_64, no_std).
//!
//! The kernel enters `_start` with the standard SysV x86_64 initial stack:
//!
//!     rsp + 0        argc (u64)
//!     rsp + 8        argv[0] ... argv[argc - 1] (u64 pointers)
//!     ...            NULL
//!     ...            envp entries, NULL
//!     ...            auxv pairs (at least AT_NULL, 0)
//!
//! The argument and environment strings live on the same stack. `_start` is a
//! naked function: the compiler emits no prologue or epilogue, so the kernel's
//! initial register and stack state is used as-is.

#![no_std]
#![no_main]

use core::panic::PanicInfo;

const SYS_WRITE: u64 = 1;
const SYS_EXIT: u64 = 60;
/// Upper bound for an argument string; a missing NUL never overruns it.
const MAX_ARG_LEN: usize = 4096;

/// Naked entry point.
///
/// Loads `argc` from `[rsp]` and `argv` from `rsp + 8`, aligns the stack for a
/// SysV `call` (16-byte alignment before the call, so the callee sees the
/// usual 8-byte offset after the return address is pushed), and calls
/// `echo_main`. `echo_main` never returns; `ud2` traps if it ever did.
#[unsafe(naked)]
#[unsafe(no_mangle)]
#[unsafe(link_section = ".text._start")]
pub extern "C" fn _start() -> ! {
    core::arch::naked_asm!(
        "xor ebp, ebp",
        "mov rdi, [rsp]",
        "lea rsi, [rsp + 8]",
        "and rsp, -16",
        "call {echo_main}",
        "ud2",
        echo_main = sym echo_main,
    )
}

/// Prints `argv[1..]` separated by single spaces and terminates with `\n`.
///
/// With `argc <= 1` it prints only a newline. This is a `extern "C"` function
/// so the naked `_start` can call it with the SysV calling convention.
extern "C" fn echo_main(argc: u64, argv: *const *const u8) -> ! {
    let mut index = 1;
    while index < argc {
        if index > 1 {
            write_byte(b' ');
        }
        // SAFETY: the kernel passes `argv` as an array of `argc` readable
        // pointers to NUL-terminated strings in user memory. `index < argc`
        // keeps the load inside that array.
        let arg = unsafe { *argv.add(index as usize) };
        if arg.is_null() {
            break;
        }
        // SAFETY: `arg` points to a NUL-terminated string in user memory.
        // `bounded_strlen` reads at most `MAX_ARG_LEN` bytes and never
        // dereferences past that bound.
        let len = unsafe { bounded_strlen(arg) };
        write_bytes(arg, len);
        index += 1;
    }
    write_byte(b'\n');
    sys_exit(0)
}

/// Bounded `strlen`: stops at the first NUL or after `MAX_ARG_LEN` bytes.
///
/// # Safety
/// `ptr` must point to readable user memory for up to `MAX_ARG_LEN` bytes;
/// the kernel guarantees this for the strings referenced by the initial
/// stack.
unsafe fn bounded_strlen(ptr: *const u8) -> usize {
    let mut len = 0;
    while len < MAX_ARG_LEN {
        // SAFETY: `len < MAX_ARG_LEN` and the caller guarantees the range is
        // readable.
        if unsafe { *ptr.add(len) } == 0 {
            break;
        }
        len += 1;
    }
    len
}

fn write_byte(byte: u8) {
    let bytes = [byte];
    write_bytes(bytes.as_ptr(), 1);
}

/// Writes exactly `len` bytes to fd 1; exits with status 1 on any failure
/// (negative `-errno` or a short write).
fn write_bytes(ptr: *const u8, len: usize) {
    // SAFETY: `syscall` uses the Linux x86_64 ABI and returns to the next
    // instruction; rcx and r11 are clobbered. The kernel only reads the
    // `len` bytes at `ptr`, which the caller guarantees are readable.
    let result = unsafe { syscall3(SYS_WRITE, 1, ptr as u64, len as u64) } as i64;
    if result != len as i64 {
        sys_exit(1);
    }
}

fn sys_exit(status: u64) -> ! {
    // SAFETY: exit does not return; the loop only satisfies the `!` return
    // type if the kernel ever handed control back.
    let _ = unsafe { syscall3(SYS_EXIT, status, 0, 0) };
    loop {
        core::hint::spin_loop();
    }
}

/// # Safety
/// `number` must be a valid Linux x86_64 syscall whose arguments follow the
/// ABI; the caller is responsible for the validity of any pointers passed.
unsafe fn syscall3(number: u64, a1: u64, a2: u64, a3: u64) -> u64 {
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
