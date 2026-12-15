#!/usr/bin/env python3
"""Secure Boot smoke test with OVMF Secure Boot and custom keys.

Boots [ESP_DIR] under OVMF_CODE.secboot.4m.fd with throwaway PK/KEK/db lab
keys generated with openssl and enrolled into a private OVMF_VARS copy with
virt-fw-vars. Checks:

  - unsigned ESP rejected by firmware (no kernel banner, explicit rejection);
  - signed PE passes sbverify and boots to kernel banner + userland prompt;
  - signed KBI (embedded initramfs) boots alone on the ESP.

The stub reads external EFI/BOOT/initramfs.cpio when the PE lacks .kavrion;
that file is not covered by the PE signature, so sign the KBI to cover both.

Usage: python3 secureboot-smoke.py [ESP_DIR]

Environment: OVMF_CODE, OVMF_VARS, QEMU, ACCEL, TIMEOUT (90), NEG_TIMEOUT
(20), SB_TOOLS_DIR, SBSIGN, SBVERIFY, VIRT_FW_VARS, OPENSSL, SB_WORK_DIR
(<workspace>/cache/sb), SB_LOG_DIR (<SB_WORK_DIR>/logs), SB_KBI (1/0),
SB_KEEP (0/1), SB_STRICT (0/1).
Missing prerequisites (qemu, Secure Boot OVMF, openssl, sbsign, sbverify,
virt-fw-vars with python-cryptography) skip with exit 0 (SB_STRICT=1 exits 2);
missing ESP or a failed check exits 1. Install distro packages or extract Arch
packages under <workspace>/cache/tools/root and set SB_TOOLS_DIR.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_OVMF_CODE = "/usr/share/edk2/x64/OVMF_CODE.secboot.4m.fd"
DEFAULT_OVMF_VARS = "/usr/share/edk2/x64/OVMF_VARS.4m.fd"
DEFAULT_QEMU = "qemu-system-x86_64"
DEFAULT_TIMEOUT = 90.0
DEFAULT_NEG_TIMEOUT = 20.0
OWNER_GUID = "11111111-2222-3333-4444-555555555555"

POSITIVE_MARKERS = (
    b"kernel-uefi: start",
    b"kernel: boot ok",
    b"kernel: arch ok",
    b"kernel: syscall ok",
    b"kernel: paging active",
    b"kernel: processes ok",
    b"kernel: entering userland",
    b"kernel> ",
)
KBI_MARKERS = POSITIVE_MARKERS + (b"initrd: embedded size=",)
BOOT_FAILURE_MARKERS = (
    b"kernel: boot error",
    b"kernel-uefi: panic",
    b"BdsDxe: failed to load",
    b"Access Denied",
    b"usermode fault",
)
REJECTION_MARKERS = (
    b"rejected probably by Secure Boot",
    b"Secure Boot Violation",
    b"Security Violation",
    b"Image failed to verify",
    b"Access Denied",
)


class Skip(Exception):
    """Missing optional prerequisite; reported as SKIP (or failure in strict)."""


class Failure(Exception):
    """The smoke ran and a required behavior failed."""


def usage() -> str:
    return "usage: python3 secureboot-smoke.py [ESP_DIR]"


def install_hint(workspace: Path) -> str:
    return (
        "install sbsigntools, virt-firmware (python-cryptography) and openssl "
        "(e.g. pacman -S sbsigntools virt-firmware openssl edk2-ovmf) or "
        "extract those packages under {} and set SB_TOOLS_DIR".format(
            workspace / "cache" / "tools" / "root"
        )
    )


def tool_dirs(workspace: Path) -> list[Path]:
    roots: list[Path] = []
    env_dir = os.environ.get("SB_TOOLS_DIR")
    if env_dir:
        base = Path(env_dir).expanduser()
        roots.extend([base, base / "usr" / "bin", base / "bin"])
    cache = workspace / "cache" / "tools"
    roots.extend(
        [
            cache / "root" / "usr" / "bin",
            cache / "root" / "bin",
            cache / "root",
            cache / "usr" / "bin",
            cache / "bin",
        ]
    )
    return roots


def find_tool(
    name: str,
    env_var: str,
    workspace: Path,
    required: bool = True,
) -> Path | None:
    override = os.environ.get(env_var)
    if override:
        path = Path(override).expanduser()
        if path.is_file() and os.access(path, os.X_OK):
            return path
        if required:
            raise Skip(
                "{}={} is not an executable file".format(env_var, override)
            )
        return None
    for directory in tool_dirs(workspace):
        candidate = directory / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    found = shutil.which(name)
    if found:
        return Path(found)
    if required:
        raise Skip("missing tool: {}".format(name))
    return None


def python_tool_command(tool: Path) -> tuple[list[str], dict[str, str]]:
    """Run a Python-based tool with this interpreter and local site-packages."""
    env = os.environ.copy()
    try:
        first = tool.read_bytes().splitlines()[0]
    except (OSError, IndexError):
        first = b""
    if first.startswith(b"#!") and b"python" in first.lower():
        extra_paths: list[str] = []
        for parent in (tool.parent.parent, tool.parent):
            extra_paths.extend(
                str(p)
                for p in sorted(parent.glob("lib/python*/site-packages"))
            )
        if extra_paths:
            value = os.pathsep.join(extra_paths)
            if env.get("PYTHONPATH"):
                env["PYTHONPATH"] = value + os.pathsep + env["PYTHONPATH"]
            else:
                env["PYTHONPATH"] = value
        return [sys.executable, str(tool)], env
    return [str(tool)], env


def run_command(
    command: list[str],
    description: str,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(
            command,
            env=env,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise Failure("could not run {}: {}".format(description, exc)) from exc
    return result


def generate_keys(
    openssl: Path, keys: Path
) -> tuple[Path, Path, Path, Path, Path, Path]:
    keys.mkdir(parents=True, mode=0o700)
    results: dict[str, tuple[Path, Path]] = {}
    for name in ("pk", "kek", "db"):
        key = keys / (name + ".key")
        cert = keys / (name + ".crt")
        result = run_command(
            [
                str(openssl),
                "req",
                "-new",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-sha256",
                "-days",
                "30",
                "-subj",
                "/CN=Kavrion Secure Boot Smoke {}".format(name.upper()),
                "-addext",
                "basicConstraints=critical,CA:TRUE",
                "-addext",
                "keyUsage=critical,keyCertSign,cRLSign,digitalSignature",
                "-keyout",
                str(key),
                "-out",
                str(cert),
            ],
            "openssl keygen " + name,
        )
        if result.returncode != 0:
            raise Failure(
                "openssl keygen {} failed: {}".format(
                    name, (result.stderr or result.stdout).strip()
                )
            )
        os.chmod(key, 0o600)
        os.chmod(cert, 0o644)
        results[name] = (key, cert)
    return (
        results["pk"][0],
        results["pk"][1],
        results["kek"][0],
        results["kek"][1],
        results["db"][0],
        results["db"][1],
    )


def enroll_vars(
    virt_fw_vars: Path,
    ovmf_vars: Path,
    output: Path,
    pk_cert: Path,
    kek_cert: Path,
    db_cert: Path,
) -> str:
    command, env = python_tool_command(virt_fw_vars)
    args = command + [
        "-i",
        str(ovmf_vars),
        "-o",
        str(output),
        "--set-pk",
        OWNER_GUID,
        str(pk_cert),
        "--add-kek",
        OWNER_GUID,
        str(kek_cert),
        "--add-db",
        OWNER_GUID,
        str(db_cert),
        "--sb",
    ]
    result = run_command(args, "virt-fw-vars enroll", env=env)
    if result.returncode != 0:
        raise Failure(
            "virt-fw-vars enroll failed: {}".format(
                (result.stderr or result.stdout).strip()
            )
        )
    printed = run_command(
        command + ["-i", str(output), "--print"],
        "virt-fw-vars print",
        env=env,
    )
    if printed.returncode != 0:
        raise Failure(
            "virt-fw-vars --print failed: {}".format(
                (printed.stderr or printed.stdout).strip()
            )
        )
    text = printed.stdout + printed.stderr
    for needle in ("PK", "KEK", "db", "SecureBootEnable"):
        if needle not in text:
            raise Failure(
                "enrolled OVMF vars do not contain variable {!r}".format(
                    needle
                )
            )
    if "bool: ON" not in text:
        raise Failure("SecureBootEnable was not enabled in OVMF vars")
    return envelope_summary(text)


def envelope_summary(printed: str) -> str:
    wanted = ("PK", "KEK", "db", "dbx", "SecureBootEnable", "CustomMode")
    lines = []
    for line in printed.splitlines():
        stripped = line.strip()
        if any(stripped.startswith(name) for name in wanted):
            lines.append(" ".join(stripped.split()))
    return "; ".join(lines)


def copy_esp(source: Path, destination: Path) -> None:
    shutil.copytree(source, destination, symlinks=True)


def sign_image(
    sbsign: Path, key: Path, cert: Path, source: Path, output: Path
) -> None:
    result = run_command(
        [
            str(sbsign),
            "--key",
            str(key),
            "--cert",
            str(cert),
            "--output",
            str(output),
            str(source),
        ],
        "sbsign " + source.name,
    )
    if result.returncode != 0:
        raise Failure(
            "sbsign failed for {}: {}".format(
                source, (result.stderr or result.stdout).strip()
            )
        )


def verify_image(
    sbverify: Path, cert: Path, image: Path
) -> tuple[int, str]:
    result = run_command(
        [str(sbverify), "--cert", str(cert), str(image)],
        "sbverify " + image.name,
    )
    return result.returncode, (result.stdout + result.stderr).strip()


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
    for stream in (proc.stdout, proc.stderr):
        if stream is not None:
            try:
                stream.close()
            except OSError:
                pass


def boot_qemu(
    qemu: Path,
    ovmf_code: Path,
    vars_template: Path,
    esp: Path,
    serial_log: Path,
    accel: str,
    timeout: float,
    require_all: tuple[bytes, ...] | None = None,
    stop_on_any: tuple[bytes, ...] | None = None,
    fail_on: tuple[bytes, ...] = (),
    label: str = "boot",
) -> tuple[bytes, float, int | None]:
    """Boot one ESP with fresh copied vars; stop when markers or timeout."""
    vars_copy = serial_log.with_suffix(serial_log.suffix + ".vars.fd")
    shutil.copyfile(vars_template, vars_copy)
    serial_log.parent.mkdir(parents=True, exist_ok=True)
    serial_log.write_bytes(b"")

    command = [
        str(qemu),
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
        "-serial",
        "file:{}".format(serial_log),
        "-display",
        "none",
        "-no-reboot",
    ]
    proc: subprocess.Popen[bytes] | None = None
    started = time.monotonic()
    try:
        try:
            proc = subprocess.Popen(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                shell=False,
                start_new_session=True,
            )
        except OSError as exc:
            raise Failure("could not start QEMU: {}".format(exc)) from exc
        deadline = started + timeout
        while True:
            data = serial_log.read_bytes() if serial_log.exists() else b""
            if fail_on and any(marker in data for marker in fail_on):
                break
            if require_all and all(marker in data for marker in require_all):
                break
            if stop_on_any and any(marker in data for marker in stop_on_any):
                break
            if proc.poll() is not None:
                break
            if time.monotonic() >= deadline:
                break
            time.sleep(0.05)
        elapsed = time.monotonic() - started
        # Let the chardev flush before closing QEMU.
        time.sleep(0.05)
    finally:
        stop_process(proc)
    data = serial_log.read_bytes() if serial_log.exists() else b""
    return data, elapsed, (proc.returncode if proc is not None else None)


def tail(data: bytes, limit: int = 30) -> str:
    lines = data.decode("utf-8", "replace").splitlines()
    return "\n".join(lines[-limit:])


def evidence_line(data: bytes) -> str:
    for line in data.decode("utf-8", "replace").splitlines():
        if any(marker.decode("ascii") in line for marker in REJECTION_MARKERS):
            return line.strip()
    return ""


def run_smoke(esp: Path, workspace: Path) -> None:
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

    ovmf_code = Path(
        os.environ.get("OVMF_CODE", DEFAULT_OVMF_CODE)
    ).expanduser()
    ovmf_vars = Path(
        os.environ.get("OVMF_VARS", DEFAULT_OVMF_VARS)
    ).expanduser()
    qemu_name = os.environ.get("QEMU", DEFAULT_QEMU)
    qemu = shutil.which(qemu_name)
    if qemu is None:
        raise Skip("QEMU not found: {} (set QEMU)".format(qemu_name))

    missing_firmware = [
        str(path) for path in (ovmf_code, ovmf_vars) if not path.is_file()
    ]
    if missing_firmware:
        raise Skip(
            "missing OVMF Secure Boot firmware: {} (install edk2-ovmf or set "
            "OVMF_CODE/OVMF_VARS)".format(", ".join(missing_firmware))
        )

    accel = os.environ.get("ACCEL", "tcg")
    timeout = float(os.environ.get("TIMEOUT", str(DEFAULT_TIMEOUT)))
    neg_timeout = float(
        os.environ.get("NEG_TIMEOUT", str(DEFAULT_NEG_TIMEOUT))
    )
    kbi_enabled = os.environ.get("SB_KBI", "1") != "0"
    work_root = Path(
        os.environ.get("SB_WORK_DIR", str(workspace / "cache" / "sb"))
    ).expanduser()
    log_dir = Path(
        os.environ.get("SB_LOG_DIR", str(work_root / "logs"))
    ).expanduser()
    work_root.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)

    openssl = find_tool("openssl", "OPENSSL", workspace)
    sbsign = find_tool("sbsign", "SBSIGN", workspace)
    sbverify = find_tool("sbverify", "SBVERIFY", workspace)
    virt_fw_vars = find_tool("virt-fw-vars", "VIRT_FW_VARS", workspace)
    assert openssl and sbsign and sbverify and virt_fw_vars
    print(
        "secureboot-smoke: tools: openssl={} sbsign={} sbverify={} virt-fw-vars={}".format(
            openssl, sbsign, sbverify, virt_fw_vars
        ),
        flush=True,
    )

    work = Path(
        tempfile.mkdtemp(prefix="secureboot-run-", dir=str(work_root))
    )
    keep = os.environ.get("SB_KEEP", "0") == "1"
    try:
        (
            _pk_key,
            pk_cert,
            _kek_key,
            kek_cert,
            db_key,
            db_cert,
        ) = generate_keys(openssl, work / "keys")
        vars_template = work / "OVMF_VARS.secboot.fd"
        summary = enroll_vars(
            virt_fw_vars,
            ovmf_vars,
            vars_template,
            pk_cert,
            kek_cert,
            db_cert,
        )
        print("secureboot-smoke: vars: {}".format(summary), flush=True)

        unsigned_esp = work / "esp-unsigned"
        signed_esp = work / "esp-signed"
        copy_esp(esp, unsigned_esp)
        copy_esp(esp, signed_esp)
        sign_image(
            sbsign,
            db_key,
            db_cert,
            unsigned_esp / "EFI" / "BOOT" / "BOOTX64.EFI",
            signed_esp / "EFI" / "BOOT" / "BOOTX64.EFI.signed",
        )
        os.replace(
            signed_esp / "EFI" / "BOOT" / "BOOTX64.EFI.signed",
            signed_esp / "EFI" / "BOOT" / "BOOTX64.EFI",
        )

        unsigned_rc, unsigned_text = verify_image(
            sbverify, db_cert, unsigned_esp / "EFI" / "BOOT" / "BOOTX64.EFI"
        )
        signed_rc, signed_text = verify_image(
            sbverify, db_cert, signed_esp / "EFI" / "BOOT" / "BOOTX64.EFI"
        )
        if unsigned_rc == 0:
            raise Failure("sbverify accepted the unsigned image")
        if signed_rc != 0:
            raise Failure(
                "sbverify rejected the signed image: {}".format(signed_text)
            )
        print(
            "secureboot-smoke: sbverify: unsigned=rejected signed=OK",
            flush=True,
        )

        # Negative boot: firmware must reject the unsigned PE.
        unsigned_log = log_dir / "secureboot-unsigned.log"
        data, elapsed, _rc = boot_qemu(
            Path(qemu),
            ovmf_code,
            vars_template,
            unsigned_esp,
            unsigned_log,
            accel,
            neg_timeout,
            stop_on_any=REJECTION_MARKERS + (b"kernel-uefi: start", b"kernel: boot ok"),
            label="unsigned",
        )
        if b"kernel-uefi: start" in data or b"kernel: boot ok" in data:
            raise Failure(
                "unsigned image reached the kernel under Secure Boot; log: {}".format(
                    unsigned_log
                )
            )
        line = evidence_line(data)
        if not line:
            raise Failure(
                "unsigned image did not reach an explicit Secure Boot rejection "
                "within {:g}s (QEMU rc {}); log: {}".format(
                    neg_timeout, _rc, unsigned_log
                )
            )
        print(
            "secureboot-smoke: negative boot: OK ({:g}s; firmware: {})".format(
                elapsed, line
            ),
            flush=True,
        )

        # Positive boot: signed PE with external initramfs must boot.
        signed_log = log_dir / "secureboot-signed.log"
        data, elapsed, rc = boot_qemu(
            Path(qemu),
            ovmf_code,
            vars_template,
            signed_esp,
            signed_log,
            accel,
            timeout,
            require_all=POSITIVE_MARKERS,
            fail_on=BOOT_FAILURE_MARKERS,
            label="signed",
        )
        missing = [m for m in POSITIVE_MARKERS if m not in data]
        if missing:
            raise Failure(
                "signed image did not boot to userland (missing {}; QEMU rc {}); "
                "log: {}\n{}".format(
                    ", ".join(m.decode() for m in missing),
                    rc,
                    signed_log,
                    tail(data),
                )
            )
        if not any(m in data for m in (b"initrd: file size=", b"initrd: embedded size=")):
            raise Failure(
                "signed image booted without an initramfs marker; log: {}".format(
                    signed_log
                )
            )
        print(
            "secureboot-smoke: positive boot: OK ({:g}s; signed PE + external "
            "initramfs reached userland)".format(elapsed),
            flush=True,
        )

        # Optional KBI positive boot: sign the PE with embedded initramfs.
        if kbi_enabled:
            build_kbi = Path(__file__).resolve().parent / "build-kbi.sh"
            initramfs = esp / "EFI" / "BOOT" / "initramfs.cpio"
            objcopy = shutil.which("objcopy")
            objdump = shutil.which("objdump")
            if (
                build_kbi.is_file()
                and initramfs.is_file()
                and objcopy is not None
                and objdump is not None
            ):
                kbi = work / "kernel.kbi.efi"
                result = run_command(
                    [
                        "bash",
                        str(build_kbi),
                        str(esp / "EFI" / "BOOT" / "BOOTX64.EFI"),
                        str(initramfs),
                        str(kbi),
                    ],
                    "build-kbi.sh",
                )
                if result.returncode != 0:
                    raise Failure(
                        "build-kbi.sh failed: {}".format(
                            (result.stderr or result.stdout).strip()
                        )
                    )
                signed_kbi = work / "kernel.kbi.signed.efi"
                sign_image(sbsign, db_key, db_cert, kbi, signed_kbi)
                kbi_rc, kbi_text = verify_image(sbverify, db_cert, signed_kbi)
                if kbi_rc != 0:
                    raise Failure(
                        "sbverify rejected the signed KBI: {}".format(
                            kbi_text
                        )
                    )
                kbi_esp = work / "esp-kbi"
                (kbi_esp / "EFI" / "BOOT").mkdir(parents=True)
                shutil.copyfile(
                    signed_kbi, kbi_esp / "EFI" / "BOOT" / "BOOTX64.EFI"
                )
                kbi_log = log_dir / "secureboot-kbi.log"
                data, elapsed, rc = boot_qemu(
                    Path(qemu),
                    ovmf_code,
                    vars_template,
                    kbi_esp,
                    kbi_log,
                    accel,
                    timeout,
                    require_all=KBI_MARKERS,
                    fail_on=BOOT_FAILURE_MARKERS,
                    label="kbi",
                )
                missing = [m for m in KBI_MARKERS if m not in data]
                if missing:
                    raise Failure(
                        "signed KBI did not boot to userland (missing {}; QEMU "
                        "rc {}); log: {}\n{}".format(
                            ", ".join(m.decode() for m in missing),
                            rc,
                            kbi_log,
                            tail(data),
                        )
                    )
                print(
                    "secureboot-smoke: KBI boot: OK ({:g}s; signed KBI with "
                    "embedded initramfs reached userland)".format(elapsed),
                    flush=True,
                )
            else:
                print(
                    "secureboot-smoke: KBI boot: skipped (missing build-kbi.sh, "
                    "initramfs.cpio, objcopy or objdump)",
                    flush=True,
                )

        print(
            "secureboot-smoke: logs: {} (signed={} unsigned={})".format(
                log_dir,
                log_dir / "secureboot-signed.log",
                log_dir / "secureboot-unsigned.log",
            ),
            flush=True,
        )
        if keep:
            print(
                "secureboot-smoke: kept work directory (throwaway keys and "
                "vars): {}".format(work),
                flush=True,
            )
        print("secureboot-smoke: OK", flush=True)
    finally:
        if not keep:
            shutil.rmtree(work, ignore_errors=True)


def main(argv: list[str]) -> int:
    if len(argv) > 2:
        print(usage(), file=sys.stderr)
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
    esp = (
        Path(argv[1]).expanduser()
        if len(argv) == 2
        else workspace / "esp"
    )
    try:
        run_smoke(esp, workspace)
    except Skip as exc:
        strict = os.environ.get("SB_STRICT", "0") == "1"
        stream = sys.stderr
        if strict:
            print(
                "secureboot-smoke: FAIL: {}; {}".format(
                    exc, install_hint(workspace)
                ),
                file=stream,
            )
            return 2
        print(
            "secureboot-smoke: SKIP: {}; {}".format(
                exc, install_hint(workspace)
            ),
            file=stream,
        )
        return 0
    except Failure as exc:
        print("secureboot-smoke: FAIL: {}".format(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
