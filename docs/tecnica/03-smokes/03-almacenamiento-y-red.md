# 03 — almacenamiento, metadatos y red

[← Índice del catálogo](../03-smokes.md) · [Anterior: gráficos](02-graficos.md) · [Siguiente: ejecución y criterios →](04-ejecucion-y-criterios.md)

Guía de uso: [`docs/smokes-almacenamiento-y-red.md`](../../smokes-almacenamiento-y-red.md) · Requisitos y comandos: [`qemu/README.md`](../../../qemu/README.md).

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

## 4c. NVMe (`nvme-smoke.py`)

Arranca la ESP con QEMU/OVMF y una imagen ext4 real de 16 MiB (`hello.txt`,
`subdir/`) adjuntada como namespace NVMe
(`-drive if=none,id=nvmeblk,...` + `-device nvme,serial=deadbeef,drive=nvmeblk`).
Antes del prompt exige `kernel: nvme ready`, `kernel: nvme capacity=` y
`kernel: nvme block devices nvme0n1`; después usa los builtins del shell:
`mount /dev/nvme0n1 /mnt ext4` (`mount: status=0`), `ls /mnt` (`hello.txt`,
`subdir`), `cat /mnt/hello.txt` (`hello from ext4`), `write
/mnt/nvme-smoke.txt nvme smoke write` (`write: status=0`), `sync`
(`sync: status=0`), `umount /mnt` (`umount: status=0`) y `exit`. Al cerrar
QEMU, `debugfs` exige el contenido exacto de `/nvme-smoke.txt` y
`/hello.txt`, y `e2fsck -fn` exige el filesystem limpio. Se omite si falta
`mkfs.ext4`; la matriz lo ejecuta solo con `NVME=1` (apagado por defecto) y
también comprueba que QEMU anuncia el dispositivo `nvme`.

**Estado.** `kernel::nvme` (clase PCI `01:08:02`, BAR0 MMIO, admin/I/O queues,
Identify, PRP, polling y `/dev/nvme0n1`) está integrado y el shell expone
`mount`, `umount`, `sync` y `write`; el smoke está validado con `NVME=1`.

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
xattrs. Quedan fuera nodos de carácter/bloque/socket,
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

**Limitaciones y deuda.** La red user-mode es local y los smokes son
herméticos: usan `10.0.2.15/24`, puerta de enlace `10.0.2.2` y DNS
`10.0.2.3`, sin Internet ni DNS externo (el DNS externo no es verificable en el
host). El kernel soporta `O_NONBLOCK`/`SOCK_NONBLOCK`/`MSG_DONTWAIT`,
`sendmsg`/`sendmmsg`/`recvmsg`, ICMP `SOCK_DGRAM`/`SOCK_RAW` con
`ping_group_range`, DHCP con renovación/rebinding T1/T2, `listen`/`accept`/
`accept4` con `Pending::NetAccept` y TCP fiable con retransmisión SYN/datos/FIN,
backoff RTO, timers en `poll`, reensamblado OOO, ventana del peer con scaling,
congestión mínima, keepalive y TIME_WAIT 60 s (sin SACK, SYN cookies ni PMTU).
Los smokes cubren UDP, TCP cliente y servidor pasivo y requieren los puertos
libres en el host; quedan fuera IPv6, offloads/VLAN/jumbo/varias colas, NICs
más allá de virtio/e1000e/r8169 y cobertura incompleta de errores ICMP.

## 18bis. e1000e (`e1000e-smoke.py`)

**Qué valida.** El fallback Intel 82574L (F5) sin virtio-net. Arranca la ESP con
`-netdev user,id=n0 -device e1000e,netdev=n0` y exige
`kernel: virtio-net none`, `kernel: e1000e mac=<mac> link=up`,
`kernel: net device=e1000e`, el lease `kernel: dhcp lease ip=10.0.2.15 ...`,
`cat /etc/resolv.conf` con `nameserver <dns>` y el UDP echo del builtin `net`
(`net: ok`/`net: status=0`, servidor en `0.0.0.0:45678`). Rechaza
`kernel: e1000e none/error`, un link distinto de `up` o cualquier MAC virtio.

**Requisitos.** `python3`, QEMU/OVMF, una ESP con `bin/net` y el dispositivo
`e1000e` de QEMU (incluido en la build estándar), la red user-mode y el puerto
UDP 45678 libre. No necesita busybox ni `cache/rootfs`.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` con `importlib` y
solo la biblioteca estándar. Acepta `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT`
(90 s por defecto), `ACCEL`, `SERIAL_LOG` y `DHCP_EXPECT_IP` (por defecto
`10.0.2.15`). En éxito imprime `e1000e-smoke: OK`. La matriz lo activa con
`E1000E=1` (por defecto 0 para no alargar la matriz).

**Contrato del adaptador.** `kernel/src/e1000e.rs` enumera
`8086:10d3/10f6/150c`, activa `COMMAND.MEMORY|BUS_MASTER`, mapea BAR0 (128 KiB
en QEMU) con `ActivePageTablesMapper`/`MmioRegion`, reserva un `DmaBuffer` de 17
frames y publica `E1000eNet` (`eth0`) sobre `NetStack<Nic>`. Usa MSI-X (vector
0x50) con IRQ e IOMMU/IR; sin VLAN, checksum offload, EEPROM/PHY avanzado,
jumbo ni varias colas; el DMA no se libera y virtio-net sigue teniendo
prioridad si
ambos existen. La integración corrigió `STATUS.LU` (bit 1, no bit 2) y la base
`TDBAL0/TDBAH0` (`dma.phys + 0x100`).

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

**Estado.** `kernel-fs::partition::read_partitions` está integrado y monta la
primera partición en `/mnt`; con busybox se validan además `/dev/vda1` como
block special file y el montaje por fuente (F3.3-a). Limitación: solo cubre una
partición primaria en MBR (sin extendidas/lógicas) y la primera entrada GPT, en
lectura; los nodos de bloque se limitan a `/dev/vda1`.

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
carrera de colocación concurrente de `mmap`. No cubre TLS/GPG ni el flujo AUR
real; la sincronización, búsqueda e instalación HTTP se cubren en
`xpm-net-smoke.py`, y `xpm-aur-smoke.py`/`gpg-smoke.py`/`tls-smoke.py` tienen
smokes propios. El paquete local y este smoke siguen verdes.

## 28. XPM net (`xpm-net-smoke.py`)

**Qué valida.** La sincronización, búsqueda e instalación de `xpm` por
HTTP (F3.2-a/b) sobre la red user-mode de QEMU y virtio-net legacy. El smoke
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
- `xpm -S xaudit-hello` y comprueba el estado 0 (`XPM-NET-INSTALL=0`).
- Verifica el binario instalado (`XPM-NET-BIN=0`), el symlink
  `xaudit-link -> xaudit-hello` (`XPM-NET-LINK=0`), el payload `payload`
  (`XPM-NET-PAYLOAD=0`) y la base de datos local
  (`XPM-NET-DB=0`, cabecera `%FILES%`); el script termina con
  `XPM-NET-SMOKE-DONE`.

El smoke exige `XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, `XPM-NET-INSTALL=0`,
`XPM-NET-BIN=0`, `XPM-NET-LINK=0`, `XPM-NET-PAYLOAD=0`, `XPM-NET-DB=0`, la
entrada `xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`, y anuncia
`xpm-net-smoke: OK`. Si falla, añade al diagnóstico las últimas peticiones HTTP
del servidor.

**Requisitos y omisión.** Necesita `cache/xpm/xpm-local` (el binario `xpm`, sus
bibliotecas y el `.xp`), busybox (`bb sh`) y el puerto 45680 libre. El script se
omite con código 0 si falta la cache o el fixture busybox; la matriz también lo
omite si falta `python3`. Si el fixture existe pero la imagen no lleva
`/bin/busybox`, falla al ejecutar `bb sh`. Si el puerto está ocupado, el smoke
falla antes de arrancar QEMU con un mensaje claro. `TIMEOUT` es de 240 s por
defecto; la matriz le pasa su `TIMEOUT` (60 s por defecto). Se ejecuta con
`XPMNET=1` (por defecto), después de `xpm` y antes de `xpm-aur`/`gpg`/`tls`/
`job`.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` con `importlib`, usa solo la biblioteca estándar y limpia
QEMU, el servidor HTTP, la ESP temporal y las variables OVMF. Acepta
`OVMF_CODE`, `OVMF_VARS`, `QEMU`, `ACCEL`, `SERIAL_LOG` (opcional) y `TIMEOUT`.

**Estado y límites.** F3.2-a/b cubre sincronización, búsqueda e instalación por
HTTP plano desde el repositorio local. Este smoke usa
`sig_level`/`database_sig_level = "never"` y no ejercita TLS ni verificación
GPG, que tienen smokes propios (`tls-smoke.py`, `gpg-smoke.py`); tampoco usa
repositorios externos ni Internet/DNS externo. `xpm-aur-smoke.py` cubre el
tier 0 del PIE; el flujo AUR real se validó en el E2E del instalador online y
la integración del helper se prueba en el repo externo `xpm-aur`. La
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
