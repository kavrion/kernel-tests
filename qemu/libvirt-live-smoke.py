#!/usr/bin/env python3
"""Libvirt UEFI acceptance smoke for the X (Kavrion) live ISO.

Creates temporary libvirt domains (q35, OVMF_CODE.4m.fd + own NVRAM, virtio
block, virtio-gpu, virtio-rng, xHCI, SATA CD-ROM, PS/2 input and virtio net)
with private qcow2 disks and cidata, without touching any user domain or
personal UUID. It validates:

1. UEFI live boot with the Kavrion kernel from the ISO (ISO9660 + SquashFS +
   loop + overlay), live shell commands and branding.
2. Unattended `xinstall` core installation driven by cidata over the live
   serial console, including poweroff.
3. Boot of the installed disk alone (no ISO or cidata) to the login prompt,
   user `x`/`kavrion`, Kavrion `/proc/version` and X branding.

Usage:
    python3 libvirt-live-smoke.py --iso PATH [--phase all|live|auto|installed]
        [--workdir DIR] [--keep] [--uri qemu:///system] [--memory-mib 14336]
        [--disk-gib 24] [--timeout-live 120] [--timeout-install 900]

Only the Python standard library is used. Requires `virsh` with access to the
libvirt system URI and OVMF 4m firmware.
"""

import argparse
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

OVMF_CODE_CANDIDATES = (
    "/usr/share/edk2/x64/OVMF_CODE.4m.fd",
    "/usr/share/OVMF/OVMF_CODE_4M.fd",
    "/usr/share/OVMF/OVMF_CODE.fd",
)
OVMF_VARS_CANDIDATES = (
    "/usr/share/edk2/x64/OVMF_VARS.4m.fd",
    "/usr/share/OVMF/OVMF_VARS_4M.fd",
    "/usr/share/OVMF/OVMF_VARS.fd",
)

ANSI_RE = re.compile(
    rb"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)"
    rb"|\x1b\[[0-?]*[ -/]*[@-~]"
    rb"|\x1b[@-Z\\-_]"
    rb"|\x1b[()][A-Za-z0-9]"
)


class SmokeFailure(Exception):
    pass


class VirtualMachine:
    def __init__(self, args, name_suffix, workdir, serial_log, disk_path, vars_path, iso=None, cidata=None):
        self.args = args
        self.name = "kavrion-smoke-{}-{}".format(os.getpid(), name_suffix)
        self.workdir = workdir
        self.serial_log = serial_log
        self.disk_path = disk_path
        self.vars_path = vars_path
        self.iso = iso
        self.cidata = cidata
        self.xml_path = workdir / "{}.xml".format(self.name)
        self.uuid = str(uuid.uuid4())
        self.console = None
        self.console_reader = None
        self.sock = None
        self.reader_thread = None
        self.reader_stop = threading.Event()
        self.started_at = None
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        probe.bind(("127.0.0.1", 0))
        self.tcp_port = probe.getsockname()[1]
        probe.close()

    def virsh(self, *args, check=True, capture=True, timeout=60):
        cmd = ["virsh", "-c", self.args.uri]
        cmd.extend(args)
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.STDOUT if capture else None,
            text=True,
            timeout=timeout,
        )
        if check and proc.returncode != 0:
            raise SmokeFailure(
                "command failed ({}): {}: {}".format(
                    proc.returncode, " ".join(cmd), proc.stdout or ""
                )
            )
        return proc

    def render_xml(self):
        memory = int(self.args.memory_mib) * 1024
        drive_xml = """
    <disk type='file' device='disk'>
      <driver name='qemu' type='qcow2' discard='unmap'/>
      <source file='{disk}'/>
      <target dev='vda' bus='virtio'/>
      <boot order='1'/>
    </disk>""".format(disk=escape(str(self.disk_path)))
        if self.cidata is not None:
            drive_xml += """
    <disk type='file' device='disk'>
      <driver name='qemu' type='raw'/>
      <source file='{cidata}'/>
      <target dev='vdb' bus='virtio'/>
    </disk>""".format(cidata=escape(str(self.cidata)))
        cdrom_xml = ""
        if self.iso is not None:
            cdrom_xml = """
    <disk type='file' device='cdrom'>
      <driver name='qemu' type='raw'/>
      <source file='{iso}'/>
      <target dev='sda' bus='sata'/>
      <readonly/>
      <boot order='2'/>
    </disk>
    <controller type='sata' index='0'/>""".format(iso=escape(str(self.iso)))
        return """<domain type='kvm'>
  <name>{name}</name>
  <uuid>{uuid}</uuid>
  <memory unit='KiB'>{memory}</memory>
  <currentMemory unit='KiB'>{memory}</currentMemory>
  <vcpu placement='static'>4</vcpu>
  <os firmware='efi'>
    <type arch='x86_64' machine='q35'>hvm</type>
    <firmware>
      <feature enabled='no' name='enrolled-keys'/>
      <feature enabled='no' name='secure-boot'/>
    </firmware>
    <loader readonly='yes' type='pflash' format='raw'>{code}</loader>
    <nvram template='{vars_template}' templateFormat='raw' format='raw'>{vars}</nvram>
  </os>
  <features>
    <acpi/>
    <apic/>
    <vmport state='off'/>
  </features>
  <cpu mode='host-passthrough' check='none' migratable='on'/>
  <clock offset='utc'>
    <timer name='rtc' tickpolicy='catchup'/>
    <timer name='pit' tickpolicy='delay'/>
    <timer name='hpet' present='no'/>
  </clock>
  <on_poweroff>destroy</on_poweroff>
  <on_reboot>restart</on_reboot>
  <on_crash>destroy</on_crash>
  <devices>
    <emulator>{emulator}</emulator>{drives}{cdrom}
    <controller type='usb' index='0' model='qemu-xhci' ports='15'/>
    <interface type='network'>
      <source network='default'/>
      <model type='virtio'/>
    </interface>
    <serial type='tcp'>
      <source mode='bind' host='127.0.0.1' service='{port}'/>
      <protocol type='raw'/>
      <target type='isa-serial' port='0'>
        <model name='isa-serial'/>
      </target>
    </serial>
    <input type='mouse' bus='ps2'/>
    <input type='keyboard' bus='ps2'/>
    <graphics type='vnc' port='-1' autoport='yes' listen='127.0.0.1'/>
    <video>
      <model type='virtio' heads='1' primary='yes' device='virtio-vga'/>
    </video>
    <rng model='virtio'>
      <backend model='random'>/dev/urandom</backend>
    </rng>
    <memballoon model='virtio'/>
  </devices>
</domain>
""".format(
            name=self.name,
            uuid=self.uuid,
            memory=memory,
            code=escape(self.args.ovmf_code),
            vars_template=escape(self.args.ovmf_vars),
            vars=escape(str(self.vars_path)),
            emulator=escape(self.args.emulator),
            drives=drive_xml,
            cdrom=cdrom_xml,
            port=self.tcp_port,
        )

    def socket_path(self):
        return "/tmp/{}.sock".format(self.name)

    def define_and_start(self):
        self.xml_path.write_text(self.render_xml())
        self.serial_log.write_bytes(b"")
        os.chmod(self.serial_log, 0o666)
        self.virsh("define", str(self.xml_path))
        self.start()

    def start(self):
        self.virsh("start", self.name)
        self.started_at = time.monotonic()
        deadline = time.monotonic() + 10
        last_error = None
        while time.monotonic() < deadline:
            try:
                sock = socket.create_connection(("127.0.0.1", self.tcp_port), timeout=1)
                sock.settimeout(0.5)
                self.sock = sock
                break
            except OSError as error:
                last_error = error
                time.sleep(0.05)
        if self.sock is None:
            raise SmokeFailure(
                "could not connect to serial chardev on port {}: {}".format(
                    self.tcp_port, last_error
                )
            )
        self.reader_stop.clear()

        def reader():
            log = open(self.serial_log, "ab", buffering=0)
            try:
                while not self.reader_stop.is_set():
                    try:
                        chunk = self.sock.recv(65536)
                        if not chunk:
                            break
                        log.write(chunk)
                    except socket.timeout:
                        continue
                    except OSError:
                        break
            finally:
                log.close()

        self.reader_thread = threading.Thread(target=reader, daemon=True)
        self.reader_thread.start()

    def destroy(self):
        self.close_console()
        self.virsh("destroy", self.name, check=False, timeout=30)

    def undefine(self):
        self.close_console()
        result = self.virsh(
            "undefine", self.name, "--nvram", check=False, capture=True, timeout=60
        )
        if result.returncode != 0:
            self.virsh("undefine", self.name, check=False, capture=True, timeout=60)

    def close_console(self):
        if self.sock is not None:
            self.reader_stop.set()
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
        if self.reader_thread is not None:
            self.reader_thread.join(timeout=2)
            self.reader_thread = None
        if self.console is not None:
            try:
                if self.console.stdin:
                    self.console.stdin.close()
            except OSError:
                pass
            try:
                self.console.terminate()
                self.console.wait(timeout=5)
            except Exception:
                try:
                    self.console.kill()
                except Exception:
                    pass
            self.console = None

    def state(self):
        proc = self.virsh("domstate", self.name, check=False, capture=True, timeout=30)
        if proc.returncode != 0:
            return "unknown"
        return (proc.stdout or "").strip()

    def wait_off(self, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            state = self.state()
            if state in ("shut off", "unknown"):
                return True
            time.sleep(1)
        return False

    def read_log(self):
        try:
            data = self.serial_log.read_bytes()
        except OSError:
            return b""
        return data

    def wait_for(self, patterns, timeout, description=None):
        if isinstance(patterns, (bytes, str)):
            patterns = [patterns]
        encoded = [p.encode() if isinstance(p, str) else p for p in patterns]
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            raw = self.read_log()
            clean = strip_ansi(raw)
            for pattern in encoded:
                if pattern in clean:
                    return pattern
            time.sleep(0.3)
        raise SmokeFailure(
            "timed out after {:.0f}s waiting for {}{}; serial tail:\n{}".format(
                timeout,
                description or " or ".join(repr(p) for p in patterns),
                "",
                tail_text(self.read_log(), 4000),
            )
        )

    def send(self, data, per_byte=0.004):
        if self.sock is None:
            return
        if isinstance(data, str):
            data = data.encode()
        for byte in data:
            try:
                self.sock.sendall(bytes([byte]))
            except OSError:
                return
            if per_byte:
                time.sleep(per_byte)

    def command(self, command, marker, timeout=20, per_byte=0.003):
        token = "__{}__".format(marker)
        token_bytes = token.encode()
        self.send("echo {}; {}; echo {}\r".format(token, command, token), per_byte)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            clean = strip_ansi(self.read_log())
            # Match marker lines as standalone lines. Interactive shells (zsh
            # ZLE) may echo the typed command line regardless of stty -echo;
            # that line contains the marker as a substring, never as its own
            # line once cols is wide enough.
            lines = clean.replace(b"\r", b"\n").split(b"\n")
            positions = [
                index
                for index, line in enumerate(lines)
                if line.strip() == token_bytes
            ]
            if len(positions) >= 2:
                chunk = b"\n".join(lines[positions[0] + 1 : positions[-1]])
                return chunk.strip()
            time.sleep(0.2)
        raise SmokeFailure(
            "command timed out: {!r}; serial tail:\n{}".format(
                command, tail_text(self.read_log(), 3000)
            )
        )


def escape(value):
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("'", "&apos;")
        .replace('"', "&quot;")
    )


def shell_quote(value):
    return "'" + value.replace("'", "'\"'\"'") + "'"


def strip_ansi(data):
    return ANSI_RE.sub(b"", data)


def tail_text(data, limit):
    text = strip_ansi(data).decode("utf-8", errors="replace")
    if len(text) > limit:
        text = "..." + text[-limit:]
    return text


def find_first(candidates):
    for candidate in candidates:
        if Path(candidate).is_file():
            return candidate
    return None


def run_or_fail(cmd, timeout=300):
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise SmokeFailure("command failed: {}: {}".format(" ".join(cmd), proc.stdout))
    return proc.stdout or ""


def make_cidata(workdir, json_path, json_text):
    json_path.write_text(json_text)
    image = workdir / "cidata.img"
    size = 16 * 1024 * 1024
    with open(image, "wb") as handle:
        handle.truncate(size)
    mkfs = shutil.which("mkfs.fat") or shutil.which("mkfs.vfat")
    if not mkfs:
        raise SmokeFailure("mkfs.fat/mkfs.vfat is required for the cidata image")
    run_or_fail([mkfs, "-n", "cidata", str(image)])
    mcopy = shutil.which("mcopy")
    if not mcopy:
        raise SmokeFailure("mcopy is required for the cidata image")
    env_path = workdir / "x-install.env"
    env_path.write_text("X_AUR_TOOLS=0\n")
    run_or_fail([mcopy, "-i", str(image), str(json_path), "::x-install.json"])
    run_or_fail([mcopy, "-i", str(image), str(env_path), "::x-install.env"])
    os.chmod(image, 0o666)
    return image


def stop_installer_and_get_shell(vm, timeout):
    # The live tty1 autologin starts the interactive installer. Interrupt the
    # TUI (or an auto-aborted installer) and wait for the autologged shell.
    vm.wait_for(
        [
            b"Reached target Multi-User System",
            b"X (Kavrion) (tty1)",
            b"X Installer",
            b"Select the installation disk",
        ],
        timeout,
        "live userspace ready",
    )
    deadline = time.monotonic() + timeout
    retry_answered = False
    last_interrupt = 0.0
    while time.monotonic() < deadline:
        clean = strip_ansi(vm.read_log())
        if b"Retry the scan?" in clean and not retry_answered:
            vm.send("n", per_byte=0.02)
            time.sleep(0.4)
            if b"Retry the scan?" in strip_ansi(vm.read_log()):
                vm.send("\r", per_byte=0)
            retry_answered = True
        shell_ready = b"xinstall finished" in clean or b"[root@x ~]#" in clean or b"root@x" in clean
        now = time.monotonic()
        if shell_ready:
            vm.send("echo __LIVE_SHELL__\r", per_byte=0.004)
            time.sleep(0.4)
            clean = strip_ansi(vm.read_log())
            if clean.count(b"__LIVE_SHELL__") >= 2:
                vm.send("stty -echo cols 400 rows 100 2>/dev/null; echo __STTY_OK__\r", per_byte=0.002)
                time.sleep(0.4)
                return
        elif now - last_interrupt >= 0.8:
            vm.send("\x03", per_byte=0)
            last_interrupt = now
        time.sleep(0.5)
    raise SmokeFailure(
        "could not reach live shell; serial tail:\n{}".format(tail_text(vm.read_log(), 4000))
    )

def check_live_phase(vm, args):
    print("libvirt-smoke: waiting for live boot", flush=True)
    vm.wait_for("X (Kavrion): overlay ready", args.timeout_live, "live overlay ready")
    stop_installer_and_get_shell(vm, args.timeout_live)

    output = vm.command(
        "cat /proc/version; echo __P1; uname -s; echo __P2; cat /etc/issue; echo __P3; "
        "grep -E '^(NAME|PRETTY_NAME|ID|ID_LIKE)=' /etc/os-release; echo __P4; "
        "ls /dev/sr0 /dev/vda /dev/loop0 /dev/loop-control; echo __P5",
        "LIVE_CHECK",
        timeout=30,
    )
    clean = strip_ansi(vm.read_log())
    for forbidden in (
        b"Linux version",
        b"no devices in /dev",
        b"no ext4 root",
        b"target is busy",
    ):
        if forbidden in clean:
            raise SmokeFailure("live serial log contains forbidden text {!r}".format(forbidden))
    version_line = output.split(b"__P1")[0].strip()
    if b"Kavrion version 0.1.0-kavrion (Kavrion) #1 Kavrion 0.1.0" not in version_line:
        raise SmokeFailure("unexpected live /proc/version: {!r}".format(version_line))
    if b"Linux version" in output:
        raise SmokeFailure("live /proc/version exposes Linux version")
    uname = output.split(b"__P1", 1)[1].split(b"__P2")[0].strip()
    if uname != b"Linux":
        raise SmokeFailure("unexpected live uname -s: {!r}".format(uname))
    issue = output.split(b"__P2", 1)[1].split(b"__P3")[0].strip()
    if b"X (Kavrion)" not in issue:
        raise SmokeFailure("unexpected live /etc/issue: {!r}".format(issue))
    osrel = output.split(b"__P3", 1)[1].split(b"__P4")[0]
    for expected in (b'NAME="X"', b'PRETTY_NAME="X"', b"ID=x", b"ID_LIKE=arch"):
        if expected not in osrel:
            raise SmokeFailure("live os-release missing {}: {!r}".format(expected, osrel))
    devices = output.split(b"__P4", 1)[1].split(b"__P5")[0]
    for node in (b"/dev/sr0", b"/dev/vda", b"/dev/loop0", b"/dev/loop-control"):
        if node not in devices:
            raise SmokeFailure("live device missing {}: {!r}".format(node, devices))
    screenshot = vm.workdir / "live-screen.ppm"
    proc = vm.virsh("screenshot", vm.name, str(screenshot), check=False, timeout=30)
    if proc.returncode == 0 and screenshot.exists() and screenshot.stat().st_size > 0:
        print("libvirt-smoke: live screenshot saved ({})".format(screenshot), flush=True)
    else:
        print("libvirt-smoke: warning: live screenshot unavailable", flush=True)
    print("libvirt-smoke: live phase OK", flush=True)


def check_autoinstall_phase(vm, args):
    print("libvirt-smoke: waiting for live boot before unattended install", flush=True)
    vm.wait_for("X (Kavrion): overlay ready", args.timeout_live, "live overlay ready")
    stop_installer_and_get_shell(vm, args.timeout_live)
    print("libvirt-smoke: running autoinstall from cidata (core)", flush=True)
    vm.send(
        "export KAVRION_AUTO=1 X_POWEROFF=1; /usr/share/kavrion/installer/autoinstall.sh\r",
        per_byte=0.002,
    )
    deadline = time.monotonic() + args.timeout_install
    installed = False
    while time.monotonic() < deadline:
        clean = strip_ansi(vm.read_log())
        if b"KAVRION_INSTALL_DONE" in clean:
            installed = True
            break
        if vm.state() == "shut off":
            # The guest powers off immediately after printing the completion
            # marker; give the serial reader thread time to drain the final
            # buffered output before declaring the install failed.
            drain_deadline = time.monotonic() + 10.0
            while time.monotonic() < drain_deadline:
                clean = strip_ansi(vm.read_log())
                if b"KAVRION_INSTALL_DONE" in clean:
                    installed = True
                    break
                time.sleep(0.1)
            break
        if b"error:" in clean and b"autoinstall: install.sh rc=" in clean:
            pass
        time.sleep(2)
    clean = strip_ansi(vm.read_log())
    if not installed:
        raise SmokeFailure(
            "autoinstall did not finish; serial tail:\n{}".format(tail_text(vm.read_log(), 8000))
        )
    for forbidden in (
        b"target is busy",
        b"warning: target filesystems busy",
        b"no devices in /dev",
        b"no ext4 root",
        b"autoinstall: error:",
    ):
        if forbidden in clean:
            raise SmokeFailure(
                "autoinstall serial log contains forbidden text {!r}:\n{}".format(
                    forbidden, tail_text(vm.read_log(), 8000)
                )
            )
    if vm.state() != "shut off":
        vm.wait_off(60)
    print("libvirt-smoke: autoinstall phase OK", flush=True)


def check_installed_phase(vm, args):
    print("libvirt-smoke: waiting for installed system boot", flush=True)
    vm.wait_for(
        [b"X (Kavrion): root mounted", b"X (Kavrion) (tty1)", b"login:"],
        args.timeout_install,
        "installed boot progress",
    )
    vm.wait_for(b"login:", args.timeout_install, "installed login prompt")
    time.sleep(1.0)
    vm.send("x\r", per_byte=0.02)
    vm.wait_for(b"Password:", 30, "installed password prompt")
    vm.send("kavrion\r", per_byte=0.02)
    # Wait for the shell prompt / MOTD then run verification commands.
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        time.sleep(0.5)
        vm.send("echo __INSTALLED_SHELL__\r", per_byte=0.004)
        time.sleep(1.0)
        clean = strip_ansi(vm.read_log())
        if clean.count(b"__INSTALLED_SHELL__") >= 2:
            break
    else:
        raise SmokeFailure(
            "installed login did not reach a shell; serial tail:\n{}".format(
                tail_text(vm.read_log(), 4000)
            )
        )
    # Disable echo and widen the terminal before using the marker-based
    # command helper, otherwise the echoed command line itself contains both
    # markers and is mistaken for the command output.
    before_stty = len(vm.read_log())
    vm.send("stty -echo cols 400 rows 100 2>/dev/null; echo __STTY_OK__\r", per_byte=0.002)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if b"__STTY_OK__" in strip_ansi(vm.read_log()[before_stty:]):
            break
        time.sleep(0.2)
    time.sleep(0.3)
    output = vm.command(
        "cat /proc/version; echo __P1; uname -s; echo __P2; cat /etc/issue; echo __P3; "
        "grep -E '^(NAME|PRETTY_NAME|ID|ID_LIKE)=' /etc/os-release; echo __P4; "
        "id -un; echo __P5; cat /proc/cmdline; echo __P6",
        "INSTALLED_CHECK",
        timeout=30,
    )
    version_line = output.split(b"__P1")[0].strip()
    if b"Kavrion version 0.1.0-kavrion (Kavrion) #1 Kavrion 0.1.0" not in version_line:
        raise SmokeFailure("unexpected installed /proc/version: {!r}".format(version_line))
    issue = output.split(b"__P2", 1)[1].split(b"__P3")[0].strip()
    if b"X (Kavrion)" not in issue:
        raise SmokeFailure("unexpected installed /etc/issue: {!r}".format(issue))
    osrel = output.split(b"__P3", 1)[1].split(b"__P4")[0]
    for expected in (b'NAME="X"', b'PRETTY_NAME="X"', b"ID=x", b"ID_LIKE=arch"):
        if expected not in osrel:
            raise SmokeFailure("installed os-release missing {}: {!r}".format(expected, osrel))
    user = output.split(b"__P4", 1)[1].split(b"__P5")[0].strip()
    if user != b"x":
        raise SmokeFailure("installed login user is {!r}".format(user))
    clean = strip_ansi(vm.read_log())
    for forbidden in (
        b"no devices in /dev",
        b"no ext4 root",
        b"target is busy",
        b"Linux version",
    ):
        if forbidden in clean:
            raise SmokeFailure("installed serial log contains forbidden text {!r}".format(forbidden))
    print("libvirt-smoke: installed phase OK", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--iso", required=True)
    parser.add_argument("--phase", choices=("all", "live", "auto", "installed"), default="all")
    parser.add_argument("--workdir", default=None)
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--uri", default="qemu:///system")
    parser.add_argument("--memory-mib", type=int, default=14336)
    parser.add_argument("--disk-gib", type=int, default=24)
    parser.add_argument("--timeout-live", type=float, default=120.0)
    parser.add_argument("--timeout-install", type=float, default=1200.0)
    parser.add_argument("--emulator", default="/usr/bin/qemu-system-x86_64")
    args = parser.parse_args()

    iso = Path(args.iso).resolve()
    if not iso.is_file():
        raise SystemExit("libvirt-smoke: ISO not found: {}".format(iso))
    args.ovmf_code = find_first(OVMF_CODE_CANDIDATES)
    args.ovmf_vars = find_first(OVMF_VARS_CANDIDATES)
    if not args.ovmf_code or not args.ovmf_vars:
        raise SystemExit("libvirt-smoke: OVMF 4m firmware not found")

    if shutil.which("virsh") is None:
        print("libvirt-smoke: SKIP (virsh not installed)", flush=True)
        return 0
    probe = subprocess.run(
        ["virsh", "-c", args.uri, "uri"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if probe.returncode != 0:
        print("libvirt-smoke: SKIP (cannot connect to {}: {})".format(
            args.uri, (probe.stdout or "").strip()), flush=True)
        return 0
    if shutil.which("script") is None:
        raise SystemExit("libvirt-smoke: util-linux script is required for serial input")
    if shutil.which("qemu-img") is None:
        raise SystemExit("libvirt-smoke: qemu-img is required")

    timestamp = time.strftime("%Y%m%d-%H%M%S")
    if args.workdir:
        workdir = Path(args.workdir).resolve()
    else:
        workdir = Path("/tmp/kavrion-libvirt-smoke-{}-{}".format(os.getpid(), timestamp))
    workdir.mkdir(parents=True, exist_ok=True)
    os.chmod(workdir, 0o777)

    disk = workdir / "disk.qcow2"
    if not disk.exists():
        run_or_fail(["qemu-img", "create", "-f", "qcow2", str(disk), "{}G".format(args.disk_gib)])
        os.chmod(disk, 0o666)
    json_file = workdir / "x-install.json"
    cidata = make_cidata(
        workdir,
        json_file,
        '{"disk":"/dev/vda","mode":"wipe","esp_size":"2","hostname":"kavrion-smoke",'
        '"username":"x","password":"kavrion","language":"en","locale":"en_US.UTF-8",'
        '"keyboard":"us","timezone":"UTC","profile":"core","desktop":"none",'
        '"virtualization":"no","networkmanager":"yes","kernel":"kavrion-kernel",'
        '"bootloader":"systemd-boot","backend":"xpm","encryption":"no"}\n',
    )

    vms = []
    failure = None
    exit_code = 0
    try:
        if args.phase in ("all", "live"):
            vars_live = workdir / "vars-live.fd"
            shutil.copyfile(args.ovmf_vars, vars_live)
            os.chmod(vars_live, 0o666)
            log_live = workdir / "live-serial.log"
            log_live.touch()
            os.chmod(log_live, 0o666)
            vm = VirtualMachine(
                args, "live", workdir, log_live, disk, vars_live, iso=iso
            )
            vms.append(vm)
            vm.define_and_start()
            try:
                check_live_phase(vm, args)
            finally:
                vm.destroy()
                vm.undefine()

        if args.phase in ("all", "auto"):
            vars_auto = workdir / "vars-auto.fd"
            shutil.copyfile(args.ovmf_vars, vars_auto)
            os.chmod(vars_auto, 0o666)
            log_auto = workdir / "autoinstall-serial.log"
            log_auto.touch()
            os.chmod(log_auto, 0o666)
            vm = VirtualMachine(
                args, "auto", workdir, log_auto, disk, vars_auto, iso=iso, cidata=cidata
            )
            vms.append(vm)
            vm.define_and_start()
            try:
                check_autoinstall_phase(vm, args)
            finally:
                vm.destroy()
                vm.undefine()

        if args.phase in ("all", "installed", "auto"):
            if args.phase == "installed":
                # Requires an already installed disk in workdir.
                pass
            vars_inst = workdir / "vars-installed.fd"
            shutil.copyfile(args.ovmf_vars, vars_inst)
            os.chmod(vars_inst, 0o666)
            log_inst = workdir / "installed-serial.log"
            log_inst.touch()
            os.chmod(log_inst, 0o666)
            vm = VirtualMachine(
                args, "installed", workdir, log_inst, disk, vars_inst
            )
            vms.append(vm)
            vm.define_and_start()
            try:
                check_installed_phase(vm, args)
            finally:
                vm.destroy()
                vm.undefine()
    except SmokeFailure as exc:
        failure = exc
    finally:
        for vm in vms:
            try:
                vm.destroy()
                vm.undefine()
            except Exception:
                pass
        for suffix in ("live", "auto", "installed"):
            sock = "/tmp/kavrion-smoke-{}-{}.sock".format(os.getpid(), suffix)
            try:
                os.unlink(sock)
            except OSError:
                pass
        if failure is None:
            print("libvirt-smoke: OK (artifacts: {})".format(workdir), flush=True)
            if not args.keep:
                shutil.rmtree(workdir, ignore_errors=True)
            exit_code = 0
        else:
            print("libvirt-smoke: FAILED: {}".format(failure), file=sys.stderr, flush=True)
            print("libvirt-smoke: artifacts kept in {}".format(workdir), file=sys.stderr)
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
