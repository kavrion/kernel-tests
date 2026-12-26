# Matriz y variables

Orden de ejecución, variables, timeouts, logs y criterios de la matriz de
humo. El diseño de referencia está en
[`tecnica/04-matriz-y-variables.md`](tecnica/04-matriz-y-variables.md) y la
matriz F0/L0 ejecutable, en [`../ci/README.md`](../ci/README.md).

## Orden de `matrix-smoke.sh`

`qemu/matrix-smoke.sh` ejecuta el smoke con TCG y, si existe y es accesible
`/dev/kvm`, también con KVM; después corre el smoke de fbcon (`FBCON=0` lo
omite; también se omite si falta `python3` o si la entrada no es una ESP),
el smoke virtio (blk + rng)
(`VIRTIO=0` lo omite; si falta `python3` se omite con un aviso), el smoke ext4
(`EXT4=0` lo omite), el smoke ext4 RW (`EXT4RW=0` lo omite), el smoke NVMe
(`NVME=0` lo omite por defecto; con `NVME=1` exige `python3`, `mkfs.ext4` y el
dispositivo `nvme` de QEMU, y se omite si falta alguno), el smoke de inventario
ACPI/DMAR `qemu/iommu-smoke.py` (`IOMMU=0` lo omite por defecto; con `IOMMU=1`
exige `python3` y el dispositivo `intel-iommu` de QEMU, arranca dos veces —
con y sin IOMMU— y se omite si falta alguno), el smoke MBR/GPT de
particiones (`PARTITION=0` lo omite; si falta `python3`, `sfdisk`, `sgdisk` o
`mkfs.ext4` se omite con un aviso),
el smoke overlay (`OVERLAY=0` lo omite; si falta
`python3` o el fixture busybox se omite con un aviso), el smoke interactivo
(`INTERACTIVE=0` lo omite), el smoke ash (`ASH=0` lo omite; si falta
`userland/build/busybox` se omite con un mensaje), el smoke de señales y
Ctrl-C (`SIGNAL=0` lo omite; si falta `python3` se omite con un aviso), el
smoke de `poll`/`epoll` (`POLL=0` lo omite; si falta `python3` se omite con un
aviso), el smoke de preempción por timer (`PREEMPT=0` lo omite), el smoke de
estado FPU/SSE2 por tarea (`FPU=0` lo omite; si falta `python3` se omite con un
aviso), el smoke de la región alta de usuario (`HIGH=0` lo omite; si falta
`python3` se omite con un aviso), el smoke de `mmap` file-backed y `CpioFs`
(`FILEMAP=0` lo omite; si falta `python3` se omite con un aviso), el smoke de
metadatos locales `qemu/fsmeta-smoke.py` después del filemap (`FSMETA=0` lo
omite; si falta `python3` se omite con un aviso; no hace preflight de busybox:
si falta el fixture, falla), el smoke de `*at` con `dirfd` real
`qemu/fsat-smoke.py` después del fsmeta (`FSAT=0` lo omite; si falta `python3`
se omite con un aviso), el smoke de xattrs y `flock`
`qemu/xattrflock-smoke.py` después del fsat (`XATTRFLOCK=0` lo omite; si falta
`python3` se omite con un aviso), el smoke de `mknod`/FIFO
`qemu/mknod-smoke.py` después del xattrflock (`MKNOD=0` lo omite; si falta
`python3` se omite con un aviso), el smoke DHCP del arranque
`qemu/dhcp-smoke.py` después del mknod (`DHCP=0` lo omite; si falta `python3`
se omite con un aviso; `DHCP_FALLBACK=1` exige el camino estático), el smoke
UDP `qemu/net-smoke.py` después del dhcp (`NET=0` lo omite; si falta `python3`
se omite con un aviso; falla si el puerto 45678 está ocupado), el smoke TCP
`qemu/tcp-smoke.py` después del net
(`TCP=0` lo omite; si falta `python3` se omite con un aviso; falla si el puerto
45679 está ocupado), el smoke e1000e sin virtio-net
`qemu/e1000e-smoke.py` después del tcp (`E1000E=0` lo omite por defecto;
`E1000E=1` exige MAC/link/DHCP, `/etc/resolv.conf` y el UDP echo con
`-device e1000e`; si falta `python3` se omite con un aviso), el smoke del
servidor TCP pasivo
`qemu/tcp-server-smoke.py` después del tcp (`TCPSRV=0` lo omite; si falta
`python3` o el fixture `userland/build/tcp-server.elf` se omite con un aviso;
falla si el puerto 45679 está ocupado o si el guest no acepta/contesta), el
smoke 9p RW `qemu/9p-smoke.py` después del tcp-server
(`NINEP=0` lo omite; si falta `python3` se omite con un aviso; sin busybox
falla, porque la fase RW usa `bb sh`), el smoke de overlay persistente
`qemu/persist-smoke.py` después del 9p (`PERSIST=0` lo omite; si falta
`python3` o el fixture busybox se omite con un aviso), el smoke de instalación
local de xpm `qemu/xpm-smoke.py` después del persist (`XPM=0` lo omite; si
falta `python3` o `cache/xpm/xpm-local` se omite con un aviso), el smoke de
sincronización, búsqueda e instalación HTTP de xpm
`qemu/xpm-net-smoke.py` después del xpm (`XPMNET=0` lo omite; si falta
`python3`, `cache/xpm/xpm-local` o el fixture busybox se omite con un aviso;
falla si el puerto 45680 está ocupado o si faltan los marcadores), el smoke de
`xpm-aur` tier 0 `qemu/xpm-aur-smoke.py` después del xpm-net (`XPMAUR=0` lo
omite; si falta `python3`, `cache/xpm/xpm-aur/bin/xpm-aur`, las bibliotecas o
el fixture busybox se omite con un aviso), el smoke de firmas GPG
`qemu/gpg-smoke.py` (`GPG=0` lo omite; si falta `python3`, `gpg` del host,
`ldd`, `cache/rootfs/usr/bin/gpg` o el fixture busybox se omite con un aviso),
el smoke de TLS verificado `qemu/tls-smoke.py` (`TLS=0` lo omite; si falta
`python3`, `openssl` del host, cliente hermético o busybox se omite con un
aviso; falla si el puerto 45681 está ocupado), el smoke de
stop/continue `qemu/job-smoke.py`
después del tls (`JOB=0` lo omite; si falta `python3` se omite con un
aviso), el smoke dinámico
`qemu/dyn-smoke.py` (`DYN=0` lo omite; si falta `python3` se omite con un
aviso), el smoke de bash/coreutils `qemu/bash-smoke.py` después del dyn
(`BASH=0` lo omite; si falta `python3` se omite con un aviso), el smoke de PTY
`qemu/pty-smoke.py` después del bash (`PTY=0` lo omite; si falta `python3` se
omite con un aviso), el smoke de job control sobre PTY
`qemu/ptyjob-smoke.py` después del pty (`PTYJOB=0` lo omite; si falta
`python3` se omite con un aviso), el smoke de pthread
`qemu/pthread-smoke.py` después del ptyjob (`PTHREAD=0` lo omite; si falta
`python3` se omite con un aviso; si el fixture no se compiló por falta de
`gcc`/`cc` o `cache/rootfs`, se omite con un aviso) y `cargo xtask screenshot`
(`SCREENSHOT=0` lo omite). Los smokes fbcon, virtio, ext4, ext4 rw, partition,
overlay, interactivo, ash, signal, poll, preempt, fpu, high, filemap, fsmeta, fsat,
xattrflock, mknod, dhcp, net, tcp, e1000e, tcp-server, 9p, persist, xpm,
xpm-net, xpm-aur, gpg, tls, job, dyn, bash, pty, ptyjob, pthread, nvme e iommu
usan `ACCEL=tcg`; la matriz les pasa su `TIMEOUT` cuando aplica.

## Criterios de fallo

El smoke partition falla si falta
`partition-smoke.py` o si el kernel no monta la primera partición en `/mnt`; se
omite con `PARTITION=0` o si faltan `sfdisk`/`sgdisk`/`mkfs.ext4`. Con busybox
exige además `/dev/vda1` como block special file y el montaje por fuente; sin
busybox esos checks se omiten. `kernel-fs::partition::read_partitions` está
integrado y el paso está validado (F3.3-a). El
smoke 9p falla si falta `9p-smoke.py` o si el guest no ve el share en `/host`,
no escribe la fase RW o la verificación del host detecta diferencias; se omite
con `NINEP=0` o si falta `python3`. No hace preflight de busybox: `bb` y
`bb sh` son obligatorios y, sin `/bin/busybox`, el smoke falla en vez de
omitirse. El smoke persist falla si falta `persist-smoke.py`, si el guest no
registra `kernel: persist overlay ok`, si la escritura o la lectura no llegan o
si el host no ve `root/upper/file.txt`; exige `persist-smoke: OK`. El smoke xpm
falla si falta `xpm-smoke.py`, si la imagen no lleva el bundle `/usr/opt/xpm` o
si no aparecen `xpm 0.1.1`, `XPM-VERSION=0`, `XPM-INSTALL=0`, el symlink
`xaudit-link -> xaudit-hello`, el payload y `XPM-SMOKE-DONE`; exige
`xpm-smoke: OK`. El smoke xpm-net falla si falta `xpm-net-smoke.py`, si el
puerto 45680 está ocupado o si la imagen no permite ejecutar busybox; si falta
la cache o el fixture busybox, el script se omite. Exige
`XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, `XPM-NET-INSTALL=0`, `XPM-NET-BIN=0`,
`XPM-NET-LINK=0`, `XPM-NET-PAYLOAD=0`, `XPM-NET-DB=0`, la entrada
`xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`; valida el binario, el
symlink, el payload y la base de datos local, y anuncia `xpm-net-smoke: OK`.
Usa HTTP plano con `sig_level`/`database_sig_level="never"`. El smoke
`xpm-aur` exige `XPM-AUR-VERSION=0`, `XPM-AUR-HELP=0` y `XPM-AUR-SMOKE-DONE`
(sin RPC AUR; el flujo real se validó en el E2E del instalador online); `gpg`
exige `GPG-GOOD=0`, `GPG-BAD=0` y `GPG-SMOKE-DONE`; `tls` exige
`TLS-SMOKE=OK`, `TLS-SMOKE-GOOD=0`, `TLS-SMOKE-BAD-CA=0` y
`TLS-SMOKE-DONE`. El smoke mknod
falla si falta `mknod-smoke.py` o si el guest reporta `mknod: fail`; exige
`mknod: ok`, `mknod: status=0` y el prompt siguiente. El smoke dhcp falla si
falta `dhcp-smoke.py`, si no aparece `kernel: dhcp lease ip=10.0.2.15` con DNS
no vacío, si falta `/etc/resolv.conf` teniendo DNS, o si en modo fallback no
aparece `kernel: dhcp fallback static`; se omite con `DHCP=0` o si falta
`python3`. El smoke net falla si
falta `net-smoke.py`, si el puerto UDP 45678 está ocupado, si el guest no
recibe `pong` o si el servidor no recibe el datagrama; exige `net: ok`,
`net: status=0` y el prompt siguiente. El smoke tcp falla si falta
`tcp-smoke.py`, si el puerto TCP 45679 está ocupado o si el guest no completa
el `connect`/eco; exige `tcp: ok`, `tcp: status=0` y el prompt siguiente. El
smoke e1000e falla si falta `e1000e-smoke.py`, si el puerto UDP 45678 está
ocupado, si no aparece `kernel: e1000e mac=... link=up`, si se detecta
virtio-net, si no hay lease DHCP/resolv.conf o si el UDP echo no recibe
`pong`; exige `e1000e-smoke: OK`. El smoke iommu falla si falta
`iommu-smoke.py`, si QEMU no tiene `intel-iommu`, si con el dispositivo no
aparecen `kernel: acpi tables=` y `kernel: iommu dmar units=N` con `N>0`, si el
segundo arranque detecta unidades DMAR sin IOMMU, o si hay
`kernel: acpi error`/`kernel: iommu error`; exige `iommu-smoke: OK`. El smoke tcp-server falla si falta `tcp-server-smoke.py`, si el puerto TCP 45679
está ocupado o si el host no recibe `tcp-server: hello`; exige
`tcp-server: ok`, `tcp-server: status=0` y el prompt siguiente. El smoke dyn
falla si
falta `dyn-smoke.py`; exige el loader de `PT_INTERP`, el auxv y
`ld.so` integrados. El smoke bash falla si falta `bash-smoke.py` o
si la imagen no lleva la closure de bash/coreutils; con un kernel que aún no
ejecuta binarios dinámicos falla con `ENOEXEC`/marcadores ausentes. El smoke
pty falla si falta `pty-smoke.py`, si la imagen no lleva `bin/pty` o la closure
de bash, o si el kernel aún no expone `/dev/ptmx`, `/dev/pts/N` y los ioctls
del Bloque 6 (`pty: fail open-master`, `open-slave` o `ptnum`). El smoke
ptyjob falla si falta `ptyjob-smoke.py`, si el cpio no lleva `bin/ptyjob` o la
closure de bash, o si el guest reporta `ptyjob: fail <step>` (por ejemplo
`open-master 2` si falta `/dev/ptmx`). El smoke pthread falla si falta
`pthread-smoke.py`, si el fixture se compiló pero la imagen no lleva
`usr/bin/pthread`, libc o `ld.so`, o si el kernel aún no implementa
`CLONE_THREAD`/`CLONE_VM`, futex compartido y `exit_group` (el guest imprime
`pthread: fail <step>` o no llegan los marcadores); si el fixture no se pudo
compilar, la matriz lo omite con un aviso. `BASH` es una
variable especial de bash: para omitir el paso hay que exportarla en el entorno
del comando (`BASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh`), porque el
script recupera el valor original desde `/proc/$$/environ`.
La matriz F0/L0 y sus criterios están en `ci/`; no hay CI remoto y el boceto
`ci/github-actions.yml` es histórico y no está activo.

## Variables y notas por smoke

`boot-smoke.sh` acepta una ESP o una imagen de disco y usa `ACCEL=tcg` por
defecto; `matrix-smoke.sh` le pasa `ACCEL=kvm` cuando `/dev/kvm` está
disponible. Los logs de la matriz quedan en `target/kernel-tests/`.

**Nota de estado**: `matrix-smoke.sh` no define `MESA`, `WAYLAND`,
`SECUREBOOT` ni `TPM` y tampoco ejecuta `sandbox-smoke.py`; estos smokes se
lanzan a mano y no están cableados en la matriz ni en CI remoto (no existe). Los de laboratorio
usan `cache/f6/arch-rootfs.img` (Mesa/Wayland) o `cache/sb` y
`cache/tools/root` (Secure Boot/TPM). Mesa llvmpipe, Wayland genérico (con
`WAYLAND_SMOKE_SHIM=0`), `sandbox-smoke.py`, Secure Boot y TPM pasan en el
laboratorio; los detalles están en
[`tecnica/03-smokes/06-wayland-mesa.md`](tecnica/03-smokes/06-wayland-mesa.md).

Variables comunes: `OVMF_CODE`, `OVMF_VARS`, `TIMEOUT`, `QEMU`, `ACCEL` y
`SERIAL_LOG` (opcional). `boot-smoke.sh` usa además `CPUS` (1 por defecto; 4 en TCG y `4,12,16` en KVM
para `smp-park`), `SMP_MEMORY` (8G por defecto; `MEMORY` en `smp-park-smoke.py` y
`ps2-tui-smoke.py`), `OVMF_VARS_TMP`, `SERIAL_LOG` (por defecto
`/tmp/kernel-boot-smoke.log`) e `INITRD_MODE` (`embedded`/`file`; vacío por
defecto); `matrix-smoke.sh` usa `SCREENSHOT`, `FBCON`, `DRM`, `GPU`,
`COMPOSITOR`, `INPUT`, `XHCI`, `VIRTIO`, `EXT4`, `EXT4RW`, `NVME`, `IOMMU`,
`IOMMU_IR`, `AML`, `PARTITION`, `OVERLAY`, `INTERACTIVE`, `ASH`, `SIGNAL`,
`POLL`, `PREEMPT`, `FPU`, `HIGH`, `FILEMAP`, `FSMETA`, `FSAT`, `XATTRFLOCK`,
`MKNOD`, `DHCP`, `NET`, `TCP`, `E1000E`, `TCPSRV`, `NINEP`, `PERSIST`, `XPM`,
`XPMNET`, `XPMAUR`, `GPG`, `TLS`, `JOB`, `DYN`, `BASH`, `PTY`, `PTYJOB`,
`PTHREAD`, `KBI`, `KMA`, `SMP`, `KVM`, `TIMEOUT`, `QEMU`, `OVMF_CODE` y
`OVMF_VARS` (y `CARGO` para el screenshot). `DRM`, `GPU`, `COMPOSITOR`,
`INPUT`, `VIRTIO`, `EXT4`, `EXT4RW`, `PARTITION`, `OVERLAY`, `INTERACTIVE`,
`ASH`, `SIGNAL`, `POLL`, `PREEMPT`, `FPU`, `HIGH`, `FILEMAP`, `FSMETA`,
`FSAT`, `XATTRFLOCK`, `MKNOD`, `DHCP`, `NET`, `TCP`, `TCPSRV`, `NINEP`,
`PERSIST`, `XPM`, `XPMNET`, `XPMAUR`, `GPG`, `TLS`, `JOB`, `DYN`, `BASH`,
`PTY`, `PTYJOB`, `PTHREAD`, `FBCON`, `KVM`, `SMP`, `KBI`, `IOMMU_IR` y `AML`
son `1` por defecto; `XHCI`, `NVME`, `IOMMU`, `E1000E` y `KMA` son `0` por
defecto. `TIMEOUT` es el límite por sesión (60 s por defecto en la matriz).
`BASH` se recupera del entorno original porque bash la sobrescribe con la ruta
del shell.
`virtio-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional, consola serie
cruda). `ext4-smoke.py` acepta las comunes más `SERIAL_LOG` y se omite si falta
`mkfs.ext4`. `ext4-rw-smoke.py` acepta lo mismo y además `TIMEOUT` (60 s por defecto); los
checks de host con `debugfs`/`e2fsck` se omiten si faltan.
`nvme-smoke.py` acepta las comunes más `SERIAL_LOG` y `TIMEOUT` (60 s por
defecto; la matriz le pasa su `TIMEOUT`), requiere `mkfs.ext4` y se omite si
falta; los checks de host con `debugfs`/`e2fsck` se omiten si faltan. La matriz
lo ejecuta solo con `NVME=1`; el paso está integrado y validado con `NVME=1`.
`iommu-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional; el segundo
arranque se escribe en `<SERIAL_LOG>.noiommu`), usa `TIMEOUT` por arranque
(90 s por defecto), exige QEMU con `intel-iommu` y se omite si falta `python3`
o el dispositivo. La matriz lo ejecuta solo con `IOMMU=1`; `iommu-ir-smoke.py`
usa `TIMEOUT` por arranque (120 s por defecto) y valida IR y dominios por BDF.
No tocan `mkfs` ni busybox.
`partition-smoke.py` acepta las comunes más `SERIAL_LOG`
(opcional; escribe los dos arranques en orden), usa `TIMEOUT` por arranque y se
omite si falta `sfdisk`, `sgdisk` o `mkfs.ext4`.
`overlay-smoke.py` acepta las comunes más `SERIAL_LOG` y se omite si falta el
fixture `userland/build/busybox` que necesita `bb sh`.
`fsmeta-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa
`TIMEOUT` con 90 s por defecto si no se define y necesita el fixture busybox
con los applets de metadatos; no se omite si falta el fixture. La matriz le
pasa su `TIMEOUT`, 60 s por defecto.
`fsat-smoke.py` y `xattrflock-smoke.py` aceptan las comunes más `SERIAL_LOG`
(opcional), usan 60 s por defecto y no necesitan busybox ni `cache/rootfs`:
sus fixtures se empaquetan siempre como `bin/fsat` y `bin/xattrflock`.
`mknod-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 60 s por
defecto y tampoco necesita busybox ni `cache/rootfs`: `bin/mknod` se empaqueta
siempre.
`dhcp-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 90 s por
defecto (la matriz le pasa su `TIMEOUT`, 60 s por defecto), no necesita
busybox ni `cache/rootfs` y parsea la captura serie para exigir
`kernel: dhcp lease ip=10.0.2.15 ... dns=<no vacío>` y una línea `nameserver`
en `/etc/resolv.conf`. `DHCP_EXPECT_IP` cambia la IP esperada y
`DHCP_FALLBACK=1` arranca con `ipv4=off` para forzar el timeout y exigir
`kernel: dhcp fallback static`.
`net-smoke.py`, `tcp-smoke.py` y `tcp-server-smoke.py` aceptan las comunes más
`SERIAL_LOG` (opcional), usan 90 s por defecto en el script (la matriz les pasa
su `TIMEOUT`, 60 s por defecto), no necesitan busybox ni `cache/rootfs` y
empaquetan siempre `bin/net`, `bin/tcp` y `bin/tcp-server`. Requieren los
puertos UDP 45678 y TCP 45679 libres en el host y la red user-mode de QEMU con
virtio-net legacy. La matriz omite `tcp-server-smoke.py` si falta el fixture
`userland/build/tcp-server.elf`.
`9p-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 90 s por
defecto en el script (la matriz le pasa su `TIMEOUT`, 60 s por defecto), no
necesita `mkfs` ni `cache/rootfs` y usa `bb`/`bb sh`, así que sin busybox falla.
La fase RW se verifica en el host después de cerrar QEMU.
`persist-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa
`TIMEOUT` por arranque (60 s por defecto), se omite si falta el fixture busybox
y falla si el fixture existe pero la imagen no lleva `/bin/busybox`.
`xpm-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 240 s por
defecto (la matriz le pasa su `TIMEOUT`, 60 s por defecto), necesita busybox
(`bb sh`) y no hace preflight del bundle: si la imagen no lleva `/usr/opt/xpm`
o `/bin/busybox`, falla; la matriz omite el paso si falta
`cache/xpm/xpm-local`.
`xpm-net-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 240 s
por defecto (la matriz le pasa su `TIMEOUT`, 60 s por defecto), necesita
`cache/xpm/xpm-local`, busybox (`bb sh`) y el puerto 45680 libre; cubre F3.2-a/b
(sincronización, búsqueda e instalación de `xaudit-hello` por HTTP plano desde
un repositorio local en `0.0.0.0:45680`) y verifica binario, symlink, payload y
base de datos local. Usa `sig_level`/`database_sig_level="never"` y no usa TLS
ni firmas GPG (tienen smokes propios).
`xpm-aur-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 240 s
por defecto, necesita `cache/xpm/xpm-aur/bin/xpm-aur`, las bibliotecas de
`cache/xpm/xpm-local/lib` o `cache/xpm/bundle/lib` y busybox (`bb sh`), e
inyecta el PIE, sus bibliotecas y `userland/xpm-aur.sh` en una ESP temporal;
exige `xpm-aur 0.1.4`, `--help` con 0 y los marcadores `XPM-AUR-*`. Es tier 0
hermético (sin RPC AUR); la integración del helper se prueba en el repo externo
`xpm-aur` y el flujo AUR real se validó en el E2E del instalador online.
`gpg-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 180 s por
defecto, necesita `gpg` del host, `ldd`, `cache/rootfs/usr/bin/gpg` y busybox
(`bb sh`), e inyecta el binario y su closure en una ESP temporal; exige
`Good signature`, `GPG-GOOD=0`, `GPG-BAD=0` y `GPG-SMOKE-DONE`.
`tls-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 180 s por
defecto, necesita `openssl` del host, busybox (`bb sh`), el puerto 45681 libre
y un cliente hermético (`openssl`/`gnutls-cli`/`python3` de `cache/rootfs` o
cliente C contra OpenSSL); exige `TLS-SMOKE=OK`, `TLS-SMOKE-GOOD=0`,
`TLS-SMOKE-BAD-CA=0` y `TLS-SMOKE-DONE`, con preflight en `127.0.0.1`.
`interactive-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional, consola
serie cruda) y `BUSYBOX` (0 por defecto; 1 ejecuta la secuencia busybox si
existe `userland/build/busybox`). `ash-smoke.py` acepta las comunes más
`SERIAL_LOG` (opcional) y usa `userland/build/busybox` como fixture opcional.
`signal-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional) y necesita
busybox (`bb sh`) en la imagen. `poll-smoke.py` acepta las comunes más
`SERIAL_LOG` (opcional) y no necesita busybox; el kernel cubre `EPOLLET` y
`EPOLLONESHOT` por registro, mientras que `epoll_create`, `EPOLLEXCLUSIVE` y el
anidamiento siguen pendientes. `preempt-smoke.py` acepta las comunes más
`SERIAL_LOG` (opcional) y no necesita busybox. `fpu-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional) y
tampoco necesita busybox. `high-smoke.py` acepta las comunes más `SERIAL_LOG`
(opcional) y no necesita busybox. `filemap-smoke.py` acepta las comunes más
`SERIAL_LOG` (opcional), no necesita busybox, exige `filemap: shared rw ok`,
`filemap: ok` y `filemap: status=0`, acepta `filemap: cpio skip` cuando el
kernel no expone aún el `CpioFs` en `/usr` y exige `filemap: share ok` si
aparece `filemap: cpio ok`. `job-smoke.py` acepta las
comunes más `SERIAL_LOG` (opcional), no necesita busybox y exige `job: ok` y
`job: status=0`. `dyn-smoke.py` acepta las
comunes más `SERIAL_LOG` (opcional), no necesita busybox y falla con un mensaje
claro si la imagen no contiene `usr/bin/hello-dyn`, `lib64/ld-linux-x86-64.so.2`
o `usr/lib/libc.so.6`. `bash-smoke.py` acepta las comunes más `SERIAL_LOG`
(opcional), no necesita busybox y falla con un mensaje claro si la imagen no
contiene la closure de bash/coreutils (`usr/bin/bash`, `libreadline.so.8`,
`libncursesw.so.6`, `libcap.so.2`, `libc.so.6`, el intérprete y los coreutils
`cat`/`ls`/`head`). `pty-smoke.py` acepta las comunes más `SERIAL_LOG`
(opcional), no necesita busybox y falla con un mensaje claro si la imagen no
contiene `bin/pty` o la closure de bash, o si el guest reporta
`pty: fail open-master`/`open-slave`/`ptnum`. `ptyjob-smoke.py` acepta las
comunes más `SERIAL_LOG` (opcional), no necesita busybox y hace preflight de
`bin/ptyjob` y la closure de bash en el cpio. `pthread-smoke.py` acepta las
comunes más `SERIAL_LOG` (opcional), no necesita busybox y falla con un mensaje
claro si el cpio no contiene `usr/bin/pthread`, `lib64/ld-linux-x86-64.so.2` o
`usr/lib/libc.so.6`, o si el guest reporta `pthread: fail <step>`; el fixture
solo existe si `build.sh` encontró `gcc`/`cc` y `cache/rootfs`. Por defecto se
usan `/usr/share/edk2/x64/OVMF_*.4m.fd`, `qemu-system-x86_64`, `ACCEL=tcg` y 60
segundos.

## Detalle de ejecución de la matriz

`matrix-smoke.sh` ejecuta el smoke virtio tras los boot smoke y antes del
interactivo, con `ACCEL=tcg` y el mismo `TIMEOUT`; `VIRTIO=0` lo omite y, si
falta `python3`, se omite con un aviso. Tras el ext4 y antes del overlay
ejecuta `partition-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT` por arranque;
`PARTITION=0` lo omite, igual que si falta `python3`, `sfdisk`, `sgdisk` o
`mkfs.ext4`. Con busybox exige además `/dev/vda1` como block special file y el
montaje por fuente en `/mnt2`; sin busybox esos checks se omiten con un aviso.
Después del partition ejecuta
`overlay-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `OVERLAY=0` lo omite,
igual que si falta `python3` o el fixture busybox. El smoke interactivo usa
`ACCEL=tcg` y el mismo `TIMEOUT` que los boot smoke. Si `python3` no existe, lo
omite con un aviso para no romper la matriz; si `INTERACTIVE=1` se definió
explícitamente, falla. El smoke ash se ejecuta después del interactivo con
`ACCEL=tcg` y el mismo `TIMEOUT`; `ASH=0` lo omite y, si falta el fixture
busybox, se omite con un mensaje. Después del ash y antes de preempt se ejecuta
`signal-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `SIGNAL=0` lo omite y,
si falta `python3`, se omite con un aviso. Después del signal y antes de
preempt se ejecuta `poll-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`;
`POLL=0` lo omite y, si falta `python3`, se omite con un aviso. Después del
poll se ejecuta `preempt-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`;
`PREEMPT=0` lo omite y, si falta `python3`, se omite con un aviso. Tras preempt
y antes del screenshot se ejecuta `fpu-smoke.py` con
`ACCEL=tcg` y el mismo `TIMEOUT`; `FPU=0` lo omite con un mensaje y, si falta
`python3`, se omite con un aviso. Después del fpu y antes del screenshot se
ejecuta `high-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `HIGH=0` lo
omite con un mensaje y, si falta `python3`, se omite con un aviso. El smoke
falla si falta `high-smoke.py`, porque la imagen ya incluye el fixture
`/bin/highmem`. Después del high y antes del screenshot se ejecuta
`filemap-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `FILEMAP=0` lo omite
con un mensaje y, si falta `python3`, se omite con un aviso. El smoke falla si
falta `filemap-smoke.py`, porque la imagen ya incluye el fixture
`/bin/filemap`; `filemap: cpio skip` se registra pero no hace fallar el paso.
Después del filemap y antes del fsat se ejecuta `fsmeta-smoke.py` con
`ACCEL=tcg` y el mismo `TIMEOUT`; `FSMETA=0` lo omite con un mensaje y, si
falta `python3`, se omite con un aviso. No hace preflight del fixture busybox:
si la imagen no lleva los applets de metadatos, falla con `fsmeta-smoke:
FAILED: missing ...` en lugar de omitirse. Exige `600:1000:1000:2`,
`symbolic link`, el destino `a` y `1234567890`, y anuncia `fsmeta-smoke: OK`.
Después del fsmeta y antes de xattrflock se ejecuta `fsat-smoke.py` con `ACCEL=tcg` y
el mismo `TIMEOUT`; `FSAT=0` lo omite con un mensaje y, si falta `python3`, se
omite con un aviso. El smoke falla si falta `fsat-smoke.py` o si el guest
reporta `fsat: fail`; exige `fsat: ok`, `fsat: status=0` y el prompt siguiente.
Después del fsat y antes del job se ejecuta `xattrflock-smoke.py` con
`ACCEL=tcg` y el mismo `TIMEOUT`; `XATTRFLOCK=0` lo omite con un mensaje y, si
falta `python3`, se omite con un aviso. El smoke falla si falta
`xattrflock-smoke.py` o si el guest reporta `xattrflock: fail`; exige
`xattrflock: ok`, `xattrflock: status=0` y el prompt siguiente.
Después del xattrflock y antes del job se ejecuta `mknod-smoke.py` con
`ACCEL=tcg` y el mismo `TIMEOUT`; `MKNOD=0` lo omite con un mensaje y, si falta
`python3`, se omite con un aviso. El smoke falla si falta `mknod-smoke.py` o si
el guest reporta `mknod: fail`; exige `mknod: ok`, `mknod: status=0` y el
prompt siguiente.
Después del mknod y antes del job se ejecuta `net-smoke.py` con `ACCEL=tcg` y el
mismo `TIMEOUT`; `NET=0` lo omite con un mensaje y, si falta `python3`, se omite
con un aviso. El smoke falla si falta `net-smoke.py`, si el puerto UDP 45678
está ocupado o si el guest no recibe `pong`; exige `net: ok`, `net: status=0` y
el prompt siguiente. Después del net y antes del job se ejecuta
`tcp-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `TCP=0` lo omite con un
mensaje y, si falta `python3`, se omite con un aviso. El smoke falla si falta
`tcp-smoke.py`, si el puerto TCP 45679 está ocupado o si el guest no completa
`connect`/eco; exige `tcp: ok`, `tcp: status=0` y el prompt siguiente. Después
del tcp y antes del job se ejecuta `tcp-server-smoke.py` con `ACCEL=tcg` y el
mismo `TIMEOUT`; `TCPSRV=0` lo omite con un mensaje y, si falta `python3` o el
fixture `userland/build/tcp-server.elf`, se omite con un aviso. El smoke falla
si falta `tcp-server-smoke.py`, si el puerto TCP 45679 está ocupado o si el
host no recibe `tcp-server: hello`; exige `tcp-server: ok`,
`tcp-server: status=0` y el prompt siguiente.
Después del tcp-server y antes del job se ejecuta `9p-smoke.py` con `ACCEL=tcg` y el
mismo `TIMEOUT`; `NINEP=0` lo omite con un mensaje y, si falta `python3`, se
omite con un aviso. El smoke falla si falta `9p-smoke.py`, si el guest no ve
`/host`, si falla la fase RW o si falta busybox (`bb`/`bb sh`); exige
`hello.txt`, `hello from 9p`, `regular file`, `nested`, `9p-ok` y la
verificación del share en el host (contenido `rw`, modo `600`, mtime
`1234567890`, `nlink = 2` y ausencia de nombres viejos).
Después del 9p se ejecuta `persist-smoke.py` con `ACCEL=tcg` y el mismo
`TIMEOUT` por arranque; `PERSIST=0` lo omite con un mensaje y, si falta
`python3` o el fixture busybox, se omite con un aviso. Exige
`kernel: persist overlay ok` en ambos arranques, la escritura y lectura de
`/persist/file.txt` y la verificación de `root/upper/file.txt` en el host.
Después del persist se ejecuta `xpm-smoke.py` con `ACCEL=tcg` y el mismo
`TIMEOUT`; `XPM=0` lo omite con un mensaje y, si falta `python3` o
`cache/xpm/xpm-local`, se omite con un aviso. Exige `xpm 0.1.1`,
`XPM-VERSION=0`, `XPM-INSTALL=0`, el symlink `xaudit-link -> xaudit-hello`, el
payload y `XPM-SMOKE-DONE`.
Después del xpm se ejecuta `xpm-net-smoke.py` con `ACCEL=tcg` y el mismo
`TIMEOUT`; `XPMNET=0` lo omite con un mensaje y, si falta `python3`,
`cache/xpm/xpm-local` o el fixture busybox, se omite con un aviso. Exige
`XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, `XPM-NET-INSTALL=0`, `XPM-NET-BIN=0`,
`XPM-NET-LINK=0`, `XPM-NET-PAYLOAD=0`, `XPM-NET-DB=0`, la entrada
`xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`; instala por HTTP plano
desde un repositorio local con `sig_level`/`database_sig_level="never"` y falla
si el puerto 45680 está ocupado.
Después del xpm-net se ejecutan `xpm-aur-smoke.py`, `gpg-smoke.py` y
`tls-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `XPMAUR=0`/`GPG=0`/`TLS=0`
los omiten y se omiten con aviso si faltan sus prerrequisitos. `xpm-aur` exige
`XPM-AUR-VERSION=0`, `XPM-AUR-HELP=0` y `XPM-AUR-SMOKE-DONE`; `gpg` exige
`GPG-GOOD=0`, `GPG-BAD=0` y `GPG-SMOKE-DONE`; `tls` exige `TLS-SMOKE=OK`,
`TLS-SMOKE-GOOD=0`, `TLS-SMOKE-BAD-CA=0` y `TLS-SMOKE-DONE`.
Después del tls se ejecuta `job-smoke.py` con
`ACCEL=tcg` y el mismo `TIMEOUT`; `JOB=0` lo omite con un mensaje y, si falta
`python3`, se omite con un aviso. El smoke falla si falta `job-smoke.py` y
exige `job: ok`, `job: status=0` y el prompt siguiente. Después del job y antes
del screenshot se ejecuta `dyn-smoke.py` con
`ACCEL=tcg` y el mismo `TIMEOUT`; `DYN=0` lo omite con un mensaje y, si falta
`python3`, se omite con un aviso. El smoke falla si falta `dyn-smoke.py` y
exige `hello dynamic` y `dyn: status=0`; con un kernel sin `PT_INTERP` falla con
`ENOEXEC` o marcadores ausentes. Después del dyn y antes del screenshot se
ejecuta `bash-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `BASH=0` lo omite
con un mensaje y, si falta `python3`, se omite con un aviso. El smoke falla si
falta `bash-smoke.py` y exige `bash-ok`, `pipe-ok` y `bash: status=0`; sin
loader dinámico o sin la closure falla con `ENOEXEC`, `ENOENT` o marcadores
ausentes.
Después del bash y antes del screenshot se ejecuta `pty-smoke.py` con
`ACCEL=tcg` y el mismo `TIMEOUT`; `PTY=0` lo omite con un mensaje y, si falta
`python3`, se omite con un aviso. El smoke falla si falta `pty-smoke.py`, si la
imagen no lleva `bin/pty` o la closure de bash, o si el kernel no expone
`/dev/ptmx`, `/dev/pts/N` y los ioctls `TIOCSPTLCK`/`TIOCGPTN`/`TIOCSCTTY`;
exige `pty-ok`, `pty: ok`, `pty: status=0` y el prompt siguiente.
Después del pty y antes del screenshot se ejecuta `ptyjob-smoke.py` con
`ACCEL=tcg` y el mismo `TIMEOUT`; `PTYJOB=0` lo omite con un mensaje y, si
falta `python3`, se omite con un aviso. El smoke falla si falta
`ptyjob-smoke.py`, si el cpio no lleva `bin/ptyjob` o la closure de bash, o si
el guest reporta `ptyjob: fail <step>`; exige `ptyjob: ok`,
`ptyjob: status=0` y el prompt siguiente. Después del ptyjob y antes del
screenshot se ejecuta `pthread-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`;
`PTHREAD=0` lo omite
con un mensaje, si falta `python3` se omite con un aviso y, si no existe
`userland/build/pthread.elf` (build sin `gcc`/`cc` o sin `cache/rootfs`), se
omite con un aviso. El smoke falla si falta `pthread-smoke.py`, si la imagen no
lleva `usr/bin/pthread`, libc o `ld.so`, o si el kernel no implementa
`CLONE_THREAD`/`CLONE_VM`, futex compartido y `exit_group`; exige
`pthread: join ok`, `pthread: cond ok`, `pthread: ok`, `pthread: status=0` y el
prompt siguiente.

La matriz F0/L0 y la validación local se detallan en
[`operacion-y-reglas.md`](operacion-y-reglas.md#validación-local) y en
[`../ci/README.md`](../ci/README.md). No hay CI remoto.


## Variables de los smokes F6/systemd

| Variable | Efecto |
|---|---|
| `F6_SYSTEMD=1` | Arranca `/usr/lib/systemd/systemd` como PID 1 con el laboratorio de `cache/f6` (montajes, contenedor docker y shim). |
| `F6_SYSTEMD_NOCONTAINER=1` | Mantiene los pre-montajes pero ejecuta systemd sin `container=docker`; implica `F6_SYSTEMD=1`. |
| `F6_SYSTEMD_RAW=1` | Ejecuta systemd sin los montajes ni el entorno de laboratorio; tiene prioridad sobre `F6_SYSTEMD_NOCONTAINER`. |
| `F6_SYSTEMD_TERM` | Valor de `TERM` del entorno de laboratorio (`dumb` por defecto). |
| `F6_SYSTEMD_SHIM` | `0` (por defecto) ejecuta sin shim; `1` precarga el shim legado `/usr/local/lib/f6-sysconf.so`. |
| `F6_SYSTEMD_XTGETTCAP` | `auto` (por defecto) responde las consultas XTGETTCAP y CSI 18 de tamaño en los modos RAW/NOCONTAINER o con `TERM` distinto de `dumb`; `1` fuerza y `0` desactiva. |
| `F6_SYSTEMD_MARKER` | Marcador de éxito (por defecto `Startup finished in`). |
| `F6_SYSTEMD_LOG_LEVEL` | Nivel de log de systemd (`info` por defecto; `debug` para diagnosticar). |
| `F6_STRESS=1` | Ejecuta `/usr/local/bin/f6-stress.sh` tras el chroot; `F6_STRESS_ROUNDS` fija las rondas (20 por defecto). |
| `F6_DIRECT=1` | Ejecuta el comando directo de laboratorio en el chroot. |
| `ROOTFS_IMG` | Ruta alternativa del rootfs F6 (`cache/f6/arch-rootfs.img` por defecto). |
| `ROOTFS_BUS` | `virtio` (por defecto) o `nvme` para el disco del rootfs. |
| `QEMU_EXTRA_ARGS` | Argumentos extra de QEMU separados con `shlex` (por ejemplo `-nic none` o `-gdb tcp::1234`). |

`F6_SYSTEMD_NOCONTAINER=1` alcanza `Multi-User System` con `Detected
virtualization kvm` y `Startup finished in ...`. El arranque de systemd como
host reescribe `TERM` y consulta al terminal el nombre (XTGETTCAP) y el tamaño
(CSI 18 t); el smoke responde ambas consultas por la entrada serie. Sin esa
respuesta, el `ppoll` de espera no expira y systemd se queda tras
`ProtectSystem=auto selected`.

El login serie está verificado con sonda el 2026-12-14:
`serial-getty@ttyS0` autologin root, shell interactiva, `id -u=0` y
`F6-LOGIN-OK`. El mapa del rootfs/PAM/NSS, la cobertura y los comandos exactos
están en [`login-serie.md`](login-serie.md).

La condición que habilita las unidades
`.device` en systemd 262 es `udev_available()` (`path_is_read_only_fs("/sys/")
<= 0`): con `sysfs` montado respetando los flags del llamante, `fstatfs("/sys")`
no publica `ST_RDONLY`, `dev-ttyS0.device` deja de ser `unsupported` y
`systemd-udevd-kernel.socket` supera `ConditionPathIsReadWrite=/sys`.
`path_is_mount_point("/sys")` usa `statx(..., STATX_ATTR_MOUNT_ROOT)` y el
kernel marca el atributo en el objetivo del montaje; no requiere ningún nodo
nuevo en sysfs. Todo eso vive fuera de `kernel-fs`.

`kernel-fs` aporta la parte del árbol que udev consume: `/sys/dev/{char,block}`
como mapa inverso, `/sys/class/<class>/<device>` como symlink relativo a
`/sys/devices/virtual/<class>/<device>` (libudev canonicaliza igual la
enumeración y el `DEVPATH` del replay, sin padres falsos), los atributos `dev`,
`uevent` y `subsystem` de los cinco tty del replay (`console`, `ptmx`, `tty`,
`tty1`, `ttyS0`)/block/net/input y `uevent` `0644` escribible. El `DEVPATH`
`/devices/virtual/tty/ttyS0` coincide con el directorio canónico
`/sys/devices/virtual/tty/ttyS0` y con el destino de `/sys/class/tty/ttyS0` y
`/sys/dev/char/4:64`. La escritura valida acciones (`add`, `remove`, `change`,
`move`, `online`, `offline`, `bind`, `unbind`), UUID y argumentos opcionales,
acepta `truncate` como kernfs y llama al hook `set_uevent_hook` con
`Uevent { action, devpath, subsystem, devname, major, minor, uuid }`; el resto
de atributos y mutaciones devuelve `EROFS` o `EINVAL`. `ttyS0` virtual no
publica `device` ni `driver`, igual que en Linux, así que la regla que degrada
`SYSTEMD_READY` (`DRIVERS=="serial8250"`) no aplica. Los tests host de
`kernel-fs` cubren árbol, symlinks, los cinco tty del replay, `uevent` y hook,
`EROFS` e inodos únicos.

Estado actual de udev/device units: el grupo netlink 2 y unicast, la entrega de
`SCM_CREDENTIALS`, el registro del hook de `uevent`, `NETLINK_GENERIC`, la API
nueva de montaje (`fsopen`/`fsconfig`/`fsmount`/`move_mount`),
`prctl(PR_CAP_AMBIENT, ...)`, `clone3` y la inicialización del TTY/permisos
están implementados y validados. `dev-ttyS0.device`, udev y
`serial-getty@ttyS0.service` activan correctamente; `devtmpfs` implementa
`set_owner`/`set_mode`, y `PR_GET_DUMPABLE`, `getpriority`/`setpriority`,
`alarm`/`setitimer`, `vhangup` y `keyctl` básico/no-op están implementados.
Solo queda como opcional la verificación de `NETLINK_AUDIT` y un smoke
permanente de login.

El monitor de udev no queda en `MONITOR_GROUP_NONE`: `format_mountinfo`
en `kernel/src/proc_backend.rs` publica como primer campo el mismo
`MountPoint::id()` que `statx(STATX_MNT_ID)` de `/dev` y respeta la visibilidad
de `mount_table`/`mount_table_try`; los tests host comparan el ID de
`mountinfo` con el lookup de montaje de `statx` (`covering_mount`/
`mount_id_for_path`) para el mismo path y para el caso de `chroot`.
`dev_is_devtmpfs()` encuentra `/dev` en `/proc/self/mountinfo` con el ID
correcto tras remontar `/mnt`.

Comprobaciones de regresión del device unit (validadas con el login serie):

1. `systemd-udevd-kernel.socket` y `systemd-udevd.service` quedan activos y
   `systemctl status dev-ttyS0.device` no muestra `unsupported`.
2. `udevadm info -a /sys/class/tty/ttyS0` lee `dev`, `uevent` y `subsystem`;
   `udevadm info /dev/ttyS0` resuelve `/sys/dev/char/4:64` sin `ENOENT`;
   `udevadm trigger --type=all --action=add` no devuelve `EROFS`.
3. `udevadm monitor` muestra el `add` de `ttyS0`;
   `systemctl show -p ActiveState dev-ttyS0.device` pasa a `active` y
   `serial-getty@ttyS0.service` arranca el login con autologin root.
4. En el log no aparecen `[UNSUPP] Starting of /dev/ttyS0 unsupported` ni
   `ConditionPathIsReadWrite=/sys failed`.
