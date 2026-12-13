#!/usr/bin/env python3
"""NVMe read/write smoke test (F5) over the QEMU serial console.

Builds a ~16 MiB ext4 image with ``mkfs.ext4 -d`` containing ``hello.txt``
(``hello from ext4``) and ``subdir/``, attaches it as one NVMe namespace and
boots the staged ESP with QEMU/OVMF. The kernel must detect the controller,
publish ``/dev/nvme0n1`` and log ``kernel: nvme ready``. The script then drives
the shell:

    mount /dev/nvme0n1 /mnt ext4  -> mount: status=0
    ls /mnt                       -> hello.txt / subdir
    cat /mnt/hello.txt            -> hello from ext4
    write /mnt/nvme-smoke.txt nvme smoke write
    sync                          -> sync: status=0
    umount /mnt                   -> umount: status=0
    exit                          -> kernel: userland exit status=0

The run must log ``kernel: nvme msix=1`` and a non-zero ``kernel: nvme irq=N``
after the block I/O, so a silent fallback to polling fails the test. After QEMU
exits the image is inspected on the host with ``debugfs`` (the new file and the
fixture must be intact) and ``e2fsck -fn`` (the filesystem must be clean). The
temporary image, root directory and OVMF variables are always removed. The test
is skipped with a warning when ``mkfs.ext4`` is missing.

Usage:
    python3 nvme-smoke.py [ESP_DIR]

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
import re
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
NVME_SERIAL = "deadbeef"
MARKER_READY = b"kernel: nvme ready"
MARKER_CAPACITY = b"kernel: nvme capacity="
MARKER_DEVICE = b"kernel: nvme block devices nvme0n1"
MARKER_EXIT = b"kernel: userland exit status=0"
MSIX_PATTERN = re.compile(rb"kernel: nvme msix=([01])")
IRQ_PATTERN = re.compile(rb"kernel: nvme irq=([0-9]+)")

HELLO = b"hello from ext4\n"
NEW_FILE = "/nvme-smoke.txt"
NEW_CONTENT = b"nvme smoke write\n"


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
        (root / "hello.txt").write_bytes(HELLO)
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


def debugfs_cat(driver, debugfs, image, path):
    """Return the exact bytes of `path` from a stopped image."""
    try:
        result = subprocess.run(
            [debugfs, "-R", "cat {}".format(path), str(image)],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except OSError as exc:
        raise driver.Failure(
            "could not run debugfs: {}".format(exc)
        ) from exc
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise driver.Failure(
            "debugfs cat {} failed{}{}".format(
                path,
                " with status {}".format(result.returncode),
                ": " + detail if detail else "",
            )
        )
    return result.stdout


def verify_image(driver, image):
    """Check the guest mutation with debugfs and the filesystem with e2fsck."""
    debugfs = shutil.which("debugfs")
    if debugfs is None:
        print(
            "nvme-smoke: host image checks skipped (debugfs not found)",
            flush=True,
        )
        return
    contents = debugfs_cat(driver, debugfs, image, NEW_FILE)
    if contents != NEW_CONTENT:
        raise driver.Failure(
            "debugfs {} contains {!r} (expected {!r})".format(
                NEW_FILE, contents, NEW_CONTENT
            )
        )
    print(
        "nvme-smoke: image {} ok ({} bytes)".format(
            NEW_FILE, len(contents)
        ),
        flush=True,
    )
    hello = debugfs_cat(driver, debugfs, image, "/hello.txt")
    if hello != HELLO:
        raise driver.Failure(
            "fixture /hello.txt changed: {!r}".format(hello)
        )
    print("nvme-smoke: image /hello.txt ok", flush=True)

    e2fsck = shutil.which("e2fsck")
    if e2fsck is None:
        print(
            "nvme-smoke: e2fsck check skipped (e2fsck not found)",
            flush=True,
        )
        return
    try:
        result = subprocess.run(
            [e2fsck, "-fn", str(image)],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except OSError as exc:
        raise driver.Failure("could not run e2fsck: {}".format(exc)) from exc
    if result.returncode != 0:
        detail = (result.stdout or result.stderr or "").strip()
        raise driver.Failure(
            "e2fsck -fn failed with status {}{}".format(
                result.returncode, ": " + detail if detail else ""
            )
        )
    print("nvme-smoke: e2fsck -fn clean ok", flush=True)


def log_bytes(session):
    """Return the filtered serial stream as bytes for regex parsing."""
    return "\n".join(session.text.tail_lines(100000)).encode(
        "utf-8", "replace"
    )


def check_msix(driver, session):
    """Require the MSI-X status line and an interrupt after the block I/O."""
    raw = log_bytes(session)
    matches = MSIX_PATTERN.findall(raw)
    if not matches:
        raise driver.Failure(
            "missing 'kernel: nvme msix=N' line (init must log the MSI-X state)"
        )
    if matches[-1] != b"1":
        raise driver.Failure(
            "NVMe MSI-X is not enabled; the polling fallback is active "
            "(expected 'kernel: nvme msix=1' with interrupt-driven queues)"
        )
    irqs = IRQ_PATTERN.findall(raw)
    if not irqs:
        raise driver.Failure(
            "MSI-X is enabled but 'kernel: nvme irq=N' is missing"
        )
    if int(irqs[-1]) == 0:
        raise driver.Failure(
            "MSI-X is enabled but no NVMe interrupt was delivered "
            "after mount/cat/write"
        )
    print(
        "nvme-smoke: msix irq={} ok".format(int(irqs[-1])), flush=True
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

    mkfs = shutil.which("mkfs.ext4")
    if mkfs is None:
        print(
            "nvme-smoke: skipped (mkfs.ext4 not found; install e2fsprogs)",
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
                tempfile.mkdtemp(prefix="kernel-nvme-smoke-")
            )
        except OSError as exc:
            raise driver.Failure(
                "could not create temporary directory: {}".format(exc)
            ) from exc
        image = build_image(driver, mkfs, workdir)

        try:
            fd, vars_tmp = tempfile.mkstemp(
                prefix="kernel-nvme-vars-", suffix=".fd"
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
            "if=none,id=nvmeblk,file={},format=raw".format(image),
            "-device",
            "nvme,serial={},drive=nvmeblk".format(NVME_SERIAL),
            *(["-device", "intel-iommu"] if os.environ.get("IOMMU_DEV", "0") == "1" else []),
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]

        print(
            "nvme-smoke: booting {} with {} (timeout {:g}s)".format(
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

        print("nvme-smoke: waiting for kernel: nvme ready", flush=True)
        position = session.wait_for(
            MARKER_READY, 0, "NVMe ready mark ({!r})".format(MARKER_READY)
        )
        end = session.wait_for(
            MARKER_CAPACITY, position, "NVMe capacity line"
        )
        end = session.wait_for(
            MARKER_DEVICE, end, "devfs block device nvme0n1"
        )
        position = session.wait_for(
            driver.PROMPT, end, "shell prompt after NVMe probe"
        )

        print("nvme-smoke: mount /dev/nvme0n1 /mnt ext4", flush=True)
        session.send(
            "mount /dev/nvme0n1 /mnt ext4", "mount /dev/nvme0n1 /mnt ext4"
        )
        end = session.wait_for(
            b"mount: status=0", position, "mount status"
        )
        position = session.wait_for(
            driver.PROMPT, end, "shell prompt after mount"
        )

        print("nvme-smoke: ls /mnt", flush=True)
        session.send("ls /mnt", "ls /mnt")
        end = session.wait_for(
            b"hello.txt", position, "ls output ('hello.txt')"
        )
        end = session.wait_for(b"subdir", end, "ls output ('subdir')")
        position = session.wait_for(
            driver.PROMPT, end, "shell prompt after ls /mnt"
        )

        print("nvme-smoke: cat /mnt/hello.txt", flush=True)
        session.send("cat /mnt/hello.txt", "cat /mnt/hello.txt")
        end = session.wait_for(
            HELLO, position, "cat output ('hello from ext4')"
        )
        position = session.wait_for(
            driver.PROMPT, end, "shell prompt after cat"
        )

        print("nvme-smoke: write /mnt/nvme-smoke.txt", flush=True)
        session.send(
            "write /mnt/nvme-smoke.txt nvme smoke write",
            "write /mnt/nvme-smoke.txt",
        )
        end = session.wait_for(
            b"write: status=0", position, "write status"
        )
        position = session.wait_for(
            driver.PROMPT, end, "shell prompt after write"
        )

        print("nvme-smoke: sync", flush=True)
        session.send("sync", "sync")
        end = session.wait_for(b"sync: status=0", position, "sync status")
        position = session.wait_for(
            driver.PROMPT, end, "shell prompt after sync"
        )

        print("nvme-smoke: umount /mnt", flush=True)
        session.send("umount /mnt", "umount /mnt")
        end = session.wait_for(
            b"umount: status=0", position, "umount status"
        )
        position = session.wait_for(
            driver.PROMPT, end, "shell prompt after umount"
        )

        print("nvme-smoke: exit", flush=True)
        session.send("exit", "exit")
        session.wait_for(MARKER_EXIT, position, "userland exit status line")
        check_msix(driver, session)
        if os.environ.get("IOMMU_DEV", "0") == "1":
            if session.text.find(b"kernel: iommu remap ok", 0) < 0:
                raise driver.Failure(
                    "IOMMU_DEV=1 but the kernel did not enable VT-d translation",
                    session.text,
                )

        driver.stop_qemu(proc)
        proc = None

        verify_image(driver, image)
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
        print("usage: python3 nvme-smoke.py [ESP_DIR]", file=sys.stderr)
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
            "nvme-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "nvme-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "nvme-smoke: FAILED: could not load interactive-smoke.py: "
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
        print("nvme-smoke: FAILED: {}".format(exc.message), file=sys.stderr)
        if exc.output:
            print("nvme-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("nvme-smoke: interrupted", file=sys.stderr)
        return 1

    print("nvme-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
