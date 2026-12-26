#!/usr/bin/env python3
"""PS/2/VGA keyboard smoke over the live installer TUI.

Boots the Kavrion live ISO in QEMU/OVMF with the default VGA and PS/2
keyboard devices, attaches a temporary target disk and drives the gum-based
xinstall TUI through the QEMU HMP monitor (`sendkey`).

The test guards the fbcon/evdev console translation path: Enter and keypad
Enter must produce CR in raw mode, and cursor/navigation keys must produce the
terminal escape sequences expected by the TUI. It verifies:

1. Enter selects the default disk and reaches "Install mode".
2. Down + Enter selects the second install mode and reaches "System
   language".
3. Keypad Enter selects the default language and reaches "Keyboard layout".
4. Down + Up + Enter returns to the first layout and reaches "Timezone".
5. The remaining configurator prompts accept their defaults through the wipe
   confirmation warning (hostname, username/password, profile, desktop,
   extras, virtualization, NetworkManager).

The test stops at the destructive wipe confirmation so it never repartitions
the temporary disk; the unattended install and installed boot are covered by
`libvirt-live-smoke.py --phase all`.

The TUI renders to the framebuffer console and mirrors its serial output, so
the serial log is used for synchronization while the keys travel exclusively
through the PS/2 path. The final screen is captured with HMP `screendump` and
must be monochrome console text (no colored bands or leftover boot pattern).

Usage:
    python3 ps2-tui-smoke.py [ISO]

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    QEMU_IMG   default qemu-img
    ACCEL      default kvm when /dev/kvm is usable, otherwise tcg
    CPUS       default 4
    MEMORY     default 8G
    TIMEOUT    default 180 seconds for the whole session
    SERIAL_LOG optional path; when set, the raw serial stream is written there
"""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_OVMF_CODE = "/usr/share/edk2/x64/OVMF_CODE.4m.fd"
DEFAULT_OVMF_VARS = "/usr/share/edk2/x64/OVMF_VARS.4m.fd"
DEFAULT_QEMU = "qemu-system-x86_64"
DEFAULT_QEMU_IMG = "qemu-img"
DEFAULT_TIMEOUT = 240.0
DEFAULT_CPUS = "4"
DEFAULT_MEMORY = "8G"
DISK_SIZE = "8G"


class Failure(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def default_accel():
    if os.access("/dev/kvm", os.R_OK | os.W_OK):
        return "kvm"
    return "tcg"


def require_file(path, label):
    if not path.is_file():
        raise Failure("{} not found: {}".format(label, path))


def run_command(command, **kwargs):
    try:
        return subprocess.run(command, check=True, **kwargs)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise Failure("command failed: {}: {}".format(" ".join(command), exc))


def monitor_send(monitor_path, command, timeout=5.0):
    deadline = time.monotonic() + timeout
    while True:
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            client.connect(str(monitor_path))
            break
        except OSError:
            client.close()
            if time.monotonic() >= deadline:
                raise Failure("could not connect to QEMU monitor socket")
            time.sleep(0.05)
    try:
        client.settimeout(0.2)
        try:
            client.recv(4096)
        except OSError:
            pass
        client.sendall((command + "\n").encode("ascii"))
        time.sleep(0.15)
        try:
            response = client.recv(4096)
        except OSError:
            response = b""
        if b"unknown command" in response or b"invalid parameter" in response:
            raise Failure(
                "QEMU monitor rejected '{}': {}".format(
                    command, response.decode("utf-8", "replace").strip()
                )
            )
    finally:
        client.close()


def check_monochrome_ppm(path):
    data = Path(path).read_bytes()
    parts = data.split(b"\n", 3)
    if len(parts) != 4 or parts[0] != b"P6" or parts[2] != b"255":
        raise Failure("invalid screendump PPM header: {}".format(path))
    dimensions = parts[1].split()
    if len(dimensions) != 2:
        raise Failure("invalid screendump dimensions")
    width = int(dimensions[0])
    height = int(dimensions[1])
    pixels = parts[3]
    if width <= 0 or height <= 0 or len(pixels) < width * height * 3:
        raise Failure("invalid screendump pixel data")
    colored = 0
    text_pixels = 0
    for offset in range(0, width * height * 3, 3):
        red = pixels[offset]
        green = pixels[offset + 1]
        blue = pixels[offset + 2]
        if red != green or green != blue:
            colored += 1
        elif red > 0x40:
            text_pixels += 1
    if colored != 0:
        raise Failure(
            "framebuffer console is not monochrome ({} colored pixels)".format(
                colored
            )
        )
    if text_pixels < 64:
        raise Failure(
            "framebuffer console rendered too few foreground pixels ({})".format(
                text_pixels
            )
        )


def read_serial(path):
    try:
        return Path(path).read_bytes().decode("utf-8", "replace")
    except OSError:
        return ""


def strip_terminal_sequences(text):
    """Drop ANSI/VT escape sequences and control bytes for text matching."""
    out = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char == "\x1b":
            index += 1
            if index >= length:
                break
            kind = text[index]
            if kind == "[":
                index += 1
                while index < length and not ("@" <= text[index] <= "~"):
                    index += 1
                index += 1
            elif kind in ("]", "P", "^", "_"):
                index += 1
                while index < length:
                    if text[index] == "\x07":
                        index += 1
                        break
                    if text[index] == "\x1b" and index + 1 < length and text[index + 1] == "\\":
                        index += 2
                        break
                    index += 1
            else:
                index += 1
            continue
        if char == "\x9b":
            index += 1
            while index < length and not ("@" <= text[index] <= "~"):
                index += 1
            index += 1
            continue
        if char in ("\r", "\x08", "\x07"):
            out.append(" ")
        elif char == "\n" or char == "\t" or ord(char) >= 0x20:
            out.append(char)
        index += 1
    return "".join(out)


def wait_for(path, text, timeout, proc, description):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if text in strip_terminal_sequences(read_serial(path)):
            return
        if proc.poll() is not None:
            raise Failure(
                "QEMU exited while waiting for {} (status {})".format(
                    description, proc.returncode
                )
            )
        time.sleep(0.15)
    tail = strip_terminal_sequences(read_serial(path))[-2000:]
    raise Failure(
        "timed out waiting for {} (missing '{}'); serial tail:\n{}".format(
            description, text, tail
        )
    )


def run_smoke(iso, ovmf_code, ovmf_vars, qemu, qemu_img, accel, cpus, memory,
              timeout, serial_log):
    if not iso.is_file():
        raise Failure("ISO image not found: {}".format(iso))
    require_file(ovmf_code, "OVMF_CODE")
    require_file(ovmf_vars, "OVMF_VARS")
    if shutil.which(qemu) is None:
        raise Failure("QEMU not found: {}".format(qemu))
    if shutil.which(qemu_img) is None:
        raise Failure("qemu-img not found: {}".format(qemu_img))

    workdir = Path(tempfile.mkdtemp(prefix="kavrion-ps2-tui-"))
    proc = None
    serial_path = workdir / "serial.log"
    monitor_path = workdir / "monitor.sock"
    disk_path = workdir / "target.qcow2"
    vars_path = workdir / "OVMF_VARS.fd"
    try:
        run_command(
            [qemu_img, "create", "-f", "qcow2", str(disk_path), DISK_SIZE],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        shutil.copyfile(ovmf_vars, vars_path)

        command = [
            qemu,
            "-machine",
            "q35",
            "-accel",
            accel,
            "-cpu",
            "host" if accel == "kvm" else "max",
            "-smp",
            cpus,
            "-m",
            memory,
            "-drive",
            "if=pflash,format=raw,readonly=on,file={}".format(ovmf_code),
            "-drive",
            "if=pflash,format=raw,file={}".format(vars_path),
            "-drive",
            "file={},media=cdrom,readonly=on".format(iso),
            "-drive",
            "file={},if=virtio,format=qcow2".format(disk_path),
            "-display",
            "none",
            "-serial",
            "file:{}".format(serial_path),
            "-monitor",
            "unix:{},server,nowait".format(monitor_path),
            "-no-reboot",
        ]
        print(
            "ps2-tui-smoke: booting {} with {} -smp {} -m {}".format(
                iso, accel, cpus, memory
            ),
            flush=True,
        )
        try:
            proc = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )
        except OSError as exc:
            raise Failure("could not start QEMU: {}".format(exc)) from exc

        wait_for(
            serial_path,
            "Select the installation disk",
            timeout,
            proc,
            "installer disk prompt",
        )
        for marker in ("kernel: ps2 ready devices=", "kernel: fbcon ok"):
            if marker not in read_serial(serial_path):
                raise Failure("missing expected boot line: {}".format(marker))

        actions = [
            ("ret", "Install mode", "Enter on disk selection"),
            (None, None, "settle"),
            ("down", None, "Down arrow on install mode"),
            ("ret", "System language", "Down+Enter on install mode"),
            (None, None, "settle"),
            ("kp_enter", "Keyboard layout", "keypad Enter on language"),
            (None, None, "settle"),
            ("down", None, "Down arrow on keyboard layout"),
            ("up", None, "Up arrow on keyboard layout"),
            ("ret", "Timezone", "Enter on keyboard layout"),
            (None, None, "settle"),
            ("ret", "Hostname (default: x)", "Enter on timezone"),
            ("ret", "Username", "Enter on hostname"),
            ("x", None, "type username"),
            ("ret", "User password", "Enter on username"),
            ("x", None, "type password"),
            ("ret", "Repeat the password", "Enter on password"),
            ("x", None, "type repeated password"),
            ("ret", "Package profile", "Enter on repeated password"),
            (None, None, "settle"),
            ("ret", "Desktop environment", "Enter on package profile"),
            (None, None, "settle"),
            ("ret", "Extra packages to install now", "Enter on desktop environment"),
            (None, None, "settle"),
            ("ret", "Install the virtualization stack", "Enter on extra packages"),
            (None, None, "settle"),
            ("ret", "Enable NetworkManager on first boot?", "Enter on virtualization confirm"),
            (None, None, "settle"),
            ("ret", "Dualboot: X will be installed", "Enter on NetworkManager confirm"),
        ]
        for key, expected, description in actions:
            if key is None:
                time.sleep(0.5)
                continue
            monitor_send(monitor_path, "sendkey {}".format(key))
            time.sleep(0.4)
            if expected is not None:
                wait_for(serial_path, expected, 20.0, proc, description)
                print(
                    "ps2-tui-smoke: {} -> {}".format(description, expected),
                    flush=True,
                )
        screen_path = workdir / "screen.ppm"
        monitor_send(monitor_path, "screendump {}".format(screen_path))
        deadline = time.monotonic() + 5.0
        while not screen_path.is_file() and time.monotonic() < deadline:
            time.sleep(0.05)
        if not screen_path.is_file():
            raise Failure("QEMU did not produce the screendump")
        time.sleep(0.1)
        check_monochrome_ppm(screen_path)
        screenshot_env = os.environ.get("SCREENSHOT")
        if screenshot_env:
            shutil.copyfile(screen_path, Path(screenshot_env).expanduser())
        print("ps2-tui-smoke: OK", flush=True)
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
            if proc.stderr is not None:
                proc.stderr.close()
        if serial_log is not None:
            try:
                shutil.copyfile(serial_path, serial_log)
            except OSError as exc:
                print(
                    "ps2-tui-smoke: could not save SERIAL_LOG: {}".format(exc),
                    file=sys.stderr,
                )
        shutil.rmtree(workdir, ignore_errors=True)


def main(argv):
    if len(argv) > 2:
        print("usage: python3 ps2-tui-smoke.py [ISO]", file=sys.stderr)
        return 1
    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    iso_arg = (
        argv[1]
        if len(argv) == 2
        else os.environ.get("ISO")
    )
    if iso_arg:
        iso = Path(iso_arg).expanduser()
    else:
        candidates = sorted((workspace / "out").glob("kavrion-live-final*/*.iso"))
        if not candidates:
            candidates = sorted((workspace / "out").glob("*/*.iso"))
        if not candidates:
            print(
                "ps2-tui-smoke: no ISO given and none found under out/",
                file=sys.stderr,
            )
            return 1
        iso = candidates[-1]

    ovmf_code = Path(
        os.environ.get("OVMF_CODE", DEFAULT_OVMF_CODE)
    ).expanduser()
    ovmf_vars = Path(
        os.environ.get("OVMF_VARS", DEFAULT_OVMF_VARS)
    ).expanduser()
    qemu = os.environ.get("QEMU", DEFAULT_QEMU)
    qemu_img = os.environ.get("QEMU_IMG", DEFAULT_QEMU_IMG)
    accel = os.environ.get("ACCEL", default_accel())
    cpus = os.environ.get("CPUS", DEFAULT_CPUS)
    memory = os.environ.get("MEMORY", DEFAULT_MEMORY)
    serial_log = os.environ.get("SERIAL_LOG")
    try:
        timeout = float(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
    except ValueError:
        print("ps2-tui-smoke: invalid TIMEOUT", file=sys.stderr)
        return 1
    if timeout <= 0:
        print("ps2-tui-smoke: TIMEOUT must be positive", file=sys.stderr)
        return 1
    try:
        run_smoke(
            iso,
            ovmf_code,
            ovmf_vars,
            qemu,
            qemu_img,
            accel,
            cpus,
            memory,
            timeout,
            Path(serial_log).expanduser() if serial_log else None,
        )
    except Failure as exc:
        print("ps2-tui-smoke: FAILED: {}".format(exc.message), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("ps2-tui-smoke: interrupted", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
