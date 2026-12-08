#!/usr/bin/env python3
"""Legacy virtio-blk and virtio-rng smoke test over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF and two legacy virtio PCI devices: a
temporary 1 MiB raw disk and a virtio-rng device. The disk starts with the
ASCII marker ``KERNEL0!`` at offset 0; the kernel self-test reads sector 0 and
logs its first dword in little-endian (`0x4e52454b` = "KERN"). The test
requires the capacity line (2048 sectors), the sector-0 line and
``kernel: virtio-rng ok``, stops QEMU and then checks that the temporary disk
still contains the marker: boot must not write to it. The serial driver is
reused from ``interactive-smoke.py`` via importlib; only the Python standard
library is used (no pexpect).

Usage:
    python3 virtio-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 60 seconds for the whole session (boot + markers)
    ACCEL      default tcg
    SERIAL_LOG optional path; when set, the raw serial stream is written there
"""

import importlib.util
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
DEFAULT_TIMEOUT = 60.0
DEFAULT_ACCEL = "tcg"

IMAGE_SIZE = 1024 * 1024
SECTOR_SIZE = 512
MAGIC = b"KERNEL0!"
# The kernel logs the first dword of sector 0 in little-endian; derive it from
# the marker so a pattern change cannot silently desynchronize the test.
MAGIC_DWORD = int.from_bytes(MAGIC[:4], "little")
CAPACITY_MARKER = "kernel: virtio-blk capacity={}".format(
    IMAGE_SIZE // SECTOR_SIZE
).encode("ascii")
SECTOR_MARKER = "kernel: virtio-blk sector0=0x{:016x}".format(
    MAGIC_DWORD
).encode("ascii")
RNG_MARKER = b"kernel: virtio-rng ok"


def load_driver():
    """Load interactive-smoke.py as a module to reuse QemuSession/AnsiFilter."""
    path = Path(__file__).resolve().parent / "interactive-smoke.py"
    if not path.is_file():
        raise RuntimeError("interactive-smoke.py not found: {}".format(path))
    spec = importlib.util.spec_from_file_location(
        "kernel_interactive_smoke", path
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load {}".format(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify_disk(driver, path):
    """Require the temporary disk to keep its size and sector-0 marker."""
    try:
        with open(path, "rb") as handle:
            magic = handle.read(len(MAGIC))
            size = os.fstat(handle.fileno()).st_size
    except OSError as exc:
        raise driver.Failure(
            "could not read temporary disk {}: {}".format(path, exc)
        ) from exc

    if size != IMAGE_SIZE:
        raise driver.Failure(
            "temporary disk size changed: {} bytes (expected {})".format(
                size, IMAGE_SIZE
            )
        )
    if magic != MAGIC:
        raise driver.Failure(
            "temporary disk was modified: sector 0 starts with {!r} "
            "(expected {!r})".format(magic, MAGIC)
        )


def run_smoke(
    driver,
    esp,
    ovmf_code,
    ovmf_vars,
    qemu,
    accel,
    timeout,
    serial_log=None,
):
    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent

    if not esp.is_dir():
        raise driver.Failure(
            "ESP directory not found: {} "
            "(run 'cargo xtask image' from {})".format(esp, workspace)
        )
    boot_efi = esp / "EFI" / "BOOT" / "BOOTX64.EFI"
    if not boot_efi.is_file():
        raise driver.Failure(
            "ESP has no EFI/BOOT/BOOTX64.EFI: {} "
            "(run 'cargo xtask image' from {})".format(esp, workspace)
        )

    driver.require_file(ovmf_code, "OVMF_CODE")
    driver.require_file(ovmf_vars, "OVMF_VARS")

    qemu_path = shutil.which(qemu)
    if qemu_path is None:
        raise driver.Failure(
            "QEMU not found: {} (install qemu or set QEMU)".format(qemu)
        )

    image_tmp = None
    vars_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        try:
            fd, image_tmp = tempfile.mkstemp(
                prefix="kernel-virtio-disk-", suffix=".img"
            )
        except OSError as exc:
            raise driver.Failure(
                "could not create temporary disk: {}".format(exc)
            ) from exc
        try:
            try:
                os.ftruncate(fd, IMAGE_SIZE)
                os.lseek(fd, 0, os.SEEK_SET)
                written = os.write(fd, MAGIC)
                if written != len(MAGIC):
                    raise OSError(
                        "short write ({} of {} bytes)".format(
                            written, len(MAGIC)
                        )
                    )
            except OSError as exc:
                raise driver.Failure(
                    "could not prepare temporary disk: {}".format(exc)
                ) from exc
        finally:
            os.close(fd)

        try:
            fd, vars_tmp = tempfile.mkstemp(
                prefix="kernel-virtio-vars-", suffix=".fd"
            )
            os.close(fd)
            shutil.copyfile(ovmf_vars, vars_tmp)
        except OSError as exc:
            raise driver.Failure(
                "could not prepare OVMF variables: {}".format(exc)
            ) from exc

        if serial_log is not None:
            try:
                serial_file = open(serial_log, "wb")
            except OSError as exc:
                raise driver.Failure(
                    "could not open SERIAL_LOG {}: {}".format(
                        serial_log, exc
                    )
                ) from exc

        command = [
            qemu_path,
            "-machine",
            "q35",
            "-m",
            "2G",
            "-smp",
            "2",
            "-accel",
            accel,
            "-drive",
            "if=pflash,format=raw,readonly=on,file={}".format(ovmf_code),
            "-drive",
            "if=pflash,format=raw,file={}".format(vars_tmp),
            "-drive",
            "format=raw,file=fat:rw:{}".format(esp),
            "-drive",
            "if=none,id=disk,file={},format=raw".format(image_tmp),
            "-device",
            "virtio-blk-pci,disable-modern=on,drive=disk",
            "-device",
            "virtio-rng-pci,disable-modern=on",
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]

        print(
            "virtio-smoke: booting {} with {} (timeout {:g}s)".format(
                esp, accel, timeout
            ),
            flush=True,
        )
        deadline = time.monotonic() + timeout
        try:
            proc = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,
                shell=False,
                start_new_session=True,
            )
        except OSError as exc:
            raise driver.Failure(
                "could not start QEMU ({}): {}".format(qemu_path, exc)
            ) from exc

        session = driver.QemuSession(proc, deadline, serial_file)
        serial_file = None

        # The kernel logs sector0 before capacity and virtio-rng after the
        # block device, but accept any order: every marker is searched from
        # the start of the captured output.
        print(
            "virtio-smoke: waiting for virtio-blk and virtio-rng markers",
            flush=True,
        )
        session.wait_for(
            CAPACITY_MARKER,
            0,
            "virtio-blk capacity mark ({!r})".format(CAPACITY_MARKER),
        )
        session.wait_for(
            SECTOR_MARKER,
            0,
            "virtio-blk sector0 mark ({!r})".format(SECTOR_MARKER),
        )
        session.wait_for(
            RNG_MARKER,
            0,
            "virtio-rng ok mark ({!r})".format(RNG_MARKER),
        )
        print(
            "virtio-smoke: capacity, sector0 and virtio-rng markers OK",
            flush=True,
        )

        driver.stop_qemu(proc)
        proc = None
        verify_disk(driver, image_tmp)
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
        if image_tmp is not None:
            try:
                os.unlink(image_tmp)
            except OSError:
                pass


def main(argv):
    if len(argv) > 2:
        print("usage: python3 virtio-smoke.py [ESP_DIR]", file=sys.stderr)
        return 1

    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    esp = (
        Path(argv[1]).expanduser()
        if len(argv) == 2
        else workspace / "esp"
    )

    ovmf_code = Path(
        os.environ.get("OVMF_CODE", DEFAULT_OVMF_CODE)
    ).expanduser()
    ovmf_vars = Path(
        os.environ.get("OVMF_VARS", DEFAULT_OVMF_VARS)
    ).expanduser()
    qemu = os.environ.get("QEMU", DEFAULT_QEMU)
    accel = os.environ.get("ACCEL", DEFAULT_ACCEL)

    serial_log = None
    serial_log_env = os.environ.get("SERIAL_LOG")
    if serial_log_env:
        serial_log = Path(serial_log_env).expanduser()

    try:
        timeout = float(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
    except ValueError:
        print(
            "virtio-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "virtio-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "virtio-smoke: FAILED: could not load interactive-smoke.py: "
            "{}".format(exc),
            file=sys.stderr,
        )
        return 1

    # Terminate signals raise KeyboardInterrupt so the cleanup in run_smoke
    # (QEMU, serial log, OVMF variables and disk tmpfiles) always runs.
    for signum in (signal.SIGTERM, signal.SIGHUP):
        try:
            signal.signal(signum, driver.interrupt_on_signal)
        except (OSError, ValueError):
            pass

    try:
        run_smoke(
            driver,
            esp,
            ovmf_code,
            ovmf_vars,
            qemu,
            accel,
            timeout,
            serial_log,
        )
    except driver.Failure as exc:
        print(
            "virtio-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("virtio-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("virtio-smoke: interrupted", file=sys.stderr)
        return 1

    print("virtio-smoke: OK", flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv))
