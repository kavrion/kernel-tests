#!/usr/bin/env python3
"""ACPI inventory and DMAR (VT-d) smoke over QEMU.

Boots the staged ESP with QEMU/OVMF twice:

1. ``-machine q35 -device intel-iommu``: the kernel must log the ACPI
   inventory (``kernel: acpi tables=N dsdt=yes|no ssdt=N``), a DMAR view with
   at least one DRHD (``kernel: iommu dmar units=N`` with ``N > 0``),
   ``kernel: boot ok`` and the userland prompt, without ``kernel: acpi error``
   or ``kernel: iommu error`` lines.
2. The same machine without ``intel-iommu``: the ACPI inventory must still be
   present and the DMAR line must be ``kernel: iommu dmar none`` or absent.

There are deliberately no NICs or disks beyond the ESP, so the only variable
between the two boots is the emulated IOMMU. The kernel only parses DMAR
(DRHD/RMRR/ATSR); it does not program the IOMMU, so this smoke proves
inventory, not DMA remapping.

The serial session (QemuSession, ANSI filtering, deadline and cleanup) is
reused from interactive-smoke.py. Only the Python standard library is used.

Usage:
    python3 iommu-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 90 seconds per boot (the script boots twice)
    ACCEL      default tcg
    SERIAL_LOG optional path for the intel-iommu boot; when set, the boot
               without the IOMMU is written to <SERIAL_LOG>.noiommu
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
DEFAULT_TIMEOUT = 90.0
DEFAULT_ACCEL = "tcg"

ACPI_TABLES = re.compile(rb"kernel: acpi tables=([0-9]+) dsdt=(yes|no) ssdt=([0-9]+)")
DMAR_UNITS = re.compile(rb"kernel: iommu dmar units=([0-9]+)")
DMAR_NONE = b"kernel: iommu dmar none"
REMAP_OK = b"kernel: iommu remap ok"
BOOT_OK = b"kernel: boot ok"

# Any of these means discovery or the boot path failed; the smoke must not
# accept a boot that only reached the prompt by accident.
ERROR_MARKERS = (
    b"kernel: boot error",
    b"kernel: panic",
    b"kernel: acpi error",
    b"kernel: acpi invalid",
    b"kernel: acpi rsdp error",
    b"kernel: acpi root",
    b"kernel: acpi no root table",
    b"kernel: iommu error",
    b"kernel: iommu remap error",
)


def load_interactive_smoke():
    """Load interactive-smoke.py to reuse its QemuSession and cleanup helpers."""
    path = Path(__file__).resolve().with_name("interactive-smoke.py")
    if not path.is_file():
        raise RuntimeError("interactive-smoke.py not found: {}".format(path))
    spec = importlib.util.spec_from_file_location("kernel_interactive_smoke", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load {}".format(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require_file(path, what, failure_type):
    if not path.is_file():
        raise failure_type("{} not found: {}".format(what, path))


def read_serial(path, failure_type):
    try:
        return Path(path).read_bytes()
    except OSError as exc:
        raise failure_type(
            "could not read the serial capture {}: {}".format(path, exc)
        ) from exc


def check_common(raw, failure_type):
    """Require a complete boot and the absence of discovery errors."""
    if BOOT_OK not in raw:
        raise failure_type("missing 'kernel: boot ok' line")
    if b"kernel> " not in raw:
        raise failure_type("missing the userland 'kernel> ' prompt")
    for marker in ERROR_MARKERS:
        if marker in raw:
            raise failure_type(
                "unexpected error line: {}".format(
                    marker.decode("ascii", "replace")
                )
            )


def check_inventory(raw, failure_type):
    """Require the ACPI inventory line and return (tables, dsdt, ssdt)."""
    matches = ACPI_TABLES.findall(raw)
    if not matches:
        raise failure_type(
            "missing 'kernel: acpi tables=N dsdt=yes|no ssdt=N' line"
        )
    tables, dsdt, ssdt = matches[-1]
    table_count = int(tables)
    if table_count == 0:
        raise failure_type(
            "the ACPI inventory reported zero valid tables"
        )
    return table_count, dsdt, ssdt


def check_iommu_present(raw, failure_type):
    """Require a parsed DMAR table with at least one DRHD."""
    if DMAR_NONE in raw:
        raise failure_type(
            "the kernel reported 'iommu dmar none' although intel-iommu is attached"
        )
    matches = DMAR_UNITS.findall(raw)
    if not matches:
        raise failure_type("missing 'kernel: iommu dmar units=N' line")
    units = int(matches[-1])
    if units == 0:
        raise failure_type(
            "the DMAR table was parsed but contains no DRHD units"
        )
    if REMAP_OK not in raw:
        raise failure_type(
            "intel-iommu is attached and DMAR parsed but translation was not enabled"
        )
    return units


def check_iommu_absent(raw, failure_type):
    """Accept 'dmar none' or no DMAR line; reject a phantom DRHD."""
    matches = DMAR_UNITS.findall(raw)
    if matches:
        raise failure_type(
            "a DMAR unit was detected without -device intel-iommu (units={})".format(
                matches[-1].decode("ascii", "replace")
            )
        )
    if REMAP_OK in raw:
        raise failure_type(
            "translation was enabled without a DMAR unit"
        )


def check_qemu_supports_iommu(qemu_path, failure_type):
    try:
        result = subprocess.run(
            [qemu_path, "-device", "help"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise failure_type(
            "could not list QEMU devices ({}): {}".format(qemu_path, exc)
        ) from exc
    if "intel-iommu" not in result.stdout:
        raise failure_type(
            "QEMU has no intel-iommu device ({}); update QEMU or skip IOMMU=1".format(
                qemu_path
            )
        )


def boot_once(
    esp,
    ovmf_code,
    ovmf_vars,
    qemu_path,
    accel,
    timeout,
    serial_path,
    with_iommu,
    interactive,
):
    """Boot the ESP once, wait for the shell prompt and return the raw serial."""
    vars_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        try:
            fd, vars_tmp = tempfile.mkstemp(prefix="kernel-iommu-vars-", suffix=".fd")
            os.close(fd)
            shutil.copyfile(ovmf_vars, vars_tmp)
        except OSError as exc:
            raise interactive.Failure(
                "could not prepare OVMF variables: {}".format(exc)
            ) from exc

        try:
            serial_file = open(serial_path, "wb")
        except OSError as exc:
            raise interactive.Failure(
                "could not open serial capture {}: {}".format(serial_path, exc)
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
        if with_iommu:
            command.extend(["-device", "intel-iommu"])

        print(
            "iommu-smoke: booting {} {} intel-iommu with {} (timeout {:g}s)".format(
                esp, "with" if with_iommu else "without", accel, timeout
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
        session.wait_for(interactive.PROMPT, 0, "shell prompt ('kernel> ')")
    finally:
        if session is not None:
            session.close()
        interactive.stop_qemu(proc)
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

    return read_serial(serial_path, interactive.Failure)


def run_smoke(
    esp,
    ovmf_code,
    ovmf_vars,
    qemu,
    accel,
    timeout,
    serial_log,
    interactive,
):
    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent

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

    require_file(ovmf_code, "OVMF_CODE", interactive.Failure)
    require_file(ovmf_vars, "OVMF_VARS", interactive.Failure)

    qemu_path = shutil.which(qemu)
    if qemu_path is None:
        raise interactive.Failure(
            "QEMU not found: {} (install qemu or set QEMU)".format(qemu)
        )
    check_qemu_supports_iommu(qemu_path, interactive.Failure)

    serial_paths = []
    temporary = []
    if serial_log is not None:
        serial_paths.append(serial_log)
        serial_paths.append(
            Path(str(serial_log) + ".noiommu")
        )
    else:
        for _ in range(2):
            fd, path = tempfile.mkstemp(prefix="kernel-iommu-serial-", suffix=".log")
            os.close(fd)
            temporary.append(Path(path))
            serial_paths.append(Path(path))

    try:
        raw = boot_once(
            esp,
            ovmf_code,
            ovmf_vars,
            qemu_path,
            accel,
            timeout,
            serial_paths[0],
            True,
            interactive,
        )
        check_common(raw, interactive.Failure)
        tables, dsdt, ssdt = check_inventory(raw, interactive.Failure)
        units = check_iommu_present(raw, interactive.Failure)
        print(
            "iommu-smoke: intel-iommu tables={} dsdt={} ssdt={} dmar units={}".format(
                tables,
                dsdt.decode("ascii", "replace"),
                int(ssdt),
                units,
            ),
            flush=True,
        )

        raw = boot_once(
            esp,
            ovmf_code,
            ovmf_vars,
            qemu_path,
            accel,
            timeout,
            serial_paths[1],
            False,
            interactive,
        )
        check_common(raw, interactive.Failure)
        tables, dsdt, ssdt = check_inventory(raw, interactive.Failure)
        check_iommu_absent(raw, interactive.Failure)
        print(
            "iommu-smoke: no-iommu tables={} dsdt={} ssdt={} dmar={}".format(
                tables,
                dsdt.decode("ascii", "replace"),
                int(ssdt),
                "none" if DMAR_NONE in raw else "absent",
            ),
            flush=True,
        )
    finally:
        if serial_log is not None:
            for path in serial_paths:
                if path.exists():
                    print("iommu-smoke: serial log: {}".format(path), flush=True)
        for path in temporary:
            try:
                os.unlink(path)
            except OSError:
                pass


def main(argv):
    if len(argv) > 2:
        print("usage: python3 iommu-smoke.py [ESP_DIR]", file=sys.stderr)
        return 1

    try:
        interactive = load_interactive_smoke()
    except (RuntimeError, OSError) as exc:
        print("iommu-smoke: FAILED: {}".format(exc), file=sys.stderr)
        return 1

    for signum in (signal.SIGTERM, signal.SIGHUP):
        try:
            signal.signal(signum, interactive.interrupt_on_signal)
        except (OSError, ValueError):
            pass

    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    esp = Path(argv[1]).expanduser() if len(argv) == 2 else workspace / "esp"

    ovmf_code = Path(os.environ.get("OVMF_CODE", DEFAULT_OVMF_CODE)).expanduser()
    ovmf_vars = Path(os.environ.get("OVMF_VARS", DEFAULT_OVMF_VARS)).expanduser()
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
            "iommu-smoke: invalid TIMEOUT: {}".format(os.environ.get("TIMEOUT")),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print("iommu-smoke: TIMEOUT must be greater than zero", file=sys.stderr)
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
        )
    except interactive.Failure as exc:
        print("iommu-smoke: FAILED: {}".format(exc.message), file=sys.stderr)
        if exc.output:
            print("iommu-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("iommu-smoke: interrupted", file=sys.stderr)
        return 1

    print("iommu-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
