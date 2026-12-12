# kernel-tests

Pruebas de integración de kernel: boot en QEMU/OVMF (incluido el KBI con el
initramfs embebido), conformidad ABI, pacman, red virtual (UDP/TCP),
almacenamiento (virtio-blk, ext4, particiones, overlay, 9p y persistencia) y
paquetes (`xpm` local y sincronización HTTP de su base de datos), gráficos e2e
y laboratorio de hardware. No es un crate del workspace: se ejecuta con
scripts de `qemu/` y `python3`.

## Documentación

- [`docs/README.md`](docs/README.md): índice, estado y por dónde empezar.
- [`docs/tecnica.md`](docs/tecnica.md): índice de la documentación técnica
  (pirámide, QEMU, smokes, matriz, ABI, CI y release); el detalle por dominio
  está en [`docs/tecnica/`](docs/tecnica/).
- [`docs/estructura.md`](docs/estructura.md): árbol, responsabilidad de cada
  archivo, dónde añadir smokes/fixtures y qué no debe entrar.
- [`qemu/README.md`](qemu/README.md): requisitos de QEMU/OVMF y detalle de cada
  smoke.
- [`userland/README.md`](userland/README.md): fixtures, layout ELF, ABI de
  syscalls y `build.sh`.
- [`ci/README.md`](ci/README.md): matriz F0/L0, requisitos, líneas serie y
  workflow de CI.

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
cerrados; ext4 RW acotado integrado (siguiente: journal replay de ext4,
virtio-fs, descarga/instalación de paquetes `xpm` por HTTP, TLS/GPG,
`xpm-aur` y servidor de red/DHCP) y F3 en curso**:
ash interactivo con job control (sin aviso de tty), `statx`, `getdents`
clásico, termios/pgrp reales y grupos/sesiones por proceso; señales básicas
con `kill`/`tgkill` y `Ctrl-C` (handler, `rt_sigreturn`, `SIG_IGN` y estado de
`wait4`); `poll`/`ppoll` con bloqueo real y `epoll_create1`/`epoll_ctl`/
`epoll_wait` básicos; preempción por timer, estado FPU/SSE2 por tarea, fixture
y smoke de la región alta de usuario (base de 64 GiB y 256 MiB de tamaño,
`mmap`/`mprotect`/`munmap`, `EFAULT` y `SIGSEGV`), fixture y smoke de `mmap`
file-backed (`/hello.txt` en
tmpfs y `/usr/bin/hello-dyn` en el `CpioFs` del initramfs), que además valida
los pins compartidos de page cache con `/proc/meminfo` y exige
`filemap: share ok` cuando hay `CpioFs`; fixture y smoke de stop/continue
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
`bind`/`listen`/`accept` y `hostfwd`), todos sobre
virtio-net legacy y la red user-mode de QEMU; F3.3-b añade `9p-smoke.py`
(9p RO en `/host`) y F3.3-c la fase RW con verificación del share en el host.
El smoke de arranque
`qemu/boot-smoke.sh` arranca `esp/` con OVMF (`CPUS=1` por defecto) y verifica
arranque, framebuffer, memoria, paging, ACPI, APIC/timer, parking de APs,
entrada a ring 3 y una shell interactiva con prompt `kernel> ` en serie. Verde
en QEMU/OVMF. `qemu/build-kbi.sh` construye el Kavrion Boot Image (PE +
sección `.kavrion` con el cpio) y `INITRD_MODE=embedded ./qemu/boot-smoke.sh
<esp-solo-kbi>` exige `initrd: embedded size=`; `INITRD_MODE=file` cubre el
fallback al `initramfs.cpio` externo. `qemu/kma-smoke.py` cubre KMA-M0: arranca la ESP y exige `kernel: kma init=0x4b4d41`,
`kernel: kma exit=ok` y `kernel: boot ok`, además de rechazar `kernel: kma error`.
El kernel embebe el fixture `repos/kernel-libs/kma/fixtures/demo.kmod`; el smoke no necesita
un módulo externo. La matriz lo ejecuta con `KMA=1` (con `SMP=1` usa `-smp 4`).

`qemu/smp-park-smoke.py` cierra el gate F5/ADR-0021: arranca con
`-smp 4`, exige `kernel: ap parked=3` sin errores/timeouts y ejecuta comandos
en el userland; verde en TCG y KVM. `qemu/fbcon-smoke.py` añade la
vista previa F4.0: exige `kernel: fbcon ok`, espera el prompt, ejecuta `clear`
y `echo FBCON_PROBE_12345` y comprueba el marcador de salida; los píxeles de la
banda quedan cubiertos por los tests de host de `kernel-gfx` y la línea media
por `cargo xtask screenshot`.

F4.1 añade el fixture `userland/drm.rs` y el smoke `qemu/drm-smoke.py`. El
backend DRM de memoria registra `/dev/dri/card0` de forma incondicional en el
arranque (`kernel: drm ok`); el smoke comprueba que `ls /dev/dri` lista
`card0`, ejecuta el builtin `drm` y exige en orden `drm: version ok`,
`drm: dumb ok`, `drm: map ok`, `drm: flip ok` y `drm: ok`. El fixture crea un
dumb buffer 256x128, lo mapea `MAP_SHARED` con `PROT_READ|PROT_WRITE`, escribe
un patrón, hace `ADDFB2`/`SETCRTC`/`PAGE_FLIP` síncrono y limpia con
`RMFB`/`munmap`/`DESTROY_DUMB`. La matriz lo controla con `DRM` (1 por
defecto). F4.1b añade `qemu/gpu-smoke.py`: arranca con
`virtio-gpu-pci,disable-legacy=on`, exige `kernel: virtio-gpu ok
width=... height=...` y `kernel: drm backend=virtio-gpu`, y vuelve a ejecutar
el mismo fixture `drm` sobre el backend virtio-gpu; sin el dispositivo en QEMU
se omite y la matriz lo controla con `GPU` (1 por defecto). Los tests de host cubren el registro de caracteres, el routing de
descriptores, los ioctls con `EFAULT`/`ENOTTY`, la vida de handles y dumb
buffers y el recuento de mappings de una VMA de dispositivo.

F4.2b añade el fixture `userland/input.rs` y `qemu/input-smoke.py`. El kernel
sondea el teclado moderno `1af4:1052`, registra `/dev/input/event0` (major 13,
minor 64, modo `0600`) y publica `kernel: virtio-input name=<nombre>`; sin
dispositivo registra `kernel: virtio-input none` o `error`. El fixture verifica
`EVIOCGVERSION`, `EVIOCGID`, `EVIOCGNAME(256)`, `EVIOCGBIT(EV_SYN,4)` y
`EVIOCGBIT(EV_KEY,96)`, se bloquea en `poll(POLLIN)` y espera un `EV_KEY`/
`KEY_A`/press inyectado con `sendkey a` por el monitor de QEMU. Marcadores
obligatorios: `input: name=...`, `input: bits ok`, `input: key ok`, `input: ok`
e `input: status=0`. La matriz lo controla con `INPUT` (1 por defecto) y lo
omite si QEMU no anuncia `virtio-keyboard-pci`.

F4.3 añade el fixture `userland/compositor.rs`, `userland/user-compositor.ld`
y `qemu/compositor-smoke.py`. El fixture enlaza el rlib real de `kernel-gfx`
para `x86_64-unknown-none` y presenta una escena determinista de terminal,
editor y monitor: `Compositor` compone la superficie de 640x400,
`copy_screen_to` la copia al dumb buffer con `pitch / 4`, y
`ADDFB2`/`SETCRTC`/`PAGE_FLIP` publican el framebuffer. Después relee píxeles
del mapping y exige bordes, títulos y texto no-fondo; marcadores
`compositor: drm ok`, `compositor: render ok`, `compositor: flip ok`,
`compositor: ok` y `compositor: status=0`. El smoke arranca con
`virtio-gpu-pci,disable-legacy=on`, exige `kernel: drm backend=virtio-gpu` y se
omite con `COMPOSITOR=0`, sin `python3`/ESP, sin `virtio-gpu-pci` o si el cpio
no lleva `bin/compositor`. El arena de 16 MiB es una sección NOBITS en la
ventana alta (`PT_NULL` en el ELF, materializada con `mmap(MAP_FIXED)`) porque
la ventana estática baja del kernel es de 4 MiB.

F3.4 añade dos smokes integrados en la matriz: `qemu/xpm-smoke.py` instala
localmente un paquete `.xp` con el binario dinámico de `xpm` y
`qemu/persist-smoke.py` mantiene `/persist/file.txt` entre dos arranques sobre
un overlay respaldado por 9p. La instalación local de `xpm` está verde tras los
cambios del kernel en el cargador high-PIE grande, `fsync`/`fdatasync`,
`futimens` vía `utimensat` con `UTIME_NULL`, los flags de `getrandom` y la
corrección de la carrera de colocación concurrente de `mmap`. `qemu/xpm-net-smoke.py`
añade F3.2-a/b: sincronización, búsqueda e instalación de paquetes de `xpm` por HTTP
sobre la red user-mode de QEMU y virtio-net legacy. La descarga e instalación de
paquetes por HTTP siguen pendientes (el camino actual falla después de extraer
el paquete), igual que TLS, la verificación GPG y `xpm-aur`. En el corte actual
la matriz funcional está verde (incluidos XPMNET, XPM, PERSIST, DHCP, NET, TCP,
TCPSRV, NINEP y el boot KVM); el screenshot se ejecutó aparte y también pasó.

`qemu/interactive-smoke.py` amplía el smoke por la consola serie: espera el
prompt `kernel> `, ejecuta `ls`, `cat /hello.txt`, `pid`, `fork`, `run` y `exit`,
y comprueba `hello.txt`, `hello from tmpfs`, `pid 1`, los dos marcadores del
ciclo fork/wait (`child pid 2` y `wait pid=2 status=7`, en cualquier orden), los
dos del ciclo fork/exec/wait (`hello from exec` y `run: status=0`, en cualquier
orden) y `kernel: userland exit status=0`. Tras `fork` y `run` espera ambos
marcadores y el prompt siguiente antes de enviar el comando siguiente. Usa solo
la biblioteca estándar de Python 3, sin `pexpect`.

Con `BUSYBOX=1` y el fixture local `userland/build/busybox` presente, el smoke
añade, justo después de `run` y antes de `exit`, la secuencia `bb`,
`bb echo hello`, `bb cat /hello.txt`, `bb ls /` y `bsh`. Exige el banner
`BusyBox v1.35.0` para `bb`; `hello` y `bb: status=0` para `echo`;
`hello from tmpfs` y `bb: status=0` para `cat`. Los marcadores de `ls`
(`hello.txt` y `bb: status=0`) son diagnósticos: si faltan, el smoke reporta
el log serie y continúa. Cada comando espera el prompt antes de enviar el
siguiente, de modo que se miden todos los applets aunque uno anterior no
cumpla sus marcadores; los fallos obligatorios se acumulan y se reportan al
final. Si un applet cuelga y no aparece `bb: status` ni el prompt, el smoke
falla e imprime el diagnóstico. Para `bb echo hello` el
marcador de `hello` va delimitado por saltos de línea para no confundirlo con
la línea de comando que la shell ecoa. `bsh` ejecuta ash no interactiva con
argv fijo (`busybox sh -c "echo hi"`), espera el prompt y exige `hi` y
`bsh: status=0`; si ash necesita syscalls ausentes el fallo no se oculta: se
acumula y se reporta con el final del log serie. Si el binario no existe o
`BUSYBOX=0` (por defecto), la secuencia no se envía y el flujo normal no
cambia. El fixture no se versiona (`userland/build/` está ignorado); el kernel
lo empaqueta con `build.sh` y el stub UEFI lo lee gracias a su heap bump
estático de 16 MiB (busybox hace que el cpio pase de ~35 KB a ~1.2 MB).

El kernel registra `kernel: enosys <nr>` una sola vez por número (bitset de
512) cuando una syscall no está implementada, sin cambiar el retorno
`-ENOSYS`. Con `BUSYBOX=1` esa secuencia es el diagnóstico principal. `bb` sin
argumentos ya imprime el banner y sale con 0; los applets y ash pueden
necesitar syscalls todavía no implementadas y fallar o no progresar. El smoke
no oculta el log: `SERIAL_LOG=<ruta>` guarda la consola serie cruda y los
fallos imprimen el final del log. La secuencia exacta de ENOSYS se lee del log
de cada ejecución.

Con el kernel actual, busybox 1.35.0 y QEMU/TCG, `dup2` (33) ya no aparece en
la secuencia de `kernel: enosys`: `dup`/`dup2`/`dup3` están implementados con la
tabla de fds por proceso. `bb` imprime el banner y sale con 0; `bb echo hello`,
`bb cat /hello.txt`, `bb ls /` y `bsh` salen con 0 y ningún comando cuelga; los
marcadores obligatorios y los diagnósticos del smoke pasan. El smoke ash
interactivo provoca `readlink` (89) al resolver el `PATH`, que ash tolera.

`qemu/ash-smoke.py` es el test e2e permanente de aceptación F1 con la ash
interactiva de busybox. Arranca la misma ESP, espera `kernel> `, entra con
`bb sh` y ejecuta `ls /`, `cat /hello.txt`, `ls -l /hello.txt`, `echo hi`,
el pipeline `echo pipe | cat` (`pipe`/`pipe2`, `fork`, `dup2` sobre ambos
extremos), `ls / | head -n 1` cuando el symlink `head` existe en el initramfs
empaquetado, un pipeline `busybox dd if=/dev/zero bs=4096 count=2 |
busybox cat >/dev/null` cuando dd está disponible (llena el pipe de 4 KiB y
bloquea el segundo write hasta que cat drena), las redirecciones
`echo redir > /tmp/redir`, `cat /tmp/redir`, `echo x > /dev/null` y
`cat /dev/null`, `ls /dev`, `mount -t proc proc /proc`, `ls /proc`,
`cat /proc/version`, `umount /proc` y `exit`. Exige `hello.txt`, `hello from
tmpfs`, el modo `-rw-r--r--` y el tamaño 17 de `ls -l`, `hi`, `pipe`, `bin`,
`redir`, `null` y `zero`, `uptime` y `version`, `Linux version` y, al salir,
`bb: status=0` y el prompt `kernel> `. También
falla si el arranque de ash imprime `can't access tty; job control turned off`:
con `TIOCGPGRP`/`TIOCSPGRP` y grupos de proceso, ash se convierte en el grupo
de primer plano y activa job control. Para
`cat /dev/null` comprueba además que entre el comando y el prompt solo quede
espacio en blanco (sin salida). Tras cada comando espera el prompt de ash;
acepta los formatos `/ # `, `/proc # ` y `# ` (el prompt puede incluir el cwd).
Las redirecciones cubren `open` con `O_CREAT|O_TRUNC`, `dup2` sobre stdout y
`O_TRUNC` ignorado en `/dev/null`. Reutiliza el driver de
`interactive-smoke.py` mediante `importlib` (`QemuSession`/`AnsiFilter`), usa
solo la biblioteca estándar y no depende de `pexpect`. Si
`userland/build/busybox` no existe imprime
`ash-smoke: skipped (busybox fixture missing)` y sale con 0; el fixture es
opcional y no se versiona. Variables: `OVMF_CODE`, `OVMF_VARS`, `QEMU`,
`TIMEOUT` (global), `ACCEL` y `SERIAL_LOG` (opcional). En fallo imprime las
últimas 40 líneas de la consola, termina QEMU y borra el tmpfile de variables
OVMF; en éxito imprime `ash-smoke: OK`. Limitaciones: la entrega de `SIGCHLD`
es mínima; `SIGINT` se entrega por la consola (`Ctrl-C`), pero este smoke no
ejerce la suspensión: `SIGTSTP`/`SIGCONT` se cubren en `job-smoke.py` y
`ptyjob-smoke.py`. El aviso de tty ya no aparece.

`qemu/signal-smoke.py` es el test e2e de señales básicas y `Ctrl-C`. Arranca
la misma ESP, espera `kernel> `, ejecuta `sig` y exige `sig handler ok`,
`sig ignore ok` y `sig: status=0` (en cualquier orden) más el prompt siguiente:
el builtin hace `fork` + `execve("/bin/sig")` y el fixture cubre
`rt_sigaction`/`rt_sigreturn` con `SIGUSR1`, `SIG_IGN` para `SIGTERM`, `kill`
sobre el propio proceso y el estado de salida cosechado con `wait4`. Después
entra en la ash interactiva con `bb sh`, envía `cat\r`, espera 0,8 s y escribe
el byte crudo `0x03` (`VINTR`, `Ctrl-C`) directamente en el stdin de QEMU, sin
el `\r` que añade el driver, para que la consola entregue `SIGINT` al grupo de
primer plano; exige que vuelva el prompt `# `, ejecuta `echo after\r` y
comprueba la salida `after` y el prompt, sale de ash con `exit\r` y exige
`bb: status=0` y `kernel> `, y por último `exit\r` con
`kernel: userland exit status=0`. Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` con `importlib`, usa solo la biblioteca estándar y no
depende de `pexpect`. Variables: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT`
(global), `ACCEL` y `SERIAL_LOG` (opcional). En fallo imprime las últimas 40
líneas de la consola, termina QEMU y borra el tmpfile de variables OVMF; en
éxito imprime `signal-smoke: OK`. Necesita que la imagen incluya busybox
(`bb sh`), es decir, que el fixture `userland/build/busybox` exista al generar
la ESP. Limitaciones: este smoke no cubre la suspensión con `SIGTSTP` ni `SIGCONT`;
eso lo hacen `job-smoke.py` y `ptyjob-smoke.py`. `kill` y `tgkill` usan el
modelo de un hilo por grupo (sin hilos reales) y `SIGKILL` no se prueba aquí
porque no se puede capturar ni ignorar.

`qemu/poll-smoke.py` es el test e2e de `poll`/`ppoll` con bloqueo y de la
familia `epoll` básica. Arranca la misma ESP, espera `kernel> `, envía `poll` y
exige `poll ok`, `epoll ok`, `poll: status=0` (en cualquier orden) y el prompt
siguiente. El builtin hace `fork` + `execve("/bin/polltest")`; el fixture crea
un pipe, deja al hijo girando en ring 3 hasta que el padre está bloqueado en
`poll(read_fd, POLLIN, -1)`, espera la escritura del hijo, verifica el payload,
repite el intercambio con `epoll_create1`/`epoll_ctl(ADD)`/`epoll_wait(-1)` y
verifica `data`. El padre cosecha con `wait4(WNOHANG)` + `sched_yield` e
imprime `poll: status=0`. Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` con `importlib`, usa solo la biblioteca estándar y no
necesita busybox. Variables: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT`
(global), `ACCEL` y `SERIAL_LOG` (opcional). En fallo imprime las últimas 40
líneas de la consola, termina QEMU y borra el tmpfile de variables OVMF; en
éxito imprime `poll-smoke: OK`. Limitaciones: el timeout positivo usa ticks
nominales del LAPIC (precisión de un tick, sin calibrar), no hay
`epoll_create`, `EPOLLET`, `EPOLLONESHOT`, `eventfd` ni anidamiento de epoll, y
`ppoll` ignora la máscara de señales (las señales pendientes siguen cortando
con `EINTR`).

`qemu/preempt-smoke.py` es el test e2e de la preempción por timer. Arranca la
misma ESP, espera `kernel> `, envía `spin` y exige `spin: parent alive`,
`spin done`, `spin: status=0` y al menos una línea `kernel: preempt `; por
último envía `exit` y comprueba `kernel: userland exit status=0`. El builtin
`spin` hace `fork` + `execve("/bin/spin")`: el hijo ejecuta 300M iteraciones de
usuario sin syscalls y el padre imprime `spin: parent alive` y hace polling con
`wait4(WNOHANG)` + `sched_yield`. Sin preempción el padre no vuelve a ejecutar
hasta que el hijo termina, así que la línea `kernel: preempt` solo aparece si el
timer desaloja al hijo. Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` con `importlib`, usa solo la biblioteca estándar y no
necesita busybox. El `TIMEOUT` es global (60 s por defecto); en fallo imprime
las últimas 40 líneas de la consola, termina QEMU y borra el tmpfile de
variables OVMF. Su éxito se anuncia como `preempt-smoke: OK`.

`qemu/fpu-smoke.py` es el test e2e del estado FPU/SSE por tarea. Arranca la
misma ESP, espera `kernel> `, envía `fpu` y exige `fpu ok` y
`fpu: status=0` (en cualquier orden) y el prompt `kernel> ` siguiente; después
envía `exit` y comprueba `kernel: userland exit status=0`. El builtin `fpu`
hace `fork` + `execve("/bin/fpu")`: el hijo carga ocho patrones de 16 bytes en
XMM0..XMM7 con SSE2 `movdqu`, los mantiene vivos durante 1000 `sched_yield` y
un spin largo sin syscalls, y verifica la copia guardada. El padre espera con
`wait4(WNOHANG)` + `sched_yield` e imprime `fpu: status=0`. Para pasar, el
kernel debe habilitar SSE en ring 3 (`CR4.OSFXSR`) y guardar/restaurar XMM por
tarea con `FXSAVE`/`FXRSTOR` tanto en syscalls como en la preempción por timer;
si falta, el hijo imprime `fpu mismatch` y sale con 1 (o sufre `#UD` en el
primer `movdqu`) y el smoke falla. Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` con `importlib`, usa solo la biblioteca estándar y no
necesita busybox. Variables: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT`
(global), `ACCEL` y `SERIAL_LOG` (opcional). En fallo imprime las últimas 40
líneas de la consola, termina QEMU y borra el tmpfile de variables OVMF; en
éxito imprime `fpu-smoke: OK`. Limitación: no hay XSAVE/AVX; `CR4.OSXSAVE` se
limpia, una instrucción AVX provoca `#UD` y el fixture solo usa SSE2 (XMM), no
YMM.

`qemu/high-smoke.py` es el test e2e de la región alta de usuario del gate
dinámico de F2. Arranca la misma ESP, espera `kernel> `, envía `highmem` y
exige `highmem: ok` y `highmem: status=0` (en cualquier orden) más el prompt
siguiente. El builtin hace `fork` + `execve("/bin/highmem")`; el fixture usa
`mmap` anónimo dentro de la región alta (base `0x0000_0010_0000_0000`, 256 MiB),
escribe y relee un patrón en cada página, exige `EINVAL` para
`PROT_WRITE|PROT_EXEC`, comprueba con `fork` + `wait4` que un hijo que escribe
una página read-only y otro que lee una página desmunmapada mueren con
`SIGSEGV`, exige `EFAULT` (-14) al pasar una dirección alta sin mapear a
`write(1, ...)`, valida `MAP_FIXED` en `USER_HIGH_BASE+0x0100_0000` y termina
con `highmem: ok`. El padre cosecha con `wait4(WNOHANG)` + `sched_yield` e
imprime `highmem: status=0`; si el fixture muere por señal, añade
`raw=<status>` para que el smoke lo distinga de una salida normal. Reutiliza
`QemuSession`/`AnsiFilter` de `interactive-smoke.py` con `importlib`, usa solo
la biblioteca estándar y no necesita busybox. Variables: `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global), `ACCEL` y `SERIAL_LOG` (opcional). En
fallo imprime las últimas 40 líneas de la consola, termina QEMU y borra el
tmpfile de variables OVMF; en éxito imprime `high-smoke: OK`. No debe
ejecutarse contra un kernel sin la región alta: el fixture imprime
`highmem: fail` y el smoke falla. El paso sigue verde en la matriz.

`qemu/filemap-smoke.py` es el test e2e del `mmap` file-backed y del `CpioFs`
del initramfs del Bloque 2 de F2, ampliado en F2.1 con pins compartidos.
Arranca la misma ESP, espera `kernel> `, envía `filemap` y exige
`filemap: ok` y `filemap: status=0` (en cualquier orden) más el prompt
siguiente. El builtin hace `fork` + `execve("/bin/filemap")`; el fixture monta
`/proc`, mapea `/hello.txt` (tmpfs) en solo lectura, comprueba el prefijo
`hello from tmpfs\n` y lo desmapea, exige `EINVAL` para un `offset` no alineado
y para `MAP_SHARED|PROT_WRITE`, y después mapea `/usr/bin/hello-dyn` desde el
`CpioFs` montado en `/usr` con `PROT_READ|PROT_EXEC` y verifica el magic ELF.
Con `CpioFs`, además lee `PageCacheRefs:` de `/proc/meminfo`, comprueba que el
mapeo añade un pin, que otro `mmap` `MAP_SHARED` de solo lectura lo comparte,
que `mprotect(PROT_WRITE)` sigue devolviendo `EINVAL`, que el hijo de `fork`
hereda el pin compartido y que `munmap` lo libera; imprime
`filemap: share ok`. Si `/usr/bin/hello-dyn` no existe (`open` devuelve
`ENOENT`), el fixture imprime `filemap: cpio skip`; el smoke lo acepta y lo
registra en el log sin fallar, de modo que el camino tmpfs se valida aunque el
kernel aún no haya montado el cpio. Si aparece `filemap: cpio ok`, el smoke
exige también `filemap: share ok`. El padre cosecha con `wait4(WNOHANG)` +
`sched_yield` e imprime `filemap: status=0`; si el fixture muere por señal,
añade `raw=<status>`. Reutiliza
`QemuSession`/`AnsiFilter` de `interactive-smoke.py` con `importlib`, usa solo
la biblioteca estándar y no necesita busybox. Variables: `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global), `ACCEL` y `SERIAL_LOG` (opcional). En
fallo imprime las últimas 40 líneas de la consola, termina QEMU y borra el
tmpfile de variables OVMF; en éxito imprime `filemap-smoke: OK`.

`qemu/dyn-smoke.py` es el test e2e del Bloque 3 de F2
(`PT_INTERP`, `ET_DYN`, auxv y `ld.so`). Arranca la misma ESP, espera
`kernel> `, envía `dyn` y exige `hello dynamic` y `dyn: status=0` (en cualquier
orden) más el prompt siguiente. El builtin `dyn` de la shell hace `fork` +
`execve(59, "/usr/bin/hello-dyn", argv, NULL)`; el fixture es un `ET_DYN`
dinámico cuyo `PT_INTERP` es `/lib64/ld-linux-x86-64.so.2`, imprime
`hello dynamic\n` y sale con 0, y el padre cosecha con `wait4(WNOHANG)` +
`sched_yield` e imprime `dyn: status=<code>` (con ` raw=<status>` si el hijo
muere por señal). El builtin vive en `userland/shell.rs`; no hay un binario
`/bin/dyn` en el cpio. Antes de arrancar, el smoke inspecciona
`EFI/BOOT/initramfs.cpio` (formato `newc`) y falla con un mensaje claro si falta
la closure dinámica (`usr/bin/hello-dyn`, `lib64/ld-linux-x86-64.so.2` o
`usr/lib/libc.so.6`). Si el `execve` devuelve `ENOENT` (2, `dyn: exec error 2`)
el error indica que el binario o el intérprete no están visibles en la imagen;
si devuelve `ENOEXEC` (8, `dyn: exec error 8`) indica que el loader todavía no
acepta `PT_INTERP`/`ET_DYN`. Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` con `importlib`, usa solo la biblioteca estándar y no
necesita busybox. Variables: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT`
(global), `ACCEL` y `SERIAL_LOG` (opcional). En fallo imprime las últimas 40
líneas de la consola, termina QEMU y borra el tmpfile de variables OVMF; en
éxito imprime `dyn-smoke: OK`. Se ejecuta en la matriz con `DYN=1` (por
defecto). No debe ejecutarse contra un kernel sin el loader dinámico integrado:
falla con `ENOEXEC`, `ENOENT` o marcadores ausentes.

`qemu/bash-smoke.py` es el test e2e del Bloque 4 de F2 (`bash` y
coreutils dinámicos). Arranca la misma ESP, espera `kernel> `, envía `bash` y
exige `bash-ok`, `pipe-ok` y `bash: status=0` (en cualquier orden, con salto de
línea final) más el prompt siguiente. El builtin `bash` de la shell hace `fork`
+ `execve(59, "/usr/bin/bash", ["bash", "-c", "echo bash-ok; echo pipe-ok |
cat; ls /usr | head -n 1"], NULL)`; bash usa `ld.so`, `libc`, readline y
ncurses, crea un pipe, ejecuta `cat` y `ls | head` y sale con 0, y el padre
cosecha con `wait4(WNOHANG)` + `sched_yield` e imprime
`bash: status=<code>` (con ` raw=<status>` si el hijo muere por señal). Antes de
arrancar, el smoke inspecciona `EFI/BOOT/initramfs.cpio` (formato `newc`) y
falla con un mensaje claro si falta la closure de bash/coreutils
(`usr/bin/bash`, `lib64/ld-linux-x86-64.so.2`, `usr/lib/libc.so.6`,
`usr/lib/libreadline.so.8`, `usr/lib/libncursesw.so.6`, `usr/lib/libcap.so.2`,
`usr/bin/cat`, `usr/bin/ls` o `usr/bin/head`). Si el `execve` devuelve `ENOENT`
(2, `bash: exec error 2`) el error indica que el binario, el intérprete o una
biblioteca no están visibles en la imagen; si devuelve `ENOEXEC` (8,
`bash: exec error 8`) indica que el loader todavía no acepta `PT_INTERP`/
`ET_DYN`. Reutiliza `QemuSession`/`AnsiFilter` de `interactive-smoke.py` con
`importlib`, usa solo la biblioteca estándar y no necesita busybox. Variables:
`OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (global), `ACCEL` y `SERIAL_LOG`
(opcional). En fallo imprime las últimas 40 líneas de la consola, termina QEMU
y borra el tmpfile de variables OVMF; en éxito imprime `bash-smoke: OK`. Se
ejecuta en la matriz con `BASH=1` (por defecto). No debe ejecutarse contra un
kernel sin el loader dinámico integrado: falla con `ENOEXEC`, `ENOENT` o
marcadores ausentes.

`qemu/pty-smoke.py` es el test e2e del Bloque 6 de F2 (`/dev/pts`). Arranca la misma ESP, espera `kernel> `,
envía `pty` y exige `pty-ok`, `pty: ok` y `pty: status=0` (en cualquier orden)
más el prompt siguiente. El builtin `pty` de la shell hace `fork` +
`execve(59, "/bin/pty", ["pty", NULL])`; el fixture abre `/dev/ptmx` con
`O_RDWR`, desbloquea el esclavo con `ioctl(TIOCSPTLCK)` y obtiene `N` con
`ioctl(TIOCGPTN)`, construye `/dev/pts/<N>` en un buffer fijo, abre el esclavo
y hace `fork`. El hijo llama a `setsid`, `ioctl(slave, TIOCSCTTY, 0)` y
`dup2(slave, 0/1/2)`, cierra ambos fds y ejecuta `/usr/bin/bash` con
`["bash", "-i", NULL]` y entorno `["TERM=dumb", "PS1=pty$ ", NULL]`. El padre
cierra el esclavo, escribe `echo pty-ok\n` al maestro, refleja el transcript
del PTY en la consola y lee con `poll` (timeout acotado por intentos) hasta
ver el eco de la línea y la salida `pty-ok`; después escribe `exit\n`, cosecha
con `wait4(WNOHANG)` + `sched_yield` e imprime `pty: ok\n`. Cualquier fallo de
`open`/`ioctl` produce `pty: fail <step> <errno>` (por ejemplo
`pty: fail open-master 2` si falta `/dev/ptmx`) y sale con 1. Antes de
arrancar, el smoke inspecciona `EFI/BOOT/initramfs.cpio` (formato `newc`) y
falla con un mensaje claro si falta `bin/pty` o la closure de bash
(`usr/bin/bash`, el intérprete `ld-linux-x86-64.so.2`, `libc.so.6`, readline
o ncursesw). Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` con `importlib`, usa solo la biblioteca estándar y no
necesita busybox. Variables: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT`
(global), `ACCEL` y `SERIAL_LOG` (opcional). En fallo imprime las últimas 40
líneas de la consola, termina QEMU y borra el tmpfile de variables OVMF; en
éxito imprime `pty-smoke: OK`. Se ejecuta en la matriz con `PTY=1` (por
defecto) y falla con `pty: fail open-master`, `open-slave` o `ptnum` si el
kernel no expone `/dev/ptmx`, `/dev/pts/N` o los ioctls. Limitación: este smoke
solo valida el eco y `exit`; el job control de `bash -i` se prueba en
`ptyjob-smoke.py`.

`qemu/job-smoke.py` es el test e2e del job control de F2.1 sin PTY. Arranca la
misma ESP, espera `kernel> `, envía `job` y exige `job: ok\n` y
`job: status=0\n` (en cualquier orden) más el prompt siguiente. El builtin hace
`fork` + `execve("/bin/job")`; el fixture crea un hijo que gira en ring 3, lo
mete en su propio grupo con `setpgid`, lo para con `SIGSTOP` al grupo y espera
el estado `WUNTRACED` (`0x7f` y señal 19), lo reanuda con `SIGCONT` y espera
`WCONTINUED` (`0xffff`), lo vuelve a parar y finalmente lo mata con `SIGKILL`
al grupo y comprueba el estado de señal 9. Reutiliza `QemuSession`/`AnsiFilter`
de `interactive-smoke.py` con `importlib`, usa solo la biblioteca estándar y no
necesita busybox. Variables: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT`
(global), `ACCEL` y `SERIAL_LOG` (opcional). En fallo imprime las últimas 40
líneas de la consola, termina QEMU y borra el tmpfile de variables OVMF; en
éxito imprime `job-smoke: OK`. Se ejecuta en la matriz con `JOB=1` (por
defecto) después de `xattrflock`.

`qemu/ptyjob-smoke.py` es el test e2e del job control sobre PTY de F2.1.
Arranca la misma ESP, espera `kernel> `, envía `ptyjob` y exige `ptyjob: ok\n` y
`ptyjob: status=0\n` más el prompt siguiente. El fixture `/bin/ptyjob` abre
`/dev/ptmx`, desbloquea el esclavo y obtiene `N`, ejecuta `bash -i` sobre
`/dev/pts/<N>` con `setsid`/`TIOCSCTTY`/`dup2` y desde el maestro valida, en
este orden: prompt `job$ `, eco y salida de `echo`, `trap ... WINCH` con
`TIOCSWINSZ` 40x120, Ctrl-Z sobre un `bash -c 'while :; do :; done'`,
`jobs | grep Stopped`, `bg`, `jobs | grep Running`, `fg`, segundo Ctrl-Z y
`bg`, `kill -9 %1; wait %1` y `exit`. Antes de arrancar, el smoke inspecciona
`EFI/BOOT/initramfs.cpio` (formato `newc`) y falla si faltan `bin/ptyjob`,
`usr/bin/bash`, el intérprete, `libc`, readline o ncursesw. Reutiliza
`QemuSession`/`AnsiFilter` de `interactive-smoke.py` con `importlib`, usa solo
la biblioteca estándar y no necesita busybox. Variables: `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global), `ACCEL` y `SERIAL_LOG` (opcional). En
fallo imprime las últimas 40 líneas de la consola, termina QEMU y borra el
tmpfile de variables OVMF; en éxito imprime `ptyjob-smoke: OK`. Se ejecuta en
la matriz con `PTYJOB=1` (por defecto) después de `pty`. No envía `Ctrl-C`:
ese camino lo cubre `signal-smoke.py`.

`userland/pthread.c` es el fixture del Bloque 7 (hilos reales y futex
compartido). Es C con glibc: crea dos hilos con `pthread_create` que
incrementan un contador protegido con `pthread_mutex_lock`/`unlock` 10000 veces
cada uno, hace `pthread_join` de ambos y comprueba que el total es 20000
(marcador `pthread: join ok`); después crea un hilo que espera con
`pthread_mutex`/`pthread_cond_wait`, el principal hace `pthread_cond_signal` y
espera el `pthread_join` del hilo (marcador `pthread: cond ok`). Termina con
`pthread: ok` y estado 0; cualquier fallo imprime `pthread: fail <step>` y sale
con 1. No usa rutas locales ni variables de entorno obligatorias. `build.sh`
lo compila con `gcc`/`cc -O2 -pthread` (enlazado dinámico normal, interpreter
`/lib64/ld-linux-x86-64.so.2`, `NEEDED libc.so.6`) solo cuando existe
`cache/rootfs`; lo empaqueta como `usr/bin/pthread` y valida el ELF con
`readelf`. Si no hay compilador imprime `pthread: fixture omitido (sin gcc)` y
el build sigue en verde; si falta `cache/rootfs` avisa
`pthread: fixture omitido (sin cache/rootfs)`. El fixture no necesita
`libpthread.so.0`: glibc 2.34+ incluye pthread en `libc.so.6`.

`qemu/pthread-smoke.py` es el test e2e del Bloque 7. Arranca la
misma ESP, espera `kernel> `, envía `pthread` y exige `pthread: join ok`,
`pthread: cond ok`, `pthread: ok` y `pthread: status=0` (en cualquier orden)
más el prompt siguiente. El builtin `pthread` de la shell hace `fork` +
`execve(59, "/usr/bin/pthread", ["pthread", NULL])`; el padre cosecha con
`wait4(WNOHANG)` + `sched_yield` e imprime `pthread: status=<code>` (con
` raw=<status>` si el hijo muere por señal). Antes de arrancar, el smoke
inspecciona `EFI/BOOT/initramfs.cpio` y falla con un mensaje claro si falta
`usr/bin/pthread`, `lib64/ld-linux-x86-64.so.2` o `usr/lib/libc.so.6`; un
`pthread: exec error 2` se reporta como fixture/intérprete/libc no visible y un
`pthread: exec error 8` como loader sin `PT_INTERP`/`ET_DYN`. Un
`pthread: fail <step>` del guest se reporta como falta de
`CLONE_THREAD`/`CLONE_VM`, futex compartido o `exit_group`. Reutiliza
`QemuSession`/`AnsiFilter` de `interactive-smoke.py` con `importlib`, usa solo
la biblioteca estándar, no necesita busybox y acepta `OVMF_CODE`, `OVMF_VARS`,
`QEMU`, `TIMEOUT` (global), `ACCEL` y `SERIAL_LOG` (opcional). En fallo imprime
las últimas 40 líneas de la consola, termina QEMU y borra el tmpfile de
variables OVMF; en éxito imprime `pthread-smoke: OK`. Se ejecuta en la matriz
con `PTHREAD=1` (por defecto) después del PTYJOB; si el fixture no se pudo
compilar (sin `gcc` o sin `cache/rootfs`), la matriz lo omite con un aviso. No
debe ejecutarse contra un kernel sin hilos reales: falla con `pthread: fail` o
marcadores ausentes.

`userland/build.sh` copia la closure dinámica mínima desde `cache/rootfs` del
workspace al initramfs cuando ese directorio existe: `usr/bin/hello-dyn`,
`lib64/ld-linux-x86-64.so.2`, `lib/ld-linux-x86-64.so.2`, `usr/lib/libc.so.6`
y, si existen, `usr/lib/ld-linux-x86-64.so.2` y `usr/lib/libm.so.6`. Desde el
Bloque 4 añade además `usr/bin/bash`, `ls`, `cat`, `grep`, `sort`, `wc`,
`head`, `env`, `id`, `uname`, `echo`, `pwd`, `true`, `false` y `sleep` (solo
los que existan en la cache) y las bibliotecas `libreadline.so.8`,
`libncursesw.so.6`, `libcap.so.2` y `libpcre2-8.so.0`. Conserva symlinks y
modos con `cp -a`, crea los directorios necesarios, informa
`cache rootfs: incluida (N archivos, M de bash/coreutils)` o
`cache rootfs: no encontrada` y nunca copia el rootfs completo (27 MB). Si la
cache trae bash, la verificación del cpio exige `usr/bin/bash` y
`usr/lib/libreadline.so.8`; si falta alguno, avisa de que `bash-smoke.py`
fallará. El cpio resultante incluye esos ficheros para que el kernel pueda
montar el initramfs como `CpioFs` en `/usr`, `/lib` y `/lib64`. El fixture
estático `bin/pty` (desde `userland/pty.rs`) se empaqueta siempre; además
`pty-smoke.py` exige `usr/bin/bash` y la closure de readline/ncursesw. Los
fixtures `bin/job` (`userland/job.rs`) y `bin/ptyjob` (`userland/ptyjob.rs`)
también se empaquetan siempre; `ptyjob-smoke.py` exige `bin/ptyjob` y la misma
closure de bash. `build.sh` verifica `bin/job`, `bin/pty` y `bin/ptyjob` en el
cpio como el resto de fixtures. Desde el
Bloque 7, cuando existen `gcc`/`cc` y `cache/rootfs`, compila
`userland/pthread.c` con `-O2 -pthread` en `build/pthread.elf`, lo copia a
`usr/bin/pthread`, comprueba con `readelf` que es un ELF dinámico con
interpreter `/lib64/ld-linux-x86-64.so.2` y `NEEDED libc.so.6`, y exige
`usr/bin/pthread` en el cpio; si no hay compilador avisa
`pthread: fixture omitido (sin gcc)` sin romper el build.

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
`interactive-smoke.py` vía `importlib` y usa solo la biblioteca estándar. El
kernel debe integrar `kernel-fs::partition::read_partitions` y montar la
primera partición en `/mnt`; con busybox, además, debe exponer `/dev/vda1`
como block special file y aceptar el montaje por fuente. Sin busybox solo se
valida `/mnt`; con busybox, el smoke exige además el nodo de bloque y el
montaje por fuente.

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
éxito imprime `dhcp-smoke: OK`. Limitaciones: la sonda aplica un solo DNS (el
primer servidor del ACK) y no hace renovación ni rebinding tras el arranque.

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
Limitaciones: la red user-mode es estática (`10.0.2.15/24`, puerta de enlace
`10.0.2.2`), el fixture no reintenta `EAGAIN` en `sendto` y el kernel no
implementa `O_NONBLOCK` ni `MSG_DONTWAIT`.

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
imprime `tcp-smoke: OK`. Limitaciones: solo cubre el cliente TCP; no hay
retransmisión, temporizadores ni ventana dinámica, y la configuración de red
sigue siendo estática.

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
`userland/build/tcp-server.elf`. Limitaciones: no cubre retransmisión/RTO,
temporizadores ni ventana dinámica; el `SOCK_NONBLOCK` de `accept4` se guarda
en el descriptor aceptado pero las lecturas siguen bloqueando.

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
`xpm-aur`, la descarga/instalación de paquetes por HTTP, TLS ni las firmas GPG;
la sincronización y búsqueda de la base de datos HTTP se cubren en
`xpm-net-smoke.py`.

`qemu/xpm-net-smoke.py` es el smoke e2e de F3.2-a/b para la sincronización,
búsqueda de la base de datos de `xpm` por HTTP. Genera un repositorio `xaudit` a
partir del paquete externo
`cache/xpm/xpm-local/share/xaudit-hello-1.0.0-1-x86_64.xp`: escribe `xaudit.db`
(tar gzip determinista con la entrada `xaudit/xaudit-hello 1.0.0-1`) y sirve el
repositorio en `0.0.0.0:45680`. Arranca QEMU con red user-mode y virtio-net
legacy (`10.0.2.2` como host), inyecta `userland/xpm-net.sh` en una copia
temporal del initramfs de la ESP y ejecuta el script con `bb sh`; la ESP
versionada no se modifica y el temporal se borra al terminar. El guest configura
una raíz temporal y el repositorio `http://10.0.2.2:45680`, ejecuta el binario
pristine `/usr/opt/xpm/bin/xpm -Sy` y `-Ss xaudit-hello`, y el smoke exige
`XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, la entrada
`xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`; en éxito anuncia
`xpm-net-smoke: OK`. No instala paquetes: la descarga e instalación por HTTP
siguen pendientes (el camino actual falla después de extraer el paquete), igual
que TLS y la verificación GPG; el repositorio se sirve en HTTP plano y la
configuración usa `sig_level = "never"` y `database_sig_level = "never"`.
Requiere `cache/xpm/xpm-local`, busybox (`bb sh`) y el puerto 45680 libre; el
script se omite si falta la cache o el fixture busybox, y la matriz también lo
omite si falta `python3`. Variables: las comunes más `SERIAL_LOG` (opcional); `TIMEOUT`
es de 240 s por defecto. Se ejecuta en la matriz con `XPMNET=1` (por defecto),
después de `xpm` y antes de `job`.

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

`run` hace `fork` y el hijo ejecuta `execve("/bin/echo", ["echo", "hello",
"from", "exec"], NULL)`, que imprime `hello from exec\n`; el padre espera y
escribe `run: status=0\n`. Syscalls que el kernel debe soportar para el smoke
interactivo:

| Syscall | Número | Uso en el smoke |
|---|---|---|
| `read` | 0 | lectura de la shell |
| `write` | 1 | salida de los builtins, `fork` y `run` |
| `close` | 3 | `ls` y `cat` |
| `sched_yield` | 24 | espera no bloqueante del padre en `fork` |
| `getpid` | 39 | `pid` y el hijo de `fork` |
| `fork` | 57 | `fork` y `run` |
| `execve` | 59 | `run` ejecuta `/bin/echo`; `bsh` ejecuta `/bin/busybox` |
| `exit` | 60 | hijo de `fork` y `exit` de la shell |
| `wait4` | 61 | `fork`, `run` y `bsh` |
| `getdents` | 78 | `ls` (formato clásico) |
| `ioctl` | 16 | ash: termios, `TIOCGWINSZ` y `TIOCGPGRP`/`TIOCSPGRP` |
| `getdents64` | 217 | `ls` |
| `openat` | 257 | `ls` y `cat` |
| `statx` | 332 | coreutils/glibc cuando lo usan; cubierto por tests de host |

`bsh` usa además `rt_sigaction` (13), `rt_sigprocmask` (14) y `getcwd` (79),
ya implementadas. La entrega de `SIGCHLD` es mínima; los grupos/sesiones y el
pgrp de consola existen y `kill`/`tgkill` entregan señales básicas (`SIGUSR1`,
`SIGTERM` y `SIGINT` por `Ctrl-C`). `SIGSTOP`/`SIGCONT` se cubren en
`job-smoke.py` y `ptyjob-smoke.py`; ash activa job control y sale con 0.

`qemu/matrix-smoke.sh` ejecuta el smoke con TCG y, si existe y es accesible
`/dev/kvm`, también con KVM; después corre el smoke de fbcon (`FBCON=0` lo
omite; también se omite si falta `python3` o si la entrada no es una ESP),
el smoke virtio (blk + rng)
(`VIRTIO=0` lo omite; si falta `python3` se omite con un aviso), el smoke ext4
(`EXT4=0` lo omite), el smoke ext4 RW (`EXT4RW=0` lo omite), el smoke MBR/GPT de particiones (`PARTITION=0` lo omite;
si falta `python3`, `sfdisk`, `sgdisk` o `mkfs.ext4` se omite con un aviso),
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
45679 está ocupado), el smoke del servidor TCP pasivo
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
sincronización y búsqueda HTTP de la base de datos de xpm
`qemu/xpm-net-smoke.py` después del xpm (`XPMNET=0` lo omite; si falta
`python3`, `cache/xpm/xpm-local` o el fixture busybox se omite con un aviso;
falla si el puerto 45680 está ocupado o si faltan los marcadores), el smoke de
stop/continue `qemu/job-smoke.py`
después del xpm-net (`JOB=0` lo omite; si falta `python3` se omite con un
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
xattrflock, mknod, dhcp, net, tcp, tcp-server, 9p, persist, xpm, xpm-net, job,
dyn, bash, pty, ptyjob y pthread usan `ACCEL=tcg` y heredan `TIMEOUT`. El smoke partition falla si falta
`partition-smoke.py` o si el kernel aún no lee la tabla y monta la primera
partición en `/mnt`; se omite con `PARTITION=0` o si faltan
`sfdisk`/`sgdisk`/`mkfs.ext4`. Con busybox exige además `/dev/vda1` como block
special file y el montaje por fuente; sin busybox esos checks se omiten. El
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
`XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, la entrada
`xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`, y anuncia
`xpm-net-smoke: OK`. No instala paquetes: solo sincroniza y busca en la base de
datos HTTP. El smoke mknod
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
smoke tcp-server falla si falta `tcp-server-smoke.py`, si el puerto TCP 45679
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
La matriz F0/L0 y el boceto de GitHub Actions están en `ci/`.

## Uso

```bash
# Desde el workspace
cargo xtask image
cargo xtask screenshot

# Matriz: TCG + KVM (si /dev/kvm) + fbcon + virtio + ext4 + ext4 rw +
# partition + overlay + interactivo + ash + signal + poll + preempt + fpu +
# fbcon + drm + gpu + compositor + input + high + filemap + fsmeta + fsat +
# xattrflock + mknod + net + tcp + 9p + persist + xpm + xpm-net + job + dyn +
# bash + pty + ptyjob + pthread + screenshot
bash repos/kernel-tests/qemu/matrix-smoke.sh

# Solo el smoke, sin screenshot
SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Solo el smoke de la consola de framebuffer (F4.0 preview)
python3 repos/kernel-tests/qemu/fbcon-smoke.py

# Solo el compositor F4.3 (kernel-gfx sobre dumb buffer + ADDFB2/SETCRTC/flip)
python3 repos/kernel-tests/qemu/compositor-smoke.py

# Solo el smoke virtio legacy (disco temporal de 1 MiB + virtio-rng)
python3 repos/kernel-tests/qemu/virtio-smoke.py

# Solo el smoke ext4 read-only (imagen real de 16 MiB con mkfs.ext4)
python3 repos/kernel-tests/qemu/ext4-smoke.py

# Solo el smoke ext4 read-write (fixture ext4rw + verificación con debugfs/e2fsck)
python3 repos/kernel-tests/qemu/ext4-rw-smoke.py

# Solo el smoke MBR/GPT de la primera partición (imágenes de 32 MiB sin loop)
python3 repos/kernel-tests/qemu/partition-smoke.py

# Solo el smoke de la demo overlay (lower, copy-up, whiteout, hard link, rename
# y xattrs; necesita busybox con setfattr)
python3 repos/kernel-tests/qemu/overlay-smoke.py

# Solo el smoke de metadatos locales F3.1-a (symlink, hard link, rename,
# chmod, chown y utimensat; necesita busybox con applets)
python3 repos/kernel-tests/qemu/fsmeta-smoke.py

# Solo el smoke de `*at` con dirfd real (F3.1-b)
python3 repos/kernel-tests/qemu/fsat-smoke.py

# Solo el smoke de xattrs y flock (F3.1-b)
python3 repos/kernel-tests/qemu/xattrflock-smoke.py

# Solo el smoke de mknod/FIFO (F3.1-c)
python3 repos/kernel-tests/qemu/mknod-smoke.py

# Solo el smoke DHCP del arranque (lease de QEMU user-mode y resolv.conf)
python3 repos/kernel-tests/qemu/dhcp-smoke.py

# Fallback estático forzado (sin DHCP; exige kernel: dhcp fallback static)
DHCP_FALLBACK=1 python3 repos/kernel-tests/qemu/dhcp-smoke.py

# Solo el smoke UDP (F3.2; socket, bind, sendto/recvfrom ping/pong; puerto
# 45678 libre en el host)
python3 repos/kernel-tests/qemu/net-smoke.py

# Solo el smoke TCP cliente (F3.2; connect, write/read ping/pong; puerto
# 45679 libre en el host)
python3 repos/kernel-tests/qemu/tcp-smoke.py

# Solo el smoke TCP servidor pasivo (bind/listen/accept y hostfwd; puerto
# 45679 libre en el host)
python3 repos/kernel-tests/qemu/tcp-server-smoke.py

# Solo el smoke 9p read-write (F3.3-b/F3.3-c; share host0 en /host)
python3 repos/kernel-tests/qemu/9p-smoke.py

# Solo el smoke de overlay persistente sobre 9p (F3.4; dos arranques, /persist)
python3 repos/kernel-tests/qemu/persist-smoke.py

# Solo el smoke de instalación local de xpm (F3.4; requiere cache/xpm/xpm-local)
python3 repos/kernel-tests/qemu/xpm-smoke.py

# Solo el smoke de sincronización/búsqueda HTTP de la base de datos de xpm
# (instalación HTTP; requiere cache/xpm/xpm-local, busybox y el puerto 45680 libre)
python3 repos/kernel-tests/qemu/xpm-net-smoke.py

# Solo el smoke interactivo (espera el prompt y ejecuta comandos por serie)
python3 repos/kernel-tests/qemu/interactive-smoke.py

# Smoke interactivo con el fixture busybox y log serie completo
BUSYBOX=1 SERIAL_LOG=/tmp/kernel-interactive.log \
    python3 repos/kernel-tests/qemu/interactive-smoke.py

# Solo el smoke ash interactivo (se omite si falta el fixture busybox)
python3 repos/kernel-tests/qemu/ash-smoke.py

# Solo el smoke de señales y Ctrl-C (necesita busybox en la ESP)
python3 repos/kernel-tests/qemu/signal-smoke.py

# Solo el smoke de poll/epoll con bloqueo
python3 repos/kernel-tests/qemu/poll-smoke.py

# Solo el smoke de preempción por timer
python3 repos/kernel-tests/qemu/preempt-smoke.py

# Solo el smoke de estado FPU/SSE2 por tarea
python3 repos/kernel-tests/qemu/fpu-smoke.py

# Solo el smoke de la región alta de usuario (mmap/mprotect/munmap + SIGSEGV)
python3 repos/kernel-tests/qemu/high-smoke.py

# Solo el smoke de mmap file-backed (tmpfs + CpioFs y pins compartidos)
python3 repos/kernel-tests/qemu/filemap-smoke.py

# Solo el smoke de stop/continue (SIGSTOP/SIGCONT/WUNTRACED/WCONTINUED)
python3 repos/kernel-tests/qemu/job-smoke.py

# Solo el smoke dinámico (hello-dyn + ld.so; requiere el loader del Bloque 3)
python3 repos/kernel-tests/qemu/dyn-smoke.py

# Solo el smoke de bash/coreutils dinámicos (requiere el Bloque 4 integrado)
python3 repos/kernel-tests/qemu/bash-smoke.py

# Solo el smoke de PTY y bash -i (requiere el Bloque 6 integrado)
python3 repos/kernel-tests/qemu/pty-smoke.py

# Solo el smoke de job control sobre PTY (Ctrl-Z, jobs, bg, fg, kill)
python3 repos/kernel-tests/qemu/ptyjob-smoke.py

# Solo el smoke de pthread (requiere el Bloque 7 integrado)
python3 repos/kernel-tests/qemu/pthread-smoke.py

# Matriz sin smoke fbcon, virtio, ext4, partition, overlay, interactivo, ash,
# signal, poll, preempt, fpu, high, filemap, fsmeta, fsat, xattrflock, mknod,
# net, tcp, 9p, persist, xpm, xpm-net, job, dyn, bash, pty, ptyjob o pthread
FBCON=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
VIRTIO=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
EXT4=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
EXT4RW=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PARTITION=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
OVERLAY=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
INTERACTIVE=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
ASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
SIGNAL=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
POLL=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PREEMPT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
FPU=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
HIGH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
FILEMAP=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
FSMETA=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
FSAT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
XATTRFLOCK=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
MKNOD=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
DHCP=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
NET=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
TCP=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
NINEP=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PERSIST=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
XPM=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
XPMNET=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
JOB=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
DYN=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
BASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PTY=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PTYJOB=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PTHREAD=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Desde kernel-tests, con una ESP concreta
./qemu/boot-smoke.sh ../../esp
INITRD_MODE=file ./qemu/boot-smoke.sh ../../esp
./qemu/build-kbi.sh ../../esp/EFI/BOOT/BOOTX64.EFI \
  userland/build/initramfs.cpio /tmp/kbi.efi
mkdir -p /tmp/kbi-esp/EFI/BOOT && cp /tmp/kbi.efi /tmp/kbi-esp/EFI/BOOT/BOOTX64.EFI
INITRD_MODE=embedded ./qemu/boot-smoke.sh /tmp/kbi-esp
bash qemu/matrix-smoke.sh ../../esp
python3 qemu/fbcon-smoke.py ../../esp
python3 qemu/virtio-smoke.py ../../esp
python3 qemu/ext4-smoke.py ../../esp
python3 qemu/partition-smoke.py ../../esp
python3 qemu/overlay-smoke.py ../../esp
python3 qemu/interactive-smoke.py ../../esp
python3 qemu/ash-smoke.py ../../esp
python3 qemu/signal-smoke.py ../../esp
python3 qemu/poll-smoke.py ../../esp
python3 qemu/preempt-smoke.py ../../esp
python3 qemu/fpu-smoke.py ../../esp
python3 qemu/high-smoke.py ../../esp
python3 qemu/filemap-smoke.py ../../esp
python3 qemu/fsmeta-smoke.py ../../esp
python3 qemu/fsat-smoke.py ../../esp
python3 qemu/xattrflock-smoke.py ../../esp
python3 qemu/mknod-smoke.py ../../esp
python3 qemu/dhcp-smoke.py ../../esp
python3 qemu/net-smoke.py ../../esp
python3 qemu/tcp-smoke.py ../../esp
python3 qemu/9p-smoke.py ../../esp
python3 qemu/persist-smoke.py ../../esp
python3 qemu/xpm-smoke.py ../../esp
python3 qemu/xpm-net-smoke.py ../../esp
python3 qemu/job-smoke.py ../../esp
python3 qemu/dyn-smoke.py ../../esp
python3 qemu/bash-smoke.py ../../esp
python3 qemu/pty-smoke.py ../../esp
python3 qemu/ptyjob-smoke.py ../../esp
python3 qemu/pthread-smoke.py ../../esp
```

`boot-smoke.sh` acepta una ESP o una imagen de disco y usa `ACCEL=tcg` por
defecto; `matrix-smoke.sh` le pasa `ACCEL=kvm` cuando `/dev/kvm` está
disponible. Los logs de la matriz quedan en `target/kernel-tests/`.

Variables comunes: `OVMF_CODE`, `OVMF_VARS`, `TIMEOUT`, `QEMU` y `ACCEL`.
`boot-smoke.sh` usa además `OVMF_VARS_TMP`, `SERIAL_LOG` (por defecto
`/tmp/kernel-boot-smoke.log`) e `INITRD_MODE` (`embedded`/`file`; vacío por
defecto); `matrix-smoke.sh` usa `SCREENSHOT`, `OVERLAY`,
`INTERACTIVE`, `ASH`, `SIGNAL`, `POLL`, `PREEMPT`, `FPU`, `HIGH`, `FILEMAP`,
`FSMETA`, `FSAT`, `XATTRFLOCK`, `MKNOD`, `DHCP`, `NET`, `TCP`, `TCPSRV`, `NINEP`, `PERSIST`,
`XPM`, `XPMNET`, `JOB`, `DYN`, `BASH`, `PTY`, `PTYJOB`, `PTHREAD`, `FBCON`, `VIRTIO`,
`EXT4`, `EXT4RW`, `PARTITION`, `KVM`, `TIMEOUT`, `QEMU`, `OVMF_CODE` y `OVMF_VARS` (y
`CARGO` para el screenshot).
`BASH` se recupera del entorno original porque bash la sobrescribe con la ruta
del shell.
`virtio-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional, consola serie
cruda). `ext4-smoke.py` acepta las comunes más `SERIAL_LOG` y se omite si falta
`mkfs.ext4`. `ext4-rw-smoke.py` acepta lo mismo y además `TIMEOUT` (90 s
recomendados); los checks de host con `debugfs`/`e2fsck` se omiten si faltan.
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
`cache/xpm/xpm-local`, busybox (`bb sh`) y el puerto 45680 libre, y solo cubre
la sincronización y búsqueda de la base de datos HTTP: no descarga ni instala
paquetes, y no usa TLS ni firmas GPG.
`interactive-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional, consola
serie cruda) y `BUSYBOX` (0 por defecto; 1 ejecuta la secuencia busybox si
existe `userland/build/busybox`). `ash-smoke.py` acepta las comunes más
`SERIAL_LOG` (opcional) y usa `userland/build/busybox` como fixture opcional.
`signal-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional) y necesita
busybox (`bb sh`) en la imagen. `poll-smoke.py` acepta las comunes más
`SERIAL_LOG` (opcional) y no necesita busybox. `preempt-smoke.py` acepta las comunes más
`SERIAL_LOG` (opcional) y no necesita busybox. `fpu-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional) y
tampoco necesita busybox. `high-smoke.py` acepta las comunes más `SERIAL_LOG`
(opcional) y no necesita busybox. `filemap-smoke.py` acepta las comunes más
`SERIAL_LOG` (opcional), no necesita busybox, acepta `filemap: cpio skip`
cuando el kernel no expone aún el `CpioFs` en `/usr` y exige
`filemap: share ok` si aparece `filemap: cpio ok`. `job-smoke.py` acepta las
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
`XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, la entrada
`xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`; no descarga ni instala
paquetes y falla si el puerto 45680 está ocupado.
Después del xpm-net se ejecuta `job-smoke.py` con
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

La matriz F0/L0, los requisitos de OVMF/QEMU, las líneas serie esperadas y el
workflow de CI están documentados en `ci/README.md`; el boceto ejecutable es
`ci/github-actions.yml`.

El workspace suma 1363 tests de host (498 en `kernel`; `kernel-tests` no tiene
tests de host propios): las pruebas de este repo son los smokes y la matriz.

## Reglas

- Tests herméticos: sin red externa salvo el job explícito de pacman. Los
  smokes `net`, `tcp` y `xpm-net` usan la red user-mode local de QEMU y puertos
  del host.
- Cada fallo deja log y (si aplica) screenshot.
- Un test que no se puede reproducir no cuenta.
- La matriz completa corre en nightly; el smoke test, en cada PR.

## License

Doble licencia: GPL-3.0-or-later o comercial Kavrion - X - Xscriptor. Copyright (C) 2026 Kavrion - X - Xscriptor <x@xscriptor.com>. See `LICENSE`, `LICENSE-GPL-3.0` and `COMMERCIAL.md`.

## Workspace

This repository is part of the Kavrion kernel workspace. It is not a crate and
has no `Cargo.toml`: the smokes are invoked from the workspace root
(`cargo xtask image` and `bash repos/kernel-tests/qemu/matrix-smoke.sh`). The
userland fixtures use the workspace toolchain and the sibling kernel crates
only through the kernel image under test.
