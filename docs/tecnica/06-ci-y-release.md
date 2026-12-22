# 06 — validación local y puertas de release

[← Índice](../tecnica.md) · [Anterior: ABI, gráficos y estrés](05-abi-graficos-estres.md) · [Siguiente: próximos pasos →](07-proximos-pasos.md)

## 1. Validación local

No hay CI remoto: toda la validación se ejecuta en local. La matriz F0/L0 y los
comandos exactos están en [`ci/README.md`](../../ci/README.md);
`ci/github-actions.yml` es un boceto histórico no activo y no debe copiarse ni
activarse. Si se conserva algún workflow en el workspace, queda limitado a
`workflow_dispatch` manual y no se usa como gate ni dependencia. El ejecutor
local de la matriz de release es `scripts/ci-release-matrix.sh`.

| Comprobación | Cuándo | Qué |
|---|---|---|
| fmt/clippy | Validación local de cada cambio | `cargo fmt --check` y clippy host+UEFI |
| host | Validación local de cada cambio | `cargo test --workspace --offline` |
| packaging | Validación local de cada cambio | `bash repos/kernel-packaging/tests/run.sh` |
| uefi-offline | Validación local/release | `cargo xtask uefi --release --offline`; PE en `target/x86_64-unknown-uefi/release/` |
| boot-tcg | Validación local/release | `SCREENSHOT=0 qemu/matrix-smoke.sh` con la matriz y los fixtures locales presentes |
| boot-kvm | Validación local/release | `qemu/matrix-smoke.sh` si la máquina tiene `/dev/kvm` |
| screenshot | Validación local/release | `cargo xtask screenshot` |
| LTP/syzkaller | Ejecución local programada (futuro) | F2/F3+ |
| matrix | Local antes de release | TCG/KVM/SMP/RAM; `scripts/ci-release-matrix.sh` |
| ISO/E2E | Local antes de release | ISO online reproducible, autoinstalación `core` y E2E interactivo `full`/Hyprland |
| hardware | Laboratorio | Hardware físico |

Criterio de merge local: fmt + clippy host+UEFI + host + packaging +
uefi-offline + smokes/matriz aplicables + screenshot + ABI del nivel actual.

## 1bis. Validación local de referencia (2026-12-20)

- **Matriz de release:** `scripts/ci-release-matrix.sh` con **16 PASS /
  0 FAIL / 7 SKIP** (los SKIP son pasos opt-in o sin rootfs F6 cacheado).
- **ISO online final:** `out/kavrion-online/kavrion-2026.12.20-x86_64.iso`,
  SHA-256 `82243b58d2250a49b7fc25ee6b1905a849e3af086358465d6a7964bdd640b8a0`,
  reproducible bit a bit en dos builds con workdirs limpios. Sin `.xp` ni repo
  local; instala Arch/AUR online con `xpm`/`xpm-aur`.
- **Identidad visible X + kernel Kavrion:** `/etc/os-release`
  `NAME/PRETTY_NAME="X"`, `ID=x`, `ID_LIKE=arch`; hostname `x`; `/etc/issue`
  `X (Kavrion)`; `/proc/version`
  `Kavrion version 0.1.0-kavrion (Kavrion) #1 Kavrion 0.1.0`; `uname -s`
  `Linux` por ABI.
- **E2E de instalación:** autoinstalación `core` (`X_AUR_TOOLS=0`) hasta
  `KAVRION_INSTALL_DONE` sin `target is busy`, y E2E interactivo
  `full`/Hyprland (14 GiB/4 vCPU, AUR real vía `xpm-aur`) con validación
  completa. El disco instalado arranca por UEFI/OVMF con login `x`/`kavrion`,
  `/proc/version` Kavrion y `os-release` X; `systemd` queda `degraded` en la VM
  solo por `power-profiles-daemon`. No hay smoke QEMU AUR dedicado: la
  integración del helper se prueba en el repo externo `xpm-aur` y los smokes
  herméticos no usan Internet ni DNS externo.
- **Tests:** `kernel-packaging` 252 checks y `mkxiso` 785 tests; `xpm-aur`
  mantiene su suite externa. La validación histórica offline (2026-12-17)
  llegó a `Multi-User System` en ~28 s de pared (`250ms` kernel + `24.897s`
  userspace).

## 2. Puertas de release

1. Matriz QEMU verde en local (TCG/KVM).
2. LTP/syzkaller sin regresiones.
3. Power-cut sin corrupción.
4. Rollback a Linux probado.
5. Paquete `kernel` instalado en QEMU y X.
6. SBOM/checksums/firmas publicados.

Pendientes obligatorios antes de release (cerrados): identidad X + kernel
Kavrion, arranque (~28 s de pared) e instalación completa de `xinstall` con
validación post-instalación. El flujo AUR real está validado en el E2E del
instalador online; no hay CI remoto.
