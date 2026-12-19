# 01 — pirámide y objetivos

[← Índice](../tecnica.md) · [Siguiente: QEMU y sesiones →](02-qemu-y-sesiones.md)

**Versión:** 0.23

## 1. Estado y cobertura

**Estado:** F0 completo, L0 inicial, aceptación F1 de ash interactivo, señales
básicas y Ctrl-C, `poll`/`ppoll` bloqueantes y `epoll` básico, preempción por
timer, estado FPU/SSE2 por tarea, región alta de usuario (base de 64 GiB,
4 GiB; `mmap`/`mprotect`/`munmap`, W+X anónimo privado, `EFAULT` y `SIGSEGV`), `mmap`
file-backed
sobre tmpfs y `CpioFs` del initramfs (`filemap`, con `MAP_SHARED|PROT_WRITE`,
writeback/`msync` y `mprotect` RO->RW en tmpfs), F2.1 cerrado (`filemap` con
pins compartidos y `/proc/meminfo`, `job` con
`SIGSTOP`/`SIGCONT`/`WUNTRACED`/`WCONTINUED`, `ptyjob` con job control de
`bash -i`), empaquetado de la closure dinámica de `cache/rootfs` (hello-dyn y
bash/coreutils), tests e2e integrados del Bloque 3 (`dyn`, `hello-dyn` con
`PT_INTERP`/`ET_DYN` y `ld.so`), el Bloque 4 (`bash`, coreutils dinámicos), el
Bloque 6 (`pty`, `/dev/ptmx`, `/dev/pts/N` y `bash -i`) y el Bloque 7
(`pthread`, create/join, mutex y condición con glibc dinámica), smoke virtio
legacy blk+rng, smoke ext4 read-only sobre virtio-blk, smoke MBR/GPT de la
primera partición (con `/dev/vda1` como block special file y montaje por fuente
en `/mnt2` cuando hay busybox, F3.3-a), demo overlay `/overlay` con
copy-up/whiteout, copy-up de metadatos, hard link, rename de ficheros y xattrs,
smokes de metadatos F3.1-a (`fsmeta`), F3.1-b (`fsat` con `*at` y `dirfd` real,
`xattrflock` con xattrs y `flock`), F3.1-c (`mknod` con FIFO y nodos regulares,
y overlay ampliado con hard link, rename y xattrs), F3.2 (`net` UDP y `tcp`
cliente sobre virtio-net legacy y la red user-mode de QEMU), F3.2-a
(sincronización y búsqueda HTTP de la base de datos de `xpm` con `xpm-net`),
F3.3-b (9p RO con
`9p-smoke.py`) y F3.3-c (9p read-write con create/mkdir/symlink/hard link/
FIFO/rename/chmod/truncate y verificación del share en el host), F3.4
(instalación local de `xpm` con binario dinámico y overlay persistente
`/persist` sobre 9p con dos arranques), todos sobre la pila host + QEMU/OVMF +
shell interactiva. La descarga e instalación de paquetes `xpm` por HTTP, TLS,
la verificación GPG y `xpm-aur` tier 0 están integrados; el AUR real y el mirror externo siguen pendientes (F6/red).

**Validación local de la oleada de instalación offline (2026-12-17).**
`cargo test --workspace --offline`, `cargo fmt --check`, clippy host+UEFI y los
tests de `kernel-packaging` pasaron; la instalación offline y el arranque del
disco instalado en QEMU/OVMF llegaron a `Multi-User System` en ~28 s de pared
(`250ms` kernel + `24.897s` userspace; validación post-instalación superada),
NetworkManager gestionando `lo` y `eth0` como
`connected (externally)`, `ip a`/`route`, `/etc/resolv.conf` con
`nameserver 10.0.2.3` y HTTP/TCP contra `10.0.2.2` OK, sin crash de GLib y con
`kernel: enosys 467` como único `enosys` benigno. Limitaciones: `ping` falla
por falta de sockets ICMP `SOCK_DGRAM`/`SOCK_RAW`, el DNS externo no es
verificable en el host, LUKS/btrfs quedan fuera del MVP y aparece taint
`old-kernel` de systemd por el número `0.1.0` (menor que 5.14), benigno; la identidad ya es Kavrion.

Pendientes obligatorios del propietario (cerrados el 2026-12-17): identidad
Kavrion, arranque ~28 s de pared e instalación completa de `xinstall` con
validación post-instalación y autoinstalación `cidata`.

## 2. Propósito

Verificar el sistema completo, no solo unidades: que la imagen arranque, que el
ABI funcione con binarios Arch reales y que el escritorio no se rompa.

## 3. Pirámide de pruebas

1. Host unit tests (en cada crate).
2. Kernel self-tests (en guest).
3. Boot smoke QEMU/OVMF.
4. Conformidad ABI (LTP subset, glibc, `strace` diff).
5. Integración (pacman, systemd, compositor).
6. Fuzz/estrés (syzkaller, power-cut).
7. Hardware lab.
8. Rendimiento.

## 4. Criterios generales

- Un resultado verde es un marcador final (`<smoke>: OK`) y salida 0; un log con
  líneas parciales no cuenta.
- Un `skipped (...)` no es un fallo, pero tampoco es cobertura completa: si el
  paso era obligatorio para la fase, falta el fixture o la herramienta.
- `TIMEOUT` es un límite duro por sesión; si se agota, el paso falla aunque el
  guest siga vivo. Súbelo solo para diagnosticar, no para ocultar un cuelgue.
- Tests herméticos: sin red externa salvo el job explícito de pacman; `net` y
  `tcp` usan la red user-mode local de QEMU.
- Todo fallo deja log y, si aplica, screenshot; un test que no se puede
  reproducir no cuenta.
- No hay CI remoto: todo se ejecuta en local. La matriz completa se ejecuta en
  local antes de release y el subconjunto de humo, en la validación de cada
  cambio; los workflows solo pueden ser `workflow_dispatch` manuales y no se
  usan como gate ni dependencia.

## 5. Documentación relacionada

- [`README.md`](../../README.md): índice del repositorio y estado resumido.
- [`estructura.md`](../estructura.md): árbol y límites del repo.
- [`qemu/README.md`](../../qemu/README.md): requisitos y smokes.
- [`userland/README.md`](../../userland/README.md): fixtures y ABI.
- [`ci/README.md`](../../ci/README.md): matriz y validación local (sin CI remoto).
