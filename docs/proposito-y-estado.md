# Propósito y estado

Pruebas de integración de kernel: boot en QEMU/OVMF (incluido el KBI con el
initramfs embebido), conformidad ABI, pacman, red virtual fiable (UDP/TCP/
DHCP/ICMP), almacenamiento (virtio-blk, ext4, particiones, overlay, 9p y
persistencia) y paquetes (`xpm` local y sincronización/búsqueda/instalación
HTTP de su base de datos), gráficos e2e y laboratorio de hardware. No es un
crate del workspace: se ejecuta con scripts de `qemu/` y `python3`.

## Encaje en el workspace

This repository is part of the Kavrion kernel workspace. It is not a crate and
has no `Cargo.toml`: the smokes are invoked from the workspace root
(`cargo xtask image` and `bash repos/kernel-tests/qemu/matrix-smoke.sh`). The
userland fixtures use the workspace toolchain and the sibling kernel crates
only through the kernel image under test.

## Niveles

| Nivel | Qué | Herramienta |
|---|---|---|
| L0 | busybox estático | boot smoke |
| L1 | glibc + bash + coreutils | script en guest |
| L2 | pacman + red | `pacman -Sy tree` |
| L3 | systemd | `multi-user.target` |
| L4 | escritorio software | screenshot + input |

## Estado

**F0 completo, aceptación F1, F2.1 cerrado (page cache compartida y job
control de PTY), tests e2e de los Bloques 3, 4, 6 y 7 integrados, F3.1-a,
F3.1-b, F3.1-c, F3.2 (red virtual fiable), F3.2-a/b (sincronización, búsqueda e
instalación HTTP de la base de datos y del paquete `xaudit-hello` de `xpm`),
F3.3-a (nodos de bloque), F3.3-b (9p RO), F3.3-c (9p RW) y F3.4 (instalación
local de `xpm` y overlay persistente sobre 9p) cerrados; ext4 RW acotado, NVMe
real validado con `NVME=1`, el fallback e1000e (sin virtio-net) y el inventario
ACPI/DMAR y VT-d (`iommu-smoke.py`/`iommu-ir-smoke.py`) con remapping/IR y
dominios por BDF implementados y validados; también TLS/GPG, `xpm-aur` tier 0,
TPM/Secure Boot, sandbox y Mesa/Wayland de laboratorio. La identidad visible es
X + kernel Kavrion (`os-release` `NAME/PRETTY_NAME="X"`, `ID=x`,
`ID_LIKE=arch`; hostname `x`; `/etc/issue` `X (Kavrion)`; `/proc/version`
`Kavrion version 0.1.0-kavrion (Kavrion) #1 Kavrion 0.1.0`; `uname -s` sigue
`Linux` por ABI). El flujo AUR real se validó en el E2E del instalador online
(no hay smoke QEMU AUR dedicado; la integración del helper se prueba en
`xpm-aur`). Quedan journal replay de ext4, virtio-fs y la deuda de red (IPv6,
offloads/VLAN/jumbo/varias colas, NICs más allá de virtio/e1000e/r8169 y
cobertura incompleta de errores ICMP); los smokes de red son herméticos con
QEMU user-mode y no usan Internet ni DNS externo**:

ash interactivo con job control (sin aviso de tty), `statx`, `getdents`
clásico, termios/pgrp reales y grupos/sesiones por proceso; señales básicas
con `kill`/`tgkill` y `Ctrl-C` (handler, `rt_sigreturn`, `SIG_IGN` y estado de
`wait4`); `poll`/`ppoll` con bloqueo real y `epoll_create1`/`epoll_ctl`/
`epoll_wait` básicos (`epoll` con `EPOLLET`/`EPOLLONESHOT` por registro; faltan
`epoll_create`, `EPOLLEXCLUSIVE` y anidamiento); `wait4` bloqueante soportado
(el builtin `fork` mantiene `WNOHANG`+`sched_yield`); preempción por timer,
estado FPU/SSE2 por tarea, fixture y smoke de la región alta de usuario (base
de 64 GiB y 4 GiB de tamaño, `mmap`/`mprotect`/`munmap`, `EFAULT` y
`SIGSEGV`), fixture y smoke de `mmap` file-backed (`/hello.txt` en tmpfs, con
`MAP_SHARED|PROT_WRITE`, writeback con `msync` y `mprotect` RO->RW, y
`/usr/bin/hello-dyn` en el `CpioFs` del initramfs), que además valida los pins
compartidos de page cache con `/proc/meminfo` y exige `filemap: share ok`
cuando hay `CpioFs`; fixture y smoke de stop/continue
(`/bin/job`: `SIGSTOP`/`WUNTRACED`, `SIGCONT`/`WCONTINUED`, segundo stop y
`SIGKILL` por grupo); empaquetado de la closure dinámica mínima de
`cache/rootfs` (incluida la de bash/coreutils del Bloque 4); fixture y smoke de
PTY para el Bloque 6 (`/dev/ptmx`, `TIOCGPTN`/`TIOCSPTLCK`/`TIOCSCTTY`,
`/dev/pts/N` y `bash -i`) y de job control sobre PTY (`/bin/ptyjob`: `trap`
`SIGWINCH`, Ctrl-Z, `jobs`, `bg`, `fg`, `kill` y `exit`); fixture C y smoke de
pthread para el Bloque 7 (create/join, mutex y variable de condición; se omite
si el build no pudo compilar el fixture), ext4 read-only y read-write sobre
virtio-blk, smoke MBR/GPT de la primera partición (`read_partitions` integrado;
incluye `/dev/vda1` como block special file y montaje por fuente en `/mnt2`
cuando hay busybox, F3.3-a validado), smoke 9p read-write sobre virtio-9p
legacy (`9p-smoke.py`: share `host0` en `/host`, fase de lectura y fase RW con
verificación en el host), demo
overlay `/overlay` con copy-up, whiteout y copy-up de metadatos (symlink,
chmod, chown y utimensat), smoke de
metadatos locales F3.1-a (`fsmeta-smoke.py`: symlink, hard link, rename, chmod,
chown y utimensat con `stat`/`readlink`), smokes de F3.1-b (`fsat-smoke.py`:
`*at` con un `dirfd` real; `xattrflock-smoke.py`: xattrs y `flock`), smoke de
F3.1-c (`mknod-smoke.py`: FIFO y nodos regulares con `mknodat`/`mknod`) y
smokes de F3.2 (`dhcp-smoke.py`: lease del DHCP integrado de QEMU,
`/etc/resolv.conf` y camino de fallback estático, con renovación/rebinding
T1/T2 en el kernel; `net-smoke.py`: UDP con `socket`/`bind`/`sendto`/
`recvfrom`; `tcp-smoke.py`: TCP cliente fiable con `connect`/`write`/`read`;
`tcp-server-smoke.py`: TCP servidor pasivo con `bind`/`listen`/`accept`
(`accept4` y `Pending::NetAccept` en el kernel) y `hostfwd`) sobre virtio-net
legacy y la red user-mode de QEMU, con `O_NONBLOCK`/`SOCK_NONBLOCK`/
`MSG_DONTWAIT`, `sendmsg`/`sendmmsg`/`recvmsg`, ICMP `SOCK_DGRAM`/`SOCK_RAW`
con `ping_group_range` y TCP fiable con retransmisión SYN/datos/FIN, backoff
RTO, timers en `poll`, reensamblado OOO, ventana del peer con scaling,
congestión mínima, keepalive y TIME_WAIT 60 s (sin SACK, SYN cookies ni PMTU);
más `e1000e-smoke.py` (F5: MAC/link/DHCP/resolv.conf/UDP sin virtio-net) e
`iommu-smoke.py`/`iommu-ir-smoke.py` (F5: inventario ACPI/DMAR con y sin
`-device intel-iommu`, remapping/IR y dominios por BDF validados; quedan
context tables de usuario, fault queues, IOTLB avanzado y validación física);
F3.3-b añade `9p-smoke.py` (9p RO en `/host`) y F3.3-c la fase RW con
verificación del share en el host.

## Documentación relacionada

- [`tecnica/01-piramide-y-objetivos.md`](tecnica/01-piramide-y-objetivos.md):
  propósito, pirámide y criterios generales.
- [`smokes-arranque-y-shell.md`](smokes-arranque-y-shell.md): arranque, shell,
  señales, memoria de usuario, loader dinámico, PTY y pthread.
- [`smokes-graficos.md`](smokes-graficos.md): fbcon, DRM, virtio-gpu, Mesa/Wayland (referencia a [`tecnica/03-smokes/06-wayland-mesa.md`](tecnica/03-smokes/06-wayland-mesa.md)),
  virtio-input y compositor.
- [`smokes-almacenamiento-y-red.md`](smokes-almacenamiento-y-red.md):
  almacenamiento, red, 9p, `xpm` y persistencia.
- [`matriz-y-variables.md`](matriz-y-variables.md): matriz, variables y
  criterios de ejecución.
- [`login-serie.md`](login-serie.md): mapa del rootfs/PAM/NSS, cobertura de
  `serial-getty@ttyS0` y verificación del login serie.
- [`../README.md`](../README.md): índice del repositorio.


L3 systemd: el smoke `F6_SYSTEMD=1` alcanza `Reached target Multi-User
System` y `Startup finished in ...`; con `F6_SYSTEMD_NOCONTAINER=1` el login
serie (`serial-getty@ttyS0`) está verificado con sonda (2026-12-14: autologin
root, shell interactiva, `id -u=0` y `F6-LOGIN-OK`) y el shim está desactivado
por defecto (`F6_SYSTEMD_SHIM=0`). `devtmpfs` implementa `set_owner`/
`set_mode`; `PR_GET_DUMPABLE`, `getpriority`/`setpriority`, `alarm`/`setitimer`
y `vhangup` están implementados, y `keyctl` tiene soporte básico/no-op; solo
queda como opcional la verificación de `NETLINK_AUDIT` y un smoke permanente de
login. El sandbox (`sandbox-smoke.py`), Secure Boot/TPM, Mesa llvmpipe
(`mesa-smoke.py`) y Wayland genérico (`wayland-smoke.py` con
`WAYLAND_SMOKE_SHIM=0`) pasan en el laboratorio; estos smokes se ejecutan a
mano y no están cableados en `matrix-smoke.sh` ni en CI remoto (no existe).

## Validación local (2026-12-20)

La validación local de referencia (2026-12-20) ejecutó
`scripts/ci-release-matrix.sh` con **16 PASS / 0 FAIL / 7 SKIP** (pasos
opt-in o sin rootfs F6 cacheado), validó dos builds reproducibles bit a bit
del ISO online final `out/kavrion-online/kavrion-2026.12.20-x86_64.iso`
(SHA-256 `82243b58d2250a49b7fc25ee6b1905a849e3af086358465d6a7964bdd640b8a0`),
la autoinstalación E2E `core` (`X_AUR_TOOLS=0`) y el E2E interactivo
`full`/Hyprland con AUR real vía `xpm-aur`, y el arranque del disco instalado
con identidad X + Kavrion y login `x`/`kavrion`. Los tests de host/materiales
de la fecha: `cargo test --workspace --offline`, `cargo fmt --check`, clippy
host+UEFI, `kernel-packaging` (252 checks) y `mkxiso` (785 tests); la
integración del helper AUR se prueba en el repo externo `xpm-aur`.

Validación histórica (2026-12-17): la instalación offline con QEMU/OVMF y el
arranque del disco instalado llegaron a `Multi-User System` en ~28 s de pared
(`250ms` kernel + `24.897s` userspace; validación post-instalación superada),
NetworkManager gestionando `lo` y `eth0` como `connected (externally)`, `ip a`/
`route`, `/etc/resolv.conf` con `nameserver 10.0.2.3` y HTTP/TCP contra
`10.0.2.2` OK; no hubo crash de GLib y el único `kernel: enosys` fue `467`,
benigno.

Limitaciones vigentes: el DNS externo no es verificable en el host y los smokes
herméticos no usan Internet ni DNS externo; LUKS y btrfs quedan fuera del MVP;
la identidad visible es X + kernel Kavrion (ver arriba); systemd mantiene el
aviso/taint `old-kernel` por el número `0.1.0` (menor que 5.14), benigno;
`polkit.service` falla en el perfil `core` mínimo. La deuda de red restante es
IPv6, offloads/VLAN/jumbo/varias colas, NICs más allá de virtio/e1000e/r8169 y
cobertura incompleta de errores ICMP.

Pendientes obligatorios (cerrados): identidad X + kernel Kavrion, tiempo de
arranque (~28 s de pared) e instalación completa de `xinstall` con validación
post-instalación.

No hay CI remoto: todos los tests y la matriz se ejecutan en local; los
workflows solo pueden ser `workflow_dispatch` manuales y no se usan como gate.
