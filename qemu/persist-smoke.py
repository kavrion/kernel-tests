#!/usr/bin/env python3
"""Persistent writable overlay smoke test over the QEMU serial console.

Boots the staged ESP twice against the same temporary host directory exported
through a legacy virtio-9p device as mount tag ``host0``. The kernel mounts the
share at ``/host`` and stacks a persistent overlay on ``/persist`` backed by
``/host/root/{lower,upper,work}``. The first boot writes ``persist-ok`` to
``/persist/file.txt``; once QEMU exits the host checks that the data landed in
``root/upper/file.txt``. The second boot reuses the same share and reads the
file back through ``/persist``, proving the change survives a reboot.

Only the Python standard library is used (no pexpect). ``QemuSession`` and the
ANSI filter are reused from ``interactive-smoke.py`` via importlib.

Usage:
    python3 persist-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

The test is skipped with exit code 0 when the optional fixture
``userland/build/busybox`` is missing, because the first boot uses ``bb sh``
for the redirection; CI without the untracked binary must not fail.

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 60 seconds per boot (the smoke boots twice)
    ACCEL      default tcg
    SERIAL_LOG optional path; both raw serial streams are appended there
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
# BusyBox ash may include the cwd in the prompt; the common suffix is enough.
ASH_PROMPT = b"# "
ASH_STATUS = b"bb: status=0"
EXIT_STATUS = b"kernel: userland exit status=0"
PERSIST_OVERLAY = b"kernel: persist overlay ok"
PERSIST_LINE = b"\npersist-ok\n"
PERSIST_FILE = b"file.txt"
PERSIST_PAYLOAD = b"persist-ok\n"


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


def qemu_command(qemu_path, ovmf_code, vars_tmp, esp, share, accel):
    """Build the legacy virtio-9p QEMU command line used by both boots."""
    return [
        qemu_path,
        "-machine",
        "q35,accel={}".format(accel),
        "-m",
        "2048",
        "-smp",
        "2",
        "-drive",
        "if=pflash,format=raw,readonly=on,file={}".format(ovmf_code),
        "-drive",
        "if=pflash,format=raw,file={}".format(vars_tmp),
        "-drive",
        "format=raw,file=fat:rw:{}".format(esp),
        "-fsdev",
        "local,id=fsdev0,path={},security_model=none".format(share),
        "-device",
        "virtio-9p-pci,fsdev=fsdev0,mount_tag=host0,"
        "disable-legacy=off,disable-modern=on",
        "-serial",
        "stdio",
        "-display",
        "none",
        "-no-reboot",
    ]


def open_serial_log(driver, path, append):
    """Open the optional raw serial log, appending on the second boot."""
    if path is None:
        return None
    try:
        return open(path, "ab" if append else "wb")
    except OSError as exc:
        raise driver.Failure(
            "could not open SERIAL_LOG {}: {}".format(path, exc)
        ) from exc


def stop_boot(driver, proc, session, vars_tmp):
    """Close the session, stop QEMU and remove the OVMF variables copy."""
    if session is not None:
        session.close()
    driver.stop_qemu(proc)
    if vars_tmp is not None:
        try:
            os.unlink(vars_tmp)
        except OSError:
            pass


def start_boot(
    driver,
    qemu_path,
    ovmf_code,
    ovmf_vars,
    esp,
    share,
    accel,
    timeout,
    serial_log,
    append,
):
    """Copy the OVMF variables, start QEMU and wait for the kernel prompt.

    Returns ``(proc, session, vars_tmp, position)``. On any failure the QEMU
    process, the session and the temporary variables file are cleaned up
    before the exception propagates.
    """
    vars_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        try:
            fd, vars_tmp = tempfile.mkstemp(
                prefix="kernel-persist-vars-", suffix=".fd"
            )
            os.close(fd)
            shutil.copyfile(ovmf_vars, vars_tmp)
        except OSError as exc:
            raise driver.Failure(
                "could not prepare OVMF variables: {}".format(exc)
            ) from exc

        serial_file = open_serial_log(driver, serial_log, append)
        deadline = time.monotonic() + timeout
        try:
            proc = subprocess.Popen(
                qemu_command(
                    qemu_path, ovmf_code, vars_tmp, esp, share, accel
                ),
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
        index = session.text.find(PERSIST_OVERLAY, 0)
        if index < 0 or index >= position:
            raise driver.Failure(
                "boot did not log {!r} before the prompt".format(
                    PERSIST_OVERLAY
                ),
                session.diagnostics(),
            )
        return proc, session, vars_tmp, position
    except Exception:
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
        raise


def check_marker(driver, session, position, end, marker, description):
    """Require ``marker`` between ``position`` and the prompt at ``end``."""
    index = session.text.find(marker, position)
    if index < 0 or index >= end:
        raise driver.Failure(
            "{}: missing {!r}".format(description, marker),
            session.diagnostics(),
        )


def run_first_boot(driver, session, position):
    """Write ``/persist/file.txt`` through ash and verify it is readable."""
    print("persist-smoke: bb sh", flush=True)
    session.send("bb sh", "command 'bb sh'")
    position = session.wait_for(
        ASH_PROMPT, position, "ash prompt after 'bb sh'"
    )

    command = "echo persist-ok > /persist/file.txt"
    print("persist-smoke: {}".format(command), flush=True)
    session.send(command, "command {!r}".format(command))
    position = session.wait_for(
        ASH_PROMPT, position, "ash prompt after {!r}".format(command)
    )

    command = "cat /persist/file.txt"
    print("persist-smoke: {}".format(command), flush=True)
    session.send(command, "command {!r}".format(command))
    end = session.wait_for(
        ASH_PROMPT, position, "ash prompt after {!r}".format(command)
    )
    check_marker(
        driver,
        session,
        position,
        end,
        PERSIST_LINE,
        "cat output after the first write",
    )
    position = end

    command = "ls /persist"
    print("persist-smoke: {}".format(command), flush=True)
    session.send(command, "command {!r}".format(command))
    end = session.wait_for(
        ASH_PROMPT, position, "ash prompt after {!r}".format(command)
    )
    check_marker(
        driver,
        session,
        position,
        end,
        PERSIST_FILE,
        "ls /persist after the first write",
    )
    position = end

    print("persist-smoke: exit (ash)", flush=True)
    session.send("exit", "command 'exit' from ash")
    position = session.wait_for(
        ASH_STATUS, position, "ash exit status ('bb: status=0')"
    )
    position = session.wait_for(
        KERNEL_PROMPT, position, "kernel prompt after ash exit"
    )

    print("persist-smoke: exit", flush=True)
    session.send("exit", "command 'exit' from the kernel shell")
    session.wait_for(EXIT_STATUS, position, "userland exit status line")


def run_second_boot(driver, session, position):
    """Read the file written by the first boot through the new overlay."""
    command = "cat /persist/file.txt"
    print("persist-smoke: {}".format(command), flush=True)
    session.send(command, "command {!r}".format(command))
    end = session.wait_for(
        KERNEL_PROMPT, position, "kernel prompt after {!r}".format(command)
    )
    check_marker(
        driver,
        session,
        position,
        end,
        PERSIST_LINE,
        "cat output after the reboot",
    )
    position = end

    command = "ls /persist"
    print("persist-smoke: {}".format(command), flush=True)
    session.send(command, "command {!r}".format(command))
    end = session.wait_for(
        KERNEL_PROMPT, position, "kernel prompt after {!r}".format(command)
    )
    check_marker(
        driver,
        session,
        position,
        end,
        PERSIST_FILE,
        "ls /persist after the reboot",
    )
    position = end

    print("persist-smoke: exit", flush=True)
    session.send("exit", "command 'exit' from the kernel shell")
    session.wait_for(EXIT_STATUS, position, "userland exit status line")


def verify_upper(driver, root):
    """Check the host side of the 9p export after the first boot."""
    upper_file = root / "upper" / "file.txt"
    if not upper_file.is_file():
        raise driver.Failure(
            "host share has no root/upper/file.txt after the guest write"
        )
    data = upper_file.read_bytes()
    if data != PERSIST_PAYLOAD:
        raise driver.Failure(
            "host root/upper/file.txt is {!r}, expected {!r}".format(
                data, PERSIST_PAYLOAD
            )
        )
    lower_entries = sorted(entry.name for entry in (root / "lower").iterdir())
    if lower_entries:
        raise driver.Failure(
            "host root/lower changed during the write: {}".format(
                ", ".join(lower_entries)
            )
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
    workspace = Path(__file__).resolve().parent.parent.parent.parent
    if not esp.is_dir():
        raise driver.Failure(
            "ESP directory not found: {} "
            "(run 'cargo xtask image' from {})".format(esp, workspace)
        )
    boot_efi = esp / "EFI" / "BOOT" / "BOOTX64.EFI"
    if not boot_efi.is_file():
        raise driver.Failure(
            "ESP has no EFI/BOOT/BOOTX64.EFI: {} "
            "(run 'cargo xtask image')".format(boot_efi)
        )

    ovmf_code = Path(ovmf_code)
    ovmf_vars = Path(ovmf_vars)
    driver.require_file(ovmf_code, "OVMF_CODE")
    driver.require_file(ovmf_vars, "OVMF_VARS")

    qemu_path = shutil.which(qemu)
    if qemu_path is None:
        raise driver.Failure(
            "QEMU not found: {} (install qemu or set QEMU)".format(qemu)
        )

    if serial_log is not None:
        serial_log = Path(serial_log).expanduser()

    share = tempfile.mkdtemp(prefix="kernel-persist-share-")
    root = Path(share) / "root"
    try:
        # Seed the share layout the kernel also creates. The second boot then
        # exercises the "ignore EEXIST" path of the persistent mount.
        for name in ("lower", "upper", "work"):
            (root / name).mkdir(parents=True, exist_ok=True)

        print(
            "persist-smoke: boot 1 {} with {} (timeout {:g}s)".format(
                esp, accel, timeout
            ),
            flush=True,
        )
        proc = None
        session = None
        vars_tmp = None
        try:
            proc, session, vars_tmp, position = start_boot(
                driver,
                qemu_path,
                ovmf_code,
                ovmf_vars,
                esp,
                share,
                accel,
                timeout,
                serial_log,
                False,
            )
            run_first_boot(driver, session, position)
        finally:
            stop_boot(driver, proc, session, vars_tmp)

        verify_upper(driver, root)
        print(
            "persist-smoke: host root/upper/file.txt = {!r}".format(
                PERSIST_PAYLOAD
            ),
            flush=True,
        )

        print(
            "persist-smoke: boot 2 {} with {} (timeout {:g}s)".format(
                esp, accel, timeout
            ),
            flush=True,
        )
        proc = None
        session = None
        vars_tmp = None
        try:
            proc, session, vars_tmp, position = start_boot(
                driver,
                qemu_path,
                ovmf_code,
                ovmf_vars,
                esp,
                share,
                accel,
                timeout,
                serial_log,
                True,
            )
            run_second_boot(driver, session, position)
        finally:
            stop_boot(driver, proc, session, vars_tmp)

        print("persist-smoke: persistence OK", flush=True)
    finally:
        shutil.rmtree(share, ignore_errors=True)


def main(argv):
    if len(argv) > 2:
        print(
            "usage: python3 persist-smoke.py [ESP_DIR]", file=sys.stderr
        )
        return 1

    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    busybox_path = script_dir.parent / "userland" / "build" / "busybox"
    if not busybox_path.is_file():
        print(
            "persist-smoke: skipped (busybox fixture missing)", flush=True
        )
        return 0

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
            "persist-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "persist-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "persist-smoke: FAILED: could not load interactive-smoke.py: "
            "{}".format(exc),
            file=sys.stderr,
        )
        return 1

    # Terminate signals raise KeyboardInterrupt so the cleanup in run_smoke
    # (QEMU, serial log, OVMF variables and share) always runs.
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
            "persist-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("persist-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("persist-smoke: interrupted", file=sys.stderr)
        return 1

    print("persist-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
