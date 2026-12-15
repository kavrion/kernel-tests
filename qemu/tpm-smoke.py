#!/usr/bin/env python3
"""TPM 2.0 CRB firmware and kernel-driver smoke with swtpm.

Boots [ESP_DIR] with QEMU/OVMF and swtpm attached via `tpmdev emulator` +
`tpm-crb`. Verifies and reports:

  1. No boot regression with the TPM present (kernel banner + userland).
  2. Firmware exposes ACPI TPM2 with the CRB start method and control area;
     the table is read from guest physical memory via QMP `pmemsave`, not
     from the kernel.
  3. OVMF drives the TPM: swtpm logs show TPM2 commands including PCR_Extend
     and leave a non-empty state file.
  4. The kernel parses ACPI TPM2, probes CRB (`kernel: tpm2 ready`), reads
     PCR 16 and extends PCR 16 with a boot artifact (`kernel: tpm2 pcr16
     extend ok`), publishes `/sys/class/tpm/tpm0` (`10:224`, version 2) and
     registers `/dev/tpm0`. Missing kernel driver evidence fails the smoke.

Usage: python3 tpm-smoke.py [ESP_DIR]

Environment: OVMF_CODE, OVMF_VARS, QEMU, SWTPM, ACCEL, TIMEOUT (90),
TPM_WORK_DIR (<workspace>/cache/sb), TPM_STATE_DIR (<TPM_WORK_DIR>/tpm-state),
TPM_LOG_DIR (<TPM_WORK_DIR>/logs), TPM_KEEP (0/1), TPM_STRICT (0/1).
Missing prerequisites (qemu, swtpm, OVMF) skip with exit 0 (TPM_STRICT=1 exits
2); missing ESP or a failed firmware/TPM check exits 1.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_OVMF_CODE = "/usr/share/edk2/x64/OVMF_CODE.4m.fd"
DEFAULT_OVMF_VARS = "/usr/share/edk2/x64/OVMF_VARS.4m.fd"
DEFAULT_QEMU = "qemu-system-x86_64"
DEFAULT_SWTPM = "swtpm"
DEFAULT_TIMEOUT = 90.0
PROMPT = b"kernel> "
BOOT_MARKERS = (
    b"kernel-uefi: start",
    b"kernel: boot ok",
    b"kernel: arch ok",
    b"kernel: syscall ok",
    b"kernel: paging active",
    b"kernel: processes ok",
    b"kernel: entering userland",
)
BOOT_FAILURES = (
    b"kernel: boot error",
    b"kernel-uefi: panic",
    b"kernel: acpi error",
    b"kernel: timer error",
    b"kernel: tpm2 error",
)
TPM2_START_METHOD_CRB = 7
TPM2_START_METHOD_NAMES = {
    2: "ACPI start method",
    6: "memory mapped (TIS)",
    7: "CRB command buffer",
    8: "command buffer with ACPI start method",
    11: "ARM SMC",
    13: "Pluton",
    15: "CRB with ARM FFA",
}


class Skip(Exception):
    """Missing optional prerequisite; reported as SKIP (or failure in strict)."""


class Failure(Exception):
    """The smoke ran and a required behavior failed."""


def load_interactive():
    path = Path(__file__).resolve().with_name("interactive-smoke.py")
    if not path.is_file():
        raise Failure("interactive-smoke.py not found next to tpm-smoke.py")
    spec = importlib.util.spec_from_file_location("kavrion_interactive_smoke", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class QmpClient:
    """Minimal QMP client over a Unix socket (stdlib only)."""

    def __init__(self, path: Path, timeout: float = 5.0):
        deadline = time.monotonic() + timeout
        last_error: OSError | None = None
        while time.monotonic() < deadline:
            if path.exists():
                try:
                    self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    self.sock.settimeout(2.0)
                    self.sock.connect(str(path))
                    self.file = self.sock.makefile("rwb", buffering=0)
                    break
                except OSError as exc:
                    last_error = exc
                    try:
                        self.sock.close()
                    except OSError:
                        pass
            time.sleep(0.05)
        else:
            raise Failure("could not connect to QMP monitor {}: {}".format(path, last_error))
        greeting = self._read_json()
        if "QMP" not in greeting:
            raise Failure("unexpected QMP greeting: {}".format(greeting))
        self.command("qmp_capabilities")

    def _read_json(self) -> dict:
        line = self.file.readline()
        if not line:
            raise Failure("QMP connection closed")
        try:
            return json.loads(line)
        except json.JSONDecodeError as exc:
            raise Failure("invalid QMP JSON: {}".format(exc)) from exc

    def command(self, execute: str, arguments: dict | None = None) -> dict:
        payload = {"execute": execute}
        if arguments:
            payload["arguments"] = arguments
        payload["id"] = "tpm-smoke"
        self.file.write(json.dumps(payload).encode("ascii") + b"\n")
        while True:
            message = self._read_json()
            if "event" in message:
                continue
            if "error" in message:
                raise Failure(
                    "QMP {} failed: {}".format(execute, message["error"])
                )
            if "return" in message:
                return message
            if message.get("id") == "tpm-smoke":
                return message

    def pmemsave(self, address: int, size: int, path: Path) -> bytes:
        command = 'pmemsave 0x{:x} 0x{:x} "{}"'.format(address, size, path)
        self.command("human-monitor-command", {"command-line": command})
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise Failure("pmemsave did not create {}: {}".format(path, exc)) from exc
        if len(data) != size:
            raise Failure("pmemsave returned {} bytes, expected {}".format(len(data), size))
        return data

    def quit(self) -> None:
        try:
            payload = {"execute": "quit", "id": "tpm-smoke"}
            self.file.write(json.dumps(payload).encode("ascii") + b"\n")
        except OSError:
            pass

    def close(self) -> None:
        for handle in (getattr(self, "file", None), getattr(self, "sock", None)):
            if handle is None:
                continue
            try:
                handle.close()
            except OSError:
                pass


def stop_process(proc: subprocess.Popen[bytes] | None) -> None:
    if proc is None:
        return
    if proc.poll() is None:
        try:
            proc.terminate()
        except OSError:
            pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
            except OSError:
                pass
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
    for stream in (proc.stdout, proc.stderr, proc.stdin):
        if stream is not None:
            try:
                stream.close()
            except OSError:
                pass


def parse_acpi_tables(qmp: QmpClient, rsdp_address: int, dump_dir: Path) -> tuple[list[str], dict]:
    rsdp = qmp.pmemsave(rsdp_address, 64, dump_dir / "rsdp.bin")
    if rsdp[:8] != b"RSD PTR ":
        raise Failure("guest RSDP signature mismatch at {:#x}".format(rsdp_address))
    revision = rsdp[15]
    if revision >= 2 and len(rsdp) >= 36:
        root_address = struct.unpack_from("<Q", rsdp, 24)[0]
        entry_size = 8
        root_sig = b"XSDT"
    else:
        root_address = struct.unpack_from("<I", rsdp, 20)[0]
        entry_size = 4
        root_sig = b"RSDT"
    root_header = qmp.pmemsave(root_address, 36, dump_dir / "root-header.bin")
    if root_header[:4] != root_sig:
        raise Failure(
            "{} signature mismatch at {:#x}: {!r}".format(
                root_sig.decode(), root_address, root_header[:4]
            )
        )
    root_length = struct.unpack_from("<I", root_header, 4)[0]
    if root_length < 36 or root_length > (1 << 20):
        raise Failure("invalid {} length {}".format(root_sig.decode(), root_length))
    root = qmp.pmemsave(root_address, root_length, dump_dir / "root.bin")
    if (root_length - 36) % entry_size != 0:
        raise Failure("{} entry table is not aligned".format(root_sig.decode()))
    addresses = [
        struct.unpack_from("<Q" if entry_size == 8 else "<I", root, offset)[0]
        for offset in range(36, root_length, entry_size)
    ]
    signatures: list[str] = []
    tpm2: dict = {}
    for address in addresses:
        header = qmp.pmemsave(address, 36, dump_dir / ("hdr-{:x}.bin".format(address)))
        signature = header[:4].decode("ascii", "replace")
        length = struct.unpack_from("<I", header, 4)[0]
        signatures.append(signature)
        if signature == "TPM2":
            if length < 52 or length > 4096:
                raise Failure("invalid TPM2 table length {}".format(length))
            table = qmp.pmemsave(address, length, dump_dir / "tpm2.bin")
            platform_class, _reserved, control, start_method = struct.unpack_from(
                "<HHQI", table, 36
            )
            tpm2 = {
                "address": address,
                "length": length,
                "revision": table[8],
                "platform_class": platform_class,
                "control_address": control,
                "start_method": start_method,
            }
            if length >= 76:
                min_log_length, log_address = struct.unpack_from("<IQ", table, 64)
                tpm2["min_log_length"] = min_log_length
                tpm2["log_address"] = log_address
    return signatures, tpm2


def parse_swtpm_log(path: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    pattern = re.compile(r"IsEnEnabled\(0x[0-9a-fA-F]+ = '([^']+)'\)")
    if not path.is_file():
        return counts
    text = path.read_text(errors="replace")
    for match in pattern.finditer(text):
        name = match.group(1)
        counts[name] = counts.get(name, 0) + 1
    return counts


def main(argv: list[str]) -> int:
    if len(argv) > 2:
        print("usage: python3 tpm-smoke.py [ESP_DIR]", file=sys.stderr)
        return 1
    if len(argv) == 2 and argv[1] in ("-h", "--help"):
        print(__doc__)
        return 0
    for signum in (signal.SIGTERM, signal.SIGHUP):
        try:
            signal.signal(signum, lambda *_: sys.exit(130))
        except (OSError, ValueError):
            pass

    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    esp = Path(argv[1]).expanduser() if len(argv) == 2 else workspace / "esp"
    strict = os.environ.get("TPM_STRICT", "0") == "1"

    try:
        if not esp.is_dir():
            raise Failure(
                "ESP directory not found: {} (run 'cargo xtask image' from {})".format(
                    esp, workspace
                )
            )
        boot_efi = esp / "EFI" / "BOOT" / "BOOTX64.EFI"
        if not boot_efi.is_file():
            raise Failure(
                "ESP has no EFI/BOOT/BOOTX64.EFI: {}".format(boot_efi)
            )

        ovmf_code = Path(os.environ.get("OVMF_CODE", DEFAULT_OVMF_CODE)).expanduser()
        ovmf_vars = Path(os.environ.get("OVMF_VARS", DEFAULT_OVMF_VARS)).expanduser()
        missing = [
            str(p) for p in (ovmf_code, ovmf_vars) if not p.is_file()
        ]
        if missing:
            raise Skip(
                "missing OVMF firmware: {} (install edk2-ovmf or set OVMF_CODE/OVMF_VARS)".format(
                    ", ".join(missing)
                )
            )
        qemu_name = os.environ.get("QEMU", DEFAULT_QEMU)
        qemu = shutil.which(qemu_name)
        if qemu is None:
            raise Skip("QEMU not found: {} (set QEMU)".format(qemu_name))
        swtpm_name = os.environ.get("SWTPM", DEFAULT_SWTPM)
        swtpm = shutil.which(swtpm_name)
        if swtpm is None:
            raise Skip(
                "swtpm not found: {} (install swtpm and set SWTPM)".format(
                    swtpm_name
                )
            )

        interactive = load_interactive()
        QemuSession = interactive.QemuSession
        InteractiveFailure = interactive.Failure

        accel = os.environ.get("ACCEL", "tcg")
        timeout = float(os.environ.get("TIMEOUT", str(DEFAULT_TIMEOUT)))
        work_root = Path(
            os.environ.get("TPM_WORK_DIR", str(workspace / "cache" / "sb"))
        ).expanduser()
        log_dir = Path(os.environ.get("TPM_LOG_DIR", str(work_root / "logs"))).expanduser()
        state_dir = Path(
            os.environ.get("TPM_STATE_DIR", str(work_root / "tpm-state"))
        ).expanduser()
        work_root.mkdir(parents=True, exist_ok=True)
        log_dir.mkdir(parents=True, exist_ok=True)
        if state_dir.exists():
            shutil.rmtree(state_dir)
        state_dir.mkdir(parents=True, mode=0o700)

        work = Path(tempfile.mkdtemp(prefix="tpm-run-", dir=str(work_root)))
        keep = os.environ.get("TPM_KEEP", "0") == "1"
        swtpm_sock = work / "swtpm.sock"
        qmp_sock = work / "qmp.sock"
        swtpm_log = log_dir / "tpm-swtpm.log"
        boot_log = log_dir / "tpm-boot.log"
        acpi_log = log_dir / "tpm-acpi.txt"
        vars_copy = work / "OVMF_VARS.fd"
        shutil.copyfile(ovmf_vars, vars_copy)
        swtpm_log.write_bytes(b"")
        boot_log.write_bytes(b"")

        swtpm_proc: subprocess.Popen[bytes] | None = None
        qemu_proc: subprocess.Popen[bytes] | None = None
        session = None
        qmp: QmpClient | None = None
        serial_file = None
        try:
            swtpm_proc = subprocess.Popen(
                [
                    swtpm,
                    "socket",
                    "--tpm2",
                    "--tpmstate",
                    "dir={}".format(state_dir),
                    "--ctrl",
                    "type=unixio,path={}".format(swtpm_sock),
                    "--flags",
                    "not-need-init,startup-clear",
                    "--log",
                    "file={},level=20".format(swtpm_log),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                shell=False,
                start_new_session=True,
            )
            wait_deadline = time.monotonic() + 5.0
            while time.monotonic() < wait_deadline:
                if swtpm_sock.exists():
                    break
                if swtpm_proc.poll() is not None:
                    err = (
                        swtpm_proc.stderr.read().decode("utf-8", "replace")
                        if swtpm_proc.stderr
                        else ""
                    )
                    raise Failure("swtpm exited early: {}".format(err.strip()))
                time.sleep(0.05)
            else:
                raise Failure("swtpm did not create {}".format(swtpm_sock))

            qemu_command = [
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
                "if=pflash,format=raw,file={}".format(vars_copy),
                "-drive",
                "format=raw,file=fat:rw:{}".format(esp),
                "-chardev",
                "socket,id=chrtpm,path={}".format(swtpm_sock),
                "-tpmdev",
                "emulator,id=tpm0,chardev=chrtpm",
                "-device",
                "tpm-crb,tpmdev=tpm0",
                "-qmp",
                "unix:{},server=on,wait=off".format(qmp_sock),
                "-serial",
                "stdio",
                "-display",
                "none",
                "-no-reboot",
            ]
            deadline = time.monotonic() + timeout
            try:
                qemu_proc = subprocess.Popen(
                    qemu_command,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    bufsize=0,
                    shell=False,
                    start_new_session=True,
                )
            except OSError as exc:
                raise Failure("could not start QEMU: {}".format(exc)) from exc
            serial_file = open(boot_log, "wb")
            session = QemuSession(qemu_proc, deadline, serial_file)
            serial_file = None
            started = time.monotonic()
            try:
                position = session.wait_for(
                    PROMPT, 0, "shell prompt ('kernel> ')"
                )
            except InteractiveFailure as exc:
                raise Failure(
                    "boot did not reach userland: {}\n{}".format(
                        exc.message, "\n".join(exc.output)
                    )
                ) from exc
            boot_elapsed = time.monotonic() - started
            raw_boot = bytes(session.raw)
            missing_markers = [m for m in BOOT_MARKERS if m not in raw_boot]
            failures = [m for m in BOOT_FAILURES if m in raw_boot]
            if missing_markers or failures:
                raise Failure(
                    "boot regression with TPM attached (missing={} failures={}); "
                    "log: {}".format(
                        [m.decode() for m in missing_markers], [m.decode() for m in failures], boot_log
                    )
                )
            print(
                "tpm-smoke: boot: OK ({:.2f}s; kernel-uefi start, kernel boot ok, "
                "userland prompt)".format(boot_elapsed),
                flush=True,
            )

            def send_capture(command: str, text: str) -> tuple[int, str]:
                nonlocal position
                assert session is not None
                try:
                    session.send(
                        command, "command {!r}".format(command)
                    )
                    end = session.wait_for(
                        PROMPT,
                        position,
                        "shell prompt after {!r}".format(command),
                    )
                except InteractiveFailure as exc:
                    raise Failure(
                        "command {!r} failed: {}\n{}".format(
                            command, exc.message, "\n".join(exc.output)
                        )
                    ) from exc
                segment = bytes(session.text._text[position:end]).decode(
                    "utf-8", "replace"
                )
                position = end
                return end, segment

            _, _ = send_capture("bb mkdir -p /sys", "create /sys")
            _, mount_out = send_capture(
                "mount sysfs /sys sysfs", "mount sysfs"
            )
            if "mount: status=0" not in mount_out:
                raise Failure(
                    "could not mount sysfs in guest: {!r}".format(mount_out.strip().strip('"'))
                )
            _, class_out = send_capture("bb ls /sys/class", "list /sys/class")
            entries = []
            for line in class_out.splitlines():
                if "bb ls /sys/class" in line:
                    continue
                for token in line.split():
                    if token in (
                        "tty",
                        "block",
                        "net",
                        "input",
                        "tpm",
                        "tpm0",
                    ):
                        entries.append(token)
            entries = sorted(set(entries))
            _, tpm_class_out = send_capture(
                "bb ls /sys/class/tpm", "list /sys/class/tpm"
            )
            _, dev_out = send_capture("bb ls /dev", "list /dev")
            _, tpm_dev_out = send_capture(
                "bb cat /sys/class/tpm/tpm0/dev", "read tpm0 dev"
            )
            _, tpm_ver_out = send_capture(
                "bb cat /sys/class/tpm/tpm0/tpm_version_major",
                "read tpm version",
            )
            tpm_error = ""
            tpm_class_listed = False
            for line in tpm_class_out.splitlines():
                stripped = line.strip()
                if "bb ls /sys/class/tpm" in stripped:
                    continue
                lowered = stripped.lower()
                if "no such file" in lowered or "not found" in lowered:
                    tpm_error = stripped
                elif stripped.startswith("kernel>"):
                    continue
                elif stripped in ("tpm", "tpm0"):
                    tpm_class_listed = True
            dev_lines = [
                line.strip()
                for line in dev_out.splitlines()
                if "bb ls /dev" not in line
                and line.strip()
                and not line.strip().startswith("kernel>")
            ]
            dev_tokens = {
                token
                for line in dev_lines
                for token in line.split()
            }
            dev_tpm_present = "tpm0" in dev_tokens
            sysfs_tpm_present = "tpm" in entries and tpm_class_listed
            tpm_dev_text = tpm_dev_out.replace("bb: status=0", "")
            tpm_ver_text = tpm_ver_out.replace("bb: status=0", "")
            if "10:224" not in tpm_dev_text:
                raise Failure(
                    "guest /sys/class/tpm/tpm0/dev missing 10:224: {!r}".format(
                        tpm_dev_out.strip()
                    )
                )
            if "2" not in tpm_ver_text.split():
                raise Failure(
                    "guest /sys/class/tpm/tpm0/tpm_version_major missing 2: {!r}".format(
                        tpm_ver_out.strip()
                    )
                )
            if not sysfs_tpm_present:
                raise Failure(
                    "kernel did not publish /sys/class/tpm/tpm0 "
                    "(/sys/class={}, /sys/class/tpm={!r})".format(
                        ",".join(entries) or "<empty>", tpm_class_out.strip()
                    )
                )
            if not dev_tpm_present:
                raise Failure(
                    "kernel did not publish /dev/tpm0 (guest /dev tokens={})".format(
                        ",".join(sorted(dev_tokens)) or "<empty>"
                    )
                )
            print(
                "tpm-smoke: guest /sys/class: {}; /sys/class/tpm: PRESENT (tpm0 dev=10:224)".format(
                    ",".join(entries) or "<empty>"
                ),
                flush=True,
            )
            print(
                "tpm-smoke: guest /dev tpm node: PRESENT (/dev/tpm0)",
                flush=True,
            )

            qmp = QmpClient(qmp_sock)
            raw_text = raw_boot.decode("utf-8", "replace")
            if "kernel: acpi tpm2 rev=" not in raw_text:
                raise Failure(
                    "kernel serial log has no 'kernel: acpi tpm2 rev=' line; log: {}".format(
                        boot_log
                    )
                )
            if "kernel: tpm2 ready" not in raw_text:
                raise Failure(
                    "kernel serial log has no 'kernel: tpm2 ready' line; log: {}".format(
                        boot_log
                    )
                )
            if "kernel: tpm2 pcr16 extend ok" not in raw_text:
                raise Failure(
                    "kernel serial log has no 'kernel: tpm2 pcr16 extend ok' line; log: {}".format(
                        boot_log
                    )
                )
            match = re.search(r"kernel: acpi rsdp=(0x[0-9a-fA-F]+)", raw_text)
            if not match:
                raise Failure(
                    "kernel log has no 'kernel: acpi rsdp=' line; log: {}".format(
                        boot_log
                    )
                )
            rsdp_address = int(match.group(1), 16)
            signatures, tpm2 = parse_acpi_tables(qmp, rsdp_address, work)
            if "TPM2" not in signatures:
                raise Failure(
                    "firmware did not expose an ACPI TPM2 table (tables: {})".format(
                        ", ".join(signatures)
                    )
                )
            start_method = tpm2.get("start_method", 0)
            start_name = TPM2_START_METHOD_NAMES.get(
                start_method, "unknown({})".format(start_method)
            )
            if start_method != TPM2_START_METHOD_CRB:
                raise Failure(
                    "ACPI TPM2 start_method={} ({}), expected 7 (CRB)".format(
                        start_method, start_name
                    )
                )
            if tpm2.get("control_address", 0) == 0:
                raise Failure("ACPI TPM2 control_address is zero")
            log_area = ""
            if tpm2.get("log_address"):
                log_area = " log_area={:#x} min_len={}".format(
                    tpm2["log_address"], tpm2.get("min_log_length", 0)
                )
            acpi_log.write_text(
                "ACPI tables: {}\n".format(", ".join(signatures))
                + "TPM2 address={:#x} length={} revision={} platform_class={} "
                "control_address={:#x} start_method={} ({}){}\n".format(
                    tpm2["address"],
                    tpm2["length"],
                    tpm2["revision"],
                    tpm2["platform_class"],
                    tpm2["control_address"],
                    start_method,
                    start_name,
                    log_area,
                ),
                encoding="utf-8",
            )
            print(
                "tpm-smoke: firmware ACPI: tables={}".format(
                    ",".join(signatures)
                ),
                flush=True,
            )
            print(
                "tpm-smoke: TPM2: rev={} control={:#x} start_method={} ({}){}".format(
                    tpm2["revision"],
                    tpm2["control_address"],
                    start_method,
                    start_name,
                    log_area,
                ),
                flush=True,
            )

            # Clean QMP quit so QEMU shuts down the TPM and flushes state.
            qmp.quit()
            qmp.close()
            qmp = None
            try:
                qemu_proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                pass
            session.close()
            session = None
            # Stop swtpm before reading its log/state so both are flushed.
            stop_process(swtpm_proc)
            swtpm_proc = None
            time.sleep(0.1)

            counts = parse_swtpm_log(swtpm_log)
            pcr_extend = counts.get("PCR_Extend", 0)
            pcr_read = counts.get("PCR_Read", 0)
            startup = counts.get("Startup", 0) + counts.get("TPM2_Startup", 0)
            shutdown = counts.get("Shutdown", 0) + counts.get("TPM2_Shutdown", 0)
            get_capability = counts.get("GetCapability", 0)
            if pcr_extend < 1:
                raise Failure(
                    "swtpm log shows no PCR_Extend commands; OVMF did not measure "
                    "through the CRB (log: {})".format(swtpm_log)
                )
            if not swtpm_log.is_file() or swtpm_log.stat().st_size == 0:
                raise Failure("swtpm log is empty: {}".format(swtpm_log))

            state_files = sorted(
                p for p in state_dir.glob("*") if p.is_file() and p.stat().st_size > 0
            )
            if not state_files:
                raise Failure(
                    "swtpm left no non-empty state file in {}".format(state_dir)
                )
            state_info = ", ".join(
                "{}={} bytes".format(p.name, p.stat().st_size) for p in state_files
            )
            print(
                "tpm-smoke: swtpm: Startup={} GetCapability={} PCR_Read={} "
                "PCR_Extend={} Shutdown={}".format(
                    startup, get_capability, pcr_read, pcr_extend, shutdown
                ),
                flush=True,
            )
            print(
                "tpm-smoke: swtpm state: {}".format(state_info),
                flush=True,
            )

            kernel_tpm_lines = [
                line
                for line in raw_text.splitlines()
                if re.search(r"\btpm", line, re.IGNORECASE)
            ]
            with acpi_log.open("a", encoding="utf-8") as handle:
                handle.write(
                    "swtpm commands: Startup={} GetCapability={} PCR_Read={} "
                    "PCR_Extend={} Shutdown={}\n".format(
                        startup, get_capability, pcr_read, pcr_extend, shutdown
                    )
                )
                handle.write("swtpm state: {}\n".format(state_info))
                handle.write(
                    "guest /sys/class: {}\n".format(",".join(entries) or "<empty>")
                )
                handle.write("guest /sys/class/tpm: PRESENT (tpm0 dev=10:224)\n")
                handle.write("guest /dev tpm node: PRESENT (/dev/tpm0)\n")
                handle.write(
                    "kernel serial tpm lines: {}\n".format(
                        len(kernel_tpm_lines)
                    )
                )
                handle.write(
                    "kernel driver: ACPI TPM2 parsed, CRB ready, PCR16 read, "
                    "PCR16 SHA-256 extend ok, /dev/tpm0 and /sys/class/tpm/tpm0 "
                    "published\n"
                )
            print(
                "tpm-smoke: kernel TPM support: present "
                "(acpi tpm2, ready, pcr16 extend ok, /sys/class/tpm/tpm0, "
                "/dev/tpm0; serial_tpm_lines={})".format(
                    len(kernel_tpm_lines)
                ),
                flush=True,
            )
            print(
                "tpm-smoke: logs: {} {} {}".format(
                    boot_log, swtpm_log, acpi_log
                ),
                flush=True,
            )
            print(
                "tpm-smoke: OK (firmware TPM2 CRB and kernel TPM driver verified)",
                flush=True,
            )
            if keep:
                print("tpm-smoke: kept work directory: {}".format(work), flush=True)
            return 0
        finally:
            if qmp is not None:
                qmp.close()
            if session is not None:
                try:
                    session.close()
                except OSError:
                    pass
            stop_process(qemu_proc)
            stop_process(swtpm_proc)
            if serial_file is not None:
                try:
                    serial_file.close()
                except OSError:
                    pass
            if not keep:
                shutil.rmtree(work, ignore_errors=True)
    except Skip as exc:
        stream = sys.stderr
        message = (
            "{}; install swtpm/edk2-ovmf/qemu or set SWTPM/QEMU/OVMF_CODE/"
            "OVMF_VARS".format(exc)
        )
        if strict:
            print("tpm-smoke: FAIL: {}".format(message), file=stream)
            return 2
        print("tpm-smoke: SKIP: {}".format(message), file=stream)
        return 0
    except Failure as exc:
        print("tpm-smoke: FAIL: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
