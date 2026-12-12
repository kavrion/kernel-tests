#!/usr/bin/env python3
"""e1000e end-to-end smoke over QEMU user-mode networking.

Boots the staged ESP with QEMU/OVMF and an Intel 82574L (`-device e1000e`)
attached to the built-in user-mode network. There is deliberately no
virtio-net device: the kernel must take the e1000e fallback, read the MAC from
RAL0/RAH0, report the link, obtain a DHCP lease and expose the same UDP
sockets as the virtio path.

Checks, in order:

* the early log contains ``kernel: virtio-net none`` (no virtio device),
  ``kernel: e1000e mac=<mac> link=up`` and ``kernel: net device=e1000e``;
* the DHCP probe wrote ``kernel: dhcp lease ip=10.0.2.15 gw=... dns=...``;
* ``cat /etc/resolv.conf`` prints the leased ``nameserver``;
* the ``net`` fixture sends ``ping`` to the host UDP server at
  ``10.0.2.2:45678`` and receives ``pong`` (``net: ok``/``net: status=0``).

The serial session (QemuSession, ANSI filtering, deadline and process cleanup)
is reused from interactive-smoke.py. Only the Python standard library is used.

Usage:
    python3 e1000e-smoke.py [ESP_DIR]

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
import ipaddress
import os
import re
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
DEFAULT_EXPECT_IP = "10.0.2.15"

SERVER_PORT = 45_678
MAX_DATAGRAM = 2048
NET_OK = b"net: ok"
NET_STATUS_OK = b"net: status=0"

MSIX_MARKER = b"kernel: e1000e msix=1"
IRQ_PATTERN = re.compile(rb"kernel: e1000e irq=([0-9]+)")
E1000E_PATTERN = re.compile(
    rb"kernel: e1000e mac=([0-9a-f]{2}(?::[0-9a-f]{2}){5}) link=(up|down)"
)
LEASE_PATTERN = re.compile(
    rb"kernel: dhcp lease ip=([0-9.]+) gw=([0-9.]+) dns=(\S+)"
)
VIRTIO_NONE = b"kernel: virtio-net none"
VIRTIO_MAC = b"kernel: virtio-net mac="
E1000E_NONE = b"kernel: e1000e none"
E1000E_ERROR = b"kernel: e1000e error"
NET_DEVICE = b"kernel: net device=e1000e"
RESOLV_COMMAND = "cat /etc/resolv.conf"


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
    """Datagram responder: `ping` becomes `pong`, anything else is echoed."""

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
                "or free the port before running e1000e-smoke: {}".format(
                    self.port, exc
                )
            ) from exc
        sock.settimeout(0.2)
        self._socket = sock
        self._thread = threading.Thread(
            target=self._run, name="udp-e1000e-server", daemon=True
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


def read_serial(path, failure_type):
    try:
        return Path(path).read_bytes()
    except OSError as exc:
        raise failure_type(
            "could not read the serial capture {}: {}".format(path, exc)
        ) from exc


def check_device(raw, failure_type):
    """Require the e1000e-only boot contract and return the advertised MAC."""
    if VIRTIO_MAC in raw:
        raise failure_type(
            "virtio-net was detected; e1000e-smoke must boot without it"
        )
    if VIRTIO_NONE not in raw:
        raise failure_type("missing 'kernel: virtio-net none' line")
    if E1000E_NONE in raw:
        raise failure_type("the kernel reported 'kernel: e1000e none'")
    if E1000E_ERROR in raw:
        raise failure_type("the kernel reported 'kernel: e1000e error'")
    if NET_DEVICE not in raw:
        raise failure_type("missing 'kernel: net device=e1000e' line")
    if MSIX_MARKER not in raw:
        raise failure_type("MSI-X was not enabled on the e1000e device")
    irq_matches = IRQ_PATTERN.findall(raw)
    if not irq_matches:
        raise failure_type("missing 'kernel: e1000e irq=N' line")
    if int(irq_matches[-1]) == 0:
        raise failure_type("the e1000e device did not deliver any MSI-X interrupt")

    matches = E1000E_PATTERN.findall(raw)
    if not matches:
        raise failure_type(
            "missing 'kernel: e1000e mac=<mac> link=up' line"
        )
    mac, link = matches[-1]
    if mac in (b"00:00:00:00:00:00", b"ff:ff:ff:ff:ff:ff"):
        raise failure_type(
            "e1000e advertised an unusable MAC: {}".format(
                mac.decode("ascii", "replace")
            )
        )
    if link != b"up":
        raise failure_type(
            "e1000e link is {} (expected up)".format(
                link.decode("ascii", "replace")
            )
        )
    return mac


def check_lease(raw, expect_ip, failure_type):
    """Return the DHCP DNS bytes or raise Failure for a bad/missing lease."""
    matches = LEASE_PATTERN.findall(raw)
    if not matches:
        raise failure_type(
            "missing 'kernel: dhcp lease ip={} ...' line".format(expect_ip)
        )
    ip, gateway, dns = matches[-1]
    if ip != expect_ip.encode("ascii"):
        raise failure_type(
            "DHCP lease ip={} does not match expected ip={}".format(
                ip.decode("ascii", "replace"), expect_ip
            )
        )
    if not gateway:
        raise failure_type("DHCP lease line has an empty gateway")
    if not dns or dns == b"none":
        raise failure_type("DHCP lease line has no DNS server")
    try:
        ipaddress.IPv4Address(dns.decode("ascii"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise failure_type(
            "DHCP lease DNS is not an IPv4 address: {!r}".format(dns)
        ) from exc
    return dns


def check_resolv_conf(session, position, dns, interactive):
    """Run cat /etc/resolv.conf and require the leased nameserver."""
    print("e1000e-smoke: {}".format(RESOLV_COMMAND), flush=True)
    session.send(RESOLV_COMMAND, "command {!r}".format(RESOLV_COMMAND))
    end = session.wait_for(
        interactive.PROMPT,
        position,
        "shell prompt after {!r}".format(RESOLV_COMMAND),
    )
    marker = b"nameserver " + dns
    index = session.text.find(marker, position)
    if index < 0 or index >= end:
        raise interactive.Failure(
            "cat /etc/resolv.conf did not print {!r}".format(marker),
            session.diagnostics(),
        )
    print("e1000e-smoke: resolv.conf nameserver OK", flush=True)
    return end


def run_smoke(
    esp,
    ovmf_code,
    ovmf_vars,
    qemu,
    accel,
    timeout,
    serial_log,
    expect_ip,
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
    serial_tmp = None
    proc = None
    session = None
    serial_file = None
    serial_path = None
    try:
        server.start(interactive.Failure)

        try:
            fd, vars_tmp = tempfile.mkstemp(
                prefix="kernel-e1000e-vars-", suffix=".fd"
            )
            os.close(fd)
            shutil.copyfile(ovmf_vars, vars_tmp)
        except OSError as exc:
            raise interactive.Failure(
                "could not prepare OVMF variables: {}".format(exc)
            ) from exc

        if serial_log is not None:
            serial_path = serial_log
        else:
            fd, serial_tmp = tempfile.mkstemp(
                prefix="kernel-e1000e-serial-", suffix=".log"
            )
            os.close(fd)
            serial_path = Path(serial_tmp)

        try:
            serial_file = open(serial_path, "wb")
        except OSError as exc:
            raise interactive.Failure(
                "could not open serial capture {}: {}".format(serial_path, exc)
            ) from exc

        command = [
            qemu_path,
            "-machine",
            "q35",
            "-m",
            "2G",
            "-smp",
            os.environ.get("CPUS", "1"),
            "-accel",
            accel,
            "-drive",
            "if=pflash,format=raw,readonly=on,file={}".format(ovmf_code),
            "-drive",
            "if=pflash,format=raw,file={}".format(vars_tmp),
            "-drive",
            "format=raw,file=fat:rw:{}".format(esp),
            "-netdev",
            "user,id=n0",
            # Only the 82574L is present: the kernel must take the e1000e
            # fallback and never log a virtio-net MAC.
            "-device",
            "e1000e,netdev=n0",
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]

        print(
            "e1000e-smoke: booting {} with {} (timeout {:g}s)".format(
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

        raw = read_serial(serial_path, interactive.Failure)
        mac = check_device(raw, interactive.Failure)
        dns = check_lease(raw, expect_ip, interactive.Failure)
        print(
            "e1000e-smoke: device mac={} link=up lease dns={}".format(
                mac.decode("ascii", "replace"), dns.decode("ascii", "replace")
            ),
            flush=True,
        )

        position = check_resolv_conf(session, position, dns, interactive)

        print("e1000e-smoke: net", flush=True)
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

        if b"ping" not in server.received:
            raise interactive.Failure(
                "the UDP server did not receive the guest 'ping' datagram",
                session.diagnostics(),
            )
        if server.error is not None:
            raise interactive.Failure(
                "UDP server failed: {}".format(server.error),
                session.diagnostics(),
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
        if serial_tmp is not None:
            try:
                os.unlink(serial_tmp)
            except OSError:
                pass


def main(argv):
    if len(argv) > 2:
        print("usage: python3 e1000e-smoke.py [ESP_DIR]", file=sys.stderr)
        return 1

    try:
        interactive = load_interactive_smoke()
    except (RuntimeError, OSError) as exc:
        print("e1000e-smoke: FAILED: {}".format(exc), file=sys.stderr)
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
    expect_ip = os.environ.get("DHCP_EXPECT_IP", DEFAULT_EXPECT_IP)

    serial_log = None
    serial_log_env = os.environ.get("SERIAL_LOG")
    if serial_log_env:
        serial_log = Path(serial_log_env).expanduser()

    try:
        timeout = float(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
    except ValueError:
        print(
            "e1000e-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print("e1000e-smoke: TIMEOUT must be greater than zero", file=sys.stderr)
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
            expect_ip,
            interactive,
        )
    except interactive.Failure as exc:
        print("e1000e-smoke: FAILED: {}".format(exc.message), file=sys.stderr)
        if exc.output:
            print("e1000e-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("e1000e-smoke: interrupted", file=sys.stderr)
        return 1

    print("e1000e-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
