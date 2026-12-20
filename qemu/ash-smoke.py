#!/usr/bin/env python3
"""Interactive BusyBox ash acceptance smoke test (F1/F2) over the serial console.

Boots the staged ESP with QEMU/OVMF, enters interactive BusyBox ash with
`bb sh` and drives a small command sequence through the serial line. It checks
builtins (`ls`, `cat`, `echo`), `ls -l` metadata (mode and size, which exercise
`stat`/`statx`), anonymous pipes (`echo pipe | cat`, and `ls / | head -n 1`
when the `head` applet link exists), procfs mount/umount and the ash exit
status. The launch also asserts that ash no longer prints
`can't access tty; job control turned off`:
with real console termios, `TIOCGPGRP`/`TIOCSPGRP` and process groups, the
shell becomes the foreground group. The QEMU/ANSI driver is reused from
`interactive-smoke.py` via importlib; only the Python standard library is used
(no pexpect).

Usage:
    python3 ash-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

The test is skipped with exit code 0 when the optional fixture
`userland/build/busybox` is missing, so CI without the untracked binary does
not fail.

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

# Commands sent after `bb sh`, in order. Each entry is
# (command, expected markers, human-readable description). Markers may appear
# in any order and are required once the next ash prompt is seen.
STEPS = (
    ("ls /", (b"hello.txt",), "ls / output ('hello.txt')"),
    (
        "cat /hello.txt",
        (b"hello from tmpfs",),
        "cat output ('hello from tmpfs')",
    ),
    (
        "ls -l /hello.txt",
        (b"-rw-r--r--", b"17 "),
        "ls -l mode ('-rw-r--r--') and size ('17')",
    ),
    ("echo hi", (b"\nhi\n",), "echo output ('hi')"),
    (
        "echo redir > /tmp/redir",
        (),
        "redirect stdout to /tmp/redir",
    ),
    (
        "cat /tmp/redir",
        (b"\nredir\n",),
        "cat reads the redirected file ('redir')",
    ),
    (
        "echo x > /dev/null",
        (),
        "redirect stdout to /dev/null",
    ),
    (
        "cat /dev/null",
        (),
        "cat /dev/null produces no output",
    ),
    (
        "ls /dev",
        (b"null", b"zero"),
        "ls /dev output ('null' and 'zero')",
    ),
    (
        "mount -t proc proc /proc",
        (),
        "mount procfs and ash prompt",
    ),
    (
        "ls /proc",
        (b"uptime", b"version"),
        "ls /proc output ('uptime' and 'version')",
    ),
    (
        "cat /proc/version",
        (b"Kavrion version",),
        "procfs version ('Kavrion version')",
    ),
    ("umount /proc", (), "umount procfs and ash prompt"),
)

EXIT_STATUS = b"bb: status=0"

# Pipeline steps exercise pipe()/pipe2(), fork/exec and dup2 redirections of
# both ends. The markers are newline-delimited so the echoed command line does
# not satisfy them.
PIPE_STEPS = (
    (
        "echo pipe | cat",
        (b"\npipe\n",),
        "pipeline output ('pipe' through cat)",
    ),
)

# `head` is one of the applet links created by userland/build.sh for the
# optional busybox fixture. The step is only inserted when the staged link
# exists, so an older initramfs without it does not fail the smoke.
HEAD_STEP = (
    "ls / | head -n 1",
    (b"\nbin\n",),
    "ls piped to head ('bin' first entry)",
)

# Two 4 KiB blocks fill the 4 KiB pipe: the second dd write blocks until cat
# drains the first block, exercising Pending::PipeWrite and its completion.
FULL_PIPE_STEP = (
    "busybox dd if=/dev/zero bs=4096 count=2 2>/dev/null | busybox cat >/dev/null",
    (),
    "full-pipe blocking write (dd | cat)",
)

# Commands whose only expected output is the shell's own echoed command line.
# Their region between the command and the next prompt must be whitespace once
# the echo and the prompt are removed.
QUIET_COMMANDS = {"cat /dev/null", FULL_PIPE_STEP[0]}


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
    print("ash-smoke: {}".format(command), flush=True)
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
    if command in QUIET_COMMANDS:
        # `cat /dev/null` must not emit anything besides the echoed command
        # and the next prompt. Drop the final prompt line (it may carry the
        # cwd, e.g. "/ # "), then the echoed command, and reject any remainder.
        region = bytes(session.text._text[position:end])
        newline = region.rfind(b"\n")
        if newline >= 0:
            region = region[:newline]
        region = region.replace(command.encode(), b"", 1).strip()
        if region:
            raise driver.Failure(
                "{}: unexpected output {!r}".format(description, region),
                session.diagnostics(),
            )
    return end


def steps_with_pipelines(head_available, full_pipe_available):
    """Insert the pipe steps after `echo hi`, adding only available applets."""
    steps = list(STEPS)
    insertion = next(
        index + 1
        for index, step in enumerate(steps)
        if step[0] == "echo hi"
    )
    pipeline = list(PIPE_STEPS)
    if head_available:
        pipeline.append(HEAD_STEP)
    if full_pipe_available:
        pipeline.append(FULL_PIPE_STEP)
    steps[insertion:insertion] = pipeline
    return steps


def busybox_has_applet(busybox_path, applet):
    """Best-effort `busybox --list` check that never fails the smoke."""
    try:
        result = subprocess.run(
            [str(busybox_path), "--list"],
            capture_output=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return applet.encode() in result.stdout.split()


def run_smoke(
    driver,
    esp,
    ovmf_code,
    ovmf_vars,
    qemu,
    accel,
    timeout,
    busybox_path,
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
    if not busybox_path.is_file():
        raise driver.Failure(
            "busybox fixture not found: {}".format(busybox_path)
        )

    head_link = busybox_path.parent / "initramfs-root" / "bin" / "head"
    head_available = head_link.is_symlink() or head_link.is_file()
    full_pipe_available = busybox_has_applet(busybox_path, "dd")
    if head_available:
        print(
            "ash-smoke: head applet link found; testing 'ls / | head -n 1'",
            flush=True,
        )
    else:
        print(
            "ash-smoke: head applet link missing; "
            "skipping 'ls / | head -n 1'",
            flush=True,
        )
    if full_pipe_available:
        print(
            "ash-smoke: dd applet found; testing a full-pipe blocking write",
            flush=True,
        )
    else:
        print(
            "ash-smoke: dd applet missing; skipping the full-pipe write",
            flush=True,
        )
    steps = steps_with_pipelines(head_available, full_pipe_available)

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
                prefix="kernel-ash-vars-", suffix=".fd"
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
            "ash-smoke: booting {} with {} (timeout {:g}s)".format(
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

        print("ash-smoke: bb sh", flush=True)
        launch_start = position
        session.send("bb sh", "command 'bb sh'")
        position = session.wait_for(
            ASH_PROMPT, position, "ash prompt after 'bb sh'"
        )
        launch = bytes(session.text._text[launch_start:position])
        if b"job control turned off" in launch:
            raise driver.Failure(
                "ash still reports 'can't access tty; job control turned off'",
                session.diagnostics(),
            )

        for command, markers, description in steps:
            position = check_step(
                driver,
                session,
                position,
                command,
                markers,
                description,
            )

        print("ash-smoke: exit", flush=True)
        session.send("exit", "command 'exit'")
        status_end = session.wait_for(
            EXIT_STATUS, position, "ash exit status ('bb: status=0')"
        )
        session.wait_for(
            KERNEL_PROMPT,
            status_end,
            "kernel prompt after ash exit",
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
        print("usage: python3 ash-smoke.py [ESP_DIR]", file=sys.stderr)
        return 1

    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    busybox_path = script_dir.parent / "userland" / "build" / "busybox"
    if not busybox_path.is_file():
        print("ash-smoke: skipped (busybox fixture missing)", flush=True)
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
            "ash-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "ash-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "ash-smoke: FAILED: could not load interactive-smoke.py: "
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
            busybox_path,
            serial_log,
        )
    except driver.Failure as exc:
        print(
            "ash-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("ash-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("ash-smoke: interrupted", file=sys.stderr)
        return 1

    print("ash-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
