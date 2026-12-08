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
- `python3` para los smokes interactivos, virtio, ext4, overlay, ash, signal,
  poll, preempt, fpu y high. `matrix-smoke.sh` los omite con un aviso si falta, salvo
  que se haya pedido explícitamente el paso interactivo.
- `e2fsprogs` (`mkfs.ext4`) para el smoke ext4; si falta, el paso se omite con
  un aviso y código 0.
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
| `virtio-smoke.py` | virtio-blk legacy de lectura (disco temporal de 1 MiB) y virtio-rng. | No |
| `ext4-smoke.py` | ext4 read-only sobre virtio-blk: imagen real de 16 MiB con `mkfs.ext4 -d`, `ls /mnt`, `cat /mnt/hello.txt` y salida. | No |
| `overlay-smoke.py` | Demo overlay en `/overlay`: lower `hello.txt`/`dir`, copy-up con `echo >`, `cat` del archivo nuevo y whiteout tras `rm` (cat con ENOENT); ash y shell salen con 0. | Sí (si falta, se omite con código 0) |
| `matrix-smoke.sh` | Orquesta todos los anteriores y, opcionalmente, el screenshot. | Según el paso |

`matrix-smoke.sh` ejecuta, en este orden: boot TCG, boot KVM si `/dev/kvm` está
disponible, virtio, ext4, overlay, interactivo, ash, signal, poll, preempt, fpu,
high y screenshot.
Los logs de boot quedan en `target/kernel-tests/`.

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
python3 repos/kernel-tests/qemu/virtio-smoke.py
python3 repos/kernel-tests/qemu/ext4-smoke.py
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
python3 virtio-smoke.py ../esp
python3 ext4-smoke.py ../esp
python3 overlay-smoke.py ../esp
```

## Variables

Comunes: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (segundos, 60 por
defecto), `ACCEL` (`tcg` por defecto) y `SERIAL_LOG` (opcional; guarda la
consola cruda).

`boot-smoke.sh` añade `OVMF_VARS_TMP` y usa `SERIAL_LOG` con un valor por
defecto propio. `matrix-smoke.sh` añade `KVM`, `VIRTIO`, `EXT4`, `OVERLAY`,
`INTERACTIVE`, `ASH`, `SIGNAL`, `POLL`, `PREEMPT`, `FPU`, `HIGH` y
`SCREENSHOT`; cada uno se omite con `0`.
`ext4-smoke.py` se omite solo si falta `mkfs.ext4` (o `python3` en la matriz).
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

Para el detalle de comandos y marcadores, consulta el
[`README` del repo](../README.md) y [`docs/tecnica.md`](../docs/tecnica.md).
