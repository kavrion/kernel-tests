#!/usr/bin/env python3
"""Overlay demo smoke test for the kernel over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF and checks the demo overlay mounted at
`/overlay`: the read-only lower tmpfs serves `hello.txt` (`hello from
overlay`) and `dir`, while the writable upper tmpfs receives new files and
whiteouts. The test enters BusyBox ash with `bb sh` to exercise the write path:

    echo new > /overlay/new.txt   -> copy-up/new file in the upper layer
    cat /overlay/new.txt          -> new
    ln -s hello.txt /overlay/link -> symlink created in the upper layer
    readlink /overlay/link        -> hello.txt
    chmod/chown /overlay/hello.txt -> metadata copy-up in the upper layer
    touch -d @1234567890 /overlay/dir/a -> utimensat copy-up under a lower dir
    busybox setfattr -n/-x user.k on hello.txt -> xattr set/remove after copy-up
    ln /overlay/hello.txt /overlay/hard -> hard link in the upper layer
    stat -c %h /overlay/hello.txt -> 2, then 1 after removing the link
    mv /overlay/new.txt /overlay/moved -> file rename via take/put child
    [ ! -e /overlay/new.txt ]     -> old name is gone after the rename
    rm /overlay/hello.txt         -> whiteout hides the lower entry
    cat /overlay/hello.txt        -> cat error (ENOENT, whiteout validated)
    true                          -> reset $? for the ash exit

POSIX `exit` without an argument returns the status of the last command, so the
expected `cat` failure is followed by `true`; the subsequent `exit` must then
report `bb: status=0`. After the ash `exit`, the `kernel> ` prompt must come
back; the final kernel shell `exit` must report
`kernel: userland exit status=0`. The QEMU/ANSI driver is reused from
`interactive-smoke.py` via importlib; only the Python standard library is used
(no pexpect).

Usage:
    python3 overlay-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

The test is skipped with exit code 0 when the optional fixture
`userland/build/busybox` is missing, because `bb sh` is required; CI without
the untracked binary must not fail.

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
# BusyBox ash shows the cwd in the prompt ("/ # ", "/overlay # "), so the
# common suffix is the synchronization point after every ash command.
ASH_PROMPT = b"# "
ASH_STATUS = b"bb: status=0"
EXIT_STATUS = b"kernel: userland exit status=0"

# Commands sent to the kernel shell before entering ash. Each entry is
# (command, expected markers, human-readable description).
KERNEL_STEPS = (
    (
        "ls /overlay",
        (b"hello.txt", b"dir"),
        "ls /overlay output ('hello.txt' and 'dir')",
    ),
    (
        "cat /overlay/hello.txt",
        (b"hello from overlay",),
        "cat output ('hello from overlay')",
    ),
)

# Commands sent after `bb sh`, in order. Each entry is
# (command, expected markers, human-readable description). The command is
# echoed by the console, so output markers are newline-delimited where needed.
ASH_STEPS = (
    (
        "echo new > /overlay/new.txt",
        (),
        "write a new file in the upper layer",
    ),
    (
        "cat /overlay/new.txt",
        (b"\nnew\n",),
        "cat reads the upper-layer file ('new')",
    ),
    (
        "ln -s hello.txt /overlay/link",
        (),
        "create a symlink in the upper layer",
    ),
    (
        "readlink /overlay/link",
        (b"\nhello.txt\n",),
        "readlink returns the symlink target",
    ),
    (
        "stat -c %F /overlay/link",
        (b"\nsymbolic link\n",),
        "stat reports the symlink type",
    ),
    (
        "chmod 640 /overlay/hello.txt",
        (),
        "chmod a lower-layer file (copy-up)",
    ),
    (
        "stat -c %a /overlay/hello.txt",
        (b"\n640\n",),
        "stat reports the chmod mode",
    ),
    (
        "chown 1000:1000 /overlay/hello.txt",
        (),
        "chown a lower-layer file",
    ),
    (
        "stat -c %u:%g /overlay/hello.txt",
        (b"\n1000:1000\n",),
        "stat reports the chown owner",
    ),
    (
        "touch -d @1234567890 /overlay/dir/a",
        (),
        "utimensat a lower-layer file under a lower directory",
    ),
    (
        "stat -c %Y /overlay/dir/a",
        (b"\n1234567890\n",),
        "stat reports the utimensat mtime",
    ),
    (
        "busybox setfattr -n user.k -v v /overlay/hello.txt "
        "&& busybox setfattr -x user.k /overlay/hello.txt && echo xattr-ok",
        (b"\nxattr-ok\n",),
        "setfattr/removexattr on a copied-up file",
    ),
    (
        "ln /overlay/hello.txt /overlay/hard",
        (),
        "create a hard link in the upper layer",
    ),
    (
        "stat -c %h /overlay/hello.txt",
        (b"\n2\n",),
        "stat reports two links to hello.txt",
    ),
    (
        "cat /overlay/hard",
        (b"\nhello from overlay\n",),
        "cat reads the hard link contents",
    ),
    (
        "rm /overlay/hard",
        (),
        "remove one hard link",
    ),
    (
        "stat -c %h /overlay/hello.txt",
        (b"\n1\n",),
        "stat reports one link after rm",
    ),
    (
        "mv /overlay/new.txt /overlay/moved",
        (),
        "rename a file in the upper layer",
    ),
    (
        "cat /overlay/moved",
        (b"\nnew\n",),
        "cat reads the renamed file",
    ),
    (
        "[ ! -e /overlay/new.txt ] && echo rename-ok",
        (b"\nrename-ok\n",),
        "the old name is gone after the rename",
    ),
    (
        "rm /overlay/hello.txt",
        (),
        "remove the lower-layer file (whiteout)",
    ),
)

# `cat` after the whiteout must fail. The BusyBox applet prints the Linux
# strerror text; the kernel shell builtin prints `cat: error 2`. Accept both
# so the check validates the ENOENT result rather than one wording.
CAT_ERROR_MARKERS = (b"No such file", b"cat: error")

WHITEOUT_STEP = (
    "cat /overlay/hello.txt",
    "cat after whiteout fails with ENOENT",
)

# `exit` without an argument returns the status of the last command. The
# expected `cat` failure above must not turn the ash exit into status 1, so a
# successful no-op resets `$?` before the `exit` command.
STATUS_RESET = (
    "true",
    (),
    "reset the ash status after the expected cat error",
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


def check_step(driver, session, position, command, markers, description):
    """Send one ash command, wait for the prompt and verify its markers."""
    print("overlay-smoke: {}".format(command), flush=True)
    session.send(command, "command {!r}".format(command))
    end = session.wait_for(
        ASH_PROMPT, position, "ash prompt after {!r}".format(command)
    )
    missing = []
    for marker in markers:
        index = session.text.find(marker, position)
        if index < 0 or index >= end:
            missing.append(marker)
    if missing:
        raise driver.Failure(
            "{}: missing {}".format(
                description, ", ".join(repr(marker) for marker in missing)
            ),
            session.diagnostics(),
        )
    return end


def check_cat_error(driver, session, position, command, description):
    """Run `cat` on the whiteouted path and require an ENOENT error marker."""
    print("overlay-smoke: {}".format(command), flush=True)
    session.send(command, "command {!r}".format(command))
    end = session.wait_for(
        ASH_PROMPT, position, "ash prompt after {!r}".format(command)
    )
    for marker in CAT_ERROR_MARKERS:
        index = session.text.find(marker, position)
        if 0 <= index < end:
            return end
    raise driver.Failure(
        "{}: missing one of {}".format(
            description,
            ", ".join(repr(marker) for marker in CAT_ERROR_MARKERS),
        ),
        session.diagnostics(),
    )


def check_kernel_command(
    driver, session, position, command, markers, description
):
    """Send one kernel-shell command and verify markers before the prompt."""
    print("overlay-smoke: {}".format(command), flush=True)
    session.send(command, "command {!r}".format(command))
    end = session.wait_for(
        KERNEL_PROMPT, position, "kernel prompt after {!r}".format(command)
    )
    missing = []
    for marker in markers:
        index = session.text.find(marker, position)
        if index < 0 or index >= end:
            missing.append(marker)
    if missing:
        raise driver.Failure(
            "{}: missing {}".format(
                description, ", ".join(repr(marker) for marker in missing)
            ),
            session.diagnostics(),
        )
    return end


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
                prefix="kernel-overlay-vars-", suffix=".fd"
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
            "overlay-smoke: booting {} with {} (timeout {:g}s)".format(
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

        for command, markers, description in KERNEL_STEPS:
            position = check_kernel_command(
                driver,
                session,
                position,
                command,
                markers,
                description,
            )

        print("overlay-smoke: bb sh", flush=True)
        session.send("bb sh", "command 'bb sh'")
        position = session.wait_for(
            ASH_PROMPT, position, "ash prompt after 'bb sh'"
        )

        for command, markers, description in ASH_STEPS:
            position = check_step(
                driver,
                session,
                position,
                command,
                markers,
                description,
            )

        command, description = WHITEOUT_STEP
        position = check_cat_error(
            driver, session, position, command, description
        )

        command, markers, description = STATUS_RESET
        position = check_step(
            driver, session, position, command, markers, description
        )

        print("overlay-smoke: exit (ash)", flush=True)
        session.send("exit", "command 'exit' from ash")
        status_end = session.wait_for(
            ASH_STATUS, position, "ash exit status ('bb: status=0')"
        )
        position = session.wait_for(
            KERNEL_PROMPT, status_end, "kernel prompt after ash exit"
        )

        print("overlay-smoke: exit", flush=True)
        session.send("exit", "command 'exit' from the kernel shell")
        session.wait_for(
            EXIT_STATUS, position, "userland exit status line"
        )

        driver.stop_qemu(proc)
        proc = None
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
            "usage: python3 overlay-smoke.py [ESP_DIR]", file=sys.stderr
        )
        return 1

    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    busybox_path = script_dir.parent / "userland" / "build" / "busybox"
    if not busybox_path.is_file():
        print(
            "overlay-smoke: skipped (busybox fixture missing)", flush=True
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
            "overlay-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "overlay-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "overlay-smoke: FAILED: could not load interactive-smoke.py: "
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
            "overlay-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("overlay-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("overlay-smoke: interrupted", file=sys.stderr)
        return 1

    print("overlay-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
