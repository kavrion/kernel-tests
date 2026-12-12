# 03 — catálogo de fixtures y smokes

[← Índice](../tecnica.md) · [Anterior: QEMU y sesiones](02-qemu-y-sesiones.md) · [Siguiente: matriz y variables →](04-matriz-y-variables.md)

Todos los smokes Python comparten el driver `QemuSession`/`AnsiFilter` de
`interactive-smoke.py`, importado con `importlib`, y usan solo la biblioteca
estándar. Los smokes de consola aceptan las variables comunes documentadas en
[04-matriz-y-variables.md](04-matriz-y-variables.md); los que tienen fixture
propio lo indican en su sección. La fuente de verdad de cada prueba es su
script; este catálogo resume el contrato y los marcadores.

## 1. Tabla resumen

| Smoke | Script | Variable de matriz | Qué valida | Requisitos |
|---|---|---|---|---|
| boot | `boot-smoke.sh` | `KVM`, `INITRD_MODE` (ad hoc) | Arranque UEFI, framebuffer, memoria, paging, ACPI/APIC, timer, ring 3 y prompt `kernel> `. Con `CPUS=4` valida además `kernel: ap parked=3`. Con `INITRD_MODE=embedded|file` exige el log del initramfs embebido o del fichero. | ESP o imagen (o solo KBI), OVMF, `bash`, `timeout`, `grep`. |
| KBI | `kbi-smoke.sh` (usa `build-kbi.sh` + `boot-smoke.sh`) | `KBI` en matriz | Añade `.kavrion` al PE y arranca una ESP sin `initramfs.cpio`; exige `initrd: embedded size=`, `kernel: initrd len=`, `kernel: boot ok` y `kernel> `. | `objcopy`, `objdump`, ESP/KBI, OVMF. |
| KMA-M0 | `kma-smoke.py` | `KMA` (0 por defecto) | Carga/relocaliza/ejecuta el fixture embebido: exige `kernel: kma init=0x4b4d41`, `kernel: kma exit=ok` y `kernel: boot ok`; falla con `kernel: kma error`. Con `SMP=1` usa `-smp 4`. | ESP, OVMF, `python3`; fixture dentro del kernel. |
| smp-park | `smp-park-smoke.py` | `SMP` | Gate F5/ADR-0021: `-smp 4`, `kernel: acpi madt cpus=4`, `kernel: ap parked=3`, ausencia de `ap error`/`ap timeout` y userland vivo (`ls`, `cat /hello.txt`, `exit`). | ESP, OVMF y `python3`; `CPUS` permite otro número de vCPUs. |
| fbcon | `fbcon-smoke.py` | `FBCON` | Vista previa de la consola de framebuffer F4.0: `kernel: fbcon ok`, `clear` y `echo FBCON_PROBE_12345`. | Nada; requiere ESP. |
| drm | `drm-smoke.py` | `DRM` | Registro de `/dev/dri/card0`, fixture `drm`: VERSION, dumb 256x128, `mmap` compartido con patrón, ADDFB2/SETCRTC/PAGE_FLIP y teardown; marcadores `drm: version ok`/`dumb ok`/`map ok`/`flip ok`/`ok`. | Nada; sin un dispositivo moderno se usa el backend de memoria. |
| gpu | `gpu-smoke.py` | `GPU` | Arranque con `virtio-gpu-pci,disable-legacy=on`, sondeo moderno, `kernel: virtio-gpu ok width=... height=...`, `kernel: drm backend=virtio-gpu`, `kernel: drm ok` y el mismo fixture `drm` (CREATE_DUMB/mmap/ADDFB2/SETCRTC/PAGE_FLIP/RMFB/DESTROY_DUMB) sobre el backend virtio-gpu. | ESP, OVMF, QEMU con `virtio-gpu-pci` y `python3`; si el binario no anuncia el dispositivo, el smoke se omite. |
| input | `input-smoke.py` | `INPUT` | Arranque con `virtio-keyboard-pci,disable-legacy=on` y monitor HMP, `kernel: virtio-input name=...`, fixture `input`: VERSION/GID/NAME, bitmaps `EV_SYN`/`EV_KEY`, `poll(POLLIN)` y `KEY_A` inyectado con `sendkey a`; marcadores `input: name=...`, `input: bits ok`, `input: key ok`, `input: ok` e `input: status=0`. | ESP, OVMF, QEMU con `virtio-keyboard-pci` y `python3`; sin el dispositivo el smoke se omite. |
| compositor | `compositor-smoke.py` | `COMPOSITOR` | Presentación F4.3: arranque con `virtio-gpu-pci,disable-legacy=on`, `kernel: drm backend=virtio-gpu`, fixture `compositor` que enlaza `kernel-gfx`, compone terminal/editor/monitor 640x400, copia al dumb buffer con `pitch / 4`, presenta con `ADDFB2`/`SETCRTC`/`PAGE_FLIP` y relee píxeles; marcadores `compositor: drm ok`, `render ok`, `flip ok`, `ok` y `status=0`. | ESP con `bin/compositor`, OVMF, QEMU con `virtio-gpu-pci` y `python3`; sin dispositivo o fixture se omite. |
| virtio | `virtio-smoke.py` | `VIRTIO` | virtio-blk legacy de lectura y virtio-rng. | Nada; crea su disco. |
| ext4 | `ext4-smoke.py` | `EXT4` | ext4 read-only sobre virtio-blk. | `mkfs.ext4`; si falta, se omite. |
| ext4 rw | `ext4-rw-smoke.py` | `EXT4RW` | ext4 read-write sobre virtio-blk: create, write, mkdir, rename, append, `O_TRUNC`, hard link, symlink/readlink, unlink y rmdir; verificación de la imagen con `debugfs` y `e2fsck -fn`. | `mkfs.ext4`; `debugfs`/`e2fsck` son opcionales. El fixture `bin/ext4rw` se empaqueta siempre. |
| overlay | `overlay-smoke.py` | `OVERLAY` | Demo `/overlay`: lower, copy-up, whiteout, copy-up de metadatos (symlink, chmod, chown y utimensat), hard link, rename de ficheros y set/remove de xattrs. | Fixture busybox (`bb sh` y `setfattr`). |
| interactive | `interactive-smoke.py` | `INTERACTIVE` | Shell, VFS, `fork`/`wait4` y `execve`. | Nada; `BUSYBOX=1` es opcional. |
| ash | `ash-smoke.py` | `ASH` | ash interactiva, job control, pipes, redirecciones y procfs. | Fixture busybox. |
| signal | `signal-smoke.py` | `SIGNAL` | Señales básicas y Ctrl-C sobre el grupo de primer plano. | Busybox en la imagen (`bb sh`). |
| poll | `poll-smoke.py` | `POLL` | `poll`/`ppoll` bloqueantes y `epoll` básico. | Nada. |
| preempt | `preempt-smoke.py` | `PREEMPT` | Preempción por timer de un bucle de ring 3 sin syscalls. | Nada. |
| fpu | `fpu-smoke.py` | `FPU` | Estado FPU/SSE2 por tarea. | Nada. |
| high | `high-smoke.py` | `HIGH` | Región alta (base de 64 GiB, 256 MiB), W^X, `EFAULT` y `SIGSEGV`. | Nada. |
| filemap | `filemap-smoke.py` | `FILEMAP` | `mmap` file-backed en tmpfs y `CpioFs`; pins compartidos. | Nada obligatorio; acepta `filemap: cpio skip`. |
| fsmeta | `fsmeta-smoke.py` | `FSMETA` | Metadatos F3.1-a: symlink, hard link, rename, chmod, chown y utimensat con `stat`/`readlink`; mkdir en preparación y rmdir sin check explícito. | Fixture busybox con applets de metadatos; sin él falla. |
| fsat | `fsat-smoke.py` | `FSAT` | `*at` con `dirfd` real: `openat`, `newfstatat`, `mkdirat`, `symlinkat`, `readlinkat`, `linkat`, `renameat`, `fchmodat`, `fchownat`, `utimensat` y `unlinkat`; `EBADF`/`ENOTDIR` y ruta absoluta con fd inválido. | Nada; `bin/fsat` se empaqueta siempre. |
| xattrflock | `xattrflock-smoke.py` | `XATTRFLOCK` | xattrs por fd y por ruta, `XATTR_CREATE`/`REPLACE`, `ENODATA`; `flock` `SH`/`EX`/`NB`/`UN`, `dup` comparte OFD y bloqueo real con `fork`+`pipe`. | Nada; `bin/xattrflock` se empaqueta siempre. |
| mknod | `mknod-smoke.py` | `MKNOD` | `mknodat` de FIFO y regular, `mknod` absoluto, tipos con `newfstatat`, I/O no bloqueante sobre FIFO, EOF y limpieza. | Nada; `bin/mknod` se empaqueta siempre. |
| net | `net-smoke.py` | `NET` | UDP sobre virtio-net legacy: socket, bind efímero, `getsockname`, `sendto` a `10.0.2.2:45678` y `recvfrom` bloqueante con `ping`/`pong`. | Servidor UDP en `0.0.0.0:45678` y puerto libre. |
| tcp | `tcp-smoke.py` | `TCP` | TCP cliente sobre virtio-net legacy: `connect` a `10.0.2.2:45679` con reintento `EAGAIN`, `write`/`read` ping/pong y cierre. | Servidor TCP en `0.0.0.0:45679` y puerto libre. |
| 9p | `9p-smoke.py` | `NINEP` | 9p read-write sobre virtio-9p legacy: lectura de `/host`, subdirectorio y `bb stat`; fase RW con create/mkdir/symlink/hard link/FIFO/rename/chmod/truncate y verificación del share en el host. | QEMU con `virtio-9p-pci`; busybox (`bb` y `bb sh`); sin él falla. |
| xpm | `xpm-smoke.py` | `XPM` | Instalación local de `xpm`: versión, instalación del `.xp`, symlink y payload; exige `XPM-SMOKE-DONE`. | Fixture externo `cache/xpm/xpm-local` (`bin/xpm`, `lib/`, `share/*.xp`) copiado a `/usr/opt/xpm`; busybox (`bb sh`); la matriz omite el paso si falta el fixture, el smoke individual falla sin el bundle. |
| xpm-net | `xpm-net-smoke.py` | `XPMNET` | Sincronización y búsqueda HTTP de la base de datos de `xpm` (F3.2-a): servidor en `0.0.0.0:45680`, QEMU user-net y virtio-net legacy, `xpm -Sy`/`-Ss xaudit-hello`, `XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, `xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`; inyecta el script guest en una ESP temporal. No descarga ni instala paquetes. | Fixture externo `cache/xpm/xpm-local`, busybox (`bb sh`) y puerto 45680 libre; la matriz lo omite si falta `python3`, la cache o el fixture busybox. |
| persist | `persist-smoke.py` | `PERSIST` | Overlay persistente `/persist` sobre 9p: escritura en el primer arranque, verificación de `root/upper/file.txt` en el host y lectura en el segundo arranque. | Busybox (`bb sh`); la matriz omite el paso si falta el fixture o `python3`. |
| job | `job-smoke.py` | `JOB` | `SIGSTOP`/`SIGCONT`, `WUNTRACED`/`WCONTINUED` y `SIGKILL` por grupo. | Nada. |
| ptyjob | `ptyjob-smoke.py` | `PTYJOB` | Job control de `bash -i` sobre PTY. | `bin/ptyjob` y closure de bash. |
| dyn | `dyn-smoke.py` | `DYN` | `ET_DYN`, `PT_INTERP`, auxv y `ld.so`. | Closure dinámica de `cache/rootfs`. |
| bash | `bash-smoke.py` | `BASH` (especial) | bash y coreutils dinámicos con pipe. | Closure de bash/coreutils. |
| pty | `pty-smoke.py` | `PTY` | `/dev/ptmx`, `/dev/pts/N`, ioctls y `bash -i`. | `bin/pty` y closure de bash. |
| pthread | `pthread-smoke.py` | `PTHREAD` | Hilos, mutex, condición y futex compartido. | `gcc`/`cc` y `cache/rootfs`; si falta el fixture, se omite. |
| partition | `partition-smoke.py` | `PARTITION` | MBR/GPT, primera partición ext4 en `/mnt` y, con busybox, `/dev/vda1` como block special file y montaje por fuente en `/mnt2`. | `sfdisk`, `sgdisk` y `mkfs.ext4`; si falta alguno, se omite. Busybox es opcional. |
| screenshot | `cargo xtask screenshot` | `SCREENSHOT` | Cuatro bandas RGB/W con tolerancia 8. | `cargo`, QEMU/OVMF y `esp/`. |

## 2. Boot (`boot-smoke.sh`)

**Qué valida.** Arranque UEFI/OVMF de la ESP: framebuffer, memoria, paging,
ACPI/APIC, timer, entrada a ring 3, procesos y prompt `kernel> `. Exige
`kernel: boot ok` en serie antes del timeout.

**Requisitos.** `qemu-system-x86_64` con `q35`, OVMF, una ESP con
`EFI/BOOT/BOOTX64.EFI` e `initramfs.cpio` (o una imagen de disco, o solo el
KBI), `bash`, `timeout` y `grep`. Usa `ACCEL=tcg` por defecto y acepta
`ACCEL=kvm`; añade `OVMF_VARS_TMP`, `SERIAL_LOG` (por defecto
`/tmp/kernel-boot-smoke.log`) e `INITRD_MODE` (`embedded` o `file`).

**Salida.** `boot-smoke: OK`.

## 2bis. KBI, initramfs embebido (`build-kbi.sh` + `boot-smoke.sh`)

**Qué valida.** El camino F0 del Kavrion Boot Image: `build-kbi.sh` añade la
sección `.kavrion` al PE con `objcopy` (nombre PE de ocho bytes para
`.kavrion.initrd`, flags `alloc,load,readonly,data` y VMA al final de
`SizeOfImage`), y el stub UEFI copia esa sección a su heap antes de
`ExitBootServices`. La ESP contiene solo `EFI/BOOT/BOOTX64.EFI` (el KBI), sin
`initramfs.cpio`.

Con `INITRD_MODE=embedded`, `boot-smoke.sh` exige además:

- `initrd: embedded size=<n>` en el stub;
- `kernel: initrd len=<n>` en el kernel;
- `kernel: boot ok`, los patrones de arranque y `kernel> ` de siempre.

El caso de compatibilidad se cubre con la ESP normal y `INITRD_MODE=file`, que
exige `initrd: embedded none`, `initrd: file size=<n>` y
`kernel: initrd len=<n>`.

**Comando.**

```bash
./build-kbi.sh ../esp/EFI/BOOT/BOOTX64.EFI \
  ../userland/build/initramfs.cpio /tmp/kbi.efi
mkdir -p /tmp/kbi-esp/EFI/BOOT
cp /tmp/kbi.efi /tmp/kbi-esp/EFI/BOOT/BOOTX64.EFI
INITRD_MODE=embedded ./boot-smoke.sh /tmp/kbi-esp
INITRD_MODE=file ./boot-smoke.sh ../esp
```

**Requisitos.** `objcopy` y `objdump` de binutils además de los del boot
smoke. Si el input ya tiene `.kavrion`, el constructor falla para no anidar
secciones.

**Limitaciones.** El KBI no cambia el formato del initramfs (sigue siendo
`newc`), no firma la sección y no sustituye al stub ni al `BootInfo`. Si
`objcopy` no puede mapear la sección por falta de VMA, el stub cae al fichero
externo; el smoke `INITRD_MODE=embedded` detecta ese fallback y falla.

## 2quater. KMA-M0 (`kma-smoke.py`)

**Qué valida.** El cargador KMA-M0 que el kernel ejecuta tras paging y AP
parking: parseo del fixture `repos/kernel-libs/kma/fixtures/demo.kmod`, plan de cinco
páginas, tres relocaciones `R_X86_64_64` locales, W^X, `kma_module`,
`init`/`exit` y liberación. Exige en serie:

- `kernel: boot ok`;
- `kernel: kma init=0x4b4d41`;
- `kernel: kma exit=ok`;
- ausencia de `kernel: kma error`.

No espera al prompt: el loader corre antes de la primera sonda de driver. El
fixture va embebido en el PE; no hay que copiarlo a la ESP.

**Requisitos.** `qemu-system-x86_64`, OVMF, una ESP con
`EFI/BOOT/BOOTX64.EFI` y `python3`. Variables: `OVMF_CODE`, `OVMF_VARS`,
`QEMU`, `ACCEL` (tcg), `CPUS` (1; la matriz usa 4 con `SMP=1`), `TIMEOUT` (30)
y `SERIAL_LOG`.

**Comando.**

```bash
python3 repos/kernel-tests/qemu/kma-smoke.py esp
CPUS=4 TIMEOUT=40 python3 repos/kernel-tests/qemu/kma-smoke.py esp
KMA=1 SMP=1 TIMEOUT=90 bash repos/kernel-tests/qemu/matrix-smoke.sh
```

**Limitaciones.** M0 no verifica firma Ed25519, no resuelve imports y no hace
descarga en caliente real; el fixture se ejecuta una vez y se libera. El
cargador no recupera faults dentro del módulo.

## 2ter. Parking de APs (`smp-park-smoke.py`)

**Qué valida.** El gate de F5/ADR-0021: el kernel arranca con `-smp 4`,
parsea la MADT (`kernel: acpi madt cpus=4`), aparca las tres APs
(`kernel: ap parked=3`) y sigue en userland. El smoke espera el prompt, ejecuta
`ls` (exige `hello.txt`), `cat /hello.txt` (exige `hello from tmpfs`) y `exit`
(exige `kernel: userland exit status=0`). Falla si aparece `kernel: ap error` o
`kernel: ap timeout`.

**Requisitos.** `qemu-system-x86_64`, OVMF, una ESP válida y `python3`. Usa
`CPUS=4` y `ACCEL=tcg` por defecto; `ACCEL=kvm` y otros valores de `CPUS`
(1..16) son válidos.

**Salida.** `smp-park-smoke: OK`.

## 3bis. DRM y dumb buffers (`drm-smoke.py`)

**Qué valida.** El camino completo de F4.1 sobre el backend DRM de memoria:
el arranque registra `kernel: drm ok` y `/dev/dri/card0` aparece en devtmpfs
sólo después de esa llamada. El smoke espera el prompt, ejecuta
`ls /dev/dri` (debe listar `card0`) y el builtin `drm`, que abre el nodo,
consulta VERSION/GET_CAP/GETRESOURCES/GETCONNECTOR, crea un dumb buffer
256x128 `XRGB8888` (`pitch=1024`, `size=131072`), resuelve `MAP_DUMB`, mapea
las páginas con `MAP_SHARED | PROT_READ | PROT_WRITE`, escribe un patrón y lo
relee, añade `ADDFB2`, habilita el CRTC con `SETCRTC` 256x128, hace un
`PAGE_FLIP` síncrono, deshabilita el CRTC, hace `RMFB`, `munmap` y
`DESTROY_DUMB`. Marcadores obligatorios, en orden:

- `drm: version ok`
- `drm: dumb ok`
- `drm: map ok`
- `drm: flip ok`
- `drm: ok`

Un fallo del fixture imprime `drm: fail step=<n>` y sale con 1; el smoke
muestra las últimas líneas de serie. El orden de teardown importa:
`DESTROY_DUMB` devuelve `EBUSY` si el framebuffer sigue en scanout o si queda
algún mapping, así que el fixture deshabilita el CRTC y hace `RMFB`/`munmap`
antes.

**Requisitos.** ESP con `EFI/BOOT/BOOTX64.EFI` e `initramfs.cpio`,
`qemu-system-x86_64`, OVMF y `python3`. No necesita busybox ni red. Con
`DRM=0` el script imprime `drm-smoke: skipped (DRM=0)` y sale con 0; la matriz
lo omite con la misma variable. Acepta `ACCEL`, `TIMEOUT`, `SERIAL_LOG`,
`OVMF_CODE`, `OVMF_VARS` y `QEMU`.

**Limitaciones.** Sin `virtio-gpu-pci` este smoke cubre el backend de memoria;
con el dispositivo, `gpu-smoke.py` cubre el backend virtio-gpu. Ambos ejercen
solo el subconjunto uAPI dumb-scanout: no hay PRIME/dma-buf, leases, atomic
modesetting, eventos de page flip ni cursor. `SETCRTC` acepta cualquier modo
cuya geometría coincida con el framebuffer (backend headless), a diferencia
del mock fijo 1024x768 de `kernel-gfx`. El smoke no comprueba píxeles en el
framebuffer de QEMU: valida que el patrón viaja por el mmap y que el escaneo
se configura.

## 3ter. Virtio-gpu moderno (`gpu-smoke.py`)

**Qué valida.** El camino F4.1b completo: QEMU arranca con
`-device virtio-gpu-pci,disable-legacy=on` (PCI `1af4:1050`) y el kernel
sondea el transporte moderno, mapea sus BAR (incluido el BAR de 64 bits) en la
ventana MMIO reservada, negocia `VIRTIO_F_VERSION_1`, publica una cola de
control split con DMA contiguo y crea un recurso 2D por cada dumb buffer. El
smoke espera, en orden:

- `kernel: virtio-gpu ok width=<w> height=<h>`;
- `kernel: drm backend=virtio-gpu`;
- `kernel: drm ok`;
- el prompt y `card0` en `/dev/dri`;
- los marcadores del fixture `drm` (`version ok`, `dumb ok`, `map ok`,
  `flip ok`, `ok`).

El backend virtio-gpu conserva la semántica del backend de memoria para
handles, framebuffers, `MAP_DUMB` y contabilidad de mappings; añade
`RESOURCE_CREATE_2D`/`ATTACH_BACKING` en `CREATE_DUMB`, `SET_SCANOUT` en
`SETCRTC`, `RESOURCE_FLUSH` en `PAGE_FLIP` y `RESOURCE_UNREF` en `RMFB`/
`DESTROY_DUMB`. Los frames del dumb buffer son los mismos que ve el usuario por
`mmap`.

**Requisitos.** ESP, OVMF, `qemu-system-x86_64` con `virtio-gpu-pci` y
`python3`. Acepta `ACCEL`, `TIMEOUT` (90 s por defecto), `SERIAL_LOG`,
`OVMF_CODE`, `OVMF_VARS` y `QEMU`. Con `GPU=0` imprime
`gpu-smoke: skipped (GPU=0)`; si `QEMU -device help` no anuncia
`virtio-gpu-pci`, imprime `gpu-smoke: skipped (QEMU has no virtio-gpu-pci)` y
sale con 0. La matriz lo omite con la misma variable y también si `python3`
falta o la imagen no es una ESP.

**Limitaciones.** Un solo scanout, polling síncrono sin IRQ/MSI-X ni IOMMU,
anillos split únicamente, sin 3D/virgl/EDID/blobs ni cursor. El pitch DMA se
crea con el ancho alineado del recurso (`pitch / 4`), de modo que anchos no
múltiplos de 16 pueden mostrar hasta 15 píxeles de relleno a la derecha. El DMA
de la cola y los frames de los dumb buffers no se liberan al terminar el
proceso: `DmaBuffer` no tiene aún ruta de liberación y `DUMB` los devuelve al
frame allocator sólo al hacer `DESTROY_DUMB`.

## 3quater. Compositor de usuario (`compositor-smoke.py`)

**Qué valida.** El camino F4.3 completo de presentación. QEMU arranca con
`-device virtio-gpu-pci,disable-legacy=on`; el smoke espera
`kernel: virtio-gpu ok width=... height=...`, `kernel: drm backend=virtio-gpu`,
`kernel: drm ok` y el prompt. Después ejecuta el builtin `compositor`, que
enlaza el rlib real de `kernel-gfx` para `x86_64-unknown-none` y:

1. crea un dumb buffer de 640x400 `XRGB8888` (`pitch = 2560`), lo mapea
   `MAP_SHARED` con `PROT_READ|PROT_WRITE`, hace `ADDFB2` y `SETCRTC`;
2. compone una escena determinista con `Compositor`: ventana `terminal` con
   `kavrion compositor` / `hello from userland`, ventana `editor` con código
   y ventana `monitor` con contadores;
3. copia la superficie al mapping con `copy_screen_to(..., pitch / 4)` y
   comprueba píxel a píxel que la copia coincide; además exige píxeles de
   borde, título y texto de terminal distintos del fondo;
4. hace `PAGE_FLIP` (el backend virtio-gpu ejecuta `RESOURCE_FLUSH`) y
   desmonta en orden `SETCRTC` disable, `RMFB`, `munmap` y `DESTROY_DUMB`.

Marcadores obligatorios, en orden:

- `compositor: drm ok`
- `compositor: render ok`
- `compositor: flip ok`
- `compositor: ok`
- `compositor: status=0`

Un fallo imprime `compositor: fail step=<n>` y sale con 1.

**Requisitos.** ESP con `EFI/BOOT/BOOTX64.EFI` e `initramfs.cpio` que incluya
`bin/compositor` (lo genera `userland/build.sh` si cargo puede compilar el rlib
de `kernel-gfx`), `qemu-system-x86_64` con `virtio-gpu-pci`, OVMF y `python3`.
Acepta `ACCEL`, `TIMEOUT` (90 s por defecto), `SERIAL_LOG`, `OVMF_CODE`,
`OVMF_VARS` y `QEMU`. Con `COMPOSITOR=0` imprime
`compositor-smoke: skipped (COMPOSITOR=0)`; sin `virtio-gpu-pci` o sin
`bin/compositor` en el cpio también sale con 0 y un motivo claro.

**Limitaciones.** No hay daño incremental real ni composición por GPU: el
`Compositor` copia la superficie completa y el kernel hace un `RESOURCE_FLUSH`
síncrono. El camino cubre un solo scanout y el subconjunto dumb/legacy de DRM;
no hay eventos de page flip, cursor, atomic modesetting ni PRIME. El arena de
bump de 16 MiB vive en la ventana alta como sección `NOBITS` (`PT_NULL`) porque
la ventana estática baja del kernel mide 4 MiB; el fixture la materializa con
`mmap(MAP_FIXED)` y no libera bloques (`dealloc` es no-op).

## 3. Virtio (`virtio-smoke.py`)

**Qué valida.** El self-test de lectura de virtio-blk legacy y la inicialización
de virtio-rng. Arranca la ESP con un disco raw temporal de 1 MiB (`mkstemp`)
cuyo sector 0 empieza por `KERNEL0!`, adjuntado con
`-drive if=none,id=disk,file=<img>,format=raw` y
`-device virtio-blk-pci,disable-modern=on,drive=disk`, y añade
`-device virtio-rng-pci,disable-modern=on`. Exige:

- `kernel: virtio-blk capacity=2048` (1 MiB = 2048 sectores de 512 bytes).
- `kernel: virtio-blk sector0=0x000000004e52454b` (primer dword little-endian de
  `KERN`, calculado a partir del patrón).
- `kernel: virtio-rng ok`.

**Comportamiento.** Con los tres marcadores termina QEMU, comprueba que la
imagen sigue conteniendo `KERNEL0!` (el self-test de boot solo lee), borra la
imagen y las variables OVMF temporales y anuncia `virtio-smoke: OK`. En fallo
imprime las últimas 40 líneas de la consola y sale con 1. Reutiliza
`QemuSession`/`AnsiFilter` con `importlib`, usa solo la biblioteca estándar y no
depende de `pexpect`.

**Variables.** `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT`, `ACCEL` y
`SERIAL_LOG` (opcional).

**Limitaciones.** Solo prueba el self-test de lectura del bloque y la
inicialización del RNG; `write_sectors` y `fill_random` están cubiertos por
tests de host sin I/O real, pero no se ejercitan en el arranque. El disco no
contiene ext4, así que el boot registra `kernel: ext4 none`.

## 3d. Virtio-input evdev (`input-smoke.py`)

**Qué valida.** El camino F4.2b: QEMU arranca con
`-device virtio-keyboard-pci,disable-legacy=on` (PCI `1af4:1052`) y un socket
de monitor HMP; el kernel sondea el transporte moderno, mapea sus BAR en la
ventana MMIO, negocia `VIRTIO_F_VERSION_1`, programa la cola de eventos con
DMA contiguo y lee `ID_NAME`, `EV_BITS(0)`, `EV_BITS(EV_KEY)` e `ID_DEVIDS`
del capability de configuración. Si el dispositivo existe, registra
`/dev/input/event0` (major 13, minor 64, modo `0600`) y publica
`kernel: virtio-input name=<nombre>`; si no, registra `none`/`error` y no crea
el nodo.

El fixture `input` abre el nodo, comprueba `EVIOCGVERSION` (`0x00010001`),
`EVIOCGID`, `EVIOCGNAME(256)`, `EVIOCGBIT(0,4)` (bits `EV_SYN` y `EV_KEY`) y
`EVIOCGBIT(EV_KEY,96)` (bit de `KEY_A`), imprime `input: name=...` y
`input: bits ok`, y se bloquea en `poll(POLLIN)` con timeout acotado. El smoke
espera ambos marcadores, envía `sendkey a` por el monitor y exige:

- `input: key ok` cuando lee un `EV_KEY`/`KEY_A`/valor 1 en un registro de
  24 bytes;
- `input: ok`;
- `input: status=0` al recoger el shell el estado del fixture.

**Requisitos.** ESP con `EFI/BOOT/BOOTX64.EFI` e `initramfs.cpio` (con
`bin/input`), `qemu-system-x86_64` que anuncie `virtio-keyboard-pci` en
`-device help`, OVMF y `python3`. Acepta `ACCEL`, `TIMEOUT` (90 s por defecto),
`SERIAL_LOG`, `OVMF_CODE`, `OVMF_VARS` y `QEMU`. Con `INPUT=0` imprime
`input-smoke: skipped (INPUT=0)`; si QEMU no tiene el dispositivo imprime
`input-smoke: skipped (QEMU lacks virtio-keyboard-pci)` y sale con 0. La matriz
lo omite con la misma variable y también si `python3` falta o la imagen no es
una ESP.

**Limitaciones.** Un solo nodo (`event0`) y un solo teclado: no hay ratón,
ejes absolutos, `EV_ABS`, timer de repetición, cola de estado/LED,
`EVIOCGRAB`, `EVIOCSCLOCKID`, `EVIOCGMTSLOTS` ni enumeración multi-nodo. El
transporte es polling puro (sin MSI-X/IRQ ni IOMMU), la cola es split y el DMA
no se libera (`DmaBuffer` no tiene ruta de liberación). `read` bloqueante usa
una espera acotada por tick (5 s) en la capa de descriptores, no un
`Pending` dedicado; los eventos se despiertan al drenar el dispositivo desde
el hook de timer/syscall o desde el propio `read`/`poll`.

## 4. ext4 (`ext4-smoke.py`)

**Qué valida.** El filesystem ext4 read-only de F3. Crea una imagen real de
16 MiB con `mkfs.ext4 -q -F -b 4096 -d <root> <img> 16M` a partir de un
directorio con `hello.txt` (`hello from ext4\n`) y `subdir/`. Arranca QEMU/OVMF
con `-drive if=none,id=disk,file=<img>,format=raw` y
`-device virtio-blk-pci,disable-modern=on,drive=disk`, espera
`kernel: ext4 mounted`, envía `ls /mnt` (exige `hello.txt` y `subdir`),
`cat /mnt/hello.txt` (exige `hello from ext4`) y `exit` (exige
`kernel: userland exit status=0`).

**Requisitos y limpieza.** Si falta `mkfs.ext4`, imprime
`ext4-smoke: skipped (mkfs.ext4 not found...)` y sale con 0. Limpia siempre
imagen, árbol temporal y variables OVMF. Reutiliza `QemuSession`/`AnsiFilter`
con `importlib` y acepta `SERIAL_LOG`.

**Limitaciones.** Valida montaje y lectura, no escritura, journal ni page cache;
el overlay se prueba aparte en `overlay-smoke.py`.

## 4b. ext4 read-write (`ext4-rw-smoke.py`)

**Qué valida.** El camino de escritura de ext4 a través del VFS. Crea la misma
imagen real de 16 MiB con `hello.txt`, arranca QEMU/OVMF con un único
virtio-blk legacy y ejecuta el fixture estático `ext4rw` desde el initramfs.
El fixture comprueba primero que el montaje de arranque sigue siendo de solo
lectura (`O_CREAT` en `/mnt` devuelve `EROFS`), hace `umount2("/mnt")`,
`mount("/dev/vda", "/mnt", "ext4", 0)`
(sin `MS_RDONLY`), comprueba que `hello.txt` sigue intacto, crea
`/mnt/new.txt`, `mkdir /mnt/newdir`, escribe `child.txt`, renombra
`new.txt` a `renamed.txt`, añade con `O_APPEND`, trunca `child.txt` con
`O_TRUNC`, crea un hard link y un symlink, lee el symlink, hace `unlink` de
`gone.txt` y `rmdir` de `emptydir`.

**Verificación de host.** Tras terminar QEMU, `debugfs` comprueba el contenido
exacto de `/hello.txt`, `/renamed.txt`, `/hard` y `/newdir/child.txt`, que
`/renamed.txt` tenga `Links: 2`, que `/link` apunte a `/mnt/renamed.txt` y que
`/gone.txt`, `/emptydir` y `/new.txt` ya no existan. Después ejecuta
`e2fsck -fn` y exige código 0 (imagen limpia). Los checks con `debugfs` o
`e2fsck` se omiten con aviso si falta el binario.

**Requisitos y limpieza.** Si falta `mkfs.ext4`, imprime
`ext4-rw-smoke: skipped (mkfs.ext4 not found...)` y sale con 0. Si falta
`userland/build/ext4rw.elf`, ejecuta `userland/build.sh`; si el
`initramfs.cpio` de userland es más nuevo que el de la ESP, lo copia antes de
arrancar. Limpia siempre imagen, árbol temporal y variables OVMF. Acepta
`SERIAL_LOG`, `ACCEL` y `TIMEOUT` (90 s en la ejecución recomendada).

**Limitaciones.** No hay journal ni consistencia ante caídas: la librería
`ext4-ro` escribe metadatos y datos sin transacciones, no replica el journal y
rechaza directorios htree. El `barrier` del bloque es un no-op porque el
driver legacy no negocia `VIRTIO_BLK_F_FLUSH`; la imagen se valida tras el
cierre ordenado de QEMU. Las escrituras offset se implementan como
lectura+splice+reescritura completa del fichero.

## 5. Overlay (`overlay-smoke.py`)

**Qué valida.** La demo `/overlay` del kernel: un lower tmpfs read-only con
`hello.txt` (`hello from overlay\n`) y `dir/a`, un upper tmpfs writable y un
work tmpfs validado pero sin usar. Espera `kernel> `, comprueba el lower con
`ls /overlay` (`hello.txt`, `dir`) y `cat /overlay/hello.txt`
(`hello from overlay`), entra en ash con `bb sh` y ejercita el copy-up, el
copy-up de metadatos, el whiteout y las operaciones de F3.1-c:

- `echo new > /overlay/new.txt`: el archivo nuevo queda en el upper.
- `cat /overlay/new.txt`: exige `new`.
- `ln -s hello.txt /overlay/link`, `readlink /overlay/link` (exige
  `hello.txt`) y `stat -c %F /overlay/link` (exige `symbolic link`): el
  symlink se crea en el upper.
- `chmod 640 /overlay/hello.txt` con `stat -c %a` (exige `640`), `chown
  1000:1000 /overlay/hello.txt` con `stat -c %u:%g` (exige `1000:1000`) y
  `touch -d @1234567890 /overlay/dir/a` con `stat -c %Y` (exige `1234567890`):
  fuerzan el copy-up de metadatos de un archivo y de un hijo de directorio del
  lower.
- `busybox setfattr -n user.k -v v /overlay/hello.txt && busybox setfattr -x
  user.k /overlay/hello.txt && echo xattr-ok`: set/remove de xattr sobre el
  archivo copiado; exige `xattr-ok`.
- `ln /overlay/hello.txt /overlay/hard`, `stat -c %h /overlay/hello.txt`
  (exige `2`), `cat /overlay/hard` (exige `hello from overlay`), `rm
  /overlay/hard` y `stat -c %h /overlay/hello.txt` (exige `1`): hard link en
  el upper y recuento de enlaces.
- `mv /overlay/new.txt /overlay/moved`, `cat /overlay/moved` (exige `new`) y
  `[ ! -e /overlay/new.txt ] && echo rename-ok`: rename de fichero y
  comprobación de que el nombre viejo desaparece.
- `rm /overlay/hello.txt`: al existir solo en el lower, el upper recibe el
  whiteout `.wh.hello.txt`.
- `cat /overlay/hello.txt`: debe fallar con ENOENT (`No such file` o
  `cat: error`).

Un `true` posterior restaura `$?` porque `exit` sin argumentos usa el estado del
último comando; después exige `bb: status=0` y el prompt `kernel> `, y el
`exit` final `kernel: userland exit status=0`.

**Comportamiento.** En fallo imprime las últimas 40 líneas de la consola,
termina QEMU y borra el tmpfile de variables OVMF; en éxito anuncia
`overlay-smoke: OK`. Reutiliza el driver con `importlib`, usa solo la biblioteca
estándar y acepta `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (global, 60 s por
defecto), `ACCEL` y `SERIAL_LOG` (opcional).

**Requisitos.** Necesita el fixture `userland/build/busybox` (`bb sh` y el
applet `setfattr`); si falta el fixture, imprime
`overlay-smoke: skipped (busybox fixture missing)` y sale con 0; si falta el
applet, el comando de xattrs falla y el smoke no queda verde.

**Limitaciones.** Cubre hard link y rename de ficheros en el upper y set/remove
de xattrs sobre un fichero copiado; no cubre ACL, copy-up de xattrs del lower,
rename de directorios, directorios opacos ni redirect, ni copia de metadatos de
directorios más allá del modo necesario para crear hijos; el workdir se valida
pero no se usa. La escritura y el whiteout usan `openat`/`unlink` (syscall 87)
y el VFS existente.

## 6. Interactive (`interactive-smoke.py`)

**Qué valida.** La shell interactiva por serie. Usa stdio de QEMU
(`-serial stdio`), espera el prompt `kernel> ` y envía `ls`, `cat /hello.txt`,
`pid`, `fork`, `run` y `exit`; exige `hello.txt`, `hello from tmpfs`, `pid 1`,
`child pid 2`, `wait pid=2 status=7`, `hello from exec`, `run: status=0` y
`kernel: userland exit status=0`.

**Comportamiento.** El `TIMEOUT` es global para el arranque y los comandos, y el
script siempre termina QEMU y borra el tmpfile de variables OVMF.

**Opcional busybox.** Con `BUSYBOX=1` y el fixture local
`userland/build/busybox` presente, añade `bb`, `bb echo hello`,
`bb cat /hello.txt`, `bb ls /` y `bsh` antes de `exit`; el detalle de marcadores
y diagnóstico está en el [`README` raíz](../../README.md). El fixture no se
versiona: `userland/build.sh` lo empaqueta si existe.

## 7. Ash (`ash-smoke.py`)

**Qué valida.** Es el test e2e permanente de aceptación F1 con la ash
interactiva de busybox. Espera `kernel> `, entra con `bb sh` y ejecuta:

- `ls /`, `cat /hello.txt`, `ls -l /hello.txt`, `echo hi`.
- El pipeline `echo pipe | cat` (`pipe`/`pipe2`, `fork`, `dup2` sobre ambos
  extremos).
- `ls / | head -n 1` cuando existe el symlink `head`.
- El pipeline `busybox dd if=/dev/zero bs=4096 count=2 | busybox cat >/dev/null`
  cuando `dd` está disponible: llena el pipe de 4 KiB y bloquea el segundo
  `write` hasta que `cat` drena.
- Las redirecciones `echo redir > /tmp/redir`, `cat /tmp/redir`,
  `echo x > /dev/null` y `cat /dev/null`.
- `ls /dev`, `mount -t proc proc /proc`, `ls /proc`, `cat /proc/version`,
  `umount /proc` y `exit`.

Exige `hello.txt`, `hello from tmpfs`, el modo `-rw-r--r--` y el tamaño 17 de
`ls -l`, `hi`, `pipe`, `bin`, `redir`, `null` y `zero`, `uptime` y `version`,
`Linux version`, `bb: status=0` y el prompt `kernel> `. `cat /dev/null` debe
dejar el tramo entre el comando y el prompt sin más que espacio en blanco. Las
redirecciones usan la tabla de fds por proceso, `dup2` y `O_TRUNC` (ignorado en
`/dev/null`).

**Job control y prompt.** El arranque de `bb sh` falla si imprime
`can't access tty; job control turned off`: con termios reales,
`TIOCGPGRP`/`TIOCSPGRP` y `pgid`/`sid` por proceso, ash pasa a ser el grupo de
primer plano. Tras cada comando espera el prompt de ash; acepta `/ # `,
`/proc # ` y `# ` porque el prompt puede incluir el cwd.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` con `importlib`, usa solo la biblioteca estándar y no
depende de `pexpect`. Variables: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT`
(global), `ACCEL` y `SERIAL_LOG` (opcional). Si falta el fixture opcional
`userland/build/busybox`, imprime
`ash-smoke: skipped (busybox fixture missing)` y sale con 0;
`matrix-smoke.sh` también lo omite con un mensaje. En fallo imprime las últimas
40 líneas de la consola, termina QEMU y borra el tmpfile de variables OVMF.

**Limitaciones.** La entrega de `SIGCHLD` es mínima; `SIGINT` se entrega por la
consola (`Ctrl-C`), pero este smoke no ejerce la suspensión:
`SIGTSTP`/`SIGCONT` se cubren en `job-smoke.py` y `ptyjob-smoke.py`.

## 8. Signal (`signal-smoke.py`)

**Qué valida.** El camino básico de señales y el `Ctrl-C` de la consola. Espera
`kernel> `, envía `sig` y exige `sig handler ok`, `sig ignore ok` y
`sig: status=0` (en cualquier orden) más el prompt siguiente: el builtin hace
`fork` + `execve("/bin/sig")`, que cubre `rt_sigaction`/`rt_sigreturn` con
`SIGUSR1`, `SIG_IGN` para `SIGTERM`, `kill` sobre el propio proceso y el estado
de salida cosechado con `wait4`.

Después entra en la ash interactiva con `bb sh`, envía `cat\r`, espera 0,8 s y
escribe el byte crudo `0x03` (`VINTR`) directamente en el stdin de QEMU (sin el
`\r` que añade el driver) para que la consola entregue `SIGINT` al grupo de
primer plano; exige el prompt `# ` de vuelta, ejecuta `echo after\r` y comprueba
la salida `after` y el prompt, sale de ash con `exit\r` y exige `bb: status=0` y
`kernel> `, y por último `exit\r` con `kernel: userland exit status=0`.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` con `importlib`,
usa solo la biblioteca estándar y acepta `OVMF_CODE`, `OVMF_VARS`, `QEMU`,
`TIMEOUT` (global, 60 s por defecto), `ACCEL` y `SERIAL_LOG` (opcional). En
fallo imprime las últimas 40 líneas de la consola, termina QEMU y borra el
tmpfile de variables OVMF; el éxito se anuncia como `signal-smoke: OK`.

**Requisitos.** Necesita busybox en la imagen (`bb sh`).

**Limitaciones.** Este smoke no cubre suspensión con `SIGTSTP`/`SIGCONT`; eso lo
hacen `job-smoke.py` y `ptyjob-smoke.py`. `kill` y `tgkill` usan el modelo de un
hilo por grupo (sin hilos reales) y `SIGKILL` no se prueba aquí porque no se
puede capturar ni ignorar.

## 9. Poll (`poll-smoke.py`)

**Qué valida.** El bloqueo real de `poll`/`ppoll` y la familia `epoll` básica.
Espera `kernel> `, envía `poll` y exige `poll ok`, `epoll ok`,
`poll: status=0` (en cualquier orden) y el prompt siguiente. El builtin hace
`fork` + `execve("/bin/polltest")`; el fixture crea un pipe, deja al hijo
girando en ring 3 hasta que el padre se bloquea en
`poll(read_fd, POLLIN, -1)`, verifica el payload tras la escritura del hijo y
repite el intercambio con `epoll_create1`/`epoll_ctl(ADD)`/`epoll_wait(-1)`
comprobando `events` y `data`. El padre cosecha con `wait4(WNOHANG)` +
`sched_yield` e imprime `poll: status=0`.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` con `importlib`,
usa solo la biblioteca estándar, no necesita busybox y acepta `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global, 60 s por defecto), `ACCEL` y
`SERIAL_LOG` (opcional). En fallo imprime las últimas 40 líneas de la consola,
termina QEMU y borra el tmpfile de variables OVMF; el éxito se anuncia como
`poll-smoke: OK`.

**Limitaciones.** `poll`/`ppoll` usan ticks nominales del LAPIC (precisión de un
tick, sin calibrar); no hay `epoll_create`, `EPOLLET`, `EPOLLONESHOT`,
`eventfd` ni anidamiento de epoll; `ppoll` ignora la máscara de señales y las
señales pendientes cancelan con `EINTR`.

## 10. Preempt (`preempt-smoke.py`)

**Qué valida.** Que la IRQ 32 desaloja una tarea de ring 3 que no hace
syscalls. Espera `kernel> `, envía `spin` y exige `spin: parent alive`,
`spin done`, `spin: status=0` y al menos una línea `kernel: preempt `; luego
espera el prompt, envía `exit` y exige `kernel: userland exit status=0`. El
builtin `spin` hace `fork` + `execve` de `/bin/spin`: el hijo ejecuta 300M
iteraciones de usuario sin syscalls y el padre imprime `spin: parent alive` y
hace polling con `wait4(WNOHANG)` + `sched_yield`; sin preempción el padre no
vuelve a ejecutarse hasta que el hijo termina.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` con `importlib`,
usa solo la biblioteca estándar, no necesita busybox y acepta `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global, 60 s por defecto), `ACCEL` y
`SERIAL_LOG` (opcional). En fallo imprime las últimas 40 líneas de la consola,
termina QEMU y borra el tmpfile de variables OVMF. El quantum del LAPIC usa
`TIMER_INITIAL_COUNT = 100_000` (no calibrado) para que el tick sea corto en
TCG.

## 11. FPU (`fpu-smoke.py`)

**Qué valida.** El estado FPU/SSE por tarea. Espera `kernel> `, envía `fpu` y
exige `fpu ok` y `fpu: status=0` (el orden puede variar) y el prompt siguiente;
después envía `exit` y exige `kernel: userland exit status=0`. El builtin `fpu`
hace `fork` + `execve` de `/bin/fpu`, que carga XMM0..XMM7 con SSE2 `movdqu`,
los mantiene vivos durante 1000 `sched_yield` y un spin de 300M iteraciones sin
syscalls, y verifica la copia. El padre hace polling con `wait4(WNOHANG)` +
`sched_yield` e imprime `fpu: status=<code>`.

El test demuestra que el kernel habilita SSE en ring 3 (`CR4.OSFXSR`) y
guarda/restaura los XMM por tarea con `FXSAVE`/`FXRSTOR` tanto en las
entradas/salidas de syscall como en la preempción por timer; sin ello el hijo
imprime `fpu mismatch` y sale con 1 (o sufre `#UD` en el primer `movdqu`).

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` con `importlib`,
usa solo la biblioteca estándar, no necesita busybox y acepta `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global, 60 s por defecto), `ACCEL` y
`SERIAL_LOG` (opcional). En fallo imprime las últimas 40 líneas de la consola,
termina QEMU y borra el tmpfile de variables OVMF; el éxito se anuncia como
`fpu-smoke: OK`.

**Limitación.** No hay XSAVE/AVX; `CR4.OSXSAVE` se limpia, una instrucción AVX
provoca `#UD` y el fixture solo usa SSE2 (XMM), no YMM.

## 12. High (`high-smoke.py`)

**Qué valida.** El camino de memoria de usuario de F2. Espera `kernel> `, envía
`highmem` y exige `highmem: ok` y `highmem: status=0` (en cualquier orden) más
el prompt siguiente. El builtin hace `fork` + `execve("/bin/highmem")`; el
fixture usa `mmap` anónimo en la región alta (base `0x0000_0010_0000_0000` y
256 MiB de tamaño), escribe y relee un patrón en cada página, exige
`EINVAL` para `PROT_WRITE|PROT_EXEC`, comprueba con `fork` + `wait4` que un hijo
que escribe una página read-only y otro que lee una página desmunmapada mueren
con `SIGSEGV`, exige `EFAULT` (-14) en
`write(1, USER_HIGH_BASE+0x0200_0000, 1)`, valida `MAP_FIXED` en
`USER_HIGH_BASE+0x0100_0000` y termina con `highmem: ok`. El padre cosecha con
`wait4(WNOHANG)` + `sched_yield` e imprime `highmem: status=0`; si el fixture
muere por señal añade `raw=<status>` para que el smoke lo distinga de una salida
normal.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` con `importlib`,
usa solo la biblioteca estándar, no necesita busybox y acepta `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global, 60 s por defecto), `ACCEL` y
`SERIAL_LOG` (opcional). En fallo imprime las últimas 40 líneas de la consola,
termina QEMU y borra el tmpfile de variables OVMF; el éxito se anuncia como
`high-smoke: OK`. No debe ejecutarse contra un kernel sin la región alta: el
fixture imprime `highmem: fail` y el smoke falla. El paso sigue verde en la
matriz.

## 13. Filemap (`filemap-smoke.py`)

**Qué valida.** El Bloque 2 de F2 y los pins compartidos de F2.1. Espera
`kernel> `, envía `filemap` y exige `filemap: ok` y `filemap: status=0` (en
cualquier orden) más el prompt siguiente. El builtin hace `fork` +
`execve("/bin/filemap")`; el fixture monta `/proc` si hace falta, mapea
`/hello.txt` (tmpfs) con `PROT_READ|MAP_PRIVATE`, comprueba el prefijo
`hello from tmpfs\n`, exige `EINVAL` para un `offset` no alineado y para
`MAP_SHARED|PROT_WRITE`, y después mapea `/usr/bin/hello-dyn` desde el `CpioFs`
montado en `/usr` con `PROT_READ|PROT_EXEC` y verifica el magic ELF.

Si hay `CpioFs`, además lee `PageCacheRefs:` de `/proc/meminfo`, comprueba que
un `mmap` read-only añade un pin, que un `MAP_SHARED` read-only comparte el
frame, que `mprotect` a `PROT_WRITE` sigue devolviendo `EINVAL`, que el hijo de
`fork` hereda el pin compartido y que `munmap` lo libera; imprime
`filemap: share ok` y el smoke lo exige cuando ve `filemap: cpio ok`. Si el
fichero no existe (`ENOENT`), el fixture imprime `filemap: cpio skip`; el smoke
lo acepta y lo registra en el log, de modo que el camino tmpfs se valida aunque
el `CpioFs` aún no esté montado.

El padre cosecha con `wait4(WNOHANG)` + `sched_yield` e imprime
`filemap: status=0`; si el fixture muere por señal añade `raw=<status>`.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` con `importlib`,
usa solo la biblioteca estándar, no necesita busybox y acepta `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global, 60 s por defecto), `ACCEL` y
`SERIAL_LOG` (opcional). En fallo imprime las últimas 40 líneas de la consola,
termina QEMU y borra el tmpfile de variables OVMF; el éxito se anuncia como
`filemap-smoke: OK`.

## 14. Fsmeta (`fsmeta-smoke.py`)

**Qué valida.** El estado F3.1-a de metadatos del filesystem local sobre
tmpfs. Arranca la ESP, espera `kernel> ` y conduce busybox con el builtin `bb`
(que ejecuta `/bin/busybox` y usa el applet como `argv[1]`) a través de trece
comandos en `/tmp/fsmeta`:

- `bb rm -rf /tmp/fsmeta` limpia restos de una ejecución anterior y
  `bb mkdir -p /tmp/fsmeta` crea el directorio de trabajo.
- `bb dd if=/dev/zero of=/tmp/fsmeta/a bs=4 count=1` crea el archivo.
- `bb ln -s a /tmp/fsmeta/link` crea el symlink y
  `bb ln /tmp/fsmeta/a /tmp/fsmeta/hard` el hard link.
- `bb chmod 600 /tmp/fsmeta/a` y `bb chown 1000:1000 /tmp/fsmeta/a` cambian
  modo y propietario.
- `bb mv /tmp/fsmeta/hard /tmp/fsmeta/moved` ejercita el rename.
- `bb stat -c %a:%u:%g:%h /tmp/fsmeta/a`, `bb stat -c %F /tmp/fsmeta/link`,
  `bb readlink /tmp/fsmeta/link`, `bb touch -d @1234567890 /tmp/fsmeta/a` y
  `bb stat -c %Y /tmp/fsmeta/a` comprueban el resultado.

Cada comando espera el prompt siguiente. Después exige en la salida
`600:1000:1000:2` (modo, uid, gid y dos enlaces duros), `symbolic link` como
tipo del symlink, el destino `a` de `readlink` y `1234567890` como mtime
(`utimensat`). Anuncia `fsmeta-smoke: <descripción> OK` por check y
`fsmeta-smoke: OK` al final; si falta un marcador imprime
`fsmeta-smoke: FAILED: missing ...` y sale con 1.

**Requisitos.** Fixture `userland/build/busybox` con los applets `rm`,
`mkdir`, `dd`, `ln`, `mv`, `chmod`, `chown`, `stat`, `readlink` y `touch`;
el builtin `bb` de la shell y el soporte F3.1-a del kernel. No necesita
`cache/rootfs`, bash ni un binario de fixture propio. A diferencia de
`overlay-smoke.py` y `ash-smoke.py`, no se omite si falta busybox: los
comandos `bb` fallan y el smoke termina con `fsmeta-smoke: FAILED`; la matriz
tampoco hace preflight del fixture para este paso.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` con `importlib`,
usa solo la biblioteca estándar y limpia el tmpfile de variables OVMF. Acepta
`OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (90 s por defecto en el script; la
matriz le pasa su `TIMEOUT`, 60 s por defecto), `ACCEL` y `SERIAL_LOG`
(opcional). En fallo imprime el mensaje del check que falta y termina QEMU; no
vuelca el tail de la consola, así que conserva el log con `SERIAL_LOG` si
necesitas diagnosticar. Un `TIMEOUT` no numérico o menor o igual que cero sale
con 2, y `Ctrl-C` sale con 130 tras `fsmeta-smoke: interrupted`.

**Estado y deuda.** F3.1-a cubre symlink, hard link, rename, chmod, chown,
utimensat y mkdir/rmdir sobre tmpfs. `mkdir` se ejercita en la preparación y
`rmdir` no tiene un check explícito (solo la limpieza con `rm -rf` de una
ejecución previa). F3.1-b añade `*at` con `dirfd` real (`fsat-smoke.py`),
xattrs y `flock` (`xattrflock-smoke.py`) y el copy-up de metadatos sobre
overlay (`overlay-smoke.py`); F3.1-c añade `mknod`/`mknodat` y FIFOs
(`mknod-smoke.py`) y amplía el overlay con hard link, rename de ficheros y
xattrs. Quedan fuera `O_RDWR` sobre FIFO, nodos de carácter/bloque/socket,
rename de directorios sobre overlay, un `dirfd` con la ruta ya borrada o
renombrada y `fcntl` locks.

## 15. Fsat (`fsat-smoke.py`)

**Qué valida.** Las syscalls `*at` con un descriptor de directorio real
(F3.1-b). Espera `kernel> `, envía `fsat` y exige `fsat: ok`, `fsat: status=0`
(en cualquier orden) y el prompt siguiente. El builtin `fsat` de la shell usa
`run_fixture_builtin` para hacer `fork` + `execve("/bin/fsat")`; el fixture
abre `/tmp` con `openat(AT_FDCWD, O_RDONLY|O_DIRECTORY)` y usa ese `dirfd` en
`openat`, `newfstatat`, `mkdirat`, `symlinkat`, `readlinkat`, `linkat`,
`renameat`, `fchmodat`, `fchownat`, `utimensat` y `unlinkat` con rutas
relativas. También comprueba que un descriptor cerrado devuelve `EBADF`, que un
archivo normal devuelve `ENOTDIR` al usarse como `dirfd` y que una ruta
absoluta (`/hello.txt`) se resuelve aunque el `dirfd` sea inválido. Cualquier
resultado inesperado imprime `fsat: fail` y sale con 1.

**Requisitos.** `bin/fsat` en la imagen (lo empaqueta siempre `build.sh`), el
builtin `fsat` de la shell y el soporte del kernel para `*at`. No necesita
busybox ni `cache/rootfs`.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` con `importlib`,
usa solo la biblioteca estándar y limpia el tmpfile de variables OVMF. Acepta
`OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (60 s por defecto), `ACCEL` y
`SERIAL_LOG` (opcional). En éxito anuncia `fsat-smoke: OK`; en fallo imprime el
mensaje y las últimas 40 líneas de la consola. Se ejecuta en la matriz con
`FSAT=1` (por defecto), después de `fsmeta` y antes de `xattrflock`.

**Limitación.** El `dirfd` apunta a un directorio que sigue existiendo; no
cubre un descriptor con la ruta ya borrada o renombrada.

## 16. Xattrflock (`xattrflock-smoke.py`)

**Qué valida.** Los xattrs y los locks advisory `flock` (F3.1-b). Espera
`kernel> `, envía `xattrflock` y exige `xattrflock: ok`,
`xattrflock: status=0` (en cualquier orden) y el prompt siguiente. El builtin
`xattrflock` usa `run_fixture_builtin` para hacer `fork` +
`execve("/bin/xattrflock")`; el fixture crea `/tmp/xafl/f` y ejercita
`fsetxattr`, `fgetxattr`, `flistxattr` y `fremovexattr`, más las variantes por
ruta. Comprueba el valor y la lista (`user.k\0`), `XATTR_REPLACE`, que un
segundo `set` con `XATTR_CREATE` devuelve `EEXIST`, y que tras `remove` la
consulta devuelve `ENODATA`. Para `flock` valida `LOCK_SH`, `LOCK_EX`, `LOCK_NB`
y `LOCK_UN`: dos descripciones abiertas no comparten el lock (`EAGAIN`), un
`dup` sí comparte la open-file-description (cerrar el original no libera el
lock y cerrar el duplicado sí) y un hijo creado con `fork` + `pipe` se bloquea
en `LOCK_EX` hasta que el padre libera el suyo. Cualquier resultado inesperado
imprime `xattrflock: fail` y sale con 1.

**Requisitos.** `bin/xattrflock` en la imagen (lo empaqueta siempre `build.sh`),
el builtin `xattrflock` de la shell y el soporte del kernel para xattrs y
`flock`. No necesita busybox ni `cache/rootfs`.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` con `importlib`,
usa solo la biblioteca estándar y limpia el tmpfile de variables OVMF. Acepta
`OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (60 s por defecto), `ACCEL` y
`SERIAL_LOG` (opcional). En éxito anuncia `xattrflock-smoke: OK`; en fallo
imprime el mensaje y las últimas 40 líneas de la consola. Se ejecuta en la
matriz con `XATTRFLOCK=1` (por defecto), después de `fsat` y antes de `mknod`.
Limitación: cubre `flock`, no `fcntl` locks.

## 17. Mknod (`mknod-smoke.py`)

**Qué valida.** El estado F3.1-c de `mknod`/`mknodat` y las FIFOs con nombre.
Espera `kernel> `, envía `mknod` y exige `mknod: ok`, `mknod: status=0` (en
cualquier orden) y el prompt siguiente. El builtin `mknod` de la shell usa
`run_fixture_builtin` para hacer `fork` + `execve("/bin/mknod")`; el fixture
`userland/mknod.rs` abre `/tmp` con `openat(AT_FDCWD, O_RDONLY|O_DIRECTORY)` y:

- limpia restos de una ejecución anterior con `unlinkat` (y `AT_REMOVEDIR` para
  el directorio) y crea `/tmp/mknod` con `mkdirat`.
- crea una FIFO con `mknodat(S_IFIFO|0600)`, comprueba el tipo con
  `newfstatat`, abre lector y escritor con `O_NONBLOCK`, escribe y lee un byte,
  cierra el último escritor y verifica que la lectura siguiente devuelve EOF
  (0) sin bloquear.
- crea un fichero regular con `mknodat(S_IFREG|0640)` y otro con `mknod`
  absoluto (`/tmp/mknod/abs`, `S_IFREG|0600`), y comprueba `S_IFREG` con
  `newfstatat`.
- borra las entradas con `unlinkat` (incluido `AT_REMOVEDIR` para el
  directorio), cierra el descriptor de `/tmp` e imprime `mknod: ok`; cualquier
  fallo imprime `mknod: fail` y sale con 1.

**Requisitos.** `bin/mknod` en la imagen (lo empaqueta siempre `build.sh`), el
builtin `mknod` de la shell y el soporte del kernel para `mknod`/`mknodat`,
FIFOs, `O_NONBLOCK` y `newfstatat`. No necesita busybox ni `cache/rootfs`.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` con `importlib`,
usa solo la biblioteca estándar y limpia el tmpfile de variables OVMF. Acepta
`OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (60 s por defecto), `ACCEL` y
`SERIAL_LOG` (opcional). En éxito anuncia `mknod-smoke: OK`; en fallo imprime
el mensaje y las últimas 40 líneas de la consola. Se ejecuta en la matriz con
`MKNOD=1` (por defecto), después de `xattrflock` y antes de `job`.

**Limitación.** Solo cubre FIFO y nodos regulares; no valida `O_RDWR` sobre
FIFO, nodos de carácter/bloque/socket, `dev_t`, apertura bloqueante ni permisos
efectivos.

## 18. Red (`net-smoke.py` y `tcp-smoke.py`)

**Qué valida.** La superficie de red de F3.2 sobre virtio-net legacy y la red
user-mode de QEMU. Ambos smokes arrancan la ESP con `-netdev user,id=net0` y
`-device virtio-net-pci,netdev=net0,disable-legacy=off,disable-modern=on`,
esperan `kernel> ` y usan los builtins `net` y `tcp` de la shell, que hacen
`fork` + `execve` de `/bin/net` y `/bin/tcp`.

- `net-smoke.py` levanta un servidor UDP de eco en `0.0.0.0:45678`, envía `net`
  y exige `net: ok`, `net: status=0` y el prompt siguiente. El fixture
  `userland/net.rs` crea un socket UDP, hace `bind(0.0.0.0:0)`, valida el puerto
  efímero y la familia con `getsockname`, envía `ping` a `10.0.2.2:45678` con
  `sendto` y bloquea en `recvfrom` hasta recibir `pong`; comprueba que el origen
  es `10.0.2.2:45678`. El smoke exige además que el servidor haya recibido al
  menos un datagrama.
- `tcp-smoke.py` levanta un servidor TCP de eco en `0.0.0.0:45679`, envía `tcp`
  y exige `tcp: ok`, `tcp: status=0` y el prompt siguiente. El fixture
  `userland/tcp.rs` crea un socket TCP, conecta a `10.0.2.2:45679` con un bucle
  acotado que reintenta `EAGAIN` y cede con `sched_yield`, escribe `ping` con
  `write` (reintentando `EAGAIN`), lee `pong` con `read` bloqueante y cierra. El
  smoke exige que el servidor haya recibido el `ping`.

**Requisitos.** `python3`, QEMU/OVMF, una ESP con la shell y los fixtures
`bin/net`/`bin/tcp` (los empaqueta siempre `build.sh`), virtio-net legacy y el
puerto libre correspondiente. No necesitan busybox ni `cache/rootfs`. Si el
puerto está ocupado, el smoke falla antes de arrancar QEMU con un mensaje claro.

**Driver y variables.** Reutilizan `QemuSession`/`AnsiFilter` con `importlib`,
usan solo la biblioteca estándar y aceptan `OVMF_CODE`, `OVMF_VARS`, `QEMU`,
`TIMEOUT` (90 s por defecto en el script; la matriz le pasa su `TIMEOUT`, 60 s
por defecto), `ACCEL` y `SERIAL_LOG` (opcional). En fallo imprimen las últimas
40 líneas de la consola, terminan QEMU, cierran el servidor y borran el tmpfile
de variables OVMF; el éxito se anuncia como `net-smoke: OK` o `tcp-smoke: OK`.
Se ejecutan en la matriz con `NET=1` y `TCP=1` (por defecto), después de
`mknod` y antes de `job`.

**Limitaciones.** La red user-mode es estática (`10.0.2.15/24`, puerta de
enlace `10.0.2.2` y DNS `10.0.2.3`); no hay DHCP, ICMP, `O_NONBLOCK`/
`MSG_DONTWAIT`, `listen`/`accept`, `sendmsg`/`recvmsg`, retransmisión TCP,
temporizadores ni ventana dinámica. Los smokes solo cubren UDP y TCP cliente,
no servidores, y requieren los puertos libres en el host.

## 19. Job (`job-smoke.py`)

**Qué valida.** La semántica de F2.1 sin PTY; se ejecuta por defecto con
`JOB=1`, tras el mknod. Espera `kernel> `, envía `job` y exige `job: ok`,
`job: status=0` y el prompt siguiente. El builtin `job` de `userland/shell.rs`
hace `fork` + `execve(59, "/bin/job", ["job", NULL])`; el fixture crea un hijo
que gira en ring 3, lo pone en su propio grupo con `setpgid(109)`, lo para con
`kill(-pid, SIGSTOP)` y espera con `wait4(WNOHANG|WUNTRACED)` un estado `0x7f`
con señal 19, lo reanuda con `kill(-pid, SIGCONT)` y espera `WCONTINUED`
(`0xffff`), lo vuelve a parar y lo mata con `kill(-pid, SIGKILL)`, comprobando
el estado de señal 9. El padre de la shell cosecha con `wait4(WNOHANG)` +
`sched_yield` e imprime `job: status=<code>` (con ` raw=<status>` si muere por
señal).

**Requisitos y salida.** No necesita busybox; acepta las variables comunes y
`SERIAL_LOG` y anuncia `job-smoke: OK`.

## 20. PTY job (`ptyjob-smoke.py`)

**Qué valida.** El caso real de `bash -i` y se ejecuta por defecto con
`PTYJOB=1`, después del pty. Espera `kernel> `, envía `ptyjob` y exige
`ptyjob: ok`, `ptyjob: status=0` y el prompt siguiente. El builtin `ptyjob`
ejecuta `/bin/ptyjob`; el fixture abre `/dev/ptmx`, desbloquea el esclavo con
`TIOCSPTLCK`, obtiene `N` con `TIOCGPTN`, abre `/dev/pts/<N>` y lanza `bash -i`
con `setsid`, `TIOCSCTTY` y `dup2` sobre 0/1/2. Desde el maestro valida el
prompt `job$ `, el eco de un `echo`, un `trap ... WINCH` seguido de
`TIOCSWINSZ` 40x120, Ctrl-Z (0x1a) sobre `bash -c 'while :; do :; done'`,
`jobs | grep Stopped`, `bg`, `jobs | grep Running`, `fg`, segundo Ctrl-Z y
`bg`, `kill -9 %1; wait %1` y `exit`.

**Preflight y errores.** Antes de arrancar inspecciona `EFI/BOOT/initramfs.cpio`
y falla si faltan `bin/ptyjob`, `usr/bin/bash`, el intérprete, `libc`, readline
o ncursesw. Reporta `ptyjob: fail <step>` con mensajes específicos para
`open-master` (`/dev/ptmx` ausente), `open-slave` (`/dev/pts/N` inaccesible),
`ptnum`/`unlock` (ioctls) y `exec`. No envía Ctrl-C: ese camino ya lo cubre
`signal-smoke.py`. Acepta las variables comunes y `SERIAL_LOG`; en éxito anuncia
`ptyjob-smoke: OK`.

## 21. Dyn (`dyn-smoke.py`)

**Qué valida.** El test e2e del Bloque 3 de F2 (`PT_INTERP`, `ET_DYN`, auxv y
`ld.so`); se ejecuta por defecto con `DYN=1`. Espera `kernel> `, envía `dyn` y
exige `hello dynamic` y `dyn: status=0` (en cualquier orden) más el prompt
siguiente. El builtin `dyn` de `userland/shell.rs` hace `fork` +
`execve(59, "/usr/bin/hello-dyn", argv, NULL)`; el fixture es un `ET_DYN`
dinámico con `PT_INTERP = /lib64/ld-linux-x86-64.so.2`, imprime
`hello dynamic\n` y sale con 0, y el padre cosecha con `wait4(WNOHANG)` +
`sched_yield` e imprime `dyn: status=<code>` (con ` raw=<status>` si el hijo
muere por señal). No hay binario `/bin/dyn`: el builtin vive en la shell.

**Preflight y errores.** Antes de arrancar, el smoke inspecciona el
`initramfs.cpio` de la ESP (formato `newc`) y falla con un mensaje claro si
falta la closure dinámica (`usr/bin/hello-dyn`, `lib64/ld-linux-x86-64.so.2` o
`usr/lib/libc.so.6`). Si el `execve` devuelve `ENOENT` (2) informa de que el
binario o el intérprete no están visibles en la imagen; si devuelve `ENOEXEC`
(8) informa de que el loader aún no acepta `PT_INTERP`/`ET_DYN`.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` con `importlib`,
usa solo la biblioteca estándar, no necesita busybox y acepta `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global, 60 s por defecto), `ACCEL` y
`SERIAL_LOG` (opcional). En fallo imprime las últimas 40 líneas de la consola,
termina QEMU y borra el tmpfile de variables OVMF; el éxito se anuncia como
`dyn-smoke: OK`. No debe ejecutarse contra un kernel sin el loader dinámico
integrado: falla con `ENOEXEC`, `ENOENT` o marcadores ausentes.

## 22. Bash (`bash-smoke.py`)

**Qué valida.** El test e2e del Bloque 4 de F2 y se ejecuta por defecto con
`BASH=1`, después del dyn. Espera `kernel> `, envía `bash` y exige `bash-ok`,
`pipe-ok` y `bash: status=0` (en cualquier orden) más el prompt siguiente. El
builtin `bash` de `userland/shell.rs` hace `fork` +
`execve(59, "/usr/bin/bash", argv, NULL)` con argv fijo
`["bash", "-c", "echo bash-ok; echo pipe-ok | cat; ls /usr | head -n 1", NULL]`;
bash es un binario dinámico de Arch que necesita `ld.so`, `libc`, readline y
ncurses, crea un pipe, ejecuta `cat` y `ls | head` y sale con 0, y el padre
cosecha con `wait4(WNOHANG)` + `sched_yield` e imprime `bash: status=<code>`
(con ` raw=<status>` si el hijo muere por señal).

**Preflight y errores.** Antes de arrancar, el smoke inspecciona el
`initramfs.cpio` (formato `newc`) y falla con un mensaje claro si falta la
closure de bash/coreutils (`usr/bin/bash`, `lib64/ld-linux-x86-64.so.2`,
`usr/lib/libc.so.6`, `libreadline.so.8`, `libncursesw.so.6`, `libcap.so.2`,
`usr/bin/cat`, `usr/bin/ls` o `usr/bin/head`). Si `execve` devuelve `ENOENT`
(2) informa de que el binario, el intérprete o una biblioteca no están visibles
en la imagen; si devuelve `ENOEXEC` (8) informa de que el loader aún no acepta
`PT_INTERP`/`ET_DYN`.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` con `importlib`,
usa solo la biblioteca estándar, no necesita busybox y acepta `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global, 60 s por defecto), `ACCEL` y
`SERIAL_LOG` (opcional). En fallo imprime las últimas 40 líneas de la consola,
termina QEMU y borra el tmpfile de variables OVMF; el éxito se anuncia como
`bash-smoke: OK`. Falla con `ENOEXEC`, `ENOENT` o marcadores ausentes si el
loader dinámico o la closure no están integrados.

`BASH` es una variable especial de bash, así que `matrix-smoke.sh` recupera el
valor exportado desde `/proc/$$/environ`; para omitir el paso se pasa en el
entorno del comando (`BASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh`).

## 23. PTY (`pty-smoke.py`)

**Qué valida.** El test e2e del Bloque 6 de F2 y se ejecuta por defecto con
`PTY=1`, después del bash. Espera `kernel> `, envía `pty` y exige `pty-ok`,
`pty: ok` y `pty: status=0` (en cualquier orden) más el prompt siguiente. El
builtin `pty` de `userland/shell.rs` hace `fork` +
`execve(59, "/bin/pty", ["pty", NULL])`; el fixture `userland/pty.rs` abre
`/dev/ptmx` con `O_RDWR`, desbloquea el esclavo con `ioctl(TIOCSPTLCK)` y
obtiene `N` con `ioctl(TIOCGPTN)`, construye `/dev/pts/<N>` en un buffer fijo y
abre el esclavo. El hijo hace `setsid`, `ioctl(slave, TIOCSCTTY, 0)`,
`dup2(slave, 0/1/2)`, cierra ambos fds y ejecuta `/usr/bin/bash` con
`["bash", "-i", NULL]` y entorno `["TERM=dumb", "PS1=pty$ ", NULL]`. El padre
cierra el esclavo, escribe `echo pty-ok\n` al maestro, refleja el transcript en
la consola y lee con `poll` (timeout acotado por intentos) hasta ver el eco de
la línea y la salida `pty-ok`; después escribe `exit\n`, cosecha con
`wait4(WNOHANG)` + `sched_yield` e imprime `pty: ok`.

**Errores.** Cualquier fallo de `open`/`ioctl` produce
`pty: fail <step> <errno>` (`open-master`, `unlock`, `ptnum`, `open-slave`,
`fork`, `setsid`, `ctty`, `dup2`, `exec`, `poll`, `read`, `wait`, `child`,
`status` o `timeout`) y sale con 1. Un `pty: fail open-master 2` se reporta
como `/dev/ptmx` ausente, un `open-slave` como `/dev/pts/N` inaccesible y un
`ptnum`/`unlock` como ioctls sin implementar.

**Preflight y variables.** Antes de arrancar, el smoke inspecciona el
`initramfs.cpio` (formato `newc`) y falla con un mensaje claro si falta
`bin/pty` o la closure de bash (`usr/bin/bash`, `lib64/ld-linux-x86-64.so.2`,
`usr/lib/libc.so.6`, `libreadline.so.8` o `libncursesw.so.6`). Reutiliza
`QemuSession`/`AnsiFilter` con `importlib`, usa solo la biblioteca estándar, no
necesita busybox y acepta `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (global,
60 s por defecto), `ACCEL` y `SERIAL_LOG` (opcional). En fallo imprime las
últimas 40 líneas de la consola, termina QEMU y borra el tmpfile de variables
OVMF; el éxito se anuncia como `pty-smoke: OK`. No debe ejecutarse contra un
kernel sin `/dev/ptmx`, `/dev/pts/N` y los ioctls del Bloque 6: falla con los
marcadores `pty: fail` anteriores.

**Limitación.** Este smoke solo valida el eco y `exit`; el job control de
`bash -i` (`SIGWINCH`, Ctrl-Z, `jobs`, `bg`, `fg`, `kill`) se prueba en
`ptyjob-smoke.py`.

## 24. Pthread (`pthread-smoke.py`)

**Qué valida.** El test e2e del Bloque 7 de F2 y se ejecuta por defecto con
`PTHREAD=1`, después del ptyjob. Espera `kernel> `, envía `pthread` y exige
`pthread: join ok`, `pthread: cond ok`, `pthread: ok` y `pthread: status=0` (en
cualquier orden) más el prompt siguiente. El builtin `pthread` de
`userland/shell.rs` hace `fork` + `execve(59, "/usr/bin/pthread", ["pthread",
NULL])`; el fixture `userland/pthread.c` se compila con `gcc`/`cc -O2 -pthread`
(dinámico glibc, interpreter `/lib64/ld-linux-x86-64.so.2`, `NEEDED libc.so.6`),
crea dos hilos que incrementan un contador con mutex 10000 veces cada uno y los
une (comprobando 20000), y valida una condición con `pthread_cond_wait`/
`pthread_cond_signal`. El padre cosecha con `wait4(WNOHANG)` + `sched_yield` e
imprime `pthread: status=<code>` (con ` raw=<status>` si el hijo muere por
señal).

**Preflight y errores.** Antes de arrancar, el smoke inspecciona el
`initramfs.cpio` (formato `newc`) y falla con un mensaje claro si faltan
`usr/bin/pthread`, `lib64/ld-linux-x86-64.so.2` o `usr/lib/libc.so.6`. Un
`pthread: fail <step>` se reporta como falta de `CLONE_THREAD`/`CLONE_VM`,
futex compartido o `exit_group`; un `pthread: exec error 2`/`8` como
fixture/libc no visible o loader sin `PT_INTERP`.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` con `importlib`,
usa solo la biblioteca estándar, no necesita busybox y acepta `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global, 60 s por defecto), `ACCEL` y
`SERIAL_LOG` (opcional). En fallo imprime las últimas 40 líneas de la consola,
termina QEMU y borra el tmpfile de variables OVMF; el éxito se anuncia como
`pthread-smoke: OK`. Si el fixture no se pudo compilar (sin `gcc`/`cc` o sin
`cache/rootfs`), la matriz omite el paso con un aviso. No debe ejecutarse contra
un kernel sin hilos reales: falla con `pthread: fail` o marcadores ausentes.

## 25. Partition (`partition-smoke.py`)

**Qué valida.** La tabla MBR/GPT, el montaje de la primera partición y los
nodos de bloque de F3.3-a. Crea dos imágenes temporales de 32 MiB: una MBR con
`sfdisk --quiet --label dos` y el script `start=2048,size=32768,type=83`, y
otra GPT con `sgdisk -o -n 1:2048:32767 -t 1:8300`. Ambas se formatean en el
mismo fichero con
`mkfs.ext4 -q -F -b 4096 -E offset=1048576 -d <root> <img> <bloques>` (sin
loop ni root; 4096 bloques en MBR y 3840 en GPT) a partir de un árbol con
`hello.txt` (`hello from partition\n`) y `subdir/`. Antes de arrancar valida la
tabla (firma `0x55AA` o `EFI PART`, tipo Linux y geometría) y el magic ext4 en
el offset de la partición.

Arranca QEMU/OVMF con `-drive if=none,id=disk,file=<img>,format=raw` y
`-device virtio-blk-pci,disable-modern=on,drive=disk`, espera `kernel> `, envía
`ls /mnt` (exige `hello.txt` y `subdir`), `cat /mnt/hello.txt` (exige
`hello from partition`) y el prompt siguiente. Si el initramfs contiene
`/bin/busybox`, conduce además la interfaz de bloque con `bb`:

- `bb stat -c %F /dev/vda1` exige `block special file`.
- `bb stat -c %t:%T /dev/vda1` solo exige `bb: status=0`; `0:0` es válido.
- `bb mkdir -p /mnt2`, `bb mount -n -t ext4 /dev/vda1 /mnt2`,
  `bb cat /mnt2/hello.txt` (exige `hello from partition`) y
  `bb umount -n /mnt2`; cada comando exige `bb: status=0`.

Sin busybox, esos checks se omiten con un aviso y los de `/mnt` siguen
corriendo. Anuncia `partition-smoke: MBR OK`, `partition-smoke: GPT OK` y
`partition-smoke: OK`. Usa un `TIMEOUT` por arranque; si se define
`SERIAL_LOG`, escribe los dos flujos en orden. Limpia siempre imágenes, árbol y
variables OVMF. Si falta `sfdisk`, `sgdisk` o `mkfs.ext4`, imprime
`partition-smoke: skipped (...)` y sale con 0.

**Estado.** El kernel debe integrar `kernel-fs::partition::read_partitions` y
montar la primera partición en `/mnt`; con busybox, además, debe exponer
`/dev/vda1` como block special file y aceptar el montaje por fuente. F3.3-a
cierra ese camino. Limitación: solo cubre una partición primaria en MBR (sin
extendidas/lógicas) y la primera entrada GPT, en lectura; los nodos de bloque
se limitan a `/dev/vda1`.

## 26. 9p (`9p-smoke.py`)

**Qué valida.** El montaje 9p read-write de F3.3-c sobre virtio-9p legacy. Crea
un share temporal con `hello.txt` (`hello from 9p\n`), `subdir/` y
`subdir/nested.txt` (`nested\n`), arranca QEMU/OVMF con
`-fsdev local,id=fsdev0,path=<share>,security_model=none` y
`-device virtio-9p-pci,fsdev=fsdev0,mount_tag=host0,disable-legacy=off,disable-modern=on`,
y espera `kernel> `.

Fase de lectura, en orden:

- `ls /host` (exige `hello.txt`).
- `cat /host/hello.txt` (exige `hello from 9p`).
- `bb stat -c %F /host/hello.txt` (exige `regular file`).
- `cat /host/subdir/nested.txt` (exige `nested`).
- `echo 9p-ok` (exige `9p-ok`).

Fase RW en ash (`bb sh`):

- `echo rw > /host/rw.txt`, `mkdir /host/rwdir`, `ln -s rw.txt /host/link`.
- `mv /host/rw.txt /host/moved.txt`: rename con `Trenameat`.
- `chmod 600 /host/moved.txt` y `touch -d @1234567890 /host/moved.txt`.
- `ln /host/moved.txt /host/hard`: hard link con el mismo inodo.
- `busybox mknod /host/fifo p`: FIFO.
- `mkdir /host/rmdir` y `rmdir /host/rmdir`.
- `echo truncated > /host/trunc.txt` y `: > /host/trunc.txt`.
- `echo gone > /host/rm.txt` y `rm /host/rm.txt`.
- `cat /host/moved.txt` (`rw`), `ls -l` (`-rw-------`) y `readlink /host/link`
  (`rw.txt`).

Al cerrar QEMU inspecciona el share en el host: `moved.txt` contiene `rw\n`,
modo `600`, mtime `1234567890`; `hard` comparte inodo y `nlink = 2`; existe la
FIFO, `rwdir`, `link -> rw.txt` y `trunc.txt` vacío; ya no existen `rw.txt`,
`rm.txt` ni `rmdir`. Así se comprueba que 9P2000.L escribió de verdad en el
export y no solo en una caché del guest.

**Requisitos.** QEMU con `virtio-9p-pci`, una ESP válida, `python3` y busybox
en el initramfs (`bb` y `bb sh`). No usa `mkfs`, loop ni root. No hace
preflight de busybox: si falta `/bin/busybox`, el smoke falla; no se omite. El
share y las variables OVMF se crean en `TMPDIR` y se borran siempre.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` con `importlib` y usa solo la biblioteca estándar. Acepta
`OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (90 s por defecto para la sesión
completa), `ACCEL` y `SERIAL_LOG` (opcional). En fallo imprime
`9p-smoke: FAILED: ...`; en éxito anuncia `9p-smoke: OK`. Se ejecuta en la
matriz con `NINEP=1` (por defecto), después de `tcp` y antes de `persist`,
`xpm`, `xpm-net` y `job`.

**Limitación.** No cubre xattrs, `mknod` de char/block/socket, `fsync` desde el
VFS ni virtio-fs; `UTIME_NOW` fija la época y los wrappers creados antes de un
rename quedan obsoletos.

## 27. XPM local (`xpm-smoke.py`)

**Qué valida.** La instalación local de `xpm` de F3.4 con un binario dinámico
real. Arranca la ESP, espera `kernel> `, ejecuta
`bb sh /usr/opt/xpm/xpm-local.sh` y exige `xpm 0.1.1`, `XPM-VERSION=0`,
`XPM-INSTALL=0`, el symlink instalado `xaudit-link -> xaudit-hello`, el payload
`payload` y el marcador final `XPM-SMOKE-DONE`.

El script versionado `userland/xpm-local.sh`, que `userland/build.sh` copia a
`/usr/opt/xpm`, exporta `LD_LIBRARY_PATH=/usr/opt/xpm/lib`, prepara la raíz
temporal `/tmp/xpmsmoke/root` y escribe la configuración con
`root_dir = /tmp/xpmsmoke/root`, `db_path`, `cache_dir`, `log_file`, `gpg_dir`,
`sig_level = "never"`, `scriptlet_mode = "skip"` y `parallel_downloads = 1`, y
ejecuta:

- `xpm --version` y comprueba `xpm 0.1.1` con estado 0 (`XPM-VERSION=0`).
- `xpm -c <config> --no-confirm --scriptlets skip install <paquete>.xp` con el
  paquete `xaudit-hello-1.0.0-1-x86_64.xp` y estado 0 (`XPM-INSTALL=0`).
- `ls -l` de los binarios instalados para validar el symlink
  `xaudit-link -> xaudit-hello`, y `cat` del payload instalado (`payload`).

El binario `xpm`, sus bibliotecas (`liblzma`, `libbz2` y `libgcc_s`) y el `.xp`
viven en el fixture externo `cache/xpm/xpm-local` (`bin/xpm`, `lib/`,
`share/*.xp`); `build.sh` los copia al initramfs en `/usr/opt/xpm`. El script
`xpm-local.sh` es parte del repo y no se toma de la cache.

**Requisitos y omisión.** Necesita busybox (`bb sh`) en la imagen. La matriz
ejecuta el paso por defecto con `XPM=1`, después de `persist` y antes de
`xpm-net`/`job`, con `ACCEL=tcg` y su `TIMEOUT`; si falta `python3` o el directorio
`cache/xpm/xpm-local`, lo omite con un aviso. El smoke individual no hace
preflight del bundle: si la imagen no lleva `/usr/opt/xpm` o `/bin/busybox`,
falla al no encontrar el script o los marcadores; no se omite. El bundle es
externo y no se versiona.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` con `importlib`, usa solo la biblioteca estándar y
limpia QEMU y el tmpfile de variables OVMF. Acepta `OVMF_CODE`, `OVMF_VARS`,
`QEMU`, `ACCEL`, `SERIAL_LOG` (opcional) y `TIMEOUT` (240 s por defecto; la
matriz le pasa su `TIMEOUT`, 60 s por defecto). En éxito anuncia
`xpm-smoke: OK`.

**Estado y límites.** La instalación local está verde tras los cambios del
kernel en el cargador high-PIE grande, `fsync`/`fdatasync`, `futimens` vía
`utimensat` con `UTIME_NULL`, los flags de `getrandom` y la corrección de la
carrera de colocación concurrente de `mmap`. No cubre `xpm-aur`, la
descarga/instalación de paquetes por HTTP, TLS ni la verificación GPG; la
sincronización y búsqueda de la base de datos HTTP se cubren aparte en
`xpm-net-smoke.py`. El paquete local y este smoke siguen verdes.

## 28. XPM net (`xpm-net-smoke.py`)

**Qué valida.** La sincronización y búsqueda de la base de datos de `xpm` por
HTTP (F3.2-a) sobre la red user-mode de QEMU y virtio-net legacy. El smoke
genera un repositorio `xaudit` a partir del paquete externo
`cache/xpm/xpm-local/share/xaudit-hello-1.0.0-1-x86_64.xp`: escribe `xaudit.db`
(tar gzip determinista con la entrada `xaudit/xaudit-hello 1.0.0-1`), copia el
`.xp` y sirve el directorio en `0.0.0.0:45680`. El host arranca QEMU con
`-netdev user,id=net0` y
`-device virtio-net-pci,netdev=net0,disable-legacy=off,disable-modern=on`; el
guest ve el host como `10.0.2.2` y usa el binario pristine
`/usr/opt/xpm/bin/xpm`.

**Inyección y ejecución.** El script versionado `userland/xpm-net.sh` se
inyecta en una copia temporal de la ESP (dentro de
`EFI/BOOT/initramfs.cpio`, en `usr/opt/xpm/xpm-net.sh`) antes de arrancar; la
ESP de `esp/` no se modifica y el temporal se borra al terminar. El guest crea
una raíz temporal en `/tmp/xpmnet`, escribe la configuración con el repositorio
`http://10.0.2.2:45680`, `sig_level = "never"`,
`database_sig_level = "never"`, `scriptlet_mode = "skip"` y
`parallel_downloads = 1`, y ejecuta:

- `xpm -Sy` y comprueba el estado 0 (`XPM-NET-SYNC=0`).
- `xpm -Ss xaudit-hello` y comprueba el estado 0 (`XPM-NET-SEARCH=0`).
- La base de datos debe listar `xaudit/xaudit-hello 1.0.0-1`; el script termina
  con `XPM-NET-SMOKE-DONE`.

El smoke exige los cuatro marcadores (`XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`,
`xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`) y anuncia
`xpm-net-smoke: OK`. Si falla, añade al diagnóstico las últimas peticiones HTTP
del servidor.

**Requisitos y omisión.** Necesita `cache/xpm/xpm-local` (el binario `xpm`, sus
bibliotecas y el `.xp`), busybox (`bb sh`) y el puerto 45680 libre. El script se
omite con código 0 si falta la cache o el fixture busybox; la matriz también lo
omite si falta `python3`. Si el fixture existe pero la imagen no lleva
`/bin/busybox`, falla al ejecutar `bb sh`. Si el puerto está ocupado, el smoke
falla antes de arrancar QEMU con un mensaje claro. `TIMEOUT` es de 240 s por
defecto; la matriz le pasa su `TIMEOUT` (60 s por defecto). Se ejecuta con
`XPMNET=1` (por defecto), después de `xpm` y antes de `job`.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` con `importlib`, usa solo la biblioteca estándar y limpia
QEMU, el servidor HTTP, la ESP temporal y las variables OVMF. Acepta
`OVMF_CODE`, `OVMF_VARS`, `QEMU`, `ACCEL`, `SERIAL_LOG` (opcional) y `TIMEOUT`.

**Estado y límites.** F3.2-a cierra solo la sincronización y búsqueda de la base
de datos por HTTP plano. La descarga e instalación de paquetes por HTTP siguen
pendientes y el camino actual falla después de extraer el paquete; no se
declaran soportadas. Tampoco hay TLS, verificación GPG (`sig_level` y
`database_sig_level` son `"never"`), `xpm-aur` ni repositorios externos. La
instalación local de `xpm` se sigue validando en `xpm-smoke.py`.

## 29. Persistencia (`persist-smoke.py`)

**Qué valida.** El overlay persistente `/persist` de F3.4 sobre legacy
virtio-9p. Crea un directorio temporal en el host con `root/{lower,upper,work}`,
lo exporta con `-fsdev local,id=fsdev0,path=<share>,security_model=none` y
`-device virtio-9p-pci,fsdev=fsdev0,mount_tag=host0,disable-legacy=off,disable-modern=on`,
y arranca la ESP dos veces contra el mismo share. El kernel monta el share en
`/host` con escritura y apila `/persist` sobre
`/host/root/{lower,upper,work}`; cada arranque debe registrar
`kernel: persist overlay ok` antes del prompt.

Primer arranque:

- `bb sh`, `echo persist-ok > /persist/file.txt`, `cat /persist/file.txt`
  (exige `persist-ok`) y `ls /persist` (exige `file.txt`).
- `exit` de ash (`bb: status=0`), `exit` de la shell
  (`kernel: userland exit status=0`) y cierre de QEMU.
- En el host, `root/upper/file.txt` debe contener `persist-ok\n` y
  `root/lower` debe seguir vacío (la escritura no toca el lower).

Segundo arranque:

- `cat /persist/file.txt` (exige `persist-ok`) y `ls /persist` (exige
  `file.txt`).
- `exit` de la shell y `kernel: userland exit status=0`.

Así se demuestra que el dato escrito en el primer arranque sobrevive al
reinicio a través de la capa superior del overlay en el share 9p.

**Requisitos y omisión.** Requiere busybox (`bb sh`). La matriz lo ejecuta por
defecto con `PERSIST=1`, después de `9p` y antes de `xpm`/`xpm-net`, con `ACCEL=tcg` y su
`TIMEOUT` por arranque; si falta `userland/build/busybox` o `python3`, lo omite
con un aviso. El smoke individual se omite con código 0 si falta el fixture
busybox; si el fixture existe pero la imagen no lleva `/bin/busybox`, falla al
no poder abrir ash.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` con `importlib`, usa solo la biblioteca estándar y
limpia QEMU, share, log serie y variables OVMF. Acepta `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `ACCEL`, `SERIAL_LOG` (opcional; acumula los dos flujos) y
`TIMEOUT` (60 s por arranque). En éxito anuncia `persist-smoke: OK`.

**Limitación.** Depende de 9p y de busybox; no cubre ext4 RW, virtio-fs ni
persistencia sobre disco local.

## 30. Screenshot (`cargo xtask screenshot`)

**Qué valida.** Arranca QEMU, hace `screendump` y verifica cuatro bandas RGB/W
con tolerancia 8. Es el gate gráfico de F0/L0.

**Requisitos.** `cargo`, QEMU/OVMF y la ESP generada en `esp/`. La matriz lo
controla con `SCREENSHOT` (`1` por defecto; `0` lo omite). Deja
`/tmp/kernel-screenshot.ppm` y `/tmp/kernel-screenshot-serial.log`; el éxito se
anuncia como `screenshot: OK`.

**Limitación.** Solo valida el framebuffer por píxeles; la inyección de input y
la comparación con referencias estables están en
[05-abi-graficos-estres.md](05-abi-graficos-estres.md).

## 31. Empaquetado de fixtures (`userland/build.sh`)

`userland/build.sh` empaqueta la closure dinámica mínima desde `cache/rootfs`
del workspace cuando existe: `usr/bin/hello-dyn`, `lib64/ld-linux-x86-64.so.2`,
`lib/ld-linux-x86-64.so.2`, `usr/lib/libc.so.6` y, si están,
`usr/lib/ld-linux-x86-64.so.2` y `usr/lib/libm.so.6`. Desde el Bloque 4 añade
la closure de bash/coreutils que exista en la cache (`usr/bin/bash`, `ls`,
`cat`, `grep`, `sort`, `wc`, `head`, `env`, `id`, `uname`, `echo`, `pwd`,
`true`, `false`, `sleep`) y las bibliotecas `libreadline.so.8`,
`libncursesw.so.6`, `libcap.so.2` y `libpcre2-8.so.0`. Usa `cp -a` para
conservar symlinks y modos, crea los directorios que falten, informa
`cache rootfs: incluida (N archivos, M de bash/coreutils)` o
`cache rootfs: no encontrada` y nunca copia el rootfs completo. Desde el
Bloque 7, si existen `gcc`/`cc` y `cache/rootfs`, compila `userland/pthread.c`
con `-O2 -pthread` en `build/pthread.elf`, lo copia a `usr/bin/pthread`, exige
que su interpreter sea `/lib64/ld-linux-x86-64.so.2` y que tenga
`NEEDED libc.so.6`, y lo exige en el cpio; sin compilador avisa
`pthread: fixture omitido (sin gcc)` y sigue. La verificación exige
`bin/filemap`, `bin/fsat`, `bin/job`, `bin/mknod`, `bin/net`, `bin/tcp`,
`bin/pty`, `bin/ptyjob` y `bin/xattrflock` siempre, añade `usr/bin/hello-dyn` y
`usr/lib/libc.so.6`
cuando la cache está presente, `usr/bin/pthread` cuando se compiló y, si la
cache trae bash, exige además `usr/bin/bash` y `usr/lib/libreadline.so.8` en el
cpio. El tamaño exacto cambia con el toolchain y los fixtures opcionales; el
límite es el heap bump de 16 MiB del stub UEFI, y busybox es el que más lo
acerca.

Si existe `build/busybox`, `build.sh` copia el binario a `bin/busybox` y crea
los symlinks relativos de `APPLETS` (36 applets), incluidos los de metadatos
`chmod`, `chown`, `readlink`, `stat` y `touch`. El kernel mantiene su propia
lista de entradas ejecutables en `/bin` (fuera de este repo), que incluye
estos applets, para que `ash` las vea con `stat`; `fsmeta-smoke.py` las
ejecuta con `bb <applet>`. Al añadir un applet hay que sincronizar `APPLETS`
en `build.sh` y la lista del kernel.

Si existe `cache/xpm/xpm-local`, `build.sh` copia `bin/xpm`, las bibliotecas
de `lib/` y el paquete `share/*.xp` a `usr/opt/xpm`, copia el script
versionado `userland/xpm-local.sh` al mismo directorio y exige
`usr/opt/xpm/bin/xpm`, `usr/opt/xpm/xpm-local.sh` y el `.xp` en el cpio. La
cache solo aporta el binario, las bibliotecas y el paquete; el script de
instalación es parte del repo. `userland/xpm-net.sh` también se versiona, pero
`build.sh` no lo empaqueta: lo inyecta `xpm-net-smoke.py` en una copia temporal
del initramfs. Si la cache no existe, el cpio sigue siendo válido, `build.sh`
avisa y la matriz omite los pasos `xpm` y `xpm-net`; el smoke individual de
`xpm` no hace preflight y falla si la imagen no lleva el bundle, y el de
`xpm-net` se omite si falta la cache o el fixture busybox.
