#!/usr/bin/env python3
"""HTTP xpm repository smoke over QEMU user-mode networking.

Boots the staged ESP with QEMU/OVMF and a legacy virtio-net device attached to
QEMU user-mode networking. The host fixture builds a tiny xpm repository from
the external ``cache/xpm/xpm-local`` bundle, serves it over plain HTTP on
``0.0.0.0:45680`` and the guest runs the pristine ``/usr/opt/xpm/bin/xpm``
against ``http://10.0.2.2:45680``. The guest exercises ``-Sy``,
``-Ss xaudit-hello``, installs ``xaudit-hello`` over HTTP and checks the
payload, symlink and local package database.

The guest script ``userland/xpm-net.sh`` is injected into a temporary copy of
the ESP initramfs before boot; the tracked ESP is never modified. The serial
session (QemuSession, ANSI filtering, deadline and process cleanup) is reused
from interactive-smoke.py. Only the Python standard library is used.

Usage:
    python3 xpm-net-smoke.py [ESP_DIR]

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

import functools
import gzip
import hashlib
import http.server
import importlib.util
import io
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from pathlib import Path

DEFAULT_OVMF_CODE = "/usr/share/edk2/x64/OVMF_CODE.4m.fd"
DEFAULT_OVMF_VARS = "/usr/share/edk2/x64/OVMF_VARS.4m.fd"
DEFAULT_QEMU = "qemu-system-x86_64"
DEFAULT_TIMEOUT = 240.0
DEFAULT_ACCEL = "tcg"

# Keep in sync with the URL in userland/xpm-net.sh.
SERVER_PORT = 45_680
REPO_NAME = "xaudit"
PACKAGE_NAME = "xaudit-hello"
PACKAGE_VERSION = "1.0.0-1"
PACKAGE_FILENAME = "xaudit-hello-1.0.0-1-x86_64.xp"
PACKAGE_ENTRY = "{}-{}".format(PACKAGE_NAME, PACKAGE_VERSION)
DB_FILENAME = REPO_NAME + ".db"
GUEST_SCRIPT = "xpm-net.sh"
GUEST_SCRIPT_CPIO = "usr/opt/xpm/" + GUEST_SCRIPT

CPIO_MAGIC = b"070701"
CPIO_HEADER_SIZE = 110
CPIO_TRAILER = "TRAILER!!!"

SYNC_OK = b"XPM-NET-SYNC=0"
SEARCH_OK = b"XPM-NET-SEARCH=0"
INSTALL_OK = b"XPM-NET-INSTALL=0"
BIN_OK = b"XPM-NET-BIN=0"
LINK_OK = b"XPM-NET-LINK=0"
PAYLOAD_OK = b"XPM-NET-PAYLOAD=0"
DB_OK = b"XPM-NET-DB=0"
PACKAGE_MARKER = b"xaudit/xaudit-hello 1.0.0-1"
DONE = b"XPM-NET-SMOKE-DONE"


def load_interactive_smoke():
    """Load interactive-smoke.py to reuse QemuSession and cleanup helpers."""
    path = Path(__file__).resolve().with_name("interactive-smoke.py")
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


class CpioError(Exception):
    """The initramfs is not a newc archive this fixture can rewrite."""


def _align4(value):
    return (value + 3) & ~3


def _cpio_record(name, payload, mode=0o100755, mtime=0):
    """Build one newc record with deterministic metadata."""
    name_bytes = name.encode("utf-8") + b"\0"
    fields = (
        0,  # inode
        mode,
        0,  # uid
        0,  # gid
        1,  # nlink
        mtime,
        len(payload),
        0,  # devmajor
        0,  # devminor
        0,  # rdevmajor
        0,  # rdevminor
        len(name_bytes),
        0,  # check
    )
    record = bytearray(CPIO_MAGIC)
    for field in fields:
        record.extend("{:08x}".format(field).encode("ascii"))
    if len(record) != CPIO_HEADER_SIZE:
        raise CpioError("invalid newc header size")
    record.extend(name_bytes)
    record.extend(b"\0" * (_align4(len(record)) - len(record)))
    record.extend(payload)
    record.extend(b"\0" * (_align4(len(record)) - len(record)))
    return bytes(record)


def _split_cpio(data, replace_name):
    """Return raw records, trailer and trailing padding for *replace_name*."""
    records = []
    offset = 0
    while True:
        if offset + CPIO_HEADER_SIZE > len(data):
            raise CpioError("truncated cpio header at offset {}".format(offset))
        header = data[offset : offset + CPIO_HEADER_SIZE]
        if header[:6] != CPIO_MAGIC:
            raise CpioError("bad cpio magic at offset {}".format(offset))
        try:
            filesize = int(header[54:62], 16)
            namesize = int(header[94:102], 16)
        except ValueError as exc:
            raise CpioError(
                "bad cpio header field at offset {}".format(offset)
            ) from exc
        name_start = offset + CPIO_HEADER_SIZE
        name_end = name_start + namesize
        if namesize == 0 or name_end > len(data):
            raise CpioError("truncated cpio name at offset {}".format(offset))
        name_field = data[name_start:name_end]
        if not name_field.endswith(b"\0"):
            raise CpioError(
                "unterminated cpio name at offset {}".format(offset)
            )
        try:
            name = name_field[:-1].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CpioError(
                "non-UTF-8 cpio name at offset {}".format(offset)
            ) from exc
        data_start = _align4(name_end)
        data_end = data_start + filesize
        next_offset = _align4(data_end)
        if data_end > len(data) or next_offset > len(data):
            raise CpioError("truncated cpio payload for {!r}".format(name))
        record = data[offset:next_offset]
        if name == CPIO_TRAILER:
            if filesize != 0:
                raise CpioError("cpio trailer carries a payload")
            tail = data[next_offset:]
            if any(tail):
                raise CpioError("non-zero bytes after cpio trailer")
            return records, record, tail
        if name != replace_name:
            records.append(record)
        offset = next_offset


def inject_cpio_file(archive_path, name, payload):
    """Insert or replace one regular file in a newc initramfs."""
    data = archive_path.read_bytes()
    records, trailer, tail = _split_cpio(data, name)
    entry = _cpio_record(name, payload)
    tmp_path = archive_path.with_name(archive_path.name + ".tmp")
    try:
        with open(tmp_path, "wb") as stream:
            for record in records:
                stream.write(record)
            stream.write(entry)
            stream.write(trailer)
            stream.write(tail)
        os.replace(tmp_path, archive_path)
    finally:
        try:
            tmp_path.unlink()
        except OSError:
            pass


def _build_db(desc):
    """Build a deterministic gzip-compressed tar package database."""
    raw = io.BytesIO()
    with gzip.GzipFile(
        filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=9
    ) as gz:
        with tarfile.open(
            fileobj=gz, mode="w", format=tarfile.USTAR_FORMAT
        ) as tar:
            info = tarfile.TarInfo(PACKAGE_ENTRY + "/desc")
            info.size = len(desc)
            info.mtime = 0
            info.mode = 0o644
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            tar.addfile(info, io.BytesIO(desc))
    return raw.getvalue()


def build_repository(cache_dir, repo_dir, failure_type):
    """Create <repo>.db plus the package payload and return its SHA-256."""
    package = cache_dir / "share" / PACKAGE_FILENAME
    if not package.is_file():
        raise failure_type(
            "xpm cache bundle is incomplete: missing {}".format(package)
        )
    payload = package.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    desc = (
        "%NAME%\n{}\n\n"
        "%VERSION%\n{}\n\n"
        "%FILENAME%\n{}\n\n"
        "%SHA256SUM%\n{}\n\n"
    ).format(
        PACKAGE_NAME, PACKAGE_VERSION, PACKAGE_FILENAME, digest
    ).encode("utf-8")
    database = _build_db(desc)
    try:
        repo_dir.mkdir(parents=True, exist_ok=True)
        (repo_dir / DB_FILENAME).write_bytes(database)
        shutil.copyfile(package, repo_dir / PACKAGE_FILENAME)
        copied = (repo_dir / PACKAGE_FILENAME).read_bytes()
    except OSError as exc:
        raise failure_type(
            "could not build xpm repository: {}".format(exc)
        ) from exc
    if hashlib.sha256(copied).hexdigest() != digest:
        raise failure_type("copied package hash does not match the database")
    return digest


def stage_guest_script(esp, script, work_dir, failure_type):
    """Copy the ESP and add the guest script to its initramfs."""
    if not script.is_file():
        raise failure_type("guest script not found: {}".format(script))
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
        inject_cpio_file(
            initramfs, GUEST_SCRIPT_CPIO, script.read_bytes()
        )
    except (OSError, CpioError) as exc:
        raise failure_type(
            "could not stage {} in the initramfs: {}".format(
                GUEST_SCRIPT_CPIO, exc
            )
        ) from exc
    return temp_esp


class _RepoHandler(http.server.SimpleHTTPRequestHandler):
    """Read-only handler that records requests instead of printing them."""

    def log_message(self, fmt, *args):
        try:
            line = fmt % args
        except (TypeError, ValueError):
            line = str(fmt)
        requests = getattr(self.server, "requests", None)
        if requests is not None and len(requests) < 128:
            requests.append(line)


class _RepoHTTPServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class RepoServer:
    """Tiny HTTP server for the generated xpm repository."""

    def __init__(self, repo_dir, port):
        self.repo_dir = repo_dir
        self.port = port
        self.requests = []
        self._server = None
        self._thread = None

    def start(self, failure_type):
        handler = functools.partial(
            _RepoHandler, directory=str(self.repo_dir)
        )
        try:
            server = _RepoHTTPServer(("0.0.0.0", self.port), handler)
        except OSError as exc:
            raise failure_type(
                "HTTP port {} is already in use; stop the process that owns "
                "it or free the port before running xpm-net-smoke: {}".format(
                    self.port, exc
                )
            ) from exc
        server.requests = self.requests
        thread = threading.Thread(
            target=server.serve_forever,
            kwargs={"poll_interval": 0.1},
            name="xpm-http-server",
            daemon=True,
        )
        try:
            thread.start()
        except RuntimeError as exc:
            server.server_close()
            raise failure_type(
                "could not start the HTTP server: {}".format(exc)
            ) from exc
        self._server = server
        self._thread = thread

    def stop(self):
        if self._server is not None:
            if self._thread is not None and self._thread.is_alive():
                try:
                    self._server.shutdown()
                except OSError:
                    pass
            try:
                self._server.server_close()
            except OSError:
                pass
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None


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
    cache_dir = workspace / "cache" / "xpm" / "xpm-local"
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

    required_cache = (
        cache_dir / "bin" / "xpm",
        cache_dir / "lib" / "liblzma.so.5",
        cache_dir / "lib" / "libbz2.so.1.0",
        cache_dir / "lib" / "libgcc_s.so.1",
        cache_dir / "share" / PACKAGE_FILENAME,
    )
    missing = [str(path) for path in required_cache if not path.is_file()]
    if missing:
        raise interactive.Failure(
            "xpm cache bundle is incomplete: missing {}".format(
                ", ".join(missing)
            )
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
    server = None
    try:
        try:
            work_dir = Path(tempfile.mkdtemp(prefix="kernel-xpm-net-"))
        except OSError as exc:
            raise interactive.Failure(
                "could not create temporary directory: {}".format(exc)
            ) from exc

        repo_dir = work_dir / "repo"
        digest = build_repository(
            cache_dir, repo_dir, interactive.Failure
        )
        temp_esp = stage_guest_script(
            esp, guest_script, work_dir, interactive.Failure
        )
        print(
            "xpm-net-smoke: staged {} in a temporary ESP".format(
                GUEST_SCRIPT
            ),
            flush=True,
        )
        print(
            "xpm-net-smoke: repo {} (sha256 {})".format(repo_dir, digest),
            flush=True,
        )

        server = RepoServer(repo_dir, SERVER_PORT)
        server.start(interactive.Failure)
        print(
            "xpm-net-smoke: HTTP on 0.0.0.0:{}".format(SERVER_PORT),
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
            "-netdev",
            "user,id=net0",
            # The kernel implements only the legacy virtio-net transport.
            "-device",
            "virtio-net-pci,netdev=net0,disable-legacy=off,disable-modern=on",
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]

        print(
            "xpm-net-smoke: booting {} with {} (timeout {:g}s)".format(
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
            "xpm-net-smoke: bb sh {}".format(
                "/usr/opt/xpm/" + GUEST_SCRIPT
            ),
            flush=True,
        )
        session.send(
            "bb sh /usr/opt/xpm/" + GUEST_SCRIPT,
            "guest xpm HTTP smoke",
        )
        session.wait_for(DONE, position, "xpm HTTP smoke marker")

        text = session.text
        for marker, description in (
            (SYNC_OK, "xpm -Sy exit"),
            (SEARCH_OK, "xpm -Ss exit"),
            (PACKAGE_MARKER, "repository package entry"),
            (INSTALL_OK, "xpm -S HTTP install"),
            (BIN_OK, "installed binary"),
            (LINK_OK, "installed symlink"),
            (PAYLOAD_OK, "installed payload"),
            (DB_OK, "local package database"),
            (DONE, "smoke done marker"),
        ):
            if text.find(marker, 0) < 0:
                raise interactive.Failure(
                    "missing {} ({!r})".format(description, marker),
                    text.tail_lines(40),
                )
            print(
                "xpm-net-smoke: {} OK".format(description), flush=True
            )
    except interactive.Failure as exc:
        if server is not None and server.requests:
            exc.output.append("--- host HTTP requests ---")
            exc.output.extend(server.requests[-12:])
        raise
    finally:
        if session is not None:
            session.close()
        interactive.stop_qemu(proc)
        if server is not None:
            server.stop()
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
            "usage: python3 xpm-net-smoke.py [ESP_DIR]", file=sys.stderr
        )
        return 2

    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    cache_dir = workspace / "cache" / "xpm" / "xpm-local"
    if not cache_dir.is_dir():
        print(
            "xpm-net-smoke: skipped (cache/xpm/xpm-local missing)",
            flush=True,
        )
        return 0
    busybox_path = script_dir.parent / "userland" / "build" / "busybox"
    if not busybox_path.is_file():
        print(
            "xpm-net-smoke: skipped (busybox fixture missing)",
            flush=True,
        )
        return 0

    try:
        interactive = load_interactive_smoke()
    except (RuntimeError, OSError) as exc:
        print("xpm-net-smoke: FAILED: {}".format(exc), file=sys.stderr)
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
            "xpm-net-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "xpm-net-smoke: TIMEOUT must be greater than zero",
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
        )
    except interactive.Failure as exc:
        print(
            "xpm-net-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("xpm-net-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("xpm-net-smoke: interrupted", file=sys.stderr)
        return 1

    print("xpm-net-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
