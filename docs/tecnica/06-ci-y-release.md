# 06 — CI y puertas de release

[← Índice](../tecnica.md) · [Anterior: ABI, gráficos y estrés](05-abi-graficos-estres.md) · [Siguiente: próximos pasos →](07-proximos-pasos.md)

## 1. CI

La matriz F0/L0 y los comandos exactos están en
[`ci/README.md`](../../ci/README.md); el boceto de workflow (fmt/clippy/test,
build UEFI offline, boot TCG y screenshot) está en
[`ci/github-actions.yml`](../../ci/github-actions.yml). Para activarlo, cópialo
a `.github/workflows/ci.yml`.

| Job | Cuándo | Qué |
|---|---|---|
| fmt/clippy | PR | estilo y lints |
| host | PR | `cargo test --workspace` |
| uefi-offline | PR | `cargo xtask uefi --release --offline`; PE en `target/x86_64-unknown-uefi/release/` |
| boot-tcg | PR | `SCREENSHOT=0 qemu/matrix-smoke.sh` (incluye virtio, ext4, partition, overlay si hay busybox, interactivo, ash si hay fixture, signal, poll, preempt, fpu, high, filemap, fsmeta, fsat, xattrflock, mknod, net, tcp, 9p, persist si hay busybox, xpm y xpm-net si hay `cache/xpm/xpm-local` (xpm-net además requiere busybox), job, dyn, bash, pty, ptyjob y pthread; este último se omite si no hay fixture C) |
| boot-kvm | PR/local | `qemu/matrix-smoke.sh` si el runner tiene `/dev/kvm` |
| screenshot | PR/nightly | `cargo xtask screenshot` |
| LTP/syzkaller | nightly (futuro) | F2/F3+ |
| matrix | nightly | TCG/KVM/SMP/RAM |
| hardware | nightly | laboratorio |

Criterio de merge: fmt + clippy + host + uefi-offline + boot + screenshot +
ABI del nivel actual.

## 2. Puertas de release

1. Matriz QEMU verde.
2. LTP/syzkaller sin regresiones.
3. Power-cut sin corrupción.
4. Rollback a Linux probado.
5. Paquete `kernel` instalado en QEMU y X.
6. SBOM/checksums/firmas publicados.
