# 01 — arranque y shell

[← Índice del catálogo](../03-smokes.md) · [Siguiente: gráficos →](02-graficos.md)

Guía de uso: [`docs/smokes-arranque-y-shell.md`](../../smokes-arranque-y-shell.md) · Requisitos y comandos: [`qemu/README.md`](../../../qemu/README.md).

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

## 2quater. KMA-M0..M3 (`kma-smoke.py`)

**Qué valida.** El arranque KMA con `KmaManager` tras paging y AP parking:
fixtures embebidos `demo.kmod`, `demo-imports.kmod` y `demo-bad.kmod`, firma
Ed25519/keyring, plan de páginas, relocaciones, W^X, `Busy` al intentar
descargar referenciado, `init`/`exit`/teardown, imports/exports, rechazo del
fixture manipulado y ausencia de `kernel: kma error`. Exige en serie:

- `kernel: boot ok`;
- `kernel: kma init=0x4b4d41`;
- `kernel: kma exit=ok`;
- `kernel: kma imports=ok`;
- `kernel: kma tampered=rejected`.

No espera al prompt: el loader corre antes de la primera sonda de driver. Los
fixtures van embebidos en el PE; no hay que copiarlos a la ESP.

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

**Limitaciones.** No hay descarga en caliente real con APs/SMP ni exposición de
stats por `/proc`/sysfs; el cargador no recupera faults dentro del módulo.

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

## 2quinquies. Inventario ACPI/DMAR y VT-d (`iommu-smoke.py`)

**Qué valida.** El inventario ACPI y VT-d de F5. Arranca la ESP dos veces con
QEMU/OVMF:

1. `-machine q35 -device intel-iommu`: exige
   `kernel: acpi tables=N dsdt=yes|no ssdt=N`,
   `kernel: iommu dmar units=N` con `N > 0`, `kernel: iommu remap ok`,
   `kernel: boot ok` y el prompt `kernel> `, y rechaza `kernel: acpi error`,
   `kernel: iommu error`, `kernel: iommu remap error`, `kernel: boot error` y
   `kernel: panic`.
2. Sin `intel-iommu`: exige el mismo inventario ACPI y acepta
   `kernel: iommu dmar none` o la ausencia de la línea, pero rechaza unidades
   DMAR inesperadas.

No hay NIC ni discos extra: el único cambio entre arranques es el IOMMU
emulado. `iommu-ir-smoke.py` añade interrupt remapping y dominios por BDF con
`intel-iommu,intremap=on,caching-mode=on` + e1000e (`kernel: iommu ir ok`,
`kernel: iommu domains=N>0`, `e1000e msix=1`, `irq>0`) y comprueba que con
`intremap=off` no aparece `kernel: iommu ir`. El kernel implementa y valida
remapping/IR/dominios por BDF; el parseo de rutas sigue y quedan context tables
de usuario, fault queues, IOTLB avanzado y validación física.

**Requisitos.** `qemu-system-x86_64` con `q35` e `intel-iommu`, OVMF, una ESP
válida y `python3`. Variables: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `ACCEL` (tcg),
`TIMEOUT` (90 s por arranque en `iommu-smoke.py`; 120 s por arranque en
`iommu-ir-smoke.py`) y `SERIAL_LOG` (opcional; el segundo arranque usa
`<SERIAL_LOG>.noiommu`). La matriz lo activa con `IOMMU=1` (e `IOMMU_IR=1`) y
lo omite si falta `python3` o el dispositivo.

**Comando.**

```bash
python3 repos/kernel-tests/qemu/iommu-smoke.py esp
IOMMU=1 SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
```

**Salida.** `iommu-smoke: OK`.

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
y diagnóstico está en [smokes-arranque-y-shell.md](../../smokes-arranque-y-shell.md). El fixture no se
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
`Kavrion version`, `bb: status=0` y el prompt `kernel> `. `cat /dev/null` debe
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
tick, sin calibrar); no hay `epoll_create`, `EPOLLEXCLUSIVE` ni anidamiento de
epoll; `EPOLLET` y `EPOLLONESHOT` se cubren con tests host del kernel
(`fd/epoll.rs`, `syscall/f6_tests.rs`, `syscall/f6_epoll_tests.rs`); `eventfd`
está soportado; `ppoll` ignora la máscara de señales y las señales pendientes
cancelan con `EINTR`.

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
4 GiB de tamaño), escribe y relee un patrón en cada página, valida `mmap` anónimo privado
`PROT_READ|PROT_WRITE|PROT_EXEC` y `mprotect` RW->RWX->RX->RW, comprueba con
`fork` + `wait4` que un hijo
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

**Qué valida.** El Bloque 2 de F2, los pins compartidos de F2.1 y el
`MAP_SHARED|PROT_WRITE` de tmpfs. Espera `kernel> `, envía `filemap` y exige
`filemap: shared rw ok`, `filemap: ok` y `filemap: status=0` (en cualquier
orden) más el prompt siguiente. El builtin hace `fork` +
`execve("/bin/filemap")`; el fixture monta `/proc` si hace falta, mapea
`/hello.txt` (tmpfs) con `PROT_READ|MAP_PRIVATE`, comprueba el prefijo
`hello from tmpfs\n` y exige `EINVAL` para un `offset` no alineado.

Sobre `/hello.txt` (tmpfs, `shared_writable`), `mmap` con
`PROT_READ|PROT_WRITE|MAP_SHARED` devuelve una dirección válida y comparte la
página con un segundo `MAP_SHARED` de solo lectura; escribir por el primer
mapping se ve en el segundo, `msync` acepta `MS_SYNC`, `MS_ASYNC` y
`MS_ASYNC|MS_INVALIDATE` y escribe de vuelta al inodo mientras el mapping
sigue vivo, `mprotect` RO->RW sobre el segundo mapping conserva el pin y la
compartición, y el fixture restaura el contenido original antes de desmapear y
escribir `filemap: shared rw ok`.

Después mapea `/usr/bin/hello-dyn` desde el `CpioFs` montado en `/usr`: como
ese inodo no es `shared_writable`, `MAP_SHARED|PROT_WRITE` y `mprotect` a
`PROT_WRITE` sobre un `MAP_SHARED` de solo lectura siguen devolviendo `EINVAL`
y un `MAP_PRIVATE` `PROT_READ|PROT_EXEC` verifica el magic ELF. Si hay
`CpioFs`, además lee `PageCacheRefs:` de `/proc/meminfo`, comprueba que un
`mmap` read-only añade un pin, que el hijo de `fork` hereda el pin compartido
y que `munmap` lo libera; imprime `filemap: share ok` y el smoke lo exige
cuando ve `filemap: cpio ok`. Si el fichero no existe (`ENOENT`), el fixture
imprime `filemap: cpio skip`; el smoke lo acepta y lo registra en el log, de
modo que el camino tmpfs se valida aunque el `CpioFs` aún no esté montado.

El padre cosecha con `wait4(WNOHANG)` + `sched_yield` e imprime
`filemap: status=0`; si el fixture muere por señal añade `raw=<status>`.

**Driver y variables.** Reutiliza `QemuSession`/`AnsiFilter` con `importlib`,
usa solo la biblioteca estándar, no necesita busybox y acepta `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global, 60 s por defecto), `ACCEL` y
`SERIAL_LOG` (opcional). En fallo imprime las últimas 40 líneas de la consola,
termina QEMU y borra el tmpfile de variables OVMF; el éxito se anuncia como
`filemap-smoke: OK`.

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
