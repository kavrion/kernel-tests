# kernel-tests — documentación técnica

**Versión:** 0.3 · **Estado:** F0.2b verde (host + QEMU/OVMF)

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
accesible, también con KVM; después corre `cargo xtask screenshot`
(`SCREENSHOT=0` lo omite). Los logs de la matriz se guardan en
`target/kernel-tests/`.

La matriz siguiente es la completa (nightly); F0.2b solo cubre TCG/KVM con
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
- `strace` comparado contra Arch.
- `pacman -Sy`, `pacman -S tree`, `pacman -Qkk`.
- systemd: `systemd-analyze verify`, `systemctl`, `journalctl`.

## 5. Gráficos e2e

- F0.2b: `cargo xtask screenshot` arranca QEMU, hace `screendump` y verifica
  cuatro bandas RGB/W con tolerancia 8.
- Inyectar input (teclado/ratón) y comparar píxeles con referencia estable.
- 24 h de compositor sin fugas ni crashes.

## 6. Estrés y fuzz

- syzkaller sobre syscalls (F3+).
- `cargo-fuzz` para parsers (ELF, cpio, FS, red, ACPI).
- Power-cut: matar QEMU en momentos aleatorios; comprobar fsck/montaje.
- 24 h de `stress-ng`-like en guest.

## 7. CI

La matriz F0.2b y los comandos exactos están en `ci/README.md`; el boceto de
workflow (fmt/clippy/test, build UEFI offline, boot TCG y screenshot) está en
`ci/github-actions.yml`. Para activarlo, cópialo a
`.github/workflows/ci.yml`.

| Job | Cuándo | Qué |
|---|---|---|
| fmt/clippy | PR | estilo y lints |
| host | PR | `cargo test --workspace` |
| uefi-offline | PR | `cargo xtask uefi --release --offline`; PE en `target/x86_64-unknown-uefi/release/` |
| boot-tcg | PR | `SCREENSHOT=0 qemu/matrix-smoke.sh` |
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

1. `boot-smoke.sh` real con la imagen de F0.2b (hecho).
2. `qemu/matrix-smoke.sh` con TCG/KVM y screenshot (hecho).
3. Script L1 (bash/coreutils).
4. Script L2 (pacman) con mirror local.
5. LTP subset y syzkaller en nightly.
6. Harness de input/screenshot.
7. Job de hardware.
