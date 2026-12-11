#!/usr/bin/env python3
"""Boot-time DHCP lease/fallback smoke for the kernel over QEMU user networking.

Boots the staged ESP with QEMU/OVMF and a legacy virtio-net device attached to
the built-in user-mode network (which runs QEMU's DHCP server), waits for the
shell prompt and checks the early kernel log:

* lease mode (default): require ``kernel: dhcp lease ip=<DHCP_EXPECT_IP>
  gw=<non-empty> dns=<non-empty>`` and then run ``cat /etc/resolv.conf`` and
  require a ``nameserver`` line when the file exists.
* fallback mode (``DHCP_FALLBACK=1``): require ``kernel: dhcp fallback static``
  instead of the lease line. The netdev is switched to ``ipv4=off`` so the
  built-in DHCP server cannot answer and the bounded probe must fall back.

The raw serial stream is captured to a temporary file (or ``SERIAL_LOG``) so the
lease line can be parsed without exposing private ANSI-filter state. Only the
Python standard library is used.

Usage:
    python3 dhcp-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE        default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS        default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU             default qemu-system-x86_64
    TIMEOUT          default 90 seconds for the whole session
    ACCEL            default tcg
    SERIAL_LOG       optional path; when set, the raw serial stream is kept there
    DHCP_EXPECT_IP   default 10.0.2.15 (QEMU user-mode lease)
    DHCP_FALLBACK    default 0; 1 expects the static fallback line instead
"""

import importlib.util
import ipaddress
import os
import re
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
DEFAULT_EXPECT_IP = "10.0.2.15"

LEASE_PATTERN = re.compile(
    rb"kernel: dhcp lease ip=([0-9.]+) gw=([0-9.]+) dns=(\S+)"
)
FALLBACK_LINE = b"kernel: dhcp fallback static"
RESOLV_COMMAND = "cat /etc/resolv.conf"
MISSING_FILE_MARKERS = (
    b"No such file",
    b"not found",
    b"ENOENT",
)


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


def require_file(path, what, failure_type):
    if not path.is_file():
        raise failure_type("{} not found: {}".format(what, path))


def found_between(session, pattern, start, end):
    """True when *pattern* appears in the serial text inside [start, end)."""
    index = session.text.find(pattern, start)
    return index >= 0 and index < end


def read_serial(path, failure_type):
    try:
        return Path(path).read_bytes()
    except OSError as exc:
        raise failure_type(
            "could not read the serial capture {}: {}".format(path, exc)
        ) from exc


def check_lease(raw, expect_ip, failure_type):
    """Return the lease DNS as bytes, or raise Failure for a bad/missing line."""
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
    return ip, gateway, dns


def check_resolv_conf(session, position, dns, interactive):
    """Run cat /etc/resolv.conf and require a nameserver line when it exists."""
    print(
        "dhcp-smoke: {}".format(RESOLV_COMMAND),
        flush=True,
    )
    session.send(RESOLV_COMMAND, "command {!r}".format(RESOLV_COMMAND))
    end = session.wait_for(
        interactive.PROMPT,
        position,
        "shell prompt after {!r}".format(RESOLV_COMMAND),
    )

    marker = b"nameserver"
    if dns is not None:
        marker = b"nameserver " + dns
    if found_between(session, marker, position, end):
        print("dhcp-smoke: resolv.conf nameserver OK", flush=True)
        return end

    if any(found_between(session, needle, position, end) for needle in MISSING_FILE_MARKERS):
        print(
            "dhcp-smoke: /etc/resolv.conf not present; nameserver check skipped",
            flush=True,
        )
        return end

    raise interactive.Failure(
        "cat /etc/resolv.conf did not print {!r}".format(marker),
        session.diagnostics(),
    )


def run_smoke(
    esp,
    ovmf_code,
    ovmf_vars,
    qemu,
    accel,
    timeout,
    serial_log,
    expect_ip,
    fallback,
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

    vars_tmp = None
    serial_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        try:
            fd, vars_tmp = tempfile.mkstemp(
                prefix="kernel-dhcp-vars-", suffix=".fd"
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
                prefix="kernel-dhcp-serial-", suffix=".log"
            )
            os.close(fd)
            serial_path = Path(serial_tmp)

        try:
            serial_file = open(serial_path, "wb")
        except OSError as exc:
            raise interactive.Failure(
                "could not open serial capture {}: {}".format(serial_path, exc)
            ) from exc

        network = "user,id=net0"
        if fallback:
            # QEMU has no direct "disable DHCP" option; disabling the slirp
            # IPv4 stack makes the DHCP probe time out without a lease.
            network += ",ipv4=off"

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
            network,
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
            "dhcp-smoke: booting {} with {} (timeout {:g}s, mode={})".format(
                esp, accel, timeout, "fallback" if fallback else "lease"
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
        if fallback:
            if FALLBACK_LINE not in raw:
                raise interactive.Failure(
                    "missing 'kernel: dhcp fallback static' line",
                    session.diagnostics(),
                )
            print("dhcp-smoke: fallback log line OK", flush=True)
            dns = None
        else:
            ip, gateway, dns = check_lease(raw, expect_ip, interactive.Failure)
            print(
                "dhcp-smoke: lease line OK (ip={} gw={} dns={})".format(
                    ip.decode("ascii"), gateway.decode("ascii"), dns.decode("ascii")
                ),
                flush=True,
            )

        check_resolv_conf(session, position, dns, interactive)
    finally:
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
        if serial_tmp is not None:
            try:
                os.unlink(serial_tmp)
            except OSError:
                pass


def main(argv):
    if len(argv) > 2:
        print("usage: python3 dhcp-smoke.py [ESP_DIR]", file=sys.stderr)
        return 1

    try:
        interactive = load_interactive_smoke()
    except (RuntimeError, OSError) as exc:
        print("dhcp-smoke: FAILED: {}".format(exc), file=sys.stderr)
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
    fallback_env = os.environ.get("DHCP_FALLBACK", "0").strip().lower()
    if fallback_env in ("0", "false", "no"):
        fallback = False
    elif fallback_env in ("1", "true", "yes"):
        fallback = True
    else:
        print(
            "dhcp-smoke: invalid DHCP_FALLBACK: {}".format(
                os.environ.get("DHCP_FALLBACK")
            ),
            file=sys.stderr,
        )
        return 1

    serial_log = None
    serial_log_env = os.environ.get("SERIAL_LOG")
    if serial_log_env:
        serial_log = Path(serial_log_env).expanduser()

    try:
        timeout = float(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
    except ValueError:
        print(
            "dhcp-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print("dhcp-smoke: TIMEOUT must be greater than zero", file=sys.stderr)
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
            fallback,
            interactive,
        )
    except interactive.Failure as exc:
        print("dhcp-smoke: FAILED: {}".format(exc.message), file=sys.stderr)
        if exc.output:
            print("dhcp-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("dhcp-smoke: interrupted", file=sys.stderr)
        return 1

    print("dhcp-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
