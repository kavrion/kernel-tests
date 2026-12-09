#!/usr/bin/env python3
"""Dynamic ELF acceptance smoke test over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF, waits for the userland shell prompt and
runs the `dyn` builtin. The builtin forks the child and executes
`/usr/bin/hello-dyn`, a dynamically linked `ET_DYN` executable whose
`PT_INTERP` is `/lib64/ld-linux-x86-64.so.2`; the kernel loader must map the
interpreter, build the full auxv and enter `ld.so`. The program prints
`hello dynamic`; the parent reaps it and prints `dyn: status=0`.

Before booting, the smoke inspects `EFI/BOOT/initramfs.cpio` and fails with a
clear message when the dynamic closure (`usr/bin/hello-dyn`, the interpreter or
`libc.so.6`) is missing from the image. A guest-side `dyn: exec error 2`
(ENOENT) or `dyn: exec error 8` (ENOEXEC) is also reported with a specific
message instead of a generic timeout.

The QEMU/ANSI driver is reused from `interactive-smoke.py` via importlib; only
the Python standard library is used (no pexpect).

Usage:
    python3 dyn-smoke.py [ESP_DIR]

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
EXEC_ERROR = b"dyn: exec error "
ENOENT_ERROR = b"dyn: exec error 2\n"
ENOEXEC_ERROR = b"dyn: exec error 8\n"

# The program prints the success marker; the shell then reaps it and reports
# the decoded status. The newline keeps a signaled child
# (`dyn: status=<code> raw=<status>`) from matching as a normal exit.
DYN_MARKERS = (
    (b"hello dynamic\n", "program output ('hello dynamic')"),
    (b"dyn: status=0\n", "reaped status ('dyn: status=0')"),
)

# Minimum dynamic closure the loader needs. build.sh copies it from
# cache/rootfs and the kernel mounts it through CpioFs on /usr, /lib and /lib64.
DYN_ENTRIES = (
    "usr/bin/hello-dyn",
    "lib64/ld-linux-x86-64.so.2",
    "usr/lib/libc.so.6",
)

CPIO_HEADER_SIZE = 110
CPIO_MAGIC = b"070701"
CPIO_TRAILER = "TRAILER!!!"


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


def newc_entry_names(path):
    """Return the entry names of a newc cpio archive."""
    names = set()
    with path.open("rb") as archive:
        while True:
            header = archive.read(CPIO_HEADER_SIZE)
            if len(header) != CPIO_HEADER_SIZE:
                raise ValueError("truncated cpio header")
            if header[:6] != CPIO_MAGIC:
                raise ValueError("not a newc cpio archive")
            try:
                filesize = int(header[6 + 8 * 6 : 14 + 8 * 6], 16)
                namesize = int(header[6 + 8 * 11 : 14 + 8 * 11], 16)
            except ValueError as exc:
                raise ValueError("invalid cpio header field") from exc
            if namesize == 0:
                raise ValueError("empty cpio entry name")
            name_bytes = archive.read(namesize)
            if len(name_bytes) != namesize:
                raise ValueError("truncated cpio entry name")
            name_pad = (-(CPIO_HEADER_SIZE + namesize)) % 4
            if archive.read(name_pad) != b"\0" * name_pad:
                raise ValueError("invalid cpio name padding")
            name = name_bytes.split(b"\0", 1)[0].decode("utf-8", "replace")
            if name == CPIO_TRAILER:
                break
            if name.startswith("./"):
                name = name[2:]
            names.add(name)
            archive.seek(filesize + (-filesize) % 4, 1)
    return names


def check_dynamic_closure(driver, esp):
    """Fail early when the image lacks the dynamic closure."""
    cpio = esp / "EFI" / "BOOT" / "initramfs.cpio"
    if not cpio.is_file():
        print(
            "dyn-smoke: {} not found; skipping the cpio preflight".format(cpio),
            file=sys.stderr,
        )
        return
    try:
        names = newc_entry_names(cpio)
    except (OSError, ValueError) as exc:
        print(
            "dyn-smoke: could not inspect {}: {} (continuing)".format(
                cpio, exc
            ),
            file=sys.stderr,
        )
        return
    missing = [name for name in DYN_ENTRIES if name not in names]
    if not missing:
        print("dyn-smoke: cpio dynamic closure OK", flush=True)
        return
    raise driver.Failure(
        "dynamic closure missing from {}: {} (rebuild it with "
        "'bash repos/kernel-tests/userland/build.sh' while cache/rootfs "
        "exists, then run 'cargo xtask image')".format(
            cpio, ", ".join(missing)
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

    check_dynamic_closure(driver, esp)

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
                prefix="kernel-dyn-vars-", suffix=".fd"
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
            "2",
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
            "dyn-smoke: booting {} with {} (timeout {:g}s)".format(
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

        print("dyn-smoke: dyn", flush=True)
        session.send("dyn", "command 'dyn'")
        # The shell only prints the next prompt after the builtin returns, so
        # waiting for it first turns an exec failure into a fast, specific
        # error instead of waiting for the full timeout.
        end = session.wait_for(
            KERNEL_PROMPT, position, "kernel prompt after dyn"
        )
        missing = []
        for marker, description in DYN_MARKERS:
            index = session.text.find(marker, position)
            if index < 0 or index >= end:
                missing.append((marker, description))
        if missing:
            exec_error = session.text.find(EXEC_ERROR, position)
            if 0 <= exec_error < end:
                enoent = session.text.find(ENOENT_ERROR, position)
                if 0 <= enoent < end:
                    raise driver.Failure(
                        "execve('/usr/bin/hello-dyn') failed with ENOENT "
                        "(dyn: exec error 2): the binary or the interpreter "
                        "/lib64/ld-linux-x86-64.so.2 is not visible in the "
                        "image; rebuild the initramfs with cache/rootfs "
                        "present and check the CpioFs mounts on /usr and "
                        "/lib64",
                        session.diagnostics(),
                    )
                enoexec = session.text.find(ENOEXEC_ERROR, position)
                if 0 <= enoexec < end:
                    raise driver.Failure(
                        "execve('/usr/bin/hello-dyn') failed with ENOEXEC "
                        "(dyn: exec error 8): the loader does not accept the "
                        "dynamic ELF (PT_INTERP/ET_DYN) yet; integrate the "
                        "Bloque 3 loader before running this smoke",
                        session.diagnostics(),
                    )
                raise driver.Failure(
                    "execve('/usr/bin/hello-dyn') failed before the "
                    "interpreter ran; see the 'dyn: exec error' line in the "
                    "serial output",
                    session.diagnostics(),
                )
            raise driver.Failure(
                "dyn markers missing: {}".format(
                    ", ".join(repr(marker) for marker, _ in missing)
                ),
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
        print(
            "usage: python3 dyn-smoke.py [ESP_DIR]", file=sys.stderr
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
            "dyn-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "dyn-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "dyn-smoke: FAILED: could not load interactive-smoke.py: "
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
            "dyn-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("dyn-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("dyn-smoke: interrupted", file=sys.stderr)
        return 1

    print("dyn-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
