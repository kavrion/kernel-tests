#!/usr/bin/env python3
"""MBR/GPT partition smoke test for the F3 extra block.

Creates two 32 MiB temporary disk images:

    * MBR: ``sfdisk`` with one Linux partition (type 83) starting at sector
      2048 and 32768 sectors long.
    * GPT: ``sgdisk -n 1:2048:32767 -t 1:8300``.

Both partitions are formatted in place with
``mkfs.ext4 -F -E offset=<bytes> -d <dir>`` (no loop device and no root). The
source tree contains ``hello.txt`` (``hello from partition``) and ``subdir/``.
The smoke boots the staged ESP with QEMU/OVMF and the image as a legacy
virtio-blk disk, then drives the serial shell:

    ls /mnt              -> hello.txt / subdir
    cat /mnt/hello.txt   -> hello from partition

When the initramfs contains the optional BusyBox fixture, the smoke also drives
the block-device interface through the shell ``bb`` builtin:

    bb stat -c %F /dev/vda1              -> block special file
    bb stat -c %t:%T /dev/vda1           -> major/minor (0:0 is valid)
    bb mkdir -p /mnt2
    bb mount -n -t ext4 /dev/vda1 /mnt2  -> mount by source
    bb cat /mnt2/hello.txt               -> hello from partition
    bb umount -n /mnt2

Without BusyBox those extra checks are skipped with a warning; the automatic
``/mnt`` checks still run. This smoke always builds a partitioned image, so it
exercises ``/dev/vda1``; the whole-disk fallback (``/dev/vda``) is covered by
``ext4-smoke.py`` instead.

The kernel must read the partition table and mount the first partition at
``/mnt`` (``kernel-fs::partition::read_partitions``). Success prints
``partition-smoke: MBR OK`` and ``partition-smoke: GPT OK``.

The test is skipped with a warning and exit code 0 when ``sfdisk``, ``sgdisk``
or ``mkfs.ext4`` are missing (install util-linux, gdisk and e2fsprogs). Missing
QEMU, OVMF or ESP and a failing image or boot are errors.

Usage:
    python3 partition-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 60 seconds per boot (MBR and GPT get a fresh one)
    ACCEL      default tcg
    SERIAL_LOG optional path; both raw serial streams are appended in order
"""

import importlib.util
import os
import shutil
import signal
import struct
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

DISK_SIZE = 32 * 1024 * 1024
SECTOR_SIZE = 512
PARTITION_START = 2048
MBR_PARTITION_SECTORS = 32768
GPT_PARTITION_LAST = 32767
PARTITION_OFFSET = PARTITION_START * SECTOR_SIZE
FS_BLOCK_SIZE = 4096

LINUX_FS_TYPE = 0x83
LINUX_FS_GUID = bytes.fromhex("af3dc60f838472478e793d69d8477de4")
GPT_SIGNATURE = b"EFI PART"
EXT4_MAGIC_OFFSET = 1024 + 0x38

MARKER_HELLO = b"hello from partition"
MARKER_HELLO_TXT = b"hello.txt"
MARKER_SUBDIR = b"subdir"
MARKER_BLOCK = b"block special file"
MARKER_BB_OK = b"bb: status=0"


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


def read_at(driver, path, offset, size, layout):
    """Read *size* bytes at *offset* and fail with a clear diagnostic."""
    try:
        with path.open("rb") as image:
            image.seek(offset)
            data = image.read(size)
    except OSError as exc:
        raise driver.Failure(
            "{}: could not read {}: {}".format(layout, path, exc)
        ) from exc
    if len(data) != size:
        raise driver.Failure(
            "{}: short read at offset {} in {} ({} of {} bytes)".format(
                layout, offset, path, len(data), size
            )
        )
    return data


def check_mbr_table(driver, path):
    """Verify the DOS label and the expected Linux partition entry."""
    sector = read_at(driver, path, 0, SECTOR_SIZE, "MBR")
    if sector[510:512] != b"\x55\xaa":
        raise driver.Failure(
            "MBR: missing 0x55AA boot signature (sfdisk did not write a "
            "DOS label)"
        )
    if sector[450] != LINUX_FS_TYPE:
        raise driver.Failure(
            "MBR: partition 1 type is 0x{:02x}, expected 0x83".format(
                sector[450]
            )
        )
    start, sectors = struct.unpack_from("<II", sector, 454)
    if start != PARTITION_START or sectors != MBR_PARTITION_SECTORS:
        raise driver.Failure(
            "MBR: partition 1 is start={} size={}, expected start={} "
            "size={}".format(
                start, sectors, PARTITION_START, MBR_PARTITION_SECTORS
            )
        )


def check_gpt_table(driver, path):
    """Verify the GPT header and the expected Linux partition entry."""
    header = read_at(driver, path, SECTOR_SIZE, SECTOR_SIZE, "GPT")
    if header[:8] != GPT_SIGNATURE:
        raise driver.Failure(
            "GPT: missing 'EFI PART' signature at LBA 1 (sgdisk did not "
            "write a GPT)"
        )
    header_size = struct.unpack_from("<I", header, 12)[0]
    if header_size < 92 or header_size > SECTOR_SIZE:
        raise driver.Failure(
            "GPT: invalid header size {}".format(header_size)
        )
    entry_count = struct.unpack_from("<I", header, 80)[0]
    entry_size = struct.unpack_from("<I", header, 84)[0]
    entries_lba = struct.unpack_from("<Q", header, 72)[0]
    if entry_count < 1 or entry_size < 128:
        raise driver.Failure(
            "GPT: invalid entry count/size {}/{}".format(
                entry_count, entry_size
            )
        )
    entry = read_at(
        driver, path, entries_lba * SECTOR_SIZE, 128, "GPT"
    )
    if entry[:16] != LINUX_FS_GUID:
        raise driver.Failure(
            "GPT: partition 1 type is not Linux filesystem (8300)"
        )
    first, last = struct.unpack_from("<QQ", entry, 32)
    if first != PARTITION_START or last != GPT_PARTITION_LAST:
        raise driver.Failure(
            "GPT: partition 1 is {}:{}, expected {}:{}".format(
                first, last, PARTITION_START, GPT_PARTITION_LAST
            )
        )


def check_ext4_superblock(driver, path, layout):
    """Check the ext4 magic at the partition offset (no loop or mount)."""
    magic = read_at(
        driver,
        path,
        PARTITION_OFFSET + EXT4_MAGIC_OFFSET,
        2,
        layout,
    )
    if magic != b"\x53\xef":
        raise driver.Failure(
            "{}: ext4 superblock magic missing at image offset {} "
            "(mkfs.ext4 -E offset failed?)".format(
                layout, PARTITION_OFFSET + EXT4_MAGIC_OFFSET
            )
        )


def run_tool(driver, command, what, stdin_text=None):
    """Run an external image tool and report failures with its output."""
    try:
        result = subprocess.run(
            command,
            input=stdin_text,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except OSError as exc:
        raise driver.Failure(
            "could not run {}: {}".format(what, exc)
        ) from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip()
        raise driver.Failure(
            "{} failed with status {}{}".format(
                what, exc.returncode, ": " + detail if detail else ""
            )
        ) from exc
    return result.stdout


def create_disk(driver, tools, path, layout):
    """Create the MBR or GPT disk image and validate its partition table."""
    try:
        with path.open("wb") as image:
            image.truncate(DISK_SIZE)
    except OSError as exc:
        raise driver.Failure(
            "could not create {} image {}: {}".format(layout, path, exc)
        ) from exc

    if layout == "MBR":
        script = "start={},size={},type=83\n".format(
            PARTITION_START, MBR_PARTITION_SECTORS
        )
        run_tool(
            driver,
            [
                tools["sfdisk"],
                "--quiet",
                "--label",
                "dos",
                str(path),
            ],
            "sfdisk (MBR)",
            script,
        )
        check_mbr_table(driver, path)
    else:
        run_tool(
            driver,
            [
                tools["sgdisk"],
                "-o",
                "-n",
                "1:{}:{}".format(PARTITION_START, GPT_PARTITION_LAST),
                "-t",
                "1:8300",
                str(path),
            ],
            "sgdisk (GPT)",
        )
        check_gpt_table(driver, path)


def format_partition(driver, mkfs, root, image, sectors, layout):
    """Format the partition in place with mkfs.ext4 -E offset."""
    blocks = sectors * SECTOR_SIZE // FS_BLOCK_SIZE
    if blocks <= 0 or blocks * FS_BLOCK_SIZE != sectors * SECTOR_SIZE:
        raise driver.Failure(
            "{}: partition size {} sectors is not a multiple of {} "
            "bytes".format(layout, sectors, FS_BLOCK_SIZE)
        )
    command = [
        mkfs,
        "-q",
        "-F",
        "-b",
        str(FS_BLOCK_SIZE),
        "-E",
        "offset={}".format(PARTITION_OFFSET),
        "-d",
        str(root),
        str(image),
        str(blocks),
    ]
    run_tool(driver, command, "mkfs.ext4 ({})".format(layout))
    check_ext4_superblock(driver, image, layout)
    return blocks


def has_busybox(esp):
    """Return True when the staged initramfs contains /bin/busybox."""
    cpio = esp / "EFI" / "BOOT" / "initramfs.cpio"
    try:
        return b"bin/busybox" in cpio.read_bytes()
    except OSError:
        return False


def run_shell_command(driver, session, position, layout, command, markers):
    """Send one shell command, require every marker and the next prompt."""
    description = "{} {}".format(layout, command)
    session.send(command, description)
    ends = [
        session.wait_for(
            marker,
            position,
            "{} output ({!r})".format(description, marker),
        )
        for marker in markers
    ]
    return session.wait_for(
        driver.PROMPT, max(ends), "{} shell prompt".format(description)
    )


def build_fs_tree(driver, workdir):
    """Create the ext4 source tree shared by both images."""
    root = workdir / "root"
    try:
        (root / "subdir").mkdir(parents=True)
        (root / "hello.txt").write_text(
            "hello from partition\n", encoding="ascii"
        )
    except OSError as exc:
        raise driver.Failure(
            "could not prepare the ext4 source tree: {}".format(exc)
        ) from exc
    return root


def boot_layout(
    driver,
    layout,
    image,
    esp,
    ovmf_code,
    ovmf_vars,
    qemu_path,
    accel,
    timeout,
    serial_log,
    serial_mode,
    busybox,
):
    """Boot one disk image and check the mounted first partition."""
    vars_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        try:
            fd, vars_tmp = tempfile.mkstemp(
                prefix="kernel-partition-vars-", suffix=".fd"
            )
            os.close(fd)
            shutil.copyfile(ovmf_vars, vars_tmp)
        except OSError as exc:
            raise driver.Failure(
                "{}: could not prepare OVMF variables: {}".format(
                    layout, exc
                )
            ) from exc

        if serial_log is not None:
            try:
                serial_file = open(serial_log, serial_mode)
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
            "-drive",
            "if=none,id=disk,file={},format=raw".format(image),
            "-device",
            "virtio-blk-pci,disable-modern=on,drive=disk",
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]

        print(
            "partition-smoke: booting {} disk with {} "
            "(timeout {:g}s)".format(layout, accel, timeout),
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
            driver.PROMPT, 0, "{} shell prompt ('kernel> ')".format(layout)
        )

        print("partition-smoke: {} ls /mnt".format(layout), flush=True)
        session.send("ls /mnt", "{} ls /mnt".format(layout))
        ends = [
            session.wait_for(
                marker,
                position,
                "{} ls /mnt output ({!r})".format(layout, marker),
            )
            for marker in (MARKER_HELLO_TXT, MARKER_SUBDIR)
        ]
        position = session.wait_for(
            driver.PROMPT,
            max(ends),
            "{} shell prompt after ls /mnt".format(layout),
        )

        print(
            "partition-smoke: {} cat /mnt/hello.txt".format(layout),
            flush=True,
        )
        session.send(
            "cat /mnt/hello.txt",
            "{} cat /mnt/hello.txt".format(layout),
        )
        end = session.wait_for(
            MARKER_HELLO,
            position,
            "{} cat output ('hello from partition')".format(layout),
        )
        position = session.wait_for(
            driver.PROMPT,
            end,
            "{} shell prompt after cat".format(layout),
        )

        if busybox:
            print(
                "partition-smoke: {} stat /dev/vda1".format(layout),
                flush=True,
            )
            position = run_shell_command(
                driver,
                session,
                position,
                layout,
                "bb stat -c %F /dev/vda1",
                (MARKER_BLOCK, MARKER_BB_OK),
            )
            # Major/minor may legitimately be 0 in this kernel; only require
            # that stat can format them.
            position = run_shell_command(
                driver,
                session,
                position,
                layout,
                "bb stat -c %t:%T /dev/vda1",
                (MARKER_BB_OK,),
            )
            position = run_shell_command(
                driver,
                session,
                position,
                layout,
                "bb mkdir -p /mnt2",
                (MARKER_BB_OK,),
            )
            print(
                "partition-smoke: {} mount -t ext4 /dev/vda1 /mnt2".format(
                    layout
                ),
                flush=True,
            )
            position = run_shell_command(
                driver,
                session,
                position,
                layout,
                "bb mount -n -t ext4 /dev/vda1 /mnt2",
                (MARKER_BB_OK,),
            )
            position = run_shell_command(
                driver,
                session,
                position,
                layout,
                "bb cat /mnt2/hello.txt",
                (MARKER_HELLO, MARKER_BB_OK),
            )
            print(
                "partition-smoke: {} umount /mnt2".format(layout),
                flush=True,
            )
            position = run_shell_command(
                driver,
                session,
                position,
                layout,
                "bb umount -n /mnt2",
                (MARKER_BB_OK,),
            )
        else:
            print(
                "partition-smoke: {} block-device checks skipped "
                "(no /bin/busybox in initramfs)".format(layout),
                flush=True,
            )

        driver.stop_qemu(proc)
        proc = None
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


def run_smoke(
    driver,
    esp,
    ovmf_code,
    ovmf_vars,
    qemu,
    accel,
    timeout,
    serial_log=None,
):
    """Build both images and run one boot per layout. Returns False on skip."""
    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent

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

    tools = {}
    missing = []
    for name in ("sfdisk", "sgdisk", "mkfs.ext4"):
        path = shutil.which(name)
        if path is None:
            missing.append(name)
        else:
            tools[name] = path
    if missing:
        print(
            "partition-smoke: skipped (missing {}; install util-linux, "
            "gdisk and e2fsprogs)".format(", ".join(missing)),
            flush=True,
        )
        return False

    qemu_path = shutil.which(qemu)
    if qemu_path is None:
        raise driver.Failure(
            "QEMU not found: {} (install qemu or set QEMU)".format(qemu)
        )

    busybox = has_busybox(esp)
    if not busybox:
        print(
            "partition-smoke: /dev/vda1 and mount-by-source checks skipped "
            "(no /bin/busybox in the initramfs)",
            flush=True,
        )

    workdir = None
    try:
        try:
            workdir = Path(
                tempfile.mkdtemp(prefix="kernel-partition-smoke-")
            )
        except OSError as exc:
            raise driver.Failure(
                "could not create temporary directory: {}".format(exc)
            ) from exc

        root = build_fs_tree(driver, workdir)
        images = (
            ("MBR", workdir / "mbr.img", MBR_PARTITION_SECTORS),
            (
                "GPT",
                workdir / "gpt.img",
                GPT_PARTITION_LAST - PARTITION_START + 1,
            ),
        )
        for layout, image, sectors in images:
            create_disk(driver, tools, image, layout)
            blocks = format_partition(
                driver, tools["mkfs.ext4"], root, image, sectors, layout
            )
            print(
                "partition-smoke: {} image ready ({} sectors, {} blocks "
                "of {})".format(
                    layout, sectors, blocks, FS_BLOCK_SIZE
                ),
                flush=True,
            )

        for index, (layout, image, _) in enumerate(images):
            boot_layout(
                driver,
                layout,
                image,
                esp,
                ovmf_code,
                ovmf_vars,
                qemu_path,
                accel,
                timeout,
                serial_log,
                "ab" if index else "wb",
                busybox,
            )
            print(
                "partition-smoke: {} OK".format(layout), flush=True
            )
    finally:
        if workdir is not None:
            try:
                shutil.rmtree(workdir)
            except OSError:
                pass
    return True


def main(argv):
    if len(argv) > 2:
        print(
            "usage: python3 partition-smoke.py [ESP_DIR]", file=sys.stderr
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

    serial_log = None
    serial_log_env = os.environ.get("SERIAL_LOG")
    if serial_log_env:
        serial_log = Path(serial_log_env).expanduser()

    try:
        timeout = float(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
    except ValueError:
        print(
            "partition-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "partition-smoke: TIMEOUT must be greater than zero",
            file=sys.stderr,
        )
        return 1

    try:
        driver = load_driver()
    except (OSError, ImportError, RuntimeError) as exc:
        print(
            "partition-smoke: FAILED: could not load interactive-smoke.py: "
            "{}".format(exc),
            file=sys.stderr,
        )
        return 1

    for signum in (signal.SIGTERM, signal.SIGHUP):
        try:
            signal.signal(signum, driver.interrupt_on_signal)
        except (OSError, ValueError):
            pass

    try:
        completed = run_smoke(
            driver,
            esp,
            ovmf_code,
            ovmf_vars,
            qemu,
            accel,
            timeout,
            serial_log,
        )
    except driver.Failure as exc:
        print(
            "partition-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("partition-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("partition-smoke: interrupted", file=sys.stderr)
        return 1

    if not completed:
        return 0
    print("partition-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
