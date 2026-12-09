#!/usr/bin/env python3
"""UDP end-to-end smoke test for the kernel over QEMU user-mode networking.

Boots the staged ESP with QEMU/OVMF and a legacy virtio-net device attached to
a user-mode network, starts a UDP server on the host at 0.0.0.0:45678 and runs
the `net` builtin. The guest fixture binds an ephemeral port, sends `ping` to
10.0.2.2:45678 and requires `pong`; the smoke succeeds only when both the
fixture marker (`net: ok`) and the shell status line (`net: status=0`) appear.

The serial session (QemuSession, ANSI filtering, deadline and process cleanup)
is reused from interactive-smoke.py. Only the Python standard library is used.

Usage:
    python3 net-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 90 seconds for the whole session
    ACCEL      default tcg
    SERIAL_LOG optional path; when set, the raw serial stream is written there
"""

import importlib.util
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

DEFAULT_OVMF_CODE = "/usr/share/edk2/x64/OVMF_CODE.4m.fd"
DEFAULT_OVMF_VARS = "/usr/share/edk2/x64/OVMF_VARS.4m.fd"
DEFAULT_QEMU = "qemu-system-x86_64"
DEFAULT_TIMEOUT = 90.0
DEFAULT_ACCEL = "tcg"

SERVER_PORT = 45_678
MAX_DATAGRAM = 2048
NET_OK = b"net: ok"
NET_STATUS_OK = b"net: status=0"


def load_interactive_smoke():
    """Load interactive-smoke.py to reuse its QemuSession and cleanup helpers."""
    path = Path(__file__).resolve().with_name("interactive-smoke.py")
    if not path.is_file():
        raise RuntimeError("interactive-smoke.py not found: {}".format(path))
    spec = importlib.util.spec_from_file_location("kernel_interactive_smoke", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load {}".format(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class UdpEchoServer:
    """Datagram responder: `ping` becomes `pong`, anything else is echoed.

    The socket binds 0.0.0.0:45678 before QEMU starts. A busy port fails with a
    clear message instead of silently letting the guest talk to another process.
    """

    def __init__(self, port):
        self.port = port
        self.error = None
        self.received = []
        self._socket = None
        self._thread = None
        self._stop = threading.Event()

    def start(self, failure_type):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.bind(("0.0.0.0", self.port))
        except OSError as exc:
            sock.close()
            raise failure_type(
                "UDP port {} is already in use; stop the process that owns it "
                "or free the port before running net-smoke: {}".format(
                    self.port, exc
                )
            ) from exc
        sock.settimeout(0.2)
        self._socket = sock
        self._thread = threading.Thread(
            target=self._run, name="udp-net-server", daemon=True
        )
        self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                data, address = self._socket.recvfrom(MAX_DATAGRAM)
            except socket.timeout:
                continue
            except OSError as exc:
                if not self._stop.is_set():
                    self.error = exc
                return
            self.received.append(data)
            reply = b"pong" if data == b"ping" else data
            try:
                self._socket.sendto(reply, address)
            except OSError as exc:
                if not self._stop.is_set():
                    self.error = exc
                return

    def stop(self):
        self._stop.set()
        if self._socket is not None:
            try:
                self._socket.close()
            except OSError:
                pass
            self._socket = None
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None


def require_file(path, what, failure_type):
    if not path.is_file():
        raise failure_type("{} not found: {}".format(what, path))


def run_smoke(
    esp,
    ovmf_code,
    ovmf_vars,
    qemu,
    accel,
    timeout,
    serial_log,
    interactive,
):
    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent

    if not esp.is_dir():
        raise interactive.Failure(
            "ESP directory not found: {} (run 'cargo xtask image' from {})".format(
                esp, workspace
            )
        )
    boot_efi = esp / "EFI" / "BOOT" / "BOOTX64.EFI"
    if not boot_efi.is_file():
        raise interactive.Failure(
            "ESP has no EFI/BOOT/BOOTX64.EFI: {} "
            "(run 'cargo xtask image' from {})".format(esp, workspace)
        )

    require_file(ovmf_code, "OVMF_CODE", interactive.Failure)
    require_file(ovmf_vars, "OVMF_VARS", interactive.Failure)

    qemu_path = shutil.which(qemu)
    if qemu_path is None:
        raise interactive.Failure(
            "QEMU not found: {} (install qemu or set QEMU)".format(qemu)
        )

    server = UdpEchoServer(SERVER_PORT)
    vars_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        server.start(interactive.Failure)

        try:
            fd, vars_tmp = tempfile.mkstemp(
                prefix="kernel-net-vars-", suffix=".fd"
            )
            os.close(fd)
            shutil.copyfile(ovmf_vars, vars_tmp)
        except OSError as exc:
            raise interactive.Failure(
                "could not prepare OVMF variables: {}".format(exc)
            ) from exc

        if serial_log is not None:
            try:
                serial_file = open(serial_log, "wb")
            except OSError as exc:
                raise interactive.Failure(
                    "could not open SERIAL_LOG {}: {}".format(serial_log, exc)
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
            "-netdev",
            "user,id=net0",
            # The in-kernel driver only implements the legacy virtio-net
            # transport, so force legacy-only instead of relying on the
            # machine-type default for the transitional PCI device.
            "-device",
            "virtio-net-pci,netdev=net0,disable-legacy=off,disable-modern=on",
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]

        print(
            "net-smoke: booting {} with {} (timeout {:g}s)".format(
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
            raise interactive.Failure(
                "could not start QEMU ({}): {}".format(qemu_path, exc)
            ) from exc

        session = interactive.QemuSession(proc, deadline, serial_file)
        serial_file = None
        position = session.wait_for(
            interactive.PROMPT, 0, "shell prompt ('kernel> ')"
        )

        print("net-smoke: net", flush=True)
        session.send("net", "command 'net'")
        marker_end = session.wait_for(NET_OK, position, "net fixture marker")
        status_end = session.wait_for(
            NET_STATUS_OK, marker_end, "net builtin status line"
        )
        session.wait_for(
            interactive.PROMPT,
            status_end,
            "shell prompt after 'net'",
        )

        if not server.received:
            raise interactive.Failure(
                "the UDP server received no datagram from the guest"
            )
        if server.error is not None:
            raise interactive.Failure(
                "UDP server failed: {}".format(server.error)
            )
    finally:
        if session is not None:
            session.close()
        interactive.stop_qemu(proc)
        server.stop()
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
        print("usage: python3 net-smoke.py [ESP_DIR]", file=sys.stderr)
        return 1

    try:
        interactive = load_interactive_smoke()
    except (RuntimeError, OSError) as exc:
        print("net-smoke: FAILED: {}".format(exc), file=sys.stderr)
        return 1

    for signum in (signal.SIGTERM, signal.SIGHUP):
        try:
            signal.signal(signum, interactive.interrupt_on_signal)
        except (OSError, ValueError):
            pass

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
            "net-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print("net-smoke: TIMEOUT must be greater than zero", file=sys.stderr)
        return 1

    try:
        run_smoke(
            esp,
            ovmf_code,
            ovmf_vars,
            qemu,
            accel,
            timeout,
            serial_log,
            interactive,
        )
    except interactive.Failure as exc:
        print("net-smoke: FAILED: {}".format(exc.message), file=sys.stderr)
        if exc.output:
            print("net-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("net-smoke: interrupted", file=sys.stderr)
        return 1

    print("net-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
