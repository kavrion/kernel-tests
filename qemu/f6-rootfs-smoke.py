#!/usr/bin/env python3
"""F6a rootfs smoke: chroot into the Arch rootfs and exec a real binary.

Boots the staged ESP with QEMU/OVMF and the prebuilt Arch+systemd rootfs image
(``cache/f6/arch-rootfs.img``) as one NVMe namespace, then drives the serial
shell:

    mount /dev/nvme0n1 /mnt ext4  -> mount: status=0
    chroot /mnt                   -> chroot: status=0
    exec /usr/bin/systemctl --version
                                  -> systemd 262 ...

The executable is a dynamically linked PIE from the rootfs, so a passing run
proves the root-aware path resolution, the VFS executable load and the
``PT_INTERP`` lookup through ``resolve_from_root``. If systemctl cannot run in
this environment the smoke retries once with

    exec /bin/bash -c "echo F6A-$(echo OK)"

and accepts ``F6A-OK`` instead. The command substitution builds the marker so
the serial echo of the command line cannot match it. Shell quoting in that
command is handled by the new ``exec`` builtin.

The image is never modified: it is attached read-write only because the shell
mounts it that way. Set ``ROOTFS_BUS=virtio`` (default) to use virtio-blk, or
``ROOTFS_BUS=nvme`` for the NVMe path; the kernel auto-mounts the virtio disk
at ``/mnt`` when it finds ext4. QEMU is always stopped and the temporary OVMF variables are
removed. The raw serial stream is kept in ``cache/f6/f6-rootfs-smoke.log`` (or
``SERIAL_LOG``) so a failure leaves the exact boot/exec output on disk.

Usage:
    python3 f6-rootfs-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    ROOTFS_IMG default <workspace>/cache/f6/arch-rootfs.img
    ROOTFS_BUS default virtio (virtio-blk; use nvme for /dev/nvme0n1)
    TIMEOUT    default 180 seconds per attempt (boot + commands)
    ACCEL      default tcg
    SERIAL_LOG optional path; defaults to <rootfs dir>/f6-rootfs-smoke.log
"""

import importlib.util
import os
import shutil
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

NVME_SERIAL = "f6root"
NVME_DRIVE_ID = "f6root"

MARKER_MOUNT = b"mount: status=0"
MARKER_CHROOT = b"chroot: status=0"
MARKER_SYSTEMD = b"systemd 262"
MARKER_FALLBACK = b"F6A-OK"

SYSTEMCTL_COMMAND = "exec /usr/bin/systemctl --version"
# The serial console echoes the command line, so the literal marker must not
# appear in it: bash builds F6A-OK through a command substitution.
BASH_COMMAND = 'exec /bin/bash -c "echo F6A-$(echo OK)"'

# (label, command, required marker) attempts in order. The first one proves a
# real systemd binary from the rootfs runs; the second is the documented
# environment fallback.
ATTEMPTS = (
    ("systemctl", SYSTEMCTL_COMMAND, MARKER_SYSTEMD),
    ("bash", BASH_COMMAND, MARKER_FALLBACK),
)
if os.environ.get("F6_SYSTEMD", "0") == "1":
    ATTEMPTS = (
        ("systemd", "exec1 /usr/lib/systemd/systemd", b"systemd[1]:"),
    )
if os.environ.get("F6_DIRECT", "0") == "1":
    ATTEMPTS = tuple(
        (label, command.replace("exec ", "exec1 "), marker)
        for label, command, marker in ATTEMPTS
    )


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


def build_command(qemu_path, ovmf_code, vars_tmp, esp, rootfs, accel, bus):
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
    ]
    if bus == "nvme":
        command += [
            "-drive",
            "if=none,id={},file={},format=raw".format(NVME_DRIVE_ID, rootfs),
            "-device",
            "nvme,serial={},drive={}".format(NVME_SERIAL, NVME_DRIVE_ID),
        ]
    else:
        command += [
            "-drive",
            "if=virtio,format=raw,file={}".format(rootfs),
        ]
    command += [
        "-device",
        "virtio-rng-pci",
        "-serial",
        "stdio",
        "-display",
        "none",
        "-no-reboot",
    ]
    return command


def wait_for_result(driver, session, position, marker, description):
    """Wait for `marker`, failing fast when the child exec finishes first.

    The interactive `exec` builtin runs the image in a child and prints
    ``exec: status=N``, so a loader or execve error does not leave QEMU
    running until the global deadline. QemuSession is reused, including its
    deadline and private pump helpers.
    """
    status_pattern = b"exec: status="
    while True:
        remaining = session.deadline - time.monotonic()
        if remaining <= 0:
            session._fail("timed out waiting for " + description)
        session._pump(min(0.2, remaining))

        end = session.text.find(marker, position)
        if end >= 0:
            return end + len(marker)

        status_start = session.text.find(status_pattern, position)
        if status_start >= 0:
            line_end = session.text.find(b"\n", status_start)
            if line_end >= 0:
                line = bytes(
                    session.text._text[status_start:line_end]
                ).decode("utf-8", "replace")
                session._fail(
                    "exec finished before {}: {}".format(description, line)
                )

        proc_status = session.proc.poll()
        if proc_status is not None:
            session._drain()
            end = session.text.find(marker, position)
            if end >= 0:
                return end + len(marker)
            session._fail(
                "QEMU exited with status {} before {}".format(
                    proc_status, description
                )
            )

        if "serial" in session.eof:
            session._drain()
            end = session.text.find(marker, position)
            if end >= 0:
                return end + len(marker)
            session._fail("serial console closed before " + description)


def run_attempt(
    driver,
    label,
    command_line,
    marker,
    esp,
    ovmf_code,
    ovmf_vars,
    qemu,
    rootfs,
    accel,
    timeout,
    serial_log,
    bus,
):
    """Boot once, run mount/chroot/exec and require `marker` from the exec."""
    if serial_log is not None:
        try:
            with open(serial_log, "ab") as separator:
                separator.write(
                    b"\n=== f6-rootfs-smoke attempt: "
                    + label.encode("ascii")
                    + b" ===\n"
                )
        except OSError:
            pass

    vars_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        fd, vars_tmp = tempfile.mkstemp(
            prefix="kernel-f6-rootfs-vars-", suffix=".fd"
        )
        os.close(fd)
        shutil.copyfile(ovmf_vars, vars_tmp)
    except OSError as exc:
        raise driver.Failure(
            "could not prepare OVMF variables: {}".format(exc)
        ) from exc

    if serial_log is not None:
        try:
            serial_file = open(serial_log, "ab")
        except OSError as exc:
            raise driver.Failure(
                "could not open SERIAL_LOG {}: {}".format(serial_log, exc)
            ) from exc

    try:
        qemu_path = shutil.which(qemu)
        if qemu_path is None:
            raise driver.Failure(
                "QEMU not found: {} (install qemu or set QEMU)".format(qemu)
            )
        command = build_command(
            qemu_path, ovmf_code, vars_tmp, esp, rootfs, accel, bus
        )
        print(
            "f6-rootfs-smoke: booting {} with {} (timeout {:g}s)".format(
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

        position = session.wait_for(
            driver.PROMPT, 0, "shell prompt after boot"
        )

        device = "/dev/vda" if bus == "virtio" else "/dev/nvme0n1"
        auto_mounted = (
            bus == "virtio"
            and (session.text.find(b"kernel: ext4 ok", 0) >= 0 or session.text.find(b"kernel: ext4 mounted", 0) >= 0)
        )
        if auto_mounted:
            print("f6-rootfs-smoke: virtio ext4 already mounted at /mnt", flush=True)
        else:
            print(
                "f6-rootfs-smoke: mount {} /mnt ext4".format(device),
                flush=True,
            )
            session.send(
                "mount {} /mnt ext4".format(device),
                "mount {} /mnt ext4".format(device),
            )
            end = session.wait_for(
                MARKER_MOUNT, position, "mount status line"
            )
            position = session.wait_for(
                driver.PROMPT, end, "shell prompt after mount"
            )

        if os.environ.get("F6_SYSTEMD", "0") == "1":
            for source, target, fstype in (
                ("proc", "/mnt/proc", "proc"),
                ("sysfs", "/mnt/sys", "sysfs"),
                ("devtmpfs", "/mnt/dev", "devtmpfs"),
            ):
                command = "mount {} {} {}".format(source, target, fstype)
                print("f6-rootfs-smoke: " + command, flush=True)
                session.send(command, command)
                end = session.wait_for(
                    b"mount: status=0", position, "mount status for " + target
                )
                position = session.wait_for(
                    driver.PROMPT, end, "shell prompt after " + target
                )

        print("f6-rootfs-smoke: chroot /mnt", flush=True)
        session.send("chroot /mnt", "chroot /mnt")
        end = session.wait_for(
            MARKER_CHROOT, position, "chroot status line"
        )
        position = session.wait_for(
            driver.PROMPT, end, "shell prompt after chroot"
        )

        print(
            "f6-rootfs-smoke: {} -> {!r}".format(command_line, marker),
            flush=True,
        )
        session.send(command_line, command_line)
        if os.environ.get("F6_SYSTEMD", "0") == "1":
            time.sleep(1.0)
            try:
                session.proc.stdin.write(b"\x1bP1+r6E616D65=787465726d\x1b\\")
                session.proc.stdin.flush()
            except OSError:
                pass
        wait_for_result(
            driver, session, position, marker, "exec marker {!r}".format(marker)
        )
        return True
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
            "usage: python3 f6-rootfs-smoke.py [ESP_DIR]", file=sys.stderr
        )
        return 1

    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    esp = (
        Path(argv[1]).expanduser()
        if len(argv) == 2
        else workspace / "esp"
    )
    rootfs = Path(
        os.environ.get(
            "ROOTFS_IMG", workspace / "cache" / "f6" / "arch-rootfs.img"
        )
    ).expanduser()

    if not rootfs.is_file():
        print(
            "f6-rootfs-smoke: skipped ({} not found)".format(rootfs),
            flush=True,
        )
        return 0

    ovmf_code = Path(
        os.environ.get("OVMF_CODE", DEFAULT_OVMF_CODE)
    ).expanduser()
    ovmf_vars = Path(
        os.environ.get("OVMF_VARS", DEFAULT_OVMF_VARS)
    ).expanduser()
    qemu = os.environ.get("QEMU", DEFAULT_QEMU)
    accel = os.environ.get("ACCEL", DEFAULT_ACCEL)
    bus = os.environ.get("ROOTFS_BUS", "virtio").lower()
    if bus not in ("virtio", "nvme"):
        print("f6-rootfs-smoke: invalid ROOTFS_BUS={} (use virtio or nvme)".format(bus), file=sys.stderr)
        return 1

    serial_log = Path(
        os.environ.get(
            "SERIAL_LOG", rootfs.parent / "f6-rootfs-smoke.log"
        )
    ).expanduser()

    try:
        timeout = float(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
    except ValueError:
        print(
            "f6-rootfs-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1

    driver = load_driver()
    try:
        if not esp.is_dir():
            raise driver.Failure("ESP not found: {}".format(esp))
        driver.require_file(ovmf_code, "OVMF_CODE")
        driver.require_file(ovmf_vars, "OVMF_VARS")
    except driver.Failure as exc:
        print("f6-rootfs-smoke: {}".format(exc), file=sys.stderr)
        return 1

    try:
        serial_log.parent.mkdir(parents=True, exist_ok=True)
        serial_log.write_bytes(b"")
    except OSError as exc:
        print(
            "f6-rootfs-smoke: could not write SERIAL_LOG {}: {}".format(
                serial_log, exc
            ),
            file=sys.stderr,
        )
        return 1

    print(
        "f6-rootfs-smoke: rootfs {} (serial log {})".format(
            rootfs, serial_log
        ),
        flush=True,
    )

    failures = []
    for label, command_line, marker in ATTEMPTS:
        try:
            run_attempt(
                driver,
                label,
                command_line,
                marker,
                esp,
                ovmf_code,
                ovmf_vars,
                qemu,
                rootfs,
                accel,
                timeout,
                serial_log,
                bus,
            )
            print(
                "f6-rootfs-smoke: {} ok ({!r})".format(
                    label, marker.decode("ascii")
                ),
                flush=True,
            )
            return 0
        except driver.Failure as exc:
            failures.append((label, str(exc), exc.output))
            print(
                "f6-rootfs-smoke: {} failed: {}".format(label, exc),
                flush=True,
            )
            for line in exc.output:
                print("  " + line, flush=True)

    print(
        "f6-rootfs-smoke: FAILED (serial log: {})".format(serial_log),
        file=sys.stderr,
    )
    for label, message, output in failures:
        print(
            "f6-rootfs-smoke: {}: {}".format(label, message),
            file=sys.stderr,
        )
        for line in output:
            print("  " + line, file=sys.stderr)
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except KeyboardInterrupt:
        sys.exit(130)
