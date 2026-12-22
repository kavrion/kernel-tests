# 07 — próximos pasos

[← Índice](../tecnica.md) · [Anterior: validación local y release](06-ci-y-release.md)

Lista acumulada de próximos pasos. Los elementos marcados «hecho» ya están
integrados y se conservan como registro de la fase.

1. `boot-smoke.sh` real con la imagen de F0/L0 (hecho).
2. `qemu/matrix-smoke.sh` con TCG/KVM y screenshot (hecho).
3. Smoke interactivo por serie con `qemu/interactive-smoke.py` (hecho).
4. Aceptación F1 con ash interactivo en `qemu/ash-smoke.py` (hecho); el bloque
   ABI de F2 añade `ls -l`/`statx`, `getdents`, termios/pgrp y job control
   básico.
5. Smoke e2e del self-test virtio-blk legacy con disco temporal y del
   virtio-rng legacy en `qemu/virtio-smoke.py` (hecho).
6. Smoke e2e del estado FPU/SSE2 por tarea en `qemu/fpu-smoke.py` (hecho).
7. Smoke e2e de señales básicas y Ctrl-C en `qemu/signal-smoke.py` (hecho).
8. Smoke e2e de `poll`/`ppoll` bloqueantes y `epoll` básico en
   `qemu/poll-smoke.py` (hecho).
9. Smoke e2e de ext4 read-only sobre virtio-blk en `qemu/ext4-smoke.py`
   (hecho, F3).
10. Smoke e2e de particiones MBR/GPT en `qemu/partition-smoke.py`, con dos
    imágenes de 32 MiB, ext4 en la partición con `mkfs.ext4 -E offset` y
    montaje de la primera partición en `/mnt`; activo en la matriz con
    `PARTITION=1` y gate con `kernel-fs::partition::read_partitions` integrado.
    F3.3-a añade la comprobación de `/dev/vda1` como block special file y el
    montaje por fuente en `/mnt2` cuando el initramfs lleva busybox.
11. Smoke e2e de la demo overlay `/overlay` (lower, copy-up y whiteout) en
    `qemu/overlay-smoke.py` (hecho, F3); F3.1-b añade al mismo smoke el
    copy-up de metadatos (symlink, chmod, chown y utimensat) y F3.1-c lo
    amplía con hard link (`nlink` 2→1), rename de ficheros y set/remove de
    xattrs (`user.k`) sobre el archivo copiado.
12. Smoke e2e de metadatos locales F3.1-a con busybox en
    `qemu/fsmeta-smoke.py` (hecho): symlink, hard link, rename, chmod, chown,
    utimensat y mkdir/rmdir sobre tmpfs.
13. Fixtures y smokes de F3.1-b (hechos): `userland/fsat.rs` +
    `qemu/fsat-smoke.py` (`FSAT=1`) para `*at` con `dirfd` real y
    `userland/xattrflock.rs` + `qemu/xattrflock-smoke.py` (`XATTRFLOCK=1`)
    para xattrs y `flock`; ambos usan el helper `run_fixture_builtin` de la
    shell y se empaquetan siempre en el initramfs.
14. Fixture y smoke de F3.1-c (hechos): `userland/mknod.rs` +
    `qemu/mknod-smoke.py` (`MKNOD=1`) para `mknod`/`mknodat`, FIFO y nodos
    regulares, integrados en la matriz después de `xattrflock` y antes de
    `job`; `userland/build.sh` empaqueta siempre `bin/mknod`.
15. Fixtures y smokes de F3.2 (hechos): `userland/net.rs` + `qemu/net-smoke.py`
    (`NET=1`) para UDP (`socket`, `bind` efímero, `getsockname`, `sendto`,
    `recvfrom` bloqueante y ping/pong contra `10.0.2.2:45678`) y
    `userland/tcp.rs` + `qemu/tcp-smoke.py` (`TCP=1`) para TCP cliente
    (`connect` a `10.0.2.2:45679` con reintento `EAGAIN`, `write`/`read` y
    ping/pong); ambos usan virtio-net legacy y la red user-mode de QEMU y se
    ejecutan entre `mknod` y `job`.
16. Fixture y smoke de la región alta de usuario (base de 64 GiB, 4 GiB,
    `mmap` anónimo, `mprotect`/`munmap`, W+X anónimo privado, `EFAULT` y `SIGSEGV`) en
    `userland/highmem.rs` y `qemu/high-smoke.py` (integrado con `HIGH=1` y
    verde con el soporte de `kernel-core::user_space` y las VMAs de `kernel`).
17. Fixture y smoke del `mmap` file-backed del Bloque 2 (tmpfs + `CpioFs`) en
    `userland/filemap.rs` y `qemu/filemap-smoke.py` (integrado con
    `FILEMAP=1`; valida `MAP_SHARED|PROT_WRITE` en tmpfs con writeback/`msync`
    y `mprotect` RO->RW mediante `filemap: shared rw ok`, y acepta
    `filemap: cpio skip` si el kernel no monta el initramfs en `/usr`), con la
    closure dinámica mínima de `cache/rootfs` empaquetada por
    `userland/build.sh`.
18. Test e2e del Bloque 3 integrado: builtin `dyn` en `userland/shell.rs`,
    `qemu/dyn-smoke.py` (`DYN=1`) y preflight del `initramfs.cpio` para exigir
    `hello-dyn` y `ld-linux`.
19. Test e2e del Bloque 4 integrado: builtin `bash` en `userland/shell.rs`,
    `qemu/bash-smoke.py` (`BASH=1`), closure de bash/coreutils en
    `userland/build.sh` y preflight del `initramfs.cpio` para exigir `bash`,
    `libreadline.so.8` y los coreutils del comando.
20. Test e2e del Bloque 6 integrado: fixture `userland/pty.rs`, builtin `pty`
    en `userland/shell.rs`, `qemu/pty-smoke.py` (`PTY=1`) y preflight del
    `initramfs.cpio` para exigir `bin/pty`, `bash` y su closure.
21. Test e2e del Bloque 7 integrado: fixture C `userland/pthread.c`
    (create/join, mutex y condición), builtin `pthread` en `userland/shell.rs`,
    `qemu/pthread-smoke.py` (`PTHREAD=1`) y preflight del `initramfs.cpio` para
    exigir `usr/bin/pthread`, libc y el intérprete.
22. Test e2e de F2.1: `userland/job.rs` + `qemu/job-smoke.py` (`JOB=1`) y
    `userland/ptyjob.rs` + `qemu/ptyjob-smoke.py` (`PTYJOB=1`), con
    `filemap` validando pins compartidos en `/proc/meminfo`.
23. F3.3-a, F3.3-b y F3.3-c (hechos): nodos de bloque en
    `qemu/partition-smoke.py` (`/dev/vda1` como block special file y montaje
    por fuente con busybox), 9p RO y 9p read-write en `qemu/9p-smoke.py`
    (`NINEP=1`, share `host0` en `/host`, `ls`/`cat`, `subdir/nested.txt`,
    `bb stat` y `9p-ok`, más la fase RW con create/mkdir/symlink/hard link/
    FIFO/rename/chmod/truncate y verificación del share en el host). Ambos
    smokes se ejecutan en la matriz antes de `persist`, `xpm`, `xpm-net` y
    `job`.
24. F3.2-a/b (hecho): sincronización, búsqueda e instalación HTTP de `xpm`
    en `qemu/xpm-net-smoke.py` (`XPMNET=1`) con el script guest
    `userland/xpm-net.sh`, un repositorio `xaudit` generado desde
    `cache/xpm/xpm-local/share/xaudit-hello-1.0.0-1-x86_64.xp`, servidor HTTP
    local en `0.0.0.0:45680`, QEMU user-net y virtio-net legacy. El smoke
    inyecta el script en una copia temporal del initramfs, ejecuta el `xpm`
    pristine `-Sy`/`-Ss xaudit-hello`, instala `xaudit-hello` y exige
    `XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, `XPM-NET-INSTALL=0`,
    `XPM-NET-BIN=0`, `XPM-NET-LINK=0`, `XPM-NET-PAYLOAD=0`, `XPM-NET-DB=0`, la
    entrada `xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`; verifica
    binario, symlink, payload y base de datos local con HTTP plano y
    `sig_level`/`database_sig_level="never"`. TLS y GPG se validan con fixtures
    locales y `xpm-aur` tiene tier 0 en QEMU; el flujo AUR real se validó en el
    E2E del instalador online (sin smoke QEMU AUR dedicado; la integración del
    helper se prueba en `xpm-aur`).
25. F3.4 (hecho): instalación local de `xpm` en `qemu/xpm-smoke.py` (`XPM=1`)
    con `userland/xpm-local.sh` versionado y el bundle externo
    `cache/xpm/xpm-local` (`bin/xpm`, `lib/`, `share/*.xp`) copiado a
    `/usr/opt/xpm`. La instalación está verde tras el cargador high-PIE grande,
    `fsync`/`fdatasync`, `futimens` vía `utimensat` con `UTIME_NULL`, los flags
    de `getrandom` y la corrección de la carrera de colocación concurrente de
    `mmap`. El smoke usa `bb sh`, así que también requiere busybox; la matriz
    omite `xpm` si falta `cache/xpm/xpm-local`. `xpm-aur` tier 0, la instalación
    HTTP (F3.2-a/b) y TLS/GPG tienen smokes propios. Overlay persistente
    `/persist` sobre 9p en `qemu/persist-smoke.py` (`PERSIST=1`), con dos
    arranques, verificación de `root/upper/file.txt` en el host y lectura tras
    el reinicio; requiere busybox y la matriz lo omite si falta.
26. Script L2 (pacman) con mirror local.
27. LTP subset y syzkaller en ejecución local programada (sin CI remoto).
28. Harness de input/screenshot.
29. Job de hardware.

F3.2 cierra la red virtual: UDP, TCP cliente/servidor y DHCP sobre virtio-net
legacy y la red user-mode de QEMU, con `O_NONBLOCK`/`SOCK_NONBLOCK`/
`MSG_DONTWAIT`, `sendmsg`/`sendmmsg`/`recvmsg`, ICMP `SOCK_DGRAM`/`SOCK_RAW`
con `ping_group_range`, DHCP con renovación/rebinding T1/T2 y TCP fiable
(retransmisión SYN/datos/FIN, backoff RTO, timers en `poll`, reensamblado OOO,
ventana del peer con scaling, congestión mínima, keepalive y TIME_WAIT 60 s;
sin SACK, SYN cookies ni PMTU). F3.2-a/b añade la sincronización, búsqueda e
instalación HTTP de `xpm` con verificación de binario, symlink, payload y base
de datos local; TLS/GPG se validan con fixtures locales. Quedan fuera IPv6,
offloads/VLAN/jumbo/varias colas, NICs más allá de virtio/e1000e/r8169 y
cobertura incompleta de errores ICMP; los smokes son herméticos sin Internet ni
DNS externo. F3.3-a cierra los
nodos de bloque (`/dev/vda1` y montaje por fuente con busybox), F3.3-b cierra 9p
de solo lectura y F3.3-c el 9p read-write (`host0` en `/host`, con verificación
del share en el host). F3.4 cierra la instalación local de `xpm` (binario
dinámico, `.xp`, symlink y payload) y el overlay persistente `/persist` sobre 9p
con dos arranques. Queda la deuda de 9p en xattrs, `mknod` de char/block/socket,
`fsync` desde el VFS, `UTIME_NOW` en época y wrappers obsoletos tras rename.
Deuda de metadatos tras F3.1-c: nodos de
carácter/bloque/socket, rename de directorios sobre overlay, un `dirfd` cuya
ruta ya no existe (borrada o renombrada) y `fcntl` locks. El siguiente bloque
es F5 (hardware real/SMP); builds en chroot y virtio-fs quedan en F6; el flujo
AUR real se validó en el E2E del instalador online (sin smoke QEMU AUR
dedicado; la integración del helper se prueba en `xpm-aur`).

## Validación local de referencia (2026-12-20)

La matriz `scripts/ci-release-matrix.sh` pasó con **16 PASS / 0 FAIL / 7 SKIP**
(pasos opt-in o sin rootfs F6 cacheado), y se validaron dos builds reproducibles
bit a bit del ISO online final `out/kavrion-online/kavrion-2026.12.20-x86_64.iso`
(SHA-256 `82243b58d2250a49b7fc25ee6b1905a849e3af086358465d6a7964bdd640b8a0`),
la autoinstalación E2E `core` (`X_AUR_TOOLS=0`), el E2E interactivo
`full`/Hyprland con AUR real vía `xpm-aur` y el arranque del disco instalado
(UEFI/OVMF) con login `x`/`kavrion`. Tests: `cargo test --workspace --offline`,
`cargo fmt --check`, clippy host+UEFI, `kernel-packaging` (252 checks) y
`mkxiso` (785 tests); la integración del helper AUR se prueba en `xpm-aur`. La
identidad visible es X + kernel Kavrion (`os-release` `NAME/PRETTY_NAME="X"`,
`ID=x`, `ID_LIKE=arch`, hostname `x`, `/etc/issue` `X (Kavrion)`,
`/proc/version` `Kavrion version 0.1.0-kavrion (Kavrion) #1 Kavrion 0.1.0`,
`uname -s` `Linux` por ABI). La serie de login `serial-getty@ttyS0` quedó
verificada con sonda el 2026-12-14 (autologin root, shell interactiva,
`id -u=0` y `F6-LOGIN-OK`); solo queda opcional la verificación de
`NETLINK_AUDIT` y un smoke permanente de login.

## Validación histórica de la instalación offline (2026-12-17)

Validado en local: `cargo test --workspace --offline`, `cargo fmt --check`,
clippy host+UEFI y los tests de `kernel-packaging` verdes; instalación offline
con QEMU/OVMF y arranque del disco instalado hasta `Multi-User System` en ~28 s
de pared (`250ms` kernel + `24.897s` userspace; validación post-instalación
superada), NetworkManager gestiona `lo` y `eth0` como
`connected (externally)`, `ip a`/`route`, `/etc/resolv.conf` con
`nameserver 10.0.2.3` y HTTP/TCP contra `10.0.2.2` OK; sin crash de GLib y solo
`kernel: enosys 467` benigno.

Limitaciones vigentes: el DNS externo no es verificable en el host y los smokes
herméticos no usan Internet ni DNS externo; LUKS y btrfs quedan fuera del MVP;
la identidad visible es X + kernel Kavrion; systemd mantiene el aviso/taint
`old-kernel` por el número `0.1.0` (menor que 5.14), benigno; `polkit.service`
falla en el perfil `core` mínimo.

Pendientes obligatorios (cerrados): identidad X + kernel Kavrion, tiempo de
arranque (~28 s de pared) e instalación completa de `xinstall` con validación
post-instalación.

No hay CI remoto: toda la validación se ejecuta en local; los workflows solo
pueden ser `workflow_dispatch` manuales.
