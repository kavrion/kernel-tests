#!/usr/bin/env python3
"""Virtio-gpu + DRM smoke test over the QEMU serial console.

Boots the staged ESP with a modern-only ``virtio-gpu-pci`` device
(``disable-legacy=on``), waits for the probe log

    kernel: virtio-gpu ok width=... height=...

and for ``kernel: drm backend=virtio-gpu`` / ``kernel: drm ok``. It then runs
the same ``drm`` userspace fixture as ``drm-smoke.py`` (CREATE_DUMB, shared
mmap, ADDFB2, SETCRTC, PAGE_FLIP, RMFB, DESTROY_DUMB) and requires the full
marker sequence, proving the ioctl path still serves the same uAPI while the
virtio-gpu backend owns the resources.

The QEMU/ANSI driver is reused from ``interactive-smoke.py`` via importlib;
only the Python standard library is used (no pexpect).

Usage:
    python3 gpu-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 90 seconds for the whole session (boot + commands)
    ACCEL      default tcg
    GPU        default 1; 0 prints a skip message and exits 0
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
DEFAULT_TIMEOUT = 90.0
DEFAULT_ACCEL = "tcg"

VIRTIO_GPU_DEVICE = "virtio-gpu-pci,disable-legacy=on"
KERNEL_PROMPT = b"kernel> "
DRM_OK_LINE = b"kernel: drm ok"
VIRTIO_GPU_OK = b"kernel: virtio-gpu ok width="
DRM_BACKEND_LINE = b"kernel: drm backend=virtio-gpu"
MARKERS = (
    (b"drm: version ok", "VERSION marker"),
    (b"drm: dumb ok", "CREATE_DUMB marker"),
    (b"drm: map ok", "mmap/fill marker"),
    (b"drm: flip ok", "SETCRTC/PAGE_FLIP marker"),
    (b"drm: ok", "final drm marker"),
)


def load_driver():
    """Load interactive-smoke.py as a module to reuse QemuSession/AnsiFilter."""
    path = Path(__file__).resolve().parent / "interactive-smoke.py"
    if not path.is_file():
        raise RuntimeError("interactive-smoke.py not found: {}".format(path))
    spec = importlib.util.spec_from_file_location("kernel_interactive_smoke", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load {}".format(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def qemu_has_virtio_gpu(qemu):
    """Return True when QEMU advertises virtio-gpu-pci."""
    try:
        result = subprocess.run(
            [qemu, "-device", "help"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=10,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return b"virtio-gpu-pci" in result.stdout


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

    vars_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        try:
            fd, vars_tmp = tempfile.mkstemp(prefix="kernel-gpu-vars-", suffix=".fd")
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
                    "could not open SERIAL_LOG {}: {}".format(serial_log, exc)
                ) from exc

        command = [
            qemu_path,
            "-machine",
            "q35",
            "-m",
            "2G",
            "-smp",
            "1",
            "-accel",
            accel,
            "-device",
            VIRTIO_GPU_DEVICE,
            "-drive",
            "if=pflash,format=raw,readonly=on,file={}".format(ovmf_code),
            "-drive",
            "if=pflash,format=raw,file={}".format(vars_tmp),
            "-drive",
            "format=raw,file=fat:rw:{}".format(esp),
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]

        print(
            "gpu-smoke: booting {} with {} + {} (timeout {:g}s)".format(
                esp, accel, VIRTIO_GPU_DEVICE, timeout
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
        position = session.wait_for(
            VIRTIO_GPU_OK, 0, "virtio-gpu probe line ('kernel: virtio-gpu ok width=')"
        )
        position = session.wait_for(
            DRM_BACKEND_LINE, position, "selected backend ('kernel: drm backend=virtio-gpu')"
        )
        position = session.wait_for(
            DRM_OK_LINE, position, "DRM registration line ('kernel: drm ok')"
        )
        position = session.wait_for(
            KERNEL_PROMPT, position, "kernel prompt ('kernel> ')"
        )

        print("gpu-smoke: ls /dev/dri", flush=True)
        session.send("ls /dev/dri", "command 'ls /dev/dri'")
        position = session.wait_for(b"card0", position, "dynamic node ('card0')")
        position = session.wait_for(
            KERNEL_PROMPT, position, "kernel prompt after 'ls /dev/dri'"
        )

        print("gpu-smoke: drm", flush=True)
        session.send("drm", "command 'drm'")
        for marker, description in MARKERS:
            position = session.wait_for(marker, position, description)
        session.wait_for(KERNEL_PROMPT, position, "kernel prompt after 'drm'")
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
        print("usage: python3 gpu-smoke.py [ESP_DIR]", file=sys.stderr)
        return 1

    if os.environ.get("GPU", "1") == "0":
        print("gpu-smoke: skipped (GPU=0)", flush=True)
        return 0

    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    esp = (
        Path(argv[1]).expanduser()
        if len(argv) == 2
        else workspace / "esp"
    )

    ovmf_code = Path(os.environ.get("OVMF_CODE", DEFAULT_OVMF_CODE)).expanduser()
    ovmf_vars = Path(os.environ.get("OVMF_VARS", DEFAULT_OVMF_VARS)).expanduser()
    qemu = os.environ.get("QEMU", DEFAULT_QEMU)
    accel = os.environ.get("ACCEL", DEFAULT_ACCEL)

    if not qemu_has_virtio_gpu(qemu):
        print("gpu-smoke: skipped (QEMU has no virtio-gpu-pci)", flush=True)
        return 0

    serial_log = None
    serial_log_env = os.environ.get("SERIAL_LOG")
    if serial_log_env:
        serial_log = Path(serial_log_env).expanduser()

    try:
        timeout = float(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
    except ValueError:
        print(
            "gpu-smoke: invalid TIMEOUT: {}".format(os.environ.get("TIMEOUT")),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print("gpu-smoke: TIMEOUT must be greater than zero", file=sys.stderr)
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "gpu-smoke: FAILED: could not load interactive-smoke.py: {}".format(exc),
            file=sys.stderr,
        )
        return 1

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
        print("gpu-smoke: FAILED: {}".format(exc.message), file=sys.stderr)
        if exc.output:
            print("gpu-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("gpu-smoke: interrupted", file=sys.stderr)
        return 1

    print("gpu-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
