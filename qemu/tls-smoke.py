#!/usr/bin/env python3
"""Verified-TLS smoke over QEMU user-mode networking.

Boots the staged ESP with QEMU/OVMF and a legacy virtio-net device attached to
QEMU user-mode networking. The host fixture generates a throwaway CA, a wrong
CA and a server certificate for ``IP:10.0.2.2`` (SAN also covers 127.0.0.1 for
the host preflight) with a validity window backdated with OpenSSL, serves a
small payload over HTTPS on ``0.0.0.0:45681`` and the guest fetches it with a
hermetic client that verifies the chain against the staged CA bundle.

The guest client is chosen in this order:

1. ``openssl`` from ``cache/rootfs`` (``s_client -CAfile -verify_return_error``)
2. ``gnutls-cli`` from ``cache/rootfs``
3. ``python3`` from ``cache/rootfs`` (``ssl.create_default_context``)
4. a small C client compiled at test time from an embedded source against the
   host OpenSSL (``-lssl -lcrypto``); it is staged with its ``ldd`` closure and
   reads the CA from the path passed by the guest script

The C path runs a host preflight against 127.0.0.1 before boot and rejects the
wrong CA, so a guest-side TLS failure is a kernel/ABI issue rather than a
fixture issue. When neither a rootfs client nor a C toolchain and OpenSSL
headers/libraries are available the smoke prints a precise skip reason and
exits 0.

The guest script ``userland/tls-smoke.sh`` and the CA bundles are injected into
a temporary copy of the ESP initramfs; the tracked ESP is never modified. The
serial driver is reused from ``interactive-smoke.py`` and the ESP copy plus
CPIO injection helpers from ``xpm-net-smoke.py`` via ``gpg-smoke.py``; only the
Python standard library is used.

Usage:
    python3 tls-smoke.py [ESP_DIR]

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
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

DEFAULT_OVMF_CODE = "/usr/share/edk2/x64/OVMF_CODE.4m.fd"
DEFAULT_OVMF_VARS = "/usr/share/edk2/x64/OVMF_VARS.4m.fd"
DEFAULT_QEMU = "qemu-system-x86_64"
DEFAULT_TIMEOUT = 180.0
DEFAULT_ACCEL = "tcg"

# Dedicated port, away from xpm-net (45680), UDP net (45678) and TCP (45679).
SERVER_PORT = 45_681
PAYLOAD = b"f3-tls-payload\n"
PAYLOAD_TEXT = "f3-tls-payload"
GUEST_SCRIPT = "tls-smoke.sh"
GUEST_SCRIPT_CPIO = "usr/opt/f3/" + GUEST_SCRIPT
CLIENT_CPIO = "usr/opt/f3/bin/tls-fetch"
FIXTURE_PREFIX = "usr/opt/f3/"
NOT_BEFORE = "20200101000000Z"
NOT_AFTER = "20350101000000Z"

CLIENT_OK = b"TLS-SMOKE=OK"
PAYLOAD_MARKER = b"TLS-CLIENT-PAYLOAD=f3-tls-payload"
GOOD_OK = b"TLS-SMOKE-GOOD=0"
BAD_CA_OK = b"TLS-SMOKE-BAD-CA=0"
DONE = b"TLS-SMOKE-DONE"

C_CLIENT_SOURCE = r"""
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <openssl/err.h>
#include <openssl/ssl.h>
#include <openssl/x509v3.h>
#include <poll.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

#define RETRY_LIMIT 20000

/*
 * The kernel surfaces EAGAIN on blocking stream reads when the queue is empty
 * and on sends whose ARP entry expired, so every SSL operation treats
 * WANT_READ/WANT_WRITE as retryable and waits with poll(2).
 */
static int wait_fd(int fd, short events) {
    struct pollfd pfd;
    pfd.fd = fd;
    pfd.events = events;
    pfd.revents = 0;
    for (;;) {
        int rc = poll(&pfd, 1, -1);
        if (rc < 0 && errno == EINTR) {
            continue;
        }
        if (rc < 0) {
            return -1;
        }
        if (rc == 0) {
            continue;
        }
        return 0;
    }
}

static int ssl_connect_loop(SSL *ssl, int fd) {
    int retries = 0;
    for (;;) {
        errno = 0;
        int rc = SSL_connect(ssl);
        if (rc == 1) {
            return 1;
        }
        int error = SSL_get_error(ssl, rc);
        if (error == SSL_ERROR_WANT_READ
            && wait_fd(fd, POLLIN) == 0 && retries++ < RETRY_LIMIT) {
            sched_yield();
            continue;
        }
        if (error == SSL_ERROR_WANT_WRITE
            && wait_fd(fd, POLLOUT) == 0 && retries++ < RETRY_LIMIT) {
            sched_yield();
            continue;
        }
        return rc;
    }
}

static int ssl_write_all(SSL *ssl, int fd, const char *buf, int len) {
    int written = 0;
    int retries = 0;
    while (written < len) {
        errno = 0;
        int rc = SSL_write(ssl, buf + written, len - written);
        if (rc > 0) {
            written += rc;
            continue;
        }
        int error = SSL_get_error(ssl, rc);
        if (error == SSL_ERROR_WANT_READ
            && wait_fd(fd, POLLIN) == 0 && retries++ < RETRY_LIMIT) {
            sched_yield();
            continue;
        }
        if (error == SSL_ERROR_WANT_WRITE
            && wait_fd(fd, POLLOUT) == 0 && retries++ < RETRY_LIMIT) {
            sched_yield();
            continue;
        }
        return -1;
    }
    return written;
}

static int ssl_read_some(SSL *ssl, int fd, char *buf, int len) {
    int retries = 0;
    for (;;) {
        errno = 0;
        int rc = SSL_read(ssl, buf, len);
        if (rc > 0) {
            return rc;
        }
        int error = SSL_get_error(ssl, rc);
        if (error == SSL_ERROR_WANT_READ
            && wait_fd(fd, POLLIN) == 0 && retries++ < RETRY_LIMIT) {
            sched_yield();
            continue;
        }
        if (error == SSL_ERROR_WANT_WRITE
            && wait_fd(fd, POLLOUT) == 0 && retries++ < RETRY_LIMIT) {
            sched_yield();
            continue;
        }
        return rc;
    }
}

int main(int argc, char **argv) {
    if (argc != 4) {
        fprintf(stderr, "usage: %s IP PORT CAFILE\n", argv[0]);
        return 64;
    }
    long port = strtol(argv[2], NULL, 10);
    SSL_CTX *ctx = SSL_CTX_new(TLS_client_method());
    if (ctx == NULL) {
        fprintf(stderr, "tls-client: SSL_CTX_new failed\n");
        return 2;
    }
    SSL_CTX_set_verify(ctx, SSL_VERIFY_PEER, NULL);
    if (SSL_CTX_load_verify_locations(ctx, argv[3], NULL) != 1) {
        fprintf(stderr, "tls-client: cannot load CA file %s\n", argv[3]);
        SSL_CTX_free(ctx);
        return 2;
    }
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) {
        fprintf(stderr, "tls-client: socket: %s\n", strerror(errno));
        SSL_CTX_free(ctx);
        return 2;
    }
    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_port = htons((unsigned short)port);
    if (inet_pton(AF_INET, argv[1], &addr.sin_addr) != 1) {
        fprintf(stderr, "tls-client: bad IP %s\n", argv[1]);
        close(fd);
        SSL_CTX_free(ctx);
        return 2;
    }
    int connected = 0;
    for (int i = 0; i < 5000; i++) {
        if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) == 0) {
            connected = 1;
            break;
        }
        if (errno != EAGAIN && errno != EINPROGRESS && errno != EINTR) {
            fprintf(stderr, "tls-client: connect: %s\n", strerror(errno));
            close(fd);
            SSL_CTX_free(ctx);
            return 2;
        }
        sched_yield();
    }
    if (!connected) {
        fprintf(stderr, "tls-client: connect timed out\n");
        close(fd);
        SSL_CTX_free(ctx);
        return 2;
    }
    SSL *ssl = SSL_new(ctx);
    if (ssl == NULL) {
        fprintf(stderr, "tls-client: SSL_new failed\n");
        close(fd);
        SSL_CTX_free(ctx);
        return 2;
    }
    if (SSL_set_fd(ssl, fd) != 1
        || X509_VERIFY_PARAM_set1_ip_asc(SSL_get0_param(ssl), argv[1]) != 1) {
        fprintf(stderr, "tls-client: setup failed\n");
        SSL_free(ssl);
        close(fd);
        SSL_CTX_free(ctx);
        return 2;
    }
    if (ssl_connect_loop(ssl, fd) != 1) {
        long verify = SSL_get_verify_result(ssl);
        if (verify != X509_V_OK) {
            printf("TLS-CLIENT-VERIFY-FAIL=%ld\n", verify);
            fprintf(stderr, "tls-client: certificate verify failed: %s\n",
                    X509_verify_cert_error_string(verify));
            SSL_free(ssl);
            close(fd);
            SSL_CTX_free(ctx);
            return 3;
        }
        fprintf(stderr, "tls-client: TLS handshake failed (errno=%d)\n",
                errno);
        ERR_print_errors_fp(stderr);
        SSL_free(ssl);
        close(fd);
        SSL_CTX_free(ctx);
        return 2;
    }
    fprintf(stderr, "tls-client: negotiated %s %s\n",
            SSL_get_version(ssl), SSL_get_cipher(ssl));
    const char *request = "GET /payload.txt HTTP/1.0\r\nHost: 10.0.2.2\r\n\r\n";
    size_t request_len = strlen(request);
    if (ssl_write_all(ssl, fd, request, (int)request_len)
        != (int)request_len) {
        fprintf(stderr, "tls-client: write failed (errno=%d)\n", errno);
        ERR_print_errors_fp(stderr);
        SSL_free(ssl);
        close(fd);
        SSL_CTX_free(ctx);
        return 2;
    }
    char buffer[4096];
    size_t used = 0;
    int found = 0;
    for (int i = 0; i < 32; i++) {
        int n = ssl_read_some(
            ssl, fd, buffer + used, (int)(sizeof(buffer) - 1 - used));
        if (n <= 0) {
            break;
        }
        used += (size_t)n;
        buffer[used] = '\0';
        if (strstr(buffer, "f3-tls-payload") != NULL) {
            found = 1;
            break;
        }
    }
    buffer[used] = '\0';
    if (!found) {
        fprintf(stderr, "tls-client: payload not found in response\n");
        SSL_free(ssl);
        close(fd);
        SSL_CTX_free(ctx);
        return 4;
    }
    printf("TLS-CLIENT-PAYLOAD=f3-tls-payload\n");
    printf("TLS-SMOKE=OK\n");
    SSL_shutdown(ssl);
    SSL_free(ssl);
    close(fd);
    SSL_CTX_free(ctx);
    return 0;
}
"""


def load_gpg_smoke():
    """Load gpg-smoke.py to reuse its ESP staging and host helpers."""
    path = Path(__file__).resolve().with_name("gpg-smoke.py")
    if not path.is_file():
        raise RuntimeError("gpg-smoke.py not found: {}".format(path))
    spec = importlib.util.spec_from_file_location("kernel_gpg_smoke", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load {}".format(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _openssl(openssl, args, failure_type, what):
    return subprocess.run(
        [str(openssl)] + args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
        check=False,
    )


def openssl_run(openssl, args, failure_type, what):
    try:
        result = _openssl(openssl, args, failure_type, what)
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


def openssl_has_not_before(openssl):
    """Detect -not_before support without masking real generation errors."""
    try:
        result = _openssl(openssl, ["x509", "-help"], None, "openssl x509 -help")
    except (OSError, subprocess.TimeoutExpired):
        return False
    text = (result.stdout + result.stderr).decode("utf-8", "replace")
    return "-not_before" in text


def make_certificates(openssl, work_dir, failure_type):
    """Generate the test CA, the wrong CA and the 10.0.2.2 server certificate."""
    certs = work_dir / "certs"
    try:
        certs.mkdir(parents=True)
    except OSError as exc:
        raise failure_type(
            "could not create the certificate directory: {}".format(exc)
        ) from exc

    if openssl_has_not_before(openssl):
        date_args = ["-not_before", NOT_BEFORE, "-not_after", NOT_AFTER]
        print(
            "tls-smoke: certificate validity {}..{}".format(
                NOT_BEFORE, NOT_AFTER
            ),
            flush=True,
        )
    else:
        date_args = ["-days", "3650"]
        print(
            "tls-smoke: openssl lacks -not_before; using -days 3650",
            flush=True,
        )

    def self_signed(name, subject):
        openssl_run(
            openssl,
            [
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-sha256",
                "-nodes",
                "-keyout",
                str(certs / (name + ".key")),
                "-out",
                str(certs / (name + ".pem")),
                "-subj",
                subject,
                "-addext",
                "basicConstraints=critical,CA:TRUE",
                "-addext",
                "keyUsage=critical,keyCertSign,cRLSign",
            ]
            + date_args,
            failure_type,
            "openssl req {} CA".format(name),
        )

    self_signed("ca", "/CN=Kavrion F3 Test CA")
    self_signed("wrong-ca", "/CN=Kavrion F3 Wrong CA")

    server_key = certs / "server.key"
    server_csr = certs / "server.csr"
    server_pem = certs / "server.pem"
    server_ext = certs / "server.ext"
    server_ext.write_text(
        "basicConstraints=critical,CA:FALSE\n"
        "keyUsage=critical,digitalSignature,keyEncipherment\n"
        "extendedKeyUsage=serverAuth\n"
        "subjectAltName=IP:10.0.2.2,IP:127.0.0.1\n"
    )
    openssl_run(
        openssl,
        [
            "req",
            "-newkey",
            "rsa:2048",
            "-sha256",
            "-nodes",
            "-keyout",
            str(server_key),
            "-out",
            str(server_csr),
            "-subj",
            "/CN=10.0.2.2",
        ],
        failure_type,
        "openssl req server certificate",
    )
    openssl_run(
        openssl,
        [
            "x509",
            "-req",
            "-in",
            str(server_csr),
            "-CA",
            str(certs / "ca.pem"),
            "-CAkey",
            str(certs / "ca.key"),
            "-CAcreateserial",
            "-out",
            str(server_pem),
            "-sha256",
            "-extfile",
            str(server_ext),
        ]
        + date_args,
        failure_type,
        "openssl x509 server certificate",
    )
    openssl_run(
        openssl,
        [
            "verify",
            "-CAfile",
            str(certs / "ca.pem"),
            str(server_pem),
        ],
        failure_type,
        "openssl verify server certificate",
    )
    return {
        "ca": certs / "ca.pem",
        "wrong_ca": certs / "wrong-ca.pem",
        "server_cert": server_pem,
        "server_key": server_key,
    }


def find_c_toolchain():
    """Return (compiler, None) or (None, precise skip reason)."""
    compiler = None
    for name in ("cc", "gcc"):
        compiler = shutil.which(name)
        if compiler is not None:
            break
    if compiler is None:
        return None, (
            "cache/rootfs has no openssl/gnutls-cli/python client and no "
            "C compiler (cc/gcc) is available for the test-time TLS client"
        )
    try:
        header = subprocess.run(
            [compiler, "-E", "-x", "c", "-"],
            input=b"#include <openssl/ssl.h>\n",
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, "could not run {}: {}".format(compiler, exc)
    if header.returncode != 0:
        return None, "OpenSSL headers not found for the test-time TLS client"
    for library in ("libssl.so", "libcrypto.so"):
        try:
            probe = subprocess.run(
                [compiler, "-print-file-name=" + library],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=60,
                text=True,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return None, "could not query {}: {}".format(library, exc)
        path = Path(probe.stdout.strip())
        if not path.is_absolute() or not path.is_file():
            return None, "{} not found for the test-time TLS client".format(
                library
            )
    return compiler, None


def rootfs_client(cache_rootfs):
    """Return the first staged HTTPS client available in cache/rootfs."""
    candidates = (
        ("openssl", cache_rootfs / "usr" / "bin" / "openssl"),
        ("gnutls", cache_rootfs / "usr" / "bin" / "gnutls-cli"),
        ("python", cache_rootfs / "usr" / "bin" / "python3"),
        ("python", cache_rootfs / "usr" / "bin" / "python"),
    )
    for kind, path in candidates:
        if path.is_file():
            return kind, path
    return None, None


def rootfs_library(cache_rootfs, library, failure_type):
    """Resolve one ldd entry to a cache/rootfs file (None for the loader)."""
    name = library.name
    if name.startswith("ld-linux"):
        return None
    for relative in ("usr/lib", "lib", "lib64", "usr/lib64"):
        candidate = cache_rootfs / relative / name
        if candidate.is_file():
            return candidate
    raise failure_type(
        "cache/rootfs does not provide {} (needed by the TLS client)".format(
            name
        )
    )


def shell_wrapper(body):
    return ("#!/bin/sh\nset -u\n" + body).encode("utf-8")


def openssl_wrapper():
    return shell_wrapper(
        "HOST=$1\n"
        "PORT=$2\n"
        "CA=$3\n"
        "RESPONSE=$(printf 'GET /payload.txt HTTP/1.0\\r\\n"
        "Host: 10.0.2.2\\r\\n\\r\\n' | /usr/opt/f3/bin/openssl s_client "
        "-quiet -connect \"$HOST:$PORT\" -CAfile \"$CA\" "
        "-verify_return_error 2>/dev/null)\n"
        "STATUS=$?\n"
        "if [ \"$STATUS\" -ne 0 ]; then exit \"$STATUS\"; fi\n"
        "case \"$RESPONSE\" in\n"
        "    *{payload}*) echo \"TLS-CLIENT-PAYLOAD={payload}\"; "
        "echo \"TLS-SMOKE=OK\"; exit 0 ;;\n"
        "esac\n"
        "exit 4\n".format(payload=PAYLOAD_TEXT)
    )


def gnutls_wrapper():
    return shell_wrapper(
        "HOST=$1\n"
        "PORT=$2\n"
        "CA=$3\n"
        "RESPONSE=$(printf 'GET /payload.txt HTTP/1.0\\r\\n"
        "Host: 10.0.2.2\\r\\n\\r\\n' | /usr/opt/f3/bin/gnutls-cli -q "
        "--x509cafile \"$CA\" --no-hostname-check -p \"$PORT\" \"$HOST\" "
        "2>/dev/null)\n"
        "STATUS=$?\n"
        "if [ \"$STATUS\" -ne 0 ]; then exit \"$STATUS\"; fi\n"
        "case \"$RESPONSE\" in\n"
        "    *{payload}*) echo \"TLS-CLIENT-PAYLOAD={payload}\"; "
        "echo \"TLS-SMOKE=OK\"; exit 0 ;;\n"
        "esac\n"
        "exit 4\n".format(payload=PAYLOAD_TEXT)
    )


def python_wrapper():
    return shell_wrapper(
        "exec /usr/opt/f3/bin/python3 /usr/opt/f3/tls-fetch.py \"$1\" \"$2\" \"$3\"\n"
    )


PYTHON_FETCH = """import http.client
import ssl
import sys

host = sys.argv[1]
port = int(sys.argv[2])
context = ssl.create_default_context(cafile=sys.argv[3])
connection = http.client.HTTPSConnection(
    host, port, context=context, timeout=60
)
connection.request("GET", "/payload.txt", headers={{"Host": host}})
response = connection.getresponse()
body = response.read()
if response.status != 200 or b"{payload}" not in body:
    sys.exit(4)
print("TLS-CLIENT-PAYLOAD={payload}")
print("TLS-SMOKE=OK")
""".format(payload=PAYLOAD_TEXT)


def compile_c_client(compiler, work_dir, failure_type):
    source = work_dir / "tls-client.c"
    binary = work_dir / "tls-client"
    source.write_text(C_CLIENT_SOURCE)
    try:
        result = subprocess.run(
            [
                compiler,
                "-O2",
                "-o",
                str(binary),
                str(source),
                "-lssl",
                "-lcrypto",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=180,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise failure_type(
            "could not build the C TLS client: {}".format(exc)
        ) from exc
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise failure_type(
            "could not build the C TLS client: {}".format(
                detail or "compiler failed"
            )
        )
    return binary


def prepare_client(workspace, work_dir, failure_type):
    """Choose and stage the most hermetic guest HTTPS client available."""
    cache_rootfs = workspace / "cache" / "rootfs"
    kind, binary = rootfs_client(cache_rootfs)
    if kind is not None:
        ldd = shutil.which("ldd")
        if ldd is None:
            raise failure_type("ldd not found")
        name = binary.name
        entries = [("usr/opt/f3/bin/" + name, binary.read_bytes())]
        seen = set()
        for library in load_gpg_smoke().ldd_closure(
            ldd, binary, failure_type
        ):
            source = rootfs_library(cache_rootfs, library, failure_type)
            if source is None:
                continue
            if source.name in seen:
                continue
            seen.add(source.name)
            entries.append(
                ("usr/opt/f3/lib/" + source.name, source.read_bytes())
            )
        if kind == "openssl":
            entries.append((CLIENT_CPIO, openssl_wrapper()))
        elif kind == "gnutls":
            entries.append((CLIENT_CPIO, gnutls_wrapper()))
        else:
            entries.append((CLIENT_CPIO, python_wrapper()))
            entries.append(
                (FIXTURE_PREFIX + "tls-fetch.py", PYTHON_FETCH.encode())
            )
        return {
            "kind": kind,
            "entries": entries,
            "host_binary": None,
            "description": "cache/rootfs {}".format(name),
        }

    compiler, reason = find_c_toolchain()
    if compiler is None:
        return {"skip": reason}
    binary = compile_c_client(compiler, work_dir, failure_type)
    ldd = shutil.which("ldd")
    if ldd is None:
        raise failure_type("ldd not found")
    entries = [(CLIENT_CPIO, binary.read_bytes())]
    seen = set()
    for library in load_gpg_smoke().ldd_closure(ldd, binary, failure_type):
        name = library.name
        if name.startswith("ld-linux"):
            continue
        if name in seen:
            continue
        seen.add(name)
        entries.append(("usr/opt/f3/lib/" + name, library.read_bytes()))
    return {
        "kind": "c",
        "entries": entries,
        "host_binary": binary,
        "description": "test-time C client ({})".format(compiler),
    }


class TlsServer:
    """HTTPS server with a per-run throwaway certificate.

    The listener stays unwrapped so each accepted connection performs its TLS
    handshake in its own thread: a guest that stalls mid-handshake cannot block
    later connections (the guest script always attempts the wrong-CA case).
    """

    def __init__(self, cert, key, port):
        self.cert = cert
        self.key = key
        self.port = port
        self.requests = []
        self.errors = []
        self._stop = threading.Event()
        self._listener = None
        self._context = None
        self._thread = None

    def start(self, failure_type):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        try:
            context.load_cert_chain(str(self.cert), str(self.key))
        except (OSError, ssl.SSLError) as exc:
            raise failure_type(
                "could not load the test certificate: {}".format(exc)
            ) from exc
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(("0.0.0.0", self.port))
            listener.listen(16)
        except OSError as exc:
            listener.close()
            raise failure_type(
                "TLS port {} is already in use; stop the process that owns "
                "it or free the port before running tls-smoke: {}".format(
                    self.port, exc
                )
            ) from exc
        listener.settimeout(0.2)
        self._context = context
        self._listener = listener
        self._thread = threading.Thread(
            target=self._run, name="f3-tls-server", daemon=True
        )
        self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                connection, address = self._listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            worker = threading.Thread(
                target=self._serve,
                args=(connection, address),
                name="f3-tls-connection",
                daemon=True,
            )
            worker.start()

    def _serve(self, connection, address):
        tls = None
        try:
            connection.settimeout(30)
            tls = self._context.wrap_socket(connection, server_side=True)
            request = b""
            while b"\r\n\r\n" not in request and len(request) < 8192:
                chunk = tls.recv(1024)
                if not chunk:
                    break
                request += chunk
            line = request.split(b"\r\n", 1)[0].decode("latin-1")
            self.requests.append(line)
            parts = line.split(" ")
            path = parts[1] if len(parts) > 1 else ""
            if path.split("?", 1)[0] == "/payload.txt":
                response = (
                    b"HTTP/1.0 200 OK\r\n"
                    b"Content-Type: text/plain\r\n"
                    b"Content-Length: " + str(len(PAYLOAD)).encode() + b"\r\n"
                    b"Connection: close\r\n\r\n" + PAYLOAD
                )
            else:
                response = (
                    b"HTTP/1.0 404 Not Found\r\n"
                    b"Content-Length: 0\r\n"
                    b"Connection: close\r\n\r\n"
                )
            tls.sendall(response)
        except (ssl.SSLError, OSError) as exc:
            self.errors.append(
                "connection {}: {}".format(address[0], exc)
            )
        finally:
            if tls is not None:
                try:
                    tls.close()
                except OSError:
                    pass
            else:
                try:
                    connection.close()
                except OSError:
                    pass

    def stop(self):
        self._stop.set()
        if self._listener is not None:
            try:
                self._listener.close()
            except OSError:
                pass
            self._listener = None
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None


def host_preflight(client, ca, wrong_ca, failure_type):
    """Run the C client against 127.0.0.1 before booting the guest."""

    def run(ca_path):
        try:
            return subprocess.run(
                [
                    str(client),
                    "127.0.0.1",
                    str(SERVER_PORT),
                    str(ca_path),
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=60,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise failure_type(
                "host TLS preflight could not run the client: {}".format(exc)
            ) from exc

    good = run(ca)
    if good.returncode != 0 or CLIENT_OK not in good.stdout:
        raise failure_type(
            "host TLS preflight failed: rc={} stdout={!r} stderr={!r}".format(
                good.returncode,
                good.stdout.decode("utf-8", "replace").strip(),
                good.stderr.decode("utf-8", "replace").strip(),
            )
        )
    bad = run(wrong_ca)
    if bad.returncode == 0 or CLIENT_OK in bad.stdout:
        raise failure_type(
            "host TLS preflight accepted the wrong CA: rc={} stdout={!r}".format(
                bad.returncode,
                bad.stdout.decode("utf-8", "replace").strip(),
            )
        )
    print(
        "tls-smoke: host preflight OK (verified payload, wrong CA rejected)",
        flush=True,
    )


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
    server = None
    try:
        try:
            work_dir = Path(tempfile.mkdtemp(prefix="kernel-tls-smoke-"))
        except OSError as exc:
            raise interactive.Failure(
                "could not create temporary directory: {}".format(exc)
            ) from exc

        gpg = load_gpg_smoke()
        openssl = shutil.which("openssl")
        if openssl is None:
            raise interactive.Failure(
                "host openssl not found; cannot generate the test "
                "certificates"
            )
        certs = make_certificates(openssl, work_dir, interactive.Failure)
        client = prepare_client(workspace, work_dir, interactive.Failure)
        if "skip" in client:
            print(
                "tls-smoke: skipped ({})".format(client["skip"]),
                flush=True,
            )
            return
        client["entries"].extend(
            [
                (FIXTURE_PREFIX + GUEST_SCRIPT, script.read_bytes()),
                (FIXTURE_PREFIX + "ca.pem", certs["ca"].read_bytes()),
                (
                    FIXTURE_PREFIX + "wrong-ca.pem",
                    certs["wrong_ca"].read_bytes(),
                ),
            ]
        )
        temp_esp, count = gpg.stage_esp(
            esp,
            work_dir,
            client["entries"],
            interactive.Failure,
            directories=(
                "usr/opt/f3",
                "usr/opt/f3/bin",
                "usr/opt/f3/lib",
            ),
        )
        print(
            "tls-smoke: client {}; staged {} files in a temporary ESP".format(
                client["description"], count
            ),
            flush=True,
        )

        server = TlsServer(
            certs["server_cert"], certs["server_key"], SERVER_PORT
        )
        server.start(interactive.Failure)
        print(
            "tls-smoke: HTTPS on 0.0.0.0:{}".format(SERVER_PORT),
            flush=True,
        )
        if client["host_binary"] is not None:
            host_preflight(
                client["host_binary"],
                certs["ca"],
                certs["wrong_ca"],
                interactive.Failure,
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
            "tls-smoke: booting {} with {} (timeout {:g}s)".format(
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
            "tls-smoke: bb sh /usr/opt/f3/" + GUEST_SCRIPT, flush=True
        )
        session.send(
            "bb sh /usr/opt/f3/" + GUEST_SCRIPT,
            "guest TLS verification smoke",
        )
        session.wait_for(DONE, position, "TLS smoke done marker")

        text = session.text
        for marker, description in (
            (PAYLOAD_MARKER, "served TLS payload"),
            (CLIENT_OK, "verified TLS fetch"),
            (GOOD_OK, "good chain fetch exit"),
            (BAD_CA_OK, "wrong CA rejection"),
            (DONE, "smoke done marker"),
        ):
            if text.find(marker, 0) < 0:
                raise interactive.Failure(
                    "missing {} ({!r})".format(description, marker),
                    text.tail_lines(40),
                )
            print("tls-smoke: {} OK".format(description), flush=True)
    except interactive.Failure as exc:
        if server is not None:
            if server.requests:
                exc.output.append("--- host HTTPS requests ---")
                exc.output.extend(server.requests[-12:])
            if server.errors:
                exc.output.append("--- host HTTPS errors ---")
                exc.output.extend(server.errors[-12:])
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
        print("usage: python3 tls-smoke.py [ESP_DIR]", file=sys.stderr)
        return 2

    script_dir = Path(__file__).resolve().parent
    workspace = script_dir.parent.parent.parent
    busybox = script_dir.parent / "userland" / "build" / "busybox"

    if not busybox.is_file():
        print("tls-smoke: skipped (busybox fixture missing)", flush=True)
        return 0
    if shutil.which("openssl") is None:
        print(
            "tls-smoke: skipped (host openssl missing; cannot generate the "
            "CA and server certificate)",
            flush=True,
        )
        return 0
    if shutil.which("ldd") is None:
        print(
            "tls-smoke: skipped (ldd not found; cannot stage the TLS client "
            "closure)",
            flush=True,
        )
        return 0

    try:
        gpg = load_gpg_smoke()
        interactive = gpg.load_interactive_smoke()
    except (RuntimeError, OSError) as exc:
        print("tls-smoke: FAILED: {}".format(exc), file=sys.stderr)
        return 1

    skip_reason = None
    cache_rootfs = workspace / "cache" / "rootfs"
    kind, _ = rootfs_client(cache_rootfs)
    if kind is None:
        compiler, reason = find_c_toolchain()
        if compiler is None:
            skip_reason = reason
    if skip_reason is not None:
        print("tls-smoke: skipped ({})".format(skip_reason), flush=True)
        return 0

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
            "tls-smoke: invalid TIMEOUT: {}".format(
                os.environ.get("TIMEOUT")
            ),
            file=sys.stderr,
        )
        return 1
    if timeout <= 0:
        print(
            "tls-smoke: TIMEOUT must be greater than zero",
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
            "tls-smoke: FAILED: {}".format(exc.message), file=sys.stderr
        )
        if exc.output:
            print("tls-smoke: last output:", file=sys.stderr)
            for line in exc.output:
                print("  " + line, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("tls-smoke: interrupted", file=sys.stderr)
        return 1

    print("tls-smoke: OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
