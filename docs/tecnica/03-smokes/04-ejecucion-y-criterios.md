# 04 — ejecución y criterios

[← Índice del catálogo](../03-smokes.md) · [Anterior: almacenamiento y red](03-almacenamiento-y-red.md) · [Siguiente: matriz y variables →](../04-matriz-y-variables.md)

Guía de uso y comandos: [`qemu/README.md`](../../../qemu/README.md).

Todos los smokes Python comparten el driver `QemuSession`/`AnsiFilter` de
`interactive-smoke.py`, importado con `importlib`, y usan solo la biblioteca
estándar. Los smokes de consola aceptan las variables comunes documentadas en
[04-matriz-y-variables.md](../04-matriz-y-variables.md); los que tienen
fixture propio lo indican en su sección. La fuente de verdad de cada prueba es
su script; este catálogo resume el contrato y los marcadores.

## 1. Tabla resumen

| Smoke | Script | Variable de matriz | Qué valida | Requisitos |
|---|---|---|---|---|
| boot | `boot-smoke.sh` | `KVM`, `INITRD_MODE` (ad hoc) | Arranque UEFI: `kernel: boot ok`, `cpu ok`, `syscall ok`, framebuffer, memoria, paging, ACPI/APIC, `kernel: ap parked=` (0 con `CPUS=1`), timer, procesos, `kernel: entering userland` y prompt `kernel> `. Con `INITRD_MODE` igual a `embedded` o `file` exige el log del initramfs embebido o del fichero. | ESP o imagen (o solo KBI), OVMF, `bash`, `timeout`, `grep`. |
| KBI | `kbi-smoke.sh` (usa `build-kbi.sh` + `boot-smoke.sh`) | `KBI` en matriz | Añade `.kavrion` al PE y arranca una ESP sin `initramfs.cpio`; exige `initrd: embedded size=`, `kernel: initrd len=`, `kernel: boot ok` y `kernel> `. | `objcopy`, `objdump`, ESP/KBI, OVMF. |
| KMA-M0..M3 | `kma-smoke.py` | `KMA` (0 por defecto) | Usa `KmaManager` con los fixtures embebidos: exige `kernel: kma init=0x4b4d41`, `kernel: kma exit=ok`, `kernel: kma imports=ok`, `kernel: kma tampered=rejected` y `kernel: boot ok`; falla con `kernel: kma error`. Con `SMP=1` usa `-smp 4`. | ESP, OVMF, `python3`; fixtures dentro del kernel. |
| smp-park | `smp-park-smoke.py` | `SMP` | Gate F5/ADR-0021: `-smp 4`, `kernel: acpi madt cpus=4`, `kernel: ap parked=3`, ausencia de `ap error`/`ap timeout` y userland vivo (`ls`, `cat /hello.txt`, `exit`). | ESP, OVMF y `python3`; `CPUS` permite otro número de vCPUs. |
| fbcon | `fbcon-smoke.py` | `FBCON` | Vista previa de la consola de framebuffer F4.0: `kernel: fbcon ok`, `clear` y `echo FBCON_PROBE_12345`. | Nada; requiere ESP. |
| drm | `drm-smoke.py` | `DRM` | Registro de `/dev/dri/card0`, fixture `drm`: VERSION, dumb 256x128, `mmap` compartido con patrón, ADDFB2/SETCRTC/PAGE_FLIP y teardown; marcadores `drm: version ok`/`dumb ok`/`map ok`/`flip ok`/`ok`. | Nada; sin un dispositivo moderno se usa el backend de memoria. |
| gpu | `gpu-smoke.py` | `GPU` | Arranque con `virtio-gpu-pci,disable-legacy=on`, sondeo moderno, `kernel: virtio-gpu ok width=... height=...`, `kernel: drm backend=virtio-gpu`, `kernel: drm ok` y el mismo fixture `drm` (CREATE_DUMB/mmap/ADDFB2/SETCRTC/PAGE_FLIP/RMFB/DESTROY_DUMB) sobre el backend virtio-gpu. | ESP, OVMF, QEMU con `virtio-gpu-pci` y `python3`; si el binario no anuncia el dispositivo, el smoke se omite. |
| input | `input-smoke.py` | `INPUT` | Arranque con `virtio-keyboard-pci,disable-legacy=on` y monitor HMP, `kernel: virtio-input name=...`, fixture `input`: VERSION/GID/NAME, bitmaps `EV_SYN`/`EV_KEY`, `poll(POLLIN)` y `KEY_A` inyectado con `sendkey a`; marcadores `input: name=...`, `input: bits ok`, `input: key ok`, `input: ok` e `input: status=0`. | ESP, OVMF, QEMU con `virtio-keyboard-pci` y `python3`; sin el dispositivo el smoke se omite. |
| xhci input | `xhci-input-smoke.py` | `XHCI` | Arranque con `qemu-xhci` + `usb-kbd` (sin virtio), `kernel: virtio-input none`, `kernel: xhci ready` y el fixture `input` con `input: name=xhci-kbd`; inyecta `sendkey a` y exige `input: key ok`/`ok`/`status=0`, rechazando `kernel: xhci error`. | ESP, OVMF, QEMU con `qemu-xhci`/`usb-kbd` y `python3`; `XHCI=0` (por defecto) lo omite. |
| iommu | `iommu-smoke.py` | `IOMMU` (0 por defecto) | Arranque q35 con `-device intel-iommu`: exige `kernel: acpi tables=N dsdt=yes|no ssdt=N`, `kernel: iommu dmar units=N` con `N>0`, `kernel: iommu remap ok`, `kernel: boot ok` y prompt, sin `acpi error`/`iommu error`; segundo arranque sin IOMMU: exige el inventario ACPI y `iommu dmar none` o ausencia, sin unidades DMAR/remap. `iommu-ir-smoke.py` valida IR y dominios por BDF. | ESP, OVMF, QEMU con `intel-iommu` y `python3`; se omite con `IOMMU=0`, sin `python3` o sin el dispositivo. |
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
| high | `high-smoke.py` | `HIGH` | Región alta (base de 64 GiB, 4 GiB), W+X anónimo privado y transiciones `mprotect`, `EFAULT` y `SIGSEGV`. | Nada. |
| sandbox | `sandbox-smoke.py` | — (manual) | Namespaces de montaje, `open_tree`/`mount_setattr`, DAC, seccomp BPF, file caps, nodo AF_UNIX, tmpfs y futex timeout. | ESP, OVMF, `python3`; sin busybox. |
| filemap | `filemap-smoke.py` | `FILEMAP` | `mmap` file-backed en tmpfs (con `MAP_SHARED\|PROT_WRITE`, `msync` y `mprotect` RO->RW) y `CpioFs`; pins compartidos. | Nada obligatorio; el kernel actual monta `CpioFs` y valida `cpio ok`, pero el smoke aún acepta `filemap: cpio skip`. |
| fsmeta | `fsmeta-smoke.py` | `FSMETA` | Metadatos F3.1-a: symlink, hard link, rename, chmod, chown y utimensat con `stat`/`readlink`; mkdir en preparación y rmdir sin check explícito. | Fixture busybox con applets de metadatos; sin él falla. |
| fsat | `fsat-smoke.py` | `FSAT` | `*at` con `dirfd` real: `openat`, `newfstatat`, `mkdirat`, `symlinkat`, `readlinkat`, `linkat`, `renameat`, `fchmodat`, `fchownat`, `utimensat` y `unlinkat`; `EBADF`/`ENOTDIR` y ruta absoluta con fd inválido. | Nada; `bin/fsat` se empaqueta siempre. |
| xattrflock | `xattrflock-smoke.py` | `XATTRFLOCK` | xattrs por fd y por ruta, `XATTR_CREATE`/`REPLACE`, `ENODATA`; `flock` `SH`/`EX`/`NB`/`UN`, `dup` comparte OFD y bloqueo real con `fork`+`pipe`. | Nada; `bin/xattrflock` se empaqueta siempre. |
| mknod | `mknod-smoke.py` | `MKNOD` | `mknodat` de FIFO y regular, `mknod` absoluto, tipos con `newfstatat`, I/O no bloqueante sobre FIFO, EOF y limpieza. | Nada; `bin/mknod` se empaqueta siempre. |
| net | `net-smoke.py` | `NET` | UDP sobre virtio-net legacy y red user-mode: socket, bind efímero, `getsockname`, `sendto` a `10.0.2.2:45678` y `recvfrom` bloqueante con `ping`/`pong`; el kernel soporta `O_NONBLOCK`/`SOCK_NONBLOCK`/`MSG_DONTWAIT`, `sendmsg`/`sendmmsg`/`recvmsg` e ICMP `SOCK_DGRAM`/`SOCK_RAW` con `ping_group_range`. | Servidor UDP en `0.0.0.0:45678` y puerto libre; smoke hermético sin Internet ni DNS externo. |
| tcp | `tcp-smoke.py` | `TCP` | TCP cliente fiable sobre virtio-net legacy: `connect` a `10.0.2.2:45679` con reintento `EAGAIN`, `write`/`read` ping/pong y cierre; el kernel implementa retransmisión SYN/datos/FIN, backoff RTO, timers en `poll`, reensamblado OOO, ventana con scaling, congestión mínima, keepalive y TIME_WAIT 60 s (sin SACK, SYN cookies ni PMTU). | Servidor TCP en `0.0.0.0:45679` y puerto libre; smoke hermético sin Internet ni DNS externo. |
| dhcp | `dhcp-smoke.py` | `DHCP` | Lease del DHCP de QEMU user-mode, `/etc/resolv.conf` con `nameserver <dns>` y fallback estático con `DHCP_FALLBACK=1`; el kernel aplica renovación/rebinding T1/T2. | QEMU user-mode; `DHCP_EXPECT_IP` (10.0.2.15) y `DHCP_FALLBACK` (0/1); sin busybox. |
| e1000e | `e1000e-smoke.py` | `E1000E` (0 por defecto) | Fallback e1000e sin virtio-net: MAC/link, lease DHCP, `resolv.conf` y UDP echo; el kernel soporta virtio/e1000e/r8169 y los smokes son herméticos. | Puerto UDP 45678 libre; `DHCP_EXPECT_IP`; sin busybox. |
| tcp-server | `tcp-server-smoke.py` | `TCPSRV` | TCP servidor pasivo con `bind`/`listen`/`accept` (`Pending::NetAccept`), `hostfwd` `45682->45679` y eco `tcp-server: hello`; el fixture `tcp-server.elf` se empaqueta siempre. | Puerto TCP 45682 libre; la matriz lo omite si falta el fixture. |
| 9p | `9p-smoke.py` | `NINEP` | 9p read-write sobre virtio-9p legacy: lectura de `/host`, subdirectorio y `bb stat`; fase RW con create/mkdir/symlink/hard link/FIFO/rename/chmod/truncate y verificación del share en el host. | QEMU con `virtio-9p-pci`; busybox (`bb` y `bb sh`); sin él falla. |
| xpm | `xpm-smoke.py` | `XPM` | Instalación local de `xpm`: versión, instalación del `.xp`, symlink y payload; exige `XPM-SMOKE-DONE`. | Fixture externo `cache/xpm/xpm-local` (`bin/xpm`, `lib/`, `share/*.xp`) copiado a `/usr/opt/xpm`; busybox (`bb sh`); la matriz omite el paso si falta el fixture, el smoke individual falla sin el bundle. |
| xpm-net | `xpm-net-smoke.py` | `XPMNET` | Sincronización, búsqueda e instalación HTTP de `xpm` (F3.2-a/b): servidor local en `0.0.0.0:45680`, QEMU user-net y virtio-net legacy, `xpm -Sy`/`-Ss xaudit-hello`/instalación de `xaudit-hello`, `XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, `XPM-NET-INSTALL=0`, `XPM-NET-BIN=0`, `XPM-NET-LINK=0`, `XPM-NET-PAYLOAD=0`, `XPM-NET-DB=0`, `xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`; valida binario, symlink, payload y base de datos local; HTTP plano con `sig_level`/`database_sig_level="never"` e inyección en una ESP temporal. TLS/GPG tienen smokes propios. | Fixture externo `cache/xpm/xpm-local`, busybox (`bb sh`) y puerto 45680 libre; la matriz lo omite si falta `python3`, la cache o el fixture busybox. |
| xpm-aur | `xpm-aur-smoke.py` | `XPMAUR` | Tier 0 hermético del PIE `xpm-aur 0.1.4`: `--version`, `--help` y `XPM-AUR-VERSION=0`/`XPM-AUR-HELP=0`/`XPM-AUR-SMOKE-DONE`; sin RPC AUR ni builds. El flujo AUR real se validó en el E2E del instalador online y la integración del helper se prueba en el repo externo `xpm-aur`. | `cache/xpm/xpm-aur/bin/xpm-aur`, bibliotecas de `cache/xpm/xpm-local/lib` o `cache/xpm/bundle/lib` y busybox (`bb sh`). |
| gpg | `gpg-smoke.py` | `GPG` | Firma GPG buena y manipulada con anillo legacy; exige `Good signature`, `GPG-GOOD=0`, `GPG-BAD=0` y `GPG-SMOKE-DONE`. | `gpg` del host, `ldd`, `cache/rootfs/usr/bin/gpg` y busybox (`bb sh`). |
| tls | `tls-smoke.py` | `TLS` | TLS verificado con CA local y CA incorrecta por HTTPS en `0.0.0.0:45681`; exige `TLS-SMOKE=OK`, `TLS-SMOKE-GOOD=0`, `TLS-SMOKE-BAD-CA=0` y `TLS-SMOKE-DONE`; el mirror HTTPS externo no se ejerce en smokes herméticos. | `openssl` del host, cliente hermético, busybox (`bb sh`) y puerto 45681 libre. |
| persist | `persist-smoke.py` | `PERSIST` | Overlay persistente `/persist` sobre 9p: escritura en el primer arranque, verificación de `root/upper/file.txt` en el host y lectura en el segundo arranque. | Busybox (`bb sh`); la matriz omite el paso si falta el fixture o `python3`. |
| job | `job-smoke.py` | `JOB` | `SIGSTOP`/`SIGCONT`, `WUNTRACED`/`WCONTINUED` y `SIGKILL` por grupo. | Nada. |
| ptyjob | `ptyjob-smoke.py` | `PTYJOB` | Job control de `bash -i` sobre PTY. | `bin/ptyjob` y closure de bash. |
| dyn | `dyn-smoke.py` | `DYN` | `ET_DYN`, `PT_INTERP`, auxv y `ld.so`. | Closure dinámica de `cache/rootfs`. |
| bash | `bash-smoke.py` | `BASH` (especial) | bash y coreutils dinámicos con pipe. | Closure de bash/coreutils. |
| pty | `pty-smoke.py` | `PTY` | `/dev/ptmx`, `/dev/pts/N`, ioctls y `bash -i`. | `bin/pty` y closure de bash. |
| pthread | `pthread-smoke.py` | `PTHREAD` | Hilos, mutex, condición y futex compartido. | `gcc`/`cc` y `cache/rootfs`; si falta el fixture, se omite. |
| partition | `partition-smoke.py` | `PARTITION` | MBR/GPT, primera partición ext4 en `/mnt` y, con busybox, `/dev/vda1` como block special file y montaje por fuente en `/mnt2`. | `sfdisk`, `sgdisk` y `mkfs.ext4`; si falta alguno, se omite. Busybox es opcional. |
| screenshot | `cargo xtask screenshot` | `SCREENSHOT` | Consola monocroma con píxeles de texto (sin bandas de color). | `cargo`, QEMU/OVMF y `esp/`. |
| mesa llvmpipe | `mesa-smoke.py` | — (manual) | EGL/GLES surfaceless/pbuffer, renderer `llvmpipe`/`softpipe`, píxel de clear y `mesa-probe: OK`/`mesa-lab: OK`; pasa con 4 GiB/1024 VMAs (evidencia original con 1 GiB). | `cache/f6/arch-rootfs.img`, QEMU/OVMF, KVM recomendado; ver [`06-wayland-mesa.md`](06-wayland-mesa.md). |
| wayland genérico | `wayland-smoke.py` | — (manual) | `logind`/`seat0`, `systemd --user`, bus de usuario, `XDG_RUNTIME_DIR` tmpfs 0700, `weston --backend=headless`, `wayland-info`, `wl_shm_probe`; `WLCHK-*=ok`; pasa con `WAYLAND_SMOKE_SHIM=0`. | Imagen F6 y dispositivos virtio (desactivables); ver [`06-wayland-mesa.md`](06-wayland-mesa.md). |
| Secure Boot | `secureboot-smoke.py` | — (manual) | Rechazo del PE sin firmar; arranque del PE firmado y, con `SB_KBI=1` (por defecto) si hay herramientas, del KBI firmado; `sbverify` coherente. | OVMF Secure Boot, `openssl`, `sbsign`/`sbverify`, `virt-fw-vars` (o `SB_TOOLS_DIR`); ver [`05-red-seguridad-consola.md`](05-red-seguridad-consola.md). |
| TPM 2.0 | `tpm-smoke.py` | — (manual) | Sin regresión de arranque; ACPI TPM2 CRB por QMP; comandos TPM2 en `swtpm`; `kernel: tpm2 ready`, PCR 16 extendida, `/sys/class/tpm/tpm0` y `/dev/tpm0`. | `swtpm`, OVMF y QEMU; ver [`05-red-seguridad-consola.md`](05-red-seguridad-consola.md). |

`sandbox-smoke.py`, `mesa-smoke.py`, `wayland-smoke.py`, `secureboot-smoke.py`
y `tpm-smoke.py` **no están cableados** en `matrix-smoke.sh` ni en CI remoto
(no existe; no hay variables `MESA`/`WAYLAND`/`SECUREBOOT`/`TPM`/`SANDBOX`);
se ejecutan a mano y los de prerrequisitos externos producen `SKIP` con
código 0 (modo estricto con `*_STRICT=1`).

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
`pthread: fixture omitido (sin gcc)` y sigue. La verificación exige siempre
`init`, `bin/echo`, `bin/spin`, `bin/fpu`, `bin/sig`, `bin/polltest`,
`bin/highmem`, `bin/filemap`, `bin/job`, `bin/pty`, `bin/ptyjob`, `bin/fsat`,
`bin/xattrflock`, `bin/mknod`, `bin/sandbox`, `usr/bin/sandbox`, `bin/net`,
`bin/tcp`, `bin/tcp-server`, `bin/drm` y `bin/input`; añade `bin/compositor`
cuando hay rlib, `usr/bin/hello-dyn` y `usr/lib/libc.so.6` cuando la cache está
presente, `usr/bin/pthread` cuando se compiló, y `usr/bin/bash` y
`usr/lib/libreadline.so.8` si la cache los trae. `bin/compositor` se exige si
se compiló con `kernel-gfx`; `bin/ext4rw` se copia pero no figura en la lista
de comprobación del cpio. El tamaño exacto cambia con el toolchain y los
fixtures opcionales; el límite es el heap bump de 16 MiB del stub UEFI, y
busybox es el que más lo acerca.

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
instalación es parte del repo. `userland/xpm-net.sh`, `xpm-aur.sh`,
`gpg-smoke.sh` y `tls-smoke.sh` también se versionan, pero `build.sh` no los
empaqueta: los inyectan sus smokes en una copia temporal del initramfs. Si la
cache no existe, el cpio sigue siendo válido, `build.sh` avisa y la matriz omite
los pasos `xpm` y `xpm-net`; el smoke individual de `xpm` no hace preflight y
falla si la imagen no lleva el bundle, y el de `xpm-net` se omite si falta la
cache o el fixture busybox. `xpm-aur` tier 0 exige el PIE y bibliotecas
externas; su integración de helper se prueba en el repo externo `xpm-aur` y el
flujo AUR real se validó en el E2E del instalador online (sin smoke QEMU AUR
dedicado).
