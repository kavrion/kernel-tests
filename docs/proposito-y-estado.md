# Propósito y estado

Pruebas de integración de kernel: boot en QEMU/OVMF (incluido el KBI con el
initramfs embebido), conformidad ABI, pacman, red virtual (UDP/TCP),
almacenamiento (virtio-blk, ext4, particiones, overlay, 9p y persistencia) y
paquetes (`xpm` local y sincronización HTTP de su base de datos), gráficos e2e
y laboratorio de hardware. No es un crate del workspace: se ejecuta con
scripts de `qemu/` y `python3`.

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
F3.1-b, F3.1-c, F3.2 (red virtual), F3.2-a/b (sincronización, búsqueda e instalación HTTP de
la base de datos de `xpm`), F3.3-a (nodos de bloque), F3.3-b (9p RO), F3.3-c
(9p RW) y F3.4 (instalación local de `xpm` y overlay persistente sobre 9p)
cerrados; ext4 RW acotado, NVMe real, el fallback e1000e (sin virtio-net) y el
inventario ACPI/DMAR y VT-d (`iommu-smoke.py`/`iommu-ir-smoke.py`)
integrados; también la descarga/instalación HTTP de paquetes `xpm`, TLS/GPG,
`xpm-aur` tier 0, TPM/Secure Boot, sandbox y Mesa/Wayland de laboratorio;
quedan journal replay de ext4, virtio-fs y el AUR real**:

ash interactivo con job control (sin aviso de tty), `statx`, `getdents`
clásico, termios/pgrp reales y grupos/sesiones por proceso; señales básicas
con `kill`/`tgkill` y `Ctrl-C` (handler, `rt_sigreturn`, `SIG_IGN` y estado de
`wait4`); `poll`/`ppoll` con bloqueo real y `epoll_create1`/`epoll_ctl`/
`epoll_wait` básicos; preempción por timer, estado FPU/SSE2 por tarea, fixture
y smoke de la región alta de usuario (base de 64 GiB y 1 GiB de tamaño,
`mmap`/`mprotect`/`munmap`, `EFAULT` y `SIGSEGV`), fixture y smoke de `mmap`
file-backed (`/hello.txt` en tmpfs, con `MAP_SHARED|PROT_WRITE`, writeback con
`msync` y `mprotect` RO->RW, y `/usr/bin/hello-dyn` en el `CpioFs` del
initramfs), que además valida los pins compartidos de page cache con
`/proc/meminfo` y exige `filemap: share ok` cuando hay `CpioFs`; fixture y
smoke de stop/continue
(`/bin/job`: `SIGSTOP`/`WUNTRACED`, `SIGCONT`/`WCONTINUED`, segundo stop y
`SIGKILL` por grupo); empaquetado de la closure dinámica mínima de
`cache/rootfs` (incluida la de bash/coreutils del Bloque 4); fixture y smoke de
PTY para el Bloque 6 (`/dev/ptmx`, `TIOCGPTN`/`TIOCSPTLCK`/`TIOCSCTTY`,
`/dev/pts/N` y `bash -i`) y de job control sobre PTY (`/bin/ptyjob`: `trap`
`SIGWINCH`, Ctrl-Z, `jobs`, `bg`, `fg`, `kill` y `exit`); fixture C y smoke de
pthread para el Bloque 7 (create/join, mutex y variable de condición; se omite
si el build no pudo compilar el fixture), ext4 read-only y read-write sobre
virtio-blk, smoke MBR/GPT de la primera partición (incluye `/dev/vda1` como block special
file y montaje por fuente en `/mnt2` cuando hay busybox), smoke 9p read-write
sobre virtio-9p legacy (`9p-smoke.py`: share `host0` en `/host`, fase de
lectura y fase RW con verificación en el host), demo
overlay `/overlay` con copy-up, whiteout y copy-up de metadatos (symlink,
chmod, chown y utimensat), smoke de
metadatos locales F3.1-a (`fsmeta-smoke.py`: symlink, hard link, rename, chmod,
chown y utimensat con `stat`/`readlink`), smokes de F3.1-b (`fsat-smoke.py`:
`*at` con un `dirfd` real; `xattrflock-smoke.py`: xattrs y `flock`), smoke de
F3.1-c (`mknod-smoke.py`: FIFO y nodos regulares con `mknodat`/`mknod`) y
smokes de F3.2 (`dhcp-smoke.py`: lease del DHCP integrado de QEMU y
`/etc/resolv.conf`, con camino de fallback estático; `net-smoke.py`: UDP con
`socket`/`bind`/`sendto`/`recvfrom`; `tcp-smoke.py`: TCP cliente con
`connect`/`write`/`read`; `tcp-server-smoke.py`: TCP servidor pasivo con
`bind`/`listen`/`accept` y `hostfwd`) sobre virtio-net legacy y la red
user-mode de QEMU, más `e1000e-smoke.py` (F5: MAC/link/DHCP/resolv.conf/UDP
sin virtio-net) y `iommu-smoke.py` (F5: inventario ACPI/DMAR con y sin
`-device intel-iommu`, con remapping de traducción/IR y dominios por BDF); F3.3-b añade `9p-smoke.py`
(9p RO en `/host`) y F3.3-c la fase RW con verificación del share en el host.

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
- [`../README.md`](../README.md): índice del repositorio.


L3 systemd: el smoke `F6_SYSTEMD=1` alcanza `Reached target Multi-User
System` y `Startup finished in ...`; con `F6_SYSTEMD_NOCONTAINER=1` el login
serie (`serial-getty@ttyS0`) funciona y el shim está desactivado por defecto
(`F6_SYSTEMD_SHIM=0`). El sandbox (`sandbox-smoke.py`), Secure Boot/TPM,
Mesa llvmpipe (`mesa-smoke.py`) y Wayland genérico (`wayland-smoke.py` con
`WAYLAND_SMOKE_SHIM=0`) pasan en el laboratorio; estos smokes se ejecutan a
mano y no están cableados en `matrix-smoke.sh` ni en CI remoto (no existe).

## Validación local de la instalación offline

En la oleada de instalación offline (2026-12-17), la validación local pasó
`cargo test --workspace --offline`, `cargo fmt --check`, clippy host+UEFI y los
tests de `kernel-packaging`. La instalación offline con QEMU/OVMF y el arranque
del disco instalado llegaron a `Multi-User System` en ~28 s de pared (`250ms`
kernel + `24.897s` userspace; validación post-instalación superada),
NetworkManager gestionando `lo` y `eth0` como `connected (externally)`, `ip a`/`route`, `/etc/resolv.conf` con `nameserver 10.0.2.3` y
HTTP/TCP contra `10.0.2.2` OK; no hubo crash de GLib y el único `kernel: enosys`
fue `467`, benigno.

Limitaciones vigentes: `ping` falla por falta de sockets ICMP
`SOCK_DGRAM`/`SOCK_RAW`; el DNS externo no es verificable en el host; LUKS y
btrfs quedan fuera del MVP; la identidad ya es Kavrion (`uname` `0.1.0-kavrion`, `hostnamectl` OS
Kavrion); systemd mantiene el aviso/taint `old-kernel` por el número `0.1.0`
(menor que 5.14), benigno.

Pendientes obligatorios del propietario (cerrados el 2026-12-17): identidad
Kavrion, tiempo de arranque (~28 s de pared) e instalación completa de
`xinstall` con validación post-instalación.

No hay CI remoto: todos los tests y la matriz se ejecutan en local; los
workflows solo pueden ser `workflow_dispatch` manuales y no se usan como gate.
