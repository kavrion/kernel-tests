# kernel-tests — estructura

Este documento describe qué hay en cada carpeta y archivo, dónde añadir pruebas
nuevas y qué no debe entrar en este repositorio. Es la referencia para no
duplicar drivers, no romper la matriz y no versionar artefactos.

## 1. Árbol

```text
kernel-tests/
├── README.md              # Uso, estado, variables y comandos de los smokes
├── LICENSE                # GPL-3.0-or-later
├── NOTICE                 # Copyright y atribución
├── rust-toolchain.toml    # Toolchain 1.100.0 y targets del workspace
├── .gitignore             # Ignora target/, logs, userland/build/ y __pycache__/
├── docs/
│   ├── README.md          # Índice y punto de entrada
│   ├── tecnica.md         # Diseño, cobertura, CI y criterios de release
│   └── estructura.md      # Este documento
├── ci/
│   ├── README.md          # Matriz F0/L0, requisitos, líneas serie y logs
│   └── github-actions.yml # Boceto de workflow; no está activo
├── qemu/
│   ├── README.md          # Requisitos de QEMU/OVMF y detalle de los smokes
│   ├── boot-smoke.sh      # Arranque UEFI y patrones serie mínimos
│   ├── matrix-smoke.sh    # Orquestador de todos los smokes + screenshot
│   ├── interactive-smoke.py # Driver serie QemuSession/AnsiFilter + smoke de shell
│   ├── ash-smoke.py       # Aceptación F1/F2 con ash interactiva de busybox
│   ├── signal-smoke.py    # Señales básicas y Ctrl-C (necesita busybox)
│   ├── poll-smoke.py      # poll/ppoll bloqueantes + epoll básico
│   ├── preempt-smoke.py   # Preempción por timer con el fixture spin
│   ├── fpu-smoke.py       # Estado FPU/SSE2 por tarea con el fixture fpu
│   ├── high-smoke.py      # Región alta de usuario con el fixture highmem
│   ├── filemap-smoke.py   # mmap file-backed (tmpfs + CpioFs) con filemap
│   ├── dyn-smoke.py       # Bloque 3: hello-dyn dinámico (PT_INTERP/ld.so)
│   ├── bash-smoke.py      # Bloque 4: bash y coreutils dinámicos
│   ├── pty-smoke.py       # Bloque 6: /dev/ptmx, /dev/pts/N y bash -i
│   ├── pthread-smoke.py   # Bloque 7: pthread create/join, mutex y condición
│   ├── virtio-smoke.py    # virtio-blk legacy de lectura + virtio-rng
│   ├── ext4-smoke.py      # ext4 read-only sobre virtio-blk (imagen real)
│   ├── partition-smoke.py # MBR/GPT y primera partición ext4 en /mnt
│   ├── overlay-smoke.py   # demo /overlay: lower, copy-up y whiteout
│   └── __pycache__/       # Generado por Python; ignorado
└── userland/
    ├── README.md          # Fixtures, ELF, ABI, build.sh y stack SysV
    ├── build.sh           # Compila los .rs, crea el cpio y lo verifica
    ├── user.ld            # Linker script: entry 0x400000, R-X y RW, .bss
    ├── hello.rs           # Fixture de compatibilidad con int 0x80
    ├── shell.rs           # init interactivo; builtins y lanzadores
    ├── echo.rs            # /bin/echo con argc/argv en el stack inicial
    ├── spin.rs            # /bin/spin: bucle sin syscalls para preempción
    ├── fpu.rs             # /bin/fpu: XMM0..XMM7 a través de syscalls y spin
    ├── sig.rs             # /bin/sig: rt_sigaction, rt_sigreturn y SIG_IGN
    ├── polltest.rs        # /bin/polltest: poll y epoll_wait bloqueantes
    ├── highmem.rs         # /bin/highmem: región alta, mmap y SIGSEGV
    ├── filemap.rs         # /bin/filemap: mmap file-backed (tmpfs + CpioFs)
    ├── pty.rs             # /bin/pty: PTY maestro/esclavo y bash -i
    ├── pthread.c          # /usr/bin/pthread: pthreads glibc (C, dinámico)
    └── build/             # Generado e ignorado (elf, cpio, staging, busybox,
                           #   closure dinámica de cache/rootfs, pthread.elf)
```

## 2. Responsabilidad de cada archivo

### Raíz y documentación

| Archivo | Responsabilidad |
|---|---|
| `README.md` | Explica niveles, estado real, comandos de cada smoke y variables comunes. Es la referencia de uso. |
| `docs/README.md` | Índice, estado resumido y orden recomendado de lectura/ejecución. |
| `docs/tecnica.md` | Pirámide de pruebas, QEMU/OVMF, cobertura ABI, gráficos, estrés, CI y puertas de release. |
| `docs/estructura.md` | Árbol, responsabilidades, puntos de extensión, tests y límites de este repo. |
| `rust-toolchain.toml` | Fija Rust 1.100.0 y los targets `x86_64-unknown-none`/`x86_64-unknown-uefi`. |
| `.gitignore` | Evita versionar `target/`, `*.log`, `userland/build/` y `__pycache__/`. |
| `LICENSE`, `NOTICE` | Licencia GPL-3.0-or-later y atribución. |

### `ci/`

| Archivo | Responsabilidad |
|---|---|
| `ci/README.md` | Matriz F0/L0 ejecutable: comandos, criterios, requisitos, variables, líneas serie esperadas, logs y criterio de merge. |
| `ci/github-actions.yml` | Boceto de workflow (fmt, clippy, test, UEFI offline, boot TCG, screenshot). No se ejecuta desde este repo; se copia a `.github/workflows/ci.yml` al activarlo. |

`ci/` no contiene lógica de prueba: documenta y orquesta lo que ya existe en
`qemu/` y en `kernel-tools`.

### `qemu/`

| Archivo | Responsabilidad |
|---|---|
| `boot-smoke.sh` | Acepta una ESP o una imagen, arranca QEMU/OVMF y exige los patrones de arranque (`kernel: boot ok`, `arch`, `syscall`, framebuffer, memoria, paging, ACPI, APIC, timer, procesos, `kernel> `). Usa `ACCEL=tcg` por defecto. |
| `matrix-smoke.sh` | Ejecuta, en este orden, boot TCG, boot KVM si existe `/dev/kvm`, virtio, ext4, partition, overlay, interactivo, ash, signal, poll, preempt, fpu, high, filemap, dyn, bash, pty, pthread y screenshot. Guarda logs en `target/kernel-tests/` y permite omitir cada paso con variables (`EXT4=0`, `PARTITION=0`, `OVERLAY=0`, `POLL=0`, `HIGH=0`, `FILEMAP=0`, `DYN=0`, `BASH=0`, `PTY=0`, `PTHREAD=0`, ...). `BASH` se recupera de `/proc/$$/environ` porque bash la sobrescribe. |
| `interactive-smoke.py` | Define el driver `QemuSession`/`AnsiFilter` y el smoke de shell: `ls`, `cat`, `pid`, `fork`, `run`, `exit`. Con `BUSYBOX=1` añade `bb`, applets y `bsh`. |
| `ash-smoke.py` | Test de aceptación de ash interactiva: builtins, `ls -l` (modo y tamaño), pipes, `dd`, redirecciones, `/dev/null` y procfs. Se omite con código 0 si falta el fixture busybox. |
| `signal-smoke.py` | Verifica `sig` (`rt_sigaction`, `rt_sigreturn`, `SIG_IGN`) y `Ctrl-C` (byte 0x03) sobre ash; necesita busybox en la imagen. |
| `poll-smoke.py` | Ejecuta `poll` y exige `poll ok`, `epoll ok` y `poll: status=0`; valida `Pending::Poll`/`Epoll`, `epoll_create1`/`epoll_ctl`/`epoll_wait` y la lectura posterior de los pipes. |
| `preempt-smoke.py` | Ejecuta `spin` y exige al menos una línea `kernel: preempt `; no necesita busybox. |
| `fpu-smoke.py` | Ejecuta `fpu` y exige `fpu ok`/`fpu: status=0`; valida `FXSAVE`/`FXRSTOR` y `CR4.OSFXSR`; no necesita busybox. |
| `high-smoke.py` | Ejecuta `highmem` y exige `highmem: ok`/`highmem: status=0`; valida la región alta de 64 GiB, `mmap`/`mprotect`/`munmap`, W^X (`EINVAL`), `EFAULT` y `SIGSEGV`; no necesita busybox y falla si el kernel no soporta la región. |
| `filemap-smoke.py` | Ejecuta `filemap` y exige `filemap: ok`/`filemap: status=0`; valida `mmap` file-backed sobre tmpfs (`/hello.txt`) y el `CpioFs` en `/usr` (`/usr/bin/hello-dyn`), con `EINVAL` para `offset` no alineado y `MAP_SHARED|PROT_WRITE`; acepta y registra `filemap: cpio skip`; no necesita busybox. |
| `dyn-smoke.py` | Ejecuta `dyn` y exige `hello dynamic`/`dyn: status=0` y el prompt siguiente; valida `/usr/bin/hello-dyn` (`ET_DYN`, `PT_INTERP` a `/lib64/ld-linux-x86-64.so.2`) a través del loader. Inspecciona el `initramfs.cpio` y falla con un mensaje claro si falta la closure dinámica; no necesita busybox. Se ejecuta por defecto (`DYN=1`) y requiere el loader del Bloque 3. |
| `bash-smoke.py` | Ejecuta `bash` y exige `bash-ok`, `pipe-ok` y `bash: status=0` y el prompt siguiente; valida `/usr/bin/bash -c` con pipe, `cat` y `ls`/`head`, el loader y las bibliotecas readline/ncurses/libcap. Inspecciona el `initramfs.cpio` y falla claro si falta la closure de bash/coreutils; no necesita busybox. Se ejecuta por defecto (`BASH=1`) y requiere el Bloque 4 integrado. |
| `pty-smoke.py` | Ejecuta `pty` y exige `pty-ok`, `pty: ok` y `pty: status=0` y el prompt siguiente; valida `/dev/ptmx`, `TIOCSPTLCK`/`TIOCGPTN`/`TIOCSCTTY`, `/dev/pts/<N>`, `setsid`/`dup2` y `bash -i` con `TERM=dumb`. Inspecciona el `initramfs.cpio` y falla claro si faltan `bin/pty` o la closure de bash; reporta `pty: fail open-master`/`open-slave`/`ptnum`. No necesita busybox. Se ejecuta por defecto (`PTY=1`) y requiere el Bloque 6 integrado. |
| `pthread-smoke.py` | Ejecuta `pthread` y exige `pthread: join ok`, `pthread: cond ok`, `pthread: ok`, `pthread: status=0` y el prompt siguiente; valida `/usr/bin/pthread` (C, glibc dinámica, mutex y condición). Inspecciona el `initramfs.cpio` y falla claro si faltan el fixture, libc o `ld.so`; reporta `pthread: fail <step>` como falta de `CLONE_THREAD`/futex. No necesita busybox. Se ejecuta por defecto (`PTHREAD=1`), se omite si el fixture no se compiló y requiere el Bloque 7 integrado. |
| `virtio-smoke.py` | Arranca con un disco raw temporal de 1 MiB (`KERNEL0!`) y virtio-rng; exige capacidad 2048, sector 0 y `virtio-rng ok`; comprueba que el disco no cambió. El disco no es ext4, así que exige además el flujo normal con `kernel: ext4 none` implícito. |
| `ext4-smoke.py` | Crea una imagen ext4 de 16 MiB con `mkfs.ext4 -d` (`hello.txt`, `subdir/`), la adjunta como virtio-blk legacy y exige `kernel: ext4 mounted`, `ls /mnt`, `cat /mnt/hello.txt` y `kernel: userland exit status=0`; se omite si falta `mkfs.ext4`. |
| `partition-smoke.py` | Crea dos imágenes de 32 MiB (MBR con `sfdisk` tipo 83 en 2048/32768 y GPT con `sgdisk -n 1:2048:32767 -t 1:8300`), formatea la partición con `mkfs.ext4 -E offset` sin loop/root, valida tabla y magic ext4, y exige `ls /mnt`, `cat /mnt/hello.txt` (`hello from partition`) y el prompt siguiente en cada arranque; se omite si faltan `sfdisk`, `sgdisk` o `mkfs.ext4`. |
| `overlay-smoke.py` | Ejecuta `ls /overlay` y `cat /overlay/hello.txt`, entra en ash (`bb sh`), crea `new.txt` (copy-up), borra `hello.txt` (whiteout `.wh.hello.txt`) y comprueba ENOENT; necesita el fixture busybox y se omite si falta. |
| `__pycache__/` | Caché de Python generada al ejecutar los smokes; no se edita ni se versiona. |

Los smokes de consola comparten el driver de `interactive-smoke.py` mediante
`importlib`. No añadas otro driver ni `pexpect`: usa `QemuSession` y
`AnsiFilter`, y mantén las variables comunes `OVMF_CODE`, `OVMF_VARS`, `QEMU`,
`TIMEOUT`, `ACCEL` y `SERIAL_LOG`.

### `userland/`

| Archivo | Responsabilidad |
|---|---|
| `hello.rs` | Fixture mínimo con `int 0x80` (ABI i386): valida carga de `.data`/`.bss` y la gate de compatibilidad. |
| `shell.rs` | `init` interactivo con ABI `syscall` x86_64. Implementa builtins de consola, archivos, procesos (`fork`, `run`, `spin`, `fpu`, `sig`, `poll`, `highmem`, `filemap`, `dyn`, `bash`, `pty`) y busybox (`bb`, `bsh`). |
| `echo.rs` | `/bin/echo`: `_start` naked, lee `argc`/`argv` del stack inicial SysV y usa `write`/`exit`. |
| `spin.rs` | `/bin/spin`: bucle de usuario de 300M iteraciones sin syscalls; al terminar escribe `spin done`. |
| `fpu.rs` | `/bin/fpu`: carga XMM0..XMM7 con SSE2, los conserva durante 1000 `sched_yield` y un spin, y verifica la copia. |
| `sig.rs` | `/bin/sig`: handler de `SIGUSR1` con restorer naked (`rt_sigreturn`), `SIGTERM` con `SIG_IGN` y salida 0. |
| `polltest.rs` | `/bin/polltest`: bloqueo en `poll(POLLIN, -1)` y `epoll_wait(-1)` hasta que un hijo escribe en un pipe; verifica payload, `events` y `data`, e imprime `poll ok`/`epoll ok`. |
| `highmem.rs` | `/bin/highmem`: `mmap` anónimo en la región alta de 64 GiB, patrón por página, W^X (`EINVAL`), `mprotect`/`munmap`, hijos que mueren con `SIGSEGV` y `EFAULT` en `write`; imprime `highmem: ok` o `highmem: fail`. |
| `filemap.rs` | `/bin/filemap`: `mmap` file-backed de `/hello.txt` (tmpfs) y `/usr/bin/hello-dyn` (`CpioFs` en `/usr`), magic ELF, `EINVAL` para `offset` no alineado y `MAP_SHARED|PROT_WRITE`; imprime `filemap: cpio ok`/`filemap: cpio skip`, `filemap: ok` o `filemap: fail`. |
| `pty.rs` | `/bin/pty`: abre `/dev/ptmx`, desbloquea con `TIOCSPTLCK`, obtiene `N` con `TIOCGPTN`, abre `/dev/pts/<N>`, hace `setsid`/`TIOCSCTTY`/`dup2` en el hijo y ejecuta `bash -i`; el padre escribe `echo pty-ok`, lee con `poll` y cosecha; imprime `pty: ok` o `pty: fail <step> [<errno>]`. |
| `pthread.c` | `/usr/bin/pthread`: fixture C con glibc dinámica; dos hilos incrementan un contador con mutex 10000 veces cada uno, `pthread_join` y comprobación de 20000, y condición con `signal`/`wait`; imprime `pthread: join ok`/`cond ok`/`ok` o `pthread: fail <step>`. |
| `user.ld` | Script de enlace: base `0x400000`, `ENTRY(_start)`, `PT_LOAD` R-X y RW, `.bss` al final del segmento RW. |
| `build.sh` | Compila `hello`, `shell`, `echo`, `spin`, `fpu`, `sig`, `polltest`, `highmem`, `filemap` y `pty`; si hay `gcc`/`cc` y `cache/rootfs`, compila `pthread.c -O2 -pthread`, lo empaqueta como `usr/bin/pthread` y valida su intérprete/`NEEDED`; copia la closure dinámica mínima de `cache/rootfs` (hello-dyn y bash/coreutils) si existe; crea el staging, empaqueta `newc` con `bsdcpio`/`cpio` y verifica entry, segmentos y contenido. |
| `build/` | Salida generada: `.elf`, `initramfs.cpio`, `initramfs-root/`, la closure de `cache/rootfs` (hello-dyn y bash/coreutils) y, si existe, `busybox`. Ignorado por git. |
| `README.md` | Contrato de los fixtures: layout ELF, ABI de syscalls, builtins, stack inicial y verificación manual. |

`build/busybox` es un fixture opcional que el usuario deja manualmente. No se
descarga ni se versiona; `build.sh` lo copia a `bin/busybox` y crea symlinks de
applets solo si existe.

`cache/rootfs` (en la raíz del workspace, fuera de este repo) es la cache del
rootfs Arch de pruebas. `build.sh` no la copia entera: cuando existe, toma solo
la closure dinámica mínima (`usr/bin/hello-dyn`, los `ld-linux-x86-64.so.2` de
`lib64/` y `lib/`, `usr/lib/libc.so.6` y, si están,
`usr/lib/ld-linux-x86-64.so.2` y `usr/lib/libm.so.6`) más la closure de
bash/coreutils del Bloque 4 (`usr/bin/bash`, `ls`, `cat`, `grep`, `sort`,
`wc`, `head`, `env`, `id`, `uname`, `echo`, `pwd`, `true`, `false`, `sleep` y
`usr/lib/libreadline.so.8`, `libncursesw.so.6`, `libcap.so.2`,
`libpcre2-8.so.0`, solo los que existan) con `cp -a`, y la verifica en el cpio.
El smoke `filemap` acepta que el kernel todavía no monte ese subárbol como
`CpioFs`; `dyn-smoke.py`, `bash-smoke.py` y `pty-smoke.py` son más estrictos e
inspeccionan el cpio para exigir la closure de hello-dyn, la de bash/coreutils
y `bin/pty` con la closure de bash, respectivamente. `pthread.elf` no viene de
`cache/rootfs`: lo genera `build.sh` con `gcc`/`cc -O2 -pthread` cuando la cache
existe y lo exige `pthread-smoke.py` junto con libc y `ld.so`.

## 3. Dónde añadir código nuevo

### Un smoke nuevo

1. Crea el script en `qemu/`:
   - shell: `qemu/<nombre>-smoke.sh` siguiendo `boot-smoke.sh` (ESP o imagen,
     `set -euo pipefail`, timeout, cleanup);
   - consola interactiva: `qemu/<nombre>-smoke.py` reutilizando
     `interactive-smoke.py` con `importlib` y el driver `QemuSession`.
2. Acepta el mismo contrato de argumentos y entorno que los demás:
   `[ESP_DIR]` (por defecto `esp/` del workspace), `OVMF_CODE`, `OVMF_VARS`,
   `QEMU`, `TIMEOUT`, `ACCEL` y `SERIAL_LOG` opcional.
3. Si necesita un binario o comportamiento nuevo, añade el fixture en
   `userland/` (ver abajo) y actualiza su README.
4. Regístralo en `qemu/matrix-smoke.sh` con una variable de omisión
   (`<NOMBRE>=1` por defecto, `0` lo omite), el mismo `TIMEOUT` y `ACCEL=tcg`;
   actualiza `qemu/README.md`, `README.md`, `docs/tecnica.md` y la tabla de
   `ci/README.md`. `ext4-smoke.py` es el ejemplo F3 que comprueba `mkfs.ext4`
   y sale con 0 si falta; `partition-smoke.py` hace lo mismo con `sfdisk`,
   `sgdisk` y `mkfs.ext4`; `overlay-smoke.py` es el ejemplo F3 que necesita el
   fixture busybox y se omite si falta.
5. Si el smoke debe correr en CI, actualiza `ci/github-actions.yml` y el
   criterio de merge de `ci/README.md`.

### Un fixture de userland nuevo

1. Crea `userland/<nombre>.rs` con `#![no_std]`, `#![no_main]`, `_start` y
   panic handler; usa `user.ld` y el ABI `syscall` (o `int 0x80` solo si el
   fixture prueba esa entrada). La excepción es un fixture C con libc como
   `pthread.c`: se declara la dependencia de `gcc`/`cc`, se compila aparte y se
   omite con aviso si falta el compilador o la cache.
2. Añade el programa a la lista `for program in ...` de `userland/build.sh`,
   a la copia del staging (`init` o `bin/<nombre>`) y a la verificación del
   cpio.
3. Si el fixture debe ejecutarse desde la shell, añade el builtin o el argv
   correspondiente en `shell.rs` y actualiza `userland/README.md`.
4. Añade o amplía el smoke de `qemu/` que lo ejercita; no lo pruebes solo con
   inspección manual.

### Una línea serie obligatoria nueva

Actualiza la lista de patrones de `qemu/boot-smoke.sh`, la tabla de líneas de
`ci/README.md` y el ejemplo de salida del README si cambia el contrato. No
hagas que un patrón informativo rompa el smoke sin documentarlo.

### CI

La matriz vive en `ci/README.md` y el boceto en `ci/github-actions.yml`. Un job
nuevo debe añadirse a ambos y respetar: Rust 1.100.0, build offline, QEMU/OVMF,
`python3` y ausencia de red salvo el job explícito de pacman.

## 4. Dónde van los tests

- **Tests de host**: en cada crate del workspace (`kernel-*`), no aquí.
- **Self-tests de guest**: en el kernel, no aquí.
- **Tests e2e**: en `qemu/`; son la razón de ser de este repo.
- **Fixtures**: en `userland/`; se compilan y empaquetan con `build.sh`.
- No hay `Cargo.toml` ni tests de `cargo` en `kernel-tests`. No añadas un crate
  solo para probar scripts: usa los smokes y `ci/`.

## 5. Qué no debe entrar

- Código del kernel, drivers o librerías internas; este repo solo prueba el
  sistema desde fuera.
- Crates o dependencias externas para los smokes; Python debe usar solo la
  biblioteca estándar y bash las herramientas del sistema.
- `busybox` versionado, binarios descargados, initramfs generados o `.elf`.
- Logs, screenshots, `target/`, `__pycache__/` o `userland/build/`.
- Rutas locales absolutas en scripts o documentación (usa rutas relativas al
  workspace o variables de entorno).
- Smokes que necesiten red, salvo el job explícito de pacman documentado en
  `ci/`.

## 6. Artefactos generados e ignorados

| Ruta | Origen | Estado |
|---|---|---|
| `userland/build/` | `userland/build.sh` | Ignorado por `.gitignore`; incluye `.elf`, `initramfs.cpio`, `initramfs-root/` y `busybox` opcional. |
| `qemu/__pycache__/` | Python al importar los smokes | Ignorado. |
| `target/` | Cargo/xtask | Ignorado. |
| `target/kernel-tests/*.log` | `matrix-smoke.sh` | Logs de boot TCG/KVM y variables OVMF temporales. |
| `esp/` | `cargo xtask image` (raíz del workspace) | Fuera de este repo; no se versiona. |
| `/tmp/kernel-*.log`, `/tmp/kernel-screenshot.*` | Smokes y `cargo xtask screenshot` | Temporales del sistema; no forman parte del repo. |

Si un artefacto nuevo debe conservarse para depuración, documéntalo en
`ci/README.md` y añade el patrón a `.gitignore`; no lo dejes como archivo
versionado.
