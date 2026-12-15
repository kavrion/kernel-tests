//! Sandbox fixture: mount namespaces, VFS permissions, seccomp, file
//! capabilities, AF_UNIX socket nodes, tmpfs options and futex timeouts.
//!
//! The fixture is a static x86_64 no_std program. The shell builtin `sandbox`
//! runs it once with `argv[0] = "sandbox"`; the same binary is also packaged at
//! `/usr/bin/sandbox` so the file-capability test can copy it into a tmpfs
//! chroot and exec it with a helper argument. Each check prints
//! `sandbox: <name> ok` on success; a failure prints
//! `sandbox: <name> fail errno=<n>` and exits 1. The final line is
//! `sandbox: ok`.

#![no_std]
#![no_main]

use core::panic::PanicInfo;

const SYS_READ: u64 = 0;
const SYS_WRITE: u64 = 1;
const SYS_CLOSE: u64 = 3;
const SYS_GETPID: u64 = 39;
const SYS_SOCKET: u64 = 41;
const SYS_CONNECT: u64 = 42;
const SYS_BIND: u64 = 49;
const SYS_LISTEN: u64 = 50;
const SYS_FORK: u64 = 57;
const SYS_EXECVE: u64 = 59;
const SYS_EXIT: u64 = 60;
const SYS_WAIT4: u64 = 61;
const SYS_MKDIR: u64 = 83;
const SYS_UNLINK: u64 = 87;
const SYS_CHMOD: u64 = 90;
const SYS_GETUID: u64 = 102;
const SYS_GETGID: u64 = 104;
const SYS_GETEUID: u64 = 107;
const SYS_GETEGID: u64 = 108;
const SYS_SETRESUID: u64 = 117;
const SYS_SETRESGID: u64 = 119;
const SYS_CAPGET: u64 = 125;
const SYS_PRCTL: u64 = 157;
const SYS_CHROOT: u64 = 161;
const SYS_MOUNT: u64 = 165;
const SYS_UMOUNT2: u64 = 166;
const SYS_SETXATTR: u64 = 188;
const SYS_GETXATTR: u64 = 191;
const SYS_FUTEX: u64 = 202;
const SYS_CLOCK_GETTIME: u64 = 228;
const SYS_OPENAT: u64 = 257;
const SYS_NEWFSTATAT: u64 = 262;
const SYS_UNLINKAT: u64 = 263;
const SYS_UNSHARE: u64 = 272;
const SYS_PIPE2: u64 = 293;
const SYS_SECCOMP: u64 = 317;
const SYS_OPEN_TREE: u64 = 428;
const SYS_MOVE_MOUNT: u64 = 429;
const SYS_MOUNT_SETATTR: u64 = 442;

const AT_FDCWD: i64 = -100;
const O_RDONLY: u64 = 0;
const O_WRONLY: u64 = 1;
const O_RDWR: u64 = 2;
const O_CREAT: u64 = 0o100;
const O_DIRECTORY: u64 = 0o200000;

const EPERM: i64 = 1;
const ENOENT: i64 = 2;
const EACCES: i64 = 13;
const EINVAL: i64 = 22;
const ENOSPC: i64 = 28;
const EROFS: i64 = 30;
const ETIMEDOUT: i64 = 110;
const SIGSYS: i64 = 31;

const CLONE_NEWNS: u64 = 0x20000;
const MNT_DETACH: u64 = 2;
const OPEN_TREE_CLONE: u64 = 0x1;
const AT_RECURSIVE: u64 = 0x8000;
const MOVE_MOUNT_F_EMPTY_PATH: u64 = 0x4;
const MOUNT_ATTR_RDONLY: u64 = 0x1;

const S_IFMT: u64 = 0o170000;
const S_IFSOCK: u64 = 0o140000;

const PR_SET_NO_NEW_PRIVS: u64 = 38;
const SECCOMP_SET_MODE_FILTER: u64 = 1;
const SECCOMP_RET_ERRNO: u32 = 0x0005_0000;
const SECCOMP_RET_ALLOW: u32 = 0x7fff_0000;
const SECCOMP_RET_KILL_PROCESS: u32 = 0x8000_0000;
const BPF_LD_W_ABS: u16 = 0x20;
const BPF_JMP_JEQ_K: u16 = 0x15;
const BPF_RET_K: u16 = 0x06;

const LINUX_CAPABILITY_VERSION_3: u32 = 0x2008_0522;
const CAP_NET_BIND_SERVICE: u64 = 1 << 10;

const FUTEX_WAIT: u64 = 0;
const FUTEX_PRIVATE_FLAG: u64 = 0x80;
const FUTEX_WAIT_BITSET: u64 = 9;
const FUTEX_BITSET_MATCH_ANY: u32 = 0xffff_ffff;
const CLOCK_MONOTONIC: u64 = 1;

const P_ROOT: &[u8] = b"/tmp/sbx\0";
const P_NS_MNT: &[u8] = b"/tmp/sbx/ns_mnt\0";
const P_NS_KEEP: &[u8] = b"/tmp/sbx/ns_mnt/keep\0";
const P_MAPI: &[u8] = b"/tmp/sbx/mapi\0";
const P_MAPI_SRC: &[u8] = b"/tmp/sbx/mapi/src\0";
const P_MAPI_DST: &[u8] = b"/tmp/sbx/mapi/dst\0";
const P_MAPI_SRC_FILE: &[u8] = b"/tmp/sbx/mapi/src/file\0";
const P_MAPI_DST_FILE: &[u8] = b"/tmp/sbx/mapi/dst/file\0";
const P_MAPI_DST_NEW: &[u8] = b"/tmp/sbx/mapi/dst/new\0";
const P_PERM: &[u8] = b"/tmp/sbx/perm\0";
const P_SECRET: &[u8] = b"/tmp/sbx/perm/secret\0";
const P_PRIVDIR: &[u8] = b"/tmp/sbx/perm/privdir\0";
const P_PRIVFILE: &[u8] = b"/tmp/sbx/perm/privdir/inside\0";
const P_PRIVNEW: &[u8] = b"/tmp/sbx/perm/privdir/new\0";
const P_PERM_OPEN: &[u8] = b"/tmp/sbx/perm/open\0";
const P_PERM_VICTIM: &[u8] = b"/tmp/sbx/perm/open/victim\0";
const P_STICKY: &[u8] = b"/tmp/sbx/perm/sticky\0";
const P_STICKY_ROOT: &[u8] = b"/tmp/sbx/perm/sticky/rootfile\0";
const P_STICKY_CHILD: &[u8] = b"/tmp/sbx/perm/sticky/childfile\0";
const P_PERM_MNT: &[u8] = b"/tmp/sbx/perm/mnt\0";
const P_MKDIR_DENIED: &[u8] = b"/tmp/sbx/mkdir-denied\0";
const P_SECCOMP_FILE: &[u8] = b"/tmp/sbx/seccomp-file\0";
const P_CAPROOT: &[u8] = b"/tmp/sbx/caproot\0";
const P_CAP_TARGET: &[u8] = b"/tmp/sbx/caproot/target\0";
const P_CAP_PLAIN: &[u8] = b"/tmp/sbx/caproot/plain\0";
const P_SANDBOX_BIN: &[u8] = b"/bin/sandbox\0";
const P_SANDBOX_USR: &[u8] = b"/usr/bin/sandbox\0";
const P_SOCKET: &[u8] = b"/sandbox.sock\0";
const P_TMPFS: &[u8] = b"/tmp/sbx/tmpfs\0";
const P_TMPFS_FILE: &[u8] = b"/tmp/sbx/tmpfs/f\0";
const P_BADOPT: &[u8] = b"/tmp/sbx/badopt\0";
const P_SECURITY_CAP: &[u8] = b"security.capability\0";

const CAP_BLOB: [u8; 20] = [
    0x01, 0x00, 0x00, 0x02,
    0x00, 0x04, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00,
];

static ZERO_BLOCK: [u8; 256] = [0; 256];
static mut COPY_BUF: [u8; 1024] = [0; 1024];

#[repr(C)]
struct Timespec {
    tv_sec: i64,
    tv_nsec: i64,
}

#[repr(C)]
struct MountAttr {
    attr_set: u64,
    attr_clr: u64,
    propagation: u64,
    userns_fd: u64,
}

#[repr(C)]
struct SockaddrUn {
    family: u16,
    path: [u8; 108],
}

#[repr(C)]
struct CapUserHeader {
    version: u32,
    pid: i32,
}

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct CapUserData {
    effective: u32,
    permitted: u32,
    inheritable: u32,
}

#[repr(C)]
#[derive(Clone, Copy)]
struct SockFilter {
    code: u16,
    jt: u8,
    jf: u8,
    k: u32,
}

#[repr(C)]
struct SockFprog {
    len: u16,
    filter: u64,
}

const _: () = assert!(core::mem::size_of::<SockFilter>() == 8);
const _: () = assert!(core::mem::size_of::<SockFprog>() == 16);
const _: () = assert!(core::mem::size_of::<MountAttr>() == 32);

#[panic_handler]
fn panic(_info: &PanicInfo<'_>) -> ! {
    fail(b"panic", 0)
}

#[unsafe(naked)]
#[unsafe(no_mangle)]
#[unsafe(link_section = ".text._start")]
pub extern "C" fn _start() -> ! {
    core::arch::naked_asm!(
        "xor ebp, ebp",
        "mov rdi, [rsp]",
        "lea rsi, [rsp + 8]",
        "and rsp, -16",
        "call {sandbox_main}",
        "ud2",
        sandbox_main = sym sandbox_main,
    )
}

extern "C" fn sandbox_main(argc: u64, argv: *const *const u8) -> ! {
    if arg_equals(argc, argv, 1, b"seccomp-exec") {
        helper_seccomp_exec();
    }
    if arg_equals(argc, argv, 1, b"filecap-exec") {
        helper_filecap_exec();
    }
    if arg_equals(argc, argv, 1, b"filecap-nnp-exec") {
        helper_filecap_nnp_exec();
    }
    full_suite()
}

fn arg_equals(argc: u64, argv: *const *const u8, index: u64, expected: &[u8]) -> bool {
    if index >= argc {
        return false;
    }
    // SAFETY: the kernel passes argv as argc readable pointers on the initial
    // stack; index < argc keeps the load inside the array.
    let ptr = unsafe { *argv.add(index as usize) };
    if ptr.is_null() {
        return false;
    }
    let mut offset = 0usize;
    while offset < expected.len() {
        // SAFETY: argv strings are NUL-terminated in readable stack memory and
        // offset stays within expected.len(), well below the stack top.
        let byte = unsafe { *ptr.add(offset) };
        if byte == 0 || byte != expected[offset] {
            return false;
        }
        offset += 1;
    }
    // SAFETY: one byte past the matched prefix is the NUL terminator of the
    // same NUL-terminated argument string.
    unsafe { *ptr.add(expected.len()) == 0 }
}

fn helper_seccomp_exec() -> ! {
    let name = b"seccomp-exec";
    let r = sys_getpid();
    if r != -EPERM {
        if r < 0 {
            fail(name, r.wrapping_neg());
        }
        fail(name, 0);
    }
    let r = sys_getuid();
    if r < 0 {
        fail(name, r.wrapping_neg());
    }
    ok(name);
    sys_exit(0)
}

fn helper_filecap_exec() -> ! {
    let name = b"filecap-exec";
    let (r, effective, permitted, _inheritable) = current_caps();
    if r != 0 {
        fail(name, r.wrapping_neg());
    }
    if effective & CAP_NET_BIND_SERVICE == 0 || permitted & CAP_NET_BIND_SERVICE == 0 {
        fail(name, 0);
    }
    ok(name);
    sys_exit(0)
}

fn helper_filecap_nnp_exec() -> ! {
    let name = b"filecap-nnp-exec";
    let (r, effective, permitted, _inheritable) = current_caps();
    if r != 0 {
        fail(name, r.wrapping_neg());
    }
    if effective & CAP_NET_BIND_SERVICE != 0 || permitted & CAP_NET_BIND_SERVICE != 0 {
        fail(name, 0);
    }
    ok(name);
    sys_exit(0)
}

fn full_suite() -> ! {
    if sys_getuid() != 0 || sys_geteuid() != 0 {
        fail(b"ns-unshare", 0);
    }
    expect_zero(b"ns-unshare", sys_mkdir(P_ROOT, 0o755));
    expect_zero(b"ns-unshare", sys_chmod(P_ROOT, 0o755));
    check_ns_unshare();
    check_mount_api();
    check_vfs_perm();
    check_seccomp_errno();
    check_seccomp_mkdir();
    check_seccomp_kill();
    check_file_caps();
    check_unix_socket();
    check_tmpfs_options();
    check_futex();
    write_bytes(b"sandbox: ok\n");
    sys_exit(0)
}

fn ok(name: &[u8]) {
    write_bytes(b"sandbox: ");
    write_bytes(name);
    write_bytes(b" ok\n");
}

fn fail(name: &[u8], errno: i64) -> ! {
    write_bytes(b"sandbox: ");
    write_bytes(name);
    write_bytes(b" fail errno=");
    let code = if errno < 0 {
        errno.wrapping_neg() as u64
    } else {
        errno as u64
    };
    write_u64(code);
    write_bytes(b"\n");
    sys_exit(1)
}

fn write_bytes(bytes: &[u8]) {
    let mut remaining = bytes;
    while !remaining.is_empty() {
        let written = sys_write(1, remaining);
        if written <= 0 {
            return;
        }
        let written = written as usize;
        if written >= remaining.len() {
            return;
        }
        remaining = &remaining[written..];
    }
}

fn write_u64(mut value: u64) {
    if value == 0 {
        write_bytes(b"0");
        return;
    }
    let mut digits = [0u8; 20];
    let mut index = digits.len();
    while value > 0 {
        index -= 1;
        digits[index] = b'0' + (value % 10) as u8;
        value /= 10;
    }
    write_bytes(&digits[index..]);
}

fn expect_zero(name: &[u8], result: i64) {
    if result != 0 {
        if result < 0 {
            fail(name, result.wrapping_neg());
        }
        fail(name, 0);
    }
}

fn expect_errno(name: &[u8], result: i64, errno: i64) {
    if result != -errno {
        if result < 0 {
            fail(name, result.wrapping_neg());
        }
        fail(name, 0);
    }
}

fn sys_getpid() -> i64 {
    syscall6(SYS_GETPID, 0, 0, 0, 0, 0, 0) as i64
}

fn sys_getuid() -> i64 {
    syscall6(SYS_GETUID, 0, 0, 0, 0, 0, 0) as i64
}

fn sys_geteuid() -> i64 {
    syscall6(SYS_GETEUID, 0, 0, 0, 0, 0, 0) as i64
}

fn sys_getgid() -> i64 {
    syscall6(SYS_GETGID, 0, 0, 0, 0, 0, 0) as i64
}

fn sys_getegid() -> i64 {
    syscall6(SYS_GETEGID, 0, 0, 0, 0, 0, 0) as i64
}

fn sys_setresgid(rgid: u64, egid: u64, sgid: u64) -> i64 {
    syscall6(SYS_SETRESGID, rgid, egid, sgid, 0, 0, 0) as i64
}

fn sys_setresuid(ruid: u64, euid: u64, suid: u64) -> i64 {
    syscall6(SYS_SETRESUID, ruid, euid, suid, 0, 0, 0) as i64
}

fn sys_prctl(option: u64, arg2: u64) -> i64 {
    syscall6(SYS_PRCTL, option, arg2, 0, 0, 0, 0) as i64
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

fn sys_read(fd: i64, bytes: &mut [u8]) -> i64 {
    syscall6(
        SYS_READ,
        fd as u64,
        bytes.as_mut_ptr() as u64,
        bytes.len() as u64,
        0,
        0,
        0,
    ) as i64
}

fn sys_close(fd: i64) -> i64 {
    syscall6(SYS_CLOSE, fd as u64, 0, 0, 0, 0, 0) as i64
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

fn sys_mkdir(path: &[u8], mode: u64) -> i64 {
    syscall6(SYS_MKDIR, path.as_ptr() as u64, mode, 0, 0, 0, 0) as i64
}

fn sys_unlink(path: &[u8]) -> i64 {
    syscall6(SYS_UNLINK, path.as_ptr() as u64, 0, 0, 0, 0, 0) as i64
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

fn sys_chmod(path: &[u8], mode: u64) -> i64 {
    syscall6(SYS_CHMOD, path.as_ptr() as u64, mode, 0, 0, 0, 0) as i64
}

fn sys_stat(path: &[u8], stat: &mut [u64; 18], flags: u64) -> i64 {
    syscall6(
        SYS_NEWFSTATAT,
        AT_FDCWD as u64,
        path.as_ptr() as u64,
        stat.as_mut_ptr() as u64,
        flags,
        0,
        0,
    ) as i64
}

fn stat_mode(stat: &[u64; 18]) -> u64 {
    (stat[3] as u32 as u64) & S_IFMT
}

fn stat_perms(stat: &[u64; 18]) -> u64 {
    (stat[3] as u32 as u64) & 0o7777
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

fn wait_ok_child(pid: i64, name: &[u8]) {
    let mut status = 0i32;
    let reaped = sys_wait4(pid, &mut status, 0);
    if reaped < 0 {
        fail(name, reaped.wrapping_neg());
    }
    if reaped != pid {
        fail(name, 0);
    }
    let signal = (status & 0x7f) as i64;
    if signal != 0 {
        fail(name, signal);
    }
    let code = ((status >> 8) & 0xff) as i64;
    if code != 0 {
        // The child already printed its own failure marker.
        sys_exit(1);
    }
}

fn sys_pipe2(fds: &mut [i32; 2]) -> i64 {
    syscall6(SYS_PIPE2, fds.as_mut_ptr() as u64, 0, 0, 0, 0, 0) as i64
}

fn sys_mount(source: &[u8], target: &[u8], fstype: &[u8], flags: u64, data: &[u8]) -> i64 {
    syscall6(
        SYS_MOUNT,
        source.as_ptr() as u64,
        target.as_ptr() as u64,
        fstype.as_ptr() as u64,
        flags,
        data.as_ptr() as u64,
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

fn sys_unshare(flags: u64) -> i64 {
    syscall6(SYS_UNSHARE, flags, 0, 0, 0, 0, 0) as i64
}

fn sys_open_tree(dfd: i64, path: &[u8], flags: u64) -> i64 {
    syscall6(
        SYS_OPEN_TREE,
        dfd as u64,
        path.as_ptr() as u64,
        flags,
        0,
        0,
        0,
    ) as i64
}

fn sys_move_mount(from_dfd: i64, from_path: u64, to_dfd: i64, to_path: &[u8], flags: u64) -> i64 {
    syscall6(
        SYS_MOVE_MOUNT,
        from_dfd as u64,
        from_path,
        to_dfd as u64,
        to_path.as_ptr() as u64,
        flags,
        0,
    ) as i64
}

fn sys_mount_setattr(dfd: i64, path: &[u8], flags: u64, attr: &MountAttr, size: u64) -> i64 {
    syscall6(
        SYS_MOUNT_SETATTR,
        dfd as u64,
        path.as_ptr() as u64,
        flags,
        attr as *const MountAttr as u64,
        size,
        0,
    ) as i64
}

fn sys_setxattr(path: &[u8], name: &[u8], value: &[u8], flags: u64) -> i64 {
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

fn sys_getxattr(path: &[u8], name: &[u8], value: u64, size: u64) -> i64 {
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

fn sys_chroot(path: &[u8]) -> i64 {
    syscall6(SYS_CHROOT, path.as_ptr() as u64, 0, 0, 0, 0, 0) as i64
}

fn sys_execve(path: &[u8], argv: &[u64; 3]) -> i64 {
    syscall6(
        SYS_EXECVE,
        path.as_ptr() as u64,
        argv.as_ptr() as u64,
        0,
        0,
        0,
        0,
    ) as i64
}

fn sys_socket(domain: u64, kind: u64, protocol: u64) -> i64 {
    syscall6(SYS_SOCKET, domain, kind, protocol, 0, 0, 0) as i64
}

fn sys_bind(fd: i64, addr: &SockaddrUn, len: u64) -> i64 {
    syscall6(
        SYS_BIND,
        fd as u64,
        addr as *const SockaddrUn as u64,
        len,
        0,
        0,
        0,
    ) as i64
}

fn sys_connect(fd: i64, addr: &SockaddrUn, len: u64) -> i64 {
    syscall6(
        SYS_CONNECT,
        fd as u64,
        addr as *const SockaddrUn as u64,
        len,
        0,
        0,
        0,
    ) as i64
}

fn sys_listen(fd: i64, backlog: u64) -> i64 {
    syscall6(SYS_LISTEN, fd as u64, backlog, 0, 0, 0, 0) as i64
}

fn sys_futex(uaddr: u64, op: u64, val: u32, timeout: &Timespec, val3: u32) -> i64 {
    syscall6(
        SYS_FUTEX,
        uaddr,
        op,
        val as u64,
        timeout as *const Timespec as u64,
        0,
        val3 as u64,
    ) as i64
}

fn sys_clock_gettime(clockid: u64, ts: &mut Timespec) -> i64 {
    syscall6(
        SYS_CLOCK_GETTIME,
        clockid,
        ts as *mut Timespec as u64,
        0,
        0,
        0,
        0,
    ) as i64
}

fn current_caps() -> (i64, u64, u64, u64) {
    let mut header = CapUserHeader {
        version: LINUX_CAPABILITY_VERSION_3,
        pid: 0,
    };
    let mut data = [CapUserData::default(); 2];
    let result = syscall6(
        SYS_CAPGET,
        &mut header as *mut CapUserHeader as u64,
        data.as_mut_ptr() as u64,
        0,
        0,
        0,
        0,
    ) as i64;
    if result != 0 {
        return (result, 0, 0, 0);
    }
    let effective =
        u64::from(data[0].effective) | (u64::from(data[1].effective) << 32);
    let permitted =
        u64::from(data[0].permitted) | (u64::from(data[1].permitted) << 32);
    let inheritable =
        u64::from(data[0].inheritable) | (u64::from(data[1].inheritable) << 32);
    (0, effective, permitted, inheritable)
}

fn install_filter(program: &[SockFilter]) -> i64 {
    let fprog = SockFprog {
        len: program.len() as u16,
        filter: program.as_ptr() as u64,
    };
    syscall6(
        SYS_SECCOMP,
        SECCOMP_SET_MODE_FILTER,
        0,
        &fprog as *const SockFprog as u64,
        0,
        0,
        0,
    ) as i64
}

fn syscall6(number: u64, a1: u64, a2: u64, a3: u64, a4: u64, a5: u64, a6: u64) -> u64 {
    let result: u64;
    // SAFETY: syscall enters the kernel with the Linux x86_64 ABI and returns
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

fn sys_exit(status: u64) -> ! {
    let _ = syscall6(SYS_EXIT, status, 0, 0, 0, 0, 0);
    loop {
        core::hint::spin_loop();
    }
}

fn check_ns_unshare() {
    let name = b"ns-unshare";
    expect_zero(name, sys_mkdir(P_NS_MNT, 0o755));
    expect_zero(name, sys_chmod(P_NS_MNT, 0o755));

    let mut wait_pipe = [0i32; 2];
    let mut result_pipe = [0i32; 2];
    expect_zero(name, sys_pipe2(&mut wait_pipe));
    expect_zero(name, sys_pipe2(&mut result_pipe));

    // Witness stays in the initial mount namespace; it must not see the
    // tmpfs mounted by the unshared parent below.
    let witness = sys_fork();
    if witness < 0 {
        fail(name, witness.wrapping_neg());
    }
    if witness == 0 {
        let _ = sys_close(wait_pipe[1] as i64);
        let _ = sys_close(result_pipe[0] as i64);
        let mut byte = [0u8; 1];
        let read = sys_read(wait_pipe[0] as i64, &mut byte);
        let mut good = read == 1;
        if good {
            let mut stat = [0u64; 18];
            good = sys_stat(P_NS_MNT, &mut stat, 0) == 0
                && stat_perms(&stat) == 0o755;
        }
        if good {
            let fd = sys_openat(AT_FDCWD, P_NS_KEEP, O_RDONLY, 0);
            if fd >= 0 {
                let _ = sys_close(fd);
                good = false;
            } else if fd != -ENOENT {
                good = false;
            }
        }
        let out = if good { b"1" } else { b"0" };
        let _ = sys_write(result_pipe[1] as i64, out);
        let _ = sys_close(wait_pipe[0] as i64);
        let _ = sys_close(result_pipe[1] as i64);
        sys_exit(0);
    }

    let _ = sys_close(wait_pipe[0] as i64);
    let _ = sys_close(result_pipe[1] as i64);

    expect_zero(name, sys_unshare(CLONE_NEWNS));
    let mounted = sys_mount(
        b"tmpfs\0",
        P_NS_MNT,
        b"tmpfs\0",
        0,
        b"mode=0700,size=65536\0",
    );
    if mounted != 0 {
        if mounted < 0 {
            fail(name, mounted.wrapping_neg());
        }
        fail(name, 0);
    }

    let mut stat = [0u64; 18];
    expect_zero(name, sys_stat(P_NS_MNT, &mut stat, 0));
    if stat_perms(&stat) != 0o700 {
        fail(name, 0);
    }
    let keep = sys_openat(AT_FDCWD, P_NS_KEEP, O_CREAT | O_RDWR, 0o644);
    if keep < 0 {
        fail(name, keep.wrapping_neg());
    }
    if sys_write(keep, b"ns") != 2 {
        fail(name, 0);
    }
    expect_zero(name, sys_close(keep));

    // Release the witness only after the parent mount and file are in place.
    if sys_write(wait_pipe[1] as i64, b"g") != 1 {
        fail(name, 0);
    }
    let _ = sys_close(wait_pipe[1] as i64);
    let mut result = [0u8; 1];
    let read = sys_read(result_pipe[0] as i64, &mut result);
    let _ = sys_close(result_pipe[0] as i64);
    if read != 1 || result[0] != b'1' {
        fail(name, 0);
    }
    wait_ok_child(witness, name);

    // A forked child inherits the parent's namespace; unsharing again gives
    // the child a private copy whose unmount must not affect the parent.
    let child = sys_fork();
    if child < 0 {
        fail(name, child.wrapping_neg());
    }
    if child == 0 {
        let mut seen = [0u64; 18];
        if sys_stat(P_NS_MNT, &mut seen, 0) != 0 || stat_perms(&seen) != 0o700 {
            fail(name, 0);
        }
        let inherited = sys_openat(AT_FDCWD, P_NS_KEEP, O_RDONLY, 0);
        if inherited < 0 {
            fail(name, inherited.wrapping_neg());
        }
        let _ = sys_close(inherited);

        let unshared = sys_unshare(CLONE_NEWNS);
        if unshared != 0 {
            if unshared < 0 {
                fail(name, unshared.wrapping_neg());
            }
            fail(name, 0);
        }
        let unmounted = sys_umount2(P_NS_MNT, MNT_DETACH);
        if unmounted != 0 {
            if unmounted < 0 {
                fail(name, unmounted.wrapping_neg());
            }
            fail(name, 0);
        }
        let mut bare = [0u64; 18];
        if sys_stat(P_NS_MNT, &mut bare, 0) != 0 || stat_perms(&bare) != 0o755 {
            fail(name, 0);
        }
        let gone = sys_openat(AT_FDCWD, P_NS_KEEP, O_RDONLY, 0);
        if gone >= 0 {
            let _ = sys_close(gone);
            fail(name, 0);
        }
        if gone != -ENOENT {
            fail(name, gone.wrapping_neg());
        }
        sys_exit(0);
    }
    wait_ok_child(child, name);

    expect_zero(name, sys_stat(P_NS_MNT, &mut stat, 0));
    if stat_perms(&stat) != 0o700 {
        fail(name, 0);
    }
    let still = sys_openat(AT_FDCWD, P_NS_KEEP, O_RDONLY, 0);
    if still < 0 {
        fail(name, still.wrapping_neg());
    }
    let _ = sys_close(still);

    expect_zero(name, sys_umount2(P_NS_MNT, MNT_DETACH));
    ok(name);
}

fn check_mount_api() {
    let name = b"mount-api";
    expect_zero(name, sys_mkdir(P_MAPI, 0o755));
    expect_zero(name, sys_mkdir(P_MAPI_SRC, 0o755));
    expect_zero(name, sys_mkdir(P_MAPI_DST, 0o755));
    let mounted = sys_mount(
        b"tmpfs\0",
        P_MAPI_SRC,
        b"tmpfs\0",
        0,
        b"mode=0755\0",
    );
    if mounted != 0 {
        if mounted < 0 {
            fail(name, mounted.wrapping_neg());
        }
        fail(name, 0);
    }

    let fd = sys_openat(AT_FDCWD, P_MAPI_SRC_FILE, O_CREAT | O_RDWR, 0o644);
    if fd < 0 {
        fail(name, fd.wrapping_neg());
    }
    if sys_write(fd, b"mapi") != 4 {
        fail(name, 0);
    }
    expect_zero(name, sys_close(fd));

    let tree = sys_open_tree(
        AT_FDCWD,
        P_MAPI_SRC,
        OPEN_TREE_CLONE | AT_RECURSIVE,
    );
    if tree < 0 {
        fail(name, tree.wrapping_neg());
    }
    let moved = sys_move_mount(
        tree,
        0,
        AT_FDCWD,
        P_MAPI_DST,
        MOVE_MOUNT_F_EMPTY_PATH,
    );
    if moved != 0 {
        let _ = sys_close(tree);
        if moved < 0 {
            fail(name, moved.wrapping_neg());
        }
        fail(name, 0);
    }
    let _ = sys_close(tree);

    let cloned = sys_openat(AT_FDCWD, P_MAPI_DST_FILE, O_RDONLY, 0);
    if cloned < 0 {
        fail(name, cloned.wrapping_neg());
    }
    let mut data = [0u8; 4];
    if sys_read(cloned, &mut data) != 4 || data != *b"mapi" {
        let _ = sys_close(cloned);
        fail(name, 0);
    }
    let _ = sys_close(cloned);

    let attr = MountAttr {
        attr_set: MOUNT_ATTR_RDONLY,
        attr_clr: 0,
        propagation: 0,
        userns_fd: 0,
    };
    expect_zero(name, sys_mount_setattr(AT_FDCWD, P_MAPI_DST, 0, &attr, 32));
    expect_errno(
        name,
        sys_openat(AT_FDCWD, P_MAPI_DST_FILE, O_WRONLY, 0),
        EROFS,
    );
    expect_errno(
        name,
        sys_openat(AT_FDCWD, P_MAPI_DST_NEW, O_CREAT | O_RDWR, 0o644),
        EROFS,
    );

    let clear = MountAttr {
        attr_set: 0,
        attr_clr: MOUNT_ATTR_RDONLY,
        propagation: 0,
        userns_fd: 0,
    };
    expect_zero(name, sys_mount_setattr(AT_FDCWD, P_MAPI_DST, 0, &clear, 32));
    let fresh = sys_openat(AT_FDCWD, P_MAPI_DST_NEW, O_CREAT | O_RDWR, 0o644);
    if fresh < 0 {
        fail(name, fresh.wrapping_neg());
    }
    expect_zero(name, sys_close(fresh));

    let _ = sys_umount2(P_MAPI_DST, MNT_DETACH);
    let _ = sys_umount2(P_MAPI_SRC, MNT_DETACH);
    ok(name);
}

fn create_file_with(name: &[u8], path: &[u8], mode: u64, data: &[u8]) {
    let fd = sys_openat(AT_FDCWD, path, O_CREAT | O_RDWR, mode);
    if fd < 0 {
        fail(name, fd.wrapping_neg());
    }
    if !data.is_empty() {
        let written = sys_write(fd, data);
        if written != data.len() as i64 {
            if written < 0 {
                fail(name, written.wrapping_neg());
            }
            fail(name, 0);
        }
    }
    expect_zero(name, sys_close(fd));
}

fn make_dir(name: &[u8], path: &[u8], mode: u64) {
    expect_zero(name, sys_mkdir(path, mode));
    expect_zero(name, sys_chmod(path, mode));
}

fn check_vfs_perm() {
    let name = b"vfs-perm";
    make_dir(name, P_PERM, 0o755);
    create_file_with(name, P_SECRET, 0o600, b"secret");
    expect_zero(name, sys_chmod(P_SECRET, 0o600));

    make_dir(name, P_PRIVDIR, 0o700);
    create_file_with(name, P_PRIVFILE, 0o600, b"in");
    expect_zero(name, sys_chmod(P_PRIVFILE, 0o600));

    make_dir(name, P_PERM_OPEN, 0o777);
    create_file_with(name, P_PERM_VICTIM, 0o666, b"v");
    expect_zero(name, sys_chmod(P_PERM_VICTIM, 0o666));

    make_dir(name, P_STICKY, 0o1777);
    create_file_with(name, P_STICKY_ROOT, 0o666, b"r");
    expect_zero(name, sys_chmod(P_STICKY_ROOT, 0o666));
    make_dir(name, P_PERM_MNT, 0o755);

    // Keep a root-opened writable descriptor across fork: the child's write
    // must be denied by the per-write credential check.
    let secret_fd = sys_openat(AT_FDCWD, P_SECRET, O_RDWR, 0);
    if secret_fd < 0 {
        fail(name, secret_fd.wrapping_neg());
    }

    let pid = sys_fork();
    if pid < 0 {
        fail(name, pid.wrapping_neg());
    }
    if pid == 0 {
        expect_zero(name, sys_setresgid(1000, 1000, 1000));
        expect_zero(name, sys_setresuid(1000, 1000, 1000));
        if sys_getuid() != 1000
            || sys_geteuid() != 1000
            || sys_getgid() != 1000
            || sys_getegid() != 1000
        {
            fail(name, 0);
        }

        let open_ro = sys_openat(AT_FDCWD, P_SECRET, O_RDONLY, 0);
        if open_ro >= 0 {
            let _ = sys_close(open_ro);
            fail(name, 0);
        }
        expect_errno(name, open_ro, EACCES);
        let open_wo = sys_openat(AT_FDCWD, P_SECRET, O_WRONLY, 0);
        if open_wo >= 0 {
            let _ = sys_close(open_wo);
            fail(name, 0);
        }
        expect_errno(name, open_wo, EACCES);
        expect_errno(name, sys_write(secret_fd, b"x"), EACCES);
        expect_errno(name, sys_unlink(P_SECRET), EACCES);

        let privfd = sys_openat(AT_FDCWD, P_PRIVDIR, O_RDONLY | O_DIRECTORY, 0);
        if privfd >= 0 {
            let _ = sys_close(privfd);
            fail(name, 0);
        }
        expect_errno(name, privfd, EACCES);
        let inside = sys_openat(AT_FDCWD, P_PRIVFILE, O_RDONLY, 0);
        if inside >= 0 {
            let _ = sys_close(inside);
            fail(name, 0);
        }
        expect_errno(name, inside, EACCES);
        let create_priv = sys_openat(AT_FDCWD, P_PRIVNEW, O_CREAT | O_RDWR, 0o644);
        if create_priv >= 0 {
            let _ = sys_close(create_priv);
            fail(name, 0);
        }
        expect_errno(name, create_priv, EACCES);

        // World-writable, non-sticky directory: non-owner deletion is allowed.
        expect_zero(name, sys_unlink(P_PERM_VICTIM));
        // Sticky directory: deleting another owner's entry is EPERM, while
        // deleting an entry owned by the caller succeeds.
        expect_errno(name, sys_unlink(P_STICKY_ROOT), EPERM);
        let own = sys_openat(AT_FDCWD, P_STICKY_CHILD, O_CREAT | O_RDWR, 0o666);
        if own < 0 {
            fail(name, own.wrapping_neg());
        }
        expect_zero(name, sys_close(own));
        expect_zero(name, sys_unlink(P_STICKY_CHILD));

        expect_errno(
            name,
            sys_mount(b"tmpfs\0", P_PERM_MNT, b"tmpfs\0", 0, b"\0"),
            EPERM,
        );
        expect_errno(name, sys_unshare(CLONE_NEWNS), EPERM);
        sys_exit(0);
    }
    wait_ok_child(pid, name);
    expect_zero(name, sys_close(secret_fd));

    // Root bypasses DAC and sticky-directory restrictions.
    let root_fd = sys_openat(AT_FDCWD, P_SECRET, O_RDWR, 0);
    if root_fd < 0 {
        fail(name, root_fd.wrapping_neg());
    }
    let mut secret = [0u8; 6];
    let read = sys_read(root_fd, &mut secret);
    if read != 6 || secret != *b"secret" {
        let _ = sys_close(root_fd);
        fail(name, 0);
    }
    if sys_write(root_fd, b"!") != 1 {
        fail(name, 0);
    }
    expect_zero(name, sys_close(root_fd));
    let privfd = sys_openat(AT_FDCWD, P_PRIVDIR, O_RDONLY | O_DIRECTORY, 0);
    if privfd < 0 {
        fail(name, privfd.wrapping_neg());
    }
    expect_zero(name, sys_close(privfd));
    expect_zero(name, sys_unlink(P_STICKY_ROOT));
    ok(name);
}

fn check_seccomp_errno() {
    let name = b"seccomp-errno";
    let pid = sys_fork();
    if pid < 0 {
        fail(name, pid.wrapping_neg());
    }
    if pid == 0 {
        expect_zero(name, sys_prctl(PR_SET_NO_NEW_PRIVS, 1));
        let filter = [
            SockFilter {
                code: BPF_LD_W_ABS,
                jt: 0,
                jf: 0,
                k: 0,
            },
            SockFilter {
                code: BPF_JMP_JEQ_K,
                jt: 0,
                jf: 1,
                k: SYS_GETPID as u32,
            },
            SockFilter {
                code: BPF_RET_K,
                jt: 0,
                jf: 0,
                k: SECCOMP_RET_ERRNO | EPERM as u32,
            },
            SockFilter {
                code: BPF_RET_K,
                jt: 0,
                jf: 0,
                k: SECCOMP_RET_ALLOW,
            },
        ];
        expect_zero(name, install_filter(&filter));
        expect_errno(name, sys_getpid(), EPERM);
        if sys_getuid() < 0 {
            fail(name, 0);
        }

        // A forked child keeps the filter; after exec of the same fixture in
        // helper mode it must still observe EPERM for getpid.
        let child = sys_fork();
        if child < 0 {
            fail(name, child.wrapping_neg());
        }
        if child == 0 {
            if sys_getpid() != -EPERM {
                fail(b"seccomp-exec", 0);
            }
            let argv = [
                b"sandbox\0".as_ptr() as u64,
                b"seccomp-exec\0".as_ptr() as u64,
                0,
            ];
            let result = sys_execve(P_SANDBOX_BIN, &argv);
            fail(
                b"seccomp-exec",
                if result < 0 {
                    result.wrapping_neg()
                } else {
                    0
                },
            );
        }
        wait_ok_child(child, name);
        sys_exit(0);
    }
    wait_ok_child(pid, name);
    ok(name);
}

fn check_seccomp_mkdir() {
    let name = b"seccomp-mkdir";
    let pid = sys_fork();
    if pid < 0 {
        fail(name, pid.wrapping_neg());
    }
    if pid == 0 {
        expect_zero(name, sys_prctl(PR_SET_NO_NEW_PRIVS, 1));
        let filter = [
            SockFilter {
                code: BPF_LD_W_ABS,
                jt: 0,
                jf: 0,
                k: 0,
            },
            SockFilter {
                code: BPF_JMP_JEQ_K,
                jt: 0,
                jf: 1,
                k: SYS_MKDIR as u32,
            },
            SockFilter {
                code: BPF_RET_K,
                jt: 0,
                jf: 0,
                k: SECCOMP_RET_ERRNO | EACCES as u32,
            },
            SockFilter {
                code: BPF_RET_K,
                jt: 0,
                jf: 0,
                k: SECCOMP_RET_ALLOW,
            },
        ];
        expect_zero(name, install_filter(&filter));
        expect_errno(name, sys_mkdir(P_MKDIR_DENIED, 0o755), EACCES);

        let fd = sys_openat(AT_FDCWD, P_SECCOMP_FILE, O_CREAT | O_RDWR, 0o644);
        if fd < 0 {
            fail(name, fd.wrapping_neg());
        }
        let written = sys_write(fd, b"ok");
        if written != 2 {
            if written < 0 {
                fail(name, written.wrapping_neg());
            }
            fail(name, 0);
        }
        expect_zero(name, sys_close(fd));
        expect_zero(name, sys_unlinkat(AT_FDCWD, P_SECCOMP_FILE, 0));
        sys_exit(0);
    }
    wait_ok_child(pid, name);
    ok(name);
}

fn check_seccomp_kill() {
    let name = b"seccomp-kill";
    let pid = sys_fork();
    if pid < 0 {
        fail(name, pid.wrapping_neg());
    }
    if pid == 0 {
        if sys_prctl(PR_SET_NO_NEW_PRIVS, 1) != 0 {
            sys_exit(1);
        }
        let filter = [
            SockFilter {
                code: BPF_LD_W_ABS,
                jt: 0,
                jf: 0,
                k: 0,
            },
            SockFilter {
                code: BPF_JMP_JEQ_K,
                jt: 0,
                jf: 1,
                k: SYS_GETPID as u32,
            },
            SockFilter {
                code: BPF_RET_K,
                jt: 0,
                jf: 0,
                k: SECCOMP_RET_KILL_PROCESS,
            },
            SockFilter {
                code: BPF_RET_K,
                jt: 0,
                jf: 0,
                k: SECCOMP_RET_ALLOW,
            },
        ];
        if install_filter(&filter) != 0 {
            sys_exit(1);
        }
        let _ = sys_getpid();
        sys_exit(2);
    }
    let mut status = 0i32;
    let reaped = sys_wait4(pid, &mut status, 0);
    if reaped < 0 {
        fail(name, reaped.wrapping_neg());
    }
    if reaped != pid {
        fail(name, 0);
    }
    let signal = (status & 0x7f) as i64;
    if signal != SIGSYS {
        fail(name, signal);
    }
    ok(name);
}

fn copy_fixture(name: &[u8], source: &[u8], destination: &[u8]) {
    let src = sys_openat(AT_FDCWD, source, O_RDONLY, 0);
    if src < 0 {
        fail(name, src.wrapping_neg());
    }
    let _ = sys_unlink(destination);
    let dst = sys_openat(AT_FDCWD, destination, O_CREAT | O_RDWR, 0o755);
    if dst < 0 {
        let _ = sys_close(src);
        fail(name, dst.wrapping_neg());
    }
    // COPY_BUF is a static scratch buffer accessed only by this single-threaded
    // fixture; the raw pointer avoids creating a static mut reference.
    let buffer = core::ptr::addr_of_mut!(COPY_BUF) as *mut u8;
    let mut total = 0u64;
    loop {
        let read = syscall6(
            SYS_READ,
            src as u64,
            buffer as u64,
            COPY_BUF_LEN,
            0,
            0,
            0,
        ) as i64;
        if read < 0 {
            fail(name, read.wrapping_neg());
        }
        if read == 0 {
            break;
        }
        let mut written = 0i64;
        while written < read {
            let result = syscall6(
                SYS_WRITE,
                dst as u64,
                (buffer as u64) + written as u64,
                (read - written) as u64,
                0,
                0,
                0,
            ) as i64;
            if result <= 0 {
                if result < 0 {
                    fail(name, result.wrapping_neg());
                }
                fail(name, 0);
            }
            written += result;
        }
        total += read as u64;
    }
    expect_zero(name, sys_close(src));
    expect_zero(name, sys_close(dst));
    if total == 0 {
        fail(name, 0);
    }
}

const COPY_BUF_LEN: u64 = 1024;

fn check_file_caps() {
    let name = b"filecap";
    make_dir(name, P_CAPROOT, 0o755);
    copy_fixture(name, P_SANDBOX_USR, P_CAP_TARGET);
    expect_zero(name, sys_chmod(P_CAP_TARGET, 0o755));
    create_file_with(name, P_CAP_PLAIN, 0o666, b"");
    expect_zero(name, sys_chmod(P_CAP_PLAIN, 0o666));

    expect_zero(name, sys_setxattr(P_CAP_TARGET, P_SECURITY_CAP, &CAP_BLOB, 0));
    let stored = sys_getxattr(P_CAP_TARGET, P_SECURITY_CAP, 0, 0);
    if stored != CAP_BLOB.len() as i64 {
        fail(name, if stored < 0 { stored.wrapping_neg() } else { 0 });
    }

    // Unprivileged setxattr of security.capability must fail with EPERM.
    let setfcap_name = b"filecap-setfcap";
    let spid = sys_fork();
    if spid < 0 {
        fail(name, spid.wrapping_neg());
    }
    if spid == 0 {
        expect_zero(setfcap_name, sys_chroot(P_CAPROOT));
        expect_zero(setfcap_name, sys_setresgid(1000, 1000, 1000));
        expect_zero(setfcap_name, sys_setresuid(1000, 1000, 1000));
        if sys_getuid() != 1000 || sys_geteuid() != 1000 {
            fail(setfcap_name, 0);
        }
        expect_errno(
            setfcap_name,
            sys_setxattr(b"/plain\0", P_SECURITY_CAP, &CAP_BLOB, 0),
            EPERM,
        );
        sys_exit(0);
    }
    wait_ok_child(spid, setfcap_name);
    ok(setfcap_name);

    // Executing the file as a non-root user gains CAP_NET_BIND_SERVICE via
    // the file capability.
    let gpid = sys_fork();
    if gpid < 0 {
        fail(name, gpid.wrapping_neg());
    }
    if gpid == 0 {
        expect_zero(name, sys_chroot(P_CAPROOT));
        expect_zero(name, sys_setresgid(1000, 1000, 1000));
        expect_zero(name, sys_setresuid(1000, 1000, 1000));
        let (r, effective, permitted, _inh) = current_caps();
        if r != 0 {
            fail(name, r.wrapping_neg());
        }
        if effective & CAP_NET_BIND_SERVICE != 0 || permitted & CAP_NET_BIND_SERVICE != 0 {
            fail(name, 0);
        }
        let argv = [
            b"target\0".as_ptr() as u64,
            b"filecap-exec\0".as_ptr() as u64,
            0,
        ];
        let result = sys_execve(b"/target\0", &argv);
        fail(
            b"filecap-exec",
            if result < 0 {
                result.wrapping_neg()
            } else {
                0
            },
        );
    }
    wait_ok_child(gpid, name);
    ok(name);

    // With no_new_privs the same exec must not gain the file capability.
    let nnp = sys_fork();
    if nnp < 0 {
        fail(name, nnp.wrapping_neg());
    }
    if nnp == 0 {
        let nnp_name = b"filecap-nnp";
        expect_zero(nnp_name, sys_chroot(P_CAPROOT));
        expect_zero(nnp_name, sys_prctl(PR_SET_NO_NEW_PRIVS, 1));
        expect_zero(nnp_name, sys_setresgid(1000, 1000, 1000));
        expect_zero(nnp_name, sys_setresuid(1000, 1000, 1000));
        let argv = [
            b"target\0".as_ptr() as u64,
            b"filecap-nnp-exec\0".as_ptr() as u64,
            0,
        ];
        let result = sys_execve(b"/target\0", &argv);
        fail(
            b"filecap-nnp-exec",
            if result < 0 {
                result.wrapping_neg()
            } else {
                0
            },
        );
    }
    wait_ok_child(nnp, b"filecap-nnp");
    ok(b"filecap-nnp");
}

fn check_unix_socket() {
    let name = b"unix-socket";
    let _ = sys_unlink(P_SOCKET);

    let fd = sys_socket(1, 1, 0);
    if fd < 0 {
        fail(name, fd.wrapping_neg());
    }
    let mut addr = SockaddrUn {
        family: 1,
        path: [0u8; 108],
    };
    let raw_path = b"/sandbox.sock";
    addr.path[..raw_path.len()].copy_from_slice(raw_path);
    let addr_len = (2 + raw_path.len() + 1) as u64;

    let bound = sys_bind(fd, &addr, addr_len);
    if bound != 0 {
        let _ = sys_close(fd);
        if bound < 0 {
            fail(name, bound.wrapping_neg());
        }
        fail(name, 0);
    }

    let mut stat = [0u64; 18];
    expect_zero(name, sys_stat(P_SOCKET, &mut stat, 0));
    if stat_mode(&stat) != S_IFSOCK {
        fail(name, 0);
    }
    expect_zero(name, sys_chmod(P_SOCKET, 0o666));
    expect_zero(name, sys_stat(P_SOCKET, &mut stat, 0));
    if stat_perms(&stat) & 0o777 != 0o666 {
        fail(name, 0);
    }
    expect_zero(name, sys_listen(fd, 4));

    let client = sys_socket(1, 1, 0);
    if client < 0 {
        fail(name, client.wrapping_neg());
    }
    let connected = sys_connect(client, &addr, addr_len);
    if connected != 0 {
        let _ = sys_close(client);
        let _ = sys_close(fd);
        if connected < 0 {
            fail(name, connected.wrapping_neg());
        }
        fail(name, 0);
    }
    expect_zero(name, sys_close(client));
    expect_zero(name, sys_close(fd));
    expect_zero(name, sys_unlink(P_SOCKET));
    expect_errno(name, sys_stat(P_SOCKET, &mut stat, 0), ENOENT);
    ok(name);
}

fn check_tmpfs_options() {
    let name = b"tmpfs-options";
    expect_zero(name, sys_mkdir(P_TMPFS, 0o755));
    expect_zero(name, sys_chmod(P_TMPFS, 0o755));
    let mounted = sys_mount(
        b"tmpfs\0",
        P_TMPFS,
        b"tmpfs\0",
        0,
        b"mode=0700,size=4096,uid=0,gid=0\0",
    );
    if mounted != 0 {
        if mounted < 0 {
            fail(name, mounted.wrapping_neg());
        }
        fail(name, 0);
    }

    let mut stat = [0u64; 18];
    expect_zero(name, sys_stat(P_TMPFS, &mut stat, 0));
    if stat_perms(&stat) != 0o700 {
        fail(name, 0);
    }

    let fd = sys_openat(AT_FDCWD, P_TMPFS_FILE, O_CREAT | O_RDWR, 0o644);
    if fd < 0 {
        fail(name, fd.wrapping_neg());
    }
    for _ in 0..16 {
        let written = sys_write(fd, &ZERO_BLOCK);
        if written != ZERO_BLOCK.len() as i64 {
            if written < 0 {
                fail(name, written.wrapping_neg());
            }
            fail(name, 0);
        }
    }
    expect_errno(name, sys_write(fd, b"x"), ENOSPC);
    expect_zero(name, sys_close(fd));
    expect_zero(name, sys_umount2(P_TMPFS, MNT_DETACH));

    expect_zero(name, sys_mkdir(P_BADOPT, 0o755));
    expect_zero(name, sys_chmod(P_BADOPT, 0o755));
    expect_errno(
        name,
        sys_mount(b"tmpfs\0", P_BADOPT, b"tmpfs\0", 0, b"mode=888\0"),
        EINVAL,
    );
    ok(name);
}

fn check_futex() {
    let name = b"futex";
    let word: u32 = 1;
    let word_addr = &word as *const u32 as u64;
    let relative = Timespec {
        tv_sec: 0,
        tv_nsec: 50_000_000,
    };
    expect_errno(
        name,
        sys_futex(
            word_addr,
            FUTEX_WAIT | FUTEX_PRIVATE_FLAG,
            1,
            &relative,
            FUTEX_BITSET_MATCH_ANY,
        ),
        ETIMEDOUT,
    );

    let mut now = Timespec {
        tv_sec: 0,
        tv_nsec: 0,
    };
    expect_zero(name, sys_clock_gettime(CLOCK_MONOTONIC, &mut now));
    let mut sec = now.tv_sec;
    let mut nsec = now.tv_nsec + 50_000_000;
    if nsec >= 1_000_000_000 {
        sec += 1;
        nsec -= 1_000_000_000;
    }
    let deadline = Timespec {
        tv_sec: sec,
        tv_nsec: nsec,
    };
    expect_errno(
        name,
        sys_futex(
            word_addr,
            FUTEX_WAIT_BITSET | FUTEX_PRIVATE_FLAG,
            1,
            &deadline,
            FUTEX_BITSET_MATCH_ANY,
        ),
        ETIMEDOUT,
    );
    ok(name);
}


