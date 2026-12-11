#!/usr/bin/env python3
"""TCP server smoke for the kernel over QEMU user-mode networking.

Boots the staged ESP with QEMU/OVMF and a legacy virtio-net device attached to
a user-mode network with ``hostfwd=tcp::45682-:45679``. After the prompt, the
shell runs the ``tcp-server`` builtin, which does ``bind``/``listen`` on the
guest ``0.0.0.0:45679`` and blocks in ``accept``. A host client connects to
``127.0.0.1:45682``, sends ``hello\\n`` and requires the
``tcp-server: hello\\n`` response; the smoke only passes when
``tcp-server: ok`` and ``tcp-server: status=0`` appear.

The serial session (QemuSession, ANSI filtering, deadline and process cleanup)
is reused from interactive-smoke.py. Only the standard library is used.

Usage:
    python3 tcp-server-smoke.py [ESP_DIR]

ESP_DIR defaults to ``<workspace>/esp`` (three directories above this script:
qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  defaults to /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  defaults to /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       defaults to qemu-system-x86_64
    TIMEOUT    defaults to 90 seconds for the whole session
    ACCEL      defaults to tcg
    SERIAL_LOG optional path; saves the raw serial stream when set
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

GUEST_PORT = 45_679
HOST_PORT = 45_682
MAX_PAYLOAD = 4096
REQUEST = b"hello\n"
RESPONSE = b"tcp-server: hello\n"
TCP_SERVER_OK = b"tcp-server: ok"
TCP_SERVER_STATUS_OK = b"tcp-server: status=0"


def load_interactive_smoke():
    """Load interactive-smoke.py to reuse QemuSession and cleanup."""
    path = Path(__file__).resolve().with_name("interactive-smoke.py")
    if not path.is_file():
        raise RuntimeError("interactive-smoke.py not found: {}".format(path))
    spec = importlib.util.spec_from_file_location("kernel_interactive_smoke", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load {}".format(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TcpServerClient:
    """Host client that retries until the guest listener answers.

    QEMU accepts the host connection as soon as it starts, even before the
    guest has called ``listen``; each attempt therefore requires the complete
    response and the loop repeats until the session deadline.
    """

    def __init__(self, port, deadline):
        self.port = port
        self.deadline = deadline
        self.ok = False
        self.received = b""
        self.last_error = None
        self._thread = None
        self._stop = threading.Event()

    def start(self):
        self._thread = threading.Thread(
            target=self._run, name="tcp-server-client", daemon=True
        )
        self._thread.start()

    def _run(self):
        while not self._stop.is_set() and time.monotonic() < self.deadline:
            try:
                with socket.create_connection(
                    ("127.0.0.1", self.port), timeout=1.0
                ) as connection:
                    connection.settimeout(2.0)
                    connection.sendall(REQUEST)
                    buffer = b""
                    # Once the request is sent, always read the reply: the
                    # main thread may set `_stop` after the guest printed its
                    # marker, and the response can still be in flight.
                    while True:
                        data = connection.recv(MAX_PAYLOAD)
                        if not data:
                            break
                        buffer += data
                        if RESPONSE in buffer:
                            self.received = buffer
                            self.ok = True
                            return
                    self.last_error = "connection closed before {}".format(
                        RESPONSE.decode("ascii").strip()
                    )
            except OSError as exc:
                self.last_error = exc
            if self._stop.wait(0.25):
                return

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None


def require_file(path, what, failure_type):
    if not path.is_file():
        raise failure_type("{} not found: {}".format(what, path))


def require_free_port(port, failure_type):
    """Fail with a clear message if hostfwd cannot bind the port."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind(("0.0.0.0", port))
    except OSError as exc:
        raise failure_type(
            "TCP port {} is already in use; stop the process that owns it "
            "or free the port before running tcp-server-smoke: {}".format(
                port, exc
            )
        ) from exc
    finally:
        probe.close()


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
    require_free_port(HOST_PORT, interactive.Failure)

    vars_tmp = None
    proc = None
    session = None
    client = None
    serial_file = None
    try:
        try:
            fd, vars_tmp = tempfile.mkstemp(
                prefix="kernel-tcp-server-vars-", suffix=".fd"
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
            "1",
            "-accel",
            accel,
            "-drive",
            "if=pflash,format=raw,readonly=on,file={}".format(ovmf_code),
            "-drive",
            "if=pflash,format=raw,file={}".format(vars_tmp),
            "-drive",
            "format=raw,file=fat:rw:{}".format(esp),
            "-netdev",
            "user,id=net0,hostfwd=tcp::{}:-:{}".format(HOST_PORT, GUEST_PORT),
            # The kernel driver only implements the legacy virtio-net
            # transport; force legacy instead of relying on the default.
            "-device",
            "virtio-net-pci,netdev=net0,disable-legacy=off,disable-modern=on",
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]

        print(
            "tcp-server-smoke: booting {} with {} (timeout {:g}s)".format(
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

        print("tcp-server-smoke: tcp-server", flush=True)
        session.send("tcp-server", "command 'tcp-server'")
        client = TcpServerClient(HOST_PORT, deadline)
        client.start()
        marker_end = session.wait_for(
            TCP_SERVER_OK, position, "tcp-server fixture marker"
        )
        status_end = session.wait_for(
            TCP_SERVER_STATUS_OK, marker_end, "tcp-server builtin status line"
        )
        session.wait_for(
            interactive.PROMPT,
            status_end,
            "shell prompt after 'tcp-server'",
        )
        client.stop()
        if not client.ok:
            raise interactive.Failure(
                "the host client did not receive {} (last error: {})".format(
                    RESPONSE.decode("ascii").strip(), client.last_error
                )
            )
    finally:
        if client is not None:
            client.stop()
        if session is not None:
            session.close()
        interactive.stop_qemu(proc)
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
        print("usage: python3 tcp-server-smoke.py [ESP_DIR]", file=sys.stderr)
        return 1

    try:
        interactive = load_interactive_smoke()
    except (RuntimeError, OSError) as exc:
        print("tcp-server-smoke: FAILED: {}".format(exc), file=sys.stderr)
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
            "tcp-server-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "tcp-server-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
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
        print(
            "tcp-server-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("tcp-server-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("tcp-server-smoke: interrupted", file=sys.stderr)
        return 1

    print("tcp-server-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
