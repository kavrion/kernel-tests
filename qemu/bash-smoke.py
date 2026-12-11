#!/usr/bin/env python3
"""Dynamic bash/coreutils acceptance smoke test over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF, waits for the userland shell prompt and
runs the `bash` builtin. The builtin forks the child and executes
`/usr/bin/bash -c "echo bash-ok; echo pipe-ok | cat; ls /usr | head -n 1"`.
Bash is an Arch dynamically linked binary: the kernel loader must map the
interpreter and the shared libraries (libc, readline, ncursesw) and the shell
must create a pipe, fork/exec the coreutils and reap them. The builtin prints
`bash-ok`, the pipeline prints `pipe-ok`, and the parent reaps bash and prints
`bash: status=0`.

Before booting, the smoke inspects `EFI/BOOT/initramfs.cpio` and fails with a
clear message when the bash/coreutils closure (`usr/bin/bash`, readline,
ncursesw, libc, the interpreter or the coreutils used by the command) is
missing from the image. A guest-side `bash: exec error 2` (ENOENT) or
`bash: exec error 8` (ENOEXEC) is also reported with a specific message
instead of a generic timeout.

The QEMU/ANSI driver is reused from `interactive-smoke.py` via importlib; only
the Python standard library is used (no pexpect).

Usage:
    python3 bash-smoke.py [ESP_DIR]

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
EXEC_ERROR = b"bash: exec error "
ENOENT_ERROR = b"bash: exec error 2\n"
ENOEXEC_ERROR = b"bash: exec error 8\n"

# The fixed bash command prints the success markers; the shell then reaps it
# and reports the decoded status. The trailing newline keeps a signaled child
# (`bash: status=<code> raw=<status>`) from matching as a normal exit.
BASH_MARKERS = (
    (b"bash-ok\n", "bash output ('bash-ok')"),
    (b"pipe-ok\n", "pipeline output ('pipe-ok')"),
    (b"bash: status=0\n", "reaped status ('bash: status=0')"),
)

# Minimum bash/coreutils closure the command needs. build.sh copies it from
# cache/rootfs and the kernel mounts it through CpioFs on /usr, /lib and
# /lib64. `ls` also needs libcap; `grep` is packaged but not used here.
BASH_ENTRIES = (
    "usr/bin/bash",
    "lib64/ld-linux-x86-64.so.2",
    "usr/lib/libc.so.6",
    "usr/lib/libreadline.so.8",
    "usr/lib/libncursesw.so.6",
    "usr/lib/libcap.so.2",
    "usr/bin/cat",
    "usr/bin/ls",
    "usr/bin/head",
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


def check_bash_closure(driver, esp):
    """Fail early when the image lacks the bash/coreutils closure."""
    cpio = esp / "EFI" / "BOOT" / "initramfs.cpio"
    if not cpio.is_file():
        print(
            "bash-smoke: {} not found; skipping the cpio preflight".format(
                cpio
            ),
            file=sys.stderr,
        )
        return
    try:
        names = newc_entry_names(cpio)
    except (OSError, ValueError) as exc:
        print(
            "bash-smoke: could not inspect {}: {} (continuing)".format(
                cpio, exc
            ),
            file=sys.stderr,
        )
        return
    missing = [name for name in BASH_ENTRIES if name not in names]
    if not missing:
        print("bash-smoke: cpio bash/coreutils closure OK", flush=True)
        return
    raise driver.Failure(
        "bash/coreutils closure missing from {}: {} (rebuild it with "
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

    check_bash_closure(driver, esp)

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
                prefix="kernel-bash-vars-", suffix=".fd"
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
            "bash-smoke: booting {} with {} (timeout {:g}s)".format(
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

        print("bash-smoke: bash", flush=True)
        session.send("bash", "command 'bash'")
        # The shell only prints the next prompt after the builtin returns, so
        # waiting for it first turns an exec failure into a fast, specific
        # error instead of waiting for the full timeout.
        end = session.wait_for(
            KERNEL_PROMPT, position, "kernel prompt after bash"
        )
        missing = []
        for marker, description in BASH_MARKERS:
            index = session.text.find(marker, position)
            if index < 0 or index >= end:
                missing.append((marker, description))
        if missing:
            exec_error = session.text.find(EXEC_ERROR, position)
            if 0 <= exec_error < end:
                enoent = session.text.find(ENOENT_ERROR, position)
                if 0 <= enoent < end:
                    raise driver.Failure(
                        "execve('/usr/bin/bash') failed with ENOENT "
                        "(bash: exec error 2): the binary, the interpreter "
                        "/lib64/ld-linux-x86-64.so.2 or a shared library is "
                        "not visible in the image; rebuild the initramfs "
                        "with cache/rootfs present and check the CpioFs "
                        "mounts on /usr, /lib and /lib64",
                        session.diagnostics(),
                    )
                enoexec = session.text.find(ENOEXEC_ERROR, position)
                if 0 <= enoexec < end:
                    raise driver.Failure(
                        "execve('/usr/bin/bash') failed with ENOEXEC "
                        "(bash: exec error 8): the loader does not accept the "
                        "dynamic ELF (PT_INTERP/ET_DYN) yet; integrate the "
                        "dynamic loader before running this smoke",
                        session.diagnostics(),
                    )
                raise driver.Failure(
                    "execve('/usr/bin/bash') failed before the interpreter "
                    "ran; see the 'bash: exec error' line in the serial "
                    "output",
                    session.diagnostics(),
                )
            raise driver.Failure(
                "bash markers missing: {}".format(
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
            "usage: python3 bash-smoke.py [ESP_DIR]", file=sys.stderr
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
            "bash-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "bash-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "bash-smoke: FAILED: could not load interactive-smoke.py: "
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
            "bash-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("bash-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("bash-smoke: interrupted", file=sys.stderr)
        return 1

    print("bash-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
