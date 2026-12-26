# Smokes de arranque y shell

Detalle de los smokes de arranque, consola y shell. Los requisitos de QEMU/OVMF
y el comportamiento de cada script están en [`../qemu/README.md`](../qemu/README.md);
el detalle técnico, en
[`tecnica/03-smokes/01-arranque-y-shell.md`](tecnica/03-smokes/01-arranque-y-shell.md);
el índice del catálogo, en [`tecnica/03-smokes.md`](tecnica/03-smokes.md).

## Arranque UEFI, KBI y KMA

El smoke de arranque
`qemu/boot-smoke.sh` arranca `esp/` con OVMF (`CPUS=1` por defecto) y verifica
arranque, framebuffer, memoria, paging, ACPI, APIC/timer, parking de APs,
entrada a ring 3 y una shell interactiva con prompt `kernel> ` en serie. Verde
en QEMU/OVMF. `qemu/build-kbi.sh` construye el Kavrion Boot Image (PE +
sección `.kavrion` con el cpio) y `INITRD_MODE=embedded ./qemu/boot-smoke.sh
<esp-solo-kbi>` exige `initrd: embedded size=`; `INITRD_MODE=file` cubre el
fallback al `initramfs.cpio` externo. `qemu/kma-smoke.py` cubre KMA-M0..M3: arranca la ESP y exige `kernel: kma init=0x4b4d41`,
`kernel: kma exit=ok`, `kernel: kma imports=ok`, `kernel: kma tampered=rejected` y `kernel: boot ok`, además de rechazar `kernel: kma error`.
El kernel embebe los fixtures `repos/kernel-libs/kma/fixtures/*.kmod`; el smoke no necesita
un módulo externo. La matriz lo ejecuta con `KMA=1` (con `SMP=1` usa `-smp 4`).

## Parking de APs

`qemu/smp-park-smoke.py` cierra el gate F5/ADR-0021: arranca con
`-smp 4` (o una lista como `CPUS=4,12,16`), exige `kernel: ap parked=N-1` y
`online=N-1` sin errores/timeouts y ejecuta comandos en el userland; la matriz
lo prueba con `-smp 4` en TCG y `-smp 4,12,16` en KVM. Usa `MEMORY=8G` por
defecto para que la imagen del kernel (heap de 1 GiB) quede por encima de la
ventana de usuario.

## Inventario ACPI/DMAR y VT-d

`qemu/iommu-smoke.py` cubre el inventario ACPI y VT-d de F5. Arranca la ESP dos
veces: con `-machine q35 -device intel-iommu` exige
`kernel: acpi tables=N dsdt=yes|no ssdt=N`, `kernel: iommu dmar units=N` con
`N>0` y `kernel: iommu remap ok`; sin el dispositivo exige el mismo inventario
y acepta `kernel: iommu dmar none` o la ausencia de la línea. Rechaza
`kernel: acpi error`, `kernel: iommu error`, `kernel: iommu remap error`,
`kernel: boot error` y `kernel: panic`, y no añade NIC ni discos.
`qemu/iommu-ir-smoke.py` cubre interrupt remapping y dominios por BDF y exige
`kernel: iommu ir ok` y `kernel: iommu domains=N>0` con
`intel-iommu,intremap=on,caching-mode=on` + e1000e, y ausencia de `iommu ir`
con `intremap=off`. Remapping/IR/dominios por BDF están implementados y
validados; el parseo de rutas sigue y quedan context tables de usuario, fault
queues, IOTLB avanzado y validación física. La matriz lo activa con `IOMMU=1`
(por defecto 0; `IOMMU_IR=1` por defecto) y se omite si falta `python3` o QEMU
no anuncia `intel-iommu`.

## Shell interactiva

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

## Builtin `run` y syscalls del smoke interactivo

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

## Ash interactiva (F1)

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
`redir`, `null` y `zero`, `uptime` y `version`, `Kavrion version` y, al salir,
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

## Señales y Ctrl-C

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

## poll, ppoll y epoll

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
`epoll_create`, `EPOLLEXCLUSIVE` ni anidamiento de epoll; `EPOLLET` y
`EPOLLONESHOT` están cubiertos por tests host del kernel y el smoke no los
ejercita; `eventfd` está soportado, y `ppoll` ignora la máscara de señales (las
señales pendientes siguen cortando con `EINTR`).

## Preempción por timer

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

## Estado FPU/SSE2 por tarea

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

## Región alta de usuario

`qemu/high-smoke.py` es el test e2e de la región alta de usuario del gate
dinámico de F2. Arranca la misma ESP, espera `kernel> `, envía `highmem` y
exige `highmem: ok` y `highmem: status=0` (en cualquier orden) más el prompt
siguiente. El builtin hace `fork` + `execve("/bin/highmem")`; el fixture usa
`mmap` anónimo dentro de la región alta (base `0x0000_0010_0000_0000`, 4 GiB),
escribe y relee un patrón en cada página, valida `mmap` anónimo privado
`PROT_READ|PROT_WRITE|PROT_EXEC` y `mprotect` RW->RWX->RX->RW, comprueba con
`fork` + `wait4` que un hijo que escribe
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

## mmap file-backed y CpioFs

`qemu/filemap-smoke.py` es el test e2e del `mmap` file-backed y del `CpioFs`
del initramfs del Bloque 2 de F2, ampliado en F2.1 con pins compartidos y con
el contrato `MAP_SHARED|PROT_WRITE` de tmpfs. Arranca la misma ESP, espera
`kernel> `, envía `filemap` y exige `filemap: shared rw ok`, `filemap: ok` y
`filemap: status=0` (en cualquier orden) más el prompt siguiente. El builtin
hace `fork` + `execve("/bin/filemap")`; el fixture monta `/proc`, mapea
`/hello.txt` (tmpfs) en solo lectura, comprueba el prefijo
`hello from tmpfs\n` y lo desmapea, y exige `EINVAL` para un `offset` no
alineado. Sobre el
inodo tmpfs `shared_writable`, `mmap(PROT_READ|PROT_WRITE, MAP_SHARED)` devuelve
una dirección válida, comparte la página con un segundo mapping `MAP_SHARED`
de solo lectura, `msync` acepta `MS_SYNC`/`MS_ASYNC`/`MS_ASYNC|MS_INVALIDATE`
y escribe de vuelta al inodo (`0` y `MS_SYNC|MS_ASYNC` devuelven `EINVAL`), y
`mprotect` RO->RW sobre el segundo mapping conserva pin y compartición; luego
restaura el contenido original y escribe `filemap: shared rw ok`.

Después mapea `/usr/bin/hello-dyn` desde el `CpioFs` montado en `/usr`: como
ese inodo no es `shared_writable`, `MAP_SHARED|PROT_WRITE` y `mprotect`
RO->RW sobre un `MAP_SHARED` de solo lectura siguen devolviendo `EINVAL`; con
`PROT_READ|PROT_EXEC` verifica el magic ELF. Con `CpioFs`, además lee
`PageCacheRefs:` de `/proc/meminfo`, comprueba que el mapeo añade un pin, que
el hijo de `fork` hereda el pin compartido y que `munmap` lo libera; imprime
`filemap: share ok` y `filemap: cpio ok`. Si `/usr/bin/hello-dyn` no existe
(`open` devuelve `ENOENT`), el fixture imprime `filemap: cpio skip`; el smoke
lo acepta y lo registra en el log sin fallar, de modo que el camino tmpfs se
valida aunque el kernel aún no haya montado el cpio. Si aparece
`filemap: cpio ok`, el smoke exige también `filemap: share ok`. El padre cosecha con
`wait4(WNOHANG)` + `sched_yield` e imprime `filemap: status=0`; si el fixture
muere por señal, añade `raw=<status>`. Reutiliza
`QemuSession`/`AnsiFilter` de `interactive-smoke.py` con `importlib`, usa solo
la biblioteca estándar y no necesita busybox. Variables: `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global), `ACCEL` y `SERIAL_LOG` (opcional). En
fallo imprime las últimas 40 líneas de la consola, termina QEMU y borra el
tmpfile de variables OVMF; en éxito imprime `filemap-smoke: OK`.

## Cargador dinámico y ld.so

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

## bash y coreutils dinámicos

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

## PTY y bash -i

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

## stop/continue sin PTY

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

## Job control sobre PTY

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

## Hilos y pthread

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

El fixture C de este smoke se describe en
[`fixtures-y-userland.md`](fixtures-y-userland.md).
