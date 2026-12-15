#!/usr/bin/env python3
"""File-backed mmap acceptance smoke test over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF, waits for the userland shell prompt and
runs the `filemap` builtin. The builtin forks `/bin/filemap`, which validates
file-backed `mmap` on tmpfs (`/hello.txt`): read-only mapping, the `EINVAL`
case for an unaligned file offset, a writable `MAP_SHARED` mapping over the
tmpfs `shared_writable` inode, sharing with a second `MAP_SHARED` mapping,
`msync` with valid flags and writeback to the inode, and `mprotect` RO->RW over
a shared tmpfs VMA. A writable `MAP_SHARED` mapping over the initramfs
`CpioFs` mounted on `/usr` (`/usr/bin/hello-dyn`) still returns `EINVAL`, as
does its `mprotect` RO->RW. When the CpioFs mapping exists the fixture also
validates shared page-cache pins across `fork` using `/proc/meminfo` and prints
`filemap: share ok`. The fixture prints `filemap: shared rw ok` after the tmpfs
shared checks and `filemap: ok` after all checks; the parent reaps it and
prints `filemap: status=0`.

When the kernel has no `CpioFs` mount yet, `/usr/bin/hello-dyn` reports ENOENT
and the fixture prints `filemap: cpio skip` and keeps going. This is accepted
and recorded in the log, not treated as a failure.

The QEMU/ANSI driver is reused from `interactive-smoke.py` via importlib; only
the Python standard library is used (no pexpect).

Usage:
    python3 filemap-smoke.py [ESP_DIR]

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
CPIO_SKIP = b"filemap: cpio skip\n"
SHARED_RW_OK = b"filemap: shared rw ok\n"
SHARE_OK = b"filemap: share ok\n"

# The fixture prints the shared tmpfs marker after the writable MAP_SHARED,
# msync and mprotect checks, and the success marker after all checks pass; the
# shell then reaps it and reports the decoded status. The newline keeps a
# signaled child (`filemap: status=<code> raw=<status>`) from matching as a
# normal exit.
FILEMAP_MARKERS = (
    (
        SHARED_RW_OK,
        "shared writable tmpfs marker ('filemap: shared rw ok')",
    ),
    (b"filemap: ok\n", "filemap success marker ('filemap: ok')"),
    (b"filemap: status=0\n", "reaped status ('filemap: status=0')"),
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
                prefix="kernel-filemap-vars-", suffix=".fd"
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
            "filemap-smoke: booting {} with {} (timeout {:g}s)".format(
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

        print("filemap-smoke: filemap", flush=True)
        session.send("filemap", "command 'filemap'")
        ends = [
            session.wait_for(marker, position, description)
            for marker, description in FILEMAP_MARKERS
        ]
        position = max(ends)
        end = session.wait_for(
            KERNEL_PROMPT, position, "kernel prompt after filemap"
        )

        print(
            "filemap-smoke: shared rw ok "
            "(mmap RW, sharing, msync, mprotect RO->RW)",
            flush=True,
        )

        # The CpioFs mount is optional for this smoke: record the skip and
        # keep the run green.
        skip = session.text.find(CPIO_SKIP, 0)
        if 0 <= skip < end:
            print(
                "filemap-smoke: cpio skip (no /usr CpioFs mount; accepted)",
                flush=True,
            )
        if session.text.find(b"filemap: cpio ok\n", 0) >= 0:
            print("filemap-smoke: cpio ok", flush=True)
            if session.text.find(SHARE_OK, 0) < 0:
                raise driver.Failure(
                    "CpioFs mapping did not report 'filemap: share ok'"
                )
            print("filemap-smoke: share ok", flush=True)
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
            "usage: python3 filemap-smoke.py [ESP_DIR]", file=sys.stderr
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
            "filemap-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "filemap-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "filemap-smoke: FAILED: could not load interactive-smoke.py: "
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
            "filemap-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("filemap-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("filemap-smoke: interrupted", file=sys.stderr)
        return 1

    print("filemap-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
