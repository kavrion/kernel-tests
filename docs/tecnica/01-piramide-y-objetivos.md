# 01 — pirámide y objetivos

[← Índice](../tecnica.md) · [Siguiente: QEMU y sesiones →](02-qemu-y-sesiones.md)

**Versión:** 0.23

## 1. Estado y cobertura

**Estado:** F0 completo, L0 inicial, aceptación F1 de ash interactivo, señales
básicas y Ctrl-C, `poll`/`ppoll` bloqueantes y `epoll` básico (`EPOLLET`/
`EPOLLONESHOT` por registro; faltan `epoll_create`, `EPOLLEXCLUSIVE` y
anidamiento), preempción por timer, estado FPU/SSE2 por tarea, región alta de
usuario (base de 64 GiB, 4 GiB; `mmap`/`mprotect`/`munmap`, W+X anónimo
privado, `EFAULT` y `SIGSEGV`), `mmap`
file-backed
sobre tmpfs y `CpioFs` del initramfs (`filemap`, con `MAP_SHARED|PROT_WRITE`,
writeback/`msync` y `mprotect` RO->RW en tmpfs), F2.1 cerrado (`filemap` con
pins compartidos y `/proc/meminfo`, `job` con
`SIGSTOP`/`SIGCONT`/`WUNTRACED`/`WCONTINUED`, `ptyjob` con job control de
`bash -i`; `wait4` bloqueante soportado y el builtin `fork` mantiene
`WNOHANG`+`sched_yield`), empaquetado de la closure dinámica de `cache/rootfs`
(hello-dyn y bash/coreutils), tests e2e integrados del Bloque 3 (`dyn`,
`hello-dyn` con `PT_INTERP`/`ET_DYN` y `ld.so`), el Bloque 4 (`bash`, coreutils
dinámicos), el Bloque 6 (`pty`, `/dev/ptmx`, `/dev/pts/N` y `bash -i`) y el
Bloque 7 (`pthread`, create/join, mutex y condición con glibc dinámica), smoke
virtio legacy blk+rng, smoke ext4 read-only y RW acotado sobre virtio-blk,
smoke MBR/GPT de la primera partición (`read_partitions` integrado; con
`/dev/vda1` como block special file y montaje por fuente en `/mnt2` cuando hay
busybox, F3.3-a validado), demo overlay `/overlay` con
copy-up/whiteout, copy-up de metadatos, hard link, rename de ficheros y xattrs,
smokes de metadatos F3.1-a (`fsmeta`), F3.1-b (`fsat` con `*at` y `dirfd` real,
`xattrflock` con xattrs y `flock`), F3.1-c (`mknod` con FIFO y nodos regulares,
y overlay ampliado con hard link, rename y xattrs), F3.2 (`net` UDP y `tcp`
cliente y servidor pasivo sobre virtio-net legacy y la red user-mode de QEMU,
con `O_NONBLOCK`/`SOCK_NONBLOCK`/`MSG_DONTWAIT`, `sendmsg`/`sendmmsg`/`recvmsg`,
ICMP `SOCK_DGRAM`/`SOCK_RAW` + `ping_group_range`, DHCP con renovación/rebinding
T1/T2 y TCP fiable con retransmisión SYN/datos/FIN, RTO, timers en `poll`,
reensamblado OOO, ventana con scaling, congestión mínima, keepalive y TIME_WAIT
60 s; sin SACK, SYN cookies ni PMTU), F3.2-a/b
(sincronización, búsqueda e instalación HTTP de `xpm` con `xpm-net`),
F3.3-b (9p RO con
`9p-smoke.py`) y F3.3-c (9p read-write con create/mkdir/symlink/hard link/
FIFO/rename/chmod/truncate y verificación del share en el host), F3.4
(instalación local de `xpm` con binario dinámico y overlay persistente
`/persist` sobre 9p con dos arranques), NVMe real validado con `NVME=1` y
VT-d con remapping/IR/dominios por BDF validados por `iommu-smoke`/
`iommu-ir-smoke` (quedan context tables de usuario, fault queues, IOTLB
avanzado y validación física), todos sobre la pila host + QEMU/OVMF + shell
interactiva. TLS, GPG y `xpm-aur` tier 0 tienen smokes propios; el flujo AUR
real se validó en el E2E del instalador online (sin smoke QEMU AUR dedicado y
con la integración del helper probada en el repo externo `xpm-aur`). La
identidad visible es X + kernel Kavrion (`os-release` `NAME/PRETTY_NAME="X"`,
`ID=x`, `ID_LIKE=arch`, hostname `x`, `/etc/issue` `X (Kavrion)`,
`/proc/version` `Kavrion version 0.1.0-kavrion (Kavrion) #1 Kavrion 0.1.0`,
`uname -s` `Linux` por ABI). Deuda de red restante: IPv6,
offloads/VLAN/jumbo/varias colas, NICs más allá de virtio/e1000e/r8169 y
cobertura incompleta de errores ICMP; los smokes son herméticos sin Internet ni
DNS externo.

**Validación local de referencia (2026-12-20).** La matriz local
`scripts/ci-release-matrix.sh` pasó con **16 PASS / 0 FAIL / 7 SKIP** (pasos
opt-in o sin rootfs F6 cacheado), dos builds reproducibles bit a bit del ISO
online final `out/kavrion-online/kavrion-2026.12.20-x86_64.iso` (SHA-256
`82243b58d2250a49b7fc25ee6b1905a849e3af086358465d6a7964bdd640b8a0`), la
autoinstalación E2E `core` y el E2E interactivo `full`/Hyprland con AUR real vía
`xpm-aur`, y el arranque del disco instalado con identidad X + Kavrion y login
`x`/`kavrion`; `cargo test --workspace --offline`, `cargo fmt --check`, clippy
host+UEFI, `kernel-packaging` (252 checks) y `mkxiso` (785 tests) pasaron. La
serie de login `serial-getty@ttyS0` quedó verificada con sonda el 2026-12-14
(autologin root, shell interactiva, `id -u=0` y `F6-LOGIN-OK`); solo queda
opcional la verificación de `NETLINK_AUDIT` y un smoke permanente de login.

**Validación histórica (2026-12-17).** La instalación offline y el arranque del
disco instalado en QEMU/OVMF llegaron a `Multi-User System` en ~28 s de pared
(`250ms` kernel + `24.897s` userspace; validación post-instalación superada),
NetworkManager gestionando `lo` y `eth0` como
`connected (externally)`, `ip a`/`route`, `/etc/resolv.conf` con
`nameserver 10.0.2.3` y HTTP/TCP contra `10.0.2.2` OK, sin crash de GLib y con
`kernel: enosys 467` como único `enosys` benigno. Limitaciones vigentes: el DNS
externo no es verificable en el host y los smokes herméticos no lo usan,
LUKS/btrfs quedan fuera del MVP, `polkit.service` falla en el perfil `core`
mínimo y aparece taint `old-kernel` de systemd por el número `0.1.0` (menor que
5.14), benigno.

Pendientes obligatorios (cerrados): identidad X + kernel Kavrion, arranque
~28 s de pared e instalación completa de `xinstall` con validación
post-instalación y autoinstalación `cidata`.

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
- Tests herméticos: sin red externa salvo el job explícito de pacman; los
  smokes de red (`dhcp`, `net`, `tcp`, `e1000e`, `tcp-server`, `xpm-net`, `tls`)
  usan la red user-mode local de QEMU y puertos del host, sin Internet ni DNS
  externo.
- Todo fallo deja log y, si aplica, screenshot; un test que no se puede
  reproducir no cuenta.
- No hay CI remoto: todo se ejecuta en local. La matriz completa se ejecuta en
  local antes de release y el subconjunto de humo, en la validación de cada
  cambio; los workflows solo pueden ser `workflow_dispatch` manuales y no se
  usan como gate ni dependencia.

## 5. Documentación relacionada

- [`README.md`](../../README.md): índice del repositorio y estado resumido.
- [`estructura.md`](../estructura.md): árbol y límites del repo.
- [`login-serie.md`](../login-serie.md): login serie y cobertura XTGETTCAP.
- [`qemu/README.md`](../../qemu/README.md): requisitos y smokes.
- [`userland/README.md`](../../userland/README.md): fixtures y ABI.
- [`ci/README.md`](../../ci/README.md): matriz y validación local (sin CI remoto).
