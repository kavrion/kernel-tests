# kernel-tests — documentación

`kernel-tests` reúne las pruebas de integración del sistema completo: arranque
UEFI en QEMU/OVMF, smokes por consola serie, fixtures de userland para el
cargador ELF, matriz de humo y validación local (sin CI remoto). No es un crate del workspace: no
tiene `Cargo.toml` y no se ejecuta con `cargo test -p kernel-tests`. Los tests se
lanzan con scripts de `qemu/` y `python3`.

Este directorio es el portal de navegación. [`tecnica.md`](tecnica.md) es el
índice de la documentación técnica; el detalle por dominio vive en
[`tecnica/`](tecnica/) y el mapa de código y las reglas de extensión, en
[`estructura.md`](estructura.md).

## 1. Qué hay en docs/ y cómo usarla

`docs/` no contiene scripts ni fixtures: contiene el portal, el índice, el
detalle técnico y el mapa de código, todo en Markdown. Los comandos concretos de
cada smoke están en [`../qemu/README.md`](../qemu/README.md), el recetario de
ejecución en [`ejecucion.md`](ejecucion.md), y el contrato de los binarios de
prueba en [`../userland/README.md`](../userland/README.md).

| Documento | Responde a | Cuándo abrirlo |
|---|---|---|
| [`../README.md`](../README.md) | Índice del repositorio | Enlaces a las páginas de `docs/` |
| [`README.md`](README.md) | Este portal: estado, inventario, tabla de smokes y mapa de tareas. | Para orientarse y elegir la prueba correcta. |
| [`tecnica.md`](tecnica.md) | Índice técnico: tabla de archivos y orden de lectura. | Para localizar el dominio correcto antes de leer. |
| [`tecnica/`](tecnica/) | Detalle por dominio: pirámide, QEMU, smokes, matriz, ABI/gráficos/estrés, validación local/release y próximos pasos. | Cuando necesites el diseño o los comandos de un área concreta. |
| [`estructura.md`](estructura.md) | Árbol, responsabilidad de cada archivo, dónde añadir smokes/fixtures y qué no debe entrar. | Antes de crear un script o un fixture. |
| [`../qemu/README.md`](../qemu/README.md) | Requisitos de QEMU/OVMF y comportamiento de cada smoke. | Para ejecutar o depurar un smoke aislado. |
| [`../userland/README.md`](../userland/README.md) | Fixtures, layout ELF, ABI de syscalls, `build.sh` y stack SysV. | Para entender o ampliar un binario de prueba. |
| [`../ci/README.md`](../ci/README.md) | Matriz F0/L0, requisitos, logs, líneas serie y validación local. | Para consultar la matriz, criterios y validación local (no hay CI remoto). |
| [`../ci/github-actions.yml`](../ci/github-actions.yml) | Boceto histórico de workflow; no está activo ni se usa. | Solo como referencia histórica. |

### Páginas de dominio del README raíz

El README raíz quedó como índice. Estas páginas conservan su contenido
sustantivo, separado por responsabilidad:

| Página | Contenido |
|---|---|
| [`proposito-y-estado.md`](proposito-y-estado.md) | Propósito, encaje en el workspace, niveles L0-L4 y estado. |
| [`smokes-arranque-y-shell.md`](smokes-arranque-y-shell.md) | Arranque UEFI/KBI/KMA, shell, busybox, ash, señales, poll, preempt, FPU, memoria de usuario, loader dinámico, bash, PTY, job control y pthread. |
| [`smokes-graficos.md`](smokes-graficos.md) | fbcon, DRM, virtio-gpu, virtio-input, compositor, Mesa llvmpipe y Wayland genérico (estado y bloqueos). |
| [`smokes-almacenamiento-y-red.md`](smokes-almacenamiento-y-red.md) | virtio-blk/rng, ext4, particiones, overlay, metadatos, red virtual, 9p, `xpm` y persistencia. |
| [`fixtures-y-userland.md`](fixtures-y-userland.md) | Fixture pthread, closure dinámica de `build.sh`, builtin `run` y syscalls del smoke interactivo. |
| [`matriz-y-variables.md`](matriz-y-variables.md) | Orden y criterios de `matrix-smoke.sh`, variables, timeouts y logs. |
| [`ejecucion.md`](ejecucion.md) | Comandos de la matriz y de cada smoke, desde el workspace y desde `kernel-tests`. |
| [`operacion-y-reglas.md`](operacion-y-reglas.md) | Reglas, tests de host y validación local. |
| [`licencia.md`](licencia.md) | Licencia dual y atribución. |
| [`login-serie.md`](login-serie.md) | Mapa del rootfs/PAM/NSS, cobertura de `serial-getty@ttyS0`, verificación del login serie (2026-12-14), cobertura XTGETTCAP en modo no-contenedor y comandos exactos. |

### Estructura de la documentación técnica

`docs/` es el portal; no duplica el detalle. La documentación técnica se divide
así:

| Archivo | Contenido |
|---|---|
| [`tecnica.md`](tecnica.md) | Índice: tabla archivo -> contenido y orden de lectura. |
| [`tecnica/01-piramide-y-objetivos.md`](tecnica/01-piramide-y-objetivos.md) | Propósito, estado, pirámide y criterios generales. |
| [`tecnica/02-qemu-y-sesiones.md`](tecnica/02-qemu-y-sesiones.md) | QEMU/OVMF, arranque, driver de consola y depuración. |
| [`tecnica/03-smokes.md`](tecnica/03-smokes.md) | Índice del catálogo de fixtures y smokes; el detalle está en `tecnica/03-smokes/`. |
| [`tecnica/03-smokes/`](tecnica/03-smokes/) | Subpáginas del catálogo: arranque/shell, gráficos, almacenamiento/red, ejecución/criterios, red/seguridad/consola (Secure Boot y TPM) y [`06-wayland-mesa.md`](tecnica/03-smokes/06-wayland-mesa.md) (Mesa llvmpipe y Wayland genérico). |
| [`tecnica/04-matriz-y-variables.md`](tecnica/04-matriz-y-variables.md) | Matriz, variables, timeouts, logs y criterios verdes. |
| [`tecnica/05-abi-graficos-estres.md`](tecnica/05-abi-graficos-estres.md) | ABI, gráficos e2e y estrés/fuzz. |
| [`tecnica/06-ci-y-release.md`](tecnica/06-ci-y-release.md) | Validación local, criterio de merge y puertas de release. |
| [`tecnica/07-proximos-pasos.md`](tecnica/07-proximos-pasos.md) | Próximos pasos y deuda. |
| [`estructura.md`](estructura.md) | Mapa del código: árbol, responsabilidades, extensión y límites. |

Regla de tamaño: si un documento de `tecnica/` supera ~400-600 líneas, se divide
por dominio, se actualiza este índice y se dejan enlaces cruzados; no se crea un
monolito nuevo.

Orden recomendado:

1. Lee el README raíz como índice y abre la página de dominio que corresponda.
2. Usa este índice para localizar el smoke o el fixture.
3. Consulta `qemu/README.md` para requisitos y `userland/README.md` para el ABI.
4. Si vas a añadir cobertura, lee `estructura.md` y `ci/README.md` antes de
   tocar `matrix-smoke.sh`.

## 2. Estado actual

Corte de diciembre de 2026. La matriz está pensada para ejecutarse en TCG y,
cuando existe, en KVM; las funcionalidades de F2 y F3 ya están integradas en el
kernel y sus smokes se ejecutan por defecto. Los pasos con fixture opcional se
omiten con aviso cuando la matriz detecta que falta, salvo `fsmeta` y `9p`, que
fallan si no encuentran busybox; `xpm`, `xpm-net` y `xpm-aur` se omiten en la
matriz si falta su bundle o fixture, y `persist` si falta el fixture busybox.
Los que exigen una
closure en la imagen fallan en el preflight del cpio con un mensaje claro.

No hay CI remoto: todas las pruebas y verificaciones se ejecutan en local; los
workflows del workspace solo pueden ser `workflow_dispatch` manuales y no se
depende de ellos.

La validación local de referencia (2026-12-20) ejecutó
`scripts/ci-release-matrix.sh` con **16 PASS / 0 FAIL / 7 SKIP** (pasos
opt-in o sin rootfs F6 cacheado), validó dos builds reproducibles bit a bit
del ISO online final `out/kavrion-online/kavrion-2026.12.20-x86_64.iso`
(SHA-256 `82243b58d2250a49b7fc25ee6b1905a849e3af086358465d6a7964bdd640b8a0`),
la autoinstalación E2E `core` (`X_AUR_TOOLS=0`) y el E2E interactivo
`full`/Hyprland con AUR real vía `xpm-aur`, y el arranque del disco instalado
(UEFI/OVMF) con login `x`/`kavrion`. La identidad visible es X + kernel
Kavrion: `/etc/os-release` con `NAME/PRETTY_NAME="X"`, `ID=x`,
`ID_LIKE=arch`; hostname `x`; `/etc/issue` `X (Kavrion)`; `/proc/version`
`Kavrion version 0.1.0-kavrion (Kavrion) #1 Kavrion 0.1.0`; `uname -s` sigue
siendo `Linux` por ABI. Los tests de host/materiales de la misma fecha:
`kernel-packaging` 252 checks y `mkxiso` 785 tests; la integración del helper
AUR se prueba en el repo externo `xpm-aur` (no hay smoke QEMU AUR dedicado; el
flujo AUR real se validó en el E2E del instalador online). Los smokes
herméticos no usan Internet ni DNS externo.

Validación histórica: la instalación offline con QEMU/OVMF y el arranque del
disco instalado (2026-12-17) llegaron a `Multi-User System` en ~28 s de pared
(`250ms` kernel + `24.897s` userspace; validación post-instalación superada),
sin crash de GLib y con `kernel: enosys 467` como único aviso `enosys` benigno;
NetworkManager gestionaba `lo` y `eth0` como `connected (externally)`, con
`ip a`/`route`, `/etc/resolv.conf` (`nameserver 10.0.2.3`) y HTTP/TCP contra
`10.0.2.2` operativos. La serie de login `serial-getty@ttyS0` quedó
verificada con sonda el 2026-12-14 (autologin root, shell interactiva,
`id -u=0` y `F6-LOGIN-OK`); solo queda como opcional la verificación de
`NETLINK_AUDIT` y un smoke permanente de login.

| Área | Estado | Dónde se prueba |
|---|---|---|
| Arranque UEFI, memoria, paging, ACPI/APIC y shell | Integrado. | `boot-smoke.sh`, `interactive-smoke.py`. |
| Initramfs embebido en el KBI (`.kavrion`) y fallback al fichero | Integrado; ESP solo-KBI y `INITRD_MODE=embedded`, fallback con `INITRD_MODE=file`. | `build-kbi.sh`, `boot-smoke.sh`. |
| Parking de APs tras `ExitBootServices` (F5/ADR-0021) | Integrado; `-smp 4` en TCG y `-smp 4,12,16` en KVM. | `smp-park-smoke.py`. |
| Teclado PS/2/VGA en el TUI de `xinstall` | Integrado; Enter/Enter numérico como CR, flechas como secuencias de escape en modo raw. | `ps2-tui-smoke.py`. |
| Inventario ACPI/DMAR y VT-d (F5) | Integrado; `AcpiTables` (FACP/DSDT/SSDT) y `Dmar` (DRHD/RMRR/ATSR) se publican en serie, el kernel programa VT-d (remap/IR/dominios por BDF) y el smoke arranca con y sin `-device intel-iommu` (`IOMMU=1`, por defecto 0). | `iommu-smoke.py`, `iommu-ir-smoke.py`. |
| Módulo de demostración KMA-M0..M3 | Integrado; el kernel embebe los fixtures y usa `KmaManager` (`init`/`exit`/`Busy`/imports/tampered con W^X). | `kma-smoke.py` (`KMA=1` en la matriz). |
| Shell, VFS tmpfs, `fork`/`wait4` y `execve` | Integrado. | `interactive-smoke.py`. |
| ash interactiva, job control, pipes y redirecciones | Integrado. | `ash-smoke.py`. |
| Señales básicas y Ctrl-C | Integrado. | `signal-smoke.py`. |
| `poll`/`ppoll` y `epoll` básico | Integrado; `epoll` soporta `EPOLLET` y `EPOLLONESHOT` por registro; faltan `epoll_create`, `EPOLLEXCLUSIVE` y anidamiento. | `poll-smoke.py`. |
| Scheduler preemptivo y FPU/SSE2 por tarea | Integrado. | `preempt-smoke.py`, `fpu-smoke.py`. |
| Región alta de usuario, VMAs y `SIGSEGV` | Integrado. | `high-smoke.py`. |
| Page cache, `CpioFs` y `mmap` file-backed | Integrado; `MAP_SHARED\|PROT_WRITE` en tmpfs con writeback/`msync` y `mprotect` RO->RW, y pins compartidos validados con `/proc/meminfo`. | `filemap-smoke.py`. |
| Cargador dinámico y `ld.so` | Integrado. | `dyn-smoke.py`. |
| bash y coreutils dinámicos | Integrado. | `bash-smoke.py`. |
| PTY, `/dev/pts` y `bash -i` | Integrado. | `pty-smoke.py`. |
| Job control PTY (`SIGWINCH`, Ctrl-Z, `jobs`, `bg`, `fg`, `kill`) | Integrado (F2.1). | `ptyjob-smoke.py`. |
| Stop/continue y estados `WUNTRACED`/`WCONTINUED` | Integrado (F2.1). | `job-smoke.py`. |
| Hilos, futex, mutex y condición | Integrado. | `pthread-smoke.py`. |
| virtio-blk legacy y virtio-rng | Integrado. | `virtio-smoke.py`. |
| ext4 read-only sobre virtio-blk | Integrado (F3). | `ext4-smoke.py`. |
| MBR/GPT, primera partición en `/mnt` y `/dev/vda1` como block special file (con busybox) | Integrado (F3.3-a). | `partition-smoke.py`. |
| Overlay con copy-up, whiteout, copy-up de metadatos, hard link, rename de ficheros y xattrs | Integrado (F3.1-c). | `overlay-smoke.py`. |
| Metadatos locales F3.1-a: symlink, hard link, rename, chmod, chown, utimensat y mkdir/rmdir | Implementado en tmpfs y smoke en la matriz (`FSMETA=1`). | `fsmeta-smoke.py`. |
| Syscalls `*at` con `dirfd` real | Integrado (F3.1-b) y smoke en la matriz (`FSAT=1`); deuda en `dirfd` con ruta obsoleta. | `fsat-smoke.py`. |
| xattrs y `flock` | Integrado (F3.1-b) y smoke en la matriz (`XATTRFLOCK=1`); deuda en `fcntl` locks. | `xattrflock-smoke.py`. |
| `mknod`/`mknodat` y FIFOs | Integrado (F3.1-c) y smoke en la matriz (`MKNOD=1`); FIFOs admiten `O_RDWR`; deuda en nodos de carácter/bloque/socket. | `mknod-smoke.py`. |
| UDP, ICMP y DHCP sobre virtio-net legacy y red user-mode | Integrado (F3.2) y smokes en la matriz (`DHCP=1`, `NET=1`); soporta `O_NONBLOCK`/`SOCK_NONBLOCK`/`MSG_DONTWAIT`, `sendmsg`/`sendmmsg`/`recvmsg`, ICMP `SOCK_DGRAM`/`SOCK_RAW` con `ping_group_range` y renovación/rebinding DHCP T1/T2. Deuda: IPv6, offloads/VLAN/jumbo/varias colas, NICs más allá de virtio/e1000e/r8169 y cobertura incompleta de errores ICMP; los smokes son herméticos sin Internet ni DNS externo. | `dhcp-smoke.py`, `net-smoke.py`. |
| TCP cliente y servidor sobre virtio-net legacy y red user-mode | Integrado (F3.2) y smokes en la matriz (`TCP=1`, `TCPSRV=1`); TCP fiable con retransmisión SYN/datos/FIN, backoff RTO, timers en `poll`, reensamblado OOO, ventana del peer con scaling, congestión mínima, keepalive y TIME_WAIT 60 s; `listen`/`accept`/`accept4` y `Pending::NetAccept`. Sin SACK, SYN cookies ni PMTU. | `tcp-smoke.py`, `tcp-server-smoke.py`. |
| e1000e (Intel 82574L) sin virtio-net | Integrado (F5) y smoke opcional en la matriz (`E1000E=1`, por defecto 0); exige MAC/link/DHCP, `/etc/resolv.conf`, MSI-X (`msix=1`, `irq>0`) y UDP echo sobre `-device e1000e`. Sin offloads/VLAN/jumbo ni varias colas. | `e1000e-smoke.py`. |
| 9p read-write sobre virtio-9p legacy (`/host`) | Integrado (F3.3-c) y smoke en la matriz (`NINEP=1`); deuda en xattrs, `mknod` char/block/socket, `fsync` desde el VFS y virtio-fs. | `9p-smoke.py`. |
| Instalación local de `xpm` (binario dinámico, `.xp`, symlink y payload) | Integrado (F3.4) y smoke en la matriz (`XPM=1`); usa `cache/xpm/xpm-local` y `/usr/opt/xpm`. | `xpm-smoke.py`. |
| Sincronización, búsqueda e instalación HTTP de `xpm` | Integrado (F3.2-a/b) y smoke en la matriz (`XPMNET=1`): repositorio local en `0.0.0.0:45680`, QEMU user-mode y virtio-net legacy; `xpm -Sy`, `-Ss xaudit-hello` e instalación de `xaudit-hello` con `XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, `XPM-NET-INSTALL=0`, `XPM-NET-BIN=0`, `XPM-NET-LINK=0`, `XPM-NET-PAYLOAD=0`, `XPM-NET-DB=0` y `XPM-NET-SMOKE-DONE`. Verifica binario, symlink, payload y base de datos local; HTTP plano con `sig_level`/`database_sig_level="never"`. TLS y GPG tienen smokes propios. | `xpm-net-smoke.py`, `tls-smoke.py`, `gpg-smoke.py`. |
| Overlay persistente `/persist` sobre 9p (dos arranques) | Integrado (F3.4) y smoke en la matriz (`PERSIST=1`); requiere busybox. | `persist-smoke.py`. |
| Framebuffer por píxeles | Integrado. | `cargo xtask screenshot`. |
| DRM de memoria, `/dev/dri/card0` y dumb buffers | Integrado (F4.1) y smoke en la matriz (`DRM=1`). | `drm-smoke.py`. |
| virtio-gpu moderno sobre `/dev/dri/card0` | Integrado (F4.1b) y smoke en la matriz (`GPU=1`); se omite si QEMU no anuncia `virtio-gpu-pci`. | `gpu-smoke.py`. |
| virtio-input y `/dev/input/event0` con lectura, `poll` e ioctls evdev | Integrado (F4.2b) y smoke en la matriz (`INPUT=1`); se omite si QEMU no anuncia `virtio-keyboard-pci`. | `input-smoke.py`. |
| Compositor de usuario y presentación por DRM dumb buffer | Integrado (F4.3) y smoke en la matriz (`COMPOSITOR=1`); enlaza el rlib de `kernel-gfx`, compone 640x400 y presenta con `ADDFB2`/`SETCRTC`/`PAGE_FLIP`; se omite sin `virtio-gpu-pci`, `python3` o `bin/compositor`. | `compositor-smoke.py`. |
| Mesa llvmpipe / EGL/GLES sobre rootfs F6 | Pasa en el laboratorio (llvmpipe, píxel 0,128,255,255) con la región alta de 4 GiB y `MAX_VMAS = 1024` (la evidencia original se tomó con 1 GiB). No cableado en la matriz (se ejecuta a mano). | `mesa-smoke.py` (log `cache/f6/logs/mesa-smoke.log`). |
| Wayland genérico (logind, seat, systemd --user, D-Bus, weston headless, wl_shm) | Pasa con `WAYLAND_SMOKE_SHIM=0` (todos los `WLCHK`); `F6_SYSTEMD_SHIM=0` por defecto. No cableado en la matriz (se ejecuta a mano). | `wayland-smoke.py` (log `cache/f6/logs/wayland-smoke.log`). |
| Secure Boot (OVMF secboot + claves locales) | Positivo y negativo verificados en el laboratorio con herramientas locales bajo `cache/tools`; no cableado en la matriz (se ejecuta a mano). | `secureboot-smoke.py` (logs `cache/sb/logs/`). |
| TPM 2.0 (firmware/ACPI y driver con `swtpm`) | Arranque sin regresión, tabla ACPI TPM2 CRB leída por QMP, `kernel: acpi tpm2 rev=`, `kernel: tpm2 ready`, PCR 16 extendida, `/sys/class/tpm/tpm0` (`10:224`, versión 2), `/dev/tpm0` y actividad de OVMF en `swtpm`; no cableado en la matriz (se ejecuta a mano). | `tpm-smoke.py` (logs `cache/sb/logs/`: `tpm-boot.log`, `tpm-swtpm.log`, `tpm-acpi.txt`). |
| Instalación offline/online QEMU/OVMF y disco instalado | Validado en local (2026-12-20): ISO online final reproducible y E2E `core` + interactivo `full`/Hyprland; el arranque instalado muestra identidad X + Kavrion y login `x`/`kavrion`. La validación histórica offline (2026-12-17) llegó a login en ~28 s (`250ms` kernel + `24.897s` userspace; `polkit.service` falla en el perfil `core` mínimo), con NetworkManager gestionando `lo` y `eth0`, `ip a`/`route`, `/etc/resolv.conf` (`nameserver 10.0.2.3`) y HTTP/TCP a `10.0.2.2` OK; sin crash GLib y solo `kernel: enosys 467` benigno. Limitaciones: DNS externo no verificable en el host y no usado por los smokes herméticos, LUKS/btrfs fuera del MVP y aviso `old-kernel` de systemd por el número `0.1.0` (menor que 5.14), benigno. | Validación local E2E (fuera de la matriz de `qemu/`). |

F2.1 quedó cerrado: page cache compartida con pins/refcounts y job control de
PTY (`SIGSTOP`/`SIGCONT`, `WUNTRACED`/`WCONTINUED`, `SIGWINCH`, `jobs`, `bg`,
`fg`). Los smokes `job` y `ptyjob` lo cubren. F3.1-a cubre los metadatos del
filesystem local sobre tmpfs: symlink, hard link, rename, chmod, chown,
utimensat y mkdir/rmdir; `fsmeta-smoke.py` los ejercita con busybox y
`stat`/`readlink`. F3.1-b añade las syscalls `*at` con un `dirfd` real
(`fsat-smoke.py`), los xattrs y `flock` (`xattrflock-smoke.py`) y el copy-up de
metadatos (symlink, chmod, chown y utimensat) sobre `/overlay`
(`overlay-smoke.py`). F3.1-c añade `mknod`/`mknodat` y FIFOs
(`mknod-smoke.py`) y amplía `overlay-smoke.py` con hard link, rename de
ficheros y set/remove de xattrs sobre el archivo copiado. F3.2 cierra la red
virtual: UDP (`net-smoke.py`: socket, bind efímero, `getsockname`, `sendto` y
`recvfrom` bloqueante) y TCP cliente (`tcp-smoke.py`: `connect`, `write` y
`read`) sobre virtio-net legacy y la red user-mode de QEMU, con ping/pong contra
`10.0.2.2`; los smokes son herméticos (sin Internet ni DNS externo). El kernel
soporta `O_NONBLOCK`/`SOCK_NONBLOCK`/`MSG_DONTWAIT`, `sendmsg`/`sendmmsg`/
`recvmsg`, ICMP `SOCK_DGRAM`/`SOCK_RAW` con `ping_group_range`, DHCP con
renovación/rebinding T1/T2, `listen`/`accept`/`accept4` y `Pending::NetAccept`,
y TCP fiable con retransmisión SYN/datos/FIN, backoff RTO, timers en `poll`,
reensamblado OOO, ventana del peer con scaling, congestión mínima, keepalive y
TIME_WAIT 60 s (sin SACK, SYN cookies ni PMTU). F5 añade `e1000e-smoke.py`: el
mismo DHCP/UDP sin virtio-net, con `-device e1000e`, MAC/link y
`/etc/resolv.conf` (matriz `E1000E=1`). F3.3-a cierra los nodos de bloque:
`partition-smoke.py` comprueba `/dev/vda1` como block special file y el montaje
por fuente en `/mnt2` cuando hay busybox, además de la tabla MBR/GPT y `/mnt`;
`kernel-fs::partition::read_partitions` está integrado y el paso está validado.
F3.3-b cerró 9p de solo
lectura y F3.3-c lo amplió a read-write: `9p-smoke.py` expone un share `host0`
que el kernel monta en `/host` sobre virtio-9p legacy, lista y lee `hello.txt`,
comprueba `subdir/nested.txt` y el tipo regular con `bb stat`, y después crea
`rw.txt`/`rwdir`/symlink/hard link/FIFO/`trunc.txt`, renombra, aplica `chmod
600` y `touch -d @1234567890`; al cerrar QEMU verifica el contenido, modo,
mtime, `nlink` y la ausencia de nombres viejos en el share del host; el paso
está verde en la matriz. Queda deuda en nodos de carácter/bloque/socket, rename
de directorios sobre overlay, un `dirfd` con la ruta ya borrada o renombrada,
`fcntl` locks, IPv6, offloads/VLAN/jumbo/varias colas, NICs más allá de
virtio/e1000e/r8169 y cobertura incompleta de errores ICMP. F3.4 cierra la
instalación local de `xpm` y el overlay persistente sobre 9p: `xpm-smoke.py`
instala el paquete `.xp` con el binario dinámico de `cache/xpm/xpm-local` en
una raíz temporal y valida versión, salida 0, symlink y payload;
`persist-smoke.py` escribe `/persist/file.txt` en un primer arranque, verifica
`root/upper/file.txt` en el host y lo lee en un segundo arranque sobre el mismo
share `host0`. Ambos están verdes en la matriz (`XPM=1`, `PERSIST=1`). F3.2-a/b
añade `xpm-net-smoke.py` (`XPMNET=1`): genera un repositorio `xaudit` desde el
paquete externo, lo sirve en `0.0.0.0:45680` sobre HTTP plano, inyecta
`userland/xpm-net.sh` en una copia temporal del initramfs y valida con el `xpm`
pristine `-Sy`, `-Ss xaudit-hello` e instalación de `xaudit-hello`
(`XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, `XPM-NET-INSTALL=0`, `XPM-NET-BIN=0`,
`XPM-NET-LINK=0`, `XPM-NET-PAYLOAD=0`, `XPM-NET-DB=0`, la entrada
`xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`), verificando binario,
symlink, payload y base de datos local; usa `sig_level="never"` y
`database_sig_level="never"`. TLS y GPG se validan con smokes propios; `xpm-aur`
tiene cobertura tier 0 en QEMU, la integración del helper se prueba en el repo
externo `xpm-aur` y el flujo AUR real se validó en el E2E del instalador online
(sin smoke QEMU AUR dedicado). El siguiente bloque es F5 (hardware real/SMP);
builds en chroot y virtio-fs quedan para más adelante. Los smokes se documentan
en `docs/tecnica/03-smokes/05-red-seguridad-consola.md`.
En el corte actual la matriz funcional está verde (incluidos XPMNET, XPM,
PERSIST, NET, TCP, NINEP y el boot KVM); el screenshot se ejecutó aparte y
también pasó.

## 3. Inventario de fixtures y smokes

Convención de comandos:

- Se ejecutan desde la raíz del workspace. `esp` es la ESP generada por
  `cargo xtask image`.
- Desde `repos/kernel-tests`, cambia `repos/kernel-tests/qemu/...` por
  `qemu/...` y `esp` por `../../esp`.
- Todos los smokes Python necesitan `qemu-system-x86_64`, OVMF, una ESP válida y
  `python3` con la biblioteca estándar. La columna «Requiere además» solo lista
  lo específico de cada fila.
- `cache/rootfs` es la cache del rootfs Arch de pruebas; vive fuera del repo y
  no se versiona. Solo se copia la closure mínima que necesita cada fixture.
- `cache/xpm/xpm-local` es el fixture externo de los smokes `xpm` y `xpm-net`:
  aporta el binario dinámico `bin/xpm`, sus bibliotecas `lib/` y el paquete
  `share/*.xp`. `userland/xpm-local.sh` sí se versiona y `build.sh` lo copia
  junto al bundle a `/usr/opt/xpm`; `userland/xpm-net.sh` se versiona y
  `xpm-net-smoke.py` lo inyecta en una copia temporal del initramfs, sin tocar
  la ESP.
- Los smokes de consola comparten el driver `QemuSession`/`AnsiFilter` de
  `interactive-smoke.py` mediante `importlib`; no usan `pexpect`.

| Fixture o entrada | Smoke | Variable de matriz | Qué valida | Requiere además | Comando exacto |
|---|---|---|---|---|---|
| ESP con `EFI/BOOT/BOOTX64.EFI` e `initramfs.cpio` (o solo el KBI), o imagen de disco | `boot-smoke.sh` | `KVM` solo para el paso KVM; TCG siempre; `INITRD_MODE=embedded|file` ad hoc | Arranque, syscall, framebuffer, memoria, paging, ACPI/APIC, `kernel: ap parked=`, timer, procesos, `kernel: entering userland` y prompt `kernel> `. Con `INITRD_MODE` exige el log del initramfs embebido o del fichero. | `bash`, `timeout`, `grep`; KVM opcional con `ACCEL=kvm`. | `bash repos/kernel-tests/qemu/boot-smoke.sh esp` |
| Stub PE + `initramfs.cpio` | `build-kbi.sh` + `boot-smoke.sh` | `INITRD_MODE=embedded` | Añade `.kavrion` con `objcopy` y arranca sin `initramfs.cpio`; exige `initrd: embedded size=`, `kernel: initrd len=`, `kernel: boot ok` y `kernel> `. | `objcopy`, `objdump`; ESP solo-KBI. | `repos/kernel-tests/qemu/build-kbi.sh esp/EFI/BOOT/BOOTX64.EFI repos/kernel-tests/userland/build/initramfs.cpio /tmp/kbi.efi` |
| KMA-M0..M3 | `kma-smoke.py` | `KMA` (matriz; `0` por defecto) | Carga, inicializa, comprueba `Busy`, descarga y valida imports/tampered con `KmaManager`; exige `kernel: kma init=0x4b4d41`, `kernel: kma exit=ok`, `kernel: kma imports=ok`, `kernel: kma tampered=rejected` y `kernel: boot ok`, y rechaza `kernel: kma error`. Con `SMP=1` arranca con `-smp 4`. | ESP, OVMF y `python3`; los fixtures van dentro del kernel. | `python3 repos/kernel-tests/qemu/kma-smoke.py esp` |
| Shell y `/bin/echo` estáticos | `interactive-smoke.py` | `INTERACTIVE`; `BUSYBOX=1` opcional | `ls`, `cat`, `pid`, ciclo `fork`/`wait4`, `run`/`execve` y salida. | Nada; busybox es opcional. | `python3 repos/kernel-tests/qemu/interactive-smoke.py esp` |
| busybox estático en `userland/build/busybox` | `ash-smoke.py` | `ASH` | ash interactiva, job control, `ls -l`, pipes, `dd`, redirecciones, `/dev/null` y procfs. | Fixture busybox y su cpio. | `python3 repos/kernel-tests/qemu/ash-smoke.py esp` |
| `/bin/sig` y busybox en la imagen | `signal-smoke.py` | `SIGNAL` | `rt_sigaction`/`rt_sigreturn`, `SIG_IGN`, `kill`, `wait4` y Ctrl-C sobre el grupo de primer plano. | Fixture busybox dentro de la ESP (`bb sh`). | `python3 repos/kernel-tests/qemu/signal-smoke.py esp` |
| `/bin/polltest` | `poll-smoke.py` | `POLL` | `poll`/`ppoll` bloqueantes, `epoll_create1`/`ctl`/`wait`, payload del pipe. | Nada. | `python3 repos/kernel-tests/qemu/poll-smoke.py esp` |
| `/bin/spin` | `preempt-smoke.py` | `PREEMPT` | La IRQ 32 desaloja un bucle de ring 3 sin syscalls; exige `kernel: preempt `. | Nada. | `python3 repos/kernel-tests/qemu/preempt-smoke.py esp` |
| `/bin/fpu` | `fpu-smoke.py` | `FPU` | XMM0..XMM7 sobreviven a 1000 `sched_yield` y a la preempción; SSE2 por tarea. | Nada. | `python3 repos/kernel-tests/qemu/fpu-smoke.py esp` |
| `/bin/highmem` | `high-smoke.py` | `HIGH` | Región alta en la base de 64 GiB con 4 GiB de tamaño, `mmap` anónimo, W+X anónimo privado y transiciones `mprotect`, `munmap`, `EFAULT`, `SIGSEGV` y `MAP_FIXED`. | Nada. | `python3 repos/kernel-tests/qemu/high-smoke.py esp` |
| `/bin/sandbox` | `sandbox-smoke.py` | — (manual, no cableado) | Namespaces de montaje (`unshare`, tmpfs, `open_tree`/`move_mount`/`mount_setattr`), DAC/sticky/`CAP_SYS_ADMIN`, seccomp BPF (`ERRNO`/`KILL_PROCESS`, herencia exec), file capabilities (`CAP_SETFCAP`/exec/`no_new_privs`), nodo `S_IFSOCK` de AF_UNIX, opciones tmpfs y timeouts de futex; marcadores `sandbox: <check> ok`, `sandbox: ok` y `sandbox: status=0`. | ESP, OVMF y `python3`; sin busybox. | `python3 repos/kernel-tests/qemu/sandbox-smoke.py esp` |
| `/bin/filemap` y, si existe, la closure de `cache/rootfs` | `filemap-smoke.py` | `FILEMAP` | `mmap` file-backed en tmpfs (con `MAP_SHARED\|PROT_WRITE`, writeback con `msync` y `mprotect` RO->RW) y `CpioFs` (donde `MAP_SHARED\|PROT_WRITE` y `mprotect` RO->RW siguen `EINVAL`); `EINVAL` por offset no alineado; pins compartidos con `/proc/meminfo` y `filemap: share ok`; exige `filemap: shared rw ok`; el kernel actual monta `/usr` como `CpioFs` y valida `filemap: cpio ok`, aunque el smoke sigue aceptando `filemap: cpio skip` como compatibilidad. | Nada obligatorio; sin `CpioFs` solo valida tmpfs. | `python3 repos/kernel-tests/qemu/filemap-smoke.py esp` |
| busybox con applets de metadatos (`rm`, `mkdir`, `dd`, `ln`, `mv`, `chmod`, `chown`, `stat`, `readlink`, `touch`) | `fsmeta-smoke.py` | `FSMETA` | Symlink, hard link, rename, chmod, chown y utimensat con `stat`/`readlink`; exige `600:1000:1000:2`, `symbolic link`, destino `a` y mtime `1234567890`; `mkdir` en preparación y `rmdir` sin check explícito. | Fixture busybox y applets; no se omite si faltan. | `python3 repos/kernel-tests/qemu/fsmeta-smoke.py esp` |
| `/bin/fsat` | `fsat-smoke.py` | `FSAT` | `openat`/`newfstatat`/`mkdirat`/`symlinkat`/`readlinkat`/`linkat`/`renameat`/`fchmodat`/`fchownat`/`utimensat`/`unlinkat` relativos a un `dirfd` real; `EBADF`, `ENOTDIR` y ruta absoluta con `dirfd` inválido. | Nada; el fixture se empaqueta siempre. | `python3 repos/kernel-tests/qemu/fsat-smoke.py esp` |
| `/bin/xattrflock` | `xattrflock-smoke.py` | `XATTRFLOCK` | `fsetxattr`/`fgetxattr`/`flistxattr`/`fremovexattr` y variantes por ruta; `XATTR_CREATE`/`XATTR_REPLACE`, `ENODATA`; `flock` `SH`/`EX`/`NB`/`UN`, `dup` comparte OFD y bloqueo real con `fork`+`pipe`. | Nada; el fixture se empaqueta siempre. | `python3 repos/kernel-tests/qemu/xattrflock-smoke.py esp` |
| `/bin/mknod` | `mknod-smoke.py` | `MKNOD` | `mknodat` de FIFO (`S_IFIFO`) y regular (`S_IFREG`), `mknod` absoluto, tipos con `newfstatat`, I/O no bloqueante sobre la FIFO, EOF al cerrar el último escritor y limpieza con `unlinkat`/`AT_REMOVEDIR`. | Nada; el fixture se empaqueta siempre. | `python3 repos/kernel-tests/qemu/mknod-smoke.py esp` |
| `/bin/net` | `net-smoke.py` | `NET` | UDP sobre virtio-net legacy: `socket(AF_INET, SOCK_DGRAM)`, `bind(0.0.0.0:0)`, `getsockname`, `sendto` a `10.0.2.2:45678` y `recvfrom` bloqueante con `ping`/`pong`; exige el origen y que el servidor reciba el datagrama. | Servidor UDP del smoke en `0.0.0.0:45678` (puerto libre); el fixture se empaqueta siempre. | `python3 repos/kernel-tests/qemu/net-smoke.py esp` |
| `/bin/net` (sin virtio-net) | `e1000e-smoke.py` | `E1000E` | Fallback e1000e: exige `kernel: virtio-net none`, `kernel: e1000e mac=... link=up`, `kernel: dhcp lease ip=10.0.2.15`, `kernel: net device=e1000e`, `cat /etc/resolv.conf` con el nameserver y el UDP echo del builtin `net`. | Puerto UDP 45678 libre; `QEMU` con `-device e1000e`; sin busybox. | `python3 repos/kernel-tests/qemu/e1000e-smoke.py esp` |
| ESP sin dispositivos extra (dos arranques) | `iommu-smoke.py` | `IOMMU` (0 por defecto) | Inventario ACPI/DMAR y VT-d: con `-device intel-iommu` exige `kernel: acpi tables=N dsdt=yes|no ssdt=N`, `kernel: iommu dmar units=N` con `N>0` y `kernel: iommu remap ok`; sin el dispositivo acepta `iommu dmar none` o ausencia. Rechaza `acpi error`, `iommu error`, `iommu remap error`, `boot error` y `panic`. | `QEMU` con `q35` e `intel-iommu`; sin busybox. | `python3 repos/kernel-tests/qemu/iommu-smoke.py esp` |
| `/bin/tcp` | `tcp-smoke.py` | `TCP` | TCP cliente sobre virtio-net legacy: `socket(AF_INET, SOCK_STREAM)`, `connect` a `10.0.2.2:45679` con reintento `EAGAIN`, `write`/`read` ping/pong y cierre; exige que el servidor reciba el `ping`. | Servidor TCP del smoke en `0.0.0.0:45679` (puerto libre); el fixture se empaqueta siempre. | `python3 repos/kernel-tests/qemu/tcp-smoke.py esp` |
| Share 9p temporal (`hello.txt`, `subdir/nested.txt`) | `9p-smoke.py` | `NINEP` | 9p read-write sobre virtio-9p legacy: lectura (`ls`/`cat`/`bb stat`) y fase RW con create/mkdir/symlink/hard link/FIFO/rename/chmod/truncate; verifica el share en el host (contenido, modo `600`, mtime `1234567890`, `nlink = 2`, ausencia de nombres viejos). | QEMU con `virtio-9p-pci` y busybox (`bb` y `bb sh`); sin él falla. | `python3 repos/kernel-tests/qemu/9p-smoke.py esp` |
| Share 9p temporal con `root/{lower,upper,work}` y la ESP | `persist-smoke.py` | `PERSIST` | Overlay persistente `/persist` sobre 9p: primer arranque escribe `/persist/file.txt`, el host comprueba `root/upper/file.txt` y que `root/lower` no cambia; segundo arranque lee el archivo. Exige `kernel: persist overlay ok` en ambos arranques. | Busybox (`bb sh`); la matriz omite el paso si falta el fixture o `python3`. | `python3 repos/kernel-tests/qemu/persist-smoke.py esp` |
| `cache/xpm/xpm-local` (`bin/xpm`, `lib/`, `share/*.xp`) copiado a `/usr/opt/xpm` | `xpm-smoke.py` | `XPM` | Instalación local de `xpm`: `xpm 0.1.1`, `XPM-VERSION=0`, `XPM-INSTALL=0`, symlink `xaudit-link -> xaudit-hello`, payload `payload` y `XPM-SMOKE-DONE`. | Fixture externo `cache/xpm/xpm-local` y busybox (`bb sh`); la matriz omite el paso si falta el fixture. El smoke individual no hace preflight y falla si la imagen no lleva el bundle o busybox. | `python3 repos/kernel-tests/qemu/xpm-smoke.py esp` |
| Repositorio `xaudit` generado desde `cache/xpm/xpm-local/share/xaudit-hello-1.0.0-1-x86_64.xp` y `userland/xpm-net.sh` | `xpm-net-smoke.py` | `XPMNET` | Sincronización, búsqueda e instalación HTTP de `xpm` (F3.2-a/b): servidor local en `0.0.0.0:45680`, `xpm -Sy`, `xpm -Ss xaudit-hello`, instalación de `xaudit-hello`; exige `XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, `XPM-NET-INSTALL=0`, `XPM-NET-BIN=0`, `XPM-NET-LINK=0`, `XPM-NET-PAYLOAD=0`, `XPM-NET-DB=0`, `xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`; verifica binario, symlink, payload y base de datos local; HTTP plano con `sig_level`/`database_sig_level="never"` e inyección en una ESP temporal sin tocar `esp/`. | Fixture externo `cache/xpm/xpm-local`, busybox (`bb sh`) y puerto 45680 libre; la matriz lo omite si falta `python3`, la cache o el fixture busybox. | `python3 repos/kernel-tests/qemu/xpm-net-smoke.py esp` |
| `cache/xpm/xpm-aur/bin/xpm-aur`, `xpm-aur.sh` y bibliotecas en `/usr/opt/xpm/lib` | `xpm-aur-smoke.py` | `XPMAUR` | Tier-0 hermético del PIE `xpm-aur 0.1.4`: `--version`, `--help` y marcadores `XPM-AUR-VERSION=0`, `XPM-AUR-HELP=0`, `XPM-AUR-SMOKE-DONE`; no ejecuta RPC AUR ni builds. | `cache/xpm/xpm-aur/bin/xpm-aur`, bibliotecas de `cache/xpm/xpm-local/lib` o `cache/xpm/bundle/lib` y busybox (`bb sh`); la matriz y el script lo omiten si falta el fixture. | `python3 repos/kernel-tests/qemu/xpm-aur-smoke.py esp` |
| `gpg` y closure de `cache/rootfs/usr/bin/gpg` + fixtures en `/usr/opt/f3` | `gpg-smoke.py` | `GPG` | Firma GPG buena y manipulada con anillo legacy; exige `Good signature`, `GPG-GOOD=0`, `GPG-BAD=0` y `GPG-SMOKE-DONE`. | `gpg` del host, `ldd`, `cache/rootfs/usr/bin/gpg` y busybox (`bb sh`); se omite si falta alguno. | `python3 repos/kernel-tests/qemu/gpg-smoke.py esp` |
| CA local, CA incorrecta, certificado y cliente TLS hermético en `/usr/opt/f3` | `tls-smoke.py` | `TLS` | TLS verificado por HTTPS en `0.0.0.0:45681`: payload servido, `TLS-SMOKE=OK`, `TLS-SMOKE-GOOD=0`, `TLS-SMOKE-BAD-CA=0` y `TLS-SMOKE-DONE`. | `openssl` del host, cliente hermético (`cache/rootfs` o compilado contra OpenSSL), busybox (`bb sh`) y puerto 45681 libre; se omite si falta. | `python3 repos/kernel-tests/qemu/tls-smoke.py esp` |
| `/bin/job` | `job-smoke.py` | `JOB` | `SIGSTOP`/`WUNTRACED`, `SIGCONT`/`WCONTINUED`, segundo stop y `SIGKILL` por grupo. | Nada. | `python3 repos/kernel-tests/qemu/job-smoke.py esp` |
| builtin `dyn` + `/usr/bin/hello-dyn` + `ld.so` + libc | `dyn-smoke.py` | `DYN` | `ET_DYN`, `PT_INTERP`, auxv, entrada en `ld.so` y salida `hello dynamic`. | Closure dinámica de `cache/rootfs`; preflight del cpio. | `python3 repos/kernel-tests/qemu/dyn-smoke.py esp` |
| builtin `bash` + `/usr/bin/bash` + coreutils | `bash-smoke.py` | `BASH` (especial) | bash dinámico, pipe hacia `cat`, `ls`/`head` y salida 0. | Closure de bash/coreutils de `cache/rootfs`; preflight del cpio. | `python3 repos/kernel-tests/qemu/bash-smoke.py esp` |
| `/bin/pty` + `/usr/bin/bash` + readline/ncursesw | `pty-smoke.py` | `PTY` | `/dev/ptmx`, `TIOCSPTLCK`/`TIOCGPTN`/`TIOCSCTTY`, `/dev/pts/<N>`, `setsid`/`dup2` y `bash -i`. | Fixture `bin/pty` y closure de bash en la ESP. | `python3 repos/kernel-tests/qemu/pty-smoke.py esp` |
| `/bin/ptyjob` + `/usr/bin/bash` + readline/ncursesw | `ptyjob-smoke.py` | `PTYJOB` | `bash -i` sobre PTY: `SIGWINCH` con `trap`, Ctrl-Z, `jobs`, `bg`, `fg`, `kill -9 %1` y `exit`. | `bin/ptyjob` y closure de bash; preflight del cpio. | `python3 repos/kernel-tests/qemu/ptyjob-smoke.py esp` |
| `/usr/bin/pthread` + libc + `ld.so` | `pthread-smoke.py` | `PTHREAD` | `pthread_create`/`join`, mutex, condición y contador 20000 con hilos reales. | `gcc`/`cc` y `cache/rootfs`; si falta el fixture, la matriz lo omite. | `python3 repos/kernel-tests/qemu/pthread-smoke.py esp` |
| Disco raw temporal de 1 MiB con `KERNEL0!` y virtio-rng | `virtio-smoke.py` | `VIRTIO` | virtio-blk legacy: capacidad 2048, sector 0 y self-test de solo lectura; RNG inicializado. | Nada; crea y borra su disco. | `python3 repos/kernel-tests/qemu/virtio-smoke.py esp` |
| Imagen ext4 temporal de 16 MiB con `hello.txt` y `subdir/` | `ext4-smoke.py` | `EXT4` | Montaje ext4 read-only en `/mnt`, `ls /mnt`, `cat /mnt/hello.txt` y salida. | `mkfs.ext4`; sin él se omite con aviso. | `python3 repos/kernel-tests/qemu/ext4-smoke.py esp` |
| Dos imágenes de 32 MiB: MBR y GPT con ext4 en la primera partición | `partition-smoke.py` | `PARTITION` | Tabla MBR/GPT, geometría, magic ext4, montaje de la primera partición en `/mnt`, lectura y, con busybox, `/dev/vda1` como block special file y montaje por fuente en `/mnt2`. | `sfdisk`, `sgdisk` y `mkfs.ext4`; sin ellos se omite. Busybox es opcional: sin él se omiten los checks de `/dev/vda1`. | `python3 repos/kernel-tests/qemu/partition-smoke.py esp` |
| Demo overlay del kernel + busybox | `overlay-smoke.py` | `OVERLAY` | Lower `hello.txt`/`dir`, copy-up con `echo >`, symlink/readlink/`stat %F`, chmod 640, chown 1000:1000, `touch @1234567890` sobre archivo/directorio del lower, set/remove de xattr (`user.k`), hard link con `nlink` 2→1 y `cat`, rename de fichero con comprobación del nombre viejo, y whiteout tras `rm` (ENOENT). | Fixture busybox (`bb sh` y applet `setfattr`); no usa loop ni root. | `python3 repos/kernel-tests/qemu/overlay-smoke.py esp` |
| Framebuffer de la ESP | `cargo xtask screenshot` | `SCREENSHOT` | Consola monocroma con píxeles de texto (sin bandas de color). | `cargo`, QEMU/OVMF; siempre usa `esp/`. | `cargo xtask screenshot` |
| Rootfs F6 (`cache/f6/arch-rootfs.img`) y probes del laboratorio | `mesa-smoke.py` | — (manual, no cableado) | EGL/GLES llvmpipe: `mesa-probe: OK`, `mesa-lab: OK` (pasa con 4 GiB y 1024 VMAs; evidencia original con 1 GiB). | QEMU/OVMF, `cache/f6/arch-rootfs.img` (2 GiB), KVM recomendado; `ROOTFS_BUS=virtio` o `nvme`. | `python3 repos/kernel-tests/qemu/mesa-smoke.py esp` |
| Rootfs F6 y systemd 262 de laboratorio | `wayland-smoke.py` | — (manual, no cableado) | `logind`/`seat0`, `systemd --user`, D-Bus de usuario, `XDG_RUNTIME_DIR`, `weston --backend=headless`, `wayland-info`, `wl_shm_probe`; marcadores `WLCHK-*=ok` (pasa con `WAYLAND_SMOKE_SHIM=0`). | Imagen F6, `virtio-gpu-pci`/teclado/ratón (opcional `WAYLAND_SMOKE_DEVICES=0`); shim desactivado por defecto (`WAYLAND_SMOKE_SHIM=0`). | `python3 repos/kernel-tests/qemu/wayland-smoke.py esp` |
| ESP + OVMF Secure Boot + herramientas locales | `secureboot-smoke.py` | — (manual, no cableado) | PE sin firmar rechazado, PE firmado con initramfs externo o embebido arranca a userland; `sbverify` acepta/rechaza correctamente; con `SB_KBI=1` (por defecto) arranca el KBI firmado si hay `build-kbi.sh`, `initramfs.cpio`, `objcopy` y `objdump`; logs en `cache/sb/logs/`. | `OVMF_CODE.secboot.4m.fd`, `openssl`, `sbsign`/`sbverify`, `virt-fw-vars` (o `SB_TOOLS_DIR`); `objcopy`/`objdump` opcionales para KBI; `SB_STRICT=1` y `SB_KEEP=1` opcionales. | `python3 repos/kernel-tests/qemu/secureboot-smoke.py esp` |
| OVMF + `swtpm` (`tpm-crb`) | `tpm-smoke.py` | — (manual, no cableado) | ACPI TPM2 CRB leída por QMP, comandos TPM2 en `swtpm`, arranque sin regresión, `kernel: acpi tpm2 rev=`, `kernel: tpm2 ready`, `kernel: tpm2 pcr16 extend ok`, `/sys/class/tpm/tpm0` (`10:224`, versión 2) y `/dev/tpm0`; logs en `cache/sb/logs/` (`tpm-boot.log`, `tpm-swtpm.log`, `tpm-acpi.txt`). | `swtpm`, OVMF, QEMU; `TPM_WORK_DIR`/`TPM_STATE_DIR`/`TPM_LOG_DIR`, `TPM_STRICT=1`/`TPM_KEEP=1` opcionales. | `python3 repos/kernel-tests/qemu/tpm-smoke.py esp` |

`userland/hello.rs` es el fixture de compatibilidad con `int 0x80`; no tiene smoke de consola propio: `build.sh` lo compila y valida entry, segmentos y `.bss`.

`BASH` es una variable especial de bash: `BASH=0` debe exportarse en el entorno
del comando (`BASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh`), porque el
script recupera el valor original desde `/proc/$$/environ`. `KVM` solo controla
el segundo boot smoke; el paso TCG no se omite.

## 4. Cómo funciona la matriz

La matriz se ejecuta con:

```bash
bash repos/kernel-tests/qemu/matrix-smoke.sh
```

Pasos, en orden:

1. Comprueba que la imagen y `qemu-system-x86_64` existen.
2. Boot smoke con `ACCEL=tcg`.
2a. KBI embebido (`kbi-smoke.sh`) con `ACCEL=tcg` salvo `KBI=0`.
2b. KMA-M0..M3 con `ACCEL=tcg` si `KMA=1` (con `SMP=1`, `-smp 4`).
2c. Parking de APs TCG (`smp-park-smoke.py`, `CPUS=4`) y KVM (`CPUS=4,12,16`) salvo `SMP=0`.
3. Boot smoke con `ACCEL=kvm` si `/dev/kvm` existe y es legible/escritible;
   `KVM=0` lo omite. Si el dispositivo existe pero no es accesible, la matriz
   falla en vez de continuar; tras el boot KVM repite el parking de APs.
4. fbcon, drm, gpu, compositor, input, xhci input si `XHCI=1`, virtio, ext4,
   ext4 rw, AML poweroff, nvme si `NVME=1`, iommu si `IOMMU=1` (e `iommu-ir`
   con `IOMMU_IR=1`), partition, overlay, interactivo, ash, signal, poll,
   preempt, fpu, high, filemap, fsmeta, fsat, xattrflock, mknod, dhcp, net,
   tcp, e1000e si `E1000E=1`, tcp-server, 9p, persist, xpm, xpm-net, xpm-aur,
   gpg, tls, job, dyn, bash, pty, ptyjob y pthread, todos con `ACCEL=tcg` y
   el mismo `TIMEOUT` (salvo partition, iommu, persist y xpm/xpm-net, que
   aplican o definen timeouts propios: 90 s en script para nets/iommu/nvme y
   240 s para xpm/xpm-net si no se define `TIMEOUT`; la matriz les pasa su
   `TIMEOUT`).
   `fsmeta` va después de `filemap` y antes de `fsat`; no hace preflight de
   busybox, así que si falta el fixture falla en vez de omitirse. `fsat`,
   `xattrflock`, `mknod`, `dhcp`, `net`, `tcp`, `e1000e`, `tcp-server`, `9p`,
   `persist`, `xpm`, `xpm-net`, `xpm-aur`, `gpg` y `tls` van entre `fsmeta` y
   `job`; `net`/`tcp` usan virtio-net legacy, la red user-mode de QEMU y los
   puertos 45678/45679 del host, y no necesitan busybox ni `cache/rootfs`.
   `xpm-net` usa la misma red y virtio-net legacy con el puerto 45680: sirve
   un repositorio local `xaudit`, instala `xaudit-hello` por HTTP plano
   (`sig_level`/`database_sig_level="never"`) y exige
   `XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, `XPM-NET-INSTALL=0`,
   `XPM-NET-BIN=0`, `XPM-NET-LINK=0`, `XPM-NET-PAYLOAD=0`, `XPM-NET-DB=0` y
   `XPM-NET-SMOKE-DONE`; requiere `cache/xpm/xpm-local` y busybox (`bb sh`).
   `xpm-aur` inyecta el PIE externo y sus bibliotecas en una ESP temporal y
   exige `--version`, `--help` y los marcadores `XPM-AUR-*`; `gpg` y `tls`
   usan fixtures locales y puertos/piezas propias sin salir a Internet. `9p`
   usa virtio-9p legacy, ejecuta la fase de lectura y la fase RW y no hace
   preflight de busybox: `bb` y `bb sh` son obligatorios y, sin `/bin/busybox`,
   falla. `persist` reutiliza virtio-9p legacy con dos arranques y requiere
   busybox. `xpm`, `xpm-net`, `xpm-aur`, `gpg` y `tls` usan fixtures externos
   o de `cache/rootfs`; la matriz los omite si faltan.
5. Screenshot con `cargo xtask screenshot` salvo `SCREENSHOT=0`.

Los logs de boot quedan en `target/kernel-tests/boot-smoke-tcg.log` y
`target/kernel-tests/boot-smoke-kvm.log`, con copias temporales de OVMF en el
mismo directorio. Los demás smokes anuncian su progreso por stdout y, al fallar,
imprimen las últimas 40 líneas de la consola serie y el `stderr` de QEMU; la
excepción es `fsmeta-smoke.py`, que solo imprime el check que falta. En los
smokes individuales, `SERIAL_LOG=<ruta>` guarda la consola cruda; la matriz usa
sus propios logs.

Variables de control:

- `SCREENSHOT`, `FBCON`, `DRM`, `GPU`, `COMPOSITOR`, `INPUT`, `VIRTIO`,
  `EXT4`, `EXT4RW`, `AML`, `PARTITION`, `OVERLAY`, `INTERACTIVE`, `ASH`,
  `SIGNAL`, `POLL`, `PREEMPT`, `FPU`, `HIGH`, `FILEMAP`, `FSMETA`, `FSAT`,
  `XATTRFLOCK`, `MKNOD`, `DHCP`, `NET`, `TCP`, `TCPSRV`, `NINEP`, `PERSIST`,
  `XPM`, `XPMNET`, `XPMAUR`, `GPG`, `TLS`, `JOB`, `DYN`, `BASH`, `PTY`,
  `PTYJOB`, `PTHREAD`: `1` por defecto; `0` omite el paso.
- `KVM`, `SMP`, `KBI`, `IOMMU_IR`: `1` por defecto; `KVM=0` evita el boot KVM
  aunque exista `/dev/kvm`, `SMP=0` omite el parking de APs y `KBI=0` omite el
  KBI embebido.
- `KMA`, `XHCI`, `NVME`, `IOMMU`, `E1000E`: `0` por defecto; `1` añade el
  smoke correspondiente (el de IOMMU arranca dos veces, con y sin
  `-device intel-iommu`).
- `TIMEOUT`: segundos por sesión (60 por defecto en la matriz). Valores por
  defecto de los scripts si no se define: 90 s en `fsmeta`, `dhcp`, `net`,
  `tcp`, `tcp-server`, `e1000e`, `9p`, `gpu`, `compositor`, `input` y
  `xhci-input`; `iommu-smoke.py` 90 s por arranque e `iommu-ir-smoke.py` 120 s
  por arranque; `nvme-smoke.py`, `partition-smoke.py` y `persist-smoke.py`
  usan 60 s (los dos últimos por arranque); `xpm`, `xpm-net` y `xpm-aur` 240 s;
  `gpg` y `tls` 180 s. La matriz les pasa su `TIMEOUT` cuando aplica.
- `QEMU`, `OVMF_CODE`, `OVMF_VARS`, `CARGO`: binario y firmware alternativos.
- **No cableados en la matriz**: `matrix-smoke.sh` no define variables `MESA`,
  `WAYLAND`, `SECUREBOOT`, `TPM` ni `SANDBOX` y no ejecuta `sandbox-smoke.py`;
  estos smokes se lanzan a mano con
  `python3 repos/kernel-tests/qemu/<script>.py esp`. No hay CI remoto.
  `mesa-smoke.py` y `wayland-smoke.py` pasan en el laboratorio (sin shim por
  defecto); sus variables propias están en `qemu/README.md` y en
  [`tecnica/03-smokes/06-wayland-mesa.md`](tecnica/03-smokes/06-wayland-mesa.md)
  y [`tecnica/03-smokes/05-red-seguridad-consola.md`](tecnica/03-smokes/05-red-seguridad-consola.md).

Tiempos orientativos en una máquina de desarrollo (no son un contrato):

| Paso | Orden de magnitud |
|---|---|
| Boot TCG | 10-25 s |
| Boot KVM | 3-10 s |
| Shell, ash, signal, poll, pty, ptyjob o bash | 10-40 s |
| preempt, fpu, high, filemap, fsmeta, fsat, xattrflock, mknod, net, tcp, 9p, persist, xpm, xpm-net, job, dyn o pthread | 10-35 s |
| virtio, ext4, partition u overlay | 15-60 s |
| Screenshot | 10-20 s |
| Matriz completa en TCG | varios minutos |

El límite duro es `TIMEOUT` por sesión: un paso que lo agota falla, aunque el
guest siga vivo. Sube `TIMEOUT` solo para diagnosticar; no lo uses para ocultar
un cuelgue.

## 5. Criterios de aceptación verdes

Un smoke aislado está verde cuando imprime su marcador final y sale con 0:

- `boot-smoke: OK`
- `interactive-smoke: OK`, `ash-smoke: OK`, `signal-smoke: OK`, `poll-smoke: OK`,
  `preempt-smoke: OK`, `fpu-smoke: OK`, `high-smoke: OK`, `filemap-smoke: OK`,
  `fsmeta-smoke: OK`, `fsat-smoke: OK`, `xattrflock-smoke: OK`,
  `mknod-smoke: OK`, `net-smoke: OK`, `tcp-smoke: OK`, `e1000e-smoke: OK`,
  `iommu-smoke: OK`, `9p-smoke: OK`,
  `persist-smoke: OK`, `xpm-smoke: OK`, `xpm-net-smoke: OK`, `job-smoke: OK`,
  `dyn-smoke: OK`, `bash-smoke: OK`, `pty-smoke: OK`, `ptyjob-smoke: OK`,
  `pthread-smoke: OK`
- `virtio-smoke: OK`, `ext4-smoke: OK`, `partition-smoke: OK`,
  `overlay-smoke: OK`
- `screenshot: OK`
- `matrix-smoke: OK` para la matriz completa.
- Smokes de laboratorio/manuales (fuera de la matriz): `mesa-smoke: OK`,
  `wayland-smoke: OK`, `sandbox-smoke: OK`, `secureboot-smoke: OK` y
  `tpm-smoke: OK` (ACPI TPM2 CRB, `kernel: tpm2 ready`, PCR 16 extendida,
  `/sys/class/tpm/tpm0` y `/dev/tpm0`); los de prerrequisitos externos pueden
  salir con `SKIP` y código 0 si faltan (strict con `*_STRICT=1`).

Los marcadores de cada prueba están en su script y en `qemu/README.md`. Un fallo
sale con código distinto de 0 y no debe considerarse verde aunque el log
contenga líneas parciales. La mayoría de smokes imprime las últimas 40 líneas
de consola; `fsmeta-smoke.py` solo imprime el check que falta, así que conserva
`SERIAL_LOG`.

Los pasos que se omiten por falta de fixture o herramienta imprimen
`skipped (...)` y salen con 0. Un skip no es un fallo, pero tampoco es cobertura
completa: si el paso era obligatorio para la fase, instala el fixture o la
herramienta y repite. `fsmeta` es la excepción: no se omite si falta el fixture
busybox y falla con `fsmeta-smoke: FAILED`. `9p` tampoco se omite si falta
busybox: `bb stat` es obligatorio y el smoke falla en ese paso. `xpm` se omite
en la matriz si falta `cache/xpm/xpm-local`, pero el smoke individual no hace
preflight y falla si la imagen no lleva `/usr/opt/xpm` o `/bin/busybox`.
`xpm-net` se omite en la matriz y en el script si falta `cache/xpm/xpm-local` o
el fixture busybox; si el fixture existe pero la imagen no lleva
`/bin/busybox`, falla, y si el puerto 45680 está ocupado, falla antes de
arrancar QEMU. `persist` se omite si falta busybox; si el fixture existe pero la imagen
no lo lleva, falla. Si falta
`python3`, la matriz omite los pasos con un aviso; la excepción es
`INTERACTIVE=1` explícito, que falla porque el usuario pidió ese paso. El gate
de merge local de `ci/README.md` exige, además de la matriz, `fmt`, clippy
host+UEFI, los tests de host, los tests de `kernel-packaging`, el build UEFI
offline y el screenshot; no hay CI remoto.

## 6. Mapa orientado a tareas

| Quiero... | Documento o sección | Archivo | Comando |
|---|---|---|---|
| Validar que la imagen arranca | Este documento §3 y `qemu/README.md`. | `qemu/boot-smoke.sh` | `bash repos/kernel-tests/qemu/boot-smoke.sh esp` |
| Validar shell, VFS y procesos | Este documento §3 y `userland/README.md`. | `qemu/interactive-smoke.py` | `python3 repos/kernel-tests/qemu/interactive-smoke.py esp` |
| Validar ash y job control | `qemu/README.md` y [`tecnica/03-smokes/01-arranque-y-shell.md`](tecnica/03-smokes/01-arranque-y-shell.md). | `qemu/ash-smoke.py` | `python3 repos/kernel-tests/qemu/ash-smoke.py esp` |
| Validar señales y Ctrl-C | `qemu/README.md` y `userland/README.md`. | `qemu/signal-smoke.py` | `python3 repos/kernel-tests/qemu/signal-smoke.py esp` |
| Validar memoria de usuario F2 | [`tecnica/03-smokes/01-arranque-y-shell.md`](tecnica/03-smokes/01-arranque-y-shell.md) y `userland/README.md`. | `qemu/high-smoke.py`, `qemu/filemap-smoke.py` | `python3 repos/kernel-tests/qemu/high-smoke.py esp` |
| Validar stop/continue y job control | [`tecnica/03-smokes/01-arranque-y-shell.md`](tecnica/03-smokes/01-arranque-y-shell.md) y `userland/README.md`. | `qemu/job-smoke.py`, `qemu/ptyjob-smoke.py` | `python3 repos/kernel-tests/qemu/job-smoke.py esp` |
| Validar loader dinámico y bash | [`tecnica/03-smokes/01-arranque-y-shell.md`](tecnica/03-smokes/01-arranque-y-shell.md) y `userland/README.md`. | `qemu/dyn-smoke.py`, `qemu/bash-smoke.py` | `python3 repos/kernel-tests/qemu/dyn-smoke.py esp` |
| Validar terminal virtual e hilos | `qemu/README.md` y `userland/README.md`. | `qemu/pty-smoke.py`, `qemu/ptyjob-smoke.py`, `qemu/pthread-smoke.py` | `python3 repos/kernel-tests/qemu/pty-smoke.py esp` |
| Validar almacenamiento F3 | [`tecnica/03-smokes/03-almacenamiento-y-red.md`](tecnica/03-smokes/03-almacenamiento-y-red.md). | `qemu/virtio-smoke.py`, `ext4-smoke.py`, `partition-smoke.py`, `overlay-smoke.py`, `9p-smoke.py` | `python3 repos/kernel-tests/qemu/ext4-smoke.py esp` |
| Validar metadatos locales F3.1-a | [`tecnica/03-smokes/03-almacenamiento-y-red.md`](tecnica/03-smokes/03-almacenamiento-y-red.md) §14 y `qemu/README.md`. | `qemu/fsmeta-smoke.py` | `python3 repos/kernel-tests/qemu/fsmeta-smoke.py esp` |
| Validar `*at` con `dirfd` real (F3.1-b) | [`tecnica/03-smokes/03-almacenamiento-y-red.md`](tecnica/03-smokes/03-almacenamiento-y-red.md) §15 y `qemu/README.md`. | `qemu/fsat-smoke.py` | `python3 repos/kernel-tests/qemu/fsat-smoke.py esp` |
| Validar xattrs y `flock` (F3.1-b) | [`tecnica/03-smokes/03-almacenamiento-y-red.md`](tecnica/03-smokes/03-almacenamiento-y-red.md) §16 y `qemu/README.md`. | `qemu/xattrflock-smoke.py` | `python3 repos/kernel-tests/qemu/xattrflock-smoke.py esp` |
| Validar `mknod`/FIFO (F3.1-c) | [`tecnica/03-smokes/03-almacenamiento-y-red.md`](tecnica/03-smokes/03-almacenamiento-y-red.md) §17 y `qemu/README.md`. | `qemu/mknod-smoke.py` | `python3 repos/kernel-tests/qemu/mknod-smoke.py esp` |
| Validar UDP (F3.2) | [`tecnica/03-smokes/03-almacenamiento-y-red.md`](tecnica/03-smokes/03-almacenamiento-y-red.md) §18 y `qemu/README.md`. | `qemu/net-smoke.py` | `python3 repos/kernel-tests/qemu/net-smoke.py esp` |
| Validar TCP cliente (F3.2) | [`tecnica/03-smokes/03-almacenamiento-y-red.md`](tecnica/03-smokes/03-almacenamiento-y-red.md) §18 y `qemu/README.md`. | `qemu/tcp-smoke.py` | `python3 repos/kernel-tests/qemu/tcp-smoke.py esp` |
| Validar el fallback e1000e sin virtio-net (F5) | [`tecnica/03-smokes/03-almacenamiento-y-red.md`](tecnica/03-smokes/03-almacenamiento-y-red.md) §18bis y `qemu/README.md`. | `qemu/e1000e-smoke.py` | `python3 repos/kernel-tests/qemu/e1000e-smoke.py esp` |
| Validar el inventario ACPI/DMAR (F5) | [`tecnica/03-smokes/01-arranque-y-shell.md`](tecnica/03-smokes/01-arranque-y-shell.md) §2quinquies y `qemu/README.md`. | `qemu/iommu-smoke.py` | `python3 repos/kernel-tests/qemu/iommu-smoke.py esp` |
| Validar 9p read-write (F3.3-c) | [`tecnica/03-smokes/03-almacenamiento-y-red.md`](tecnica/03-smokes/03-almacenamiento-y-red.md) §26 y `qemu/README.md`. | `qemu/9p-smoke.py` | `python3 repos/kernel-tests/qemu/9p-smoke.py esp` |
| Validar la instalación local de `xpm` (F3.4) | [`tecnica/03-smokes/03-almacenamiento-y-red.md`](tecnica/03-smokes/03-almacenamiento-y-red.md) §27 y `qemu/README.md`. | `qemu/xpm-smoke.py` | `python3 repos/kernel-tests/qemu/xpm-smoke.py esp` |
| Validar sincronización/búsqueda/instalación HTTP de `xpm` (F3.2-a/b) | [`tecnica/03-smokes/03-almacenamiento-y-red.md`](tecnica/03-smokes/03-almacenamiento-y-red.md) §28 y `qemu/README.md`. | `qemu/xpm-net-smoke.py` | `python3 repos/kernel-tests/qemu/xpm-net-smoke.py esp` |
| Validar el overlay persistente `/persist` (F3.4) | [`tecnica/03-smokes/03-almacenamiento-y-red.md`](tecnica/03-smokes/03-almacenamiento-y-red.md) §29 y `qemu/README.md`. | `qemu/persist-smoke.py` | `python3 repos/kernel-tests/qemu/persist-smoke.py esp` |
| Añadir un smoke | `estructura.md` §3 y `qemu/README.md`. | `qemu/matrix-smoke.sh` y `ci/README.md` | `SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh` |
| Depurar un fallo en QEMU/TCG | `qemu/README.md` (requisitos) y este documento §4. | Log en `target/kernel-tests/` | `SERIAL_LOG=serial.log ACCEL=tcg TIMEOUT=90 python3 repos/kernel-tests/qemu/<smoke>.py esp` |
| Preparar la closure dinámica | `userland/README.md`, sección Build. | `userland/build.sh` | `bash repos/kernel-tests/userland/build.sh` y `cargo xtask image` |
| Cambiar la matriz o CI | `ci/README.md` y `estructura.md` §3. | `qemu/matrix-smoke.sh`, `ci/github-actions.yml` | `SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh` |

Para depurar TCG, revisa primero `esp/EFI/BOOT/BOOTX64.EFI`, las rutas de OVMF y
el log de boot. Si el fallo solo aparece con KVM, compara con `KVM=0` y
`ACCEL=tcg`; si es una carrera, repite con `TIMEOUT` más alto antes de tocar
código. Los smokes de consola no necesitan `$DISPLAY`.

## 7. Tests de host y build

La suite de host vive en los crates del workspace, no en este repo. Desde la
raíz del workspace:

```bash
source scripts/env.sh

cargo fmt --all -- --check
cargo clippy --workspace --all-targets --offline -- -D warnings
cargo clippy -p kernel --target x86_64-unknown-uefi --features uefi \
  --bin kernel-uefi --offline -- -D warnings
cargo test --workspace --offline
bash repos/kernel-packaging/tests/run.sh

cargo xtask image
bash repos/kernel-tests/userland/build.sh
```

`cargo test --workspace --offline` ejecuta la suite de host de todos los crates.
En la validación local del 2026-12-20 pasaron
`scripts/ci-release-matrix.sh` (16 PASS / 0 FAIL / 7 SKIP), `cargo fmt --check`,
clippy host+UEFI, `cargo test --workspace --offline`, los tests de
`kernel-packaging` (`bash repos/kernel-packaging/tests/run.sh`, 252 checks) y
los de `mkxiso` (785 tests); la integración del helper AUR vive en el repo
externo `xpm-aur`.
`kernel-tests` no tiene tests de host propios; el recuento de tests cambia con
cada bloque y no es un contrato de este repo.
`cargo xtask image` construye el PE UEFI y el initramfs, y copia el resultado a
`esp/`. Si `userland/build/initramfs.cpio` no existe, lo genera antes de
empaquetar.

`userland/build.sh` compila los fixtures Rust con `rustc` y el target
`x86_64-unknown-none`, compila `pthread.c` con `gcc`/`cc -O2 -pthread` cuando
existen compilador y `cache/rootfs`, copia la closure dinámica mínima de esa
cache y verifica el `newc` resultante. Si existe `cache/xpm/xpm-local`, copia
el binario `xpm`, sus bibliotecas y el paquete `.xp` a `/usr/opt/xpm`, junto
con el script versionado `userland/xpm-local.sh`; sin esa cache el cpio sigue
siendo válido y la matriz omite el smoke `xpm`. Los fixtures opcionales no se
versionan: busybox se deja en `userland/build/busybox` y `pthread.elf` se
genera en el mismo directorio.

No ejecutes `cargo test -p kernel-tests`: el repo no es un crate. Sus pruebas
son los smokes de `qemu/` y la matriz.

## 8. Límites, deuda y próximos pasos

Límites actuales de la cobertura:

- **Smokes de laboratorio y sandbox**: `mesa-smoke.py`, `wayland-smoke.py`,
  `secureboot-smoke.py`, `tpm-smoke.py` y `sandbox-smoke.py` **no están
  cableados en `matrix-smoke.sh`** (no hay variables `MESA`, `WAYLAND`,
  `SECUREBOOT`, `TPM` ni `SANDBOX`) ni en CI remoto (no existe). Mesa llvmpipe
  y Wayland genérico pasan en el
  laboratorio sin shim (`WAYLAND_SMOKE_SHIM=0`, `F6_SYSTEMD_SHIM=0`) con la
  región alta de 4 GiB y `MAX_VMAS = 1024` (evidencia original con 1 GiB);
  `sandbox-smoke.py` pasa con
  namespaces, seccomp, file caps y VFS DAC; Secure Boot/TPM pasan y el kernel
  implementa TPM 2.0 CRB (`ACPI TPM2`, PCR 16, `/dev/tpm0`,
  `/sys/class/tpm/tpm0`). Quedan TPM 1.2/TIS/`/dev/tpmrm0`/log TCG2 y
  sellado/atestación.
- `SIGSTOP`/`SIGTSTP`/`SIGCONT` están cubiertos por `job-smoke.py` y
  `ptyjob-smoke.py`; `signal-smoke.py` sigue centrado en `SIGINT`, `SIGTERM`,
  `SIGUSR1` y Ctrl-C, no en la suspensión. `ptyjob` no envía Ctrl-C.
- ext4 cubre RO y RW acotado (`ext4-rw-smoke.py`); no hay journal replay,
  htree ni persistencia de metadatos mutados en memoria, y el page cache de
  disco es acotado.
- El overlay cubre copy-up, whiteout, symlink, copy-up de metadatos (chmod,
  chown y utimensat), hard link, rename de ficheros y set/remove de xattrs
  sobre el archivo copiado; no cubre ACL, copy-up de xattrs del lower, rename
  de directorios, directorios opacos ni redirect; el workdir se valida pero no
  se usa.
- F3.1-a cubre metadatos locales sobre tmpfs (symlink, hard link, rename,
  chmod, chown, utimensat y mkdir/rmdir), F3.1-b añade `*at` con `dirfd` real,
  xattrs y `flock`, y F3.1-c añade `mknod`/`mknodat` y FIFOs (con `O_RDWR` vía
  `PipeDual`). Queda deuda en nodos de carácter/bloque/socket, rename de
  directorios sobre overlay, un `dirfd` con la ruta ya borrada o renombrada y
  `fcntl` locks. `fsmeta-smoke.py` exige busybox con los applets de metadatos y
  no se omite si falta el fixture.
- No hay XSAVE/AVX: el fixture FPU usa solo XMM/SSE2 y una instrucción AVX
  provoca `#UD`.
- `epoll` soporta `EPOLLET` (por registro) y `EPOLLONESHOT` (rearme por
  `EPOLL_CTL_MOD`); faltan `epoll_create`, `EPOLLEXCLUSIVE` y anidamiento;
  `ppoll` ignora la máscara de señales.
- El job control de PTY de F2.1 está cubierto (`job` y `ptyjob`); `/dev/tty`
  por PTY y `pselect` completo siguen pendientes; `openat2` con `RESOLVE_*`,
  `rseq` (validación de registro/desregistro) y `timer_create`/`sigaltstack`
  están implementados.
- La red es local y hermética en los smokes: red user-mode de QEMU,
  `10.0.2.15/24` con puerta de enlace `10.0.2.2`, `AF_INET`/`AF_UNIX`/
  `AF_NETLINK`, `SCM_CREDENTIALS`/`SCM_RIGHTS`, `O_NONBLOCK`/`SOCK_NONBLOCK`/
  `MSG_DONTWAIT`, `sendmsg`/`sendmmsg`/`recvmsg`, `listen`/`accept`/`accept4`
  con `Pending::NetAccept`, ICMP `SOCK_DGRAM`/`SOCK_RAW` con
  `ping_group_range`, DHCP con renovación/rebinding T1/T2 y TCP fiable
  (retransmisión SYN/datos/FIN, backoff RTO, timers en `poll`, reensamblado
  OOO, ventana del peer con scaling, congestión mínima, keepalive y TIME_WAIT
  60 s; sin SACK, SYN cookies ni PMTU). Deuda: IPv6, offloads/VLAN/jumbo/
  varias colas, NICs más allá de virtio/e1000e/r8169 y cobertura incompleta de
  errores ICMP. Los smokes requieren los puertos 45678/45679/45680/45681
  libres y no salen a Internet ni usan DNS externo; el DNS externo no es
  verificable en el host.
- **Instalación y disco instalado**: la instalación offline/online y el arranque
  del disco instalado están validados en QEMU/OVMF (ver §2), con `eth0`
  gestionada por NetworkManager y HTTP/TCP a `10.0.2.2`; LUKS y btrfs quedan
  fuera del MVP (ext4-only). La identidad visible es X + kernel Kavrion
  (`os-release` `NAME/PRETTY_NAME="X"`, `ID=x`, `ID_LIKE=arch`; hostname `x`;
  `/etc/issue` `X (Kavrion)`; `/proc/version` `Kavrion version 0.1.0-kavrion
  (Kavrion) #1 Kavrion 0.1.0`; `uname -s` `Linux` por ABI); systemd mantiene el
  aviso/taint `old-kernel` porque el número `0.1.0` es menor que 5.14, benigno.
  `polkit.service` falla en el perfil `core` mínimo.
- En el arranque del disco instalado el único aviso `kernel: enosys` observado
  fue `467` (`open_tree_attr`), benigno; no hubo crash de GLib.
- 9p es read-write (`9p-smoke.py`): cubre create/mkdir/symlink/hard link/FIFO/
  rename/chmod/truncate y verifica el share en el host. Siguen fuera los xattrs,
  `mknod` de char/block/socket, `fsync` desde el VFS y virtio-fs. Los nodos de
  bloque se cubren con `/dev/vda1` y el montaje por fuente en
  `partition-smoke.py` (con busybox); no hay nodos de carácter/socket ni `dev_t`
  reales.
- La instalación local de `xpm` (`xpm-smoke.py`) está verde con el binario
  dinámico de `cache/xpm/xpm-local`: ejercita el cargador high-PIE grande,
  `fsync`/`fdatasync`, `futimens` vía `utimensat` con `UTIME_NULL`, los flags de
  `getrandom` y la colocación concurrente de `mmap`. F3.2-a/b
  (`xpm-net-smoke.py`) cubre la sincronización, búsqueda e instalación HTTP de
  la base de datos y del paquete `xaudit-hello` desde un repositorio local por
  HTTP plano (`sig_level`/`database_sig_level="never"`), con verificación de
  binario, symlink, payload y base de datos local. `xpm-aur` tier 0, GPG y TLS
  con fixtures locales tienen smokes propios; el flujo AUR real se validó en el
  E2E del instalador online (sin smoke QEMU AUR dedicado) y la integración del
  helper se prueba en `xpm-aur`. El mirror HTTPS externo no se ejerce en smokes
  herméticos. Los fixtures son externos y la matriz omite los pasos si faltan.
- El overlay persistente `/persist` (`persist-smoke.py`) se apoya en un share 9p
  y dos arranques; no sustituye a ext4 RW ni a virtio-fs y requiere busybox
  (`bb sh`).
- Los fixtures opcionales (busybox, `pthread.elf`) reducen la cobertura cuando
  faltan y la matriz los omite con un aviso, salvo `fsmeta` y `9p`, que fallan
  si falta busybox. La closure dinámica de `cache/rootfs` no es opcional para
  `dyn`, `bash` y `pty`: sin ella esos pasos fallan en el preflight del cpio.

Pendientes obligatorios (cerrados): identidad X + kernel Kavrion
(2026-12-17, con hostname `x` y `/etc/issue` `X (Kavrion)` en la ISO online),
arranque reducido de ~41 s a ~28 s con la caché de directorios ext4 e
instalación completa de `xinstall` con validación post-instalación y
autoinstalación `cidata`.

Deuda y próximos pasos de pruebas, en orden:

1. F2 restante: `/dev/tty` por PTY y detalles de `pselect`; la page
   cache compartida y el job control de PTY de F2.1 ya están cubiertos.
2. F3.2-a/b, F3.3-a/b/c y F3.4 cerrados: sincronización/búsqueda/instalación
   HTTP de `xpm` (`xpm-net-smoke.py`), nodos de bloque
   (`partition-smoke.py`), 9p RO y 9p RW (`9p-smoke.py`), instalación local de
   `xpm` (`xpm-smoke.py`) y overlay persistente `/persist`
   (`persist-smoke.py`). Siguiente: F5 (hardware real/SMP); builds en chroot y
   virtio-fs quedan para más adelante; el AUR real ya se validó en el E2E del
   instalador online y no tiene smoke QEMU dedicado. En metadatos queda nodos
   de carácter/bloque/socket, rename de directorios sobre overlay, `dirfd` con
   ruta obsoleta y `fcntl` locks; en red, IPv6, offloads/VLAN/jumbo/varias
   colas, NICs más allá de virtio/e1000e/r8169 y cobertura incompleta de
   errores ICMP.
3. Aparcado de F1: SMP, higher-half y crecimiento del heap por frames.
4. Añadir LTP subset, `strace` diff, syzkaller y la matriz ampliada (SMP, RAM,
   NVMe, UKI) en ejecución local programada, según `ci/README.md`; no hay CI
   remoto.

## 9. Documentos relacionados y mantenimiento

| Documento | Uso |
|---|---|
| [`../README.md`](../README.md) | Índice breve del repositorio y enlaces a las páginas de dominio. |
| [`tecnica.md`](tecnica.md) | Índice técnico y orden de lectura. |
| [`tecnica/`](tecnica/) | Detalle por dominio: pirámide, QEMU, smokes, matriz, ABI/gráficos/estrés, validación local/release y próximos pasos. |
| [`estructura.md`](estructura.md) | Árbol, extensiones y límites del repo. |
| [`../qemu/README.md`](../qemu/README.md) | Requisitos y detalle de cada smoke. |
| [`../userland/README.md`](../userland/README.md) | Fixtures, ELF, ABI y `build.sh`. |
| [`../ci/README.md`](../ci/README.md) | Matriz, logs, criterios y validación local. |
| [`../ci/github-actions.yml`](../ci/github-actions.yml) | Boceto histórico de workflow, no usado. |

Mantenimiento del índice:

- Al añadir o quitar un smoke, actualiza la tabla de §3, la variable en
  `matrix-smoke.sh`, `qemu/README.md`, la página de dominio de `docs/`
  (`smokes-arranque-y-shell.md`, `smokes-graficos.md` o
  `smokes-almacenamiento-y-red.md`), el índice `tecnica.md`, la subpágina
  correspondiente de `tecnica/03-smokes/` y su índice, `userland/README.md`
  (si trae fixture) y `ci/README.md`. Si la página es nueva, actualiza también
  `docs/README.md` y la tabla de páginas de dominio de §1.
- Al cambiar un fixture o la closure dinámica, actualiza `userland/README.md` y
  la columna «Requiere además». El bundle `cache/xpm/xpm-local`,
  `userland/xpm-local.sh` y `userland/xpm-net.sh` se documentan en
  `userland/README.md` y en `§3` de este documento; el layout de `/persist` y su
  verificación en el host, en `tecnica/03-smokes/03-almacenamiento-y-red.md`.
- Al cerrar un bloque, corrige el estado en §2 y en los documentos de diseño;
  no dejes una nota de fase antigua como si fuera el estado actual.
- Mantén los enlaces relativos y comprueba que existen; no enlaces a rutas
  locales ni a artefactos generados.
- No versiones logs, screenshots, `userland/build/` ni `__pycache__/`.
