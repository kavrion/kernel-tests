//! FPU/SSE per-task state fixture for the L0 userland (x86_64, no_std).
//!
//! `_start` loads eight known 16-byte patterns into XMM0..XMM7 with SSE2
//! `movdqu`, keeps them live across 1000 `sched_yield` syscalls and a long
//! ring-3 spin with no syscalls, then stores the registers into a `.bss`
//! buffer and calls `verify_main`. A kernel that saves and restores the XMM
//! state per task (FXSAVE on entry, FXRSTOR on exit, CR4.OSFXSR set) preserves
//! the patterns across both the syscall path and timer preemption; a mismatch
//! means some path clobbered or lost them.

#![no_std]
#![no_main]

use core::panic::PanicInfo;

const SYS_WRITE: u64 = 1;
const SYS_EXIT: u64 = 60;

/// `sched_yield` syscalls executed while XMM0..XMM7 stay live.
const YIELD_ITERS: u64 = 1000;

/// Iterations of the syscall-free ring-3 spin.
const SPIN_ITERS: u64 = 300_000_000;

/// Expected XMM0..XMM7 contents: eight distinct 16-byte patterns whose bytes
/// run from `0xa0` to `0xff`. Any save/restore bug (zeroing, clobbering by the
/// kernel or mixing up tasks) changes at least one byte.
#[unsafe(no_mangle)]
static VECTORS: [[u8; 16]; 8] = [
    [
        0xa0, 0xa1, 0xa2, 0xa3, 0xa4, 0xa5, 0xa6, 0xa7, 0xa8, 0xa9, 0xaa, 0xab, 0xac, 0xad, 0xae,
        0xaf,
    ],
    [
        0xb0, 0xb1, 0xb2, 0xb3, 0xb4, 0xb5, 0xb6, 0xb7, 0xb8, 0xb9, 0xba, 0xbb, 0xbc, 0xbd, 0xbe,
        0xbf,
    ],
    [
        0xc0, 0xc1, 0xc2, 0xc3, 0xc4, 0xc5, 0xc6, 0xc7, 0xc8, 0xc9, 0xca, 0xcb, 0xcc, 0xcd, 0xce,
        0xcf,
    ],
    [
        0xd0, 0xd1, 0xd2, 0xd3, 0xd4, 0xd5, 0xd6, 0xd7, 0xd8, 0xd9, 0xda, 0xdb, 0xdc, 0xdd, 0xde,
        0xdf,
    ],
    [
        0xe0, 0xe1, 0xe2, 0xe3, 0xe4, 0xe5, 0xe6, 0xe7, 0xe8, 0xe9, 0xea, 0xeb, 0xec, 0xed, 0xee,
        0xef,
    ],
    [
        0xf0, 0xf1, 0xf2, 0xf3, 0xf4, 0xf5, 0xf6, 0xf7, 0xf8, 0xf9, 0xfa, 0xfb, 0xfc, 0xfd, 0xfe,
        0xff,
    ],
    [
        0x10, 0x11, 0x12, 0x13, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1a, 0x1b, 0x1c, 0x1d, 0x1e,
        0x1f,
    ],
    [
        0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x29, 0x2a, 0x2b, 0x2c, 0x2d, 0x2e,
        0x2f,
    ],
];

/// Save area written by `_start` and read by `verify_main`. Zero-initialized,
/// so it lands in `.bss` (NOBITS) and the loader must zero it.
#[unsafe(no_mangle)]
static mut OUT: [u8; 128] = [0; 128];

/// Naked entry point kept at the start of `.text` by the linker script.
///
/// Only SSE2 instructions are used: no AVX/YMM state is touched. The long
/// loop deliberately contains no syscalls, so only a timer interrupt can
/// deschedule the task while the XMM registers stay live.
#[unsafe(naked)]
#[unsafe(no_mangle)]
#[unsafe(link_section = ".text._start")]
pub extern "C" fn _start() -> ! {
    core::arch::naked_asm!(
        // Load the eight patterns with unaligned SSE2 moves.
        "lea rax, [rip + {vectors}]",
        "movdqu xmm0, [rax + 0]",
        "movdqu xmm1, [rax + 16]",
        "movdqu xmm2, [rax + 32]",
        "movdqu xmm3, [rax + 48]",
        "movdqu xmm4, [rax + 64]",
        "movdqu xmm5, [rax + 80]",
        "movdqu xmm6, [rax + 96]",
        "movdqu xmm7, [rax + 112]",
        // 1000 sched_yield syscalls (rax = 24). r8 holds the counter; the
        // kernel syscall ABI only clobbers rcx, r11 and rax.
        "mov r8, {yield_iters}",
        "1:",
        "mov eax, 24",
        "syscall",
        "dec r8",
        "jnz 1b",
        // Pure ring-3 spin: no syscall, no yield, no shared state. Only the
        // timer interrupt (and the kernel's per-task FXSAVE/FXRSTOR) can
        // deschedule this task here.
        "mov r9, {spin_iters}",
        "2:",
        "dec r9",
        "jnz 2b",
        // Snapshot XMM0..XMM7 into OUT and hand off to Rust.
        "lea rax, [rip + {out}]",
        "movdqu [rax + 0], xmm0",
        "movdqu [rax + 16], xmm1",
        "movdqu [rax + 32], xmm2",
        "movdqu [rax + 48], xmm3",
        "movdqu [rax + 64], xmm4",
        "movdqu [rax + 80], xmm5",
        "movdqu [rax + 96], xmm6",
        "movdqu [rax + 112], xmm7",
        "xor ebp, ebp",
        "and rsp, -16",
        "call {verify_main}",
        "ud2",
        vectors = sym VECTORS,
        out = sym OUT,
        verify_main = sym verify_main,
        yield_iters = const YIELD_ITERS,
        spin_iters = const SPIN_ITERS,
    )
}

/// Compares the saved XMM snapshot with the `.rodata` originals and reports
/// the result over stdout. Exits with 0 on success and 1 on mismatch.
extern "C" fn verify_main() -> ! {
    // SAFETY: `_start` finished writing OUT before this call; this is the only
    // task touching the buffer and no mutable reference is alive here.
    let out = unsafe { &*core::ptr::addr_of!(OUT) };
    let ok = out
        .chunks_exact(16)
        .zip(VECTORS.iter())
        .all(|(saved, expected)| saved == &expected[..]);

    if ok {
        write(b"fpu ok\n");
        sys_exit(0)
    } else {
        write(b"fpu mismatch\n");
        sys_exit(1)
    }
}

/// Writes `bytes` to stdout (fd 1), ignoring short writes: the fixture only
/// checks that the marker reaches the console.
fn write(bytes: &[u8]) {
    let _ = syscall3(SYS_WRITE, 1, bytes.as_ptr() as u64, bytes.len() as u64);
}

fn sys_exit(status: u64) -> ! {
    let _ = syscall3(SYS_EXIT, status, 0, 0);
    loop {
        core::hint::spin_loop();
    }
}

/// Issues one syscall with three arguments.
///
/// The call sites only pass `write`/`exit` with valid pointers and lengths, so
/// the wrapper stays safe and confines the inline assembly here.
fn syscall3(number: u64, a1: u64, a2: u64, a3: u64) -> u64 {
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
