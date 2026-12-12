#!/usr/bin/env python3
"""KMA-M0 smoke test over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF and requires the kernel to load, run and
unload the embedded demo module:

    kernel: boot ok
    kernel: kma init=0x4b4d41
    kernel: kma exit=ok

It also fails on any ``kernel: kma error`` line. The loader runs after paging
and AP parking and before the first driver probe, so the test does not need to
wait for the userland shell.

Only the Python standard library is used (no pexpect).

Usage:
    python3 kma-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp (three directories above this script).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    ACCEL      default tcg
    CPUS       default 1
    TIMEOUT    default 30 seconds
    SERIAL_LOG optional path; keeps the raw serial stream there
"""

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_OVMF_CODE = "/usr/share/edk2/x64/OVMF_CODE.4m.fd"
DEFAULT_OVMF_VARS = "/usr/share/edk2/x64/OVMF_VARS.4m.fd"
DEFAULT_QEMU = "qemu-system-x86_64"
DEFAULT_TIMEOUT = 30.0
DEFAULT_ACCEL = "tcg"
DEFAULT_CPUS = 1

REQUIRED = (
    b"kernel: boot ok",
    b"kernel: kma init=0x4b4d41",
    b"kernel: kma exit=ok",
    b"kernel: kma tampered=rejected",
    b"kernel: kma imports=ok",
)
FORBIDDEN = (b"kernel: kma error",)


class Failure(Exception):
    def __init__(self, message, output=b""):
        super().__init__(message)
        self.message = message
        self.output = output


def require_file(path, description):
    if not path.is_file():
        raise Failure("{} not found: {}".format(description, path))


def read_serial(path):
    try:
        return path.read_bytes()
    except OSError:
        return b""


def stop_qemu(proc):
    if proc is None:
        return
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except OSError:
            try:
                proc.terminate()
            except OSError:
                pass
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            try:
                proc.kill()
            except OSError:
                pass
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass


def format_output(data):
    return data.decode("utf-8", "replace").splitlines()


def main(argv):
    if len(argv) > 2:
        print("usage: python3 kma-smoke.py [ESP_DIR]", file=sys.stderr)
        return 1

    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    esp = Path(argv[1]).expanduser() if len(argv) == 2 else workspace / "esp"
    ovmf_code = Path(os.environ.get("OVMF_CODE", DEFAULT_OVMF_CODE)).expanduser()
    ovmf_vars = Path(os.environ.get("OVMF_VARS", DEFAULT_OVMF_VARS)).expanduser()
    qemu_name = os.environ.get("QEMU", DEFAULT_QEMU)
    accel = os.environ.get("ACCEL", DEFAULT_ACCEL)

    try:
        timeout = float(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
    except ValueError:
        print("kma-smoke: invalid TIMEOUT", file=sys.stderr)
        return 1
    if timeout <= 0:
        print("kma-smoke: TIMEOUT must be greater than zero", file=sys.stderr)
        return 1

    try:
        cpus = int(os.environ.get("CPUS", DEFAULT_CPUS))
    except ValueError:
        print("kma-smoke: invalid CPUS", file=sys.stderr)
        return 1
    if cpus < 1 or cpus > 64:
        print("kma-smoke: CPUS must be between 1 and 64", file=sys.stderr)
        return 1

    serial_log_env = os.environ.get("SERIAL_LOG")
    serial_log = Path(serial_log_env).expanduser() if serial_log_env else None

    proc = None
    tmpdir = None
    serial_file = None
    try:
        if not esp.is_dir():
            raise Failure(
                "ESP directory not found: {} (run 'cargo xtask image' "
                "from {})".format(esp, workspace)
            )
        require_file(esp / "EFI" / "BOOT" / "BOOTX64.EFI", "BOOTX64.EFI")
        require_file(ovmf_code, "OVMF_CODE")
        require_file(ovmf_vars, "OVMF_VARS")

        qemu = shutil.which(qemu_name)
        if qemu is None:
            raise Failure("QEMU not found: {} (install qemu or set QEMU)".format(qemu_name))

        tmpdir = Path(tempfile.mkdtemp(prefix="kernel-kma-smoke-"))
        vars_tmp = tmpdir / "ovmf-vars.fd"
        shutil.copyfile(ovmf_vars, vars_tmp)
        serial_file = serial_log if serial_log is not None else tmpdir / "serial.log"
        if serial_log is not None and not serial_log.parent.exists():
            serial_log.parent.mkdir(parents=True, exist_ok=True)
        try:
            serial_file.write_bytes(b"")
        except OSError as exc:
            raise Failure("could not prepare SERIAL_LOG {}: {}".format(serial_file, exc))

        command = [
            qemu,
            "-machine",
            "q35",
            "-m",
            "2G",
            "-smp",
            str(cpus),
            "-accel",
            accel,
            "-drive",
            "if=pflash,format=raw,readonly=on,file={}".format(ovmf_code),
            "-drive",
            "if=pflash,format=raw,file={}".format(vars_tmp),
            "-drive",
            "format=raw,file=fat:rw:{}".format(esp),
            "-serial",
            "file:{}".format(serial_file),
            "-display",
            "none",
            "-no-reboot",
        ]

        print(
            "kma-smoke: booting {} with {} -smp {} (timeout {:g}s)".format(
                esp, accel, cpus, timeout
            ),
            flush=True,
        )
        try:
            proc = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )
        except OSError as exc:
            raise Failure("could not start QEMU: {}".format(exc))

        deadline = time.monotonic() + timeout
        data = b""
        while time.monotonic() < deadline:
            data = read_serial(serial_file)
            if all(marker in data for marker in REQUIRED):
                break
            if any(marker in data for marker in FORBIDDEN):
                break
            if proc.poll() is not None:
                break
            time.sleep(0.1)

        data = read_serial(serial_file)
        if proc.poll() is not None and proc.returncode not in (None, 0):
            # QEMU non-zero is not fatal by itself: -no-reboot exits when the
            # guest reboots. The marker checks below decide.
            pass
    except Failure as exc:
        print("kma-smoke: FAILED: {}".format(exc.message), file=sys.stderr)
        if exc.output:
            for line in format_output(exc.output):
                print("  " + line, file=sys.stderr)
        return 1
    finally:
        stop_qemu(proc)
        if serial_file is not None:
            data = read_serial(serial_file)
        if tmpdir is not None:
            shutil.rmtree(tmpdir, ignore_errors=True)

    missing = [marker.decode() for marker in REQUIRED if marker not in data]
    if missing:
        print("kma-smoke: FAILED: missing serial markers: {}".format(", ".join(missing)), file=sys.stderr)
        for line in format_output(data)[-40:]:
            print("  " + line, file=sys.stderr)
        return 1

    forbidden = [marker.decode() for marker in FORBIDDEN if marker in data]
    if forbidden:
        print("kma-smoke: FAILED: forbidden markers: {}".format(", ".join(forbidden)), file=sys.stderr)
        for line in format_output(data)[-40:]:
            print("  " + line, file=sys.stderr)
        return 1

    print("kma-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
