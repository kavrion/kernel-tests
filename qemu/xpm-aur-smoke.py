#!/usr/bin/env python3
"""xpm-aur binary smoke over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF and runs the guest script
``userland/xpm-aur.sh`` through BusyBox ash. The fixture is external and
untracked: ``cache/xpm/xpm-aur/bin/xpm-aur`` must hold the dynamically linked
PIE binary and its runtime libraries come from ``cache/xpm/xpm-local/lib`` or
``cache/xpm/bundle/lib`` when the ESP does not already stage them under
``/usr/opt/xpm/lib``. The binary, the missing libraries and the guest script
are injected into a temporary copy of the ESP initramfs because the kernel
executes userland only from the initramfs today; the tracked ESP is never
modified.

The guest sets ``LD_LIBRARY_PATH=/usr/opt/xpm/lib``, runs
``xpm-aur --version`` (must print ``xpm-aur 0.1.4``), runs ``xpm-aur --help``
(must exit 0) and prints ``XPM-AUR-VERSION=0``, ``XPM-AUR-HELP=0`` and
``XPM-AUR-SMOKE-DONE``. This is the tier-0 hermetic check: it proves dynamic
PIE loading and the ABI. Real AUR RPC calls and package builds are deferred to
a later tier.

The serial driver (QemuSession/AnsiFilter) is reused from
``interactive-smoke.py`` and the ESP copy plus newc CPIO injection helpers are
reused from ``xpm-net-smoke.py``/``gpg-smoke.py`` via importlib; only the
Python standard library is used.

Usage:
    python3 xpm-aur-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 240 seconds for the whole session
    ACCEL      default tcg
    SERIAL_LOG optional path for the raw serial stream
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
DEFAULT_TIMEOUT = 240.0
DEFAULT_ACCEL = "tcg"

GUEST_SCRIPT = "xpm-aur.sh"
GUEST_SCRIPT_CPIO = "usr/opt/xpm/" + GUEST_SCRIPT
BINARY_CPIO = "usr/opt/xpm/bin/xpm-aur"
LIB_CPIO_PREFIX = "usr/opt/xpm/lib/"
REQUIRED_LIBS = ("liblzma.so.5", "libgcc_s.so.1")
LOADER_NAMES = ("lib64/ld-linux-x86-64.so.2", "lib/ld-linux-x86-64.so.2")
LIBC_CPIO = "usr/lib/libc.so.6"
XPM_AUR_VERSION = b"xpm-aur 0.1.4"

VERSION_OK = b"XPM-AUR-VERSION=0"
HELP_OK = b"XPM-AUR-HELP=0"
DONE = b"XPM-AUR-SMOKE-DONE"


def load_module(path, name):
    """Load a sibling Python file as a module via importlib."""
    if not path.is_file():
        raise RuntimeError("{} not found: {}".format(path.name, path))
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load {}".format(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_interactive_smoke():
    """Load interactive-smoke.py to reuse QemuSession and cleanup helpers."""
    path = Path(__file__).resolve().with_name("interactive-smoke.py")
    return load_module(path, "kernel_interactive_smoke")


def load_xpm_net_smoke():
    """Load xpm-net-smoke.py to reuse the cpio parsing helpers."""
    path = Path(__file__).resolve().with_name("xpm-net-smoke.py")
    return load_module(path, "kernel_xpm_net_smoke")


def load_gpg_smoke():
    """Load gpg-smoke.py to reuse the cpio directory helper."""
    path = Path(__file__).resolve().with_name("gpg-smoke.py")
    return load_module(path, "kernel_gpg_smoke")


def find_lib_source(cache_dir):
    """Return the first lib directory that provides every required library."""
    for candidate in (
        cache_dir / "xpm-local" / "lib",
        cache_dir / "bundle" / "lib",
    ):
        if all((candidate / name).is_file() for name in REQUIRED_LIBS):
            return candidate
    return None


def cpio_names(archive_path, xpm_net):
    """Return the set of file names stored in a newc initramfs."""
    data = archive_path.read_bytes()
    records, _, _ = xpm_net._split_cpio(
        data, "__xpm_aur_sentinel_not_present__"
    )
    names = set()
    for record in records:
        try:
            namesize = int(record[94:102], 16)
        except ValueError as exc:
            raise xpm_net.CpioError("bad cpio name size") from exc
        if namesize < 2 or record[110 + namesize - 1 : 110 + namesize] != b"\0":
            raise xpm_net.CpioError("unterminated cpio name")
        try:
            name = record[110 : 110 + namesize - 1].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise xpm_net.CpioError("non-UTF-8 cpio name") from exc
        names.add(name)
    return names


def stage_esp(esp, work_dir, script, binary, lib_source, failure_type):
    """Copy the ESP and inject xpm-aur, its libraries and the guest script.

    The tracked ESP is never touched. Libraries already staged in the
    initramfs are kept; missing ones are copied from the external cache.
    """
    xpm_net = load_xpm_net_smoke()
    gpg = load_gpg_smoke()
    if not script.is_file():
        raise failure_type("guest script not found: {}".format(script))
    try:
        binary_payload = binary.read_bytes()
    except OSError as exc:
        raise failure_type(
            "could not read xpm-aur binary {}: {}".format(binary, exc)
        ) from exc
    temp_esp = work_dir / "esp"
    try:
        shutil.copytree(esp, temp_esp, symlinks=True)
    except OSError as exc:
        raise failure_type(
            "could not copy ESP to {}: {}".format(temp_esp, exc)
        ) from exc
    initramfs = temp_esp / "EFI" / "BOOT" / "initramfs.cpio"
    if not initramfs.is_file():
        raise failure_type(
            "ESP has no EFI/BOOT/initramfs.cpio: {}".format(initramfs)
        )
    try:
        names = cpio_names(initramfs, xpm_net)
    except (OSError, xpm_net.CpioError) as exc:
        raise failure_type(
            "could not inspect the initramfs: {}".format(exc)
        ) from exc
    entries = [
        (GUEST_SCRIPT_CPIO, script.read_bytes()),
        (BINARY_CPIO, binary_payload),
    ]
    staged_libs = []
    for name in REQUIRED_LIBS:
        cpio_name = LIB_CPIO_PREFIX + name
        if cpio_name in names:
            continue
        source = lib_source / name
        try:
            payload = source.read_bytes()
        except OSError as exc:
            raise failure_type(
                "could not read xpm runtime library {}: {}".format(
                    source, exc
                )
            ) from exc
        entries.append((cpio_name, payload))
        staged_libs.append(name)
    try:
        for name, payload in entries:
            xpm_net.inject_cpio_file(initramfs, name, payload)
    except (OSError, xpm_net.CpioError) as exc:
        raise failure_type(
            "could not stage files in the initramfs: {}".format(exc)
        ) from exc
    try:
        names = cpio_names(initramfs, xpm_net)
    except (OSError, xpm_net.CpioError) as exc:
        raise failure_type(
            "could not inspect the staged initramfs: {}".format(exc)
        ) from exc
    directories = [
        directory
        for directory in ("usr/opt/xpm", "usr/opt/xpm/bin", "usr/opt/xpm/lib")
        if directory not in names
    ]
    if directories:
        gpg.append_cpio_directories(initramfs, directories, failure_type)
    if not any(name in names for name in LOADER_NAMES):
        raise failure_type(
            "ESP initramfs has no ld-linux-x86-64.so.2 (rebuild the image "
            "with cache/rootfs)"
        )
    if LIBC_CPIO not in names:
        raise failure_type(
            "ESP initramfs has no {} (rebuild the image with "
            "cache/rootfs)".format(LIBC_CPIO)
        )
    return temp_esp, len(entries), staged_libs


def run_smoke(
    esp,
    ovmf_code,
    ovmf_vars,
    qemu,
    accel,
    timeout,
    serial_log,
    interactive,
    binary,
    lib_source,
):
    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    guest_script = script_dir.parent / "userland" / GUEST_SCRIPT

    if not esp.is_dir():
        raise interactive.Failure(
            "ESP directory not found: {} (run 'cargo xtask image' from {})".format(
                esp, workspace
            )
        )
    boot_efi = esp / "EFI" / "BOOT" / "BOOTX64.EFI"
    if not boot_efi.is_file():
        raise interactive.Failure(
            "ESP has no EFI/BOOT/BOOTX64.EFI: {} "
            "(run 'cargo xtask image' from {})".format(esp, workspace)
        )
    initramfs = esp / "EFI" / "BOOT" / "initramfs.cpio"
    if not initramfs.is_file():
        raise interactive.Failure(
            "ESP has no EFI/BOOT/initramfs.cpio: {} "
            "(run 'cargo xtask image' from {})".format(esp, workspace)
        )

    interactive.require_file(ovmf_code, "OVMF_CODE")
    interactive.require_file(ovmf_vars, "OVMF_VARS")

    qemu_path = shutil.which(qemu)
    if qemu_path is None:
        raise interactive.Failure(
            "QEMU not found: {} (install qemu or set QEMU)".format(qemu)
        )

    work_dir = None
    proc = None
    session = None
    serial_file = None
    try:
        try:
            work_dir = Path(tempfile.mkdtemp(prefix="kernel-xpm-aur-"))
        except OSError as exc:
            raise interactive.Failure(
                "could not create temporary directory: {}".format(exc)
            ) from exc

        temp_esp, count, staged_libs = stage_esp(
            esp,
            work_dir,
            guest_script,
            binary,
            lib_source,
            interactive.Failure,
        )
        print(
            "xpm-aur-smoke: staged xpm-aur ({} bytes), {} initramfs "
            "entry(ies), libraries from {} in a temporary ESP".format(
                binary.stat().st_size, count, lib_source
            ),
            flush=True,
        )
        if staged_libs:
            print(
                "xpm-aur-smoke: added runtime libraries {}".format(
                    ", ".join(staged_libs)
                ),
                flush=True,
            )

        vars_tmp = work_dir / "vars.fd"
        try:
            shutil.copyfile(ovmf_vars, vars_tmp)
        except OSError as exc:
            raise interactive.Failure(
                "could not prepare OVMF variables: {}".format(exc)
            ) from exc

        if serial_log is not None:
            try:
                serial_file = open(serial_log, "wb")
            except OSError as exc:
                raise interactive.Failure(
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
            "format=raw,file=fat:rw:{}".format(temp_esp),
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]

        print(
            "xpm-aur-smoke: booting {} with {} (timeout {:g}s)".format(
                temp_esp, accel, timeout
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
            raise interactive.Failure(
                "could not start QEMU ({}): {}".format(qemu_path, exc)
            ) from exc

        session = interactive.QemuSession(proc, deadline, serial_file)
        serial_file = None
        position = session.wait_for(
            interactive.PROMPT, 0, "shell prompt ('kernel> ')"
        )

        print(
            "xpm-aur-smoke: bb sh /usr/opt/xpm/" + GUEST_SCRIPT,
            flush=True,
        )
        session.send(
            "bb sh /usr/opt/xpm/" + GUEST_SCRIPT,
            "guest xpm-aur binary smoke",
        )
        session.wait_for(DONE, position, "xpm-aur smoke done marker")

        text = session.text
        for marker, description in (
            (XPM_AUR_VERSION, "xpm-aur --version banner"),
            (VERSION_OK, "xpm-aur --version exit"),
            (HELP_OK, "xpm-aur --help exit"),
            (DONE, "smoke done marker"),
        ):
            if text.find(marker, 0) < 0:
                raise interactive.Failure(
                    "missing {} ({!r})".format(description, marker),
                    text.tail_lines(40),
                )
            print(
                "xpm-aur-smoke: {} OK".format(description), flush=True
            )
    finally:
        if session is not None:
            session.close()
        interactive.stop_qemu(proc)
        if serial_file is not None:
            try:
                serial_file.close()
            except OSError:
                pass
        if work_dir is not None:
            shutil.rmtree(work_dir, ignore_errors=True)


def main(argv):
    if len(argv) > 2:
        print(
            "usage: python3 xpm-aur-smoke.py [ESP_DIR]", file=sys.stderr
        )
        return 2

    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    cache_dir = workspace / "cache" / "xpm"
    binary = cache_dir / "xpm-aur" / "bin" / "xpm-aur"
    busybox = script_dir.parent / "userland" / "build" / "busybox"

    if not binary.is_file():
        print(
            "xpm-aur-smoke: skipped "
            "(cache/xpm/xpm-aur/bin/xpm-aur missing)",
            flush=True,
        )
        return 0
    lib_source = find_lib_source(cache_dir)
    if lib_source is None:
        print(
            "xpm-aur-smoke: skipped (runtime libraries {} missing from "
            "cache/xpm/xpm-local/lib and cache/xpm/bundle/lib)".format(
                ", ".join(REQUIRED_LIBS)
            ),
            flush=True,
        )
        return 0
    if not busybox.is_file():
        print(
            "xpm-aur-smoke: skipped (busybox fixture missing)", flush=True
        )
        return 0

    try:
        interactive = load_interactive_smoke()
    except (RuntimeError, OSError) as exc:
        print("xpm-aur-smoke: FAILED: {}".format(exc), file=sys.stderr)
        return 1

    for signum in (signal.SIGTERM, signal.SIGHUP):
        try:
            signal.signal(signum, interactive.interrupt_on_signal)
        except (OSError, ValueError):
            pass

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
            "xpm-aur-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "xpm-aur-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        run_smoke(
            esp,
            ovmf_code,
            ovmf_vars,
            qemu,
            accel,
            timeout,
            serial_log,
            interactive,
            binary,
            lib_source,
        )
    except interactive.Failure as exc:
        print(
            "xpm-aur-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("xpm-aur-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("xpm-aur-smoke: interrupted", file=sys.stderr)
        return 1

    print("xpm-aur-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
