# kernel-tests

Pruebas de integración del kernel sobre QEMU/OVMF: arranque UEFI y KBI,
consola y shell, ABI, red virtual, almacenamiento, paquetes `xpm`, gráficos
e2e y laboratorio de hardware. No es un crate del workspace: se ejecuta con
scripts de `qemu/` y `python3`.

**Estado:** F0 completo; aceptación F1; F2.1 cerrado; Bloques 3, 4, 6 y 7
integrados; F3.1-a/b/c, F3.2, F3.2-a/b, F3.3-a/b/c y F3.4 cerrados; ext4 RW
acotado, **NVMe real sobre QEMU (F5)**, el fallback **e1000e sin virtio-net** y
el **inventario ACPI/DMAR y VT-d** (`AcpiTables` + `Dmar`, VT-d con
remapping/IR y dominios por BDF; `iommu-smoke`/`iommu-ir-smoke` con y sin
`-device intel-iommu`) integrados. La matriz funcional
está verde; la pasada focalizada incluye
`SMP=1 KMA=1 NVME=1 XHCI=1 E1000E=1 IOMMU=1 TIMEOUT=90` y el screenshot pasa.
La validación local de la oleada de instalación offline (2026-12-17) llegó a
`Multi-User System` en ~41 s, sin unidades fallidas, con NetworkManager
gestionando `lo` y `eth0` y solo `kernel: enosys 467` benigno; el detalle y los
pendientes están en [`docs/README.md`](docs/README.md) §2 y §8. No hay CI
remoto: todo se ejecuta en local.

## Documentación

| Página | Qué contiene |
|---|---|
| [`docs/README.md`](docs/README.md) | Índice, estado y por dónde empezar; portal de documentación. |
| [`docs/proposito-y-estado.md`](docs/proposito-y-estado.md) | Propósito, encaje en el workspace, niveles L0-L4 y estado detallado. |
| [`docs/smokes-arranque-y-shell.md`](docs/smokes-arranque-y-shell.md) | Arranque UEFI/KBI/KMA, inventario ACPI/DMAR, shell, busybox, ash, señales, poll, preempt, FPU, memoria de usuario, loader dinámico, bash, PTY, job control y pthread. |
| [`docs/smokes-graficos.md`](docs/smokes-graficos.md) | fbcon, DRM de memoria, virtio-gpu, virtio-input, fallback xHCI y compositor. |
| [`docs/smokes-almacenamiento-y-red.md`](docs/smokes-almacenamiento-y-red.md) | virtio-blk/rng, ext4, NVMe, particiones, overlay, metadatos, red virtual, 9p, `xpm` y persistencia. |
| [`docs/fixtures-y-userland.md`](docs/fixtures-y-userland.md) | Fixture pthread, closure dinámica de `build.sh`, builtin `run` y syscalls del smoke interactivo. |
| [`docs/matriz-y-variables.md`](docs/matriz-y-variables.md) | Orden y criterios de `matrix-smoke.sh`, variables comunes y por smoke, timeouts y logs. |
| [`docs/ejecucion.md`](docs/ejecucion.md) | Comandos de uso: matriz, smokes individuales y arranque con una ESP concreta. |
| [`docs/operacion-y-reglas.md`](docs/operacion-y-reglas.md) | Reglas de los tests, recuento de tests de host y validación local. |
| [`docs/licencia.md`](docs/licencia.md) | Licencia dual y atribución. |

Documentación canónica:

| Documento | Qué contiene |
|---|---|
| [`docs/tecnica.md`](docs/tecnica.md) | Índice de la documentación técnica (pirámide, QEMU, smokes, matriz, ABI, CI y release); el detalle por dominio está en [`docs/tecnica/`](docs/tecnica/). |
| [`docs/estructura.md`](docs/estructura.md) | Árbol, responsabilidad de cada archivo, dónde añadir smokes/fixtures y qué no debe entrar. |
| [`qemu/README.md`](qemu/README.md) | Requisitos de QEMU/OVMF y detalle de cada smoke. |
| [`userland/README.md`](userland/README.md) | Fixtures, layout ELF, ABI de syscalls y `build.sh`. |
| [`ci/README.md`](ci/README.md) | Matriz F0/L0, requisitos, líneas serie y validación local (sin CI remoto). |

**Licencia:** doble, GPL-3.0-or-later o comercial Kavrion - X - Xscriptor; véase [`docs/licencia.md`](docs/licencia.md) y [`COMMERCIAL.md`](COMMERCIAL.md).
