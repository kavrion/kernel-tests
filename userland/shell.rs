//! Minimal interactive shell for the L0 userland fixture (the initramfs init).
//!
//! Syscalls use the native x86_64 `syscall` instruction with the Linux ABI:
//! rax = number; rdi, rsi, rdx, r10, r8, r9 = arguments; result in rax
//! (negative values are -errno).

#![no_std]
#![no_main]

use core::panic::PanicInfo;

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    sys_exit(1)
}

#[unsafe(no_mangle)]
pub extern "C" fn _start() -> ! {
    loop {
        write(b"kernel> ");
        let mut line = [0u8; 512];
        let mut len = 0;
        loop {
            let mut byte = 0u8;
            if sys_read(&mut byte) != 1 {
                sys_exit(1);
            }
            if byte == b'\r' || byte == b'\n' {
                write(b"\n");
                break;
            }
            if byte == 8 || byte == 127 {
                if len > 0 {
                    len -= 1;
                    write(b"\x08 \x08");
                }
                continue;
            }
            write(&[byte]);
            if len < line.len() {
                line[len] = byte;
                len += 1;
            }
        }
        run(&line[..len]);
    }
}

fn run(line: &[u8]) {
    let line = trim(line);
    if line.is_empty() {
        return;
    }
    let (command, rest) = split_command(line);
    match command {
        b"help" => write(
            b"builtins: help, echo, hello, pid, fork, run, spin, fpu, sig, poll, highmem, filemap, job, dyn, bash, pty, ptyjob, fsat, xattrflock, mknod, sandbox, ext4rw, net, tcp, tcp-server, drm, compositor, input, pthread, bb, bsh, ls, cat, mount, umount, chroot, exec, sync, write, clear, poweroff, reboot, exit\n",
        ),
        b"echo" => {
            write(rest);
            write(b"\n");
        }
        b"hello" => write(b"hello from kavrion userland\n"),
        b"clear" => write(b"\x1b[2J\x1b[H"),
        b"pid" => {
            write(b"pid ");
            write_u64(sys_getpid() as u64);
            write(b"\n");
        }
        b"fork" => fork_builtin(),
        b"run" => run_builtin(),
        b"spin" => spin_builtin(),
        b"fpu" => fpu_builtin(),
        b"sig" => sig_builtin(),
        b"poll" => poll_builtin(),
        b"highmem" => highmem_builtin(),
        b"filemap" => filemap_builtin(),
        b"job" => job_builtin(),
        b"dyn" => dyn_builtin(),
        b"bash" => bash_builtin(),
        b"pty" => pty_builtin(),
        b"ptyjob" => ptyjob_builtin(),
        b"fsat" => fsat_builtin(),
        b"xattrflock" => xattrflock_builtin(),
        b"mknod" => mknod_builtin(),
        b"sandbox" => sandbox_builtin(),
        b"ext4rw" => ext4rw_builtin(),
        b"net" => net_builtin(),
        b"tcp" => tcp_builtin(),
        b"tcp-server" => tcp_server_builtin(),
        b"drm" => drm_builtin(),
        b"compositor" => compositor_builtin(),
        b"input" => input_builtin(),
        b"pthread" => pthread_builtin(),
        b"bb" => busybox_builtin(rest),
        b"bsh" => bsh_builtin(),
        b"ls" => ls(rest),
        b"cat" => cat(rest),
        b"mount" => mount_builtin(rest),
        b"umount" => umount_builtin(rest),
        b"chroot" => chroot_builtin(rest),
        b"exec" => exec_builtin(rest),
        b"exec1" => exec1_builtin(rest),
        b"sync" => sync_builtin(),
        b"write" => write_builtin(rest),
        b"poweroff" => {
            let result = syscall4(169, 0xfee1dead, 0x28121969, 0x4321fedc, 0) as i64;
            if result < 0 {
                print_error(b"poweroff: ", result);
            }
            sys_exit(1);
        }
        b"reboot" => {
            let result = syscall4(169, 0xfee1dead, 0x28121969, 0x01234567, 0) as i64;
            if result < 0 {
                print_error(b"reboot: ", result);
            }
            sys_exit(1);
        }
        b"exit" => sys_exit(0),
        _ => {
            write(b"unknown command: ");
            write(command);
            write(b"\n");
        }
    }
}

/// Demonstrates fork/exit/wait without exec.
///
/// `fork` returns twice: the parent gets the child pid and the child gets 0
/// with a private copy of the address space, continuing right after the
/// syscall. The child prints its pid and exits with status 7; the parent
/// reaps it and reports the decoded wait status.
fn fork_builtin() {
    let pid = sys_fork();
    if pid < 0 {
        print_error(b"fork: ", pid);
        return;
    }
    if pid == 0 {
        write(b"child pid ");
        write_u64(sys_getpid() as u64);
        write(b"\n");
        sys_exit(7);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"fork: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"wait pid=");
            write_u64(pid as u64);
            write(b" status=");
            write_u64(((status >> 8) & 0xff) as u64);
            write(b"\n");
            return;
        }
        // wait4 does not block in this kernel yet: poll with WNOHANG and
        // yield the CPU between attempts.
        sys_sched_yield();
    }
}

/// Replaces the child with `/bin/echo hello from exec` through execve.
///
/// The path literal and the stack-local argv array stay valid in the child's
/// private copy of the address space until execve either replaces the image or
/// returns. On failure the child is still running the shell image and exits
/// with 1.
fn run_builtin() {
    let path = b"/bin/echo\0";
    let arg0 = b"echo\0";
    let arg1 = b"hello\0";
    let arg2 = b"from\0";
    let arg3 = b"exec\0";
    let argv: [u64; 5] = [
        arg0.as_ptr() as u64,
        arg1.as_ptr() as u64,
        arg2.as_ptr() as u64,
        arg3.as_ptr() as u64,
        0,
    ];

    let pid = sys_fork();
    if pid < 0 {
        print_error(b"run: fork ", pid);
        return;
    }
    if pid == 0 {
        // execve(59, path, argv, envp = NULL). It only returns on failure.
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(b"run: exec ", result);
        sys_exit(1);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"run: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"run: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            write(b"\n");
            return;
        }
        // wait4 does not block in this kernel yet: poll with WNOHANG and
        // yield the CPU between attempts.
        sys_sched_yield();
    }
}

/// Replaces the child with `/bin/spin` through execve.
///
/// The child burns a long ring-3 loop with no syscalls; only timer preemption
/// (or the end of the loop) can deschedule it. The parent prints
/// `spin: parent alive` immediately after fork and then polls with
/// `wait4(WNOHANG)` + `sched_yield`; once it reaps the child it reports the
/// decoded exit status as `spin: status=<code>`.
fn spin_builtin() {
    let path = b"/bin/spin\0";
    let arg0 = b"spin\0";
    let argv: [u64; 2] = [arg0.as_ptr() as u64, 0];

    let pid = sys_fork();
    if pid < 0 {
        print_error(b"spin: fork ", pid);
        return;
    }
    if pid == 0 {
        // execve(59, path, argv, envp = NULL). It only returns on failure.
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(b"spin: exec ", result);
        sys_exit(1);
    }

    write(b"spin: parent alive\n");

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"spin: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"spin: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            write(b"\n");
            return;
        }
        // wait4 does not block in this kernel yet: poll with WNOHANG and
        // yield the CPU between attempts.
        sys_sched_yield();
    }
}

/// Replaces the child with `/bin/fpu` through execve.
///
/// The child loads XMM0..XMM7 with SSE2, keeps them live across 1000
/// `sched_yield` syscalls and a long syscall-free spin, and verifies the saved
/// snapshot: a correct per-task FXSAVE/FXRSTOR preserves the registers across
/// syscalls and timer preemption. The parent polls with `wait4(WNOHANG)` +
/// `sched_yield` and reports the decoded exit status as `fpu: status=<code>`.
fn fpu_builtin() {
    let path = b"/bin/fpu\0";
    let arg0 = b"fpu\0";
    let argv: [u64; 2] = [arg0.as_ptr() as u64, 0];

    let pid = sys_fork();
    if pid < 0 {
        print_error(b"fpu: fork ", pid);
        return;
    }
    if pid == 0 {
        // execve(59, path, argv, envp = NULL). It only returns on failure.
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(b"fpu: exec ", result);
        sys_exit(1);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"fpu: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"fpu: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            write(b"\n");
            return;
        }
        // wait4 does not block in this kernel yet: poll with WNOHANG and
        // yield the CPU between attempts.
        sys_sched_yield();
    }
}

/// Replaces the child with `/bin/sig` through execve.
///
/// The child installs a `SIGUSR1` handler, checks delivery and `rt_sigreturn`,
/// then verifies that `SIGTERM` set to `SIG_IGN` does not kill it. The parent
/// polls with `wait4(WNOHANG)` + `sched_yield` and reports the decoded exit
/// status as `sig: status=<code>`.
fn sig_builtin() {
    let path = b"/bin/sig\0";
    let arg0 = b"sig\0";
    let argv: [u64; 2] = [arg0.as_ptr() as u64, 0];

    let pid = sys_fork();
    if pid < 0 {
        print_error(b"sig: fork ", pid);
        return;
    }
    if pid == 0 {
        // execve(59, path, argv, envp = NULL). It only returns on failure.
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(b"sig: exec ", result);
        sys_exit(1);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"sig: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"sig: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            write(b"\n");
            return;
        }
        // wait4 does not block in this kernel yet: poll with WNOHANG and
        // yield the CPU between attempts.
        sys_sched_yield();
    }
}

/// Replaces the child with `/bin/polltest` through execve.
///
/// The fixture blocks in `poll` and then `epoll_wait` until a forked child
/// writes to an anonymous pipe. The parent polls with `wait4(WNOHANG)` +
/// `sched_yield` and reports the decoded exit status as `poll: status=<code>`.
fn poll_builtin() {
    let path = b"/bin/polltest\0";
    let arg0 = b"polltest\0";
    let argv: [u64; 2] = [arg0.as_ptr() as u64, 0];

    let pid = sys_fork();
    if pid < 0 {
        print_error(b"poll: fork ", pid);
        return;
    }
    if pid == 0 {
        // execve(59, path, argv, envp = NULL). It only returns on failure.
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(b"poll: exec ", result);
        sys_exit(1);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"poll: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"poll: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            write(b"\n");
            return;
        }
        // wait4 does not block in this kernel yet: poll with WNOHANG and
        // yield the CPU between attempts.
        sys_sched_yield();
    }
}

/// Replaces the child with `/bin/highmem` through execve.
///
/// The fixture validates the high user region (64 GiB base + 256 MiB), anonymous
/// `mmap`/`munmap`/`mprotect`, `EFAULT` validation and `SIGSEGV` on user page
/// faults. The parent polls with `wait4(WNOHANG)` + `sched_yield` and prints
/// the decoded exit status as `highmem: status=<code>`; when the child is
/// killed by a signal the raw wait status is appended so the smoke can tell
/// that apart from a normal exit.
fn highmem_builtin() {
    let path = b"/bin/highmem\0";
    let arg0 = b"highmem\0";
    let argv: [u64; 2] = [arg0.as_ptr() as u64, 0];

    let pid = sys_fork();
    if pid < 0 {
        print_error(b"highmem: fork ", pid);
        return;
    }
    if pid == 0 {
        // execve(59, path, argv, envp = NULL). It only returns on failure.
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(b"highmem: exec ", result);
        sys_exit(1);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"highmem: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"highmem: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            let signal = status & 0x7f;
            if signal != 0 && signal != 0x7f {
                write(b" raw=");
                write_u64((status as u32) as u64);
            }
            write(b"\n");
            return;
        }
        // wait4 does not block in this kernel yet: poll with WNOHANG and
        // yield the CPU between attempts.
        sys_sched_yield();
    }
}

/// Replaces the child with `/bin/job`, the stop/continue acceptance fixture.
fn job_builtin() {
    let path = b"/bin/job\0";
    let arg0 = b"job\0";
    let argv: [u64; 2] = [arg0.as_ptr() as u64, 0];

    let pid = sys_fork();
    if pid < 0 {
        print_error(b"job: fork ", pid);
        return;
    }
    if pid == 0 {
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(b"job: exec ", result);
        sys_exit(1);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"job: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"job: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            let signal = status & 0x7f;
            if signal != 0 && signal != 0x7f {
                write(b" raw=");
                write_u64((status as u32) as u64);
            }
            write(b"\n");
            return;
        }
        sys_sched_yield();
    }
}

/// Replaces the child with `/bin/filemap` through execve.
///
/// The fixture validates file-backed `mmap` on tmpfs (`/hello.txt`) and on the
/// initramfs `CpioFs` mounted on `/usr` (`/usr/bin/hello-dyn`), including the
/// `EINVAL` case for an unaligned offset, writable `MAP_SHARED` with `msync`
/// and `mprotect` RO->RW on tmpfs (`shared_writable`), and `EINVAL` for
/// writable `MAP_SHARED`/`mprotect` on the CpioFs inode.
/// The parent polls with `wait4(WNOHANG)` + `sched_yield` and prints the
/// decoded exit status as `filemap: status=<code>`; when the child is killed
/// by a signal the raw wait status is appended so the smoke can tell that
/// apart from a normal exit.
fn filemap_builtin() {
    let path = b"/bin/filemap\0";
    let arg0 = b"filemap\0";
    let argv: [u64; 2] = [arg0.as_ptr() as u64, 0];

    let pid = sys_fork();
    if pid < 0 {
        print_error(b"filemap: fork ", pid);
        return;
    }
    if pid == 0 {
        // execve(59, path, argv, envp = NULL). It only returns on failure.
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(b"filemap: exec ", result);
        sys_exit(1);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"filemap: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"filemap: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            let signal = status & 0x7f;
            if signal != 0 && signal != 0x7f {
                write(b" raw=");
                write_u64((status as u32) as u64);
            }
            write(b"\n");
            return;
        }
        // wait4 does not block in this kernel yet: poll with WNOHANG and
        // yield the CPU between attempts.
        sys_sched_yield();
    }
}

/// Replaces the child with `/usr/bin/hello-dyn` through execve.
///
/// The fixture is a dynamically linked `ET_DYN` executable whose `PT_INTERP`
/// is `/lib64/ld-linux-x86-64.so.2`; the kernel loader must map the
/// interpreter, build the full auxv and enter `ld.so`. The parent polls with
/// `wait4(WNOHANG)` + `sched_yield` and prints the decoded exit status as
/// `dyn: status=<code>`; when the child is killed by a signal the raw wait
/// status is appended so the smoke can tell that apart from a normal exit.
fn dyn_builtin() {
    let path = b"/usr/bin/hello-dyn\0";
    let arg0 = b"hello-dyn\0";
    let argv: [u64; 2] = [arg0.as_ptr() as u64, 0];

    let pid = sys_fork();
    if pid < 0 {
        print_error(b"dyn: fork ", pid);
        return;
    }
    if pid == 0 {
        // execve(59, path, argv, envp = NULL). It only returns on failure.
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(b"dyn: exec ", result);
        sys_exit(1);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"dyn: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"dyn: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            let signal = status & 0x7f;
            if signal != 0 && signal != 0x7f {
                write(b" raw=");
                write_u64((status as u32) as u64);
            }
            write(b"\n");
            return;
        }
        // wait4 does not block in this kernel yet: poll with WNOHANG and
        // yield the CPU between attempts.
        sys_sched_yield();
    }
}

/// Replaces the child with `/usr/bin/bash` through execve.
///
/// The shell parser has no quoting, so the command line is fixed here:
/// `bash -c "echo bash-ok; echo pipe-ok | cat; ls /usr | head -n 1"`. The
/// path and every argument are static NUL-terminated literals referenced by a
/// stack-local `[u64; 4]`; no allocation is involved. Bash is a dynamically
/// linked Arch binary, so the kernel must map `ld.so`, `libc`, readline and
/// ncurses for it to run. The parent polls with `wait4(WNOHANG)` +
/// `sched_yield` and prints `bash: status=<code>`; when the child is killed by
/// a signal the raw wait status is appended so the smoke can tell that apart
/// from a normal exit.
fn bash_builtin() {
    let path = b"/usr/bin/bash\0";
    let arg0 = b"bash\0";
    let arg1 = b"-c\0";
    let arg2 = b"echo bash-ok; echo pipe-ok | cat; ls /usr | head -n 1\0";
    let argv: [u64; 4] = [
        arg0.as_ptr() as u64,
        arg1.as_ptr() as u64,
        arg2.as_ptr() as u64,
        0,
    ];

    let pid = sys_fork();
    if pid < 0 {
        print_error(b"bash: fork ", pid);
        return;
    }
    if pid == 0 {
        // execve(59, path, argv, envp = NULL). It only returns on failure.
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(b"bash: exec ", result);
        sys_exit(1);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"bash: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"bash: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            let signal = status & 0x7f;
            if signal != 0 && signal != 0x7f {
                write(b" raw=");
                write_u64((status as u32) as u64);
            }
            write(b"\n");
            return;
        }
        // wait4 does not block in this kernel yet: poll with WNOHANG and
        // yield the CPU between attempts.
        sys_sched_yield();
    }
}

/// Replaces the child with `/bin/pty` through execve.
///
/// The fixture opens `/dev/ptmx`, creates a `/dev/pts/<N>` slave, and runs
/// `bash -i` on it; it prints `pty: ok` or `pty: fail <step> [<errno>]`. The
/// parent polls with `wait4(WNOHANG)` + `sched_yield` and prints
/// `pty: status=<code>`; when the child is killed by a signal the raw wait
/// status is appended so the smoke can tell that apart from a normal exit.
fn pty_builtin() {
    let path = b"/bin/pty\0";
    let arg0 = b"pty\0";
    let argv: [u64; 2] = [arg0.as_ptr() as u64, 0];

    let pid = sys_fork();
    if pid < 0 {
        print_error(b"pty: fork ", pid);
        return;
    }
    if pid == 0 {
        // execve(59, path, argv, envp = NULL). It only returns on failure.
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(b"pty: exec ", result);
        sys_exit(1);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"pty: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"pty: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            let signal = status & 0x7f;
            if signal != 0 && signal != 0x7f {
                write(b" raw=");
                write_u64((status as u32) as u64);
            }
            write(b"\n");
            return;
        }
        // wait4 does not block in this kernel yet: poll with WNOHANG and
        // yield the CPU between attempts.
        sys_sched_yield();
    }
}

/// Replaces the child with `/bin/ptyjob`, the bash job-control fixture.
fn ptyjob_builtin() {
    let path = b"/bin/ptyjob\0";
    let arg0 = b"ptyjob\0";
    let argv: [u64; 2] = [arg0.as_ptr() as u64, 0];

    let pid = sys_fork();
    if pid < 0 {
        print_error(b"ptyjob: fork ", pid);
        return;
    }
    if pid == 0 {
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(b"ptyjob: exec ", result);
        sys_exit(1);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"ptyjob: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"ptyjob: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            let signal = status & 0x7f;
            if signal != 0 && signal != 0x7f {
                write(b" raw=");
                write_u64((status as u32) as u64);
            }
            write(b"\n");
            return;
        }
        sys_sched_yield();
    }
}

/// Replaces the child with `/bin/fsat`, the real-dirfd fixture.
fn fsat_builtin() {
    run_fixture_builtin(b"fsat", b"/bin/fsat\0")
}

/// Replaces the child with `/bin/xattrflock`, the xattr/flock fixture.
fn xattrflock_builtin() {
    run_fixture_builtin(b"xattrflock", b"/bin/xattrflock\0")
}

/// Replaces the child with `/bin/mknod`, the mknod/FIFO fixture.
fn mknod_builtin() {
    run_fixture_builtin(b"mknod", b"/bin/mknod\0")
}

/// Replaces the child with `/bin/sandbox`, the sandbox feature fixture.
fn sandbox_builtin() {
    run_fixture_builtin(b"sandbox", b"/bin/sandbox\0")
}

/// Replaces the child with `/bin/ext4rw`, the read-write ext4 fixture.
fn ext4rw_builtin() {
    run_fixture_builtin(b"ext4rw", b"/bin/ext4rw\0")
}

/// Replaces the child with `/bin/net`, the UDP network fixture.
fn net_builtin() {
    run_fixture_builtin(b"net", b"/bin/net\0")
}

/// Replaces the child with `/bin/tcp`, the TCP client fixture.
fn tcp_builtin() {
    run_fixture_builtin(b"tcp", b"/bin/tcp\0")
}

/// Replaces the child with `/bin/tcp-server`, the passive TCP fixture.
fn tcp_server_builtin() {
    run_fixture_builtin(b"tcp-server", b"/bin/tcp-server\0")
}

/// Generic fork/exec/reap helper for a fixture at `path`.
fn drm_builtin() {
    run_fixture_builtin(b"drm", b"/bin/drm\0");
}

/// Replaces the child with `/bin/compositor`, the F4.3 presentation demo.
fn compositor_builtin() {
    run_fixture_builtin(b"compositor", b"/bin/compositor\0");
}

/// Replaces the child with `/bin/input` through execve.
///
/// The fixture waits for a virtio keyboard event injected through the QEMU
/// monitor and prints the evdev markers; the parent reports its exit status as
/// `input: status=<code>`.
fn input_builtin() {
    run_fixture_builtin(b"input", b"/bin/input\0");
}

fn run_fixture_builtin(name: &[u8], path: &[u8]) {
    let mut arg0 = [0u8; 32];
    let len = name.len().min(arg0.len() - 1);
    arg0[..len].copy_from_slice(&name[..len]);
    let argv: [u64; 2] = [arg0.as_ptr() as u64, 0];
    let pid = sys_fork();
    if pid < 0 {
        print_error(name, pid);
        return;
    }
    if pid == 0 {
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(name, result);
        sys_exit(1);
    }
    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(name, reaped);
            return;
        }
        if reaped == pid {
            write(name);
            write(b": status=");
            write_u64(((status >> 8) & 0xff) as u64);
            write(b"\n");
            return;
        }
        sys_sched_yield();
    }
}

/// Replaces the child with `/usr/bin/pthread` through execve.
///
/// The fixture is a dynamically linked glibc program (`PT_INTERP` to
/// `/lib64/ld-linux-x86-64.so.2`) that creates two mutex-protected counter
/// threads, joins them, and signals a condition variable. The kernel needs
/// `CLONE_THREAD`/`CLONE_VM`, a shared futex and `exit_group` for it to run;
/// until Bloque 7 lands the child may block or fail inside glibc. The parent
/// polls with `wait4(WNOHANG)` + `sched_yield` and prints
/// `pthread: status=<code>`; when the child is killed by a signal the raw wait
/// status is appended so the smoke can tell that apart from a normal exit.
fn pthread_builtin() {
    let path = b"/usr/bin/pthread\0";
    let arg0 = b"pthread\0";
    let argv: [u64; 2] = [arg0.as_ptr() as u64, 0];

    let pid = sys_fork();
    if pid < 0 {
        print_error(b"pthread: fork ", pid);
        return;
    }
    if pid == 0 {
        // execve(59, path, argv, envp = NULL). It only returns on failure.
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(b"pthread: exec ", result);
        sys_exit(1);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"pthread: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"pthread: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            let signal = status & 0x7f;
            if signal != 0 && signal != 0x7f {
                write(b" raw=");
                write_u64((status as u32) as u64);
            }
            write(b"\n");
            return;
        }
        // wait4 does not block in this kernel yet: poll with WNOHANG and
        // yield the CPU between attempts.
        sys_sched_yield();
    }
}

/// Replaces the child with `/bin/busybox` through execve.
///
/// `bb` with no arguments prints the busybox version banner and exits. Up to
/// [`BB_MAX_ARGS`] whitespace-separated arguments are copied into local
/// NUL-terminated buffers of [`BB_ARG_SIZE`] bytes each; an argument that does
/// not fit aborts the builtin with `bb: argument too long`. The parent polls
/// with `wait4(WNOHANG)` + `sched_yield` and reports the exit status.
fn busybox_builtin(rest: &[u8]) {
    let path = b"/bin/busybox\0";
    let arg0 = b"busybox\0";
    // argv holds "busybox", up to BB_MAX_ARGS arguments and the NULL sentinel.
    let mut argv = [0u64; BB_MAX_ARGS + 2];
    let mut buffers = [[0u8; BB_ARG_SIZE]; BB_MAX_ARGS];
    argv[0] = arg0.as_ptr() as u64;

    let mut argc = 0;
    let mut rest = trim(rest);
    while !rest.is_empty() {
        let (arg, tail) = split_command(rest);
        if argc == BB_MAX_ARGS {
            write(b"bb: too many arguments\n");
            return;
        }
        if arg.len() >= BB_ARG_SIZE {
            write(b"bb: argument too long\n");
            return;
        }
        buffers[argc][..arg.len()].copy_from_slice(arg);
        // buffers[argc][arg.len()] is the NUL terminator left by the zero
        // initializer and stays valid for the child's execve.
        argv[argc + 1] = buffers[argc].as_ptr() as u64;
        argc += 1;
        rest = trim(tail);
    }
    argv[argc + 1] = 0;

    let pid = sys_fork();
    if pid < 0 {
        print_error(b"bb: fork ", pid);
        return;
    }
    if pid == 0 {
        // execve(59, path, argv, envp = NULL). It only returns on failure.
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(b"bb: exec ", result);
        sys_exit(1);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"bb: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"bb: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            write(b"\n");
            return;
        }
        // wait4 does not block in this kernel yet: poll with WNOHANG and
        // yield the CPU between attempts.
        sys_sched_yield();
    }
}

/// Runs BusyBox `ash` non-interactively through execve.
///
/// The shell parser has no quoting, so the command line is fixed here:
/// `busybox sh -c "echo hi"`. The path and every argument are static
/// NUL-terminated literals referenced by a stack-local `[u64; 5]`; no
/// allocation is involved. The parent polls with `wait4(WNOHANG)` +
/// `sched_yield` and reports the exit status. Ash may need syscalls this
/// kernel still lacks; the applet then prints its own error and the status
/// makes the gap visible instead of hiding it.
fn bsh_builtin() {
    let path = b"/bin/busybox\0";
    let arg0 = b"busybox\0";
    let arg1 = b"sh\0";
    let arg2 = b"-c\0";
    let arg3 = b"echo hi\0";
    let argv: [u64; 5] = [
        arg0.as_ptr() as u64,
        arg1.as_ptr() as u64,
        arg2.as_ptr() as u64,
        arg3.as_ptr() as u64,
        0,
    ];

    let pid = sys_fork();
    if pid < 0 {
        print_error(b"bsh: fork ", pid);
        return;
    }
    if pid == 0 {
        // execve(59, path, argv, envp = NULL). It only returns on failure.
        let result = syscall3(59, path.as_ptr() as u64, argv.as_ptr() as u64, 0) as i64;
        print_error(b"bsh: exec ", result);
        sys_exit(1);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"bsh: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"bsh: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            write(b"\n");
            return;
        }
        // wait4 does not block in this kernel yet: poll with WNOHANG and
        // yield the CPU between attempts.
        sys_sched_yield();
    }
}

fn ls(rest: &[u8]) {
    let mut path = first_arg(rest);
    if path.is_empty() {
        path = b"/";
    }
    let fd = sys_open(path, O_RDONLY | O_DIRECTORY);
    if fd < 0 {
        print_error(b"ls: ", fd);
        return;
    }
    let mut buffer = [0u8; 2048];
    loop {
        let read = sys_getdents(fd, &mut buffer);
        if read < 0 {
            sys_close(fd);
            print_error(b"ls: ", read);
            return;
        }
        if read == 0 {
            break;
        }
        let read = read as usize;
        if read > buffer.len() {
            // A well-behaved kernel never returns more bytes than requested.
            break;
        }
        let mut offset = 0;
        while offset < read {
            if read - offset < DIRENT_HEADER {
                break;
            }
            let record_len =
                u16::from_le_bytes([buffer[offset + 16], buffer[offset + 17]]) as usize;
            if record_len < DIRENT_HEADER
                || record_len % 8 != 0
                || record_len > read - offset
            {
                break;
            }
            let mut name_len = 0;
            while 19 + name_len < record_len && buffer[offset + 19 + name_len] != 0 {
                name_len += 1;
            }
            let name = &buffer[offset + 19..offset + 19 + name_len];
            if name != b"." && name != b".." {
                write(name);
                write(b"\n");
            }
            offset += record_len;
        }
    }
    sys_close(fd);
}

fn cat(rest: &[u8]) {
    let path = first_arg(rest);
    if path.is_empty() {
        write(b"cat: missing file\n");
        return;
    }
    let fd = sys_open(path, O_RDONLY);
    if fd < 0 {
        print_error(b"cat: ", fd);
        return;
    }
    let mut buffer = [0u8; 512];
    loop {
        let read = sys_read_fd(fd, &mut buffer);
        if read < 0 {
            sys_close(fd);
            print_error(b"cat: ", read);
            return;
        }
        if read == 0 {
            break;
        }
        let read = read as usize;
        if read > buffer.len() {
            // A well-behaved kernel never returns more bytes than requested.
            break;
        }
        write(&buffer[..read]);
    }
    sys_close(fd);
}

/// `mount <source> <target> <fstype>`: call the mount syscall and report it.
///
/// The smoke uses this to attach `/dev/nvme0n1` read-write at `/mnt`; the
/// kernel resolves the source through the devfs block registry.
fn mount_builtin(rest: &[u8]) {
    let (source, tail) = split_command(trim(rest));
    let (target, tail) = split_command(trim(tail));
    let (fstype, tail) = split_command(trim(tail));
    let (options, _) = split_command(trim(tail));
    if source.is_empty() || target.is_empty() || fstype.is_empty() {
        write(b"mount: usage mount <source> <target> <fstype> [ro]\n");
        return;
    }
    // `ro` requests MS_RDONLY; the default stays read-write like Linux.
    let flags = if options == b"ro" { MS_RDONLY } else { 0 };
    const PATH_MAX: usize = 256;
    if source.len() >= PATH_MAX || target.len() >= PATH_MAX || fstype.len() >= PATH_MAX {
        write(b"mount: path too long\n");
        return;
    }
    let mut source_buf = [0u8; PATH_MAX];
    let mut target_buf = [0u8; PATH_MAX];
    let mut fstype_buf = [0u8; PATH_MAX];
    source_buf[..source.len()].copy_from_slice(source);
    target_buf[..target.len()].copy_from_slice(target);
    fstype_buf[..fstype.len()].copy_from_slice(fstype);
    let status = syscall6(
        SYS_MOUNT,
        source_buf.as_ptr() as u64,
        target_buf.as_ptr() as u64,
        fstype_buf.as_ptr() as u64,
        flags,
        0,
        0,
    ) as i64;
    if status == 0 {
        write(b"mount: status=0\n");
    } else {
        print_error(b"mount: ", status);
    }
}

/// `umount <target>`: detach the mount and report the status.
fn umount_builtin(rest: &[u8]) {
    let target = first_arg(rest);
    if target.is_empty() {
        write(b"umount: usage umount <target>\n");
        return;
    }
    const PATH_MAX: usize = 256;
    if target.len() >= PATH_MAX {
        write(b"umount: path too long\n");
        return;
    }
    let mut buffer = [0u8; PATH_MAX];
    buffer[..target.len()].copy_from_slice(target);
    let status = syscall3(SYS_UMOUNT2, buffer.as_ptr() as u64, 0, 0) as i64;
    if status == 0 {
        write(b"umount: status=0\n");
    } else {
        print_error(b"umount: ", status);
    }
}

/// `chroot <path>`: set the process logical root through syscall 161.
///
/// The kernel resolves the path inside the current root, requires a directory
/// and moves the cwd to the new root. The smoke uses this to enter the Arch
/// rootfs mounted at `/mnt`.
fn chroot_builtin(rest: &[u8]) {
    let path = first_arg(rest);
    if path.is_empty() {
        write(b"chroot: usage chroot <path>\n");
        return;
    }
    if path.len() >= BUILTIN_PATH_MAX {
        write(b"chroot: path too long\n");
        return;
    }
    let mut buffer = [0u8; BUILTIN_PATH_MAX];
    buffer[..path.len()].copy_from_slice(path);
    let status = syscall3(SYS_CHROOT, buffer.as_ptr() as u64, 0, 0) as i64;
    if status == 0 {
        write(b"chroot: status=0\n");
    } else {
        print_error(b"chroot: ", status);
    }
}

/// `exec <path> [args...]`: replace this shell with `execve`.
///
/// Arguments are whitespace-separated; a double-quoted argument may contain
/// spaces, which the smoke needs for `bash -c "echo F6A-OK"`. `argv[0]` is the
/// executable path and `envp` is empty. On failure the shell stays alive and
/// prints the negative errno, matching a non-fatal `exec` builtin.
fn exec1_builtin(rest: &[u8]) {
    exec_builtin_mode(rest, true);
}

fn exec_builtin(rest: &[u8]) {
    exec_builtin_mode(rest, false);
}

fn exec_builtin_mode(rest: &[u8], direct: bool) {
    let rest = trim(rest);
    if rest.is_empty() {
        write(b"exec: usage exec <path> [args...]\n");
        return;
    }
    let (path, tail) = split_command(rest);
    if path.is_empty() || path.len() >= BUILTIN_PATH_MAX {
        write(b"exec: path too long\n");
        return;
    }
    let mut path_buffer = [0u8; BUILTIN_PATH_MAX];
    path_buffer[..path.len()].copy_from_slice(path);
    let mut argv = [0u64; EXEC_MAX_ARGS + 2];
    let mut buffers = [[0u8; EXEC_ARG_SIZE]; EXEC_MAX_ARGS];
    argv[0] = path_buffer.as_ptr() as u64;

    let mut argc = 0;
    let mut tail = trim(tail);
    while !tail.is_empty() {
        let (argument, rest) = split_argument(tail);
        tail = trim(rest);
        if argument.len() >= EXEC_ARG_SIZE {
            write(b"exec: argument too long\n");
            return;
        }
        if argc == EXEC_MAX_ARGS {
            write(b"exec: too many arguments\n");
            return;
        }
        buffers[argc][..argument.len()].copy_from_slice(argument);
        // The zero-initialized byte after the argument is its NUL terminator.
        argv[argc + 1] = buffers[argc].as_ptr() as u64;
        argc += 1;
    }
    argv[argc + 1] = 0;

    if direct {
        let result = syscall3(
            SYS_EXECVE,
            path_buffer.as_ptr() as u64,
            argv.as_ptr() as u64,
            0,
        ) as i64;
        print_error(b"exec1: ", result);
        sys_exit(1);
    }

    // Run the image in a child so the interactive PID 1 shell survives a
    // failure and can report the status.
    let pid = sys_fork();
    if pid < 0 {
        print_error(b"exec: fork ", pid);
        return;
    }
    if pid == 0 {
        let result = syscall3(
            SYS_EXECVE,
            path_buffer.as_ptr() as u64,
            argv.as_ptr() as u64,
            0,
        ) as i64;
        // A successful execve never returns.
        print_error(b"exec: ", result);
        sys_exit(1);
    }

    let mut status: i32 = 0;
    loop {
        let reaped = sys_wait4(pid, &mut status, WNOHANG);
        if reaped < 0 {
            print_error(b"exec: wait ", reaped);
            return;
        }
        if reaped == pid {
            write(b"exec: status=");
            write_u64(((status >> 8) & 0xff) as u64);
            let signal = status & 0x7f;
            if signal != 0 && signal != 0x7f {
                write(b" raw=");
                write_u64((status as u32) as u64);
            }
            write(b"\n");
            return;
        }
        sys_sched_yield();
    }
}

/// Split the next whitespace-separated argument, supporting double quotes.
fn split_argument(line: &[u8]) -> (&[u8], &[u8]) {
    if line.first() == Some(&b'"') {
        let mut end = 1;
        while end < line.len() && line[end] != b'"' {
            end += 1;
        }
        let argument = &line[1..end];
        let rest = if end < line.len() {
            &line[end + 1..]
        } else {
            &[]
        };
        (argument, rest)
    } else {
        split_command(line)
    }
}

/// `sync`: global filesystem flush.
fn sync_builtin() {
    let status = syscall3(SYS_SYNC, 0, 0, 0) as i64;
    if status == 0 {
        write(b"sync: status=0\n");
    } else {
        print_error(b"sync: ", status);
    }
}

/// `write <path> <text>`: create/truncate a file with one text line.
///
/// The text is the rest of the command plus a trailing newline, which keeps
/// the smoke host-side `debugfs` comparison exact without shell quoting.
fn write_builtin(rest: &[u8]) {
    let (path, tail) = split_command(trim(rest));
    if path.is_empty() {
        write(b"write: usage write <path> <text>\n");
        return;
    }
    const PATH_MAX: usize = 256;
    if path.len() >= PATH_MAX {
        write(b"write: path too long\n");
        return;
    }
    let mut buffer = [0u8; PATH_MAX];
    buffer[..path.len()].copy_from_slice(path);
    let fd = syscall4(
        257,
        AT_FDCWD as u64,
        buffer.as_ptr() as u64,
        O_WRONLY | O_CREAT | O_TRUNC,
        0o644,
    ) as i64;
    if fd < 0 {
        print_error(b"write: open ", fd);
        return;
    }
    let text = trim(tail);
    if !text.is_empty() {
        let written = syscall3(1, fd as u64, text.as_ptr() as u64, text.len() as u64) as i64;
        if written != text.len() as i64 {
            sys_close(fd);
            print_error(b"write: ", written);
            return;
        }
    }
    let newline = b"\n";
    let written = syscall3(1, fd as u64, newline.as_ptr() as u64, 1) as i64;
    sys_close(fd);
    if written != 1 {
        print_error(b"write: ", written);
        return;
    }
    write(b"write: status=0\n");
}

fn first_arg(rest: &[u8]) -> &[u8] {
    let (arg, _) = split_command(trim(rest));
    arg
}

fn print_error(prefix: &[u8], errno: i64) {
    write(prefix);
    write(b"error ");
    write_u64(errno.unsigned_abs());
    write(b"\n");
}

fn trim(mut line: &[u8]) -> &[u8] {
    while let Some((first, rest)) = line.split_first() {
        if *first == b' ' || *first == b'\t' {
            line = rest;
        } else {
            break;
        }
    }
    while let Some((last, rest)) = line.split_last() {
        if *last == b' ' || *last == b'\t' {
            line = rest;
        } else {
            break;
        }
    }
    line
}

fn split_command(line: &[u8]) -> (&[u8], &[u8]) {
    for (index, byte) in line.iter().enumerate() {
        if *byte == b' ' || *byte == b'\t' {
            let mut rest = &line[index + 1..];
            while let Some((first, tail)) = rest.split_first() {
                if *first == b' ' || *first == b'\t' {
                    rest = tail;
                } else {
                    break;
                }
            }
            return (&line[..index], rest);
        }
    }
    (line, &[])
}

fn write(bytes: &[u8]) {
    let _ = syscall3(1, 1, bytes.as_ptr() as u64, bytes.len() as u64);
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

const AT_FDCWD: i64 = -100;
const SYS_EXECVE: u64 = 59;
const SYS_CHROOT: u64 = 161;
const SYS_SYNC: u64 = 162;
const SYS_MOUNT: u64 = 165;
const SYS_UMOUNT2: u64 = 166;
const MS_RDONLY: u64 = 1;
const O_WRONLY: u64 = 1;
const O_CREAT: u64 = 0o100;
const O_TRUNC: u64 = 0o1000;
const O_RDONLY: u64 = 0;
const O_DIRECTORY: u64 = 0o200000;
const ENAMETOOLONG: i64 = -36;
const DIRENT_HEADER: usize = 19;
const WNOHANG: u64 = 1;
const BB_MAX_ARGS: usize = 8;
const BB_ARG_SIZE: usize = 64;
const BUILTIN_PATH_MAX: usize = 256;
const EXEC_MAX_ARGS: usize = 16;
const EXEC_ARG_SIZE: usize = 128;

fn sys_read(byte: &mut u8) -> u64 {
    syscall3(0, 0, byte as *mut u8 as u64, 1)
}

fn sys_read_fd(fd: i64, buffer: &mut [u8]) -> i64 {
    syscall3(
        0,
        fd as u64,
        buffer.as_mut_ptr() as u64,
        buffer.len() as u64,
    ) as i64
}

fn sys_open(path: &[u8], flags: u64) -> i64 {
    const PATH_MAX: usize = 256;
    if path.len() >= PATH_MAX {
        return ENAMETOOLONG;
    }
    let mut buffer = [0u8; PATH_MAX];
    buffer[..path.len()].copy_from_slice(path);
    // The remaining zero at buffer[path.len()] terminates the path, which
    // stays valid in this frame for the duration of the syscall.
    syscall3(257, AT_FDCWD as u64, buffer.as_ptr() as u64, flags) as i64
}

fn sys_close(fd: i64) {
    let _ = syscall3(3, fd as u64, 0, 0);
}

fn sys_getdents(fd: i64, buffer: &mut [u8]) -> i64 {
    syscall3(
        217,
        fd as u64,
        buffer.as_mut_ptr() as u64,
        buffer.len() as u64,
    ) as i64
}

fn sys_exit(status: u64) -> ! {
    let _ = syscall3(60, status, 0, 0);
    loop {
        core::hint::spin_loop();
    }
}

fn sys_getpid() -> i64 {
    syscall3(39, 0, 0, 0) as i64
}

fn sys_fork() -> i64 {
    syscall3(57, 0, 0, 0) as i64
}

fn sys_wait4(pid: i64, status: &mut i32, options: u64) -> i64 {
    // The status buffer is a 4-byte aligned local i32 for the duration of the
    // syscall; the kernel writes the Linux wait status into it.
    syscall4(61, pid as u64, status as *mut i32 as u64, options, 0) as i64
}

fn sys_sched_yield() {
    let _ = syscall3(24, 0, 0, 0);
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
    // to the next instruction; rcx and r11 are clobbered by the instruction.
    // Arguments 4-6 go in r10, r8 and r9.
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
