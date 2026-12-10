# qemu — requisitos y smokes

Smokes de arranque e integración sobre QEMU/OVMF. Todos usan la consola serie
para sincronizarse y comparten el driver `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` (importado con `importlib`, sin `pexpect`).

## Requisitos

- `qemu-system-x86_64` con máquina `q35`.
- OVMF/edk2:
  - Arch: `edk2-ovmf`; por defecto se usan
    `/usr/share/edk2/x64/OVMF_CODE.4m.fd` y `OVMF_VARS.4m.fd`.
  - Debian/Ubuntu: exporta `OVMF_CODE` y `OVMF_VARS` si están en otra ruta.
- Una ESP preparada con `EFI/BOOT/BOOTX64.EFI` e `initramfs.cpio`;
  `cargo xtask image` la genera en `esp/` en la raíz del workspace.
- `python3` para los smokes interactivos, virtio, ext4, partition, overlay,
  ash, signal, poll, preempt, fpu, high, filemap, fsmeta, fsat, xattrflock,
  mknod, net, tcp, 9p, persist, xpm, xpm-net, job, dyn, bash, pty, ptyjob y
  pthread. `matrix-smoke.sh` los omite con un aviso si falta, salvo que se haya
  pedido explícitamente el paso interactivo.
- Red user-mode de QEMU y los puertos 45678 (UDP), 45679 (TCP) y 45680 (HTTP)
  libres en el host para `net-smoke.py`, `tcp-smoke.py` y `xpm-net-smoke.py`.
  No hace falta conexión externa: QEMU asigna `10.0.2.15/24` al guest y publica
  la puerta de enlace `10.0.2.2`.
- QEMU con `virtio-9p-pci` para `9p-smoke.py` y `persist-smoke.py`; usan un
  share temporal read-write y lo verifican en el host. `persist-smoke.py` hace
  dos arranques y necesita busybox (`bb sh`); la matriz lo omite si falta el
  fixture o `python3`.
- `cache/xpm/xpm-local` (fixture externo del workspace) para `xpm-smoke.py` y
  `xpm-net-smoke.py`: aporta `bin/xpm`, las bibliotecas de `lib/` y el paquete
  `share/*.xp`; los scripts `userland/xpm-local.sh` y `userland/xpm-net.sh` sí
  están versionados. `build.sh` copia el bundle y `xpm-local.sh` a
  `/usr/opt/xpm`; `xpm-net.sh` lo inyecta su smoke en una copia temporal del
  initramfs. Ambos smokes ejecutan `bb sh`, así que necesitan busybox. Si el
  directorio no existe, `build.sh` genera el cpio sin él y la matriz omite
  `xpm` y `xpm-net`; el smoke individual de `xpm` no hace preflight y falla si
  la imagen no lleva el bundle o `/bin/busybox`, y el de `xpm-net` se omite si
  falta la cache o el fixture busybox.
- `gcc` o `cc` (opcional) para compilar el fixture C `userland/pthread.c` con
  `-O2 -pthread`; sin compilador, `build.sh` lo omite con el aviso
  `pthread: fixture omitido (sin gcc)` y la matriz omite el paso pthread.
- `cache/rootfs` (fixture del workspace, fuera de este repo) para que el cpio
  incluya `usr/bin/hello-dyn`, la closure de bash/coreutils y las bibliotecas
  del `CpioFs`; si no existe, `build.sh` genera el initramfs sin esa closure y
  `filemap` imprime `filemap: cpio skip`, que el smoke acepta. `dyn-smoke.py`,
  `bash-smoke.py` y `pty-smoke.py` son más estrictos: inspeccionan el cpio y
  fallan con un mensaje claro si faltan `usr/bin/hello-dyn`,
  `lib64/ld-linux-x86-64.so.2` o `usr/lib/libc.so.6`, o la closure de bash
  (`usr/bin/bash`, `libreadline.so.8`, `libncursesw.so.6`, `libcap.so.2`, los
  coreutils `cat`/`ls`/`head` y el intérprete). `pty-smoke.py` exige además
  `bin/pty` (lo empaqueta `build.sh` siempre) y la closure de bash para
  `bash -i`. `pthread-smoke.py` exige `usr/bin/pthread` (solo se empaqueta si
  `build.sh` encontró `gcc`/`cc` y `cache/rootfs`), el intérprete y libc.
- `e2fsprogs` (`mkfs.ext4`) para los smokes ext4 y partition; `util-linux`
  (`sfdisk`) y `gdisk` (`sgdisk`) para el smoke partition. Si falta la
  herramienta correspondiente, el paso se omite con un aviso y código 0.
- `userland/build/busybox` (fixture opcional, no versionado) para el smoke
  overlay (`bb sh`, escrituras, whiteout, hard link, rename y set/remove de
  xattrs con el applet `setfattr`), para `fsmeta` (applets `rm`, `mkdir`,
  `dd`, `ln`, `mv`, `chmod`, `chown`, `stat`, `readlink` y `touch`), para los
  checks de `/dev/vda1` de `partition` (`stat`, `mkdir`, `mount`, `cat` y
  `umount`), para `9p` (`bb` y `bb sh`) y para `xpm-net` (`bb sh`). Si falta,
  overlay se omite con un aviso y código 0, partition omite solo los checks de
  bloque, fsmeta y 9p fallan (no hacen preflight del fixture) y xpm-net se omite
  con un aviso.
- `bash`, `timeout` y `grep` para `boot-smoke.sh` y `matrix-smoke.sh`.

## Smokes

| Script | Qué prueba | Necesita busybox |
|---|---|---|
| `boot-smoke.sh` | Arranque UEFI, framebuffer, memoria, paging, ACPI/APIC, timer, procesos, `kernel> `. Acepta una ESP o una imagen. | No |
| `interactive-smoke.py` | Shell interactiva: `ls`, `cat`, `pid`, `fork`, `run`, `exit`; con `BUSYBOX=1`, `bb`, applets y `bsh`. | Opcional |
| `ash-smoke.py` | Aceptación F1/F2: ash interactiva, `ls -l`, pipes, `dd`, redirecciones, `/dev/null` y procfs. | Sí (si falta, se omite con código 0) |
| `signal-smoke.py` | `sig` (`rt_sigaction`/`rt_sigreturn`, `SIG_IGN`) y `Ctrl-C` (0x03) sobre ash. | Sí |
| `poll-smoke.py` | `poll`: bloqueo real en `poll(POLLIN, -1)` hasta que un hijo escribe, luego `epoll_create1`/`epoll_ctl`/`epoll_wait`; exige `poll ok`, `epoll ok` y `poll: status=0`. | No |
| `preempt-smoke.py` | Preempción por timer con `spin`: exige `kernel: preempt `. | No |
| `fpu-smoke.py` | Estado FPU/SSE2 por tarea con `fpu`: `fpu ok` y `fpu: status=0`. | No |
| `high-smoke.py` | Región alta de usuario (base de 64 GiB, 256 MiB) con `highmem`: `mmap`/`mprotect`/`munmap`, W^X (`EINVAL`), `EFAULT` y `SIGSEGV` en hijos; exige `highmem: ok` y `highmem: status=0`. Falla contra un kernel sin la región alta. | No |
| `filemap-smoke.py` | `mmap` file-backed con `filemap`: `/hello.txt` en tmpfs y `/usr/bin/hello-dyn` en el `CpioFs` de `/usr`; valida pins compartidos con `/proc/meminfo` y exige `filemap: share ok` cuando hay `CpioFs`. Exige `filemap: ok` y `filemap: status=0` y acepta/registra `filemap: cpio skip`. | No |
| `fsmeta-smoke.py` | Metadatos locales F3.1-a con trece comandos `bb`: symlink, hard link, rename, chmod, chown y utimensat; exige `600:1000:1000:2`, `symbolic link`, el destino `a` y `1234567890` y anuncia `fsmeta-smoke: OK`. | Sí (sin fixture falla) |
| `fsat-smoke.py` | `*at` con `dirfd` real (F3.1-b): `openat`, `newfstatat`, `mkdirat`, `symlinkat`, `readlinkat`, `linkat`, `renameat`, `fchmodat`, `fchownat`, `utimensat` y `unlinkat`; `EBADF`, `ENOTDIR` y ruta absoluta con fd inválido; exige `fsat: ok` y `fsat: status=0`. | No |
| `xattrflock-smoke.py` | xattrs y `flock` (F3.1-b): xattrs por fd y por ruta, `XATTR_CREATE`/`REPLACE`, `ENODATA`, `flock` `SH`/`EX`/`NB`/`UN`, `dup` comparte OFD y bloqueo real con `fork`+`pipe`; exige `xattrflock: ok` y `xattrflock: status=0`. | No |
| `mknod-smoke.py` | `mknod`/`mknodat` y FIFOs (F3.1-c): FIFO y regulares con `mknodat`, `mknod` absoluto, tipos con `newfstatat`, I/O no bloqueante, EOF y limpieza; exige `mknod: ok` y `mknod: status=0`. | No |
| `net-smoke.py` | UDP sobre virtio-net legacy y red user-mode (F3.2): `socket`, `bind` efímero, `getsockname`, `sendto` a `10.0.2.2:45678` y `recvfrom` bloqueante con ping/pong; exige `net: ok` y `net: status=0` y que el servidor reciba el datagrama. Requiere el puerto UDP 45678 libre. | No |
| `tcp-smoke.py` | TCP cliente sobre virtio-net legacy y red user-mode (F3.2): `socket`, `connect` a `10.0.2.2:45679` con reintento `EAGAIN`, `write`/`read` ping/pong y cierre; exige `tcp: ok` y `tcp: status=0` y que el servidor reciba el `ping`. Requiere el puerto TCP 45679 libre. | No |
| `9p-smoke.py` | 9p read-write sobre virtio-9p legacy (F3.3-c): share `host0` en `/host`, `ls`/`cat`, `subdir/nested.txt`, `bb stat -c %F` (`regular file`), fase RW (create/mkdir/symlink/hard link/FIFO/rename/chmod/truncate) y verificación del share en el host. | Sí (`bb` y `bb sh`; sin busybox falla) |
| `persist-smoke.py` | Overlay persistente `/persist` sobre 9p (F3.4): dos arranques sobre el mismo share `host0`, escritura de `/persist/file.txt`, comprobación de `root/upper/file.txt` y `root/lower` en el host y lectura tras el reinicio; exige `kernel: persist overlay ok` en ambos arranques. | Sí (`bb sh`; la matriz lo omite si falta el fixture o `python3`) |
| `xpm-smoke.py` | Instalación local de `xpm` (F3.4): `bb sh /usr/opt/xpm/xpm-local.sh`, `xpm 0.1.1`, `XPM-VERSION=0`, `XPM-INSTALL=0`, symlink `xaudit-link -> xaudit-hello`, payload `payload` y `XPM-SMOKE-DONE`. | Sí (`bb sh`); además, fixture externo `cache/xpm/xpm-local`; la matriz omite el paso si falta y el smoke individual falla sin el bundle |
| `xpm-net-smoke.py` | Sincronización y búsqueda HTTP de la base de datos de `xpm` (F3.2-a): repositorio `xaudit` generado y servido en `0.0.0.0:45680`, QEMU user-net y virtio-net legacy, `xpm -Sy`/`-Ss xaudit-hello`, `XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, `xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`; inyecta `userland/xpm-net.sh` en una ESP temporal. No descarga ni instala paquetes. | Sí (`bb sh`); además, `cache/xpm/xpm-local` y el puerto 45680 libre; la matriz y el script se omiten si falta la cache o el fixture busybox |
| `job-smoke.py` | Job control con `job`: `SIGSTOP`/`WUNTRACED`, `SIGCONT`/`WCONTINUED`, segundo stop y `SIGKILL` por grupo; exige `job: ok` y `job: status=0`. | No |
| `dyn-smoke.py` | Bloque 3: `dyn` ejecuta `/usr/bin/hello-dyn` (`ET_DYN` con `PT_INTERP` a `ld.so`); exige `hello dynamic` y `dyn: status=0` y falla con un mensaje claro si el cpio no lleva la closure dinámica. | No |
| `bash-smoke.py` | Bloque 4: `bash` ejecuta `/usr/bin/bash -c` con `echo` y un pipeline hacia `cat`; exige `bash-ok`, `pipe-ok` y `bash: status=0` y falla con un mensaje claro si el cpio no lleva bash/readline/coreutils. | No |
| `pty-smoke.py` | Bloque 6: `pty` abre `/dev/ptmx`, desbloquea el esclavo (`TIOCSPTLCK`), obtiene `N` (`TIOCGPTN`), abre `/dev/pts/<N>`, hace `setsid`/`TIOCSCTTY`/`dup2` y ejecuta `bash -i`; exige `pty-ok`, `pty: ok` y `pty: status=0` y falla claro si faltan `bin/pty`, la closure de bash o `/dev/ptmx`. | No |
| `ptyjob-smoke.py` | `ptyjob` ejecuta `bash -i` sobre el esclavo y valida `SIGWINCH` con `trap`, Ctrl-Z (`SIGTSTP`), `jobs`, `bg`, `fg`, `kill -9 %1` y `exit`; exige `ptyjob: ok` y `ptyjob: status=0` y hace preflight de `bin/ptyjob` más la closure de bash. | No |
| `pthread-smoke.py` | Bloque 7: `pthread` ejecuta `/usr/bin/pthread` (`gcc -O2 -pthread`, dinámico glibc), con dos hilos de contador y mutex, `join` y condición; exige `pthread: join ok`, `pthread: cond ok`, `pthread: ok` y `pthread: status=0`, y falla claro si faltan el fixture, libc, `ld.so` o el soporte `CLONE_THREAD`/futex. | No |
| `virtio-smoke.py` | virtio-blk legacy de lectura (disco temporal de 1 MiB) y virtio-rng. | No |
| `ext4-smoke.py` | ext4 read-only sobre virtio-blk: imagen real de 16 MiB con `mkfs.ext4 -d`, `ls /mnt`, `cat /mnt/hello.txt` y salida. | No |
| `partition-smoke.py` | MBR/GPT sobre virtio-blk: dos imágenes de 32 MiB (`sfdisk` tipo 83 en 2048/32768 y `sgdisk -n 1:2048:32767 -t 1:8300`), ext4 con `-E offset` sin loop/root, `ls /mnt`, `cat /mnt/hello.txt` y `hello from partition`; con busybox, `/dev/vda1` como block special file y montaje por fuente en `/mnt2`. | Opcional (sin busybox omite los checks de bloque) |
| `overlay-smoke.py` | Demo overlay en `/overlay`: lower `hello.txt`/`dir`, copy-up con `echo >`, `cat` del archivo nuevo, symlink/readlink/`stat %F`, copy-up de metadatos con chmod 640, chown 1000:1000 y `touch @1234567890` sobre archivo/directorio del lower, set/remove de xattr (`user.k`), hard link (`nlink` 2→1), rename de fichero con comprobación del nombre viejo, y whiteout tras `rm` (cat con ENOENT); ash y shell salen con 0. | Sí (si falta, se omite con código 0) |
| `matrix-smoke.sh` | Orquesta todos los anteriores y, opcionalmente, el screenshot. | Según el paso |

`matrix-smoke.sh` ejecuta, en este orden: boot TCG, boot KVM si `/dev/kvm` está
disponible, virtio, ext4, partition, overlay, interactivo, ash, signal, poll,
preempt, fpu, high, filemap, fsmeta, fsat, xattrflock, mknod, net, tcp, 9p,
persist, xpm, xpm-net, job, dyn, bash, pty, ptyjob, pthread y screenshot. El
paso fsmeta va después del filemap y antes de fsat: se ejecuta por defecto
(`FSMETA=1`), usa `ACCEL=tcg` y el mismo `TIMEOUT`, se omite con `FSMETA=0` o
si falta `python3`, y falla si falta el script o si la imagen no lleva los
applets de metadatos (no hace preflight de busybox). Los pasos fsat,
xattrflock, mknod, net, tcp, 9p, persist, xpm y xpm-net van entre fsmeta y job,
se ejecutan por defecto (`FSAT=1`, `XATTRFLOCK=1`, `MKNOD=1`, `NET=1`,
`TCP=1`, `NINEP=1`, `PERSIST=1`, `XPM=1`, `XPMNET=1`), usan `ACCEL=tcg` y el
mismo `TIMEOUT`, se omiten con `0` o si falta `python3`, y fallan si falta el
script o si el guest reporta `fsat: fail`/`xattrflock: fail`/`mknod: fail`/
`net: fail`/`tcp: fail`, falla la fase RW o no llegan los marcadores de 9p.
`net` y `tcp` usan virtio-net legacy y la red user-mode de QEMU; requieren los
puertos 45678/45679 libres y no necesitan busybox ni `cache/rootfs`. `xpm-net`
usa la misma red y virtio-net legacy con el puerto 45680, sirve un repositorio
`xaudit` generado, inyecta `userland/xpm-net.sh` en una ESP temporal y exige
`cache/xpm/xpm-local` y busybox; solo sincroniza y busca en la base de datos,
no descarga ni instala paquetes. `9p` usa virtio-9p legacy, no necesita
`cache/rootfs` y usa `bb`/`bb sh`, así que sin busybox falla; la fase RW se
contrasta en el share del host. `persist` usa el mismo virtio-9p legacy, hace
dos arranques, exige busybox y la matriz lo omite si falta el fixture o
`python3`. `xpm` requiere el fixture externo `cache/xpm/xpm-local`; la matriz lo
omite si falta, mientras que el smoke individual falla si la imagen no lleva el
bundle en `/usr/opt/xpm`. `xpm-net` se omite en la matriz y en el script si
falta la cache o el fixture busybox; si el puerto 45680 está ocupado, falla
antes de arrancar QEMU.
El paso partition se ejecuta por defecto (`PARTITION=1`) tras ext4, usa
`ACCEL=tcg` y el mismo `TIMEOUT` por arranque, y requiere `sfdisk`, `sgdisk`,
`mkfs.ext4` y un kernel que lea la tabla y monte la primera partición en
`/mnt`; con busybox exige además `/dev/vda1` como block special file y el
montaje por fuente en `/mnt2`, y sin busybox omite esos checks. Se omite con
`PARTITION=0` o si falta alguna herramienta, y falla si el kernel no expone
`kernel-fs::partition::read_partitions` o `/mnt`.
Los logs de boot quedan en `target/kernel-tests/`. El paso dyn se ejecuta por
defecto (`DYN=1`) y requiere el loader de `PT_INTERP` del Bloque 3; si falta,
falla con `ENOEXEC` o marcadores ausentes y se omite con `DYN=0`. El paso bash
se ejecuta por defecto (`BASH=1`), va después del dyn y requiere la closure de
bash/coreutils en la imagen y el loader dinámico integrado; se omite con
`BASH=0` (exportada en el entorno del comando, porque bash sobrescribe la
variable `BASH` con la ruta del shell) y falla con
`ENOEXEC`/`ENOENT`/marcadores ausentes si el kernel no integra el Bloque 4.
El paso pty se ejecuta por defecto (`PTY=1`), va después del bash y requiere
`/dev/ptmx`, `/dev/pts/N` y los ioctls del Bloque 6; se omite con `PTY=0` y
falla con `pty: fail open-master`/`open-slave`/`ptnum` si falta el soporte de
PTY. El paso ptyjob se ejecuta por defecto (`PTYJOB=1`) después del pty y
requiere `/dev/ptmx`, `/dev/pts/N`, `SIGTSTP`/`SIGCONT` y el control de trabajos
de `bash -i`; se omite con `PTYJOB=0` y falla con `ptyjob: fail <step>` si falta
el fixture o el soporte. El paso pthread se ejecuta por defecto (`PTHREAD=1`),
va después del ptyjob y requiere el fixture `usr/bin/pthread` en la imagen y el
soporte de hilos
del Bloque 7 (`CLONE_THREAD`/`CLONE_VM`, futex compartido y `exit_group`); se
omite con `PTHREAD=0` y, si el fixture no se compiló (sin `gcc`/`cc` o sin
`cache/rootfs`), se omite con un aviso. Si el fixture está en la imagen pero el
kernel no tiene hilos reales, falla con `pthread: fail <step>` o marcadores
ausentes.

## Uso

Desde la raíz del workspace:

```bash
cargo xtask image
bash repos/kernel-tests/qemu/matrix-smoke.sh

# Solo boot, sin screenshot
SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Smokes individuales
python3 repos/kernel-tests/qemu/interactive-smoke.py
BUSYBOX=1 python3 repos/kernel-tests/qemu/interactive-smoke.py
python3 repos/kernel-tests/qemu/ash-smoke.py
python3 repos/kernel-tests/qemu/signal-smoke.py
python3 repos/kernel-tests/qemu/poll-smoke.py
python3 repos/kernel-tests/qemu/preempt-smoke.py
python3 repos/kernel-tests/qemu/fpu-smoke.py
python3 repos/kernel-tests/qemu/high-smoke.py
python3 repos/kernel-tests/qemu/filemap-smoke.py
python3 repos/kernel-tests/qemu/fsmeta-smoke.py
python3 repos/kernel-tests/qemu/fsat-smoke.py
python3 repos/kernel-tests/qemu/xattrflock-smoke.py
python3 repos/kernel-tests/qemu/mknod-smoke.py
python3 repos/kernel-tests/qemu/net-smoke.py
python3 repos/kernel-tests/qemu/tcp-smoke.py
python3 repos/kernel-tests/qemu/9p-smoke.py
python3 repos/kernel-tests/qemu/persist-smoke.py
python3 repos/kernel-tests/qemu/xpm-smoke.py
python3 repos/kernel-tests/qemu/xpm-net-smoke.py
python3 repos/kernel-tests/qemu/job-smoke.py
python3 repos/kernel-tests/qemu/dyn-smoke.py
python3 repos/kernel-tests/qemu/bash-smoke.py
python3 repos/kernel-tests/qemu/pty-smoke.py
python3 repos/kernel-tests/qemu/ptyjob-smoke.py
python3 repos/kernel-tests/qemu/pthread-smoke.py
python3 repos/kernel-tests/qemu/virtio-smoke.py
python3 repos/kernel-tests/qemu/ext4-smoke.py
python3 repos/kernel-tests/qemu/partition-smoke.py
python3 repos/kernel-tests/qemu/overlay-smoke.py
cargo xtask screenshot
```

Desde este directorio, con una ESP concreta:

```bash
./boot-smoke.sh ../esp
bash matrix-smoke.sh ../esp
python3 interactive-smoke.py ../esp
python3 ash-smoke.py ../esp
python3 signal-smoke.py ../esp
python3 poll-smoke.py ../esp
python3 preempt-smoke.py ../esp
python3 fpu-smoke.py ../esp
python3 high-smoke.py ../esp
python3 filemap-smoke.py ../esp
python3 fsmeta-smoke.py ../esp
python3 fsat-smoke.py ../esp
python3 xattrflock-smoke.py ../esp
python3 mknod-smoke.py ../esp
python3 net-smoke.py ../esp
python3 tcp-smoke.py ../esp
python3 9p-smoke.py ../esp
python3 persist-smoke.py ../esp
python3 xpm-smoke.py ../esp
python3 xpm-net-smoke.py ../esp
python3 job-smoke.py ../esp
python3 dyn-smoke.py ../esp
python3 bash-smoke.py ../esp
python3 pty-smoke.py ../esp
python3 ptyjob-smoke.py ../esp
python3 pthread-smoke.py ../esp
python3 virtio-smoke.py ../esp
python3 ext4-smoke.py ../esp
python3 partition-smoke.py ../esp
python3 overlay-smoke.py ../esp
```

## Variables

Comunes: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (segundos, 60 por
defecto), `ACCEL` (`tcg` por defecto) y `SERIAL_LOG` (opcional; guarda la
consola cruda).

`boot-smoke.sh` añade `OVMF_VARS_TMP` y usa `SERIAL_LOG` con un valor por
defecto propio. `matrix-smoke.sh` añade `KVM`, `VIRTIO`, `EXT4`, `PARTITION`,
`OVERLAY`, `INTERACTIVE`, `ASH`, `SIGNAL`, `POLL`, `PREEMPT`, `FPU`, `HIGH`,
`FILEMAP`, `FSMETA`, `FSAT`, `XATTRFLOCK`, `MKNOD`, `NET`, `TCP`, `NINEP`,
`PERSIST`, `XPM`, `XPMNET`, `JOB`, `DYN`, `BASH`, `PTY`, `PTYJOB`, `PTHREAD` y
`SCREENSHOT`; cada uno se omite con `0`. `BASH` es una
variable especial de bash, así que el script recupera el valor exportado desde
`/proc/$$/environ`; para omitir el paso hay que pasarla en el entorno
(`BASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh`).
`job-smoke.py` no necesita fixtures opcionales: usa `/bin/job` y `/proc` ya
presentes en la imagen. `ptyjob-smoke.py` inspecciona el cpio y exige
`bin/ptyjob` y la closure de bash antes de arrancar.
`pthread-smoke.py` se omite en la matriz si no existe
`userland/build/pthread.elf` (sin `gcc`/`cc` o sin `cache/rootfs`).
`ext4-smoke.py` se omite solo si falta `mkfs.ext4` (o `python3` en la matriz).
`partition-smoke.py` se omite si falta `sfdisk`, `sgdisk` o `mkfs.ext4` (o
`python3` en la matriz); usa un `TIMEOUT` por arranque (MBR y GPT) y, si se
define `SERIAL_LOG`, escribe ambos flujos en orden.
`overlay-smoke.py` se omite si falta `userland/build/busybox` (o `python3` en la
matriz) porque necesita `bb sh`; el applet `setfattr` es necesario para el
tramo de xattrs.
`fsmeta-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 90 s por
defecto si no se define `TIMEOUT` (la matriz le pasa su valor, 60 s por
defecto) y necesita el fixture busybox con los applets de metadatos; no se
omite si falta el fixture.
`fsat-smoke.py` y `xattrflock-smoke.py` aceptan las comunes más `SERIAL_LOG`
(opcional), usan 60 s por defecto y no necesitan busybox ni `cache/rootfs`:
`build.sh` empaqueta siempre `bin/fsat` y `bin/xattrflock`.
`mknod-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 60 s por
defecto y tampoco necesita busybox ni `cache/rootfs`: `build.sh` empaqueta
siempre `bin/mknod`.
`net-smoke.py` y `tcp-smoke.py` aceptan las comunes más `SERIAL_LOG`
(opcional), usan 90 s por defecto en el script (la matriz les pasa su `TIMEOUT`,
60 s por defecto) y no necesitan busybox ni `cache/rootfs`: `build.sh` empaqueta
siempre `bin/net` y `bin/tcp`. Requieren los puertos 45678/45679 libres en el
host; si están ocupados, fallan antes de arrancar QEMU.
`9p-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 90 s por
defecto en el script (la matriz le pasa su `TIMEOUT`, 60 s por defecto), no
necesita `mkfs` ni `cache/rootfs` y no hace preflight de busybox: `bb` y
`bb sh` son obligatorios y, sin `/bin/busybox`, falla. La fase RW se verifica
en el share del host tras cerrar QEMU.
`persist-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional; acumula los
dos arranques), aplica `TIMEOUT` por arranque (60 s por defecto), se omite si
falta el fixture busybox y falla si el fixture existe pero la imagen no lleva
`/bin/busybox`.
`xpm-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 240 s por
defecto (la matriz le pasa su `TIMEOUT`, 60 s por defecto), necesita busybox
(`bb sh`) y no hace preflight del bundle: si la imagen no lleva `/usr/opt/xpm`
o `/bin/busybox`, falla; la matriz omite el paso si falta
`cache/xpm/xpm-local`.
`xpm-net-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 240 s
por defecto (la matriz le pasa su `TIMEOUT`, 60 s por defecto), necesita
`cache/xpm/xpm-local`, busybox (`bb sh`) y el puerto HTTP 45680 libre, y no
descarga ni instala paquetes: solo sincroniza y busca en la base de datos. Se
omite si falta la cache o el fixture busybox; si el puerto está ocupado, falla
antes de arrancar QEMU.
`interactive-smoke.py` añade `BUSYBOX` (`0` por defecto; `1` ejecuta la
secuencia busybox si existe el fixture).

## Artefactos

- `target/kernel-tests/boot-smoke-tcg.log` y `boot-smoke-kvm.log`.
- `target/kernel-tests/ovmf-vars-*.fd` (copias temporales de las variables).
- `/tmp/kernel-screenshot.ppm` y `/tmp/kernel-screenshot-serial.log` con
  `cargo xtask screenshot`.
- `userland/build/busybox` es el fixture opcional, no versionado.
- `userland/build/pthread.elf` es el fixture C opcional; solo existe si
  `build.sh` encontró `gcc`/`cc` y `cache/rootfs`.
- `xpm-net-smoke.py` trabaja sobre una copia temporal de la ESP en el
  directorio temporal del sistema y la borra al terminar; `esp/` no se modifica.

Para el detalle de comandos y marcadores, consulta el
[`README` del repo](../README.md), el índice
[`docs/tecnica.md`](../docs/tecnica.md) y el catálogo
[`docs/tecnica/03-smokes.md`](../docs/tecnica/03-smokes.md).
