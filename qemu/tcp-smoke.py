#!/usr/bin/env python3
"""Smoke TCP cliente del kernel sobre QEMU user-mode networking.

Arranca el ESP preparado con QEMU/OVMF y un virtio-net legacy conectado a una
red user-mode, levanta un servidor TCP de eco en el host en
``0.0.0.0:45679`` y ejecuta el builtin ``tcp``. El fixture del guest conecta a
``10.0.2.2:45679``, escribe ``ping`` y exige el eco ``pong``; el smoke solo
pasa cuando aparecen el marcador del fixture (``tcp: ok``) y la línea de estado
de la shell (``tcp: status=0``).

La sesión serie (QemuSession, filtrado ANSI, deadline y limpieza de procesos)
se reutiliza de interactive-smoke.py. Solo se usa la biblioteca estándar.

Uso:
    python3 tcp-smoke.py [ESP_DIR]

ESP_DIR por defecto es ``<workspace>/esp`` (tres directorios por encima de
este script: qemu -> kernel-tests -> repos -> workspace).

Entorno:
    OVMF_CODE  por defecto /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  por defecto /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       por defecto qemu-system-x86_64
    TIMEOUT    por defecto 90 segundos para la sesión completa
    ACCEL      por defecto tcg
    SERIAL_LOG ruta opcional; si se define, guarda el flujo serie crudo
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

SERVER_PORT = 45_679
MAX_PAYLOAD = 4096
TCP_OK = b"tcp: ok"
TCP_STATUS_OK = b"tcp: status=0"


def load_interactive_smoke():
    """Carga interactive-smoke.py para reutilizar QemuSession y limpieza."""
    path = Path(__file__).resolve().with_name("interactive-smoke.py")
    if not path.is_file():
        raise RuntimeError("interactive-smoke.py not found: {}".format(path))
    spec = importlib.util.spec_from_file_location("kernel_interactive_smoke", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load {}".format(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TcpEchoServer:
    """Servidor TCP de eco: ``ping`` se responde ``pong``; el resto se repite.

    El socket se enlaza a 0.0.0.0:45679 antes de arrancar QEMU. Un puerto
    ocupado falla con un mensaje claro en vez de dejar al guest hablando con
    otro proceso. Acepta conexiones nuevas hasta que se pide parar, de modo
    que los reintentos de ``connect`` del fixture también funcionan.
    """

    def __init__(self, port):
        self.port = port
        self.error = None
        self.received = []
        self._socket = None
        self._thread = None
        self._stop = threading.Event()

    def start(self, failure_type):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(("0.0.0.0", self.port))
            listener.listen(8)
        except OSError as exc:
            listener.close()
            raise failure_type(
                "TCP port {} is already in use; stop the process that owns it "
                "or free the port before running tcp-smoke: {}".format(
                    self.port, exc
                )
            ) from exc
        listener.settimeout(0.2)
        self._socket = listener
        self._thread = threading.Thread(
            target=self._run, name="tcp-net-server", daemon=True
        )
        self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                connection, _address = self._socket.accept()
            except socket.timeout:
                continue
            except OSError as exc:
                if not self._stop.is_set():
                    self.error = exc
                return
            with connection:
                connection.settimeout(1.0)
                buffer = b""
                deadline = time.monotonic() + 5.0
                while not self._stop.is_set() and time.monotonic() < deadline:
                    try:
                        data = connection.recv(MAX_PAYLOAD)
                    except socket.timeout:
                        continue
                    except OSError as exc:
                        if not self._stop.is_set():
                            self.error = exc
                        break
                    if not data:
                        break
                    buffer += data
                    if b"ping" in buffer:
                        self.received.append(b"ping")
                        try:
                            connection.sendall(b"pong")
                        except OSError as exc:
                            if not self._stop.is_set():
                                self.error = exc
                        break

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

    server = TcpEchoServer(SERVER_PORT)
    vars_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        server.start(interactive.Failure)

        try:
            fd, vars_tmp = tempfile.mkstemp(
                prefix="kernel-tcp-vars-", suffix=".fd"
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
            # El driver del kernel solo implementa el transporte legacy de
            # virtio-net; se fuerza legacy en vez de depender del default.
            "-device",
            "virtio-net-pci,netdev=net0,disable-legacy=off,disable-modern=on",
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]

        print(
            "tcp-smoke: booting {} with {} (timeout {:g}s)".format(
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

        print("tcp-smoke: tcp", flush=True)
        session.send("tcp", "command 'tcp'")
        marker_end = session.wait_for(TCP_OK, position, "tcp fixture marker")
        status_end = session.wait_for(
            TCP_STATUS_OK, marker_end, "tcp builtin status line"
        )
        session.wait_for(
            interactive.PROMPT,
            status_end,
            "shell prompt after 'tcp'",
        )

        if not server.received:
            raise interactive.Failure(
                "the TCP server received no 'ping' from the guest"
            )
        if server.error is not None:
            raise interactive.Failure(
                "TCP server failed: {}".format(server.error)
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
        print("usage: python3 tcp-smoke.py [ESP_DIR]", file=sys.stderr)
        return 1

    try:
        interactive = load_interactive_smoke()
    except (RuntimeError, OSError) as exc:
        print("tcp-smoke: FAILED: {}".format(exc), file=sys.stderr)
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
            "tcp-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print("tcp-smoke: TIMEOUT must be greater than zero", file=sys.stderr)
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
        print("tcp-smoke: FAILED: {}".format(exc.message), file=sys.stderr)
        if exc.output:
            print("tcp-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("tcp-smoke: interrupted", file=sys.stderr)
        return 1

    print("tcp-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
