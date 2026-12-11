#!/usr/bin/env python3
"""Signal and Ctrl-C acceptance smoke test over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF, waits for the userland shell prompt and
runs the `sig` builtin. It then enters interactive BusyBox ash with `bb sh`,
starts `cat` reading from the console and injects the raw VINTR byte (0x03,
Ctrl-C) so the kernel terminal layer delivers `SIGINT` to the foreground
process group. The shell must regain its prompt, execute `echo after`, exit
with `bb: status=0`, and the final shell exit must report
`kernel: userland exit status=0`.

The QEMU/ANSI driver is reused from `interactive-smoke.py` via importlib; only
the Python standard library is used (no pexpect).

Usage:
    python3 signal-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 60 seconds for the whole session (boot + commands)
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
# BusyBox ash advertises the cwd in the prompt ("/ # ", "/proc # ") and may
# fall back to a bare "# ". Waiting on the common "# " suffix accepts all of
# them; the prompt is the synchronization point after every command.
ASH_PROMPT = b"# "

# `sig` runs /bin/sig (rt_sigaction + rt_sigreturn for SIGUSR1, SIG_IGN for
# SIGTERM) and its parent reaps the child with wait4. Markers may arrive in
# any order; all of them are required before the next kernel prompt.
SIG_MARKERS = (
    (b"sig handler ok", "SIGUSR1 handler marker ('sig handler ok')"),
    (b"sig ignore ok", "SIGTERM ignored marker ('sig ignore ok')"),
    (b"sig: status=0", "reaped status ('sig: status=0')"),
)

ASH_EXIT_STATUS = b"bb: status=0"
# The echo of `echo after` also contains "after", so require the output line
# with its surrounding newlines to prove the command actually ran.
AFTER_MARKER = b"\nafter\n"
EXIT_STATUS = b"kernel: userland exit status=0"

# Raw control byte for Ctrl-C (VINTR). Written directly to QEMU's stdin
# because QemuSession.send() appends CR and paces printable command bytes.
CTRL_C = 0x03
# Give ash time to fork/exec `cat` and have it block in read(0) before the
# interrupt byte arrives; otherwise the byte can be processed too early.
CTRL_C_DELAY = 0.8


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


def send_ctrl_c(driver, session):
    """Write the raw VINTR byte (0x03) to QEMU's stdin.

    `QemuSession.send()` encodes a command and appends a carriage return, so it
    cannot be used for a control character. Writing the byte directly keeps it
    as a single 0x03, which the kernel console maps to SIGINT for the
    foreground process group.
    """
    fd = session.proc.stdin.fileno()
    try:
        written = os.write(fd, bytes((CTRL_C,)))
    except (BrokenPipeError, OSError) as exc:
        raise driver.Failure(
            "could not send Ctrl-C (0x03): {}".format(exc),
            session.diagnostics(),
        ) from exc
    if written != 1:
        raise driver.Failure(
            "short write sending Ctrl-C (0x03): wrote {} bytes".format(
                written
            ),
            session.diagnostics(),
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

    vars_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        try:
            fd, vars_tmp = tempfile.mkstemp(
                prefix="kernel-signal-vars-", suffix=".fd"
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
            "signal-smoke: booting {} with {} (timeout {:g}s)".format(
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

        # Basic signal path: handler + rt_sigreturn, SIG_IGN and wait status.
        print("signal-smoke: sig", flush=True)
        session.send("sig", "command 'sig'")
        ends = [
            session.wait_for(marker, position, description)
            for marker, description in SIG_MARKERS
        ]
        position = max(ends)
        position = session.wait_for(
            KERNEL_PROMPT, position, "kernel prompt after sig"
        )

        # Interactive ash owns the console foreground process group.
        print("signal-smoke: bb sh", flush=True)
        session.send("bb sh", "command 'bb sh'")
        position = session.wait_for(
            ASH_PROMPT, position, "ash prompt after 'bb sh'"
        )

        # `cat` blocks in read(0); the raw 0x03 must deliver SIGINT to it and
        # return the prompt to ash.
        print("signal-smoke: cat + Ctrl-C", flush=True)
        session.send("cat", "command 'cat'")
        time.sleep(CTRL_C_DELAY)
        send_ctrl_c(driver, session)
        position = session.wait_for(
            ASH_PROMPT, position, "ash prompt after Ctrl-C"
        )

        # Prove the shell survived the interrupt and still runs commands.
        print("signal-smoke: echo after", flush=True)
        session.send("echo after", "command 'echo after'")
        end = session.wait_for(
            AFTER_MARKER, position, "post Ctrl-C output ('after')"
        )
        position = session.wait_for(
            ASH_PROMPT, end, "ash prompt after 'echo after'"
        )

        print("signal-smoke: exit (ash)", flush=True)
        session.send("exit", "command 'exit'")
        status_end = session.wait_for(
            ASH_EXIT_STATUS,
            position,
            "ash exit status ('bb: status=0')",
        )
        position = session.wait_for(
            KERNEL_PROMPT,
            status_end,
            "kernel prompt after ash exit",
        )

        print("signal-smoke: exit (kernel shell)", flush=True)
        session.send("exit", "command 'exit'")
        session.wait_for(
            EXIT_STATUS,
            position,
            "exit status line ('kernel: userland exit status=0')",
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
        print(
            "usage: python3 signal-smoke.py [ESP_DIR]", file=sys.stderr
        )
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
            "signal-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "signal-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "signal-smoke: FAILED: could not load interactive-smoke.py: "
            "{}".format(exc),
            file=sys.stderr,
        )
        return 1

    # Terminate signals raise KeyboardInterrupt so the cleanup in run_smoke
    # (QEMU, serial log, OVMF variables tmpfile) always runs.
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
            "signal-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("signal-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("signal-smoke: interrupted", file=sys.stderr)
        return 1

    print("signal-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
