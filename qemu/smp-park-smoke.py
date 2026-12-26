#!/usr/bin/env python3
"""AP-parking smoke test for the kernel over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF and `-smp N` (N=4 by default). The kernel
must report the MADT CPU count, park every AP except the boot processor
(`kernel: ap parked=N-1`) and keep booting into the userland shell. The test
then runs a few shell commands to prove the system is still alive and finally
exits through the normal PID 1 path.

This is the F5/ADR-0021 gate: with `-smp > 1`, firmware-started APs used to
keep stale page tables and corrupt kernel memory. The kernel now sends
INIT-SIPI-SIPI to each AP, puts it in `cli; hlt` with its own stack and checks
the parked counter before userland starts.

The QEMU/ANSI driver is reused from `interactive-smoke.py` via importlib; only
the Python standard library is used (no pexpect).

Usage:
    python3 smp-park-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    CPUS       default 4; total QEMU vCPUs (1..16) or a comma-separated list
    MEMORY     default 8G (the 1 GiB kernel heap needs a high load address)
    TIMEOUT    default 60 seconds per session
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
DEFAULT_CPUS = 4
DEFAULT_MEMORY = "8G"

# Keep in sync with kernel_core::arch::x86_64::smp::MAX_APS: the MADT
# copy keeps at most MAX_APS CPUs, BSP included.
MAX_APS = 16
MAX_CPUS = MAX_APS

KERNEL_PROMPT = b"kernel> "
EXIT_STATUS = b"kernel: userland exit status=0"
LS_MARKER = b"hello.txt"
CAT_MARKER = b"hello from tmpfs"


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


def run_smoke(
    driver,
    esp,
    ovmf_code,
    ovmf_vars,
    qemu,
    accel,
    cpus,
    memory,
    timeout,
    serial_log=None,
):
    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    expected = min(cpus - 1, MAX_APS)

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
                prefix="kernel-smp-park-vars-", suffix=".fd"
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
            memory,
            "-smp",
            str(cpus),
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
            "smp-park-smoke: booting {} with {} -smp {} -m {} "
            "(expect {} parked APs, timeout {:g}s)".format(
                esp, accel, cpus, memory, expected, timeout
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
        madt_marker = ("kernel: acpi madt cpus=%d" % cpus).encode("ascii")
        parked_marker = ("kernel: ap parked=%d\n" % expected).encode("ascii")
        position = session.wait_for(
            madt_marker,
            0,
            "MADT CPU count ('kernel: acpi madt cpus={}')".format(cpus),
        )
        position = session.wait_for(
            parked_marker,
            position,
            "parked AP count ('kernel: ap parked={}')".format(expected),
        )
        online_marker = ("kernel: ap online=%d\n" % expected).encode("ascii")
        position = session.wait_for(
            online_marker,
            position,
            "online AP count ('kernel: ap online={}')".format(expected),
        )
        if expected > 0:
            position = session.wait_for(
                b"kernel: ap ipi ok\n", position, "IPI self-test"
            )
            position = session.wait_for(
                b"kernel: tlb shootdown ok\n", position, "TLB shootdown self-test"
            )
        position = session.wait_for(
            KERNEL_PROMPT, position, "kernel prompt ('kernel> ')"
        )

        for marker in (
            b"kernel: ap error",
            b"kernel: ap timeout",
            b"kernel: ap ipi fail",
            b"kernel: tlb shootdown fail",
        ):
            if session.text.find(marker, 0) >= 0:
                raise driver.Failure(
                    "kernel reported {}".format(marker.decode("ascii")),
                    session.diagnostics(),
                )

        print("smp-park-smoke: ls", flush=True)
        session.send("ls", "command 'ls'")
        position = session.wait_for(
            LS_MARKER, position, "ls output ('hello.txt')"
        )

        print("smp-park-smoke: cat /hello.txt", flush=True)
        session.send("cat /hello.txt", "command 'cat /hello.txt'")
        position = session.wait_for(
            CAT_MARKER, position, "cat output ('hello from tmpfs')"
        )

        print("smp-park-smoke: exit", flush=True)
        session.send("exit", "command 'exit'")
        session.wait_for(
            EXIT_STATUS,
            position,
            "exit status line ('kernel: userland exit status=0')",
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
            "usage: python3 smp-park-smoke.py [ESP_DIR]", file=sys.stderr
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

    cpus_raw = os.environ.get("CPUS", str(DEFAULT_CPUS))
    cpus_values = []
    for item in cpus_raw.split(","):
        item = item.strip()
        if not item:
            continue
        try:
            cpus = int(item)
        except ValueError:
            print(
                "smp-park-smoke: invalid CPUS: {}".format(cpus_raw),
                file=sys.stderr,
            )
            return 1
        if cpus < 1 or cpus > MAX_CPUS:
            print(
                "smp-park-smoke: CPUS must be between 1 and {}".format(
                    MAX_CPUS
                ),
                file=sys.stderr,
            )
            return 1
        cpus_values.append(cpus)
    if not cpus_values:
        print(
            "smp-park-smoke: CPUS must contain at least one value",
            file=sys.stderr,
        )
        return 1
    memory = os.environ.get("MEMORY", DEFAULT_MEMORY)

    serial_log = None
    serial_log_env = os.environ.get("SERIAL_LOG")
    if serial_log_env:
        serial_log = Path(serial_log_env).expanduser()

    try:
        timeout = float(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
    except ValueError:
        print(
            "smp-park-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "smp-park-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "smp-park-smoke: FAILED: could not load interactive-smoke.py: "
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

    for cpus in cpus_values:
        log_for_run = serial_log
        if serial_log is not None and len(cpus_values) > 1:
            suffix = "".join(serial_log.suffixes)
            log_for_run = serial_log.with_name(
                "{}-{}{}".format(
                    serial_log.name[: -len(suffix)] if suffix else serial_log.name,
                    cpus,
                    suffix,
                )
            )
        try:
            run_smoke(
                driver,
                esp,
                ovmf_code,
                ovmf_vars,
                qemu,
                accel,
                cpus,
                memory,
                timeout,
                log_for_run,
            )
        except driver.Failure as exc:
            print(
                "smp-park-smoke: FAILED (CPUS={}): {}".format(
                    cpus, exc.message
                ),
                file=sys.stderr,
            )
            if exc.output:
                print("smp-park-smoke: last output:", file=sys.stderr)
                for line in exc.output:
                    print("  " + line, file=sys.stderr)
            return 1
        except KeyboardInterrupt:
            print("smp-park-smoke: interrupted", file=sys.stderr)
            return 1
        print("smp-park-smoke: OK (CPUS={})".format(cpus), flush=True)

    print("smp-park-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
