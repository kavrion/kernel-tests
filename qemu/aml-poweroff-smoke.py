#!/usr/bin/env python3
"""AML `\\_S5` power-off smoke test (F5).

Boots the staged ESP with QEMU/OVMF, waits for the shell, runs ``poweroff`` and
requires the kernel to log ``kernel: acpi poweroff`` and QEMU to terminate.
The kernel must have parsed the DSDT/SSDT namespace and found ``\\_S5``
(``kernel: acpi aml objects=... s5=yes``).

Usage:
    python3 aml-poweroff-smoke.py [ESP_DIR]

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 60 seconds
    ACCEL      default tcg
    SERIAL_LOG optional raw serial log path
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

AML_MARKER = b"kernel: acpi aml objects="
S5_MARKER = b"s5=yes"
POWEROFF_MARKER = b"kernel: acpi poweroff"
FORBIDDEN = (
    b"kernel: panic",
    b"KERNEL PANIC",
    b"kernel: acpi poweroff error",
    b"poweroff: ",
)


def load_driver():
    path = Path(__file__).resolve().parent / "interactive-smoke.py"
    if not path.is_file():
        raise RuntimeError("interactive-smoke.py not found: {}".format(path))
    spec = importlib.util.spec_from_file_location("interactive_smoke", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def default_esp():
    return Path(__file__).resolve().parents[2] / "esp"


def run_smoke(esp):
    driver = load_driver()
    esp = Path(esp).resolve()
    ovmf_code = Path(os.environ.get("OVMF_CODE", DEFAULT_OVMF_CODE))
    ovmf_vars = Path(os.environ.get("OVMF_VARS", DEFAULT_OVMF_VARS))
    qemu_path = os.environ.get("QEMU", DEFAULT_QEMU)
    timeout = float(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
    accel = os.environ.get("ACCEL", DEFAULT_ACCEL)
    serial_log = os.environ.get("SERIAL_LOG")

    driver.require_file(esp / "EFI" / "BOOT" / "BOOTX64.EFI", "ESP")
    driver.require_file(ovmf_code, "OVMF code")
    driver.require_file(ovmf_vars, "OVMF vars")
    qemu = shutil.which(qemu_path) or (
        qemu_path if Path(qemu_path).is_file() else None
    )
    if qemu is None:
        raise RuntimeError("QEMU not found: {}".format(qemu_path))

    vars_tmp = tempfile.NamedTemporaryFile(prefix="aml-poweroff-vars-", delete=False)
    vars_tmp.close()
    shutil.copyfile(ovmf_vars, vars_tmp.name)
    serial_file = None
    session = None
    proc = None
    try:
        if serial_log:
            serial_file = open(serial_log, "wb")
        command = [
            qemu,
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
            "if=pflash,format=raw,file={}".format(vars_tmp.name),
            "-drive",
            "format=raw,file=fat:rw:{}".format(esp),
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]
        print(
            "aml-poweroff-smoke: booting {} with {} (timeout {:g}s)".format(
                esp, accel, timeout
            ),
            flush=True,
        )
        deadline = time.monotonic() + timeout
        proc = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
            shell=False,
            start_new_session=True,
        )
        session = driver.QemuSession(proc, deadline, serial_file)

        position = session.wait_for(driver.PROMPT, 0, "shell prompt")
        if session.text.find(AML_MARKER, 0) < 0:
            raise driver.Failure("missing AML namespace marker", session.text)
        if session.text.find(S5_MARKER, 0) < 0:
            raise driver.Failure("kernel did not parse \\_S5", session.text)

        print("aml-poweroff-smoke: poweroff", flush=True)
        session.send("poweroff", "poweroff")
        session.wait_for(POWEROFF_MARKER, position, "ACPI poweroff log")

        try:
            return_code = proc.wait(timeout=10)
        except subprocess.TimeoutExpired as exc:
            raise driver.Failure(
                "QEMU did not exit after ACPI poweroff", session.text
            ) from exc
        if return_code not in (0, 1):
            raise driver.Failure(
                "unexpected QEMU exit status {}".format(return_code), session.text
            )

        for marker in FORBIDDEN:
            index = session.text.find(marker, 0)
            if index >= 0:
                raise driver.Failure(
                    "forbidden marker {!r}".format(marker), session.text
                )
        print("aml-poweroff-smoke: OK", flush=True)
        return 0
    finally:
        if session is not None:
            session.close()
        driver.stop_qemu(proc)
        if serial_file is not None:
            try:
                serial_file.close()
            except OSError:
                pass
        try:
            os.unlink(vars_tmp.name)
        except OSError:
            pass


def main(argv):
    if len(argv) > 1:
        esp = Path(argv[1])
    else:
        esp = default_esp()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    try:
        return run_smoke(esp)
    except Exception as exc:
        print("aml-poweroff-smoke: error: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
