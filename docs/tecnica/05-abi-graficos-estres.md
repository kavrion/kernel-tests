# 05 — ABI, gráficos y estrés

[← Índice](../tecnica.md) · [Anterior: matriz y variables](04-matriz-y-variables.md) · [Siguiente: CI y release →](06-ci-y-release.md)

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
arranca QEMU, hace `screendump` y verifica cuatro bandas RGB/W con tolerancia 8
por canal. El comportamiento y los requisitos están en
[03-smokes.md](03-smokes.md); aquí se documenta la estrategia de la fase.

Siguientes pasos de la cobertura gráfica:

- Inyectar input (teclado/ratón) y comparar píxeles con una referencia estable.
- Mantener 24 h de compositor sin fugas ni crashes.

## 3. Estrés y fuzz

- syzkaller sobre syscalls (F3+).
- `cargo-fuzz` para parsers (ELF, cpio, FS, red, ACPI).
- Power-cut: matar QEMU en momentos aleatorios; comprobar fsck/montaje.
- 24 h de `stress-ng`-like en guest.
