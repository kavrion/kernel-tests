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
| matrix | Local antes de release | TCG/KVM/SMP/RAM |
| hardware | Laboratorio | Hardware físico |

Criterio de merge local: fmt + clippy host+UEFI + host + packaging +
uefi-offline + smokes/matriz aplicables + screenshot + ABI del nivel actual.

## 2. Puertas de release

1. Matriz QEMU verde en local (TCG/KVM).
2. LTP/syzkaller sin regresiones.
3. Power-cut sin corrupción.
4. Rollback a Linux probado.
5. Paquete `kernel` instalado en QEMU y X.
6. SBOM/checksums/firmas publicados.

Pendientes obligatorios del propietario antes de release:

1. Identidad del kernel Kavrion sin romper la compatibilidad Linux.
2. Disminuir el tiempo de arranque del kernel.
3. Garantizar la instalación completa de todo lo que contempla `xinstall`.
