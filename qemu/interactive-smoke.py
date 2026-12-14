#!/usr/bin/env python3
"""Interactive shell smoke test for the kernel over the QEMU serial console.

Boots the staged ESP with QEMU/OVMF, waits for the userland shell prompt, runs a
few commands through the serial line (including fork/wait and fork/exec/wait
cycles) and checks their output. With BUSYBOX=1 and the local busybox fixture
present it also runs the `bb` builtin, requires its version banner and finally
runs `bsh` (non-interactive BusyBox ash) requiring `hi` and `bsh: status=0`.
Uses only the Python standard library (no pexpect).

Usage:
    python3 interactive-smoke.py [ESP_DIR]

ESP_DIR defaults to <workspace>/esp, where <workspace> is three directories
above this script (qemu -> kernel-tests -> repos -> workspace).

Environment:
    OVMF_CODE  default /usr/share/edk2/x64/OVMF_CODE.4m.fd
    OVMF_VARS  default /usr/share/edk2/x64/OVMF_VARS.4m.fd
    QEMU       default qemu-system-x86_64
    TIMEOUT    default 60 seconds for the whole session (boot + commands)
    ACCEL      default tcg
    BUSYBOX    default 0; 1 runs the busybox command sequence when the local
               fixture exists
    SERIAL_LOG optional path; when set, the raw serial stream is written there
"""

import os
import selectors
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
DEFAULT_TIMEOUT = 60.0
DEFAULT_ACCEL = "tcg"

PROMPT = b"kernel> "

# Commands sent after the prompt, in order. Each entry is
# (command, expected markers, human-readable description, wait for next prompt).
# Markers may appear in any order; all of them must be seen before the next
# command is sent. The fork and run entries wait for the prompt after both
# markers so that the next command (including `exit`) is only sent once the
# shell is ready again.
COMMANDS = (
    ("ls", (b"hello.txt",), "ls output ('hello.txt')", False),
    (
        "cat /hello.txt",
        (b"hello from tmpfs",),
        "cat output ('hello from tmpfs')",
        False,
    ),
    ("pid", (b"pid 1",), "pid output ('pid 1')", False),
    (
        "fork",
        (b"child pid 2", b"wait pid=2 status=7"),
        "fork output ('child pid 2' and 'wait pid=2 status=7')",
        True,
    ),
    (
        "run",
        (b"hello from exec", b"run: status=0"),
        "run output ('hello from exec' and 'run: status=0')",
        True,
    ),
)

# Optional busybox sequence, sent after the regular commands and before `exit`
# when BUSYBOX=1 and the local binary exists. Each entry is
# (command, expected markers, description, diagnostic). Every command waits for
# the next prompt so all applets are measured even when an earlier one fails;
# required missing markers fail the run at the end. The diagnostic entry only
# reports missing markers.
BUSYBOX_COMMANDS = (
    (
        "bb",
        (b"BusyBox v1.35.0",),
        "busybox banner ('BusyBox v1.35.0')",
        False,
    ),
    (
        "bb echo hello",
        (b"\nhello\n", b"bb: status=0"),
        "busybox echo ('hello' and 'bb: status=0')",
        False,
    ),
    (
        "bb cat /hello.txt",
        (b"hello from tmpfs", b"bb: status=0"),
        "busybox cat ('hello from tmpfs' and 'bb: status=0')",
        False,
    ),
    (
        "bb ls /",
        (b"hello.txt", b"bb: status=0"),
        "busybox ls ('hello.txt' and 'bb: status=0'), diagnostic",
        True,
    ),
    (
        "bsh",
        (b"\nhi\n", b"bsh: status=0"),
        "busybox ash ('hi' and 'bsh: status=0')",
        False,
    ),
)

# Final command: after this the shell exits and the kernel reports PID 1's
# status on the serial console.
EXIT_COMMAND = (
    "exit",
    (b"kernel: userland exit status=0",),
    "exit status line",
    False,
)

MAX_STDERR = 64 * 1024
READ_SIZE = 64 * 1024
# The guest may not enable the 16550 FIFO, so sending a whole line at once can
# overrun the receive register. Pace the bytes through the emulated UART.
SEND_BYTE_DELAY = 0.02


class Failure(Exception):
    """A test failure with an optional console tail for diagnostics."""

    def __init__(self, message, output=None):
        super().__init__(message)
        self.message = message
        self.output = list(output or ())


class AnsiFilter:
    """Incrementally strip ANSI/VT escape sequences from a byte stream.

    Escape sequences may be split across reads, so the parser keeps its state
    between calls. Newlines and tabs are preserved; other C0 controls are
    dropped. This makes prompt matching robust against firmware color/clear
    sequences and other terminal control output.

    Kernel timer-preemption lines (`kernel: preempt <n> from=<pid> to=<pid>`)
    are asynchronous: the IRQ can print one between two user `write` syscalls,
    splitting a marker such as `child pid 2` across the log line. They are
    removed from the marker stream and recorded in `preempt_lines`; callers
    that need them use `QemuSession.wait_for_preemption()`. The raw serial log
    (`SERIAL_LOG`) still receives every byte.
    """

    _GROUND = 0
    _ESC = 1
    _ESC_INTERMEDIATE = 2
    _CSI = 3
    _STRING = 4
    _STRING_ESC = 5

    _PREEMPT_PREFIX = b"kernel: preempt "

    def __init__(self):
        self._text = bytearray()
        self._state = self._GROUND
        self._match = bytearray()
        self._skipping_preempt = False
        self._preempt_line = bytearray()
        self.preemptions = 0
        self.preempt_lines = []

    def _emit(self, byte):
        """Append one ground-state byte, dropping complete preempt lines."""
        if self._skipping_preempt:
            self._preempt_line.append(byte)
            if byte == 0x0A:
                # Drop the whole line including its newline. If the log was
                # injected mid-line, this rejoins the user fragments; if it
                # started at a line boundary, the previous newline stays.
                self.preempt_lines.append(bytes(self._preempt_line))
                self.preemptions += 1
                self._preempt_line.clear()
                self._skipping_preempt = False
            return

        if self._match:
            self._match.append(byte)
            prefix = self._PREEMPT_PREFIX
            length = len(self._match)
            if self._match == prefix[:length]:
                if length == len(prefix):
                    self._preempt_line = bytearray(self._match)
                    self._match.clear()
                    self._skipping_preempt = True
                return
            # Not the prefix: release the buffered bytes verbatim.
            self._text.extend(self._match)
            self._match.clear()
            return

        if byte == self._PREEMPT_PREFIX[0]:
            self._match.append(byte)
        else:
            self._text.append(byte)

    def feed(self, data):
        for byte in data:
            state = self._state
            if state == self._GROUND:
                if byte == 0x1B:
                    self._state = self._ESC
                elif byte == 0x9B:
                    self._state = self._CSI
                elif byte in (0x90, 0x98, 0x9D, 0x9E, 0x9F):
                    self._state = self._STRING
                elif byte < 0x20 and byte not in (0x09, 0x0A, 0x0D):
                    continue
                elif byte == 0x7F:
                    continue
                else:
                    self._emit(byte)
            elif state == self._ESC:
                if byte == 0x5B:  # '['
                    self._state = self._CSI
                elif byte in (0x50, 0x58, 0x5D, 0x5E, 0x5F):
                    self._state = self._STRING
                elif 0x20 <= byte <= 0x2F:
                    self._state = self._ESC_INTERMEDIATE
                elif byte == 0x1B:
                    self._state = self._ESC
                else:
                    self._state = self._GROUND
            elif state == self._ESC_INTERMEDIATE:
                if not 0x20 <= byte <= 0x2F:
                    self._state = self._GROUND
            elif state == self._CSI:
                if 0x40 <= byte <= 0x7E:
                    self._state = self._GROUND
                elif byte == 0x1B:
                    self._state = self._ESC
            elif state == self._STRING:
                if byte == 0x07:
                    self._state = self._GROUND
                elif byte == 0x1B:
                    self._state = self._STRING_ESC
            else:  # _STRING_ESC
                if byte == 0x5C:  # '\\'
                    self._state = self._GROUND
                elif byte != 0x1B:
                    self._state = self._STRING

    def find(self, pattern, start):
        return self._text.find(pattern, start)

    def tail_lines(self, count=40):
        text = self._text.decode("utf-8", "replace")
        lines = text.splitlines()
        return lines[-count:]

    def preempt_tail(self, count=8):
        return [
            line.decode("utf-8", "replace").rstrip("\n")
            for line in self.preempt_lines[-count:]
        ]


class QemuSession:
    """Non-blocking serial reader/writer for a QEMU stdio serial session."""

    def __init__(self, proc, deadline, serial_log=None):
        self.proc = proc
        self.deadline = deadline
        self.selector = selectors.DefaultSelector()
        self.text = AnsiFilter()
        # Raw serial bytes before ANSI filtering. Terminal query responders
        # need the exact escape sequences, which AnsiFilter removes.
        self.raw = bytearray()
        self.stderr = bytearray()
        self.eof = set()
        self.serial_log = serial_log

        for stream, label in ((proc.stdout, "serial"), (proc.stderr, "stderr")):
            if stream is None:
                continue
            os.set_blocking(stream.fileno(), False)
            self.selector.register(stream.fileno(), selectors.EVENT_READ, label)

    # -- output -----------------------------------------------------------

    def _accept(self, key, chunk):
        if not chunk:
            self.eof.add(key.data)
            try:
                self.selector.unregister(key.fd)
            except (KeyError, ValueError):
                pass
            return
        if key.data == "serial":
            self.raw.extend(chunk)
            if self.serial_log is not None:
                try:
                    self.serial_log.write(chunk)
                    self.serial_log.flush()
                except OSError:
                    self.serial_log = None
            self.text.feed(chunk)
        else:
            self.stderr.extend(chunk)
            if len(self.stderr) > MAX_STDERR:
                del self.stderr[:-MAX_STDERR]

    def _pump(self, timeout):
        fd_map = self.selector.get_map()
        if not fd_map:
            if timeout > 0:
                time.sleep(min(timeout, 0.05))
            return
        try:
            events = self.selector.select(timeout)
        except OSError:
            events = []
        for key, _ in events:
            try:
                chunk = os.read(key.fd, READ_SIZE)
            except BlockingIOError:
                continue
            except OSError:
                chunk = b""
            self._accept(key, chunk)

    def _drain(self):
        # QEMU has exited: consume whatever is still buffered in the pipes.
        for _ in range(1024):
            progressed = False
            for key in list(self.selector.get_map().values()):
                try:
                    chunk = os.read(key.fd, READ_SIZE)
                except BlockingIOError:
                    continue
                except OSError:
                    chunk = b""
                self._accept(key, chunk)
                progressed = True
            if not progressed:
                return

    def diagnostics(self):
        lines = self.text.tail_lines(40)
        preempt_lines = self.text.preempt_tail(8)
        if preempt_lines:
            lines.append("--- kernel preempt log ---")
            lines.extend(preempt_lines)
        stderr_lines = [
            line
            for line in self.stderr.decode("utf-8", "replace").splitlines()[-20:]
            if line.strip()
        ]
        if stderr_lines:
            if lines:
                lines.append("--- qemu stderr ---")
            lines.extend(stderr_lines)
        return lines

    def _fail(self, message):
        raise Failure(message, self.diagnostics())

    def wait_for(self, pattern, start, description):
        """Wait until *pattern* appears at or after *start* in the output.

        Returns the index just past the match. Raises Failure on timeout,
        premature QEMU exit or a closed serial console.
        """
        while True:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                self._fail("timed out waiting for " + description)
            self._pump(min(0.2, remaining))

            index = self.text.find(pattern, start)
            if index >= 0:
                return index + len(pattern)

            status = self.proc.poll()
            if status is not None:
                self._drain()
                index = self.text.find(pattern, start)
                if index >= 0:
                    return index + len(pattern)
                self._fail(
                    "QEMU exited with status {} before {}".format(
                        status, description
                    )
                )

            if "serial" in self.eof:
                self._drain()
                index = self.text.find(pattern, start)
                if index >= 0:
                    return index + len(pattern)
                self._fail("serial console closed before " + description)

    def wait_for_preemption(self, description, baseline=0):
        """Wait until more than `baseline` `kernel: preempt ` lines were seen.

        Preemption lines are removed from the marker stream, so this method
        pumps the serial reader and checks the recorded count instead.
        """
        while True:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                self._fail("timed out waiting for " + description)
            self._pump(min(0.2, remaining))

            if self.text.preemptions > baseline:
                return

            status = self.proc.poll()
            if status is not None:
                self._drain()
                if self.text.preemptions > baseline:
                    return
                self._fail(
                    "QEMU exited with status {} before {}".format(
                        status, description
                    )
                )

            if "serial" in self.eof:
                self._drain()
                if self.text.preemptions > baseline:
                    return
                self._fail("serial console closed before " + description)

    # -- input ------------------------------------------------------------

    def send(self, command, description):
        payload = command.encode("ascii") + b"\r"
        fd = self.proc.stdin.fileno()
        try:
            for index, byte in enumerate(payload):
                os.write(fd, bytes((byte,)))
                if index + 1 < len(payload):
                    time.sleep(SEND_BYTE_DELAY)
        except (BrokenPipeError, OSError) as exc:
            self._fail("could not send {}: {}".format(description, exc))

    def close(self):
        try:
            self.selector.close()
        except OSError:
            pass
        if self.serial_log is not None:
            try:
                self.serial_log.close()
            except OSError:
                pass
            self.serial_log = None


def run_command(session, position, cmd, markers, description, await_prompt):
    """Send one command, require every marker and optionally the next prompt."""
    print("interactive-smoke: {}".format(cmd), flush=True)
    session.send(cmd, "command {!r}".format(cmd))
    # Search every marker from the same start so their relative order does not
    # matter, then resume scanning after the last one.
    ends = [
        session.wait_for(marker, position, description) for marker in markers
    ]
    position = max(ends)
    if await_prompt:
        position = session.wait_for(
            PROMPT, position, "shell prompt after {!r}".format(cmd)
        )
    return position


def check_command(
    session,
    position,
    cmd,
    markers,
    description,
    serial_log_path,
    diagnostic,
):
    """Run one busybox command, resynchronize on the prompt and check markers.

    Waiting for the prompt detects a hung applet before the next command is
    sent. Missing markers are reported immediately; the caller decides whether
    the diagnostic ones fail the run.
    """
    if diagnostic:
        print("interactive-smoke: {} (diagnostic)".format(cmd), flush=True)
    else:
        print("interactive-smoke: {}".format(cmd), flush=True)
    session.send(cmd, "command {!r}".format(cmd))
    end = session.wait_for(
        PROMPT, position, "shell prompt after {!r}".format(cmd)
    )
    missing = []
    for marker in markers:
        index = session.text.find(marker, position)
        if index < 0 or index >= end:
            missing.append(marker)
    if not missing:
        print(
            "interactive-smoke: {}: markers OK".format(cmd), flush=True
        )
        return end, missing

    label = "DIAGNOSTIC" if diagnostic else "MISSING"
    print(
        "interactive-smoke: {} {}: {} missing {}".format(
            label,
            cmd,
            description,
            ", ".join(repr(marker) for marker in missing),
        ),
        file=sys.stderr,
    )
    if serial_log_path is not None:
        print(
            "interactive-smoke: serial log: {}".format(serial_log_path),
            file=sys.stderr,
        )
    for line in session.diagnostics():
        print("  " + line, file=sys.stderr)
    return end, missing


def stop_qemu(proc):
    """Terminate QEMU and reap it; never leave a live process behind."""
    if proc is None:
        return
    try:
        if proc.stdin is not None:
            try:
                proc.stdin.close()
            except OSError:
                pass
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
    finally:
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass


def interrupt_on_signal(signum, frame):
    """Turn termination signals into KeyboardInterrupt so cleanup runs."""
    raise KeyboardInterrupt


def require_file(path, what):
    if not path.is_file():
        raise Failure("{} not found: {}".format(what, path))


def run_smoke(
    esp,
    ovmf_code,
    ovmf_vars,
    qemu,
    accel,
    timeout,
    busybox=False,
    serial_log=None,
):
    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent

    if not esp.is_dir():
        raise Failure(
            "ESP directory not found: {} (run 'cargo xtask image' from {})".format(
                esp, workspace
            )
        )
    boot_efi = esp / "EFI" / "BOOT" / "BOOTX64.EFI"
    if not boot_efi.is_file():
        raise Failure(
            "ESP has no EFI/BOOT/BOOTX64.EFI: {} "
            "(run 'cargo xtask image' from {})".format(esp, workspace)
        )

    require_file(ovmf_code, "OVMF_CODE")
    require_file(ovmf_vars, "OVMF_VARS")

    qemu_path = shutil.which(qemu)
    if qemu_path is None:
        raise Failure(
            "QEMU not found: {} (install qemu or set QEMU)".format(qemu)
        )

    vars_tmp = None
    proc = None
    session = None
    serial_file = None
    try:
        try:
            fd, vars_tmp = tempfile.mkstemp(
                prefix="kernel-interactive-vars-", suffix=".fd"
            )
            os.close(fd)
            shutil.copyfile(ovmf_vars, vars_tmp)
        except OSError as exc:
            raise Failure(
                "could not prepare OVMF variables: {}".format(exc)
            ) from exc

        if serial_log is not None:
            try:
                serial_file = open(serial_log, "wb")
            except OSError as exc:
                raise Failure(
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
            "-serial",
            "stdio",
            "-display",
            "none",
            "-no-reboot",
        ]

        print(
            "interactive-smoke: booting {} with {} (timeout {:g}s)".format(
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
            raise Failure(
                "could not start QEMU ({}): {}".format(qemu_path, exc)
            ) from exc

        session = QemuSession(proc, deadline, serial_file)
        serial_file = None
        position = session.wait_for(PROMPT, 0, "shell prompt ('kernel> ')")

        for cmd, markers, description, await_prompt in COMMANDS:
            position = run_command(
                session, position, cmd, markers, description, await_prompt
            )

        busybox_missing = []
        if busybox:
            for (
                cmd,
                markers,
                description,
                diagnostic,
            ) in BUSYBOX_COMMANDS:
                position, missing = check_command(
                    session,
                    position,
                    cmd,
                    markers,
                    description,
                    serial_log,
                    diagnostic,
                )
                if missing and not diagnostic:
                    busybox_missing.append((cmd, missing))

        cmd, markers, description, await_prompt = EXIT_COMMAND
        run_command(session, position, cmd, markers, description, await_prompt)

        if busybox_missing:
            summary = "; ".join(
                "{}: {}".format(
                    cmd, ", ".join(repr(marker) for marker in missing)
                )
                for cmd, missing in busybox_missing
            )
            raise Failure(
                "busybox markers missing: " + summary, session.diagnostics()
            )
    finally:
        if session is not None:
            session.close()
        stop_qemu(proc)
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
            "usage: python3 interactive-smoke.py [ESP_DIR]", file=sys.stderr
        )
        return 1

    for signum in (signal.SIGTERM, signal.SIGHUP):
        try:
            signal.signal(signum, interrupt_on_signal)
        except (OSError, ValueError):
            pass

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

    busybox_requested = os.environ.get("BUSYBOX", "0") == "1"
    busybox_path = script_dir.parent / "userland" / "build" / "busybox"
    busybox = busybox_requested and busybox_path.is_file()
    if busybox_requested and not busybox:
        print(
            "interactive-smoke: BUSYBOX=1 but {} not found; "
            "skipping the busybox commands".format(busybox_path),
            file=sys.stderr,
        )

    serial_log = None
    serial_log_env = os.environ.get("SERIAL_LOG")
    if serial_log_env:
        serial_log = Path(serial_log_env).expanduser()

    try:
        timeout = float(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
    except ValueError:
        print(
            "interactive-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "interactive-smoke: TIMEOUT must be greater than zero",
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
            busybox,
            serial_log,
        )
    except Failure as exc:
        print(
            "interactive-smoke: FAILED: {}".format(exc.message),
            file=sys.stderr,
        )
        if exc.output:
            print("interactive-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("interactive-smoke: interrupted", file=sys.stderr)
        return 1

    print("interactive-smoke: OK", flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv))
