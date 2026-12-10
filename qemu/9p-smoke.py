#!/usr/bin/env python3
"""Virtio-9p read-only mount smoke test over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF and a legacy virtio-9p device exporting a
temporary host directory as mount tag ``host0``. The kernel mounts it at
``/host``; the smoke lists the directory, reads ``hello.txt`` and checks its
metadata through busybox stat.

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
HELLO = b"hello from 9p\n"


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

        session.send("ls /host", "ls /host")
        position = session.wait_for(b"hello.txt", position, "hello.txt entry")
        session.send("cat /host/hello.txt", "cat hello.txt")
        position = session.wait_for(HELLO, position, "file contents")
        session.send(
            "bb stat -c %F /host/hello.txt", "stat hello.txt"
        )
        position = session.wait_for(b"regular file", position, "regular file")
        session.send("cat /host/subdir/nested.txt", "nested file")
        position = session.wait_for(b"nested", position, "nested contents")
        session.send("echo 9p-ok", "marker")
        position = session.wait_for(b"9p-ok", position, "marker output")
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
