# kernel-tests — documentación técnica

**Versión:** 0.14 · **Estado:** F0 completo, L0 inicial, aceptación F1 de ash interactivo, señales básicas y Ctrl-C, `poll`/`ppoll` bloqueantes y `epoll` básico, preempción por timer, estado FPU/SSE2 por tarea, región alta de usuario (`mmap`/`mprotect`/`munmap`, W^X, `EFAULT` y `SIGSEGV`), smoke virtio legacy blk+rng, smoke ext4 read-only sobre virtio-blk y demo overlay `/overlay` con copy-up/whiteout (host + QEMU/OVMF + shell interactiva)

Documentación relacionada: [`README.md`](../README.md) (uso y estado),
[`estructura.md`](estructura.md) (árbol y límites), [`qemu/README.md`](../qemu/README.md)
(requisitos y smokes), [`userland/README.md`](../userland/README.md) (fixtures y
ABI) y [`ci/README.md`](../ci/README.md) (matriz y CI).

## 1. Propósito

Verificar el sistema completo, no solo unidades: que la imagen arranque, que el
ABI funcione con binarios Arch reales y que el escritorio no se rompa.

## 2. Pirámide

1. Host unit tests (en cada crate).
2. Kernel self-tests (en guest).
3. Boot smoke QEMU/OVMF.
4. Conformidad ABI (LTP subset, glibc, `strace` diff).
5. Integración (pacman, systemd, compositor).
6. Fuzz/estrés (syzkaller, power-cut).
7. Hardware lab.
8. Rendimiento.

## 3. QEMU/OVMF

Comando base del smoke test:

```bash
qemu-system-x86_64 -machine q35 -m 2G -smp 2 \
  -drive if=pflash,format=raw,readonly=on,file="$OVMF_CODE" \
  -drive if=pflash,format=raw,file="$OVMF_VARS" \
  -drive format=raw,file="$IMAGE" \
  -serial stdio -display none -no-reboot
```

Se espera `kernel: boot ok` en serie antes del timeout.

`boot-smoke.sh` usa `ACCEL=tcg` por defecto y acepta `ACCEL=kvm`.
`qemu/matrix-smoke.sh` lo ejecuta con TCG y, si `/dev/kvm` existe y es
accesible, también con KVM; después ejecuta el smoke virtio (blk + rng)
`qemu/virtio-smoke.py` con `ACCEL=tcg` (`VIRTIO=0` lo omite), el smoke ext4
`qemu/ext4-smoke.py` con `ACCEL=tcg` (`EXT4=0` lo omite; también se omite si
falta `mkfs.ext4`), el smoke overlay `qemu/overlay-smoke.py` con `ACCEL=tcg`
(`OVERLAY=0` lo omite; también se omite si falta `python3` o el fixture
busybox), el smoke interactivo `qemu/interactive-smoke.py` con
`ACCEL=tcg` (`INTERACTIVE=0` lo omite), el smoke ash `qemu/ash-smoke.py` con `ACCEL=tcg` (`ASH=0` lo omite),
el smoke de señales y Ctrl-C `qemu/signal-smoke.py` con `ACCEL=tcg`
(`SIGNAL=0` lo omite), el smoke de `poll`/`epoll` `qemu/poll-smoke.py` con
`ACCEL=tcg` (`POLL=0` lo omite), el smoke de preempción `qemu/preempt-smoke.py` con
`ACCEL=tcg` (`PREEMPT=0` lo omite), el smoke de estado FPU/SSE2 por tarea
`qemu/fpu-smoke.py` con `ACCEL=tcg` (`FPU=0` lo omite), el smoke de la región
alta de usuario `qemu/high-smoke.py` con `ACCEL=tcg` (`HIGH=0` lo omite) y
`cargo xtask screenshot` (`SCREENSHOT=0` lo omite). Los logs de la matriz se
guardan en `target/kernel-tests/`.

El smoke interactivo usa stdio de QEMU (`-serial stdio`), espera el prompt
`kernel> ` y envía `ls`, `cat /hello.txt`, `pid`, `fork`, `run` y `exit`; exige
`hello.txt`, `hello from tmpfs`, `pid 1`, `child pid 2`, `wait pid=2 status=7`,
`hello from exec`, `run: status=0` y `kernel: userland exit status=0`. El
`TIMEOUT` es global para el arranque y los comandos, y el script siempre
termina QEMU y borra el tmpfile de variables OVMF.

El smoke ash es el test e2e permanente de aceptación F1 con la ash interactiva
de busybox. Espera `kernel> `, entra con `bb sh` y ejecuta `ls /`,
`cat /hello.txt`, `ls -l /hello.txt`, `echo hi`, el pipeline
`echo pipe | cat` (pipe/pipe2, `fork`, `dup2` sobre ambos extremos),
`ls / | head -n 1` cuando existe el symlink `head`, el pipeline
`busybox dd if=/dev/zero bs=4096 count=2 | busybox cat >/dev/null` cuando dd
está disponible, las redirecciones `echo redir > /tmp/redir`,
`cat /tmp/redir`, `echo x > /dev/null` y `cat /dev/null`, `ls /dev`,
`mount -t proc proc /proc`, `ls /proc`, `cat /proc/version`, `umount /proc` y
`exit`. Exige `hello.txt`, `hello from tmpfs`, el modo `-rw-r--r--` y el tamaño
17 de `ls -l`, `hi`, `pipe`, `bin`, `redir`, `null` y `zero`, `uptime` y
`version`, `Linux version`, `bb: status=0` y el prompt `kernel> `.
`cat /dev/null` debe dejar el tramo entre el comando y el prompt sin más que
espacio en blanco. Las redirecciones usan la tabla de fds por proceso, `dup2` y
`O_TRUNC` (ignorado en `/dev/null`). El arranque de `bb sh` falla si imprime
`can't access tty; job control turned off`: con termios reales,
`TIOCGPGRP`/`TIOCSPGRP` y `pgid`/`sid` por proceso, ash pasa a ser el grupo de
primer plano. Tras cada comando espera el prompt de ash; acepta `/ # `,
`/proc # ` y `# ` porque el prompt puede incluir el cwd. Reutiliza el driver
`QemuSession`/`AnsiFilter` de `interactive-smoke.py` con `importlib`, usa solo
la biblioteca estándar y no depende de `pexpect`. Variables: `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global), `ACCEL` y `SERIAL_LOG` (opcional). Si
falta el fixture opcional `userland/build/busybox`, imprime
`ash-smoke: skipped (busybox fixture missing)` y sale con 0; `matrix-smoke.sh`
también lo omite con un mensaje. En fallo imprime las últimas 40 líneas de la
consola, termina QEMU y borra el tmpfile de variables OVMF. Limitaciones: la
entrega de `SIGCHLD` es mínima; `SIGINT` se entrega por la consola (`Ctrl-C`),
pero `SIGTSTP` no suspende ni reanuda y procfs es estática.

El smoke de señales (`qemu/signal-smoke.py`) valida el camino básico de señales
y el `Ctrl-C` de la consola. Espera `kernel> `, envía `sig` y exige
`sig handler ok`, `sig ignore ok` y `sig: status=0` (en cualquier orden) más el
prompt siguiente: el builtin hace `fork` + `execve("/bin/sig")`, que cubre
`rt_sigaction`/`rt_sigreturn` con `SIGUSR1`, `SIG_IGN` para `SIGTERM`, `kill`
sobre el propio proceso y el estado de salida cosechado con `wait4`. Después
entra en la ash interactiva con `bb sh`, envía `cat\r`, espera 0,8 s y escribe
el byte crudo `0x03` (`VINTR`) directamente en el stdin de QEMU (sin el `\r`
que añade el driver) para que la consola entregue `SIGINT` al grupo de primer
plano; exige el prompt `# ` de vuelta, ejecuta `echo after\r` y comprueba la
salida `after` y el prompt, sale de ash con `exit\r` y exige `bb: status=0` y
`kernel> `, y por último `exit\r` con `kernel: userland exit status=0`.
Reutiliza `QemuSession`/`AnsiFilter` de `interactive-smoke.py` con `importlib`,
usa solo la biblioteca estándar y acepta `OVMF_CODE`, `OVMF_VARS`, `QEMU`,
`TIMEOUT` (global, 60 s por defecto), `ACCEL` y `SERIAL_LOG` (opcional). En
fallo imprime las últimas 40 líneas de la consola, termina QEMU y borra el
tmpfile de variables OVMF; el éxito se anuncia como `signal-smoke: OK`.
Necesita busybox en la imagen (`bb sh`). Limitaciones: no hay `stop`/`cont` ni
suspensión con `SIGTSTP`; `kill` y `tgkill` usan el modelo de un hilo por grupo
(sin hilos reales) y `SIGKILL` no se prueba porque no se puede capturar ni
ignorar.

El smoke de `poll`/`epoll` (`qemu/poll-smoke.py`) valida el bloqueo real de
`poll`/`ppoll` y la familia `epoll` básica. Espera `kernel> `, envía `poll` y
exige `poll ok`, `epoll ok`, `poll: status=0` (en cualquier orden) y el prompt
siguiente. El builtin hace `fork` + `execve("/bin/polltest")`; el fixture crea
un pipe, deja al hijo girando en ring 3 hasta que el padre se bloquea en
`poll(read_fd, POLLIN, -1)`, verifica el payload tras la escritura del hijo y
repite el intercambio con `epoll_create1`/`epoll_ctl(ADD)`/`epoll_wait(-1)`
comprobando `events` y `data`. El padre cosecha con `wait4(WNOHANG)` +
`sched_yield` e imprime `poll: status=0`. Reutiliza `QemuSession`/`AnsiFilter`
de `interactive-smoke.py` con `importlib`, usa solo la biblioteca estándar, no
necesita busybox y acepta `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (global,
60 s por defecto), `ACCEL` y `SERIAL_LOG` (opcional). En fallo imprime las
últimas 40 líneas de la consola, termina QEMU y borra el tmpfile de variables
OVMF; el éxito se anuncia como `poll-smoke: OK`. Limitaciones: `poll`/`ppoll`
usan ticks nominales del LAPIC (precisión de un tick, sin calibrar); no hay
`epoll_create`, `EPOLLET`, `EPOLLONESHOT`, `eventfd` ni anidamiento de epoll;
`ppoll` ignora la máscara de señales y las señales pendientes cancelan con
`EINTR`.

El smoke de preempción (`qemu/preempt-smoke.py`) comprueba que la IRQ 32
desaloja una tarea de ring 3 que no hace syscalls. Espera `kernel> `, envía
`spin` y exige `spin: parent alive`, `spin done`, `spin: status=0` y al menos
una línea `kernel: preempt `; luego espera el prompt, envía `exit` y exige
`kernel: userland exit status=0`. El builtin `spin` hace `fork` + `execve` de
`/bin/spin`: el hijo ejecuta 300M iteraciones de usuario sin syscalls y el
padre imprime `spin: parent alive` y hace polling con `wait4(WNOHANG)` +
`sched_yield`; sin preempción el padre no vuelve a ejecutarse hasta que el hijo
termina. Reutiliza `QemuSession`/`AnsiFilter` de `interactive-smoke.py` con
`importlib`, usa solo la biblioteca estándar, no necesita busybox y acepta
`OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (global, 60 s por defecto), `ACCEL`
y `SERIAL_LOG` (opcional). En fallo imprime las últimas 40 líneas de la consola,
termina QEMU y borra el tmpfile de variables OVMF. El quantum del LAPIC usa
`TIMER_INITIAL_COUNT = 100_000` (no calibrado) para que el tick sea corto en
TCG.

El smoke FPU (`qemu/fpu-smoke.py`) valida el estado FPU/SSE por tarea. Espera
`kernel> `, envía `fpu` y exige `fpu ok` y `fpu: status=0` (el orden puede
variar) y el prompt siguiente; después envía `exit` y exige
`kernel: userland exit status=0`. El builtin `fpu` hace `fork` + `execve` de
`/bin/fpu`, que carga XMM0..XMM7 con SSE2 `movdqu`, los mantiene vivos durante
1000 `sched_yield` y un spin de 300M iteraciones sin syscalls, y verifica la
copia. El padre hace polling con `wait4(WNOHANG)` + `sched_yield` e imprime
`fpu: status=<code>`. El test demuestra que el kernel habilita SSE en ring 3
(`CR4.OSFXSR`) y guarda/restaura los XMM por tarea con `FXSAVE`/`FXRSTOR` tanto
en las entradas/salidas de syscall como en la preempción por timer; sin ello el
hijo imprime `fpu mismatch` y sale con 1 (o sufre `#UD` en el primer `movdqu`).
Reutiliza `QemuSession`/`AnsiFilter` de `interactive-smoke.py` con `importlib`,
usa solo la biblioteca estándar, no necesita busybox y acepta `OVMF_CODE`,
`OVMF_VARS`, `QEMU`, `TIMEOUT` (global, 60 s por defecto), `ACCEL` y
`SERIAL_LOG` (opcional). En fallo imprime las últimas 40 líneas de la consola,
termina QEMU y borra el tmpfile de variables OVMF; el éxito se anuncia como
`fpu-smoke: OK`. Limitación: no hay XSAVE/AVX; `CR4.OSXSAVE` se limpia, una
instrucción AVX provoca `#UD` y el fixture solo usa SSE2 (XMM), no YMM.

El smoke de la región alta (`qemu/high-smoke.py`) valida el camino de memoria
de usuario de F2. Espera `kernel> `, envía `highmem` y exige `highmem: ok` y
`highmem: status=0` (en cualquier orden) más el prompt siguiente. El builtin
hace `fork` + `execve("/bin/highmem")`; el fixture usa `mmap` anónimo en la
región de 64 GiB (`0x0000_0010_0000_0000`), escribe y relee un patrón en cada
página, exige `EINVAL` para `PROT_WRITE|PROT_EXEC`, comprueba con `fork` +
`wait4` que un hijo que escribe una página read-only y otro que lee una página
desmunmapada mueren con `SIGSEGV`, exige `EFAULT` (-14) en
`write(1, USER_HIGH_BASE+0x0200_0000, 1)`, valida `MAP_FIXED` en
`USER_HIGH_BASE+0x0100_0000` y termina con `highmem: ok`. El padre cosecha con
`wait4(WNOHANG)` + `sched_yield` e imprime `highmem: status=0`; si el fixture
muere por señal añade `raw=<status>` para que el smoke lo distinga de una
salida normal. Reutiliza `QemuSession`/`AnsiFilter` de `interactive-smoke.py`
con `importlib`, usa solo la biblioteca estándar, no necesita busybox y acepta
`OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (global, 60 s por defecto), `ACCEL`
y `SERIAL_LOG` (opcional). En fallo imprime las últimas 40 líneas de la
consola, termina QEMU y borra el tmpfile de variables OVMF; el éxito se anuncia
como `high-smoke: OK`. No debe ejecutarse contra un kernel sin la región alta:
el fixture imprime `highmem: fail` y el smoke falla.

El smoke virtio (`qemu/virtio-smoke.py`) arranca la ESP con un disco raw
temporal de 1 MiB (`mkstemp`) cuyo sector 0 empieza por `KERNEL0!`, adjuntado
con `-drive if=none,id=disk,file=<img>,format=raw` y
`-device virtio-blk-pci,disable-modern=on,drive=disk`, y añade
`-device virtio-rng-pci,disable-modern=on`. Exige
`kernel: virtio-blk capacity=2048` (1 MiB = 2048 sectores de 512 bytes),
`kernel: virtio-blk sector0=0x000000004e52454b` (primer dword little-endian de
`KERN`, calculado a partir del patrón) y `kernel: virtio-rng ok`. Después
termina QEMU, comprueba que la imagen sigue conteniendo `KERNEL0!` (el
self-test de boot solo lee), borra la imagen y las variables OVMF temporales y
anuncia `virtio-smoke: OK`. En fallo imprime las últimas 40 líneas de la
consola y sale con 1. Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` con `importlib`, usa solo la biblioteca estándar y no
depende de `pexpect`. Variables: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT`,
`ACCEL` y `SERIAL_LOG` (opcional). Limitación: prueba solo el self-test de
lectura del bloque y la inicialización del RNG; `write_sectors` y
`fill_random` están cubiertos por tests de host sin I/O real, pero no se
ejercitan en el arranque. El disco del smoke no contiene ext4, así que el boot
registra `kernel: ext4 none`.

El smoke ext4 (`qemu/ext4-smoke.py`) crea una imagen real de 16 MiB con
`mkfs.ext4 -q -F -b 4096 -d <root> <img> 16M` a partir de un directorio con
`hello.txt` (`hello from ext4\n`) y `subdir/`. Arranca QEMU/OVMF con
`-drive if=none,id=disk,file=<img>,format=raw` y
`-device virtio-blk-pci,disable-modern=on,drive=disk`, espera
`kernel: ext4 mounted`, envía `ls /mnt` (exige `hello.txt` y `subdir`),
`cat /mnt/hello.txt` (exige `hello from ext4`) y `exit` (exige
`kernel: userland exit status=0`). Limpia siempre imagen, árbol temporal y
variables OVMF. Si falta `mkfs.ext4`, imprime
`ext4-smoke: skipped (mkfs.ext4 not found...)` y sale con 0. Reutiliza
`QemuSession`/`AnsiFilter` con `importlib` y acepta `SERIAL_LOG`. Limitación:
valida montaje y lectura, no escritura, journal ni page cache; el overlay se
prueba aparte en `overlay-smoke.py`.

El smoke overlay (`qemu/overlay-smoke.py`) valida la demo `/overlay` del
kernel: un lower tmpfs read-only con `hello.txt` (`hello from overlay\n`) y
`dir/a`, un upper tmpfs writable y un work tmpfs validado pero sin usar.
Espera `kernel> `, comprueba el lower con `ls /overlay` (`hello.txt`, `dir`) y
`cat /overlay/hello.txt` (`hello from overlay`), entra en ash con `bb sh` y
ejercita el copy-up y el whiteout: `echo new > /overlay/new.txt` (el archivo
nuevo queda en el upper), `cat /overlay/new.txt` (`new`),
`rm /overlay/hello.txt` (al existir solo en el lower, el upper recibe el
whiteout `.wh.hello.txt`) y `cat /overlay/hello.txt`, que debe fallar con
ENOENT (`No such file` o `cat: error`). Un `true` posterior restaura `$?`
porque `exit` sin argumentos usa el estado del último comando; después exige
`bb: status=0` y el prompt `kernel> `, y el `exit` final
`kernel: userland exit status=0`. En fallo imprime las últimas 40 líneas de la
consola, termina QEMU y borra el tmpfile de variables OVMF; en éxito anuncia
`overlay-smoke: OK`. Reutiliza `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` con `importlib`, usa solo la biblioteca estándar y
acepta `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (global, 60 s por defecto),
`ACCEL` y `SERIAL_LOG` (opcional). Necesita el fixture
`userland/build/busybox` (`bb sh`); si falta, imprime
`overlay-smoke: skipped (busybox fixture missing)` y sale con 0. Limitaciones
del overlay: sin xattrs/ACL, sin directorios opacos ni redirect, sin rename y
sin copia de metadatos de directorios más allá del modo necesario para crear
hijos; el workdir se valida pero no se usa. La escritura y el whiteout usan
`openat`/`unlink` (syscall 87) y el VFS existente.

La matriz siguiente es la completa (nightly); F0/L0 solo cubre TCG/KVM con
2 vCPU y 2 GiB.

| Dimensión | Valores |
|---|---|
| Aceleración | TCG, KVM |
| CPUs | 1, 4 (8 nightly) |
| RAM | 512 MiB, 4 GiB, 16 GiB |
| Disco | virtio-blk, NVMe |
| Entrada | virtio-input, xHCI |
| Red | virtio-net, e1000e |
| GPU | virtio-gpu, headless |
| Build | debug, release |
| Boot | kernel+initramfs, UKI |

## 4. ABI

- LTP subset (`syscalls/`, `fs/`, `mm/`, `sched/`).
- glibc tests, pthreads, señales, vDSO.
- Señales básicas: `sig` cubre `rt_sigaction`, `kill`, `rt_sigreturn`,
  `SIG_IGN` y el estado de `wait4`; `Ctrl-C` (0x03) entrega `SIGINT` al grupo
  de primer plano de la consola. Sin `stop`/`cont` ni suspensión.
- `strace` comparado contra Arch.
- `pacman -Sy`, `pacman -S tree`, `pacman -Qkk`.
- systemd: `systemd-analyze verify`, `systemctl`, `journalctl`.

## 5. Gráficos e2e

- F0/L0: `cargo xtask screenshot` arranca QEMU, hace `screendump` y verifica
  cuatro bandas RGB/W con tolerancia 8.
- Inyectar input (teclado/ratón) y comparar píxeles con referencia estable.
- 24 h de compositor sin fugas ni crashes.

## 6. Estrés y fuzz

- syzkaller sobre syscalls (F3+).
- `cargo-fuzz` para parsers (ELF, cpio, FS, red, ACPI).
- Power-cut: matar QEMU en momentos aleatorios; comprobar fsck/montaje.
- 24 h de `stress-ng`-like en guest.

## 7. CI

La matriz F0/L0 y los comandos exactos están en `ci/README.md`; el boceto de
workflow (fmt/clippy/test, build UEFI offline, boot TCG y screenshot) está en
`ci/github-actions.yml`. Para activarlo, cópialo a
`.github/workflows/ci.yml`.

| Job | Cuándo | Qué |
|---|---|---|
| fmt/clippy | PR | estilo y lints |
| host | PR | `cargo test --workspace` |
| uefi-offline | PR | `cargo xtask uefi --release --offline`; PE en `target/x86_64-unknown-uefi/release/` |
| boot-tcg | PR | `SCREENSHOT=0 qemu/matrix-smoke.sh` (incluye virtio, ext4, overlay si hay busybox, interactivo, ash si hay fixture, signal, poll, preempt, fpu y high) |
| boot-kvm | PR/local | `qemu/matrix-smoke.sh` si el runner tiene `/dev/kvm` |
| screenshot | PR/nightly | `cargo xtask screenshot` |
| LTP/syzkaller | nightly (futuro) | F2/F3+ |
| matrix | nightly | TCG/KVM/SMP/RAM |
| hardware | nightly | laboratorio |

Criterio de merge: fmt + clippy + host + uefi-offline + boot + screenshot +
ABI del nivel actual.

## 8. Puertas de release

1. Matriz QEMU verde.
2. LTP/syzkaller sin regresiones.
3. Power-cut sin corrupción.
4. Rollback a Linux probado.
5. Paquete `kernel` instalado en QEMU y X.
6. SBOM/checksums/firmas publicados.

## 9. Próximos pasos

1. `boot-smoke.sh` real con la imagen de F0/L0 (hecho).
2. `qemu/matrix-smoke.sh` con TCG/KVM y screenshot (hecho).
3. Smoke interactivo por serie con `qemu/interactive-smoke.py` (hecho).
4. Aceptación F1 con ash interactivo en `qemu/ash-smoke.py` (hecho); el
   bloque ABI de F2 añade `ls -l`/`statx`, `getdents`, termios/pgrp y job
   control básico.
5. Smoke e2e del self-test virtio-blk legacy con disco temporal y del
   virtio-rng legacy en `qemu/virtio-smoke.py` (hecho).
6. Smoke e2e del estado FPU/SSE2 por tarea en `qemu/fpu-smoke.py` (hecho).
7. Smoke e2e de señales básicas y Ctrl-C en `qemu/signal-smoke.py` (hecho).
8. Smoke e2e de `poll`/`ppoll` bloqueantes y `epoll` básico en
   `qemu/poll-smoke.py` (hecho).
9. Smoke e2e de ext4 read-only sobre virtio-blk en `qemu/ext4-smoke.py`
   (hecho, F3).
10. Smoke e2e de la demo overlay `/overlay` (lower, copy-up y whiteout) en
    `qemu/overlay-smoke.py` (hecho, F3).
11. Fixture y smoke de la región alta de usuario (64 GiB VA, `mmap` anónimo,
    `mprotect`/`munmap`, W^X, `EFAULT` y `SIGSEGV`) en `userland/highmem.rs` y
    `qemu/high-smoke.py` (integrado con `HIGH=1` y verde con el soporte de
    `kernel-core::user_space` y las VMAs de `kernel`).
12. Script L1 (bash/coreutils).
13. Script L2 (pacman) con mirror local.
14. LTP subset y syzkaller en nightly.
15. Harness de input/screenshot.
16. Job de hardware.
