# 03 — catálogo de fixtures y smokes

[← Índice](../tecnica.md) · [Anterior: QEMU y sesiones](02-qemu-y-sesiones.md) · [Siguiente: matriz y variables →](04-matriz-y-variables.md)

El catálogo técnico está dividido por tema. Cada subpágina conserva el
contrato de los smokes, los marcadores, los requisitos y las limitaciones; este
archivo solo sirve de índice y fija la regla de lectura. Las guías de uso por
dominio siguen en `docs/smokes-*.md`. Las secciones conservan la numeración
original para que las referencias `§N` sigan siendo localizables.

## Subpáginas

| Subpágina | Contenido | Secciones |
|---|---|---|
| [`01-arranque-y-shell.md`](03-smokes/01-arranque-y-shell.md) | Arranque UEFI/KBI/KMA, parking de APs, inventario ACPI/DMAR, shell interactiva, ash, señales, poll, preempt, FPU, memoria de usuario, filemap, cargador dinámico, bash, PTY y pthread. | 2, 2bis, 2quater, 2ter, 2quinquies, 6-13, 19-24. |
| [`02-graficos.md`](03-smokes/02-graficos.md) | DRM, virtio-gpu, compositor, virtio-input y screenshot. | 3bis, 3ter, 3quater, 3d, 30. |
| [`03-almacenamiento-y-red.md`](03-smokes/03-almacenamiento-y-red.md) | virtio-blk/rng, ext4 RO/RW, NVMe, overlay, metadatos, `*at`, xattrs/`flock`, `mknod`, particiones, UDP/TCP, e1000e, 9p, `xpm`, `xpm-net` y persistencia. | 3, 4, 4b, 4c, 5, 14-18, 18bis, 25-29. |
| [`04-ejecucion-y-criterios.md`](03-smokes/04-ejecucion-y-criterios.md) | Tabla resumen de los smokes y empaquetado de fixtures de `userland/build.sh`. | 1, 31. |
| [`05-red-seguridad-consola.md`](03-smokes/05-red-seguridad-consola.md) | Red avanzada (DHCP, servidor TCP), firmas GPG, TLS, `xpm-aur`, consola fbcon, Secure Boot, TPM (ACPI/CRB y driver `/dev/tpm0`) y estado del laboratorio. | 32-37. |
| [`06-wayland-mesa.md`](03-smokes/06-wayland-mesa.md) | Laboratorio F6 (`cache/f6`), `mesa-smoke.py` (EGL/GLES llvmpipe), `wayland-smoke.py` (logind/seat/systemd --user/D-Bus/Wayland headless), resultados actuales y wiring manual en la matriz. | F4.4/wave-1. |

## Regla de lectura

1. Para elegir, ejecutar o depurar un smoke, empieza por la guía de dominio
   ([`smokes-arranque-y-shell.md`](../smokes-arranque-y-shell.md),
   [`smokes-graficos.md`](../smokes-graficos.md) o
   [`smokes-almacenamiento-y-red.md`](../smokes-almacenamiento-y-red.md)) y por
   [`qemu/README.md`](../../qemu/README.md); allí están los comandos y el
   comportamiento esperado.
2. Abre la subpágina técnica del tema para el contrato exacto: qué valida,
   requisitos, variables, marcadores, salidas y limitaciones.
3. Antes de tocar la matriz o interpretar un fallo, consulta
   [`04-matriz-y-variables.md`](04-matriz-y-variables.md).
4. Al añadir o cambiar un smoke, actualiza la subpágina correspondiente, esta
   tabla, [`docs/README.md`](../README.md) §3, [`qemu/README.md`](../../qemu/README.md)
   y [`04-matriz-y-variables.md`](04-matriz-y-variables.md).
