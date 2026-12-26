# Smokes de gráficos

Detalle de los smokes de framebuffer, DRM, GPU, entrada y compositor. Los
requisitos y el comportamiento de cada script están en
[`../qemu/README.md`](../qemu/README.md); la cobertura de gráficos y estrés,
en [`tecnica/05-abi-graficos-estres.md`](tecnica/05-abi-graficos-estres.md);
el detalle técnico de cada smoke, en
[`tecnica/03-smokes/02-graficos.md`](tecnica/03-smokes/02-graficos.md).

## fbcon (F4.0)

Detalle técnico: [`tecnica/03-smokes/05-red-seguridad-consola.md`](tecnica/03-smokes/05-red-seguridad-consola.md).

`qemu/fbcon-smoke.py` añade la vista previa F4.0: exige `kernel: fbcon ok`,
espera el prompt, ejecuta `clear` y `echo FBCON_PROBE_12345` y comprueba el
marcador de salida; los píxeles de la banda quedan cubiertos por los tests de
host de `kernel-gfx` y la línea media por `cargo xtask screenshot`.

## Teclado PS/2/VGA en el TUI (xinstall)

`qemu/ps2-tui-smoke.py` arranca la ISO live con VGA y PS/2 por defecto y
recorre el TUI de `xinstall` con `sendkey` del monitor HMP hasta la
confirmación de `Dualboot: X will be installed...`: selección de disco, modo,
idioma, teclado, zona horaria, hostname, usuario/contraseña, perfil, escritorio,
extras, virtualización y NetworkManager, con Enter, Enter numérico, flechas y
texto. Comprueba `kernel: ps2 ready` y `kernel: fbcon ok`, y se detiene antes
de reparticionar. Es la prueba de integración de que CR, secuencias de escape y
teclas de texto llegan a través del teclado PS/2, sin depender de la consola
serie. El `screendump` final debe ser monocromo (sin bandas de color ni restos del patrón de arranque).

## DRM y virtio-gpu (F4.1/F4.1b)

F4.1 añade el fixture `userland/drm.rs` y el smoke `qemu/drm-smoke.py`. El
backend DRM de memoria registra `/dev/dri/card0` de forma incondicional en el
arranque (`kernel: drm ok`); el smoke comprueba que `ls /dev/dri` lista
`card0`, ejecuta el builtin `drm` y exige en orden `drm: version ok`,
`drm: dumb ok`, `drm: map ok`, `drm: flip ok` y `drm: ok`. El fixture crea un
dumb buffer 256x128, lo mapea `MAP_SHARED` con `PROT_READ|PROT_WRITE`, escribe
un patrón, hace `ADDFB2`/`SETCRTC`/`PAGE_FLIP` síncrono y limpia con
`RMFB`/`munmap`/`DESTROY_DUMB`. La matriz lo controla con `DRM` (1 por
defecto). F4.1b añade `qemu/gpu-smoke.py`: arranca con
`virtio-gpu-pci,disable-legacy=on`, exige `kernel: virtio-gpu ok
width=... height=...` y `kernel: drm backend=virtio-gpu`, y vuelve a ejecutar
el mismo fixture `drm` sobre el backend virtio-gpu; sin el dispositivo en QEMU
se omite y la matriz lo controla con `GPU` (1 por defecto). Los tests de host cubren el registro de caracteres, el routing de
descriptores, los ioctls con `EFAULT`/`ENOTTY`, la vida de handles y dumb
buffers y el recuento de mappings de una VMA de dispositivo.

## virtio-input (F4.2b)

F4.2b añade el fixture `userland/input.rs` y `qemu/input-smoke.py`. El kernel
sondea el teclado moderno `1af4:1052`, registra `/dev/input/event0` (major 13,
minor 64, modo `0600`) y publica `kernel: virtio-input name=<nombre>`; sin
dispositivo registra `kernel: virtio-input none` o `error`. El fixture verifica
`EVIOCGVERSION`, `EVIOCGID`, `EVIOCGNAME(256)`, `EVIOCGBIT(EV_SYN,4)` y
`EVIOCGBIT(EV_KEY,96)`, se bloquea en `poll(POLLIN)` y espera un `EV_KEY`/
`KEY_A`/press inyectado con `sendkey a` por el monitor de QEMU. Marcadores
obligatorios: `input: name=...`, `input: bits ok`, `input: key ok`, `input: ok`
e `input: status=0`. La matriz lo controla con `INPUT` (1 por defecto) y lo
omite si QEMU no anuncia `virtio-keyboard-pci`.

F5 añade el fallback xHCI (`userland/input.rs` reutilizado y
`qemu/xhci-input-smoke.py`): QEMU arranca con `qemu-xhci` + `usb-kbd` y sin
`virtio-keyboard-pci`; el kernel publica `/dev/input/event0` desde el
controlador xHCI (`kernel: xhci ready`, nombre `xhci-kbd`) y el smoke exige los
mismos marcadores del fixture más `kernel: virtio-input none`. La matriz lo
activa con `XHCI=1` (0 por defecto) y rechaza `kernel: xhci error`.

## Compositor de usuario (F4.3)

F4.3 añade el fixture `userland/compositor.rs`, `userland/user-compositor.ld`
y `qemu/compositor-smoke.py`. El fixture enlaza el rlib real de `kernel-gfx`
para `x86_64-unknown-none` y presenta una escena determinista de terminal,
editor y monitor: `Compositor` compone la superficie de 640x400,
`copy_screen_to` la copia al dumb buffer con `pitch / 4`, y
`ADDFB2`/`SETCRTC`/`PAGE_FLIP` publican el framebuffer. Después relee píxeles
del mapping y exige bordes, títulos y texto no-fondo; marcadores
`compositor: drm ok`, `compositor: render ok`, `compositor: flip ok`,
`compositor: ok` y `compositor: status=0`. El smoke arranca con
`virtio-gpu-pci,disable-legacy=on`, exige `kernel: drm backend=virtio-gpu` y se
omite con `COMPOSITOR=0`, sin `python3`/ESP, sin `virtio-gpu-pci` o si el cpio
no lleva `bin/compositor`. El arena de 16 MiB es una sección NOBITS en la
ventana alta (`PT_NULL` en el ELF, materializada con `mmap(MAP_FIXED)`) porque
la ventana estática baja del kernel es de 4 MiB.

## Mesa llvmpipe y Wayland genérico (F4.4)

`qemu/mesa-smoke.py` y `qemu/wayland-smoke.py` usan la imagen de laboratorio
`cache/f6/arch-rootfs.img` y los probes instalados por
`cache/f6/install-wayland-lab.sh`; el detalle y el estado actual están en
[`tecnica/03-smokes/06-wayland-mesa.md`](tecnica/03-smokes/06-wayland-mesa.md).
`mesa-smoke.py` exige `mesa-probe: OK`/`mesa-lab: OK` con renderer llvmpipe o
softpipe y pasa con la región alta de 4 GiB, `MAX_VMAS = 1024` (la evidencia
original se tomó con 1 GiB) y el pixel esperado; `wayland-smoke.py` exige los
`WLCHK-*` de logind/seat, `systemd --user`, D-Bus, `weston --backend=headless`,
`wayland-info` y `wl_shm_probe`, y pasa con `WAYLAND_SMOKE_SHIM=0` (todos los
`WLCHK` en `ok`). No están cableados
en `matrix-smoke.sh`; se ejecutan a mano. Los bloqueos anteriores (límites de
VA/VMA, `rt_sigtimedwait`/`kcmp`, opciones tmpfs de `fsconfig` y nodo pathname
de `AF_UNIX`) están resueltos en el kernel actual.
