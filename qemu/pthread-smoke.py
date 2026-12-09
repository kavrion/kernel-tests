#!/usr/bin/env python3
"""pthread acceptance smoke test over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF, waits for the userland shell prompt and
runs the `pthread` builtin. The builtin forks the child and executes
`/usr/bin/pthread`, a dynamically linked glibc program built with
`gcc -O2 -pthread` (PT_INTERP to `/lib64/ld-linux-x86-64.so.2`). The fixture
creates two mutex-protected counter threads (10000 increments each), joins them
and checks the total (20000), then waits on a condition variable that the main
thread signals. It prints `pthread: join ok`, `pthread: cond ok` and
`pthread: ok`; the shell reaps it and prints `pthread: status=0`.

The kernel needs `CLONE_THREAD`/`CLONE_VM`, a shared futex and `exit_group`
(Bloque 7); until that integration lands the guest usually fails or blocks and
this smoke reports it. Before booting, the smoke inspects
`EFI/BOOT/initramfs.cpio` and fails with a clear message when the fixture, the
interpreter or libc are missing from the image. A guest-side
`pthread: exec error 2` (ENOENT) or `pthread: exec error 8` (ENOEXEC) is also
reported with a specific message instead of a generic timeout.

The QEMU/ANSI driver is reused from `interactive-smoke.py` via importlib; only
the Python standard library is used (no pexpect).

Usage:
    python3 pthread-smoke.py [ESP_DIR]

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
EXEC_ERROR = b"pthread: exec error "
ENOENT_ERROR = b"pthread: exec error 2\n"
ENOEXEC_ERROR = b"pthread: exec error 8\n"
FAIL_MARKER = b"pthread: fail "

# The fixture prints the join and condition markers; the shell then reaps it
# and reports the decoded status. The trailing newline keeps a signaled child
# (`pthread: status=<code> raw=<status>`) from matching as a normal exit.
PTHREAD_MARKERS = (
    (b"pthread: join ok\n", "counter join output ('pthread: join ok')"),
    (b"pthread: cond ok\n", "condition output ('pthread: cond ok')"),
    (b"pthread: ok\n", "fixture output ('pthread: ok')"),
    (b"pthread: status=0\n", "reaped status ('pthread: status=0')"),
)

# Minimum image closure: the pthread fixture, the interpreter and libc. The
# glibc closure from cache/rootfs already provides libc and ld.so.
PTHREAD_ENTRIES = (
    "usr/bin/pthread",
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


def check_pthread_closure(driver, esp):
    """Fail early when the image lacks the pthread fixture, libc or ld.so."""
    cpio = esp / "EFI" / "BOOT" / "initramfs.cpio"
    if not cpio.is_file():
        print(
            "pthread-smoke: {} not found; skipping the cpio preflight".format(
                cpio
            ),
            file=sys.stderr,
        )
        return
    try:
        names = newc_entry_names(cpio)
    except (OSError, ValueError) as exc:
        print(
            "pthread-smoke: could not inspect {}: {} (continuing)".format(
                cpio, exc
            ),
            file=sys.stderr,
        )
        return
    missing = [name for name in PTHREAD_ENTRIES if name not in names]
    if not missing:
        print("pthread-smoke: cpio pthread closure OK", flush=True)
        return
    raise driver.Failure(
        "pthread closure missing from {}: {} (rebuild it with "
        "'bash repos/kernel-tests/userland/build.sh' with gcc/cc and "
        "cache/rootfs present, then run 'cargo xtask image')".format(
            cpio, ", ".join(missing)
        )
    )


def failure_marker(segment):
    """Return the first guest `pthread: fail` line, or None."""
    index = segment.find(FAIL_MARKER)
    if index < 0:
        return None
    end = segment.find(b"\n", index)
    if end < 0:
        end = len(segment)
    return segment[index:end]


def describe_failure(driver, session, position, end):
    """Raise a specific Failure for a guest-side error, or return None."""
    segment = bytes(session.text._text[position:end])
    line = failure_marker(segment)
    if line is not None:
        text = line.decode("utf-8", "replace")
        raise driver.Failure(
            "guest pthread fixture failed at '{}': the kernel needs "
            "CLONE_THREAD/CLONE_VM, shared futex and exit_group (Bloque 7); "
            "integrate the thread support before using this smoke as a gate"
            .format(text),
            session.diagnostics(),
        )

    exec_error = segment.find(EXEC_ERROR)
    if exec_error >= 0:
        exec_end = segment.find(b"\n", exec_error)
        if exec_end < 0:
            exec_end = len(segment)
        text = segment[exec_error:exec_end].decode("utf-8", "replace")
        enoent = segment.find(ENOENT_ERROR)
        if 0 <= enoent:
            raise driver.Failure(
                "execve('/usr/bin/pthread') failed with ENOENT ({}): the "
                "fixture, the interpreter /lib64/ld-linux-x86-64.so.2 or "
                "libc is not visible in the image; rebuild the initramfs with "
                "gcc/cc and cache/rootfs present".format(text),
                session.diagnostics(),
            )
        enoexec = segment.find(ENOEXEC_ERROR)
        if 0 <= enoexec:
            raise driver.Failure(
                "execve('/usr/bin/pthread') failed with ENOEXEC ({}): the "
                "loader does not accept the dynamic ELF (PT_INTERP/ET_DYN) "
                "yet; integrate the dynamic loader before running this smoke"
                .format(text),
                session.diagnostics(),
            )
        raise driver.Failure(
            "/usr/bin/pthread could not be executed ({}): rebuild the "
            "initramfs with userland/build.sh".format(text),
            session.diagnostics(),
        )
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
            "ESP has no EFI/BOOT/BOOTX64.EFI: {} "
            "(run 'cargo xtask image' from {})".format(esp, workspace)
        )

    check_pthread_closure(driver, esp)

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
                prefix="kernel-pthread-vars-", suffix=".fd"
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
            "pthread-smoke: booting {} with {} (timeout {:g}s)".format(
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

        print("pthread-smoke: pthread", flush=True)
        session.send("pthread", "command 'pthread'")
        # The shell only prints the next prompt after the builtin returns, so
        # waiting for it first turns an exec failure into a fast, specific
        # error instead of waiting for the full timeout.
        end = session.wait_for(
            KERNEL_PROMPT, position, "kernel prompt after pthread"
        )
        missing = []
        for marker, description in PTHREAD_MARKERS:
            index = session.text.find(marker, position)
            if index < 0 or index >= end:
                missing.append((marker, description))
        if missing:
            failure = describe_failure(driver, session, position, end)
            if failure is not None:
                raise failure
            raise driver.Failure(
                "pthread markers missing: {}".format(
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
            "usage: python3 pthread-smoke.py [ESP_DIR]", file=sys.stderr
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
            "pthread-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "pthread-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "pthread-smoke: FAILED: could not load interactive-smoke.py: "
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
            "pthread-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("pthread-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("pthread-smoke: interrupted", file=sys.stderr)
        return 1

    print("pthread-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
