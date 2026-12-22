# 02 — QEMU, OVMF y sesiones de consola

[← Índice](../tecnica.md) · [Anterior: pirámide y objetivos](01-piramide-y-objetivos.md) · [Siguiente: smokes →](03-smokes.md)

Este archivo reúne lo común a todos los smokes: el arranque QEMU/OVMF, el
driver de consola serie, las variables compartidas, el preflight de la imagen y
las técnicas de depuración. El índice del catálogo de pruebas está en
[03-smokes.md](03-smokes.md) y la orquestación de la matriz en
[04-matriz-y-variables.md](04-matriz-y-variables.md).

## 1. Comando base

Comando base del smoke test:

```bash
qemu-system-x86_64 -machine q35 -m 2G -smp 1 \
  -drive if=pflash,format=raw,readonly=on,file="$OVMF_CODE" \
  -drive if=pflash,format=raw,file="$OVMF_VARS" \
  -drive format=raw,file="$IMAGE" \
  -serial stdio -display none -no-reboot
```

Se espera `kernel: boot ok` en serie antes del timeout.

`boot-smoke.sh` usa `ACCEL=tcg` por defecto y acepta `ACCEL=kvm`. Acepta una ESP
o una imagen de disco. `matrix-smoke.sh` lo ejecuta con TCG y, si `/dev/kvm`
existe y es accesible, también con KVM; el orden y las variables de la matriz
están en [04-matriz-y-variables.md](04-matriz-y-variables.md).

## 2. Arranque, firmware y ESP

- Máquina `q35`, firmware OVMF, sin legacy BIOS; la base de F0/L0 usa 2 GiB y
  2 vCPU, y la matriz ampliada local cambia CPU/RAM.
- Por defecto se usan `/usr/share/edk2/x64/OVMF_CODE.4m.fd` y
  `OVMF_VARS.4m.fd`. En Arch los instala `edk2-ovmf`; en Debian/Ubuntu exporta
  `OVMF_CODE` y `OVMF_VARS` si están en otra ruta.
- La ESP debe contener `EFI/BOOT/BOOTX64.EFI` e `initramfs.cpio`, o solo el
  KBI (`BOOTX64.EFI` con la sección `.kavrion`); `cargo xtask image` la genera
  en `esp/` en la raíz del workspace y `qemu/build-kbi.sh` construye el KBI.
- El boot smoke exige `kernel: boot ok`, `kernel: cpu ok`,
  `kernel: syscall ok`, framebuffer, memoria, paging, ACPI/APIC,
  `kernel: apic ok`, `kernel: ap parked=` (0 con `CPUS=1`),
  `kernel: timer ok`, `kernel: timer post-cr3`, procesos,
  `kernel: entering userland` y el prompt `kernel> ` antes del timeout.
  `kernel: acpi rsdp=` y `kernel: acpi mcfg entries=` son informativos.
- `iommu-smoke.py` reutiliza la misma máquina `q35` y arranca dos veces: con
  `-device intel-iommu` exige `kernel: acpi tables=N dsdt=yes|no ssdt=N` y
  `kernel: iommu dmar units=N` con `N>0`; sin el dispositivo acepta
  `kernel: iommu dmar none` o la ausencia de la línea; con el dispositivo exige
  además `kernel: iommu remap ok`. No añade NIC ni discos extra; el kernel
  programa VT-d y `iommu-ir-smoke.py` cubre IR y dominios por BDF.
- `INITRD_MODE=embedded` exige además `initrd: embedded size=` y
  `kernel: initrd len=`; `INITRD_MODE=file` exige `initrd: file size=` y
  `kernel: initrd len=`. Vacío (por defecto) no valida el origen del
  initramfs. El KBI arranca con una ESP que solo lleva `BOOTX64.EFI`; el modo
  `file` usa la ESP normal con `initramfs.cpio`.
- `boot-smoke.sh` usa `OVMF_VARS_TMP` para una copia temporal de las variables
  y `SERIAL_LOG` (por defecto `/tmp/kernel-boot-smoke.log`).

## 3. Driver de sesión y filtro ANSI

Los smokes de consola comparten el driver `QemuSession`/`AnsiFilter` definido en
`qemu/interactive-smoke.py`. Los demás scripts lo importan con `importlib`; no
hay un segundo driver ni dependencia de `pexpect`. El driver usa solo la
biblioteca estándar de Python 3.

- `QemuSession` arranca QEMU con `-serial stdio` y expone la consola serie.
- `AnsiFilter` limpia las secuencias ANSI antes de buscar marcadores.
- Cada comando se envía a la consola y se espera el prompt correspondiente
  (`kernel> ` en la shell del kernel, `/ # `, `/proc # ` o `# ` en ash)
  antes de enviar el siguiente.
- Los smokes que necesitan un byte de control (por ejemplo `Ctrl-C`, `0x03`,
  `VINTR`) lo escriben directamente en el stdin de QEMU, sin el `\r` que añade
  el driver.
- En fallo, el script imprime las últimas 40 líneas de la consola, termina
  QEMU y borra el tmpfile de variables OVMF. En éxito anuncia su marcador
  `<smoke>: OK`.

## 4. Variables comunes

Los smokes de consola comparten `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT`,
`ACCEL` y `SERIAL_LOG`. Los valores por defecto, las variables de omisión de la
matriz y el caso especial de `BASH` están en
[04-matriz-y-variables.md](04-matriz-y-variables.md).

`boot-smoke.sh` añade `OVMF_VARS_TMP`. Cada smoke puede añadir variables propias
(`BUSYBOX` en `interactive-smoke.py`, por ejemplo); las subpáginas de
[03-smokes.md](03-smokes.md) las detallan.

## 5. Utilidades y preflight

- `virtio-smoke.py` crea su disco de 1 MiB con `mkstemp` y lo borra al
  terminar.
- `ext4-smoke.py` y `partition-smoke.py` limpian siempre imagen, árbol temporal
  y variables OVMF, también en fallo; `overlay-smoke.py` limpia el tmpfile de
  variables OVMF.
- `9p-smoke.py` crea un share temporal en `TMPDIR`, ejecuta la fase de lectura
  y la fase RW, lo inspecciona en el host al cerrar QEMU, lo borra al terminar y
  limpia el tmpfile de variables OVMF; no usa loop, `mkfs` ni root.
- `persist-smoke.py` crea un share temporal en `TMPDIR`, arranca QEMU dos veces
  contra el mismo share, verifica `root/upper/file.txt` en el host y limpia
  share y variables OVMF; requiere busybox.
- `xpm-smoke.py` arranca la ESP y ejecuta el script `/usr/opt/xpm/xpm-local.sh`.
  El bundle `cache/xpm/xpm-local` es un fixture externo que `userland/build.sh`
  copia al initramfs; la matriz omite el paso si falta, pero el smoke individual
  no hace preflight y falla si la imagen no lo lleva.
- `xpm-net-smoke.py` genera un repositorio `xaudit` temporal y lo sirve en
  `0.0.0.0:45680`; arranca QEMU con red user-mode y virtio-net legacy, inyecta
  `userland/xpm-net.sh` en una copia temporal del initramfs, sincroniza, busca
  e instala `xaudit-hello` por HTTP plano (`sig_level`/`database_sig_level=
  "never"`) y no modifica `esp/`. Si el puerto está ocupado, falla antes de
  arrancar QEMU; si falta la cache o el fixture busybox, se omite.
- `ext4-smoke.py` y `partition-smoke.py` usan `mkfs.ext4`; el segundo usa
  `mkfs.ext4 -E offset` para formatear dentro de la partición sin loop ni root.
- `partition-smoke.py` usa `sfdisk` (util-linux) para MBR y `sgdisk` (gdisk)
  para GPT; con busybox valida además `/dev/vda1` y el montaje por fuente.
- `net-smoke.py` y `tcp-smoke.py` levantan un servidor de eco en el host
  (`0.0.0.0:45678` UDP y `0.0.0.0:45679` TCP) antes de arrancar QEMU y lo
  cierran siempre al terminar, también en fallo. Si el puerto está ocupado,
  fallan con un mensaje claro.
- Los smokes de carga dinámica y PTY inspeccionan el `initramfs.cpio` (formato
  `newc`) antes de arrancar y fallan con un mensaje claro si falta la closure
  esperada: `dyn`, `bash`, `pty`, `ptyjob` y `pthread`. El kernel actual monta
  `/usr`, `/lib` y `/lib64` como `CpioFs`; `filemap` valida `filemap: cpio
  ok`/`share ok`, aunque sigue aceptando `filemap: cpio skip` como
  compatibilidad.
- Los smokes no descargan fixtures: `busybox` y `pthread.elf` son opcionales y
  los genera o deja el usuario; `userland/build.sh` empaqueta la closure de
  `cache/rootfs` y, si existe, el bundle `cache/xpm/xpm-local` con el script
  versionado `xpm-local.sh`; `xpm-net.sh` lo inyecta `xpm-net-smoke.py` en una
  copia temporal del initramfs. El detalle está en las subpáginas de
  [03-smokes.md](03-smokes.md).

## 6. Depuración de la consola

- `SERIAL_LOG=<ruta>` guarda la consola serie cruda de un smoke individual. La
  matriz escribe sus propios logs en `target/kernel-tests/`.
- Ante un fallo, revisa las últimas 40 líneas de consola que imprime el script,
  el `stderr` de QEMU y el log de boot.
- Si el fallo solo aparece con KVM, compara con `KVM=0` y `ACCEL=tcg`.
- Si sospechas una carrera, repite con `TIMEOUT` más alto antes de tocar
  código; no dejes el timeout alto de forma permanente.
- Verifica primero `esp/EFI/BOOT/BOOTX64.EFI`, las rutas de OVMF y el log de
  boot. Los smokes de consola no necesitan `$DISPLAY`.
- Los logs de la matriz quedan en `target/kernel-tests/`; las copias temporales
  de OVMF viven en el mismo directorio.
