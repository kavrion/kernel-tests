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

**F0 completo, aceptación F1, bloque ABI inicial de F2, tests e2e de los
Bloques 3, 4, 6 y 7 preparados y F3 en curso**:
ash interactivo con job control (sin aviso de tty), `statx`, `getdents`
clásico, termios/pgrp reales y grupos/sesiones por proceso; señales básicas
con `kill`/`tgkill` y `Ctrl-C` (handler, `rt_sigreturn`, `SIG_IGN` y estado de
`wait4`); `poll`/`ppoll` con bloqueo real y `epoll_create1`/`epoll_ctl`/
`epoll_wait` básicos; preempción por timer, estado FPU/SSE2 por tarea, fixture
y smoke de la región alta de usuario (64 GiB VA, `mmap`/`mprotect`/`munmap`,
`EFAULT` y `SIGSEGV`), fixture y smoke de `mmap` file-backed (`/hello.txt` en
tmpfs y `/usr/bin/hello-dyn` en el `CpioFs` del initramfs), empaquetado de la
closure dinámica mínima de `cache/rootfs` (incluida la de bash/coreutils del
Bloque 4), fixture y smoke de PTY para el Bloque 6 (`/dev/ptmx`,
`TIOCGPTN`/`TIOCSPTLCK`/`TIOCSCTTY`, `/dev/pts/N` y `bash -i`), fixture C y
smoke de pthread para el Bloque 7 (create/join, mutex y variable de condición;
se omite si el build no pudo compilar el fixture), ext4 read-only
sobre virtio-blk, smoke MBR/GPT de la primera partición y demo overlay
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

`qemu/filemap-smoke.py` es el test e2e del `mmap` file-backed y del `CpioFs`
del initramfs del Bloque 2 de F2. Arranca la misma ESP, espera `kernel> `,
envía `filemap` y exige `filemap: ok` y `filemap: status=0` (en cualquier
orden) más el prompt siguiente. El builtin hace `fork` +
`execve("/bin/filemap")`; el fixture mapea `/hello.txt` (tmpfs) en solo
lectura, comprueba el prefijo `hello from tmpfs\n` y lo desmapea, exige
`EINVAL` para un `offset` no alineado y para `MAP_SHARED|PROT_WRITE`, y
después mapea `/usr/bin/hello-dyn` desde el `CpioFs` montado en `/usr` con
`PROT_READ|PROT_EXEC` y verifica el magic ELF. Si `/usr/bin/hello-dyn` no
existe (`open` devuelve `ENOENT`), el fixture imprime `filemap: cpio skip`;
el smoke lo acepta y lo registra en el log sin fallar, de modo que el camino
tmpfs se valida aunque el kernel aún no haya montado el cpio. El padre cosecha
con `wait4(WNOHANG)` + `sched_yield` e imprime `filemap: status=0`; si el
fixture muere por señal, añade `raw=<status>`. Reutiliza
`QemuSession`/`AnsiFilter` de `interactive-smoke.py` con `importlib`, usa solo
la biblioteca estándar y no necesita busybox. Variables: `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global), `ACCEL` y `SERIAL_LOG` (opcional). En
fallo imprime las últimas 40 líneas de la consola, termina QEMU y borra el
tmpfile de variables OVMF; en éxito imprime `filemap-smoke: OK`.

`qemu/dyn-smoke.py` es el test e2e preparado para el Bloque 3 de F2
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
falla con `ENOEXEC`, `ENOENT` o marcadores ausentes, así que no es un gate hasta
que aterrice el Bloque 3.

`qemu/bash-smoke.py` es el test e2e preparado para el Bloque 4 de F2 (`bash` y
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
marcadores ausentes, así que no es un gate hasta que aterrice el Bloque 4.

`qemu/pty-smoke.py` es el test e2e preparado para el Bloque 6 de F2
(`/dev/pts`, job control completo). Arranca la misma ESP, espera `kernel> `,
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
defecto). No debe ejecutarse contra un kernel sin `/dev/ptmx`, `/dev/pts/N` y
los ioctls del Bloque 6: falla con `pty: fail open-master`, `open-slave` o
`ptnum`, así que no es un gate hasta que aterrice la integración. Limitación:
`bash -i` arranca con `TERM=dumb` y no se prueba `Ctrl-Z`/`fg`
(`SIGTSTP`/`stop`/`cont` siguen ausentes en el kernel).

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

`qemu/pthread-smoke.py` es el test e2e preparado para el Bloque 7. Arranca la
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
con `PTHREAD=1` (por defecto) después del PTY; si el fixture no se pudo
compilar (sin `gcc` o sin `cache/rootfs`), la matriz lo omite con un aviso. No
debe ejecutarse contra un kernel sin hilos reales: falla con `pthread: fail` o
marcadores ausentes, así que no es un gate hasta que aterrice el Bloque 7.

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
`pty-smoke.py` exige `usr/bin/bash` y la closure de readline/ncursesw.
`build.sh` verifica `bin/pty` en el cpio como el resto de fixtures. Desde el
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

`qemu/partition-smoke.py` es el smoke e2e preparado para el bloque extra de
F3 (tabla de particiones MBR/GPT y montaje de la primera partición). Crea dos
imágenes temporales de 32 MiB: una MBR con `sfdisk --label dos`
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
siguiente, y anuncia `partition-smoke: MBR OK` y `partition-smoke: GPT OK`.
Limpia siempre imágenes, árbol y variables OVMF; si se define `SERIAL_LOG`,
escribe ambos flujos serie en orden (MBR y después GPT). Si falta `sfdisk`
(util-linux), `sgdisk` (gdisk) o `mkfs.ext4` (e2fsprogs) imprime
`partition-smoke: skipped (...)` y sale con 0; `matrix-smoke.sh` también lo
omite con un aviso. Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` vía `importlib` y usa solo la biblioteca estándar.
Requiere que el kernel integre `kernel-fs::partition::read_partitions` y monte
la primera partición en `/mnt`; hasta entonces no es un gate y falla con
diagnóstico si `/mnt` no expone la partición.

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
(`EXT4=0` lo omite), el smoke MBR/GPT de particiones (`PARTITION=0` lo omite;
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
(`FILEMAP=0` lo omite; si falta `python3` se omite con un aviso), el smoke
dinámico `qemu/dyn-smoke.py` (`DYN=0` lo omite; si falta `python3` se omite con
un aviso), el smoke de bash/coreutils `qemu/bash-smoke.py` después del dyn
(`BASH=0` lo omite; si falta `python3` se omite con un aviso), el smoke de PTY
`qemu/pty-smoke.py` después del bash (`PTY=0` lo omite; si falta `python3` se
omite con un aviso), el smoke de pthread `qemu/pthread-smoke.py` después del
PTY (`PTHREAD=0` lo omite; si falta `python3` se omite con un aviso; si el
fixture no se compiló por falta de `gcc`/`cc` o `cache/rootfs`, se omite con un
aviso) y `cargo xtask screenshot` (`SCREENSHOT=0` lo omite). Los
smokes virtio, ext4, partition, overlay, interactivo, ash, signal, poll,
preempt, fpu, high, filemap, dyn, bash, pty y pthread usan `ACCEL=tcg` y
heredan `TIMEOUT`. El smoke partition falla si falta `partition-smoke.py` o si
el kernel aún no lee la tabla y monta la primera partición en `/mnt`; se omite
con `PARTITION=0` o si faltan `sfdisk`/`sgdisk`/`mkfs.ext4`. El smoke
dyn falla si falta `dyn-smoke.py`; con el kernel actual, sin el loader de
`PT_INTERP`, el paso falla con un mensaje de `ENOEXEC`/marcadores ausentes
hasta que aterrice el Bloque 3. El smoke bash falla si falta `bash-smoke.py` o
si la imagen no lleva la closure de bash/coreutils; con un kernel que aún no
ejecuta binarios dinámicos falla con `ENOEXEC`/marcadores ausentes. El smoke
pty falla si falta `pty-smoke.py`, si la imagen no lleva `bin/pty` o la closure
de bash, o si el kernel aún no expone `/dev/ptmx`, `/dev/pts/N` y los ioctls
del Bloque 6 (`pty: fail open-master`, `open-slave` o `ptnum`). El smoke
pthread falla si falta `pthread-smoke.py`, si el fixture se compiló pero la
imagen no lleva `usr/bin/pthread`, libc o `ld.so`, o si el kernel aún no
implementa `CLONE_THREAD`/`CLONE_VM`, futex compartido y `exit_group` (el guest
imprime `pthread: fail <step>` o no llegan los marcadores); si el fixture no se
pudo compilar, la matriz lo omite con un aviso. `BASH` es una
variable especial de bash: para omitir el paso hay que exportarla en el entorno
del comando (`BASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh`), porque el
script recupera el valor original desde `/proc/$$/environ`.
La matriz F0/L0 y el boceto de GitHub Actions están en `ci/`.

## Uso

```bash
# Desde el workspace
cargo xtask image
cargo xtask screenshot

# Matriz: TCG + KVM (si /dev/kvm) + virtio + ext4 + partition + overlay +
# interactivo + ash + signal + poll + preempt + fpu + high + filemap + dyn +
# bash + pty + pthread + screenshot
bash repos/kernel-tests/qemu/matrix-smoke.sh

# Solo el smoke, sin screenshot
SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Solo el smoke virtio legacy (disco temporal de 1 MiB + virtio-rng)
python3 repos/kernel-tests/qemu/virtio-smoke.py

# Solo el smoke ext4 read-only (imagen real de 16 MiB con mkfs.ext4)
python3 repos/kernel-tests/qemu/ext4-smoke.py

# Solo el smoke MBR/GPT de la primera partición (imágenes de 32 MiB sin loop)
python3 repos/kernel-tests/qemu/partition-smoke.py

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

# Solo el smoke de mmap file-backed (tmpfs + CpioFs del initramfs)
python3 repos/kernel-tests/qemu/filemap-smoke.py

# Solo el smoke dinámico (hello-dyn + ld.so; requiere el loader del Bloque 3)
python3 repos/kernel-tests/qemu/dyn-smoke.py

# Solo el smoke de bash/coreutils dinámicos (requiere el Bloque 4 integrado)
python3 repos/kernel-tests/qemu/bash-smoke.py

# Solo el smoke de PTY y bash -i (requiere el Bloque 6 integrado)
python3 repos/kernel-tests/qemu/pty-smoke.py

# Solo el smoke de pthread (requiere el Bloque 7 integrado)
python3 repos/kernel-tests/qemu/pthread-smoke.py

# Matriz sin smoke virtio, ext4, partition, overlay, interactivo, ash, signal,
# poll, preempt, fpu, high, filemap, dyn, bash, pty o pthread
VIRTIO=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
EXT4=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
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
DYN=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
BASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PTY=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PTHREAD=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Desde kernel-tests, con una ESP concreta
./qemu/boot-smoke.sh ../../esp
bash qemu/matrix-smoke.sh ../../esp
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
python3 qemu/dyn-smoke.py ../../esp
python3 qemu/bash-smoke.py ../../esp
python3 qemu/pty-smoke.py ../../esp
python3 qemu/pthread-smoke.py ../../esp
```

`boot-smoke.sh` acepta una ESP o una imagen de disco y usa `ACCEL=tcg` por
defecto; `matrix-smoke.sh` le pasa `ACCEL=kvm` cuando `/dev/kvm` está
disponible. Los logs de la matriz quedan en `target/kernel-tests/`.

Variables comunes: `OVMF_CODE`, `OVMF_VARS`, `TIMEOUT`, `QEMU` y `ACCEL`.
`boot-smoke.sh` usa además `OVMF_VARS_TMP` y `SERIAL_LOG` (por defecto
`/tmp/kernel-boot-smoke.log`); `matrix-smoke.sh` usa `SCREENSHOT`, `OVERLAY`,
`INTERACTIVE`, `ASH`, `SIGNAL`, `POLL`, `PREEMPT`, `FPU`, `HIGH`, `FILEMAP`,
`DYN`, `BASH`, `PTY`, `PTHREAD`, `VIRTIO`, `EXT4`, `PARTITION`, `KVM`,
`TIMEOUT`, `QEMU`, `OVMF_CODE` y `OVMF_VARS` (y `CARGO` para el screenshot).
`BASH` se recupera del entorno original porque bash la sobrescribe con la ruta
del shell.
`virtio-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional, consola serie
cruda). `ext4-smoke.py` acepta las comunes más `SERIAL_LOG` y se omite si falta
`mkfs.ext4`. `partition-smoke.py` acepta las comunes más `SERIAL_LOG`
(opcional; escribe los dos arranques en orden), usa `TIMEOUT` por arranque y se
omite si falta `sfdisk`, `sgdisk` o `mkfs.ext4`.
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
(opcional) y no necesita busybox. `filemap-smoke.py` acepta las comunes más
`SERIAL_LOG` (opcional), no necesita busybox y acepta `filemap: cpio skip`
cuando el kernel no expone aún el `CpioFs` en `/usr`. `dyn-smoke.py` acepta las
comunes más `SERIAL_LOG` (opcional), no necesita busybox y falla con un mensaje
claro si la imagen no contiene `usr/bin/hello-dyn`, `lib64/ld-linux-x86-64.so.2`
o `usr/lib/libc.so.6`. `bash-smoke.py` acepta las comunes más `SERIAL_LOG`
(opcional), no necesita busybox y falla con un mensaje claro si la imagen no
contiene la closure de bash/coreutils (`usr/bin/bash`, `libreadline.so.8`,
`libncursesw.so.6`, `libcap.so.2`, `libc.so.6`, el intérprete y los coreutils
`cat`/`ls`/`head`). `pty-smoke.py` acepta las comunes más `SERIAL_LOG`
(opcional), no necesita busybox y falla con un mensaje claro si la imagen no
contiene `bin/pty` o la closure de bash, o si el guest reporta
`pty: fail open-master`/`open-slave`/`ptnum`. `pthread-smoke.py` acepta las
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
`mkfs.ext4`. Después del partition ejecuta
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
Después del filemap y antes del screenshot se ejecuta `dyn-smoke.py` con
`ACCEL=tcg` y el mismo `TIMEOUT`; `DYN=0` lo omite con un mensaje y, si falta
`python3`, se omite con un aviso. El smoke falla si falta `dyn-smoke.py` y
exige `hello dynamic` y `dyn: status=0`; con un kernel sin `PT_INTERP` falla con
`ENOEXEC` o marcadores ausentes (preparado para el Bloque 3). Después del dyn y
antes del screenshot se ejecuta `bash-smoke.py` con `ACCEL=tcg` y el mismo
`TIMEOUT`; `BASH=0` lo omite con un mensaje y, si falta `python3`, se omite con
un aviso. El smoke falla si falta `bash-smoke.py` y exige `bash-ok`, `pipe-ok`
y `bash: status=0`; con un kernel sin loader dinámico o sin la closure falla
con `ENOEXEC`, `ENOENT` o marcadores ausentes (preparado para el Bloque 4).
Después del bash y antes del screenshot se ejecuta `pty-smoke.py` con
`ACCEL=tcg` y el mismo `TIMEOUT`; `PTY=0` lo omite con un mensaje y, si falta
`python3`, se omite con un aviso. El smoke falla si falta `pty-smoke.py`, si la
imagen no lleva `bin/pty` o la closure de bash, o si el kernel no expone
`/dev/ptmx`, `/dev/pts/N` y los ioctls `TIOCSPTLCK`/`TIOCGPTN`/`TIOCSCTTY`;
exige `pty-ok`, `pty: ok`, `pty: status=0` y el prompt siguiente (preparado
para el Bloque 6). Después del pty y antes del screenshot se ejecuta
`pthread-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `PTHREAD=0` lo omite
con un mensaje, si falta `python3` se omite con un aviso y, si no existe
`userland/build/pthread.elf` (build sin `gcc`/`cc` o sin `cache/rootfs`), se
omite con un aviso. El smoke falla si falta `pthread-smoke.py`, si la imagen no
lleva `usr/bin/pthread`, libc o `ld.so`, o si el kernel no implementa
`CLONE_THREAD`/`CLONE_VM`, futex compartido y `exit_group`; exige
`pthread: join ok`, `pthread: cond ok`, `pthread: ok`, `pthread: status=0` y el
prompt siguiente (preparado para el Bloque 7).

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
