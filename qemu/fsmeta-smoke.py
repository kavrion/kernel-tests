#!/usr/bin/env python3
"""Filesystem metadata acceptance smoke test over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF, waits for the userland shell prompt and
drives busybox/ash through the F3.1 local-filesystem surface: symlink, hard
link, rename, chmod, chown and utimensat. It then verifies the results through
`stat` and `readlink`.

Usage:
    python3 fsmeta-smoke.py [ESP_DIR]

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

COMMANDS = (
    "bb rm -rf /tmp/fsmeta",
    "bb mkdir -p /tmp/fsmeta",
    "bb dd if=/dev/zero of=/tmp/fsmeta/a bs=4 count=1",
    "bb ln -s a /tmp/fsmeta/link",
    "bb ln /tmp/fsmeta/a /tmp/fsmeta/hard",
    "bb chmod 600 /tmp/fsmeta/a",
    "bb chown 1000:1000 /tmp/fsmeta/a",
    "bb mv /tmp/fsmeta/hard /tmp/fsmeta/moved",
    "bb stat -c %a:%u:%g:%h /tmp/fsmeta/a",
    "bb stat -c %F /tmp/fsmeta/link",
    "bb readlink /tmp/fsmeta/link",
    "bb touch -d @1234567890 /tmp/fsmeta/a",
    "bb stat -c %Y /tmp/fsmeta/a",
)

CHECKS = (
    (b"600:1000:1000:2", "chmod/chown/hard-link metadata"),
    (b"symbolic link", "symlink type"),
    (b"\na\n", "readlink target"),
    (b"1234567890", "utimensat mtime"),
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


def run_smoke(driver, esp, ovmf_code, ovmf_vars, qemu, accel, timeout, serial_log=None):
    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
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

    vars_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        fd, vars_tmp = tempfile.mkstemp(prefix="kernel-fsmeta-vars-", suffix=".fd")
        os.close(fd)
        shutil.copyfile(ovmf_vars, vars_tmp)
        deadline = time.monotonic() + timeout
        command = [
            qemu_path,
            "-machine",
            "q35,accel={}".format(accel),
            "-m",
            "2048",
            "-drive",
            "if=pflash,format=raw,readonly=on,file={}".format(ovmf_code),
            "-drive",
            "if=pflash,format=raw,file={}".format(vars_tmp),
            "-drive",
            "format=raw,file=fat:rw:{}".format(esp),
            "-display",
            "none",
            "-serial",
            "stdio",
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
        for index, text in enumerate(COMMANDS, start=1):
            print("fsmeta-smoke: command {}/{}".format(index, len(COMMANDS)), flush=True)
            session.send(text, "fsmeta command")
            position = session.wait_for(
                KERNEL_PROMPT, position, "kernel prompt after fsmeta command"
            )
        end = position
        for marker, description in CHECKS:
            marker_position = session.text.find(marker, 0)
            if marker_position < 0 or marker_position >= end:
                raise driver.Failure("missing {} ({!r})".format(description, marker))
            print("fsmeta-smoke: {} OK".format(description), flush=True)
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


def main(argv):
    if len(argv) > 2:
        print("usage: python3 fsmeta-smoke.py [ESP_DIR]", file=sys.stderr)
        return 2
    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    esp = Path(argv[1]) if len(argv) == 2 else workspace / "esp"
    driver = load_driver()
    accel = os.environ.get("ACCEL", DEFAULT_ACCEL)
    try:
        timeout = float(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
        if timeout <= 0:
            raise ValueError
    except ValueError:
        print("fsmeta-smoke: invalid TIMEOUT", file=sys.stderr)
        return 2
    try:
        run_smoke(
            driver,
            esp,
            os.environ.get("OVMF_CODE", DEFAULT_OVMF_CODE),
            os.environ.get("OVMF_VARS", DEFAULT_OVMF_VARS),
            os.environ.get("QEMU", DEFAULT_QEMU),
            accel,
            timeout,
            os.environ.get("SERIAL_LOG"),
        )
    except driver.Failure as exc:
        print("fsmeta-smoke: FAILED: {}".format(exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("fsmeta-smoke: interrupted", file=sys.stderr)
        return 130
    print("fsmeta-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
