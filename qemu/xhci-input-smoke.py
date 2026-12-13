#!/usr/bin/env python3
"""xHCI boot-keyboard evdev acceptance smoke test over the QEMU serial console.

Boots the staged ESP with OVMF and a QEMU xHCI controller with one ``usb-kbd``
(no ``virtio-keyboard-pci``), waits for ``kernel: xhci ready`` and the userland
prompt, runs the ``input`` builtin, waits until the fixture has validated
``EVIOCGNAME`` (``xhci-kbd``) and the bitmap ioctls, injects ``sendkey a``
through the QEMU monitor, and requires the fixture markers:

    input: name=xhci-kbd
    input: bits ok
    input: key ok
    input: ok
    input: status=0

It also requires the virtio fallback log (``kernel: virtio-input none``) and
fails if ``kernel: xhci error``, ``input: fail`` or a panic appears anywhere in
the serial stream.

The QEMU/ANSI driver is reused from ``interactive-smoke.py`` via importlib;
only the Python standard library is used (no pexpect).

Usage:
    python3 xhci-input-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 90 seconds for the whole session (boot + commands)
    ACCEL      default tcg
    XHCI       default 1; 0 prints a skip message and exits 0
    SERIAL_LOG optional path; when set, the raw serial stream is written there
"""

import importlib.util
import os
import re
import shutil
import signal
import socket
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
XHCI_PROBE_LINE = b"kernel: xhci ready"
VIRTIO_NONE_LINE = b"kernel: virtio-input none"
NAME_MARKER = b"input: name=xhci-kbd"
BITS_MARKER = b"input: bits ok"
MARKERS = (
    (b"input: key ok", "injected KEY_A marker"),
    (b"input: ok", "final input marker"),
    (b"input: status=0", "reaped fixture status"),
)
FORBIDDEN = (
    (b"kernel: xhci error", "xHCI probe error"),
    (b"input: fail", "input fixture failure"),
    (b"KERNEL PANIC", "kernel panic"),
    (b"kernel: panic", "kernel panic"),
)
MSIX_PATTERN = re.compile(rb"kernel: xhci msix=([01])")
IRQ_PATTERN = re.compile(rb"kernel: xhci irq=([0-9]+)")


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


def qemu_device_list(qemu, driver):
    """Return the ``-device help`` output, raising a Failure on error."""
    try:
        result = subprocess.run(
            [qemu, "-device", "help"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise driver.Failure(
            "could not query QEMU devices ({}): {}".format(qemu, exc)
        ) from exc
    return result.stdout


def qemu_has_usb_keyboard(driver, qemu):
    """Return True when this QEMU build lists qemu-xhci and usb-kbd."""
    devices = qemu_device_list(qemu, driver)
    return b"qemu-xhci" in devices and b"usb-kbd" in devices


def connect_monitor(path, driver, deadline):
    """Connect to the QEMU HMP unix socket, retrying until the deadline."""
    while time.monotonic() < deadline:
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            client.connect(str(path))
            return client
        except OSError:
            client.close()
            time.sleep(0.05)
    raise driver.Failure("timed out connecting to the QEMU monitor")


def send_key(monitor, driver):
    """Send one ``sendkey a`` HMP command through the monitor."""
    try:
        monitor.sendall(b"sendkey a\n")
    except OSError as exc:
        raise driver.Failure(
            "could not send sendkey through the monitor: {}".format(exc)
        ) from exc


def check_forbidden(driver, session):
    """Fail when any forbidden marker appeared in the serial stream."""
    for pattern, description in FORBIDDEN:
        if session.text.find(pattern, 0) >= 0:
            raise driver.Failure("forbidden {} appeared".format(description))


def log_bytes(session):
    """Return the filtered serial stream as bytes for regex parsing."""
    return "\n".join(session.text.tail_lines(100000)).encode(
        "utf-8", "replace"
    )


def check_msix(driver, session):
    """Require MSI-X and an interrupt, unless the device lacks MSI-X.

    QEMU xHCI normally exposes MSI-X via ``qemu-xhci``. When it does not, the
    kernel logs ``kernel: xhci msix=0`` and this smoke documents the polling
    degradation instead of failing the keyboard acceptance path.
    """
    raw = log_bytes(session)
    matches = MSIX_PATTERN.findall(raw)
    if not matches:
        raise driver.Failure(
            "missing 'kernel: xhci msix=N' line (init must log the MSI-X state)"
        )
    if matches[-1] != b"1":
        print(
            "xhci-input-smoke: warning: xHCI MSI-X is not exposed by this "
            "device; the polling event ring remains authoritative",
            flush=True,
        )
        return
    irqs = IRQ_PATTERN.findall(raw)
    if not irqs:
        raise driver.Failure(
            "MSI-X is enabled but 'kernel: xhci irq=N' is missing"
        )
    if int(irqs[-1]) == 0:
        raise driver.Failure(
            "MSI-X is enabled but no xHCI interrupt was delivered after sendkey"
        )
    print(
        "xhci-input-smoke: msix irq={} ok".format(int(irqs[-1])), flush=True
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
    if not qemu_has_usb_keyboard(driver, qemu_path):
        print(
            "xhci-input-smoke: skipped (QEMU lacks qemu-xhci/usb-kbd)",
            flush=True,
        )
        return

    vars_tmp = None
    monitor_dir = None
    proc = None
    session = None
    serial_file = None
    monitor = None
    try:
        try:
            fd, vars_tmp = tempfile.mkstemp(
                prefix="kernel-xhci-vars-", suffix=".fd"
            )
            os.close(fd)
            shutil.copyfile(ovmf_vars, vars_tmp)
            monitor_dir = tempfile.mkdtemp(prefix="kernel-xhci-mon-")
        except OSError as exc:
            raise driver.Failure(
                "could not prepare OVMF variables/monitor: {}".format(exc)
            ) from exc
        monitor_path = Path(monitor_dir) / "hmp.sock"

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
            "1",
            "-accel",
            accel,
            "-drive",
            "if=pflash,format=raw,readonly=on,file={}".format(ovmf_code),
            "-drive",
            "if=pflash,format=raw,file={}".format(vars_tmp),
            "-drive",
            "format=raw,file=fat:rw:{}".format(esp),
            "-device",
            "qemu-xhci",
            "-device",
            "usb-kbd",
            "-monitor",
            "unix:{},server,nowait".format(monitor_path),
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]

        print(
            "xhci-input-smoke: booting {} with {} (timeout {:g}s)".format(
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
        position = session.wait_for(
            KERNEL_PROMPT, 0, "kernel prompt ('kernel> ')"
        )
        session.wait_for(VIRTIO_NONE_LINE, 0, "virtio-input fallback line")
        session.wait_for(XHCI_PROBE_LINE, 0, "xHCI probe line")

        monitor = connect_monitor(monitor_path, driver, deadline)

        print("xhci-input-smoke: input", flush=True)
        session.send("input", "command 'input'")
        position = session.wait_for(
            NAME_MARKER, position, "EVIOCGNAME marker ('input: name=xhci-kbd')"
        )
        session.wait_for(
            BITS_MARKER, position, "bitmap marker ('input: bits ok')"
        )

        # The fixture is now blocked in poll(POLLIN); inject KEY_A.
        print("xhci-input-smoke: sendkey a", flush=True)
        send_key(monitor, driver)
        ends = [
            session.wait_for(marker, position, description)
            for marker, description in MARKERS
        ]
        position = max(ends)
        session.wait_for(
            KERNEL_PROMPT, position, "kernel prompt after input"
        )
        check_msix(driver, session)
        check_forbidden(driver, session)
    finally:
        if monitor is not None:
            try:
                monitor.close()
            except OSError:
                pass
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
        if monitor_dir is not None:
            try:
                shutil.rmtree(monitor_dir)
            except OSError:
                pass


def main(argv):
    if len(argv) > 2:
        print(
            "usage: python3 xhci-input-smoke.py [ESP_DIR]", file=sys.stderr
        )
        return 1

    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    esp = (
        Path(argv[1]).expanduser()
        if len(argv) == 2
        else workspace / "esp"
    )

    if os.environ.get("XHCI", "1") == "0":
        print("xhci-input-smoke: skipped (XHCI=0)", flush=True)
        return 0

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
            "xhci-input-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "xhci-input-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "xhci-input-smoke: FAILED: could not load interactive-smoke.py: "
            "{}".format(exc),
            file=sys.stderr,
        )
        return 1

    # Terminate signals raise KeyboardInterrupt so the cleanup in run_smoke
    # (QEMU, serial log, OVMF variables, monitor socket) always runs.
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
            "xhci-input-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("xhci-input-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("xhci-input-smoke: interrupted", file=sys.stderr)
        return 1

    print("xhci-input-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
