#!/usr/bin/env python3
"""Read-write ext4-over-virtio-blk smoke test.

Builds a real 16 MiB ext4 image with ``mkfs.ext4 -d`` containing
``hello.txt`` (``hello from ext4``), boots the staged ESP with QEMU/OVMF and
one legacy virtio-blk disk, and drives the guest shell:

    ext4rw   -> unmount the read-only boot mount, remount /mnt read-write,
                create/write/append/rename/unlink/rmdir/truncate/hardlink/
                symlink and verify the data through the VFS
    exit     -> kernel: userland exit status=0

After QEMU exits the image is inspected on the host with ``debugfs`` and
``e2fsck -fn``: the created files must survive, the removed names must be
gone, the hard link count must be two and the filesystem must stay clean.
The test is skipped with a warning when ``mkfs.ext4`` is not available and
the host-side checks are skipped when ``debugfs``/``e2fsck`` are missing.

The guest fixture is a static Rust binary (``userland/ext4rw.rs``) included in
the boot initramfs; the script rebuilds ``userland/build.sh`` when the
fixture is missing and copies a newer initramfs into the ESP.

Usage:
    python3 ext4-rw-smoke.py [ESP_DIR]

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
MARKER_OK = b"ext4rw: ok"
MARKER_STATUS = b"ext4rw: status=0"
MARKER_EXIT = b"kernel: userland exit status=0"

HELLO = b"hello from ext4\n"
RENAMED = b"kavrion rw smoke\nappended\n"
CHILD = b"truncated\n"
SYMLINK_TARGET = b"/mnt/renamed.txt"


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


def ensure_guest_fixture(driver, workspace, esp):
    """Build the userland fixture when needed and refresh the ESP initramfs."""
    userland = workspace / "repos" / "kernel-tests" / "userland"
    build = userland / "build.sh"
    fixture = userland / "build" / "ext4rw.elf"
    cpio = userland / "build" / "initramfs.cpio"

    if not fixture.is_file():
        if not build.is_file():
            raise driver.Failure(
                "no ext4rw fixture and no build script: {}".format(build)
            )
        print(
            "ext4-rw-smoke: building userland fixtures ({} missing)".format(
                fixture
            ),
            flush=True,
        )
        try:
            subprocess.run(
                ["bash", str(build)],
                cwd=str(userland),
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
        except OSError as exc:
            raise driver.Failure(
                "could not run {}: {}".format(build, exc)
            ) from exc
        except subprocess.CalledProcessError as exc:
            detail = (exc.stdout or "").strip().splitlines()[-10:]
            raise driver.Failure(
                "userland build failed with status {}{}".format(
                    exc.returncode,
                    ": " + " | ".join(detail) if detail else "",
                )
            ) from exc

    if not cpio.is_file():
        raise driver.Failure(
            "missing initramfs: {} (run userland/build.sh)".format(cpio)
        )

    esp_cpio = esp / "EFI" / "BOOT" / "initramfs.cpio"
    try:
        stale = (
            not esp_cpio.is_file()
            or cpio.stat().st_mtime > esp_cpio.stat().st_mtime
        )
    except OSError as exc:
        raise driver.Failure(
            "could not stat the ESP initramfs: {}".format(exc)
        ) from exc
    if stale:
        try:
            shutil.copyfile(cpio, esp_cpio)
        except OSError as exc:
            raise driver.Failure(
                "could not refresh {}: {}".format(esp_cpio, exc)
            ) from exc
        print(
            "ext4-rw-smoke: refreshed ESP initramfs from {}".format(cpio),
            flush=True,
        )


def debugfs_cat(driver, debugfs, image, path):
    """Return the exact contents of `path` from a stopped image."""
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


def debugfs_stat(driver, debugfs, image, path):
    """Return the `debugfs stat` text for `path` (empty when missing)."""
    try:
        result = subprocess.run(
            [debugfs, "-R", "stat {}".format(path), str(image)],
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except OSError as exc:
        raise driver.Failure(
            "could not run debugfs: {}".format(exc)
        ) from exc
    if result.returncode != 0:
        return ""
    return result.stdout.decode("utf-8", "replace")


def verify_image(driver, image):
    """Assert the guest mutations survived and the filesystem is clean."""
    debugfs = shutil.which("debugfs")
    fsck = shutil.which("e2fsck")

    if debugfs is None:
        print(
            "ext4-rw-smoke: host content checks skipped (debugfs not found)",
            flush=True,
        )
    else:
        checks = [
            ("/hello.txt", HELLO),
            ("/renamed.txt", RENAMED),
            ("/hard", RENAMED),
            ("/newdir/child.txt", CHILD),
        ]
        for path, expected in checks:
            actual = debugfs_cat(driver, debugfs, image, path)
            if actual != expected:
                raise driver.Failure(
                    "host check {} mismatch: expected {!r}, got {!r}".format(
                        path, expected, actual
                    )
                )
            print(
                "ext4-rw-smoke: image {} ok ({} bytes)".format(
                    path, len(actual)
                ),
                flush=True,
            )

        stat = debugfs_stat(driver, debugfs, image, "/renamed.txt")
        if "Links: 2" not in stat:
            raise driver.Failure(
                "host check /renamed.txt link count is not 2:\n{}".format(
                    stat
                )
            )
        print("ext4-rw-smoke: image /renamed.txt links=2 ok", flush=True)

        stat = debugfs_stat(driver, debugfs, image, "/link")
        if "renamed.txt" not in stat:
            raise driver.Failure(
                "host check /link symlink target missing:\n{}".format(stat)
            )
        print("ext4-rw-smoke: image /link symlink ok", flush=True)

        for path in ("/gone.txt", "/emptydir", "/new.txt"):
            if debugfs_stat(driver, debugfs, image, path).strip():
                raise driver.Failure(
                    "host check {} still exists after unlink/rmdir/rename".format(
                        path
                    )
                )
            print(
                "ext4-rw-smoke: image {} absent ok".format(path), flush=True
            )

    if fsck is None:
        print(
            "ext4-rw-smoke: e2fsck check skipped (e2fsck not found)",
            flush=True,
        )
    else:
        try:
            result = subprocess.run(
                [fsck, "-fn", str(image)],
                check=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
        except OSError as exc:
            raise driver.Failure(
                "could not run e2fsck: {}".format(exc)
            ) from exc
        if result.returncode != 0:
            raise driver.Failure(
                "e2fsck -fn reported status {}:\n{}".format(
                    result.returncode, (result.stdout or "").strip()
                )
            )
        print("ext4-rw-smoke: e2fsck -fn clean ok", flush=True)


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
            "ext4-rw-smoke: skipped (mkfs.ext4 not found; install e2fsprogs)",
            flush=True,
        )
        return

    qemu_path = shutil.which(qemu)
    if qemu_path is None:
        raise driver.Failure(
            "QEMU not found: {} (install qemu or set QEMU)".format(qemu)
        )

    ensure_guest_fixture(driver, workspace, esp)

    workdir = None
    vars_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        try:
            workdir = Path(
                tempfile.mkdtemp(prefix="kernel-ext4-rw-smoke-")
            )
        except OSError as exc:
            raise driver.Failure(
                "could not create temporary directory: {}".format(exc)
            ) from exc
        image = build_image(driver, mkfs, workdir)

        try:
            fd, vars_tmp = tempfile.mkstemp(
                prefix="kernel-ext4-rw-vars-", suffix=".fd"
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
            "ext4-rw-smoke: booting {} with {} (timeout {:g}s)".format(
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

        print("ext4-rw-smoke: waiting for kernel: ext4 mounted", flush=True)
        position = session.wait_for(
            MARKER_MOUNTED,
            0,
            "ext4 mounted mark ({!r})".format(MARKER_MOUNTED),
        )
        position = session.wait_for(
            driver.PROMPT, position, "shell prompt after ext4 mount"
        )

        print("ext4-rw-smoke: running ext4rw fixture", flush=True)
        session.send("ext4rw", "ext4rw fixture")
        position = session.wait_for(
            MARKER_OK, position, "fixture success line"
        )
        position = session.wait_for(
            MARKER_STATUS, position, "fixture exit status line"
        )
        position = session.wait_for(
            driver.PROMPT, position, "shell prompt after ext4rw"
        )

        print("ext4-rw-smoke: exit", flush=True)
        session.send("exit", "exit")
        session.wait_for(MARKER_EXIT, position, "userland exit status line")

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
        print("usage: python3 ext4-rw-smoke.py [ESP_DIR]", file=sys.stderr)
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
            "ext4-rw-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "ext4-rw-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "ext4-rw-smoke: FAILED: could not load interactive-smoke.py: "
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
        print("ext4-rw-smoke: FAILED: {}".format(exc.message), file=sys.stderr)
        if exc.output:
            print("ext4-rw-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("ext4-rw-smoke: interrupted", file=sys.stderr)
        return 1

    print("ext4-rw-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
