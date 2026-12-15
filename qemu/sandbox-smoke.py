#!/usr/bin/env python3
"""Sandbox feature acceptance smoke test over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF, waits for the userland shell prompt and
runs the `sandbox` builtin. The builtin forks `/bin/sandbox`, which exercises
mount namespace isolation (unshare, tmpfs mount, open_tree/move_mount/
mount_setattr), VFS permission enforcement (non-root DAC, sticky directory,
CAP_SYS_ADMIN mount denial), seccomp BPF filters (ERRNO and KILL_PROCESS,
fork/exec inheritance), file capabilities (exec gain, no_new_privs suppression
and CAP_SETFCAP denial), AF_UNIX pathname socket nodes, tmpfs mount options and
futex timeouts. The fixture prints one `sandbox: <name> ok` marker per check,
then `sandbox: ok` and exits 0; the shell parent reaps it and prints
`sandbox: status=0`.

The QEMU/ANSI driver is reused from `interactive-smoke.py` via importlib; only
the Python standard library is used (no pexpect).

Usage:
    python3 sandbox-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 60 seconds for the whole session (boot + command)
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

KERNEL_PROMPT = b"kernel> "

# Every check marker printed by the fixture (including the helper reprocessed
# through execve and the final summary) plus the reaped status line.
SANDBOX_MARKERS = (
    (b"sandbox: ns-unshare ok\n", "namespace isolation marker"),
    (b"sandbox: mount-api ok\n", "open_tree/move_mount/mount_setattr marker"),
    (b"sandbox: vfs-perm ok\n", "VFS permission enforcement marker"),
    (b"sandbox: seccomp-errno ok\n", "seccomp ERRNO filter marker"),
    (b"sandbox: seccomp-exec ok\n", "seccomp filter across fork/exec marker"),
    (b"sandbox: seccomp-mkdir ok\n", "seccomp mkdir EACCES marker"),
    (b"sandbox: seccomp-kill ok\n", "seccomp KILL_PROCESS SIGSYS marker"),
    (b"sandbox: filecap-setfcap ok\n", "CAP_SETFCAP denial marker"),
    (b"sandbox: filecap-exec ok\n", "file capability exec gain marker"),
    (b"sandbox: filecap ok\n", "file capability check marker"),
    (b"sandbox: filecap-nnp-exec ok\n", "no_new_privs exec helper marker"),
    (b"sandbox: filecap-nnp ok\n", "no_new_privs file capability marker"),
    (b"sandbox: unix-socket ok\n", "AF_UNIX socket node marker"),
    (b"sandbox: tmpfs-options ok\n", "tmpfs options marker"),
    (b"sandbox: futex ok\n", "futex timeout marker"),
    (b"sandbox: ok\n", "final success marker ('sandbox: ok')"),
    (b"sandbox: status=0\n", "reaped status ('sandbox: status=0')"),
)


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


def failure_line(text, position, end):
    """Return the fixture failure line inside [position, end), if any."""
    if text.find(b" fail errno=", position) < 0:
        return None
    window = bytes(text._text[position:end]).decode("utf-8", "replace")
    for line in window.splitlines():
        if " fail errno=" in line:
            return line.rstrip()
    return None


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
            (
                "ESP has no EFI/BOOT/BOOTX64.EFI: {} "
                "(run 'cargo xtask image')"
            ).format(boot_efi)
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
            fd, vars_tmp = tempfile.mkstemp(
                prefix="kernel-sandbox-vars-", suffix=".fd"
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
            "1",
            "-accel",
            accel,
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
            "sandbox-smoke: booting {} with {} (timeout {:g}s)".format(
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

        print("sandbox-smoke: sandbox", flush=True)
        session.send("sandbox", "command 'sandbox'")
        end = session.wait_for(
            KERNEL_PROMPT, position, "kernel prompt after sandbox"
        )

        fail = failure_line(session.text, position, end)
        if fail is not None:
            raise driver.Failure(
                "fixture reported failure: {}".format(fail),
                session.diagnostics(),
            )

        missing = []
        for marker, description in SANDBOX_MARKERS:
            index = session.text.find(marker, position)
            if index < 0 or index + len(marker) > end:
                missing.append((marker, description))
        if missing:
            details = ", ".join(
                "{} ({!r})".format(description, marker)
                for marker, description in missing
            )
            raise driver.Failure(
                "missing sandbox markers: " + details,
                session.diagnostics(),
            )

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
        print("usage: python3 sandbox-smoke.py [ESP_DIR]", file=sys.stderr)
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
            "sandbox-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "sandbox-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "sandbox-smoke: FAILED: could not load interactive-smoke.py: "
            "{}".format(exc),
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
        print(
            "sandbox-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("sandbox-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("sandbox-smoke: interrupted", file=sys.stderr)
        return 1

    print("sandbox-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
