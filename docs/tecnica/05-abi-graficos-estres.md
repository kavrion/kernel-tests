# 05 — ABI, gráficos y estrés

[← Índice](../tecnica.md) · [Anterior: matriz y variables](04-matriz-y-variables.md) · [Siguiente: validación local y release →](06-ci-y-release.md)

## 1. ABI

- LTP subset (`syscalls/`, `fs/`, `mm/`, `sched/`).
- glibc tests, pthreads, señales, vDSO.
- Señales básicas: `sig` cubre `rt_sigaction`, `kill`, `rt_sigreturn`,
  `SIG_IGN` y el estado de `wait4`; `Ctrl-C` (0x03) entrega `SIGINT` al grupo
  de primer plano de la consola. `job` cubre `SIGSTOP`/`SIGCONT` y
  `WUNTRACED`/`WCONTINUED`; `ptyjob` cubre el job control de `bash -i`.
- `strace` comparado contra Arch.
- `pacman -Sy`, `pacman -S tree`, `pacman -Qkk`.
- systemd: `systemd-analyze verify`, `systemctl`, `journalctl`.

## 2. Gráficos e2e

El gate actual de F0/L0 es el smoke de screenshot: `cargo xtask screenshot`
arranca QEMU, hace `screendump` y verifica una consola monocroma con texto y sin color
por canal. El comportamiento y los requisitos están en
[03-smokes/02-graficos.md](03-smokes/02-graficos.md); aquí se documenta la
estrategia de la fase.

F4.1/F4.2 están integrados: `/dev/dri/card0` con dumb buffers y `mmap` de
dispositivo (backend de memoria o virtio-gpu) y `/dev/input/event0`.
`kernel-gfx` aporta el `Compositor` software (`Windows`, `Terminal`, `Editor`,
`Monitor`, daño y `copy_screen_to`), `TextGrid`/fuente y los tipos/ioctls de
la uAPI DRM.

F4.3 cierra la presentación de usuario. `userland/compositor.rs` enlaza el rlib
real de `kernel-gfx` para `x86_64-unknown-none` y ejecuta este camino:

```text
Compositor 640x400 (Surface)
  -> render() (terminal + editor + monitor)
  -> copy_screen_to(mapping, pitch / 4)
  -> dumb buffer XRGB8888 (pitch 2560, 1.024.000 bytes)
  -> ADDFB2 -> SETCRTC 640x400 -> PAGE_FLIP (RESOURCE_FLUSH en virtio-gpu)
  -> relectura de píxeles desde el mapping
```

El fixture usa un bump allocator `no_std` sobre un arena estático de 16 MiB.
Como la ventana estática baja del kernel es de 4 MiB, `user-compositor.ld`
coloca `.arena` como sección `NOBITS` en la ventana alta y la asigna a un
`PT_NULL`; el fixture la materializa con `mmap(MAP_FIXED|MAP_ANONYMOUS)` antes
de la primera asignación. El binario pesa unos 61 KiB porque el arena no ocupa
bytes en el ELF. `qemu/compositor-smoke.py` lo prueba en QEMU/KVM con
`virtio-gpu-pci` y exige los marcadores `compositor: drm ok`, `render ok`,
`flip ok`, `ok` y `status=0`; la matriz lo controla con `COMPOSITOR`.

Siguientes pasos de la cobertura gráfica:

- Inyectar input (teclado/ratón) y comparar píxeles con una referencia estable.
- Añadir eventos de page flip y daño incremental real (hoy el flip es síncrono).
- Mantener 24 h de compositor sin fugas ni crashes.

## 3. Estrés y fuzz

- syzkaller sobre syscalls (F3+).
- `cargo-fuzz` para parsers (ELF, cpio, FS, red, ACPI).
- Power-cut: matar QEMU en momentos aleatorios; comprobar fsck/montaje.
- 24 h de `stress-ng`-like en guest.
