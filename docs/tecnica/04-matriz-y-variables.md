# 04 — matriz, variables y criterios verdes

[← Índice](../tecnica.md) · [Anterior: smokes](03-smokes.md) · [Siguiente: ABI, gráficos y estrés →](05-abi-graficos-estres.md)

## 1. Orden de `matrix-smoke.sh`

La matriz se ejecuta con:

```bash
bash repos/kernel-tests/qemu/matrix-smoke.sh
```

Pasos, en orden:

| # | Paso | Script | Variable | Comportamiento |
|---|---|---|---|---|
| 1 | Boot TCG | `boot-smoke.sh` | — | Siempre; `ACCEL=tcg`, `CPUS=1`. |
| 1a | KBI embedded TCG | `kbi-smoke.sh` | `KBI` | `KBI=0` lo omite; construye el KBI y arranca sin initramfs externo (initrd embebido). |
| 1b | KMA-M0..M3 TCG | `kma-smoke.py` | `KMA` | `KMA=0` (por defecto) lo omite; `KMA=1` exige `kernel: kma init=0x4b4d41`, `kernel: kma exit=ok`, `kernel: kma imports=ok`, `kernel: kma tampered=rejected` y `kernel: boot ok`; con `SMP=1` arranca con `-smp 4`. |
| 1c | SMP parking TCG | `smp-park-smoke.py` | `SMP` | `SMP=0` lo omite; `ACCEL=tcg CPUS=4`; exige `kernel: ap parked=3` y userland vivo. |
| 2 | Boot KVM | `boot-smoke.sh` | `KVM` | `KVM=0` lo omite; si `/dev/kvm` no existe se omite; si existe pero no es accesible, la matriz falla en vez de continuar; `CPUS=1`. |
| 2a | SMP parking KVM | `smp-park-smoke.py` | `SMP` | `SMP=0` lo omite; `ACCEL=kvm CPUS=4`; se ejecuta tras el boot KVM si `/dev/kvm` es accesible. |
| 2b | fbcon | `fbcon-smoke.py` | `FBCON` | `FBCON=0` lo omite; se omite si falta `python3` o la imagen no es una ESP. |
| 2c | DRM | `drm-smoke.py` | `DRM` | `DRM=0` lo omite; se omite si falta `python3` o la imagen no es una ESP; exige `kernel: drm ok`, `card0` en `/dev/dri` y los marcadores `drm: version ok`/`dumb ok`/`map ok`/`flip ok`/`ok`. Sin `virtio-gpu-pci` arranca con el backend de memoria. |
| 2d | GPU | `gpu-smoke.py` | `GPU` | `GPU=0` lo omite; se omite si falta `python3`, la imagen no es una ESP o `QEMU -device help` no anuncia `virtio-gpu-pci`; añade `virtio-gpu-pci,disable-legacy=on` y exige `kernel: virtio-gpu ok width=... height=...`, `kernel: drm backend=virtio-gpu`, `kernel: drm ok`, `card0` y los marcadores del fixture `drm`. |
| 2e | input | `input-smoke.py` | `INPUT` | `INPUT=0` lo omite; se omite si falta `python3`, la imagen no es una ESP o `QEMU -device help` no anuncia `virtio-keyboard-pci`; añade `virtio-keyboard-pci,disable-legacy=on` y un socket de monitor, exige `kernel: virtio-input name=...`, ejecuta el builtin `input`, inyecta `sendkey a` y exige `input: name=`, `input: bits ok`, `input: key ok`, `input: ok` e `input: status=0`. |
| 2e2 | xhci input | `xhci-input-smoke.py` | `XHCI` | `XHCI=0` (por defecto) lo omite; con `XHCI=1` arranca con `qemu-xhci` + `usb-kbd` (sin `virtio-keyboard-pci`), exige `kernel: virtio-input none` y `kernel: xhci ready`, ejecuta el builtin `input`, inyecta `sendkey a` y exige `input: name=xhci-kbd`, `input: bits ok`, `input: key ok`, `input: ok` e `input: status=0`, rechazando `kernel: xhci error`/`input: fail`. Se omite si falta `python3`, la imagen no es una ESP o QEMU no anuncia `qemu-xhci`/`usb-kbd`. |
| 2f | compositor | `compositor-smoke.py` | `COMPOSITOR` | `COMPOSITOR=0` lo omite; se omite si falta `python3`, la imagen no es una ESP, `QEMU -device help` no anuncia `virtio-gpu-pci` o el cpio no lleva `bin/compositor`. Arranca con `virtio-gpu-pci,disable-legacy=on`, exige `kernel: virtio-gpu ok width=... height=...`, `kernel: drm backend=virtio-gpu`, `kernel: drm ok` y ejecuta el builtin `compositor`; marcadores `compositor: drm ok`, `render ok`, `flip ok`, `ok` y `status=0`. El fixture compone terminal/editor/monitor, copia con `pitch / 4` y presenta con `ADDFB2`/`SETCRTC`/`PAGE_FLIP`. |
| 3 | virtio | `virtio-smoke.py` | `VIRTIO` | `VIRTIO=0` lo omite; si falta `python3`, se omite con aviso. |
| 4 | ext4 | `ext4-smoke.py` | `EXT4` | `EXT4=0` lo omite; se omite si falta `mkfs.ext4` o `python3`. |
| 4b | ext4 rw | `ext4-rw-smoke.py` | `EXT4RW` | `EXT4RW=0` lo omite; se omite si falta `mkfs.ext4` o `python3`; el fixture `ext4rw` se compila/empaqueta siempre y los checks de host con `debugfs`/`e2fsck` se omiten si faltan. |
| 4c | NVMe | `nvme-smoke.py` | `NVME` | `NVME=1` lo activa (por defecto 0 para no alargar la matriz); se omite si falta `mkfs.ext4`, `python3` o el dispositivo `nvme` de QEMU; los checks de host con `debugfs`/`e2fsck` se omiten si faltan. |
| 4d | iommu | `iommu-smoke.py` | `IOMMU` | `IOMMU=1` lo activa (por defecto 0); arranca q35 con `-device intel-iommu` y exige `kernel: acpi tables=N dsdt=yes|no ssdt=N`, `kernel: iommu dmar units=N` con `N>0`, `kernel: iommu remap ok`, `kernel: boot ok` y prompt, sin `acpi error`/`iommu error`; repite sin IOMMU y acepta `kernel: iommu dmar none` o ausencia, rechazando unidades DMAR/remap. Se omite si falta `python3` o `intel-iommu` en QEMU; `iommu-ir-smoke.py` añade IR y dominios por BDF. |
| 5 | partition | `partition-smoke.py` | `PARTITION` | `PARTITION=0` lo omite; se omite si falta `sfdisk`, `sgdisk`, `mkfs.ext4` o `python3`; requiere que el kernel lea la tabla y monte la primera partición. Con busybox exige además `/dev/vda1` como block special file y el montaje por fuente; sin busybox esos checks se omiten. |
| 6 | overlay | `overlay-smoke.py` | `OVERLAY` | `OVERLAY=0` lo omite; se omite si falta `python3` o el fixture busybox. |
| 7 | interactive | `interactive-smoke.py` | `INTERACTIVE` | `INTERACTIVE=0` lo omite; si falta `python3` se omite con aviso, salvo `INTERACTIVE=1` explícito, que falla. |
| 8 | ash | `ash-smoke.py` | `ASH` | `ASH=0` lo omite; si falta el fixture busybox se omite con mensaje. |
| 9 | signal | `signal-smoke.py` | `SIGNAL` | `SIGNAL=0` lo omite; necesita busybox; si falta `python3`, se omite con aviso. |
| 10 | poll | `poll-smoke.py` | `POLL` | `POLL=0` lo omite; si falta `python3`, se omite con aviso. |
| 11 | preempt | `preempt-smoke.py` | `PREEMPT` | `PREEMPT=0` lo omite; si falta `python3`, se omite con aviso. |
| 12 | fpu | `fpu-smoke.py` | `FPU` | `FPU=0` lo omite; si falta `python3`, se omite con aviso. |
| 13 | high | `high-smoke.py` | `HIGH` | `HIGH=0` lo omite; si falta `python3`, se omite con aviso; falla si falta el script porque la imagen ya incluye `/bin/highmem`. |
| 14 | filemap | `filemap-smoke.py` | `FILEMAP` | `FILEMAP=0` lo omite; si falta `python3`, se omite con aviso; falla si falta el script; exige `filemap: shared rw ok`, `filemap: ok` y `filemap: status=0`; `filemap: cpio skip` se registra y no falla. |
| 15 | fsmeta | `fsmeta-smoke.py` | `FSMETA` | `FSMETA=0` lo omite; si falta `python3`, se omite con aviso; falla si falta el script o los applets de metadatos (no hace preflight de busybox); después del filemap. |
| 16 | fsat | `fsat-smoke.py` | `FSAT` | `FSAT=0` lo omite; si falta `python3`, se omite con aviso; falla si falta el script; después del fsmeta. |
| 17 | xattrflock | `xattrflock-smoke.py` | `XATTRFLOCK` | `XATTRFLOCK=0` lo omite; si falta `python3`, se omite con aviso; falla si falta el script; después del fsat. |
| 18 | mknod | `mknod-smoke.py` | `MKNOD` | `MKNOD=0` lo omite; si falta `python3`, se omite con aviso; falla si falta el script o si el guest reporta `mknod: fail`; después del xattrflock. |
| 19 | net | `net-smoke.py` | `NET` | `NET=0` lo omite; si falta `python3`, se omite con aviso; falla si falta el script, el puerto UDP 45678 está ocupado o el guest no recibe `pong`; después del mknod. |
| 20 | tcp | `tcp-smoke.py` | `TCP` | `TCP=0` lo omite; si falta `python3`, se omite con aviso; falla si falta el script, el puerto TCP 45679 está ocupado o el guest no completa `connect`/eco; después del net. |
| 20b | e1000e | `e1000e-smoke.py` | `E1000E` | `E1000E=0` (por defecto) lo omite; con `E1000E=1` arranca con `-netdev user,id=n0 -device e1000e,netdev=n0` y sin virtio-net, exige MAC/link/DHCP, `/etc/resolv.conf` y el UDP echo; falla si el puerto UDP 45678 está ocupado o si aparece `e1000e none/error`; después del tcp. |
| 21 | 9p | `9p-smoke.py` | `NINEP` | `NINEP=0` lo omite; si falta `python3`, se omite con aviso; falla si falta el script, el guest no ve `/host`, falla la fase RW, la verificación del host detecta diferencias o falta busybox (`bb`/`bb sh`); después del tcp. |
| 22 | persist | `persist-smoke.py` | `PERSIST` | `PERSIST=0` lo omite; si falta `python3` o el fixture busybox, se omite con aviso; falla si no aparece `kernel: persist overlay ok`, si falla la escritura/lectura o si el host no ve `root/upper/file.txt`; después del 9p. |
| 23 | xpm | `xpm-smoke.py` | `XPM` | `XPM=0` lo omite; si falta `python3` o `cache/xpm/xpm-local`, se omite con aviso; falla si el guest no imprime `xpm 0.1.1`, `XPM-VERSION=0`, `XPM-INSTALL=0`, el symlink, el payload y `XPM-SMOKE-DONE`; después del persist. |
| 24 | xpm-net | `xpm-net-smoke.py` | `XPMNET` | `XPMNET=0` lo omite; si falta `python3`, `cache/xpm/xpm-local` o el fixture busybox, se omite con aviso; falla si falta el script, el puerto 45680 está ocupado o no aparecen `XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, `xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`; después del xpm. |
| 25 | job | `job-smoke.py` | `JOB` | `JOB=0` lo omite; si falta `python3`, se omite con aviso; después del xpm-net. |
| 26 | dyn | `dyn-smoke.py` | `DYN` | `DYN=0` lo omite; si falta `python3`, se omite con aviso; falla si falta el script o el loader de `PT_INTERP`. |
| 27 | bash | `bash-smoke.py` | `BASH` | `BASH=0` lo omite (variable especial); si falta `python3`, se omite con aviso; falla si falta el script o la closure de bash/coreutils. |
| 28 | pty | `pty-smoke.py` | `PTY` | `PTY=0` lo omite; si falta `python3`, se omite con aviso; falla si faltan el script, `bin/pty`, la closure de bash o los ioctls del Bloque 6. |
| 29 | ptyjob | `ptyjob-smoke.py` | `PTYJOB` | `PTYJOB=0` lo omite; si falta `python3`, se omite con aviso; falla si faltan el script, `bin/ptyjob`, la closure de bash o el job control. |
| 30 | pthread | `pthread-smoke.py` | `PTHREAD` | `PTHREAD=0` lo omite; si falta `python3`, se omite con aviso; si el fixture no se compiló, se omite con aviso; falla si está en la imagen pero el kernel no tiene hilos reales. |
| 31 | screenshot | `cargo xtask screenshot` | `SCREENSHOT` | `SCREENSHOT=0` lo omite; requiere `cargo`, QEMU/OVMF y `esp/`. |
| — | laboratorio F6/seguridad/sandbox | `mesa-smoke.py`, `wayland-smoke.py`, `secureboot-smoke.py`, `tpm-smoke.py`, `sandbox-smoke.py` | — (manual) | No cableados en la matriz; se ejecutan a mano. Mesa/Wayland pasan sin shim (`WAYLAND_SMOKE_SHIM=0`); ver [`03-smokes/06-wayland-mesa.md`](03-smokes/06-wayland-mesa.md) y [`03-smokes/05-red-seguridad-consola.md`](03-smokes/05-red-seguridad-consola.md). |

**No cableados en la matriz**: `matrix-smoke.sh` no tiene variables `MESA`,
`WAYLAND`, `SECUREBOOT`, `TPM` ni `SANDBOX`; `mesa-smoke.py`,
`wayland-smoke.py`, `secureboot-smoke.py`, `tpm-smoke.py` y `sandbox-smoke.py`
se ejecutan a mano y sus requisitos están en `qemu/README.md` y en las
subpáginas citadas.

Los smokes fbcon, drm, gpu y compositor también usan la ESP y `ACCEL=tcg` en la matriz;
`compositor` necesita además el rlib de `kernel-gfx` en `build.sh` y el
`bin/compositor` empaquetado; si el cpio no lo lleva, el smoke imprime
`skipped (fixture bin/compositor missing)` y sale con 0.
`drm` depende de que el kernel registre `/dev/dri/card0` y de que el fixture
`bin/drm` esté en el initramfs; `gpu` añade `virtio-gpu-pci,disable-legacy=on`
y comprueba que el backend seleccionado es virtio-gpu. Los smokes virtio, ext4, ext4 rw, partition, overlay, interactivo, ash, signal, poll,
preempt, fpu, high, filemap, fsmeta, fsat, xattrflock, mknod, net, tcp, 9p,
persist, xpm, xpm-net, job, dyn, bash, pty, ptyjob, pthread, nvme e iommu usan
`ACCEL=tcg` y
heredan `TIMEOUT`; partition usa un `TIMEOUT` por arranque MBR/GPT, persist lo
aplica por arranque, 9p usa 90 s por defecto en el script y xpm/xpm-net usan
240 s. `fsmeta` va después de `filemap`; no se omite si falta el fixture
busybox. `fsat`, `xattrflock`, `mknod`, `net`, `tcp`, `9p`, `persist`, `xpm` y
`xpm-net` van entre `fsmeta` y `job`; `fsat`, `xattrflock`, `mknod`, `net` y
`tcp` usan fixtures propios que se empaquetan siempre; `net`/`tcp` añaden
virtio-net legacy, la red user-mode de QEMU y los puertos 45678/45679 del host;
`e1000e` añade el mismo puerto UDP 45678 con `-device e1000e` y sin
virtio-net. `iommu` arranca dos veces sin NIC ni discos extra, con y sin
`-device intel-iommu`, y solo valida el inventario ACPI y el parseo DMAR.
`xpm-net` usa la misma red y virtio-net legacy con el puerto 45680, sirve un
repositorio `xaudit` generado y exige `cache/xpm/xpm-local` y busybox (`bb sh`);
no descarga ni instala paquetes. `9p` usa virtio-9p legacy, ejecuta lectura y
fase RW y no hace preflight de busybox: `bb` y `bb sh` son obligatorios y, sin
`/bin/busybox`, falla. La fase RW se verifica en el share del host tras cerrar
QEMU. `persist` reutiliza 9p con dos arranques y exige busybox; `xpm` y
`xpm-net` usan el fixture externo `cache/xpm/xpm-local` y la matriz los omite si
falta.

## 2. KVM y TCG

- `boot-smoke.sh` usa `ACCEL=tcg` por defecto y acepta `ACCEL=kvm`.
- `matrix-smoke.sh` ejecuta el boot con TCG siempre; después repite con KVM si
  `/dev/kvm` existe y es legible/escribible.
- Si `/dev/kvm` no existe, el paso KVM se omite con un mensaje y no es un
  fallo. Si el dispositivo existe pero no es accesible, la matriz falla con un
  error claro: corrige permisos o usa `KVM=0`.
- `KVM=0` evita el boot KVM aunque exista el dispositivo; no afecta al paso
  TCG, que no se omite.
- Un fallo que solo aparece con KVM debe compararse con `KVM=0` y
  `ACCEL=tcg` antes de tocar código.

## 3. Variables

Comunes a los smokes: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (segundos,
60 por defecto), `ACCEL` (`tcg` por defecto) y `SERIAL_LOG` (opcional; guarda
la consola cruda). `boot-smoke.sh` añade `OVMF_VARS_TMP` y usa `SERIAL_LOG` con
un valor por defecto propio.

La matriz añade las variables de omisión `KVM`, `KMA`, `FBCON`, `DRM`, `GPU`, `COMPOSITOR`, `INPUT`, `XHCI`, `VIRTIO`, `EXT4`, `EXT4RW`, `NVME`, `IOMMU`, `PARTITION`,
`OVERLAY`, `INTERACTIVE`, `ASH`, `SIGNAL`, `POLL`, `PREEMPT`, `FPU`, `HIGH`,
`SMP`,
`KMA` (0 por defecto; 1 ejecuta el smoke KMA-M0..M3),
`FILEMAP`, `FSMETA`, `FSAT`, `XATTRFLOCK`, `MKNOD`, `NET`, `TCP`, `E1000E`, `NINEP`,
`PERSIST`, `XPM`, `XPMNET`, `JOB`, `DYN`, `BASH`, `PTY`, `PTYJOB`, `PTHREAD` y
`SCREENSHOT` (`1` por defecto; `0` omite el paso; `XHCI`, `NVME`, `IOMMU` y
`E1000E` son 0 por defecto),
más `CARGO` para el screenshot.

`BASH` es una variable especial de bash: el shell la sobrescribe con la ruta
del ejecutable, así que `matrix-smoke.sh` recupera el valor exportado desde
`/proc/$$/environ`. Para omitir el paso hay que pasarla en el entorno del
comando:

```bash
BASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
```

`interactive-smoke.py` añade `BUSYBOX` (`0` por defecto; `1` ejecuta la
secuencia busybox si existe el fixture). Los smokes individuales aceptan las
variables comunes más `SERIAL_LOG`; el detalle de requisitos está en las
subpáginas de [03-smokes.md](03-smokes.md).

## 4. Timeouts

- `TIMEOUT` es el límite por sesión (arranque más comandos) y es duro: si se
  agota, el paso falla aunque el guest siga vivo.
- `partition-smoke.py` usa un `TIMEOUT` por arranque, uno para MBR y otro para
  GPT.
- `fsmeta-smoke.py`, `net-smoke.py`, `tcp-smoke.py`, `e1000e-smoke.py` y
  `9p-smoke.py` usan 90 s por defecto si no se define `TIMEOUT`; la matriz siempre les pasa su
  `TIMEOUT`, 60 s por defecto. `persist-smoke.py` aplica `TIMEOUT` a cada uno
  de sus dos arranques y `xpm-smoke.py`/`xpm-net-smoke.py` usan 240 s por
  defecto si no se define, aunque la matriz les pasa su `TIMEOUT`.
- Los smokes de laboratorio/sandbox (`mesa`, `wayland`, `secureboot`, `tpm`,
  `sandbox`) no están cableados: `matrix-smoke.sh` no lee
  `MESA`/`WAYLAND`/`SECUREBOOT`/`TPM`/`SANDBOX` y tampoco hay CI remoto.
  Ejecútalos a mano con
  `python3 repos/kernel-tests/qemu/<script>.py esp`; `F6_SYSTEMD_SHIM=0` y
  `WAYLAND_SMOKE_SHIM=0` son los valores por defecto.
- El screenshot se controla con `SCREENSHOT` y se ejecuta aparte de los smokes
  de consola.
- Sube `TIMEOUT` solo para diagnosticar un cuelgue; no lo dejes alto de forma
  permanente ni lo uses para ocultar un fallo.
- Tiempos orientativos en una máquina de desarrollo (no son contrato): boot
  TCG 10-25 s, boot KVM 3-10 s, smokes de consola 10-40 s, smokes de
  scheduling/memoria 10-35 s, almacenamiento 15-60 s, screenshot 10-20 s y
  matriz completa en TCG varios minutos.

## 5. Logs

- Los logs de la matriz se guardan en `target/kernel-tests/`.
- El boot deja `target/kernel-tests/boot-smoke-tcg.log` y
  `target/kernel-tests/boot-smoke-kvm.log`, con copias temporales de OVMF
  (`ovmf-vars-*.fd`) en el mismo directorio.
- Los demás smokes anuncian su progreso por stdout y, al fallar, imprimen las
  últimas 40 líneas de la consola serie y el `stderr` de QEMU. La excepción es
  `fsmeta-smoke.py`: solo imprime el check que falta, así que usa
  `SERIAL_LOG` para conservar la consola.
- En los smokes individuales, `SERIAL_LOG=<ruta>` guarda la consola cruda; la
  matriz usa sus propios logs.
- El screenshot deja `/tmp/kernel-screenshot.ppm` y
  `/tmp/kernel-screenshot-serial.log`.

## 6. Criterios verdes

Un smoke aislado está verde cuando imprime su marcador final y sale con 0:

- `boot-smoke: OK`
- `interactive-smoke: OK`, `ash-smoke: OK`, `signal-smoke: OK`,
  `poll-smoke: OK`, `preempt-smoke: OK`, `fpu-smoke: OK`, `high-smoke: OK`,
  `filemap-smoke: OK`, `fsmeta-smoke: OK`, `fsat-smoke: OK`,
  `xattrflock-smoke: OK`, `mknod-smoke: OK`, `net-smoke: OK`,
  `tcp-smoke: OK`, `e1000e-smoke: OK`, `9p-smoke: OK`, `persist-smoke: OK`,
  `xpm-smoke: OK`,
  `xpm-net-smoke: OK`, `job-smoke: OK`, `dyn-smoke: OK`, `bash-smoke: OK`,
  `pty-smoke: OK`, `ptyjob-smoke: OK`, `pthread-smoke: OK`
- `virtio-smoke: OK`, `ext4-smoke: OK`, `ext4-rw-smoke: OK`,
  `partition-smoke: OK`,
  `overlay-smoke: OK`, `compositor-smoke: OK`
- `screenshot: OK`
- `matrix-smoke: OK` para la matriz completa.

Los marcadores concretos de cada prueba están en su script y en las subpáginas
de [03-smokes.md](03-smokes.md). Un fallo sale con código distinto de 0 y no debe
considerarse verde aunque el log contenga líneas parciales. La mayoría de
smokes imprime las últimas 40 líneas de consola; `fsmeta-smoke.py` solo imprime
el check que falta, así que conserva `SERIAL_LOG`.

Los pasos que se omiten por falta de fixture o herramienta imprimen
`skipped (...)` y salen con 0. Un skip no es un fallo, pero tampoco es
cobertura completa: si el paso era obligatorio para la fase, instala el fixture
o la herramienta y repite. `fsmeta` no se omite si falta busybox: falla con
`fsmeta-smoke: FAILED`. `9p` tampoco se omite si falta busybox: `bb` y `bb sh`
son obligatorios y falla; además, la fase RW se contrasta en el share del host.
`persist` se omite si falta el fixture busybox, pero falla si el fixture existe
y la imagen no lleva `/bin/busybox`; `xpm` se omite en la matriz si falta
`cache/xpm/xpm-local`, pero el smoke individual no hace preflight y falla si la
imagen no lleva `/usr/opt/xpm` o `/bin/busybox`. `xpm-net` se omite en la matriz
y en el script si falta `cache/xpm/xpm-local` o el fixture busybox; si el puerto
45680 está ocupado, falla antes de arrancar QEMU. `net` y `tcp` no se omiten si
el puerto 45678/45679 está ocupado: fallan antes de arrancar QEMU. Si falta
`python3`, la matriz omite los pasos con un aviso; la excepción es
`INTERACTIVE=1` explícito, que falla porque el usuario pidió ese paso. El
criterio de merge local añade `fmt`, clippy host+UEFI, los tests de host, los
tests de `kernel-packaging`, el build UEFI offline y el screenshot; el detalle
está en [06-ci-y-release.md](06-ci-y-release.md). No hay CI remoto.

## 7. Matriz completa (local programada)

La matriz siguiente es la completa y se ejecuta en local antes de release; no
hay CI remoto. F0/L0 solo cubre TCG/KVM con 2 vCPU y 2 GiB.

| Dimensión | Valores |
|---|---|
| Aceleración | TCG, KVM |
| CPUs | 1, 4 (8 en local programada) |
| RAM | 512 MiB, 4 GiB, 16 GiB |
| Disco | virtio-blk, NVMe |
| Entrada | virtio-input, xHCI |
| Red | virtio-net legacy, e1000e |
| GPU | virtio-gpu, headless |
| Build | debug, release |
| Boot | kernel+initramfs, KBI (`.kavrion`) |
