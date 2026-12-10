#!/usr/bin/env python3
"""Virtio-9p read-write mount smoke test over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF and a legacy virtio-9p device exporting a
temporary host directory as mount tag ``host0``. The kernel mounts it at
``/host``; the smoke first lists the directory, reads ``hello.txt`` and checks
its metadata through busybox stat. It then enters BusyBox ash with ``bb sh``
and exercises the writable 9P2000.L client: create, mkdir, symlink, rename,
chmod and unlink. After QEMU exits the host-side temporary share is inspected
with Python, so the changes must be visible outside the guest.

Usage:
    python3 9p-smoke.py [ESP_DIR]

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 90 seconds for the whole session
    ACCEL      default tcg
    SERIAL_LOG optional path for the raw serial stream
"""

import importlib.util
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_OVMF_CODE = "/usr/share/edk2/x64/OVMF_CODE.4m.fd"
DEFAULT_OVMF_VARS = "/usr/share/edk2/x64/OVMF_VARS.4m.fd"
DEFAULT_QEMU = "qemu-system-x86_64"
DEFAULT_TIMEOUT = 90.0
DEFAULT_ACCEL = "tcg"

KERNEL_PROMPT = b"kernel> "
# BusyBox ash may include the cwd in the prompt; the common suffix is enough.
ASH_PROMPT = b"# "
HELLO = b"hello from 9p\n"
BUSYBOX_BANNER = b"BusyBox v"

# Commands sent to the interactive ash. Each entry is
# (command, expected markers, human-readable description). Markers may appear
# in any order and are checked before the next prompt.
RW_STEPS = (
    ("echo rw > /host/rw.txt", (), "create rw.txt"),
    ("mkdir /host/rwdir", (), "mkdir rwdir"),
    ("ln -s rw.txt /host/link", (), "symlink link"),
    ("mv /host/rw.txt /host/moved.txt", (), "rename moved.txt"),
    ("chmod 600 /host/moved.txt", (), "chmod moved.txt"),
    ("touch -d @1234567890 /host/moved.txt", (), "set times"),
    ("ln /host/moved.txt /host/hard", (), "hard link"),
    ("busybox mknod /host/fifo p", (), "mknod fifo"),
    ("mkdir /host/rmdir", (), "mkdir rmdir"),
    ("rmdir /host/rmdir", (), "rmdir rmdir"),
    ("echo truncated > /host/trunc.txt", (), "create trunc.txt"),
    (": > /host/trunc.txt", (), "truncate trunc.txt"),
    ("echo gone > /host/rm.txt", (), "create rm.txt"),
    ("rm /host/rm.txt", (), "unlink rm.txt"),
    ("cat /host/moved.txt", (b"rw",), "read moved.txt"),
    ("ls -l /host/moved.txt", (b"-rw-------",), "mode moved.txt"),
    ("readlink /host/link", (b"rw.txt",), "readlink link"),
)


def load_driver():
    path = Path(__file__).resolve().parent / "interactive-smoke.py"
    if not path.is_file():
        raise RuntimeError("interactive-smoke.py not found: {}".format(path))
    spec = importlib.util.spec_from_file_location("kernel_interactive_smoke", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load {}".format(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_ash_command(session, position, command, markers, description):
    """Send one ash command, require its markers and synchronize on the prompt."""
    session.send(command, description)
    ends = [
        session.wait_for(marker, position, "{} marker".format(description))
        for marker in markers
    ]
    if ends:
        position = max(ends)
    return session.wait_for(
        ASH_PROMPT, position, "ash prompt after {}".format(description)
    )


def verify_share(driver, share):
    """Check the host side of the temporary 9p export after QEMU exits."""
    share = Path(share)
    moved = share / "moved.txt"
    if not moved.is_file():
        raise driver.Failure("host share has no moved.txt after the guest rename")
    data = moved.read_bytes()
    if data != b"rw\n":
        raise driver.Failure(
            "host moved.txt content is {!r}, expected b'rw\\n'".format(data)
        )
    mode = moved.stat().st_mode & 0o777
    if mode != 0o600:
        raise driver.Failure(
            "host moved.txt mode is {:o}, expected 600".format(mode)
        )
    if int(moved.stat().st_mtime) != 1234567890:
        raise driver.Failure(
            "host moved.txt mtime is {}, expected 1234567890".format(
                int(moved.stat().st_mtime)
            )
        )
    hard = share / "hard"
    if not hard.is_file():
        raise driver.Failure("host share has no hard link")
    if hard.stat().st_ino != moved.stat().st_ino:
        raise driver.Failure("host hard and moved.txt have different inodes")
    if hard.stat().st_nlink != 2:
        raise driver.Failure(
            "host hard link count is {}, expected 2".format(hard.stat().st_nlink)
        )
    fifo = share / "fifo"
    if not fifo.exists() or not stat.S_ISFIFO(fifo.stat().st_mode):
        raise driver.Failure("host share has no FIFO node")
    if (share / "rmdir").exists():
        raise driver.Failure("host share still has rmdir after the guest rmdir")
    truncated = share / "trunc.txt"
    if not truncated.is_file():
        raise driver.Failure("host share has no trunc.txt")
    if truncated.read_bytes() != b"":
        raise driver.Failure("host trunc.txt is not empty after truncate")
    if not (share / "rwdir").is_dir():
        raise driver.Failure("host share has no rwdir directory")
    link = share / "link"
    if not link.is_symlink():
        raise driver.Failure("host link is not a symbolic link")
    target = os.readlink(link)
    if target != "rw.txt":
        raise driver.Failure(
            "host link target is {!r}, expected 'rw.txt'".format(target)
        )
    if (share / "rw.txt").exists():
        raise driver.Failure("host share still has rw.txt after the guest rename")
    if (share / "rm.txt").exists():
        raise driver.Failure("host share still has rm.txt after the guest unlink")


def run_smoke(driver, esp, ovmf_code, ovmf_vars, qemu, accel, timeout, serial_log=None):
    workspace = Path(__file__).resolve().parent.parent.parent.parent
    if not esp.is_dir():
        raise driver.Failure(
            "ESP directory not found: {} (run 'cargo xtask image' from {})".format(
                esp, workspace
            )
        )
    boot_efi = esp / "EFI" / "BOOT" / "BOOTX64.EFI"
    if not boot_efi.is_file():
        raise driver.Failure(
            "ESP has no EFI/BOOT/BOOTX64.EFI: {} (run 'cargo xtask image')".format(
                boot_efi
            )
        )
    ovmf_code = Path(ovmf_code)
    ovmf_vars = Path(ovmf_vars)
    driver.require_file(ovmf_code, "OVMF_CODE")
    driver.require_file(ovmf_vars, "OVMF_VARS")
    qemu_path = shutil.which(qemu)
    if qemu_path is None:
        raise driver.Failure("QEMU not found: {} (install qemu)".format(qemu))

    share = tempfile.mkdtemp(prefix="kernel-9p-share-")
    (Path(share) / "hello.txt").write_bytes(HELLO)
    (Path(share) / "subdir").mkdir()
    (Path(share) / "subdir" / "nested.txt").write_text("nested\n", encoding="utf-8")
    vars_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        fd, vars_tmp = tempfile.mkstemp(prefix="kernel-9p-vars-", suffix=".fd")
        os.close(fd)
        shutil.copyfile(ovmf_vars, vars_tmp)
        deadline = time.monotonic() + timeout
        command = [
            qemu_path,
            "-machine",
            "q35,accel={}".format(accel),
            "-m",
            "2048",
            "-smp",
            "2",
            "-drive",
            "if=pflash,format=raw,readonly=on,file={}".format(ovmf_code),
            "-drive",
            "if=pflash,format=raw,file={}".format(vars_tmp),
            "-drive",
            "format=raw,file=fat:rw:{}".format(esp),
            "-fsdev",
            "local,id=fsdev0,path={},security_model=none".format(share),
            "-device",
            "virtio-9p-pci,fsdev=fsdev0,mount_tag=host0,"
            "disable-legacy=off,disable-modern=on",
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]
        if serial_log is not None:
            serial_file = open(serial_log, "wb")
        proc = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        session = driver.QemuSession(proc, deadline, serial_file)
        serial_file = None
        position = session.wait_for(KERNEL_PROMPT, 0, "kernel prompt")

        # The read-write phase needs BusyBox ash and its applets. Report a
        # missing fixture instead of timing out later at 'bb stat'.
        try:
            session.send("bb", "busybox availability")
            position = session.wait_for(BUSYBOX_BANNER, position, "busybox banner")
        except driver.Failure as exc:
            raise driver.Failure(
                "busybox 'bb' is unavailable; the 9p read-write smoke needs it",
                session.diagnostics(),
            ) from exc
        position = session.wait_for(
            KERNEL_PROMPT, position, "kernel prompt after busybox check"
        )

        session.send("ls /host", "ls /host")
        position = session.wait_for(b"hello.txt", position, "hello.txt entry")
        position = session.wait_for(KERNEL_PROMPT, position, "kernel prompt after ls")
        session.send("cat /host/hello.txt", "cat hello.txt")
        position = session.wait_for(HELLO, position, "file contents")
        position = session.wait_for(KERNEL_PROMPT, position, "kernel prompt after cat")
        session.send(
            "bb stat -c %F /host/hello.txt", "stat hello.txt"
        )
        position = session.wait_for(b"regular file", position, "regular file")
        position = session.wait_for(
            KERNEL_PROMPT, position, "kernel prompt after stat"
        )
        session.send("cat /host/subdir/nested.txt", "nested file")
        position = session.wait_for(b"nested", position, "nested contents")
        position = session.wait_for(
            KERNEL_PROMPT, position, "kernel prompt after nested cat"
        )
        session.send("echo 9p-ok", "marker")
        position = session.wait_for(b"9p-ok", position, "marker output")
        position = session.wait_for(
            KERNEL_PROMPT, position, "kernel prompt after marker"
        )

        # Interactive ash: the fixture shell has no quoting, so `bb sh -c`
        # cannot carry a multi-command script. `bb sh` gives us the same
        # redirections and applets one line at a time.
        session.send("bb sh", "bb sh")
        try:
            position = session.wait_for(
                ASH_PROMPT, position, "ash prompt after 'bb sh'"
            )
        except driver.Failure as exc:
            raise driver.Failure(
                "busybox 'bb sh' is unavailable; the 9p read-write smoke needs it",
                session.diagnostics(),
            ) from exc
        for command, markers, description in RW_STEPS:
            position = run_ash_command(
                session, position, command, markers, description
            )
        session.send("exit", "ash exit")
        position = session.wait_for(
            b"bb: status=0", position, "ash exit status ('bb: status=0')"
        )
        position = session.wait_for(
            KERNEL_PROMPT, position, "kernel prompt after ash exit"
        )

        # QEMU's local 9p backend writes through to the host; stop it before
        # reading the share so the check does not race guest activity.
        session.close()
        session = None
        driver.stop_qemu(proc)
        proc = None
        verify_share(driver, share)
    finally:
        if session is not None:
            session.close()
        driver.stop_qemu(proc)
        if serial_file is not None:
            try:
                serial_file.close()
            except OSError:
                pass
        if vars_tmp is not None:
            try:
                os.unlink(vars_tmp)
            except OSError:
                pass
        shutil.rmtree(share, ignore_errors=True)


def main(argv):
    if len(argv) > 2:
        print("usage: python3 9p-smoke.py [ESP_DIR]", file=sys.stderr)
        return 2
    driver = load_driver()
    workspace = Path(__file__).resolve().parent.parent.parent.parent
    esp = Path(argv[1]) if len(argv) == 2 else workspace / "esp"
    try:
        timeout = float(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
        if timeout <= 0:
            raise ValueError
    except ValueError:
        print("9p-smoke: invalid TIMEOUT", file=sys.stderr)
        return 2
    try:
        run_smoke(
            driver,
            esp,
            os.environ.get("OVMF_CODE", DEFAULT_OVMF_CODE),
            os.environ.get("OVMF_VARS", DEFAULT_OVMF_VARS),
            os.environ.get("QEMU", DEFAULT_QEMU),
            os.environ.get("ACCEL", DEFAULT_ACCEL),
            timeout,
            os.environ.get("SERIAL_LOG"),
        )
    except driver.Failure as exc:
        print("9p-smoke: FAILED: {}".format(exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("9p-smoke: interrupted", file=sys.stderr)
        return 130
    print("9p-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
