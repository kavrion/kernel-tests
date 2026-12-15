#!/usr/bin/env python3
"""Generic Wayland session smoke over the F6 lab Arch rootfs.

Boots the staged ESP with QEMU/OVMF and the lab Arch rootfs image
(cache/f6/arch-rootfs.img), runs systemd 262 as PID 1 in host mode (the same
lab pre-mounts and console-term replies as f6-rootfs-smoke.py's
F6_SYSTEMD_NOCONTAINER=1 mode), waits for the serial getty autologin root
shell and runs /usr/local/bin/wayland-lab-probe.sh inside the session.

The guest probe validates the generic Wayland prerequisites without any
desktop/compositor dependency: logind/seat, systemd --user (user@0.service),
a user D-Bus instance (dbus-broker via systemd or a standalone dbus-daemon),
XDG_RUNTIME_DIR as tmpfs mode 0700, weston --backend=headless, wayland-info,
a wl_shm/memfd/mmap shared-buffer client (wl_shm_probe) and the kernel gap
probe. It prints WLCHK-<name>=ok|fail markers; the smoke fails when any
required marker is missing or not ok and prints the kernel ENOSYS lines and
guest errors found in the serial log.

Usage:
    python3 wayland-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp (three directories above this script).

Environment:
    OVMF_CODE    default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS    default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU         default qemu-system-x86_64
    ROOTFS_IMG   default <workspace>/cache/f6/arch-rootfs.img
    ROOTFS_BUS   default virtio (virtio-blk; use nvme for /dev/nvme0n1)
    TIMEOUT      default 300 seconds (boot + login + probes)
    ACCEL        default kvm when /dev/kvm is usable, else tcg
    SERIAL_LOG   default <workspace>/cache/f6/logs/wayland-smoke.log
    WAYLAND_SMOKE_DEVICES default 1; adds virtio-gpu-pci, virtio-keyboard-pci
                 and virtio-mouse-pci for the generic seat/DRM path
    WAYLAND_SMOKE_SHIM default 0; 1 preloads /usr/local/lib/f6-sysconf.so
    WAYLAND_SMOKE_COMMAND default /usr/local/bin/wayland-lab-probe.sh
    WAYLAND_SMOKE_REQUIRED comma-separated required WLCHK names
    WAYLAND_SMOKE_PROMPT optional login shell prompt override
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
DEFAULT_TIMEOUT = 300.0

NVME_SERIAL = "f6root"
NVME_DRIVE_ID = "f6root"

LOGIN_PROMPT = os.environ.get(
    "WAYLAND_SMOKE_PROMPT", "[root@kavrion ~]# "
).encode("ascii", "replace")
PROBE_COMMAND = os.environ.get(
    "WAYLAND_SMOKE_COMMAND", "/usr/local/bin/wayland-lab-probe.sh"
)
REQUIRED_CHECKS = tuple(
    name.strip()
    for name in os.environ.get(
        "WAYLAND_SMOKE_REQUIRED",
        "session-env,session-runtime,runtime-dir,logind,seat,user-manager,"
        "user-bus,weston-headless,wayland-info,wl-shm",
    ).split(",")
    if name.strip()
)

XTGETTCAP_NAME_XTERM = b"\x1bP1+r6E616D65=787465726d\x1b\\"
CSI18_QUERY = b"\x1b[18t"
CSI18_REPLY = b"\x1b[8;24;80t"
CPR_QUERY = b"\x1b[6n"
CPR_REPLY = b"\x1b[24;80R"
TERMINAL_QUERIES = (
    (b"\x1bP+q6E616D65\x1b\\", XTGETTCAP_NAME_XTERM),
    (CSI18_QUERY, CSI18_REPLY),
    (CPR_QUERY, CPR_REPLY),
)

SYSTEMD_FATAL = (
    b"Failed to allocate manager object.",
    b"Failed to mount API filesystems.",
    b"Freezing execution.",
    b"Detected unsupported legacy cgroup hierarchy",
    b"Exiting PID 1...",
    b"Kernel panic",
    b"error while loading shared libraries",
)

SYSCALL_NAMES = {
    25: "mremap",
    81: "fchdir",
    128: "rt_sigtimedwait",
    131: "sigaltstack",
    137: "statfs",
    138: "fstatfs",
    143: "sched_getparam",
    145: "sched_getscheduler",
    164: "settimeofday",
    191: "getxattr",
    202: "futex",
    221: "fadvise64",
    222: "timer_create",
    232: "epoll_wait",
    248: "add_key",
    251: "ioprio_set",
    252: "ioprio_get",
    272: "unshare",
    275: "splice",
    303: "name_to_handle_at",
    312: "kcmp",
    319: "memfd_create",
    321: "bpf",
    326: "copy_file_range",
    332: "statx",
    334: "rseq",
    428: "open_tree",
    437: "openat2",
    442: "mount_setattr",
    463: "setxattrat",
}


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
    ]
    if os.environ.get("WAYLAND_SMOKE_DEVICES", "1") == "1":
        command += [
            "-device",
            "virtio-gpu-pci,disable-legacy=on",
            "-device",
            "virtio-keyboard-pci",
            "-device",
            "virtio-mouse-pci",
        ]
    command += [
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


def systemd_command():
    environment = [
        "SYSTEMD_COLORS=0",
        "SYSTEMD_LOG_TARGET=console",
        "SYSTEMD_LOG_LEVEL=info",
        "TERM=dumb",
    ]
    if os.environ.get("WAYLAND_SMOKE_SHIM", "0") == "1":
        environment.append("LD_PRELOAD=/usr/local/lib/f6-sysconf.so")
    return (
        "exec1 /usr/bin/env {} /usr/lib/systemd/systemd --log-target=console"
    ).format(" ".join(environment))


def answer_terminal_queries(session, cursor):
    for index, (query, reply) in enumerate(TERMINAL_QUERIES):
        while True:
            found = session.raw.find(query, cursor[index])
            if found < 0:
                break
            cursor[index] = found + len(query)
            try:
                session.proc.stdin.write(reply)
                session.proc.stdin.flush()
            except OSError:
                return


def line_containing(session, index):
    start = session.text._text.rfind(b"\n", 0, index)
    start = 0 if start < 0 else start + 1
    end = session.text.find(b"\n", index)
    if end < 0:
        end = len(session.text._text)
    return bytes(session.text._text[start:end]).decode("utf-8", "replace")


def wait_for_login(driver, session, start_pos, deadline, cursor):
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            session._fail("timed out waiting for login shell prompt")
        session._pump(min(0.2, remaining))
        answer_terminal_queries(session, cursor)

        found = session.text.find(LOGIN_PROMPT, start_pos)
        if found >= 0:
            return found + len(LOGIN_PROMPT)

        for marker in SYSTEMD_FATAL:
            index = session.text.find(marker, start_pos)
            if index >= 0:
                session._fail(
                    "fatal systemd marker before login: "
                    + line_containing(session, index)
                )

        proc_status = session.proc.poll()
        if proc_status is not None:
            session._drain()
            found = session.text.find(LOGIN_PROMPT, start_pos)
            if found >= 0:
                return found + len(LOGIN_PROMPT)
            session._fail(
                "QEMU exited with status {} before login prompt".format(
                    proc_status
                )
            )
        if "serial" in session.eof:
            session._drain()
            found = session.text.find(LOGIN_PROMPT, start_pos)
            if found >= 0:
                return found + len(LOGIN_PROMPT)
            session._fail("serial console closed before login prompt")


def wait_for_probe(driver, session, start_pos, deadline):
    done_marker = b"WLCHK-DONE="
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            session._fail("timed out waiting for WLCHK-DONE")
        session._pump(min(0.2, remaining))

        found = session.text.find(done_marker, start_pos)
        if found >= 0:
            line_end = session.text.find(b"\n", found)
            if line_end >= 0:
                return line_end
            continue

        for marker in (b"Kernel panic",):
            index = session.text.find(marker, start_pos)
            if index >= 0:
                session._fail(
                    "fatal marker during probe: "
                    + line_containing(session, index)
                )

        prompt = session.text.find(LOGIN_PROMPT, start_pos)
        if prompt >= 0:
            # The shell returned before the probe finished: report the last
            # probe lines instead of waiting for the global timeout.
            session._fail("login shell returned before WLCHK-DONE")

        proc_status = session.proc.poll()
        if proc_status is not None:
            session._drain()
            found = session.text.find(done_marker, start_pos)
            if found >= 0:
                line_end = session.text.find(b"\n", found)
                if line_end >= 0:
                    return line_end
            session._fail(
                "QEMU exited with status {} before WLCHK-DONE".format(
                    proc_status
                )
            )
        if "serial" in session.eof:
            session._drain()
            found = session.text.find(done_marker, start_pos)
            if found >= 0:
                line_end = session.text.find(b"\n", found)
                if line_end >= 0:
                    return line_end
            session._fail("serial console closed before WLCHK-DONE")


def collect_blockers(text):
    blockers = []
    seen = set()
    for pattern in (
        rb"[^\n]*Assertion 'sigwait[^\n]*",
        rb"[^\n]*failed to map segment from shared object[^\n]*",
        rb"user@0\.service[^\n]*",
        rb"[^\n]*Failed to[^\n]*EnOSYS[^\n]*",
        rb"[^\n]*Function not implemented[^\n]*",
    ):
        for match in re.finditer(pattern, text):
            line = match.group(0).decode("utf-8", "replace").strip()
            if line and line not in seen:
                seen.add(line)
                blockers.append(line)
    for match in re.finditer(rb"kernel: enosys (\d+)", text):
        number = int(match.group(1))
        if number in seen:
            continue
        seen.add(number)
        name = SYSCALL_NAMES.get(number, "unknown")
        blockers.append("kernel missing syscall {} ({})".format(number, name))
    return blockers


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
            prefix="kernel-wayland-smoke-vars-", suffix=".fd"
        )
        os.close(fd)
        shutil.copyfile(ovmf_vars, vars_tmp)
        serial_file = open(serial_log, "wb")

        command = build_command(
            qemu_path, ovmf_code, vars_tmp, esp, rootfs, accel, bus
        )
        print(
            "wayland-smoke: booting {} with {} (timeout {:g}s)".format(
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
            print("wayland-smoke: " + text, flush=True)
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
            ("cgroup2", "/mnt/sys/fs/cgroup", "cgroup2"),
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

        command_line = systemd_command()
        print("wayland-smoke: starting systemd: " + command_line, flush=True)
        cursor = [len(session.raw)] * len(TERMINAL_QUERIES)
        session.send(command_line, command_line)
        wait_for_login(
            driver, session, position, deadline, cursor
        )
        print("wayland-smoke: login shell ready", flush=True)

        start_pos = len(session.text._text)
        print(
            "wayland-smoke: running {}".format(PROBE_COMMAND), flush=True
        )
        session.send(PROBE_COMMAND, PROBE_COMMAND)
        wait_for_probe(driver, session, start_pos, deadline)

        probe_text = bytes(session.text._text[start_pos:])
        markers = {}
        for match in re.finditer(
            rb"WLCHK-([A-Za-z0-9_-]+)=([A-Za-z0-9_-]+)", probe_text
        ):
            markers[match.group(1).decode("ascii")] = match.group(
                2
            ).decode("ascii")

        for name in sorted(markers):
            print(
                "wayland-smoke: {}={}".format(name, markers[name]),
                flush=True,
            )
        failed = []
        for name in REQUIRED_CHECKS:
            value = markers.get(name)
            if value != "ok":
                failed.append((name, value))

        if failed:
            detail = ", ".join(
                "{}={}".format(name, value if value is not None else "missing")
                for name, value in failed
            )
            full_text = bytes(session.text._text)
            blockers = collect_blockers(full_text)
            message = "required wayland checks failed: " + detail
            if blockers:
                message += "; blockers: " + " | ".join(blockers[:12])
            session._fail(message)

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
        print("usage: python3 wayland-smoke.py [ESP_DIR]", file=sys.stderr)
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
            "wayland-smoke: skipped ({} not found)".format(rootfs),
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
            "wayland-smoke: invalid ROOTFS_BUS={} (use virtio or nvme)".format(
                bus
            ),
            file=sys.stderr,
        )
        return 1
    serial_log = Path(
        os.environ.get(
            "SERIAL_LOG",
            rootfs.parent / "logs" / "wayland-smoke.log",
        )
    ).expanduser()
    try:
        timeout = float(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
    except ValueError:
        print(
            "wayland-smoke: invalid TIMEOUT: {}".format(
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
            "wayland-smoke: could not write SERIAL_LOG {}: {}".format(
                serial_log, exc
            ),
            file=sys.stderr,
        )
        return 1

    print(
        "wayland-smoke: rootfs {} (serial log {})".format(
            rootfs, serial_log
        ),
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
        print("wayland-smoke: FAILED: {}".format(exc), file=sys.stderr)
        print(
            "wayland-smoke: serial log: {}".format(serial_log),
            file=sys.stderr,
        )
        for line in exc.output:
            print("  " + line, file=sys.stderr)
        return 1
    print("wayland-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except KeyboardInterrupt:
        sys.exit(130)
