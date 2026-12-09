# qemu — requisitos y smokes

Smokes de arranque e integración sobre QEMU/OVMF. Todos usan la consola serie
para sincronizarse y comparten el driver `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` (importado con `importlib`, sin `pexpect`).

## Requisitos

- `qemu-system-x86_64` con máquina `q35`.
- OVMF/edk2:
  - Arch: `edk2-ovmf`; por defecto se usan
    `/usr/share/edk2/x64/OVMF_CODE.4m.fd` y `OVMF_VARS.4m.fd`.
  - Debian/Ubuntu: exporta `OVMF_CODE` y `OVMF_VARS` si están en otra ruta.
- Una ESP preparada con `EFI/BOOT/BOOTX64.EFI` e `initramfs.cpio`;
  `cargo xtask image` la genera en `esp/` en la raíz del workspace.
- `python3` para los smokes interactivos, virtio, ext4, partition, overlay,
  ash, signal, poll, preempt, fpu, high, filemap, dyn, bash, pty y pthread.
  `matrix-smoke.sh` los omite con un aviso si falta, salvo que se haya pedido
  explícitamente el paso interactivo.
- `gcc` o `cc` (opcional) para compilar el fixture C `userland/pthread.c` con
  `-O2 -pthread`; sin compilador, `build.sh` lo omite con el aviso
  `pthread: fixture omitido (sin gcc)` y la matriz omite el paso pthread.
- `cache/rootfs` (fixture del workspace, fuera de este repo) para que el cpio
  incluya `usr/bin/hello-dyn`, la closure de bash/coreutils y las bibliotecas
  del `CpioFs`; si no existe, `build.sh` genera el initramfs sin esa closure y
  `filemap` imprime `filemap: cpio skip`, que el smoke acepta. `dyn-smoke.py`,
  `bash-smoke.py` y `pty-smoke.py` son más estrictos: inspeccionan el cpio y
  fallan con un mensaje claro si faltan `usr/bin/hello-dyn`,
  `lib64/ld-linux-x86-64.so.2` o `usr/lib/libc.so.6`, o la closure de bash
  (`usr/bin/bash`, `libreadline.so.8`, `libncursesw.so.6`, `libcap.so.2`, los
  coreutils `cat`/`ls`/`head` y el intérprete). `pty-smoke.py` exige además
  `bin/pty` (lo empaqueta `build.sh` siempre) y la closure de bash para
  `bash -i`. `pthread-smoke.py` exige `usr/bin/pthread` (solo se empaqueta si
  `build.sh` encontró `gcc`/`cc` y `cache/rootfs`), el intérprete y libc.
- `e2fsprogs` (`mkfs.ext4`) para los smokes ext4 y partition; `util-linux`
  (`sfdisk`) y `gdisk` (`sgdisk`) para el smoke partition. Si falta la
  herramienta correspondiente, el paso se omite con un aviso y código 0.
- `userland/build/busybox` (fixture opcional, no versionado) para el smoke
  overlay (`bb sh`, escrituras y whiteout); si falta, se omite con un aviso y
  código 0.
- `bash`, `timeout` y `grep` para `boot-smoke.sh` y `matrix-smoke.sh`.

## Smokes

| Script | Qué prueba | Necesita busybox |
|---|---|---|
| `boot-smoke.sh` | Arranque UEFI, framebuffer, memoria, paging, ACPI/APIC, timer, procesos, `kernel> `. Acepta una ESP o una imagen. | No |
| `interactive-smoke.py` | Shell interactiva: `ls`, `cat`, `pid`, `fork`, `run`, `exit`; con `BUSYBOX=1`, `bb`, applets y `bsh`. | Opcional |
| `ash-smoke.py` | Aceptación F1/F2: ash interactiva, `ls -l`, pipes, `dd`, redirecciones, `/dev/null` y procfs. | Sí (si falta, se omite con código 0) |
| `signal-smoke.py` | `sig` (`rt_sigaction`/`rt_sigreturn`, `SIG_IGN`) y `Ctrl-C` (0x03) sobre ash. | Sí |
| `poll-smoke.py` | `poll`: bloqueo real en `poll(POLLIN, -1)` hasta que un hijo escribe, luego `epoll_create1`/`epoll_ctl`/`epoll_wait`; exige `poll ok`, `epoll ok` y `poll: status=0`. | No |
| `preempt-smoke.py` | Preempción por timer con `spin`: exige `kernel: preempt `. | No |
| `fpu-smoke.py` | Estado FPU/SSE2 por tarea con `fpu`: `fpu ok` y `fpu: status=0`. | No |
| `high-smoke.py` | Región alta de usuario (64 GiB) con `highmem`: `mmap`/`mprotect`/`munmap`, W^X (`EINVAL`), `EFAULT` y `SIGSEGV` en hijos; exige `highmem: ok` y `highmem: status=0`. Falla contra un kernel sin la región alta. | No |
| `filemap-smoke.py` | `mmap` file-backed con `filemap`: `/hello.txt` en tmpfs y `/usr/bin/hello-dyn` en el `CpioFs` de `/usr`; exige `filemap: ok` y `filemap: status=0` y acepta/registra `filemap: cpio skip`. | No |
| `dyn-smoke.py` | Bloque 3: `dyn` ejecuta `/usr/bin/hello-dyn` (`ET_DYN` con `PT_INTERP` a `ld.so`); exige `hello dynamic` y `dyn: status=0` y falla con un mensaje claro si el cpio no lleva la closure dinámica. | No |
| `bash-smoke.py` | Bloque 4: `bash` ejecuta `/usr/bin/bash -c` con `echo` y un pipeline hacia `cat`; exige `bash-ok`, `pipe-ok` y `bash: status=0` y falla con un mensaje claro si el cpio no lleva bash/readline/coreutils. | No |
| `pty-smoke.py` | Bloque 6: `pty` abre `/dev/ptmx`, desbloquea el esclavo (`TIOCSPTLCK`), obtiene `N` (`TIOCGPTN`), abre `/dev/pts/<N>`, hace `setsid`/`TIOCSCTTY`/`dup2` y ejecuta `bash -i`; exige `pty-ok`, `pty: ok` y `pty: status=0` y falla claro si faltan `bin/pty`, la closure de bash o `/dev/ptmx`. | No |
| `pthread-smoke.py` | Bloque 7: `pthread` ejecuta `/usr/bin/pthread` (`gcc -O2 -pthread`, dinámico glibc), con dos hilos de contador y mutex, `join` y condición; exige `pthread: join ok`, `pthread: cond ok`, `pthread: ok` y `pthread: status=0`, y falla claro si faltan el fixture, libc, `ld.so` o el soporte `CLONE_THREAD`/futex. | No |
| `virtio-smoke.py` | virtio-blk legacy de lectura (disco temporal de 1 MiB) y virtio-rng. | No |
| `ext4-smoke.py` | ext4 read-only sobre virtio-blk: imagen real de 16 MiB con `mkfs.ext4 -d`, `ls /mnt`, `cat /mnt/hello.txt` y salida. | No |
| `partition-smoke.py` | MBR/GPT sobre virtio-blk: dos imágenes de 32 MiB (`sfdisk` tipo 83 en 2048/32768 y `sgdisk -n 1:2048:32767 -t 1:8300`), ext4 con `-E offset` sin loop/root, `ls /mnt`, `cat /mnt/hello.txt` y `hello from partition`. | No |
| `overlay-smoke.py` | Demo overlay en `/overlay`: lower `hello.txt`/`dir`, copy-up con `echo >`, `cat` del archivo nuevo y whiteout tras `rm` (cat con ENOENT); ash y shell salen con 0. | Sí (si falta, se omite con código 0) |
| `matrix-smoke.sh` | Orquesta todos los anteriores y, opcionalmente, el screenshot. | Según el paso |

`matrix-smoke.sh` ejecuta, en este orden: boot TCG, boot KVM si `/dev/kvm` está
disponible, virtio, ext4, partition, overlay, interactivo, ash, signal, poll,
preempt, fpu, high, filemap, dyn, bash, pty, pthread y screenshot.
El paso partition se ejecuta por defecto (`PARTITION=1`) tras ext4, usa
`ACCEL=tcg` y el mismo `TIMEOUT` por arranque, y requiere `sfdisk`, `sgdisk`,
`mkfs.ext4` y un kernel que lea la tabla y monte la primera partición en
`/mnt`; se omite con `PARTITION=0` o si falta alguna herramienta, y falla si el
kernel aún no integra `kernel-fs::partition::read_partitions`.
Los logs de boot quedan en `target/kernel-tests/`. El paso dyn se ejecuta por
defecto (`DYN=1`) y requiere el loader de `PT_INTERP` del Bloque 3: contra el
kernel actual falla con `ENOEXEC` o marcadores ausentes, y se omite con
`DYN=0`. El paso bash se ejecuta por defecto (`BASH=1`), va después del dyn y
requiere la closure de bash/coreutils en la imagen y el loader dinámico
integrado; se omite con `BASH=0` (exportada en el entorno del comando, porque
bash sobrescribe la variable `BASH` con la ruta del shell) y falla con
`ENOEXEC`/`ENOENT`/marcadores ausentes si aún no está integrado el Bloque 4.
El paso pty se ejecuta por defecto (`PTY=1`), va después del bash y requiere
`/dev/ptmx`, `/dev/pts/N` y los ioctls del Bloque 6; se omite con `PTY=0` y
falla con `pty: fail open-master`/`open-slave`/`ptnum` si aún no está
integrado. El paso pthread se ejecuta por defecto (`PTHREAD=1`), va después del
pty y requiere el fixture `usr/bin/pthread` en la imagen y el soporte de hilos
del Bloque 7 (`CLONE_THREAD`/`CLONE_VM`, futex compartido y `exit_group`); se
omite con `PTHREAD=0` y, si el fixture no se compiló (sin `gcc`/`cc` o sin
`cache/rootfs`), se omite con un aviso. Si el fixture está en la imagen pero el
kernel aún no tiene hilos reales, falla con `pthread: fail <step>` o
marcadores ausentes.

## Uso

Desde la raíz del workspace:

```bash
cargo xtask image
bash repos/kernel-tests/qemu/matrix-smoke.sh

# Solo boot, sin screenshot
SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Smokes individuales
python3 repos/kernel-tests/qemu/interactive-smoke.py
BUSYBOX=1 python3 repos/kernel-tests/qemu/interactive-smoke.py
python3 repos/kernel-tests/qemu/ash-smoke.py
python3 repos/kernel-tests/qemu/signal-smoke.py
python3 repos/kernel-tests/qemu/poll-smoke.py
python3 repos/kernel-tests/qemu/preempt-smoke.py
python3 repos/kernel-tests/qemu/fpu-smoke.py
python3 repos/kernel-tests/qemu/high-smoke.py
python3 repos/kernel-tests/qemu/filemap-smoke.py
python3 repos/kernel-tests/qemu/dyn-smoke.py
python3 repos/kernel-tests/qemu/bash-smoke.py
python3 repos/kernel-tests/qemu/pty-smoke.py
python3 repos/kernel-tests/qemu/pthread-smoke.py
python3 repos/kernel-tests/qemu/virtio-smoke.py
python3 repos/kernel-tests/qemu/ext4-smoke.py
python3 repos/kernel-tests/qemu/partition-smoke.py
python3 repos/kernel-tests/qemu/overlay-smoke.py
cargo xtask screenshot
```

Desde este directorio, con una ESP concreta:

```bash
./boot-smoke.sh ../esp
bash matrix-smoke.sh ../esp
python3 interactive-smoke.py ../esp
python3 ash-smoke.py ../esp
python3 signal-smoke.py ../esp
python3 poll-smoke.py ../esp
python3 preempt-smoke.py ../esp
python3 fpu-smoke.py ../esp
python3 high-smoke.py ../esp
python3 filemap-smoke.py ../esp
python3 dyn-smoke.py ../esp
python3 bash-smoke.py ../esp
python3 pty-smoke.py ../esp
python3 pthread-smoke.py ../esp
python3 virtio-smoke.py ../esp
python3 ext4-smoke.py ../esp
python3 partition-smoke.py ../esp
python3 overlay-smoke.py ../esp
```

## Variables

Comunes: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (segundos, 60 por
defecto), `ACCEL` (`tcg` por defecto) y `SERIAL_LOG` (opcional; guarda la
consola cruda).

`boot-smoke.sh` añade `OVMF_VARS_TMP` y usa `SERIAL_LOG` con un valor por
defecto propio. `matrix-smoke.sh` añade `KVM`, `VIRTIO`, `EXT4`, `PARTITION`,
`OVERLAY`, `INTERACTIVE`, `ASH`, `SIGNAL`, `POLL`, `PREEMPT`, `FPU`, `HIGH`,
`FILEMAP`, `DYN`, `BASH`, `PTY`, `PTHREAD` y `SCREENSHOT`; cada uno se omite
con `0`. `BASH` es una
variable especial de bash, así que el script recupera el valor exportado desde
`/proc/$$/environ`; para omitir el paso hay que pasarla en el entorno
(`BASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh`).
`pthread-smoke.py` se omite en la matriz si no existe
`userland/build/pthread.elf` (sin `gcc`/`cc` o sin `cache/rootfs`).
`ext4-smoke.py` se omite solo si falta `mkfs.ext4` (o `python3` en la matriz).
`partition-smoke.py` se omite si falta `sfdisk`, `sgdisk` o `mkfs.ext4` (o
`python3` en la matriz); usa un `TIMEOUT` por arranque (MBR y GPT) y, si se
define `SERIAL_LOG`, escribe ambos flujos en orden.
`overlay-smoke.py` se omite si falta `userland/build/busybox` (o `python3` en la
matriz) porque necesita `bb sh`.
`interactive-smoke.py` añade `BUSYBOX` (`0` por defecto; `1` ejecuta la
secuencia busybox si existe el fixture).

## Artefactos

- `target/kernel-tests/boot-smoke-tcg.log` y `boot-smoke-kvm.log`.
- `target/kernel-tests/ovmf-vars-*.fd` (copias temporales de las variables).
- `/tmp/kernel-screenshot.ppm` y `/tmp/kernel-screenshot-serial.log` con
  `cargo xtask screenshot`.
- `userland/build/busybox` es el fixture opcional, no versionado.
- `userland/build/pthread.elf` es el fixture C opcional; solo existe si
  `build.sh` encontró `gcc`/`cc` y `cache/rootfs`.

Para el detalle de comandos y marcadores, consulta el
[`README` del repo](../README.md) y [`docs/tecnica.md`](../docs/tecnica.md).
