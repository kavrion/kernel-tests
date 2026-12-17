# kernel-tests — documentación técnica

Índice de la documentación técnica. El detalle está dividido por dominio en
[`tecnica/`](tecnica/); este archivo solo enlaza, resume y fija el orden de
lectura. La versión y el estado detallado viven en
[`tecnica/01-piramide-y-objetivos.md`](tecnica/01-piramide-y-objetivos.md).

## Archivos

| Archivo | Contenido | Cuándo usarlo |
|---|---|---|
| [`01-piramide-y-objetivos.md`](tecnica/01-piramide-y-objetivos.md) | Propósito, estado, pirámide de pruebas y criterios generales. | Para entender qué se prueba y con qué criterio. |
| [`02-qemu-y-sesiones.md`](tecnica/02-qemu-y-sesiones.md) | QEMU/OVMF, arranque, driver `QemuSession`/`AnsiFilter`, utilidades y depuración de consola. | Antes de ejecutar o depurar un smoke aislado. |
| [`03-smokes.md`](tecnica/03-smokes.md) | Índice del catálogo de fixtures y smokes; el detalle por tema está en [`tecnica/03-smokes/`](tecnica/03-smokes/), incluido [`06-wayland-mesa.md`](tecnica/03-smokes/06-wayland-mesa.md) (Mesa/Wayland) y Secure Boot/TPM en [`05-red-seguridad-consola.md`](tecnica/03-smokes/05-red-seguridad-consola.md). | Para elegir una prueba o añadir cobertura. |
| [`04-matriz-y-variables.md`](tecnica/04-matriz-y-variables.md) | Orden de `matrix-smoke.sh`, variables, KVM/TCG, timeouts, logs y criterios verdes. | Antes de tocar la matriz o interpretar un fallo. |
| [`05-abi-graficos-estres.md`](tecnica/05-abi-graficos-estres.md) | Cobertura ABI, gráficos e2e y estrés/fuzz. | Al planificar conformidad, escritorio o robustez. |
| [`06-ci-y-release.md`](tecnica/06-ci-y-release.md) | Validación local (sin CI remoto), criterio de merge y puertas de release. | Antes de validar una fase o publicar un release. |
| [`07-proximos-pasos.md`](tecnica/07-proximos-pasos.md) | Lista acumulada de próximos pasos y deuda. | Para retomar el trabajo o priorizar la siguiente fase. |

## Orden de lectura

1. `01`: propósito, pirámide y criterios.
2. `02`: infraestructura QEMU/OVMF y consola.
3. `03`: índice del catálogo; abre la subpágina del tema (arranque/shell,
   gráficos, almacenamiento/red o ejecución/criterios).
4. `04`: matriz, variables y criterios verdes.
5. `05`: ABI, gráficos y estrés.
6. `06`: validación local y release.
7. `07`: próximos pasos.

## Convenciones

- Enlaces relativos al repositorio; no se enlazan rutas locales de la máquina.
- Un dominio por archivo. Si un documento supera ~400-600 líneas, se divide y
  se actualiza este índice.
- Al añadir o cambiar un smoke se actualizan `03-smokes.md`, su subpágina en
  `tecnica/03-smokes/`, `04`, `qemu/README.md`, `docs/README.md` §3,
  `docs/estructura.md`, `docs/matriz-y-variables.md` y `userland/README.md` si
  trae fixture. Los smokes de laboratorio/seguridad/sandbox (`mesa`, `wayland`,
  `secureboot`, `tpm`, `sandbox`) aún no están cableados en `matrix-smoke.sh`.
