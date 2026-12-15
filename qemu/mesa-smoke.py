#!/usr/bin/env python3
"""Mesa llvmpipe EGL/GLES smoke over the F6 lab rootfs.

Boots the staged ESP with QEMU/OVMF and the lab Arch rootfs image
(cache/f6/arch-rootfs.img), mounts it at /mnt, enters it with chroot and runs
/usr/local/bin/mesa-lab-probe.sh. The guest probe (mesa_probe, baked into the
image by cache/f6/install-wayland-lab.sh) creates a surfaceless (or pbuffer
fallback) EGL/GLES context, renders an offscreen clear and reads one pixel
back with glReadPixels. The smoke requires an EGL/GLES context, a renderer
string naming llvmpipe or softpipe, the expected clear pixel and the final
probe OK markers. Optional eglinfo output is captured in the serial log when
mesa-utils is installed.

Usage:
    python3 mesa-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp (three directories above this script).

Environment:
    OVMF_CODE    default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS    default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU         default qemu-system-x86_64
    ROOTFS_IMG   default <workspace>/cache/f6/arch-rootfs.img
    ROOTFS_BUS   default virtio (virtio-blk; use nvme for /dev/nvme0n1)
    TIMEOUT      default 240 seconds (boot + mount + probe)
    ACCEL        default kvm when /dev/kvm is usable, else tcg
    SERIAL_LOG   default <workspace>/cache/f6/logs/mesa-smoke.log
    QEMU_EXTRA_ARGS optional extra QEMU arguments (shlex split)
"""

import importlib.util
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_OVMF_CODE = "/usr/share/edk2/x64/OVMF_CODE.4m.fd"
DEFAULT_OVMF_VARS = "/usr/share/edk2/x64/OVMF_VARS.4m.fd"
DEFAULT_QEMU = "qemu-system-x86_64"
DEFAULT_TIMEOUT = 240.0

NVME_SERIAL = "f6root"
NVME_DRIVE_ID = "f6root"

PROBE_COMMAND = "exec /bin/bash /usr/local/bin/mesa-lab-probe.sh"
SUCCESS_MARKER = b"mesa-lab: OK"
FAIL_MARKERS = (
    b"mesa-lab: FAIL",
    b"Kernel panic",
    b"error while loading shared libraries",
    b"mesa-probe: missing",
    b"dlopen",
)


def default_accel():
    kvm = Path("/dev/kvm")
    if kvm.exists() and os.access(kvm, os.R_OK | os.W_OK):
        return "kvm"
    return "tcg"


def load_driver():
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
    extra = os.environ.get("QEMU_EXTRA_ARGS", "").strip()
    if extra:
        command += shlex.split(extra)
    return command


def line_containing(session, index):
    start = session.text._text.rfind(b"\n", 0, index)
    start = 0 if start < 0 else start + 1
    end = session.text.find(b"\n", index)
    if end < 0:
        end = len(session.text._text)
    return bytes(session.text._text[start:end]).decode("utf-8", "replace")


def wait_for_probe(driver, session, start_pos, deadline):
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            session._fail("timed out waiting for mesa-lab: OK")
        session._pump(min(0.2, remaining))

        ok = session.text.find(SUCCESS_MARKER, start_pos)
        if ok >= 0:
            return ok + len(SUCCESS_MARKER)

        for marker in FAIL_MARKERS:
            found = session.text.find(marker, start_pos)
            if found >= 0:
                session._fail(
                    "fatal marker before probe OK: "
                    + line_containing(session, found)
                )

        status = session.text.find(b"exec: status=", start_pos)
        if status >= 0:
            session._fail(
                "probe finished before OK: " + line_containing(session, status)
            )

        proc_status = session.proc.poll()
        if proc_status is not None:
            session._drain()
            ok = session.text.find(SUCCESS_MARKER, start_pos)
            if ok >= 0:
                return ok + len(SUCCESS_MARKER)
            session._fail(
                "QEMU exited with status {} before probe OK".format(
                    proc_status
                )
            )

        if "serial" in session.eof:
            session._drain()
            ok = session.text.find(SUCCESS_MARKER, start_pos)
            if ok >= 0:
                return ok + len(SUCCESS_MARKER)
            session._fail("serial console closed before probe OK")


def run_smoke(
    driver,
    esp,
    ovmf_code,
    ovmf_vars,
    qemu,
    rootfs,
    accel,
    timeout,
    bus,
    serial_log,
):
    if not esp.is_dir():
        raise driver.Failure("ESP not found: {}".format(esp))
    boot_efi = esp / "EFI" / "BOOT" / "BOOTX64.EFI"
    if not boot_efi.is_file():
        raise driver.Failure(
            "ESP has no EFI/BOOT/BOOTX64.EFI: {}".format(boot_efi)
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
        fd, vars_tmp = tempfile.mkstemp(
            prefix="kernel-mesa-smoke-vars-", suffix=".fd"
        )
        os.close(fd)
        shutil.copyfile(ovmf_vars, vars_tmp)
        serial_file = open(serial_log, "wb")

        command = build_command(
            qemu_path, ovmf_code, vars_tmp, esp, rootfs, accel, bus
        )
        print(
            "mesa-smoke: booting {} with {} (timeout {:g}s)".format(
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
        serial_file = None
        position = session.wait_for(
            driver.PROMPT, 0, "shell prompt after boot"
        )

        def send_step(text, marker, description):
            nonlocal position
            print("mesa-smoke: " + text, flush=True)
            session.send(text, text)
            end = session.wait_for(marker, position, description)
            position = session.wait_for(
                driver.PROMPT, end, "shell prompt after " + description
            )

        device = "/dev/vda" if bus == "virtio" else "/dev/nvme0n1"
        auto_mounted = bus == "virtio" and (
            session.text.find(b"kernel: ext4 ok", 0) >= 0
            or session.text.find(b"kernel: ext4 mounted", 0) >= 0
        )
        if auto_mounted:
            send_step("umount /mnt", b"umount: status=0", "umount /mnt")
        send_step(
            "mount {} /mnt ext4".format(device),
            b"mount: status=0",
            "mount rootfs",
        )
        mounts = [
            ("proc", "/mnt/proc", "proc"),
            ("sysfs", "/mnt/sys", "sysfs"),
            ("devtmpfs", "/mnt/dev", "devtmpfs"),
            ("devpts", "/mnt/dev/pts", "devpts"),
            ("tmpfs", "/mnt/dev/shm", "tmpfs"),
            ("tmpfs", "/mnt/run", "tmpfs"),
        ]
        for source, target, fstype in mounts:
            send_step(
                "mount {} {} {}".format(source, target, fstype),
                b"mount: status=0",
                "mount " + target,
            )
        send_step("chroot /mnt", b"chroot: status=0", "chroot /mnt")

        print("mesa-smoke: running {}".format(PROBE_COMMAND), flush=True)
        start_pos = len(session.text._text)
        session.send(PROBE_COMMAND, PROBE_COMMAND)
        wait_for_probe(driver, session, start_pos, deadline)

        probe_text = bytes(session.text._text[start_pos:])
        missing = []
        if b"mesa-probe: EGL initialised" not in probe_text:
            missing.append("EGL initialise marker")
        if b"mesa-probe: context created" not in probe_text:
            missing.append("EGL/GLES context created marker")
        if not re.search(
            rb"mesa-probe: renderer = [^\n]*(?:llvmpipe|softpipe)",
            probe_text,
        ):
            missing.append("renderer llvmpipe/softpipe marker")
        if b"mesa-probe: pixel ok" not in probe_text:
            missing.append("glClear/glReadPixels pixel marker")
        if b"mesa-probe: OK" not in probe_text:
            missing.append("mesa-probe OK marker")
        if b"mesa-lab: OK" not in probe_text:
            missing.append("mesa-lab OK marker")
        if missing:
            session._fail(
                "missing required Mesa markers: " + ", ".join(missing)
            )

        renderer = re.search(
            rb"mesa-probe: renderer = ([^\n]*)", probe_text
        )
        if renderer:
            print(
                "mesa-smoke: renderer {}".format(
                    renderer.group(1).decode("utf-8", "replace")
                ),
                flush=True,
            )
        pixel = re.search(rb"mesa-probe: clear pixel = ([^\n]*)", probe_text)
        if pixel:
            print(
                "mesa-smoke: pixel {}".format(
                    pixel.group(1).decode("utf-8", "replace")
                ),
                flush=True,
            )
        eglinfo = re.search(
            rb"mesa-lab: eglinfo rc=([^\n]*)", probe_text
        )
        if eglinfo:
            print(
                "mesa-smoke: eglinfo rc={}".format(
                    eglinfo.group(1).decode("utf-8", "replace")
                ),
                flush=True,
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
        print("usage: python3 mesa-smoke.py [ESP_DIR]", file=sys.stderr)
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
            "mesa-smoke: skipped ({} not found)".format(rootfs),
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
    accel = os.environ.get("ACCEL") or default_accel()
    bus = os.environ.get("ROOTFS_BUS", "virtio").lower()
    if bus not in ("virtio", "nvme"):
        print(
            "mesa-smoke: invalid ROOTFS_BUS={} (use virtio or nvme)".format(
                bus
            ),
            file=sys.stderr,
        )
        return 1
    serial_log = Path(
        os.environ.get(
            "SERIAL_LOG",
            rootfs.parent / "logs" / "mesa-smoke.log",
        )
    ).expanduser()
    try:
        timeout = float(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
    except ValueError:
        print(
            "mesa-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1

    driver = load_driver()
    try:
        serial_log.parent.mkdir(parents=True, exist_ok=True)
        serial_log.write_bytes(b"")
    except OSError as exc:
        print(
            "mesa-smoke: could not write SERIAL_LOG {}: {}".format(
                serial_log, exc
            ),
            file=sys.stderr,
        )
        return 1

    print(
        "mesa-smoke: rootfs {} (serial log {})".format(rootfs, serial_log),
        flush=True,
    )
    try:
        run_smoke(
            driver,
            esp,
            ovmf_code,
            ovmf_vars,
            qemu,
            rootfs,
            accel,
            timeout,
            bus,
            serial_log,
        )
    except driver.Failure as exc:
        print("mesa-smoke: FAILED: {}".format(exc), file=sys.stderr)
        print(
            "mesa-smoke: serial log: {}".format(serial_log),
            file=sys.stderr,
        )
        for line in exc.output:
            print("  " + line, file=sys.stderr)
        return 1
    print("mesa-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except KeyboardInterrupt:
        sys.exit(130)
