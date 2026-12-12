#!/usr/bin/env python3
"""VT-d interrupt-remapping and per-device-domain smoke over QEMU.

Boots the staged ESP with QEMU/OVMF twice against an Intel 82574L:

1. ``-device intel-iommu,intremap=on,caching-mode=on`` plus
   ``-netdev user,id=n0 -device e1000e,netdev=n0`` (no virtio-net). The kernel
   must log ``kernel: iommu remap ok``, ``kernel: iommu ir ok``,
   ``kernel: iommu domains=N`` with ``N > 0``, ``kernel: e1000e msix=1`` and
   ``kernel: e1000e irq=N`` with ``N > 0`` after the DHCP probe.
2. The same machine with ``-device intel-iommu,intremap=off``: the unit does
   not advertise ``ECAP.IR``, so translation and direct MSI-X must keep
   working and no ``kernel: iommu ir`` line may appear. (On current QEMU,
   plain ``intel-iommu`` defaults ``intremap`` to auto/on, so the off state
   must be requested explicitly.)

The serial session (QemuSession, ANSI filtering, deadline and cleanup) is
reused from interactive-smoke.py. Only the Python standard library is used.

Usage:
    python3 iommu-ir-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 120 seconds per boot (the script boots twice)
    ACCEL      default tcg
    SERIAL_LOG optional path for the intremap boot; when set, the boot
               without interrupt remapping is written to <SERIAL_LOG>.noir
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
DEFAULT_TIMEOUT = 120.0
DEFAULT_ACCEL = "tcg"

ACPI_TABLES = re.compile(rb"kernel: acpi tables=([0-9]+) dsdt=(yes|no) ssdt=([0-9]+)")
DMAR_UNITS = re.compile(rb"kernel: iommu dmar units=([0-9]+)")
DOMAINS = re.compile(rb"kernel: iommu domains=([0-9]+)")
DHCP_LEASE = re.compile(rb"kernel: dhcp lease ip=([0-9.]+) gw=([0-9.]+) dns=(\S+)")
MSIX_MARKER = b"kernel: e1000e msix=1"
IRQ_PATTERN = re.compile(rb"kernel: e1000e irq=([0-9]+)")
IR_OK = b"kernel: iommu ir ok"
IR_LINE = b"kernel: iommu ir "
REMAP_OK = b"kernel: iommu remap ok"
BOOT_OK = b"kernel: boot ok"

# Any of these means discovery, the IR path or the boot failed; the smoke must
# not accept a boot that only reached the prompt by accident.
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
    b"kernel: iommu ir error",
    b"kernel: iommu domain error",
    b"kernel: iommu domain cache error",
    b"kernel: e1000e error",
    b"kernel: e1000e msix error",
    b"kernel: e1000e msix ir error",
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
    """Require a complete boot and the absence of error lines."""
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
    if int(tables) == 0:
        raise failure_type("the ACPI inventory reported zero valid tables")
    return int(tables), dsdt, int(ssdt)


def check_vtd_base(raw, failure_type):
    """Require a parsed DMAR unit and enabled translation."""
    matches = DMAR_UNITS.findall(raw)
    if not matches:
        raise failure_type("missing 'kernel: iommu dmar units=N' line")
    units = int(matches[-1])
    if units == 0:
        raise failure_type("the DMAR table was parsed but contains no DRHD units")
    if REMAP_OK not in raw:
        raise failure_type("DMAR parsed but translation was not enabled")
    return units


def check_device_domains(raw, failure_type):
    """Require at least one private device domain."""
    matches = DOMAINS.findall(raw)
    if not matches:
        raise failure_type("missing 'kernel: iommu domains=N' line")
    domains = int(matches[-1])
    if domains == 0:
        raise failure_type(
            "no private VT-d domain was programmed for the e1000e"
        )
    return domains


def check_e1000e(raw, failure_type):
    """Require MSI-X, a delivered interrupt and a DHCP lease."""
    if MSIX_MARKER not in raw:
        raise failure_type("MSI-X was not enabled on the e1000e device")
    irq_matches = IRQ_PATTERN.findall(raw)
    if not irq_matches:
        raise failure_type("missing 'kernel: e1000e irq=N' line")
    irqs = int(irq_matches[-1])
    if irqs == 0:
        raise failure_type("the e1000e device did not deliver any MSI-X interrupt")
    lease = DHCP_LEASE.findall(raw)
    if not lease:
        raise failure_type("missing 'kernel: dhcp lease ...' line")
    return irqs, lease[-1][0]


def check_interrupt_remapping(raw, failure_type):
    """Require the interrupt-remapping OK line."""
    if IR_OK not in raw:
        raise failure_type(
            "ECAP.IR is set but 'kernel: iommu ir ok' is missing"
        )


def check_no_interrupt_remapping(raw, failure_type):
    """Reject any IR line when the unit does not advertise ECAP.IR."""
    if IR_LINE in raw:
        raise failure_type(
            "the kernel logged an interrupt-remapping line without intremap=on"
        )


def check_qemu_supports(qemu_path, failure_type):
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
            "QEMU has no intel-iommu device ({}); update QEMU".format(qemu_path)
        )
    if "e1000e" not in result.stdout:
        raise failure_type(
            "QEMU has no e1000e device ({}); update QEMU".format(qemu_path)
        )


def boot_once(
    esp,
    ovmf_code,
    ovmf_vars,
    qemu_path,
    accel,
    timeout,
    serial_path,
    iommu_device,
    interactive,
    label,
):
    """Boot the ESP once, wait for the shell prompt and return the raw serial."""
    vars_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        try:
            fd, vars_tmp = tempfile.mkstemp(prefix="kernel-iommu-ir-vars-", suffix=".fd")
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
            "-device",
            iommu_device,
            "-netdev",
            "user,id=n0",
            "-device",
            "e1000e,netdev=n0",
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]

        print(
            "iommu-ir-smoke: booting {} ({}) with {} (timeout {:g}s)".format(
                esp, label, accel, timeout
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
    check_qemu_supports(qemu_path, interactive.Failure)

    serial_paths = []
    temporary = []
    if serial_log is not None:
        serial_paths.append(serial_log)
        serial_paths.append(Path(str(serial_log) + ".noir"))
    else:
        for _ in range(2):
            fd, path = tempfile.mkstemp(prefix="kernel-iommu-ir-serial-", suffix=".log")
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
            "intel-iommu,intremap=on,caching-mode=on",
            interactive,
            "intremap=on",
        )
        check_common(raw, interactive.Failure)
        tables, dsdt, ssdt = check_inventory(raw, interactive.Failure)
        units = check_vtd_base(raw, interactive.Failure)
        domains = check_device_domains(raw, interactive.Failure)
        check_interrupt_remapping(raw, interactive.Failure)
        irqs, lease = check_e1000e(raw, interactive.Failure)
        print(
            "iommu-ir-smoke: intremap=on tables={} dsdt={} ssdt={} dmar={} "
            "domains={} msix=1 irq={} lease={}".format(
                tables,
                dsdt.decode("ascii", "replace"),
                ssdt,
                units,
                domains,
                irqs,
                lease.decode("ascii", "replace"),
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
            "intel-iommu,intremap=off",
            interactive,
            "intremap=off",
        )
        check_common(raw, interactive.Failure)
        tables, dsdt, ssdt = check_inventory(raw, interactive.Failure)
        units = check_vtd_base(raw, interactive.Failure)
        domains = check_device_domains(raw, interactive.Failure)
        check_no_interrupt_remapping(raw, interactive.Failure)
        irqs, lease = check_e1000e(raw, interactive.Failure)
        print(
            "iommu-ir-smoke: intremap=off tables={} dsdt={} ssdt={} dmar={} "
            "domains={} msix=1 irq={} lease={}".format(
                tables,
                dsdt.decode("ascii", "replace"),
                ssdt,
                units,
                domains,
                irqs,
                lease.decode("ascii", "replace"),
            ),
            flush=True,
        )
    finally:
        if serial_log is not None:
            for path in serial_paths:
                if path.exists():
                    print("iommu-ir-smoke: serial log: {}".format(path), flush=True)
        for path in temporary:
            try:
                os.unlink(path)
            except OSError:
                pass


def main(argv):
    if len(argv) > 2:
        print("usage: python3 iommu-ir-smoke.py [ESP_DIR]", file=sys.stderr)
        return 1

    try:
        interactive = load_interactive_smoke()
    except (RuntimeError, OSError) as exc:
        print("iommu-ir-smoke: FAILED: {}".format(exc), file=sys.stderr)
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
            "iommu-ir-smoke: invalid TIMEOUT: {}".format(os.environ.get("TIMEOUT")),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print("iommu-ir-smoke: TIMEOUT must be greater than zero", file=sys.stderr)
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
        print("iommu-ir-smoke: FAILED: {}".format(exc.message), file=sys.stderr)
        if exc.output:
            print("iommu-ir-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("iommu-ir-smoke: interrupted", file=sys.stderr)
        return 1

    print("iommu-ir-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
