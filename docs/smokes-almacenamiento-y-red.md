# Smokes de almacenamiento, red y paquetes

Detalle de los smokes de virtio, ext4, particiones, overlay, metadatos, red
virtual, 9p, `xpm` y persistencia. Los requisitos y el comportamiento de cada
script están en [`../qemu/README.md`](../qemu/README.md); el catálogo por
dominio, en [`tecnica/03-smokes.md`](tecnica/03-smokes.md); el detalle técnico,
en
[`tecnica/03-smokes/03-almacenamiento-y-red.md`](tecnica/03-smokes/03-almacenamiento-y-red.md).

## Paquetes y persistencia (F3.4)

F3.4 añade dos smokes integrados en la matriz: `qemu/xpm-smoke.py` instala
localmente un paquete `.xp` con el binario dinámico de `xpm` y
`qemu/persist-smoke.py` mantiene `/persist/file.txt` entre dos arranques sobre
un overlay respaldado por 9p. La instalación local de `xpm` está verde tras los
cambios del kernel en el cargador high-PIE grande, `fsync`/`fdatasync`,
`futimens` vía `utimensat` con `UTIME_NULL`, los flags de `getrandom` y la
corrección de la carrera de colocación concurrente de `mmap`. `qemu/xpm-net-smoke.py`
añade F3.2-a/b: sincronización, búsqueda e instalación de paquetes de `xpm` por HTTP
sobre la red user-mode de QEMU y virtio-net legacy. La instalación HTTP está
integrada (F3.2-b); TLS y GPG se validan con fixtures locales y `xpm-aur` tiene
tier 0. En el corte actual
la matriz funcional está verde (incluidos XPMNET, XPM, PERSIST, DHCP, NET, TCP,
TCPSRV, NINEP y el boot KVM); el screenshot se ejecutó aparte y también pasó.

## virtio-blk y virtio-rng

`qemu/virtio-smoke.py` es el smoke e2e de los drivers legacy virtio-blk y
virtio-rng. Arranca la ESP con un disco raw temporal de 1 MiB (`mkstemp`) cuyo
sector 0 empieza por `KERNEL0!`, adjuntado con
`-drive if=none,id=disk,file=<img>,format=raw` y
`-device virtio-blk-pci,disable-modern=on,drive=disk`, y añade
`-device virtio-rng-pci,disable-modern=on`. Exige
`kernel: virtio-blk capacity=2048` (1 MiB = 2048 sectores de 512 bytes),
`kernel: virtio-blk sector0=0x000000004e52454b` (el primer dword en
little-endian de `KERN`, calculado a partir del patrón) y
`kernel: virtio-rng ok`. Con los tres marcadores termina QEMU, comprueba que
la imagen sigue conteniendo `KERNEL0!` (el self-test de boot solo lee), borra
la imagen y las variables OVMF temporales y anuncia `virtio-smoke: OK`. Si
falta un marcador imprime las últimas 40 líneas de la consola y sale con 1.
Reutiliza `QemuSession` y `AnsiFilter` de `interactive-smoke.py` con
`importlib`; usa solo la biblioteca estándar y no depende de `pexpect`.
Variables: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT`, `ACCEL` y `SERIAL_LOG`
(opcional). Limitación: prueba solo el self-test de lectura del bloque y que
el RNG se inicializa; `write_sectors` y `fill_random` están cubiertos por tests
de host sin I/O real, pero no se ejercitan en el arranque. El smoke virtio usa
un disco sin ext4, así que el kernel registra `kernel: ext4 none`.

## ext4 read-only

`qemu/ext4-smoke.py` es el smoke e2e de F3 para el filesystem ext4 read-only.
Crea un directorio temporal con `hello.txt` (`hello from ext4\n`) y `subdir/`,
genera una imagen de 16 MiB con `mkfs.ext4 -q -F -b 4096 -d <dir> <img> 16M`
(se omite con aviso y código 0 si falta `mkfs.ext4`), arranca la ESP con QEMU
q35/OVMF y el disco en `-device virtio-blk-pci,disable-modern=on,drive=disk`,
y espera `kernel: ext4 mounted` antes del prompt. Después envía `ls /mnt`
(exige `hello.txt` y `subdir`), `cat /mnt/hello.txt` (exige
`hello from ext4`) y `exit` (exige `kernel: userland exit status=0`). Limpia
siempre la imagen, el árbol temporal y las variables OVMF; reutiliza
`QemuSession`/`AnsiFilter` de `interactive-smoke.py` vía `importlib` y usa solo
la biblioteca estándar. Variables: las comunes más `SERIAL_LOG` y `TIMEOUT`.
Limitación: valida lectura y montaje, no escritura, journal replay ni page
cache; el overlay se prueba aparte en `overlay-smoke.py`.

## NVMe read-write (F5)

`qemu/nvme-smoke.py` es el smoke e2e del controlador NVMe real, integrado y
validado con `NVME=1`. Crea la misma
imagen ext4 de 16 MiB con `hello.txt` y `subdir/`, la adjunta como namespace
con `-drive if=none,id=nvmeblk,file=<img>,format=raw` y
`-device nvme,serial=deadbeef,drive=nvmeblk`, y espera antes del prompt
`kernel: nvme ready`, `kernel: nvme capacity=` y
`kernel: nvme block devices nvme0n1`. Después envía `mount /dev/nvme0n1 /mnt
ext4` (builtin del shell, exige `mount: status=0`), `ls /mnt` (`hello.txt` y
`subdir`), `cat /mnt/hello.txt` (`hello from ext4`), `write
/mnt/nvme-smoke.txt nvme smoke write` (`write: status=0`), `sync`
(`sync: status=0`), `umount /mnt` (`umount: status=0`) y `exit`. Al cerrar
QEMU, `debugfs` exige el contenido exacto de `/nvme-smoke.txt` y del fixture
`/hello.txt`, y `e2fsck -fn` exige el filesystem limpio. Si falta
`mkfs.ext4`, se omite con aviso y código 0; si faltan `debugfs`/`e2fsck`,
solo se omiten los checks de host. La matriz lo ejecuta con `NVME=1` (por
defecto está apagado para no alargar el camino estándar).

## ext4 read-write

`qemu/ext4-rw-smoke.py` es el smoke e2e del camino de escritura de ext4. Crea
la misma imagen real de 16 MiB con `hello.txt`, arranca QEMU/OVMF con un único
virtio-blk legacy y ejecuta el fixture estático `/bin/ext4rw` (sin busybox):
comprueba que el montaje de arranque es de solo lectura (`O_CREAT` devuelve
`EROFS`), hace `umount2("/mnt")`, `mount("/dev/vda", "/mnt", "ext4", 0)` sin
`MS_RDONLY`, comprueba `hello.txt`, crea `new.txt`, `mkdir newdir`, escribe
`child.txt`, renombra a `renamed.txt`, añade con `O_APPEND`, trunca `child.txt`
con `O_TRUNC`, crea hard link y symlink, lee el symlink, hace `unlink` de
`gone.txt` y `rmdir` de `emptydir`. El host verifica con `debugfs` el contenido
exacto de `/hello.txt`, `/renamed.txt`, `/hard` y `/newdir/child.txt`, que
`/renamed.txt` tenga `Links: 2`, que `/link` apunte a `/mnt/renamed.txt` y que
`/gone.txt`, `/emptydir` y `/new.txt` ya no existan; después exige
`e2fsck -fn` con código 0. Si falta `userland/build/ext4rw.elf` ejecuta
`userland/build.sh` y refresca el initramfs de la ESP cuando el cpio de
userland es más nuevo. Se omite con aviso y código 0 si falta `mkfs.ext4`; los
checks de host se omiten si faltan `debugfs`/`e2fsck`. Limitaciones: sin
journal ni consistencia ante caídas, htree rechazado, escrituras offset como
lectura+splice+reescritura y `flush` no-op en virtio-blk legacy.

## Particiones MBR/GPT

`qemu/partition-smoke.py` es el smoke e2e de F3.3-a para la tabla de
particiones MBR/GPT, el montaje de la primera partición y los nodos de bloque.
Crea dos imágenes temporales de 32 MiB: una MBR con `sfdisk --label dos`
(`start=2048,size=32768,type=83`) y otra GPT con
`sgdisk -n 1:2048:32767 -t 1:8300`; en ambas formatea la partición en el
mismo fichero con
`mkfs.ext4 -q -F -b 4096 -E offset=1048576 -d <dir> <img> <bloques>` (sin
loop ni root; 4096 bloques en MBR y 3840 en GPT) a partir de un árbol con
`hello.txt` (`hello from partition\n`) y `subdir/`. Antes de arrancar verifica
la tabla (firma `0x55AA`/`EFI PART`, tipo Linux y geometría) y el magic ext4 en
el offset de la partición. Después arranca QEMU/OVMF con la imagen como
virtio-blk legacy, espera `kernel> `, envía `ls /mnt` (exige `hello.txt` y
`subdir`), `cat /mnt/hello.txt` (exige `hello from partition`) y el prompt
siguiente. Si el initramfs contiene `/bin/busybox`, conduce además la interfaz
de bloque con `bb`: `stat -c %F /dev/vda1` (exige `block special file`),
`stat -c %t:%T /dev/vda1` (solo exige `bb: status=0`; `0:0` es válido),
`mkdir -p /mnt2`, `mount -n -t ext4 /dev/vda1 /mnt2`,
`cat /mnt2/hello.txt` (exige `hello from partition`) y `umount -n /mnt2`;
cada comando exige `bb: status=0`. Sin busybox, esos checks se omiten con un
aviso y los de `/mnt` siguen corriendo. Anuncia `partition-smoke: MBR OK`,
`partition-smoke: GPT OK` y `partition-smoke: OK`. Limpia siempre imágenes,
árbol y variables OVMF; si se define `SERIAL_LOG`,
escribe ambos flujos serie en orden (MBR y después GPT). Si falta `sfdisk`
(util-linux), `sgdisk` (gdisk) o `mkfs.ext4` (e2fsprogs) imprime
`partition-smoke: skipped (...)` y sale con 0; `matrix-smoke.sh` también lo
omite con un aviso. Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` vía `importlib` y usa solo la biblioteca estándar.
`kernel-fs::partition::read_partitions` está integrado y el montaje de la
primera partición en `/mnt` está validado; con busybox se validan además
`/dev/vda1` como block special file y el montaje por fuente (F3.3-a). Sin
busybox solo se valida `/mnt`; con busybox, el smoke exige además el nodo de
bloque y el montaje por fuente.

## Overlay

`qemu/overlay-smoke.py` es el smoke e2e de la demo overlay montada en
`/overlay` (lower tmpfs read-only con `hello.txt` = `hello from overlay\n` y
`dir/a`, upper y work tmpfs). Espera `kernel> `, ejecuta `ls /overlay` (exige
`hello.txt` y `dir`) y `cat /overlay/hello.txt` (exige `hello from overlay`),
entra en ash con `bb sh` y comprueba el copy-up, el whiteout y las operaciones
extendidas de F3.1-c: `echo new > /overlay/new.txt` (sin salida) y `cat
/overlay/new.txt` (exige `new`); `ln -s hello.txt /overlay/link`, `readlink
/overlay/link` (exige `hello.txt`) y `stat -c %F /overlay/link` (exige
`symbolic link`); `chmod 640 /overlay/hello.txt` con `stat -c %a` (exige
`640`), `chown 1000:1000 /overlay/hello.txt` con `stat -c %u:%g` (exige
`1000:1000`) y `touch -d @1234567890 /overlay/dir/a` con `stat -c %Y` (exige
`1234567890`), que fuerzan el copy-up de metadatos de un archivo y un
directorio del lower; `busybox setfattr -n user.k -v v` seguido de `busybox
setfattr -x user.k` sobre el archivo copiado, que debe imprimir `xattr-ok`;
`ln /overlay/hello.txt /overlay/hard` y `stat -c %h /overlay/hello.txt` (exige
`2`), `cat /overlay/hard` (exige `hello from overlay`), `rm /overlay/hard` y
`stat -c %h /overlay/hello.txt` (exige `1`); `mv /overlay/new.txt
/overlay/moved`, `cat /overlay/moved` (exige `new`) y `[ ! -e
/overlay/new.txt ] && echo rename-ok` (el nombre viejo desaparece); y por
último `rm /overlay/hello.txt` (el archivo solo existe en el lower, así que el
upper recibe `.wh.hello.txt`) y `cat /overlay/hello.txt` (debe fallar con
ENOENT; acepta `No such file` o `cat: error`). Como `exit` sin argumentos
devuelve el estado del último comando, un `true` posterior al cat fallido
restaura `$?`; después `exit` exige `bb: status=0` y el prompt `kernel> `, y el
`exit` final exige `kernel: userland exit status=0`. Reutiliza
`QemuSession`/`AnsiFilter` de `interactive-smoke.py` vía `importlib`, usa solo
la biblioteca estándar y en fallo imprime las últimas 40 líneas de la consola,
termina QEMU y borra el tmpfile de variables OVMF; en éxito anuncia
`overlay-smoke: OK`. Variables: las comunes más `SERIAL_LOG`. Necesita el
fixture `userland/build/busybox` para `bb sh` y el applet `setfattr`; si falta
el fixture, imprime `overlay-smoke: skipped (busybox fixture missing)` y sale
con 0; si falta el applet, el smoke falla. Limitaciones del driver overlay: cubre hard link y rename de ficheros en
el upper y set/remove de xattrs sobre un fichero copiado, pero no ACL, copy-up
de xattrs del lower, rename de directorios, directorios opacos ni redirect, ni
copia de metadatos de directorios más allá del modo necesario para crear hijos;
el workdir se valida pero no se usa.

## Metadatos locales (F3.1-a)

`qemu/fsmeta-smoke.py` es el smoke e2e de F3.1-a para los metadatos del
filesystem local. Arranca la ESP, espera `kernel> ` y conduce busybox con el
builtin `bb` a través de trece comandos en `/tmp/fsmeta`: limpieza con
`rm -rf`, creación con `mkdir -p`, un archivo de 4 bytes con `dd`, un symlink
con `ln -s`, un hard link con `ln`, `chmod 600`, `chown 1000:1000`, rename con
`mv`, y las comprobaciones con `stat -c %a:%u:%g:%h`, `stat -c %F`,
`readlink`, `touch -d @1234567890` y `stat -c %Y`. Exige
`600:1000:1000:2` (modo, uid, gid y dos enlaces duros tras el rename),
`symbolic link` como tipo del symlink, el destino `a` de `readlink` y
`1234567890` como mtime (`utimensat`). Anuncia cada check como
`fsmeta-smoke: <descripción> OK` y termina con `fsmeta-smoke: OK`; si falta un
marcador imprime `fsmeta-smoke: FAILED: missing ...` y sale con 1. Reutiliza
`QemuSession`/`AnsiFilter` de `interactive-smoke.py` con `importlib`, usa solo
la biblioteca estándar y limpia las variables OVMF temporales. Variables:
`OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (90 s por defecto en el script; la
matriz le pasa su `TIMEOUT`, 60 s por defecto), `ACCEL` y `SERIAL_LOG`
(opcional). Necesita el fixture `userland/build/busybox` con los applets `rm`,
`mkdir`, `dd`, `ln`, `mv`, `chmod`, `chown`, `stat`, `readlink` y `touch`; a
diferencia de `overlay` y `ash`, no se omite si falta el fixture: falla al no
poder ejecutar los applets. No necesita `cache/rootfs` ni bash. Limitaciones:
cubre metadatos locales sobre tmpfs (symlink, hard link, rename, chmod, chown,
utimensat y mkdir/rmdir); no cubre xattrs ni `flock` (los cubre `xattrflock`),
ni las syscalls `*at` con `dirfd` real (las cubre `fsat`), ni `mknod`/FIFO (lo
cubre `mknod`), ni metadatos escribibles sobre ext4 read-only.

## Syscalls *at con dirfd (F3.1-b)

`qemu/fsat-smoke.py` es el smoke e2e de F3.1-b para las syscalls `*at` con un
`dirfd` real. Arranca la ESP, espera `kernel> `, envía `fsat` y exige `fsat:
ok`, `fsat: status=0` (en cualquier orden) y el prompt siguiente. El builtin
`fsat` de la shell hace `fork` + `execve("/bin/fsat")` con el helper
`run_fixture_builtin`; el fixture abre `/tmp` con
`openat(AT_FDCWD, O_RDONLY|O_DIRECTORY)` y usa ese descriptor para `openat`,
`newfstatat`, `mkdirat`, `symlinkat`, `readlinkat`, `linkat`, `renameat`,
`fchmodat`, `fchownat`, `utimensat` y `unlinkat`, sin pasar por `AT_FDCWD`.
También comprueba que un fd cerrado devuelve `EBADF`, que un archivo normal no
es un directorio (`ENOTDIR`) y que una ruta absoluta (`/hello.txt`) funciona
aunque el `dirfd` sea inválido. Un resultado inesperado imprime `fsat: fail` y
sale con 1. Reutiliza `QemuSession`/`AnsiFilter` con `importlib`, usa solo la
biblioteca estándar y limpia el tmpfile de variables OVMF. Variables:
`OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (60 s por defecto), `ACCEL` y
`SERIAL_LOG` (opcional). No necesita busybox ni `cache/rootfs`: `build.sh`
empaqueta siempre `bin/fsat`. Limitación: el `dirfd` apunta a un directorio que
sigue existiendo; no cubre un descriptor con la ruta ya borrada o renombrada.

## xattrs y flock (F3.1-b)

`qemu/xattrflock-smoke.py` es el smoke e2e de F3.1-b para xattrs y `flock`.
Arranca la ESP, espera `kernel> `, envía `xattrflock` y exige `xattrflock: ok`,
`xattrflock: status=0` (en cualquier orden) y el prompt siguiente. El builtin
`xattrflock` usa `run_fixture_builtin` para ejecutar `/bin/xattrflock`; el
fixture crea `/tmp/xafl/f`, ejercita `fsetxattr`, `fgetxattr`, `flistxattr` y
`fremovexattr` y las variantes por ruta, comprueba `XATTR_CREATE` (segundo
`set` devuelve `EEXIST`), `XATTR_REPLACE`, la lista `user.k\0` y que tras
`remove` la consulta devuelve `ENODATA`. Después valida `flock` con `LOCK_SH`,
`LOCK_EX`, `LOCK_NB` y `LOCK_UN`: dos descripciones abiertas no comparten el
lock (`EAGAIN`), un `dup` sí comparte la open-file-description (cerrar el
original no libera el lock y cerrar el duplicado sí), y un hijo con `fork` +
`pipe` se bloquea en `LOCK_EX` hasta que el padre libera el suyo. Un resultado
inesperado imprime `xattrflock: fail` y sale con 1. Reutiliza
`QemuSession`/`AnsiFilter` con `importlib`, usa solo la biblioteca estándar y
limpia el tmpfile de variables OVMF. Variables: `OVMF_CODE`, `OVMF_VARS`,
`QEMU`, `TIMEOUT` (60 s por defecto), `ACCEL` y `SERIAL_LOG` (opcional). No
necesita busybox ni `cache/rootfs`: `build.sh` empaqueta siempre
`bin/xattrflock`. Limitación: cubre `flock`, no `fcntl` locks.

## mknod y FIFO (F3.1-c)

`qemu/mknod-smoke.py` es el smoke e2e de F3.1-c para `mknod`/`mknodat` y FIFOs.
Arranca la ESP, espera `kernel> `, envía `mknod` y exige `mknod: ok` y
`mknod: status=0` (en cualquier orden) y el prompt siguiente. El builtin
`mknod` de la shell usa `run_fixture_builtin` para ejecutar `/bin/mknod`; el
fixture abre `/tmp`, crea con `mkdirat` el directorio `mknod`, una FIFO con
`mknodat` (`S_IFIFO|0600`) y dos ficheros regulares (`mknodat` con
`S_IFREG|0640` y `mknod` con ruta absoluta y `S_IFREG|0600`), y comprueba los
bits de tipo con `newfstatat`. Sobre la FIFO abre lector y escritor con
`O_NONBLOCK`, escribe y lee un byte, cierra el último escritor y verifica que
la lectura siguiente devuelve EOF (0) sin bloquear; después limpia las entradas
con `unlinkat` (incluido `AT_REMOVEDIR`) y cierra el descriptor de `/tmp`. Un
resultado inesperado imprime `mknod: fail` y sale con 1. Reutiliza
`QemuSession`/`AnsiFilter` con `importlib`, usa solo la biblioteca estándar y
limpia el tmpfile de variables OVMF. Variables: `OVMF_CODE`, `OVMF_VARS`,
`QEMU`, `TIMEOUT` (60 s por defecto), `ACCEL` y `SERIAL_LOG` (opcional). No
necesita busybox ni `cache/rootfs`: `build.sh` empaqueta siempre `bin/mknod`.
Limitaciones: solo cubre FIFO y nodos regulares; no valida `O_RDWR` sobre FIFO,
nodos de carácter/bloque/socket, `dev_t`, apertura bloqueante ni permisos
efectivos.

## DHCP

Detalle técnico: [`tecnica/03-smokes/05-red-seguridad-consola.md`](tecnica/03-smokes/05-red-seguridad-consola.md). del arranque

`qemu/dhcp-smoke.py` es el smoke e2e del cliente DHCP del arranque. Arranca la
ESP con `-netdev user,id=net0` y el virtio-net legacy, espera `kernel> ` y
exige en el log `kernel: dhcp lease ip=10.0.2.15 gw=<no vacío> dns=<IPv4 no
vacía>`; después ejecuta `cat /etc/resolv.conf` y exige una línea `nameserver`
si el fichero existe (el kernel lo escribe en tmpfs con el DNS del lease). Con
`DHCP_FALLBACK=1` usa `-netdev user,id=net0,ipv4=off` para que el DHCP de QEMU
no responda, y exige `kernel: dhcp fallback static` tras el timeout acotado de
la sonda. La captura serie va a un temporal (o a `SERIAL_LOG`) para parsear la
línea sin depender del filtro ANSI. Variables: las comunes más
`DHCP_EXPECT_IP` (por defecto `10.0.2.15`) y `DHCP_FALLBACK` (`0`/`1`). En
éxito imprime `dhcp-smoke: OK`. El kernel aplica renovación/rebinding T1/T2 en
arranque y runtime; este smoke solo valida el lease inicial, el primer DNS y
`resolv.conf`. El DNS externo no es verificable en el host y los smokes
herméticos no usan Internet ni DNS externo.

## UDP

`qemu/net-smoke.py` es el smoke e2e de F3.2 para UDP sobre la red user-mode de
QEMU. Arranca la ESP con `-netdev user,id=net0` y
`-device virtio-net-pci,netdev=net0,disable-legacy=off,disable-modern=on`,
levanta en el host un servidor UDP de eco en `0.0.0.0:45678` antes de QEMU,
espera `kernel> `, envía `net` y exige `net: ok`, `net: status=0` y el prompt
siguiente. El builtin `net` hace `fork` + `execve("/bin/net")`; el fixture crea
un socket UDP, hace `bind(0.0.0.0:0)` y valida el puerto efímero y la familia
con `getsockname`, envía `ping` a `10.0.2.2:45678` con `sendto` y bloquea en
`recvfrom` hasta recibir `pong` del mismo origen. El smoke comprueba además que
el servidor recibió al menos un datagrama. Si el puerto está ocupado, falla con
un mensaje claro antes de arrancar QEMU. Variables: `OVMF_CODE`, `OVMF_VARS`,
`QEMU`, `TIMEOUT` (90 s por defecto en el script; la matriz le pasa su
`TIMEOUT`, 60 s por defecto), `ACCEL` y `SERIAL_LOG` (opcional). En fallo
imprime las últimas 40 líneas de la consola, termina QEMU, cierra el servidor y
borra el tmpfile de variables OVMF; en éxito imprime `net-smoke: OK`.
Limitaciones y deuda: la red user-mode es local (`10.0.2.15/24`, puerta de
enlace `10.0.2.2`) y los smokes son herméticos (sin Internet ni DNS externo);
el fixture no reintenta `EAGAIN` en `sendto`. El kernel sí soporta
`O_NONBLOCK`/`SOCK_NONBLOCK`/`MSG_DONTWAIT`, `sendmsg`/`sendmmsg`/`recvmsg`, e
ICMP `SOCK_DGRAM`/`SOCK_RAW` con `ping_group_range`; quedan fuera IPv6,
offloads/VLAN/jumbo/varias colas, NICs más allá de virtio/e1000e/r8169 y
cobertura incompleta de errores ICMP.

## TCP cliente

`qemu/tcp-smoke.py` es el smoke e2e de F3.2 para TCP cliente. Usa la misma ESP y
el mismo dispositivo virtio-net legacy, levanta un servidor TCP de eco en
`0.0.0.0:45679` (con `SO_REUSEADDR`, `listen(8)` y eco `pong` al recibir
`ping`), espera `kernel> `, envía `tcp` y exige `tcp: ok`, `tcp: status=0` y el
prompt siguiente. El builtin `tcp` hace `fork` + `execve("/bin/tcp")`; el
fixture crea un socket TCP, hace `connect` a `10.0.2.2:45679` con un bucle
acotado que reintenta `EAGAIN` y cede la CPU con `sched_yield`, escribe `ping`
con `write` (reintentando `EAGAIN` porque el kernel envía como mucho un MSS),
lee `pong` con `read` bloqueante y cierra. El smoke comprueba que el servidor
recibió el `ping`. Variables y limpieza: las mismas que `net-smoke.py`, con
`TIMEOUT` de 90 s por defecto en el script y `SERIAL_LOG` opcional; en éxito
imprime `tcp-smoke: OK`. Limitaciones: solo cubre el cliente TCP en un intercambio simple. El kernel
implementa TCP fiable con retransmisión SYN/datos/FIN, backoff RTO, timers en
`poll`, reensamblado OOO, ventana del peer con scaling, congestión mínima,
keepalive y TIME_WAIT 60 s (sin SACK, SYN cookies ni PMTU); los smokes no
salen a Internet ni usan DNS externo.

## e1000e (fallback sin virtio-net)

`qemu/e1000e-smoke.py` es el smoke e2e del fallback Intel 82574L. Arranca la
ESP con `-netdev user,id=n0 -device e1000e,netdev=n0` y **sin** virtio-net,
espera `kernel> ` y exige en el log `kernel: virtio-net none`,
`kernel: e1000e mac=<mac> link=up`, `kernel: net device=e1000e` y
`kernel: dhcp lease ip=10.0.2.15 gw=... dns=...`. Después ejecuta
`cat /etc/resolv.conf` y exige `nameserver` con el DNS del lease, y el builtin
`net` para repetir el UDP echo contra `10.0.2.2:45678` (servidor de eco en el
host, puerto libre). El smoke falla si aparece `kernel: e1000e none/error`, si
el link no está arriba, si se detecta virtio-net o si el servidor no recibe el
`ping`. Variables comunes (`OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` 90 s,
`ACCEL`, `SERIAL_LOG`) más `DHCP_EXPECT_IP` (por defecto `10.0.2.15`). En éxito
imprime `e1000e-smoke: OK`. La matriz lo activa con `E1000E=1` (por defecto 0).

Contrato: el adaptador `E1000eNet` usa MSI-X (vector 0x50) con IRQ e IOMMU/IR;
sin VLAN, checksum offload, EEPROM/PHY avanzado, jumbo ni varias colas. El
`DmaBuffer` de 17 frames no se libera y la pila sigue teniendo una sola
interfaz (virtio-net tiene prioridad si ambos dispositivos existen). La deuda
de NICs cubre modelos más allá de virtio/e1000e/r8169.

## TCP servidor pasivo

`qemu/tcp-server-smoke.py` es el smoke e2e del servidor TCP pasivo. Arranca la
misma ESP y virtio-net legacy con `-netdev user,id=net0,hostfwd=tcp::45679-:45679`
(no levanta un servidor en el host), espera `kernel> ` y envía `tcp-server`.
El builtin hace `fork` + `execve("/bin/tcp-server")`; el fixture hace
`bind(0.0.0.0:45679)`, `listen(8)` y bloquea en `accept` con
`Pending::NetAccept`. Un hilo cliente del host reintenta `127.0.0.1:45679`
porque QEMU acepta el puerto antes de que el guest escuche; cuando el fixture
está listo envía `hello\n` y exige `tcp-server: hello\n`. El smoke exige
`tcp-server: ok`, `tcp-server: status=0` y el prompt siguiente, comprueba que
el puerto 45679 está libre antes de arrancar y limpia QEMU, el socket y el
tmpfile de OVMF en cualquier caso. Variables: las mismas que `tcp-smoke.py`.
En la matriz el paso es `TCPSRV=1` por defecto y se omite si falta `python3` o
`userland/build/tcp-server.elf`. Limitaciones: el smoke ejercita un único
cliente y handshake/echo simple; el kernel implementa retransmisión/RTO,
temporizadores, ventana y `listen`/`accept`/`accept4` con `Pending::NetAccept`
(sin SACK, SYN cookies ni PMTU).

## 9p read-write

`qemu/9p-smoke.py` es el smoke e2e de F3.3-b/F3.3-c para 9p read-write. Crea
un share temporal con `hello.txt` (`hello from 9p\n`), `subdir/` y
`subdir/nested.txt` (`nested\n`), arranca la ESP con QEMU/OVMF y
`-fsdev local,id=fsdev0,path=<share>,security_model=none` más
`-device virtio-9p-pci,fsdev=fsdev0,mount_tag=host0,disable-legacy=off,disable-modern=on`,
y espera `kernel> `. La fase de lectura comprueba `ls /host` (`hello.txt`),
`cat /host/hello.txt` (`hello from 9p`), `bb stat -c %F /host/hello.txt`
(`regular file`), `cat /host/subdir/nested.txt` (`nested`) y `echo 9p-ok`
(`9p-ok`) en ese orden. Después entra en ash con `bb sh` y ejecuta la fase RW:
`echo rw > /host/rw.txt`, `mkdir /host/rwdir`, un symlink `link -> rw.txt`, el
rename `rw.txt -> moved.txt`, `chmod 600`, `touch -d @1234567890`, un hard link
`hard`, una FIFO con `busybox mknod`, `mkdir`/`rmdir`, `trunc.txt` vaciado con
`: >`, un `rm.txt` borrado y las comprobaciones `cat`/`ls -l`/`readlink`. Al
cerrar QEMU inspecciona el share en el host: `moved.txt` contiene `rw`, modo
`600`, mtime `1234567890`; `hard` comparte inodo y `nlink = 2`; existe la FIFO,
`rwdir`, `link -> rw.txt` y `trunc.txt` vacío; ya no existen `rw.txt`, `rm.txt`
ni `rmdir`. No necesita `mkfs`, loop ni root; crea y borra el share temporal y
las variables OVMF. Variables: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT`
(90 s por defecto para la sesión completa), `ACCEL` y `SERIAL_LOG` (opcional).
En fallo imprime `9p-smoke: FAILED: ...`; en éxito `9p-smoke: OK`. Se ejecuta
en la matriz con `NINEP=1` (por defecto), después de `tcp` y antes de
`persist`, `xpm`, `xpm-net` y `job`, y el paso está verde.
Necesita busybox (al menos `bb` y `bb sh`): si el initramfs no lleva
`/bin/busybox`, el smoke no se omite y falla. Limitación: no cubre xattrs,
`mknod` de char/block/socket, `fsync` desde el VFS ni virtio-fs.

## xpm local (F3.4)

`qemu/xpm-smoke.py` es el smoke e2e de F3.4 para la instalación local de `xpm`.
Arranca la ESP, ejecuta `bb sh /usr/opt/xpm/xpm-local.sh` y exige `xpm 0.1.1`,
`XPM-VERSION=0`, `XPM-INSTALL=0`, el symlink instalado
`xaudit-link -> xaudit-hello`, el payload `payload` y el marcador final
`XPM-SMOKE-DONE`. El script versionado `userland/xpm-local.sh`, copiado por
`userland/build.sh`, escribe la configuración de xpm y ejecuta versión,
instalación del `.xp` y comprobaciones; el binario dinámico, sus bibliotecas y
el paquete viven en el fixture externo `cache/xpm/xpm-local` (`bin/xpm`,
`lib/`, `share/*.xp`), que `build.sh` copia al initramfs en `/usr/opt/xpm`. La
matriz omite el paso si falta ese directorio; el smoke individual no hace
preflight del bundle y falla si la imagen no lo lleva. Necesita busybox
(`bb sh`): sin `/bin/busybox`, el smoke también falla. Usa solo la biblioteca
estándar, reutiliza `QemuSession`/`AnsiFilter` y acepta las variables comunes
más `SERIAL_LOG` (opcional); `TIMEOUT` es de 240 s por defecto. No cubre
TLS/GPG ni el flujo AUR real; la sincronización, búsqueda e instalación HTTP se
cubren en `xpm-net-smoke.py`, y `xpm-aur-smoke.py`/`gpg-smoke.py`/`tls-smoke.py`
tienen smokes propios.

## xpm-net (F3.2-a/b)

`qemu/xpm-net-smoke.py` es el smoke e2e de F3.2-a/b para la sincronización,
búsqueda e instalación HTTP de `xpm`. Genera un repositorio `xaudit` a
partir del paquete externo
`cache/xpm/xpm-local/share/xaudit-hello-1.0.0-1-x86_64.xp`: escribe `xaudit.db`
(tar gzip determinista con la entrada `xaudit/xaudit-hello 1.0.0-1`) y sirve el
repositorio en `0.0.0.0:45680`. Arranca QEMU con red user-mode y virtio-net
legacy (`10.0.2.2` como host), inyecta `userland/xpm-net.sh` en una copia
temporal del initramfs de la ESP y ejecuta el script con `bb sh`; la ESP
versionada no se modifica y el temporal se borra al terminar. El guest configura
una raíz temporal y el repositorio `http://10.0.2.2:45680`, ejecuta el binario
pristine `/usr/opt/xpm/bin/xpm -Sy`, `-Ss xaudit-hello` e instala
`xaudit-hello`; el smoke exige `XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`,
`XPM-NET-INSTALL=0`, `XPM-NET-BIN=0`, `XPM-NET-LINK=0`,
`XPM-NET-PAYLOAD=0`, `XPM-NET-DB=0`, la entrada
`xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`, y verifica el binario, el
symlink, el payload y la base de datos local; en éxito anuncia
`xpm-net-smoke: OK`. TLS y GPG tienen smokes propios con CA y firma locales. El
repositorio de este smoke se sirve en HTTP plano y usa
`sig_level = "never"` y `database_sig_level = "never"`.
Requiere `cache/xpm/xpm-local`, busybox (`bb sh`) y el puerto 45680 libre; el
script se omite si falta la cache o el fixture busybox, y la matriz también lo
omite si falta `python3`. Variables: las comunes más `SERIAL_LOG` (opcional); `TIMEOUT`
es de 240 s por defecto. Se ejecuta en la matriz con `XPMNET=1` (por defecto),
después de `xpm` y antes de `xpm-aur`/`gpg`/`tls`/`job`.

## Overlay persistente (F3.4)

`qemu/persist-smoke.py` es el smoke e2e de F3.4 para el overlay persistente.
Hace dos arranques de la ESP contra el mismo directorio temporal del host
exportado por virtio-9p legacy con `mount_tag=host0`; el kernel monta el share
en `/host` con escritura y apila `/persist` sobre
`/host/root/{lower,upper,work}`. El primer arranque escribe
`/persist/file.txt` desde `bb sh` y comprueba `cat`/`ls`; al cerrar QEMU, el
host exige `root/upper/file.txt` con `persist-ok\n` y que `root/lower` no haya
cambiado. El segundo arranque reutiliza el share y lee el archivo por
`/persist`, lo que demuestra que el cambio sobrevive al reinicio. Exige
`kernel: persist overlay ok` antes del prompt en cada arranque,
`bb: status=0`, `kernel: userland exit status=0` y anuncia
`persist-smoke: OK`. Requiere busybox (`bb sh`): la matriz lo omite si falta
`userland/build/busybox` o `python3`; el smoke individual se omite con código 0
si falta el fixture. `TIMEOUT` es por arranque (60 s por defecto) y
`SERIAL_LOG` acumula los dos flujos serie. No cubre el camino ext4 RW (lo cubre `ext4-rw-smoke.py`) ni virtio-fs.
