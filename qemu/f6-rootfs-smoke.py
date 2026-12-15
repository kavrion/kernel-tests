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

Set ``F6_SYSTEMD=1`` to boot the image as PID 1 with a lab configuration: the
virtio auto-mount is detached and mounted read-write again, ``/proc``, ``/sys``,
``/dev`` and ``/run`` are pre-mounted, and systemd runs through ``/usr/bin/env``
with ``container=docker``, ``TERM=dumb`` and console logging. Container mode
makes systemd skip the cgroup2/inner-API mounts the kernel cannot provide yet,
while the ``/run`` tmpfs keeps the mount-root statx check happy.

Set ``F6_SYSTEMD_NOCONTAINER=1`` to keep the same pre-mounts but drop
``container=docker``, so systemd runs as a host init and starts device units
such as ``dev-ttyS0.device`` and ``serial-getty@ttyS0`` (this flag implies
``F6_SYSTEMD=1``). ``F6_SYSTEMD_TERM`` (default ``dumb``) and
``F6_SYSTEMD_SHIM`` (default ``0``; ``1`` preloads
``/usr/local/lib/f6-sysconf.so``) tune the environment, and
``F6_SYSTEMD_XTGETTCAP`` (``auto``, ``0`` or ``1``) controls the terminal
capability replies injected on the serial console (XTGETTCAP name and the CSI
18 text-area size). Set ``F6_SYSTEMD_RAW=1`` for the old bare
``exec1 /usr/lib/systemd/systemd`` boot (it wins over
``F6_SYSTEMD_NOCONTAINER``), and ``F6_SYSTEMD_MARKER`` to override the success
marker. ``F6_STRESS=1`` runs the rootfs read-stress script instead
(``/usr/local/bin/f6-stress.sh``).

In the normal F6a attempts the image is only read: it is attached read-write
because the shell may mount it that way. Set ``ROOTFS_BUS=virtio`` (default) to use
virtio-blk, or ``ROOTFS_BUS=nvme`` for the NVMe path; the kernel auto-mounts the
virtio disk at ``/mnt`` when it finds ext4. QEMU is always stopped and the
temporary OVMF variables are removed. The raw serial stream is kept in
``cache/f6/f6-rootfs-smoke.log`` (or ``SERIAL_LOG``) so a failure leaves the
exact boot/exec output on disk.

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
    F6_SYSTEMD default 0; 1 boots /usr/lib/systemd/systemd as PID 1
    F6_SYSTEMD_NOCONTAINER default 0; 1 keeps the lab mounts but drops
                container=docker (implies F6_SYSTEMD=1)
    F6_SYSTEMD_RAW default 0; 1 keeps the bare PID-1 command and no lab mounts
    F6_SYSTEMD_TERM default dumb; TERM value for the lab environment
    F6_SYSTEMD_SHIM default 0; 1 preloads /usr/local/lib/f6-sysconf.so
    F6_SYSTEMD_XTGETTCAP default auto; auto answers the terminal name and
                text-area size probes in RAW and NOCONTAINER boots and when
                TERM is not dumb; 1 forces it, 0 disables it
    F6_SYSTEMD_LOG_LEVEL default info; systemd log level for the lab run
    F6_SYSTEMD_MARKER optional success marker (default "Startup finished in")
    F6_STRESS  default 0; 1 runs /usr/local/bin/f6-stress.sh after chroot
    QEMU_EXTRA_ARGS optional extra QEMU arguments (for example ``-nic none``
                or ``-trace enable=... -D file``); split with shlex
"""

import importlib.util
import os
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
DEFAULT_TIMEOUT = 180.0
DEFAULT_ACCEL = "tcg"

NVME_SERIAL = "f6root"
NVME_DRIVE_ID = "f6root"

MARKER_MOUNT = b"mount: status=0"
MARKER_CHROOT = b"chroot: status=0"
MARKER_SYSTEMD = b"systemd 262"
MARKER_FALLBACK = b"F6A-OK"
MARKER_SYSTEMD_BOOT = os.environ.get(
    "F6_SYSTEMD_MARKER", "Startup finished in"
).encode("ascii", "replace")
SYSTEMD_LOG_LEVEL = os.environ.get("F6_SYSTEMD_LOG_LEVEL", "info")
SYSTEMD_RAW = os.environ.get("F6_SYSTEMD_RAW", "0") == "1"
SYSTEMD_NOCONTAINER = (
    os.environ.get("F6_SYSTEMD_NOCONTAINER", "0") == "1"
)
# F6_SYSTEMD_NOCONTAINER is enough to select the systemd boot; it only changes
# the environment, not the pre-mounts.
SYSTEMD_MODE = (
    os.environ.get("F6_SYSTEMD", "0") == "1" or SYSTEMD_NOCONTAINER
)
SYSTEMD_TERM = os.environ.get("F6_SYSTEMD_TERM", "dumb")
SYSTEMD_SHIM = os.environ.get("F6_SYSTEMD_SHIM", "0") == "1"
_TERM_CHARS = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-"
)
if not SYSTEMD_TERM or any(ch not in _TERM_CHARS for ch in SYSTEMD_TERM):
    raise SystemExit(
        "f6-rootfs-smoke: invalid F6_SYSTEMD_TERM={!r}".format(SYSTEMD_TERM)
    )

# Terminal replies for the serial console. A host PID1 asks for the terminal
# name with XTGETTCAP and for the text-area size with CSI 18 t; without an
# answer the size probe blocks (the kernel's ppoll does not expire the wait).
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
_XTGETTCAP_MODE = os.environ.get("F6_SYSTEMD_XTGETTCAP", "auto").lower()
if _XTGETTCAP_MODE not in ("auto", "0", "1"):
    raise SystemExit(
        "f6-rootfs-smoke: invalid F6_SYSTEMD_XTGETTCAP={!r}".format(
            _XTGETTCAP_MODE
        )
    )
# systemd probes the terminal unless it runs in container mode: a bare PID 1
# has no TERM, and a host init (no container=) rewrites TERM and then asks the
# console for its name and size, blocking until both answers arrive.
SYSTEMD_XTGETTCAP = _XTGETTCAP_MODE == "1" or (
    _XTGETTCAP_MODE == "auto"
    and SYSTEMD_MODE
    and (SYSTEMD_RAW or SYSTEMD_NOCONTAINER or SYSTEMD_TERM != "dumb")
)

SYSTEMCTL_COMMAND = "exec /usr/bin/systemctl --version"
# The serial console echoes the command line, so the literal marker must not
# appear in it: bash builds F6A-OK through a command substitution.
BASH_COMMAND = 'exec /bin/bash -c "echo F6A-$(echo OK)"'

SYSTEMD_RAW_COMMAND = "exec1 /usr/lib/systemd/systemd"


def systemd_lab_command():
    """Build the lab PID-1 command line for the current environment.

    Container mode turns the fatal API mounts into no-ops (the kernel cannot
    provide every inner mount yet) and TERM=dumb keeps its logs simple. A
    host init rewrites TERM in fixup_environment() and probes the terminal
    regardless. stdout/stderr of PID 1 go to the console and
    --log-target=console keeps systemd logging there after the early PID1
    setup. Dropping container=docker keeps the same pre-mounts but lets
    systemd run as a host init, so device units are supported.
    """
    environment = [
        "SYSTEMD_COLORS=0",
        "SYSTEMD_LOG_TARGET=console",
        "SYSTEMD_LOG_LEVEL={}".format(SYSTEMD_LOG_LEVEL),
        "TERM={}".format(SYSTEMD_TERM),
    ]
    if not SYSTEMD_NOCONTAINER:
        environment.insert(0, "container=docker")
    if SYSTEMD_SHIM:
        environment.append("LD_PRELOAD=/usr/local/lib/f6-sysconf.so")
    # A host init switches the log target to journal-or-kmsg after the early
    # PID1 setup, which hides every later line from the serial console. The
    # --log-target=console option is parsed after that switch and keeps the
    # whole boot visible; it also keeps container-mode logs on the console.
    return (
        "exec1 /usr/bin/env {} "
        "/usr/lib/systemd/systemd --log-target=console"
    ).format(" ".join(environment))


SYSTEMD_LAB_COMMAND = systemd_lab_command()
STRESS_ROUNDS = os.environ.get("F6_STRESS_ROUNDS", "20")
if not STRESS_ROUNDS.isdigit() or int(STRESS_ROUNDS) <= 0:
    STRESS_ROUNDS = "20"
# The rootfs script spots repeated loader/systemd starts; keep this argument
# short because the interactive shell limits each argv entry to 128 bytes.
STRESS_COMMAND = (
    "exec /usr/bin/env F6_STRESS_ROUNDS={} "
    "/bin/bash /usr/local/bin/f6-stress.sh".format(STRESS_ROUNDS)
)
SYSTEMD_FAILURES = (
    b"Freezing execution.",
    b"Failed to mount API filesystems.",
    b"Detected unsupported legacy cgroup hierarchy",
    b"Failed to allocate manager object.",
    b"Exiting PID 1...",
    b"error while loading shared libraries",
    b"Kernel panic",
)

# (label, command, required marker) attempts in order. The first one proves a
# real systemd binary from the rootfs runs; the second is the documented
# environment fallback.
ATTEMPTS = (
    ("systemctl", SYSTEMCTL_COMMAND, MARKER_SYSTEMD),
    ("bash", BASH_COMMAND, MARKER_FALLBACK),
)
if SYSTEMD_MODE:
    ATTEMPTS = (
        (
            "systemd",
            SYSTEMD_RAW_COMMAND if SYSTEMD_RAW else SYSTEMD_LAB_COMMAND,
            MARKER_SYSTEMD_BOOT,
        ),
    )
if os.environ.get("F6_STRESS", "0") == "1":
    ATTEMPTS = (("stress", STRESS_COMMAND, b"F6-STRESS-OK"),)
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
    extra = os.environ.get("QEMU_EXTRA_ARGS", "").strip()
    if extra:
        command += shlex.split(extra)
    return command


def answer_terminal_queries(session, cursor):
    """Answer terminal probes seen on the raw serial stream.

    ``cursor`` keeps one scan position per query so every probe is answered
    exactly once. The replies are written to the serial input, which is the
    terminal side of /dev/console.
    """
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


def wait_for_result(
    driver,
    session,
    position,
    marker,
    description,
    fail_markers=(),
    terminal_cursor=None,
):
    """Wait for `marker`, failing fast on child exit or a fatal output line.

    The interactive `exec` builtin runs the image in a child and prints
    ``exec: status=N``, so a loader or execve error does not leave QEMU
    running until the global deadline. `fail_markers` covers PID-1 programs
    such as systemd that never return but print a fatal diagnostic (a frozen
    manager, a loader error or a kernel panic). QemuSession is reused,
    including its deadline and private pump helpers.
    """
    status_pattern = b"exec: status="
    while True:
        remaining = session.deadline - time.monotonic()
        if remaining <= 0:
            session._fail("timed out waiting for " + description)
        session._pump(min(0.2, remaining))

        if terminal_cursor is not None:
            answer_terminal_queries(session, terminal_cursor)

        end = session.text.find(marker, position)
        if end >= 0:
            return end + len(marker)

        for fail_marker in fail_markers:
            fail_start = session.text.find(fail_marker, position)
            if fail_start < 0:
                continue
            line_start = session.text._text.rfind(b"\n", position, fail_start)
            line_start = position if line_start < 0 else line_start + 1
            line_end = session.text.find(b"\n", fail_start)
            if line_end < 0:
                line_end = len(session.text._text)
            line = bytes(session.text._text[line_start:line_end]).decode(
                "utf-8", "replace"
            )
            session._fail(
                "fatal marker before {}: {}".format(description, line)
            )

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
        systemd_lab = SYSTEMD_MODE and not SYSTEMD_RAW
        stress = os.environ.get("F6_STRESS", "0") == "1"
        if auto_mounted and (systemd_lab or stress):
            # The boot path attaches the virtio image read-only. PID 1 needs
            # to write /etc, /var and /run state, so detach it and mount the
            # same superblock read-write through the shell mount builtin.
            print("f6-rootfs-smoke: remounting /mnt read-write", flush=True)
            session.send("umount /mnt", "umount /mnt")
            end = session.wait_for(
                b"umount: status=0", position, "umount status line"
            )
            position = session.wait_for(
                driver.PROMPT, end, "shell prompt after umount"
            )
            auto_mounted = False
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

        if stress:
            mounts = [("devtmpfs", "/mnt/dev", "devtmpfs")]
            for source, target, fstype in mounts:
                command = "mount {} {} {}".format(source, target, fstype)
                print("f6-rootfs-smoke: " + command, flush=True)
                session.send(command, command)
                end = session.wait_for(
                    b"mount: status=0", position, "mount status for " + target
                )
                position = session.wait_for(
                    driver.PROMPT, end, "shell prompt after " + target
                )

        if SYSTEMD_MODE:
            mounts = [
                ("proc", "/mnt/proc", "proc"),
                ("sysfs", "/mnt/sys", "sysfs"),
            ]
            if systemd_lab:
                # The kernel's statx only advertises STATX_ATTR_MOUNT_ROOT
                # for exact mount targets; systemd treats a successful probe
                # without the attribute as fatal. Make the three mandatory
                # inner mount points mounts so mount_one() skips them.
                # devtmpfs provides the /dev/pts and /dev/shm mount points;
                # mount it before its children so the overmount does not hide
                # them (the table keeps only the visible mount).
                mounts += [
                    ("cgroup2", "/mnt/sys/fs/cgroup", "cgroup2"),
                    ("devtmpfs", "/mnt/dev", "devtmpfs"),
                    ("devpts", "/mnt/dev/pts", "devpts"),
                    ("tmpfs", "/mnt/dev/shm", "tmpfs"),
                    ("tmpfs", "/mnt/run", "tmpfs"),
                ]
            else:
                mounts.append(("devtmpfs", "/mnt/dev", "devtmpfs"))
            for source, target, fstype in mounts:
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
        terminal_cursor = None
        if SYSTEMD_XTGETTCAP:
            terminal_cursor = [len(session.raw)] * len(TERMINAL_QUERIES)
        session.send(command_line, command_line)
        wait_for_result(
            driver,
            session,
            position,
            marker,
            "exec marker {!r}".format(marker),
            SYSTEMD_FAILURES if SYSTEMD_MODE else (),
            terminal_cursor=terminal_cursor,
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
