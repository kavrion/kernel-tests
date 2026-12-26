# 02 — gráficos y entrada

[← Índice del catálogo](../03-smokes.md) · [Anterior: arranque y shell](01-arranque-y-shell.md) · [Siguiente: almacenamiento y red →](03-almacenamiento-y-red.md)

Guía de uso: [`docs/smokes-graficos.md`](../../smokes-graficos.md) · Requisitos y comandos: [`qemu/README.md`](../../../qemu/README.md).

## 3bis. DRM y dumb buffers (`drm-smoke.py`)

**Qué valida.** El camino completo de F4.1 sobre el backend DRM de memoria:
el arranque registra `kernel: drm ok` y `/dev/dri/card0` aparece en devtmpfs
sólo después de esa llamada. El smoke espera el prompt, ejecuta
`ls /dev/dri` (debe listar `card0`) y el builtin `drm`, que abre el nodo,
consulta VERSION/GET_CAP/GETRESOURCES/GETCONNECTOR, crea un dumb buffer
256x128 `XRGB8888` (`pitch=1024`, `size=131072`), resuelve `MAP_DUMB`, mapea
las páginas con `MAP_SHARED | PROT_READ | PROT_WRITE`, escribe un patrón y lo
relee, añade `ADDFB2`, habilita el CRTC con `SETCRTC` 256x128, hace un
`PAGE_FLIP` síncrono, deshabilita el CRTC, hace `RMFB`, `munmap` y
`DESTROY_DUMB`. Marcadores obligatorios, en orden:

- `drm: version ok`
- `drm: dumb ok`
- `drm: map ok`
- `drm: flip ok`
- `drm: ok`

Un fallo del fixture imprime `drm: fail step=<n>` y sale con 1; el smoke
muestra las últimas líneas de serie. El orden de teardown importa:
`DESTROY_DUMB` devuelve `EBUSY` si el framebuffer sigue en scanout o si queda
algún mapping, así que el fixture deshabilita el CRTC y hace `RMFB`/`munmap`
antes.

**Requisitos.** ESP con `EFI/BOOT/BOOTX64.EFI` e `initramfs.cpio`,
`qemu-system-x86_64`, OVMF y `python3`. No necesita busybox ni red. Con
`DRM=0` el script imprime `drm-smoke: skipped (DRM=0)` y sale con 0; la matriz
lo omite con la misma variable. Acepta `ACCEL`, `TIMEOUT`, `SERIAL_LOG`,
`OVMF_CODE`, `OVMF_VARS` y `QEMU`.

**Limitaciones.** Sin `virtio-gpu-pci` este smoke cubre el backend de memoria;
con el dispositivo, `gpu-smoke.py` cubre el backend virtio-gpu. Ambos ejercen
solo el subconjunto uAPI dumb-scanout: no hay PRIME/dma-buf, leases, atomic
modesetting, eventos de page flip ni cursor. `SETCRTC` acepta cualquier modo
cuya geometría coincida con el framebuffer (backend headless), a diferencia
del mock fijo 1024x768 de `kernel-gfx`. El smoke no comprueba píxeles en el
framebuffer de QEMU: valida que el patrón viaja por el mmap y que el escaneo
se configura.

## 3ter. Virtio-gpu moderno (`gpu-smoke.py`)

**Qué valida.** El camino F4.1b completo: QEMU arranca con
`-device virtio-gpu-pci,disable-legacy=on` (PCI `1af4:1050`) y el kernel
sondea el transporte moderno, mapea sus BAR (incluido el BAR de 64 bits) en la
ventana MMIO reservada, negocia `VIRTIO_F_VERSION_1`, publica una cola de
control split con DMA contiguo y crea un recurso 2D por cada dumb buffer. El
smoke espera, en orden:

- `kernel: virtio-gpu ok width=<w> height=<h>`;
- `kernel: drm backend=virtio-gpu`;
- `kernel: drm ok`;
- el prompt y `card0` en `/dev/dri`;
- los marcadores del fixture `drm` (`version ok`, `dumb ok`, `map ok`,
  `flip ok`, `ok`).

El backend virtio-gpu conserva la semántica del backend de memoria para
handles, framebuffers, `MAP_DUMB` y contabilidad de mappings; añade
`RESOURCE_CREATE_2D`/`ATTACH_BACKING` en `CREATE_DUMB`, `SET_SCANOUT` en
`SETCRTC`, `RESOURCE_FLUSH` en `PAGE_FLIP` y `RESOURCE_UNREF` en `RMFB`/
`DESTROY_DUMB`. Los frames del dumb buffer son los mismos que ve el usuario por
`mmap`.

**Requisitos.** ESP, OVMF, `qemu-system-x86_64` con `virtio-gpu-pci` y
`python3`. Acepta `ACCEL`, `TIMEOUT` (90 s por defecto), `SERIAL_LOG`,
`OVMF_CODE`, `OVMF_VARS` y `QEMU`. Con `GPU=0` imprime
`gpu-smoke: skipped (GPU=0)`; si `QEMU -device help` no anuncia
`virtio-gpu-pci`, imprime `gpu-smoke: skipped (QEMU has no virtio-gpu-pci)` y
sale con 0. La matriz lo omite con la misma variable y también si `python3`
falta o la imagen no es una ESP.

**Limitaciones.** Un solo scanout, polling síncrono sin IRQ/MSI-X ni IOMMU,
anillos split únicamente, sin 3D/virgl/EDID/blobs ni cursor. El pitch DMA se
crea con el ancho alineado del recurso (`pitch / 4`), de modo que anchos no
múltiplos de 16 pueden mostrar hasta 15 píxeles de relleno a la derecha. El DMA
de la cola y los frames de los dumb buffers no se liberan al terminar el
proceso: `DmaBuffer` no tiene aún ruta de liberación y `DUMB` los devuelve al
frame allocator sólo al hacer `DESTROY_DUMB`.

## 3quater. Compositor de usuario (`compositor-smoke.py`)

**Qué valida.** El camino F4.3 completo de presentación. QEMU arranca con
`-device virtio-gpu-pci,disable-legacy=on`; el smoke espera
`kernel: virtio-gpu ok width=... height=...`, `kernel: drm backend=virtio-gpu`,
`kernel: drm ok` y el prompt. Después ejecuta el builtin `compositor`, que
enlaza el rlib real de `kernel-gfx` para `x86_64-unknown-none` y:

1. crea un dumb buffer de 640x400 `XRGB8888` (`pitch = 2560`), lo mapea
   `MAP_SHARED` con `PROT_READ|PROT_WRITE`, hace `ADDFB2` y `SETCRTC`;
2. compone una escena determinista con `Compositor`: ventana `terminal` con
   `kavrion compositor` / `hello from userland`, ventana `editor` con código
   y ventana `monitor` con contadores;
3. copia la superficie al mapping con `copy_screen_to(..., pitch / 4)` y
   comprueba píxel a píxel que la copia coincide; además exige píxeles de
   borde, título y texto de terminal distintos del fondo;
4. hace `PAGE_FLIP` (el backend virtio-gpu ejecuta `RESOURCE_FLUSH`) y
   desmonta en orden `SETCRTC` disable, `RMFB`, `munmap` y `DESTROY_DUMB`.

Marcadores obligatorios, en orden:

- `compositor: drm ok`
- `compositor: render ok`
- `compositor: flip ok`
- `compositor: ok`
- `compositor: status=0`

Un fallo imprime `compositor: fail step=<n>` y sale con 1.

**Requisitos.** ESP con `EFI/BOOT/BOOTX64.EFI` e `initramfs.cpio` que incluya
`bin/compositor` (lo genera `userland/build.sh` si cargo puede compilar el rlib
de `kernel-gfx`), `qemu-system-x86_64` con `virtio-gpu-pci`, OVMF y `python3`.
Acepta `ACCEL`, `TIMEOUT` (90 s por defecto), `SERIAL_LOG`, `OVMF_CODE`,
`OVMF_VARS` y `QEMU`. Con `COMPOSITOR=0` imprime
`compositor-smoke: skipped (COMPOSITOR=0)`; sin `virtio-gpu-pci` o sin
`bin/compositor` en el cpio también sale con 0 y un motivo claro.

**Limitaciones.** No hay daño incremental real ni composición por GPU: el
`Compositor` copia la superficie completa y el kernel hace un `RESOURCE_FLUSH`
síncrono. El camino cubre un solo scanout y el subconjunto dumb/legacy de DRM;
no hay eventos de page flip, cursor, atomic modesetting ni PRIME. El arena de
bump de 16 MiB vive en la ventana alta como sección `NOBITS` (`PT_NULL`) porque
la ventana estática baja del kernel mide 4 MiB; el fixture la materializa con
`mmap(MAP_FIXED)` y no libera bloques (`dealloc` es no-op).

## 3d. Virtio-input evdev (`input-smoke.py`)

**Qué valida.** El camino F4.2b: QEMU arranca con
`-device virtio-keyboard-pci,disable-legacy=on` (PCI `1af4:1052`) y un socket
de monitor HMP; el kernel sondea el transporte moderno, mapea sus BAR en la
ventana MMIO, negocia `VIRTIO_F_VERSION_1`, programa la cola de eventos con
DMA contiguo y lee `ID_NAME`, `EV_BITS(0)`, `EV_BITS(EV_KEY)` e `ID_DEVIDS`
del capability de configuración. Si el dispositivo existe, registra
`/dev/input/event0` (major 13, minor 64, modo `0600`) y publica
`kernel: virtio-input name=<nombre>`; si no, registra `none`/`error` y no crea
el nodo.

El fixture `input` abre el nodo, comprueba `EVIOCGVERSION` (`0x00010001`),
`EVIOCGID`, `EVIOCGNAME(256)`, `EVIOCGBIT(0,4)` (bits `EV_SYN` y `EV_KEY`) y
`EVIOCGBIT(EV_KEY,96)` (bit de `KEY_A`), imprime `input: name=...` y
`input: bits ok`, y se bloquea en `poll(POLLIN)` con timeout acotado. El smoke
espera ambos marcadores, envía `sendkey a` por el monitor y exige:

- `input: key ok` cuando lee un `EV_KEY`/`KEY_A`/valor 1 en un registro de
  24 bytes;
- `input: ok`;
- `input: status=0` al recoger el shell el estado del fixture.

**Requisitos.** ESP con `EFI/BOOT/BOOTX64.EFI` e `initramfs.cpio` (con
`bin/input`), `qemu-system-x86_64` que anuncie `virtio-keyboard-pci` en
`-device help`, OVMF y `python3`. Acepta `ACCEL`, `TIMEOUT` (90 s por defecto),
`SERIAL_LOG`, `OVMF_CODE`, `OVMF_VARS` y `QEMU`. Con `INPUT=0` imprime
`input-smoke: skipped (INPUT=0)`; si QEMU no tiene el dispositivo imprime
`input-smoke: skipped (QEMU lacks virtio-keyboard-pci)` y sale con 0. La matriz
lo omite con la misma variable y también si `python3` falta o la imagen no es
una ESP.

**Limitaciones.** Un solo nodo (`event0`) y un solo teclado: no hay ratón,
ejes absolutos, `EV_ABS`, timer de repetición, cola de estado/LED,
`EVIOCGRAB`, `EVIOCSCLOCKID`, `EVIOCGMTSLOTS` ni enumeración multi-nodo. El
transporte es polling puro (sin MSI-X/IRQ ni IOMMU), la cola es split y el DMA
no se libera (`DmaBuffer` no tiene ruta de liberación). `read` bloqueante usa
una espera acotada por tick (5 s) en la capa de descriptores, no un
`Pending` dedicado; los eventos se despiertan al drenar el dispositivo desde
el hook de timer/syscall o desde el propio `read`/`poll`.

## 3e. Fallback xHCI (`xhci-input-smoke.py`)

**Qué valida.** El fallback F5 del nodo evdev cuando no hay teclado virtio.
QEMU arranca con `-device qemu-xhci -device usb-kbd` (sin
`virtio-keyboard-pci`) y un socket HMP. El kernel registra
`kernel: virtio-input none`, sondea la clase PCI `0c:03:30`, mapea BAR0,
resetea el controlador, programa command/event rings, ERST, DCBAA, scratchpads
y contextos, enumera el teclado boot (Enable Slot, Address Device, descriptores,
Set Configuration, Configure Endpoint) y publica `/dev/input/event0` con
`kernel: xhci ready`. El fixture `input` (el mismo de virtio-input) valida los
ioctls y `poll(POLLIN)`; el smoke exige `input: name=xhci-kbd`, inyecta
`sendkey a` y comprueba `input: key ok`, `input: ok` e `input: status=0`.
También rechaza `kernel: xhci error`, `input: fail` y un panic en cualquier
punto del stream.

**Requisitos.** ESP con `EFI/BOOT/BOOTX64.EFI` e `initramfs.cpio` (con
`bin/input`), `qemu-system-x86_64` que anuncie `qemu-xhci` y `usb-kbd` en
`-device help`, OVMF y `python3`. Acepta `ACCEL`, `TIMEOUT` (90 s por defecto),
`SERIAL_LOG`, `OVMF_CODE`, `OVMF_VARS` y `QEMU`. Con `XHCI=0` imprime
`xhci-input-smoke: skipped (XHCI=0)`; si QEMU no tiene los dispositivos imprime
`xhci-input-smoke: skipped (QEMU lacks qemu-xhci/usb-kbd)` y sale con 0. La
matriz lo activa con `XHCI=1` (desactivado por defecto para no alargar la
matriz) y lo omite además si falta `python3` o la imagen no es una ESP.

**Limitaciones.** Un solo teclado boot en un puerto root, sin hubs, sin
hot-unplug recovery; MSI-X opcional (vector 0x52) con IRQ cuando la función lo
expone además del polling del event ring; sin streams/isochronous/SGL y sin
LEDs/repeat timer. El DMA no se libera.

## 30. Screenshot (`cargo xtask screenshot`)

**Qué valida.** Arranca QEMU, hace `screendump` y verifica una consola monocroma con texto
con tolerancia 8. Es el gate gráfico de F0/L0.

**Requisitos.** `cargo`, QEMU/OVMF y la ESP generada en `esp/`. La matriz lo
controla con `SCREENSHOT` (`1` por defecto; `0` lo omite). Deja
`/tmp/kernel-screenshot.ppm` y `/tmp/kernel-screenshot-serial.log`; el éxito se
anuncia como `screenshot: OK`.

**Limitación.** Solo valida el framebuffer por píxeles; la inyección de input y
la comparación con referencias estables están en
[05-abi-graficos-estres.md](../05-abi-graficos-estres.md).
