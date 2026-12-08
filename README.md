# kernel-tests

Pruebas de integración de kernel: boot en QEMU/OVMF, conformidad ABI, pacman,
gráficos e2e y laboratorio de hardware. No es un crate del workspace: se
ejecuta con scripts de `qemu/` y `python3`.

## Documentación

- [`docs/README.md`](docs/README.md): índice, estado y por dónde empezar.
- [`docs/tecnica.md`](docs/tecnica.md): pirámide de pruebas, QEMU/OVMF, ABI,
  CI y puertas de release.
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

**F0 completo, aceptación F1, bloque ABI inicial de F2 y F3 en curso**:
ash interactivo con job control (sin aviso de tty), `statx`, `getdents`
clásico, termios/pgrp reales y grupos/sesiones por proceso; señales básicas
con `kill`/`tgkill` y `Ctrl-C` (handler, `rt_sigreturn`, `SIG_IGN` y estado de
`wait4`); `poll`/`ppoll` con bloqueo real y `epoll_create1`/`epoll_ctl`/
`epoll_wait` básicos; preempción por timer, estado FPU/SSE2 por tarea, fixture
y smoke de la región alta de usuario (64 GiB VA, `mmap`/`mprotect`/`munmap`,
`EFAULT` y `SIGSEGV`), ext4 read-only sobre virtio-blk y demo overlay
`/overlay` con copy-up y whiteout:
`qemu/boot-smoke.sh` arranca `esp/` con OVMF y verifica arranque, framebuffer,
memoria, paging, ACPI, APIC/timer, entrada a ring 3 y una shell interactiva con
prompt `kernel> ` en serie. Verde en QEMU/OVMF.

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
es mínima; `SIGINT` se entrega por la consola (`Ctrl-C`), pero `SIGTSTP` no
suspende ni reanuda (`stop`/`cont` ausentes) y procfs es estática; el aviso de
tty ya no aparece.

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
la ESP. Limitaciones: no hay `stop`/`cont` ni suspensión con `SIGTSTP`; `kill`
y `tgkill` usan el modelo de un hilo por grupo (sin hilos reales) y `SIGKILL`
no se prueba porque no se puede capturar ni ignorar.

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
`mmap` anónimo dentro de la región de 64 GiB (`0x0000_0010_0000_0000`),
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
`highmem: fail` y el smoke falla.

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

`qemu/overlay-smoke.py` es el smoke e2e de la demo overlay montada en
`/overlay` (lower tmpfs read-only con `hello.txt` = `hello from overlay\n` y
`dir/a`, upper y work tmpfs). Espera `kernel> `, ejecuta `ls /overlay` (exige
`hello.txt` y `dir`) y `cat /overlay/hello.txt` (exige `hello from overlay`),
entra en ash con `bb sh` y comprueba el copy-up y el whiteout:
`echo new > /overlay/new.txt` (sin salida), `cat /overlay/new.txt` (exige
`new`), `rm /overlay/hello.txt` (el archivo solo existe en el lower, así que el
upper recibe `.wh.hello.txt`) y `cat /overlay/hello.txt` (debe fallar con
ENOENT; acepta `No such file` o `cat: error`). Como `exit` sin argumentos
devuelve el estado del último comando, un `true` posterior al cat fallido
restaura `$?`; después `exit` exige `bb: status=0` y el prompt `kernel> `, y el
`exit` final exige `kernel: userland exit status=0`. Reutiliza
`QemuSession`/`AnsiFilter` de `interactive-smoke.py` vía `importlib`, usa solo
la biblioteca estándar y en fallo imprime las últimas 40 líneas de la consola,
termina QEMU y borra el tmpfile de variables OVMF; en éxito anuncia
`overlay-smoke: OK`. Variables: las comunes más `SERIAL_LOG`. Necesita el
fixture `userland/build/busybox` para `bb sh`; si falta, imprime
`overlay-smoke: skipped (busybox fixture missing)` y sale con 0.
Limitaciones del driver overlay: sin xattrs/ACL, sin directorios opacos ni
redirect, sin rename y sin copia de metadatos de directorios más allá del modo
necesario para crear hijos; el workdir se valida pero no se usa.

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
`SIGTERM` y `SIGINT` por `Ctrl-C`), pero no hay suspensión ni reanudación
(`SIGTSTP`/`stop`/`cont`). ash activa job control y sale con 0.

`qemu/matrix-smoke.sh` ejecuta el smoke con TCG y, si existe y es accesible
`/dev/kvm`, también con KVM; después corre el smoke virtio (blk + rng)
(`VIRTIO=0` lo omite; si falta `python3` se omite con un aviso), el smoke ext4
(`EXT4=0` lo omite), el smoke overlay (`OVERLAY=0` lo omite; si falta
`python3` o el fixture busybox se omite con un aviso), el smoke interactivo
(`INTERACTIVE=0` lo omite), el smoke ash (`ASH=0` lo omite; si falta
`userland/build/busybox` se omite con un mensaje), el smoke de señales y
Ctrl-C (`SIGNAL=0` lo omite; si falta `python3` se omite con un aviso), el
smoke de `poll`/`epoll` (`POLL=0` lo omite; si falta `python3` se omite con un
aviso), el smoke de preempción por timer (`PREEMPT=0` lo omite), el smoke de
estado FPU/SSE2 por tarea (`FPU=0` lo omite; si falta `python3` se omite con un
aviso), el smoke de la región alta de usuario (`HIGH=0` lo omite; si falta
`python3` se omite con un aviso) y `cargo xtask screenshot` (`SCREENSHOT=0` lo
omite). Los smokes virtio, ext4, overlay, interactivo, ash, signal, poll,
preempt, fpu y high usan `ACCEL=tcg` y heredan `TIMEOUT`.
La matriz F0/L0 y el boceto de GitHub Actions están en `ci/`.

## Uso

```bash
# Desde el workspace
cargo xtask image
cargo xtask screenshot

# Matriz: TCG + KVM (si /dev/kvm) + virtio + ext4 + overlay + interactivo +
# ash + signal + poll + preempt + fpu + high + screenshot
bash repos/kernel-tests/qemu/matrix-smoke.sh

# Solo el smoke, sin screenshot
SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Solo el smoke virtio legacy (disco temporal de 1 MiB + virtio-rng)
python3 repos/kernel-tests/qemu/virtio-smoke.py

# Solo el smoke ext4 read-only (imagen real de 16 MiB con mkfs.ext4)
python3 repos/kernel-tests/qemu/ext4-smoke.py

# Solo el smoke de la demo overlay (lower, copy-up y whiteout; necesita busybox)
python3 repos/kernel-tests/qemu/overlay-smoke.py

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

# Matriz sin smoke virtio, ext4, overlay, interactivo, ash, signal, poll,
# preempt, fpu o high
VIRTIO=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
EXT4=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
OVERLAY=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
INTERACTIVE=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
ASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
SIGNAL=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
POLL=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PREEMPT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
FPU=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
HIGH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Desde kernel-tests, con una ESP concreta
./qemu/boot-smoke.sh ../../esp
bash qemu/matrix-smoke.sh ../../esp
python3 qemu/virtio-smoke.py ../../esp
python3 qemu/ext4-smoke.py ../../esp
python3 qemu/overlay-smoke.py ../../esp
python3 qemu/interactive-smoke.py ../../esp
python3 qemu/ash-smoke.py ../../esp
python3 qemu/signal-smoke.py ../../esp
python3 qemu/poll-smoke.py ../../esp
python3 qemu/preempt-smoke.py ../../esp
python3 qemu/fpu-smoke.py ../../esp
python3 qemu/high-smoke.py ../../esp
```

`boot-smoke.sh` acepta una ESP o una imagen de disco y usa `ACCEL=tcg` por
defecto; `matrix-smoke.sh` le pasa `ACCEL=kvm` cuando `/dev/kvm` está
disponible. Los logs de la matriz quedan en `target/kernel-tests/`.

Variables comunes: `OVMF_CODE`, `OVMF_VARS`, `TIMEOUT`, `QEMU` y `ACCEL`.
`boot-smoke.sh` usa además `OVMF_VARS_TMP` y `SERIAL_LOG` (por defecto
`/tmp/kernel-boot-smoke.log`); `matrix-smoke.sh` usa `SCREENSHOT`, `OVERLAY`,
`INTERACTIVE`, `ASH`, `SIGNAL`, `POLL`, `PREEMPT`, `FPU`, `HIGH`, `VIRTIO`, `EXT4`,
`KVM`, `TIMEOUT`, `QEMU`, `OVMF_CODE` y `OVMF_VARS` (y `CARGO` para el
screenshot).
`virtio-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional, consola serie
cruda). `ext4-smoke.py` acepta las comunes más `SERIAL_LOG` y se omite si falta
`mkfs.ext4`.
`overlay-smoke.py` acepta las comunes más `SERIAL_LOG` y se omite si falta el
fixture `userland/build/busybox` que necesita `bb sh`.
`interactive-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional, consola
serie cruda) y `BUSYBOX` (0 por defecto; 1 ejecuta la secuencia busybox si
existe `userland/build/busybox`). `ash-smoke.py` acepta las comunes más
`SERIAL_LOG` (opcional) y usa `userland/build/busybox` como fixture opcional.
`signal-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional) y necesita
busybox (`bb sh`) en la imagen. `poll-smoke.py` acepta las comunes más
`SERIAL_LOG` (opcional) y no necesita busybox. `preempt-smoke.py` acepta las comunes más
`SERIAL_LOG` (opcional) y no necesita busybox. `fpu-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional) y
tampoco necesita busybox. `high-smoke.py` acepta las comunes más `SERIAL_LOG`
(opcional) y no necesita busybox. Por defecto se usan
`/usr/share/edk2/x64/OVMF_*.4m.fd`, `qemu-system-x86_64`, `ACCEL=tcg` y 60
segundos.

`matrix-smoke.sh` ejecuta el smoke virtio tras los boot smoke y antes del
interactivo, con `ACCEL=tcg` y el mismo `TIMEOUT`; `VIRTIO=0` lo omite y, si
falta `python3`, se omite con un aviso. Después del virtio y del ext4 ejecuta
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
`/bin/highmem`.

La matriz F0/L0, los requisitos de OVMF/QEMU, las líneas serie esperadas y el
workflow de CI están documentados en `ci/README.md`; el boceto ejecutable es
`ci/github-actions.yml`.

## Reglas

- Tests herméticos: sin red salvo el job explícito de pacman.
- Cada fallo deja log y (si aplica) screenshot.
- Un test que no se puede reproducir no cuenta.
- La matriz completa corre en nightly; el smoke test, en cada PR.

## License

GPL-3.0-or-later. Copyright (C) 2026 xscriptor <x@xscriptor.com>. See `LICENSE`.

## Workspace

This repository is part of the Kavrion kernel workspace. It is not a crate and
has no `Cargo.toml`: the smokes are invoked from the workspace root
(`cargo xtask image` and `bash repos/kernel-tests/qemu/matrix-smoke.sh`). The
userland fixtures use the workspace toolchain and the sibling kernel crates
only through the kernel image under test.
