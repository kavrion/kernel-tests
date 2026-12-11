#!/usr/bin/env python3
"""GPG detached-signature verification smoke over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF and runs the guest script
``userland/gpg-smoke.sh`` through BusyBox ash. The host fixture generates a
throwaway RSA key in a temporary GNUPGHOME with a faked system time before
2026-01-01, exports a legacy ``pubring.gpg`` (no keyboxd/common.conf), signs a
payload and tampers with a copy for the negative case. The GPG binary and its
full ``ldd`` closure are staged from ``cache/rootfs`` into a temporary copy of
the ESP initramfs together with the fixtures under ``/usr/opt/f3``; the tracked
ESP is never modified.

The guest copies the keyring to a writable /tmp homedir (mode 700), runs
``gpg --batch --no-tty --homedir ... --verify`` on the good data (exit 0 plus
"Good signature") and on the tampered data (nonzero exit), and prints
``GPG-GOOD=0``, ``GPG-BAD=0`` and ``GPG-SMOKE-DONE``.

The serial driver (QemuSession/AnsiFilter) is reused from
``interactive-smoke.py`` and the ESP copy plus newc CPIO injection helpers are
reused from ``xpm-net-smoke.py`` via importlib; only the Python standard
library is used.

Usage:
    python3 gpg-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 180 seconds for the whole session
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
DEFAULT_TIMEOUT = 180.0
DEFAULT_ACCEL = "tcg"

GUEST_SCRIPT = "gpg-smoke.sh"
GUEST_SCRIPT_CPIO = "usr/opt/f3/" + GUEST_SCRIPT
GPG_CPIO = "usr/bin/gpg"
FIXTURE_PREFIX = "usr/opt/f3/"
FAKE_TIME = "20200101T000000"
KEY_UID = "Kavrion F3 Test <f3@kavrion.test>"
DATA = b"kavrion f3 gpg smoke payload\n"
HOST_GPG_TIMEOUT = 120

GOOD_OK = b"GPG-GOOD=0"
BAD_OK = b"GPG-BAD=0"
GOOD_SIGNATURE = b"Good signature"
DONE = b"GPG-SMOKE-DONE"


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
    """Load xpm-net-smoke.py to reuse the ESP copy and CPIO injection helpers."""
    path = Path(__file__).resolve().with_name("xpm-net-smoke.py")
    return load_module(path, "kernel_xpm_net_smoke")


def append_cpio_directories(archive_path, directories, failure_type):
    """Append explicit newc directory records (mode 0755) to the archive."""
    xpm_net = load_xpm_net_smoke()
    try:
        data = archive_path.read_bytes()
        records, trailer, tail = xpm_net._split_cpio(
            data, "__f3_sentinel_not_present__"
        )
        entries = [
            xpm_net._cpio_record(name, b"", mode=0o040755)
            for name in directories
        ]
        tmp_path = archive_path.with_name(archive_path.name + ".tmp")
        try:
            with open(tmp_path, "wb") as stream:
                for record in records:
                    stream.write(record)
                for entry in entries:
                    stream.write(entry)
                stream.write(trailer)
                stream.write(tail)
            os.replace(tmp_path, archive_path)
        finally:
            try:
                tmp_path.unlink()
            except OSError:
                pass
    except (OSError, xpm_net.CpioError) as exc:
        raise failure_type(
            "could not stage directories in the initramfs: {}".format(exc)
        ) from exc


def stage_esp(esp, work_dir, entries, failure_type, directories=()):
    """Copy the ESP and insert files and directories into its initramfs.

    ``entries`` is an iterable of ``(cpio_name, payload)`` pairs and
    ``directories`` lists the newc directory records to add. The tracked ESP is
    never touched because everything happens on the copy.
    """
    xpm_net = load_xpm_net_smoke()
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
    count = 0
    try:
        for name, payload in entries:
            xpm_net.inject_cpio_file(initramfs, name, payload)
            count += 1
    except (OSError, xpm_net.CpioError) as exc:
        raise failure_type(
            "could not stage files in the initramfs: {}".format(exc)
        ) from exc
    if directories:
        append_cpio_directories(initramfs, directories, failure_type)
    return temp_esp, count


def run_checked(command, failure_type, what, timeout=HOST_GPG_TIMEOUT):
    """Run a host command, capturing output, and fail with a clear message."""
    try:
        result = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise failure_type("could not run {}: {}".format(what, exc)) from exc
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise failure_type(
            "{} failed with status {}: {}".format(
                what, result.returncode, detail or "(no output)"
            )
        )
    return result


def generate_fixtures(gpg, work_dir, failure_type):
    """Create the throwaway keyring, signed payload and tampered copy."""
    fixtures = work_dir / "fixtures"
    home = fixtures / "gnupg"
    try:
        home.mkdir(parents=True)
        os.chmod(home, 0o700)
    except OSError as exc:
        raise failure_type(
            "could not create the temporary GNUPGHOME: {}".format(exc)
        ) from exc

    def gpg_run(args, what):
        command = [
            gpg,
            "--batch",
            "--no-tty",
            "--homedir",
            str(home),
        ] + args
        return run_checked(command, failure_type, what)

    try:
        gpg_run(
            [
                "--pinentry-mode",
                "loopback",
                "--passphrase",
                "",
                "--faked-system-time",
                FAKE_TIME,
                "--quick-gen-key",
                KEY_UID,
                "rsa2048",
                "sign",
                "0",
            ],
            "gpg --quick-gen-key",
        )
        exported = gpg_run(
            ["--faked-system-time", FAKE_TIME, "--export"],
            "gpg --export",
        )
        if not exported.stdout:
            raise failure_type("gpg --export produced an empty keyring")
        data = fixtures / "data.txt"
        signature = fixtures / "data.sig"
        tampered = fixtures / "data-bad.txt"
        data.write_bytes(DATA)
        changed = bytearray(DATA)
        changed[0] ^= 0x01
        tampered.write_bytes(bytes(changed))
        gpg_run(
            [
                "--faked-system-time",
                FAKE_TIME,
                "--detach-sign",
                "--output",
                str(signature),
                str(data),
            ],
            "gpg --detach-sign",
        )
        if not signature.is_file() or signature.stat().st_size == 0:
            raise failure_type("gpg did not create the detached signature")
        return {
            "pubring": exported.stdout,
            "data": data.read_bytes(),
            "signature": signature.read_bytes(),
            "tampered": tampered.read_bytes(),
        }
    finally:
        gpgconf = shutil.which("gpgconf")
        if gpgconf is not None:
            try:
                subprocess.run(
                    [
                        gpgconf,
                        "--homedir",
                        str(home),
                        "--kill",
                        "gpg-agent",
                    ],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=30,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass


def ldd_closure(ldd, binary, failure_type):
    """Return the dynamic libraries reported by ldd for *binary*."""
    result = run_checked(
        [ldd, str(binary)], failure_type, "ldd {}".format(binary)
    )
    libraries = []
    text = result.stdout.decode("utf-8", "replace")
    if "not a dynamic executable" in text:
        raise failure_type(
            "{} is not dynamically linked; cannot compute its ldd "
            "closure".format(binary)
        )
    for line in text.splitlines():
        line = line.strip()
        if "not found" in line:
            raise failure_type(
                "unresolved library for {}: {}".format(binary, line)
            )
        if "=>" in line:
            target = line.split("=>", 1)[1].strip()
        elif line.startswith("/"):
            target = line
        else:
            continue
        path = target.split(" (", 1)[0].strip()
        if not path.startswith("/"):
            continue
        library = Path(path)
        if library.name == "linux-vdso.so.1":
            continue
        libraries.append(library)
    return libraries


def cache_library(cache_rootfs, library, failure_type):
    """Resolve one ldd entry to a file inside cache/rootfs."""
    name = library.name
    if name.startswith("ld-linux"):
        return None
    for relative in ("usr/lib", "lib", "lib64", "usr/lib64"):
        candidate = cache_rootfs / relative / name
        if candidate.is_file():
            return candidate
    raise failure_type(
        "cache/rootfs does not provide {} (needed by gpg)".format(name)
    )


def collect_gpg_entries(workspace, fixtures, script, failure_type):
    """Build the (cpio_name, payload) list for gpg, its closure and fixtures."""
    cache_rootfs = workspace / "cache" / "rootfs"
    cache_gpg = cache_rootfs / "usr" / "bin" / "gpg"
    ldd = shutil.which("ldd")
    if ldd is None:
        raise failure_type("ldd not found")
    entries = [(GPG_CPIO, cache_gpg.read_bytes())]
    seen = set()
    for library in ldd_closure(ldd, cache_gpg, failure_type):
        source = cache_library(cache_rootfs, library, failure_type)
        if source is None:
            continue
        name = source.name
        if name in seen:
            continue
        seen.add(name)
        entries.append(("usr/lib/" + name, source.read_bytes()))
    entries.extend(
        [
            (FIXTURE_PREFIX + GUEST_SCRIPT, script.read_bytes()),
            (FIXTURE_PREFIX + "pubring.gpg", fixtures["pubring"]),
            (FIXTURE_PREFIX + "data.txt", fixtures["data"]),
            (FIXTURE_PREFIX + "data.sig", fixtures["signature"]),
            (FIXTURE_PREFIX + "data-bad.txt", fixtures["tampered"]),
        ]
    )
    return entries


def run_smoke(
    esp,
    ovmf_code,
    ovmf_vars,
    qemu,
    accel,
    timeout,
    serial_log,
    interactive,
    host_gpg,
):
    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    script = script_dir.parent / "userland" / GUEST_SCRIPT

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
            work_dir = Path(tempfile.mkdtemp(prefix="kernel-gpg-smoke-"))
        except OSError as exc:
            raise interactive.Failure(
                "could not create temporary directory: {}".format(exc)
            ) from exc

        fixtures = generate_fixtures(host_gpg, work_dir, interactive.Failure)
        print(
            "gpg-smoke: generated throwaway RSA keyring (faked time {})".format(
                FAKE_TIME
            ),
            flush=True,
        )
        entries = collect_gpg_entries(
            workspace, fixtures, script, interactive.Failure
        )
        temp_esp, count = stage_esp(
            esp,
            work_dir,
            entries,
            interactive.Failure,
            directories=("usr/opt/f3",),
        )
        print(
            "gpg-smoke: staged gpg, ldd closure and fixtures ({} entries) "
            "in a temporary ESP".format(count),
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
            "gpg-smoke: booting {} with {} (timeout {:g}s)".format(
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
            "gpg-smoke: bb sh /usr/opt/f3/" + GUEST_SCRIPT, flush=True
        )
        session.send(
            "bb sh /usr/opt/f3/" + GUEST_SCRIPT,
            "guest GPG signature smoke",
        )
        session.wait_for(DONE, position, "GPG smoke done marker")

        text = session.text
        for marker, description in (
            (GOOD_SIGNATURE, "gpg Good signature line"),
            (GOOD_OK, "good signature exit"),
            (BAD_OK, "tampered signature rejection"),
            (DONE, "smoke done marker"),
        ):
            if text.find(marker, 0) < 0:
                raise interactive.Failure(
                    "missing {} ({!r})".format(description, marker),
                    text.tail_lines(40),
                )
            print("gpg-smoke: {} OK".format(description), flush=True)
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
        print("usage: python3 gpg-smoke.py [ESP_DIR]", file=sys.stderr)
        return 2

    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    cache_gpg = workspace / "cache" / "rootfs" / "usr" / "bin" / "gpg"
    busybox = script_dir.parent / "userland" / "build" / "busybox"

    host_gpg = shutil.which("gpg")
    if host_gpg is None:
        print("gpg-smoke: skipped (host gpg not found)", flush=True)
        return 0
    if not cache_gpg.is_file():
        print(
            "gpg-smoke: skipped (cache/rootfs/usr/bin/gpg missing)",
            flush=True,
        )
        return 0
    if not busybox.is_file():
        print(
            "gpg-smoke: skipped (busybox fixture missing)", flush=True
        )
        return 0
    if shutil.which("ldd") is None:
        print("gpg-smoke: skipped (ldd not found)", flush=True)
        return 0

    try:
        interactive = load_interactive_smoke()
    except (RuntimeError, OSError) as exc:
        print("gpg-smoke: FAILED: {}".format(exc), file=sys.stderr)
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
            "gpg-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "gpg-smoke: TIMEOUT must be greater than zero",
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
            host_gpg,
        )
    except interactive.Failure as exc:
        print(
            "gpg-smoke: FAILED: {}".format(exc.message), file=sys.stderr
        )
        if exc.output:
            print("gpg-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("gpg-smoke: interrupted", file=sys.stderr)
        return 1

    print("gpg-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
