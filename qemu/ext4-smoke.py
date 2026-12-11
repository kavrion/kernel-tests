#!/usr/bin/env python3
"""Read-only ext4-over-virtio-blk smoke test.

Builds a ~16 MiB ext4 image with ``mkfs.ext4 -d`` containing ``hello.txt``
(``hello from ext4``) and ``subdir/``, boots the staged ESP with QEMU/OVMF and
a legacy virtio-blk disk, and drives the serial shell:

    ls /mnt              -> hello.txt / subdir
    cat /mnt/hello.txt   -> hello from ext4
    exit                 -> kernel: userland exit status=0

The kernel must log ``kernel: ext4 mounted`` before the shell prompt. The
temporary image, root directory and OVMF variables are always removed. The
test is skipped with a warning when ``mkfs.ext4`` is not available.

Usage:
    python3 ext4-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 60 seconds for the whole session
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

IMAGE_SIZE = "16M"
MARKER_MOUNTED = b"kernel: ext4 mounted"
MARKER_HELLO = b"hello from ext4"
MARKER_EXIT = b"kernel: userland exit status=0"


def load_driver():
    """Load interactive-smoke.py as a module to reuse QemuSession/Failure."""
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


def build_image(driver, mkfs, workdir):
    """Create the ext4 image with hello.txt and subdir/."""
    root = workdir / "root"
    image = workdir / "disk.img"
    try:
        (root / "subdir").mkdir(parents=True)
        (root / "hello.txt").write_text("hello from ext4\n", encoding="ascii")
    except OSError as exc:
        raise driver.Failure(
            "could not prepare ext4 source tree: {}".format(exc)
        ) from exc

    command = [
        mkfs,
        "-q",
        "-F",
        "-b",
        "4096",
        "-d",
        str(root),
        str(image),
        IMAGE_SIZE,
    ]
    try:
        subprocess.run(
            command,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except OSError as exc:
        raise driver.Failure(
            "could not run mkfs.ext4: {}".format(exc)
        ) from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip()
        raise driver.Failure(
            "mkfs.ext4 failed with status {}{}".format(
                exc.returncode, ": " + detail if detail else ""
            )
        ) from exc
    if not image.is_file():
        raise driver.Failure("mkfs.ext4 did not create {}".format(image))
    return image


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

    mkfs = shutil.which("mkfs.ext4")
    if mkfs is None:
        print(
            "ext4-smoke: skipped (mkfs.ext4 not found; install e2fsprogs)",
            flush=True,
        )
        return

    qemu_path = shutil.which(qemu)
    if qemu_path is None:
        raise driver.Failure(
            "QEMU not found: {} (install qemu or set QEMU)".format(qemu)
        )

    workdir = None
    vars_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        try:
            workdir = Path(
                tempfile.mkdtemp(prefix="kernel-ext4-smoke-")
            )
        except OSError as exc:
            raise driver.Failure(
                "could not create temporary directory: {}".format(exc)
            ) from exc
        image = build_image(driver, mkfs, workdir)

        try:
            fd, vars_tmp = tempfile.mkstemp(
                prefix="kernel-ext4-vars-", suffix=".fd"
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
            "-drive",
            "if=none,id=disk,file={},format=raw".format(image),
            "-device",
            "virtio-blk-pci,disable-modern=on,drive=disk",
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]

        print(
            "ext4-smoke: booting {} with {} (timeout {:g}s)".format(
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

        print("ext4-smoke: waiting for kernel: ext4 mounted", flush=True)
        position = session.wait_for(
            MARKER_MOUNTED, 0, "ext4 mounted mark ({!r})".format(
                MARKER_MOUNTED
            )
        )
        position = session.wait_for(
            driver.PROMPT, position, "shell prompt after ext4 mount"
        )

        print("ext4-smoke: ls /mnt", flush=True)
        session.send("ls /mnt", "ls /mnt")
        end = session.wait_for(
            b"hello.txt", position, "ls output ('hello.txt')"
        )
        end = session.wait_for(
            b"subdir", end, "ls output ('subdir')"
        )
        position = session.wait_for(
            driver.PROMPT, end, "shell prompt after ls /mnt"
        )

        print("ext4-smoke: cat /mnt/hello.txt", flush=True)
        session.send("cat /mnt/hello.txt", "cat /mnt/hello.txt")
        end = session.wait_for(
            MARKER_HELLO, position, "cat output ('hello from ext4')"
        )
        position = session.wait_for(
            driver.PROMPT, end, "shell prompt after cat"
        )

        print("ext4-smoke: exit", flush=True)
        session.send("exit", "exit")
        session.wait_for(MARKER_EXIT, position, "userland exit status line")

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
        if workdir is not None:
            try:
                shutil.rmtree(workdir)
            except OSError:
                pass


def main(argv):
    if len(argv) > 2:
        print("usage: python3 ext4-smoke.py [ESP_DIR]", file=sys.stderr)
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
            "ext4-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "ext4-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "ext4-smoke: FAILED: could not load interactive-smoke.py: "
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
        print("ext4-smoke: FAILED: {}".format(exc.message), file=sys.stderr)
        if exc.output:
            print("ext4-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("ext4-smoke: interrupted", file=sys.stderr)
        return 1

    print("ext4-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
