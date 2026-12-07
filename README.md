# kernel-tests

Pruebas de integración de kernel: boot en QEMU/OVMF, conformidad ABI, pacman,
gráficos e2e y laboratorio de hardware.

## Niveles

| Nivel | Qué | Herramienta |
|---|---|---|
| L0 | busybox estático | boot smoke |
| L1 | glibc + bash + coreutils | script en guest |
| L2 | pacman + red | `pacman -Sy tree` |
| L3 | systemd | `multi-user.target` |
| L4 | escritorio software | screenshot + input |

## Estado

**F0.2b**: `qemu/boot-smoke.sh` arranca `esp/` con OVMF y verifica `kernel: boot
ok`, framebuffer, memoria, FADT y MADT por serie. Verde en QEMU/OVMF.

`qemu/matrix-smoke.sh` ejecuta el smoke con TCG y, si existe y es accesible
`/dev/kvm`, también con KVM; después corre `cargo xtask screenshot`
(`SCREENSHOT=0` lo omite). La matriz F0.2b y el boceto de GitHub Actions están
en `ci/`.

## Uso

```bash
# Desde el workspace
cargo xtask image
cargo xtask screenshot

# Matriz: TCG + KVM (si /dev/kvm) + screenshot
bash repos/kernel-tests/qemu/matrix-smoke.sh

# Solo el smoke, sin screenshot
SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Desde kernel-tests, con una ESP concreta
./qemu/boot-smoke.sh ../../esp
bash qemu/matrix-smoke.sh ../../esp
```

`boot-smoke.sh` acepta una ESP o una imagen de disco y usa `ACCEL=tcg` por
defecto; `matrix-smoke.sh` le pasa `ACCEL=kvm` cuando `/dev/kvm` está
disponible. Los logs de la matriz quedan en `target/kernel-tests/`.

Variables: `OVMF_CODE`, `OVMF_VARS`, `OVMF_VARS_TMP`, `TIMEOUT`, `QEMU`,
`SERIAL_LOG`, `ACCEL` (solo `boot-smoke.sh`); `SCREENSHOT` y `KVM` (solo
`matrix-smoke.sh`). Por defecto se usan
`/usr/share/edk2/x64/OVMF_*.4m.fd`.

La matriz F0.2b, los requisitos de OVMF/QEMU, las líneas serie esperadas y el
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

This repository is part of the Kavrion kernel workspace. Cross-repo crates use
sibling path dependencies (`../kernel-*`); check out the full workspace to build.
