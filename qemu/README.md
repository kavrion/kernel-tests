# qemu — requisitos y smokes

Smokes de arranque e integración sobre QEMU/OVMF. Todos usan la consola serie
para sincronizarse y comparten el driver `QemuSession`/`AnsiFilter` de
`interactive-smoke.py` (importado con `importlib`, sin `pexpect`).

## Requisitos

- `qemu-system-x86_64` con máquina `q35`.
- OVMF/edk2:
  - Arch: `edk2-ovmf`; por defecto se usan
    `/usr/share/edk2/x64/OVMF_CODE.4m.fd` y `OVMF_VARS.4m.fd`.
  - Debian/Ubuntu: exporta `OVMF_CODE` y `OVMF_VARS` si están en otra ruta.
- Una ESP preparada con `EFI/BOOT/BOOTX64.EFI` e `initramfs.cpio`, o solo con
  el KBI (`BOOTX64.EFI` con la sección `.kavrion`); `cargo xtask image` genera
  la ESP normal en `esp/` y `build-kbi.sh` construye el KBI.
- `qemu-img` y una ISO live para `ps2-tui-smoke.py` (prueba el teclado PS/2/VGA sobre el TUI de `xinstall`; por defecto usa la última ISO bajo `out/`).
- `python3` para los smokes interactivos, kmod KMA, fbcon, drm, gpu, compositor, virtio, ext4, nvme, partition,
  overlay, ash, signal, poll, preempt, fpu, high, filemap, fsmeta, fsat, xattrflock,
  mknod, dhcp, net, tcp, e1000e, tcp-server, 9p, persist, xpm, xpm-net,
  xpm-aur, gpg, tls, job, dyn, bash, pty, ptyjob y pthread. `matrix-smoke.sh` los omite con
  un aviso si falta, salvo que se haya pedido explícitamente el paso
  interactivo.
- Red user-mode de QEMU y los puertos 45678 (UDP), 45679 (TCP), 45680 (HTTP)
  y 45681 (HTTPS) libres en el host para `net-smoke.py`, `tcp-smoke.py`,
  `e1000e-smoke.py`, `tcp-server-smoke.py`, `xpm-net-smoke.py` y
  `tls-smoke.py`. `e1000e-smoke.py` usa el dispositivo `e1000e` estándar de
  QEMU y no necesita virtio-net. No hace falta
  conexión externa: el DHCP integrado de QEMU asigna `10.0.2.15/24` al guest y
  publica la puerta de enlace `10.0.2.2` y el DNS `10.0.2.3`; el kernel aplica
  el lease al arrancar, soporta renovación/rebinding T1/T2 y conserva esa
  configuración estática como fallback si la sonda DHCP no recibe ACK. Los
  smokes de red son herméticos: no salen a Internet ni usan DNS externo.
- QEMU con `virtio-9p-pci` para `9p-smoke.py` y `persist-smoke.py`; usan un
  share temporal read-write y lo verifican en el host. `persist-smoke.py` hace
  dos arranques y necesita busybox (`bb sh`); la matriz lo omite si falta el
  fixture o `python3`.
- `cache/xpm/xpm-local` (fixture externo del workspace) para `xpm-smoke.py` y
  `xpm-net-smoke.py`: aporta `bin/xpm`, las bibliotecas de `lib/` y el paquete
  `share/*.xp`; los scripts `userland/xpm-local.sh` y `userland/xpm-net.sh` sí
  están versionados. `build.sh` copia el bundle y `xpm-local.sh` a
  `/usr/opt/xpm`; `xpm-net.sh` lo inyecta su smoke en una copia temporal del
  initramfs. Ambos smokes ejecutan `bb sh`, así que necesitan busybox. Si el
  directorio no existe, `build.sh` genera el cpio sin él y la matriz omite
  `xpm` y `xpm-net`; el smoke individual de `xpm` no hace preflight y falla si
  la imagen no lleva el bundle o `/bin/busybox`, y el de `xpm-net` se omite si
  falta la cache o el fixture busybox.
- `cache/xpm/xpm-aur/bin/xpm-aur` (fixture externo del workspace) para
  `xpm-aur-smoke.py`: es el binario PIE dinámico `xpm-aur 0.1.4` (unos
  7.46 MiB), no versionado. Sus dependencias `liblzma.so.5` y `libgcc_s.so.1`
  salen de `cache/xpm/xpm-local/lib` o, si falta, de `cache/xpm/bundle/lib`;
  el smoke las inyecta solo cuando la imagen no las lleva ya en
  `/usr/opt/xpm/lib`. El loader `ld-linux-x86-64.so.2` y `libc.so.6` deben
  venir de la closure de `cache/rootfs` en el initramfs. Si falta el binario,
  el smoke se omite con código 0; si falta alguna biblioteca en ambas caches,
  también se omite con un motivo preciso.
- `gpg` del host, `ldd` y `cache/rootfs/usr/bin/gpg` para `gpg-smoke.py`:
  genera una clave RSA desechable en un `GNUPGHOME` temporal con fecha
  falsificada (2020-01-01), exporta un `pubring.gpg` legado (sin
  keyboxd/common.conf), firma un payload y prepara una copia manipulada. El
  smoke inyecta `gpg`, su closure `ldd` desde `cache/rootfs` y los fixtures en
  una ESP temporal; el guest copia el anillo a `/tmp`, ejecuta `gpg --verify`
  sobre los datos buenos (código 0 y `Good signature`) y exige el rechazo de
  los manipulados. Se omite con código 0 si falta `gpg` del host, la cache,
  `ldd`, `python3` o busybox.
- `openssl` y `ldd` del host para `tls-smoke.py`: genera una CA, una CA
  incorrecta y un certificado de servidor para `IP:10.0.2.2` con validez
  retrasada a 2020-01-01, y sirve un payload por HTTPS en `0.0.0.0:45681` con
  Python `ssl`.
  El cliente del guest se elige por orden: `openssl`, `gnutls-cli` o `python3`
  de `cache/rootfs`; si no hay ninguno, se compila en el host un cliente C
  pequeño contra OpenSSL (`-lssl -lcrypto`) y se inyecta con su closure `ldd`.
  Sin cliente hermético (ni toolchain/headers de OpenSSL) el smoke se omite con
  el motivo. El puerto 45681 debe estar libre.
- `gcc` o `cc` (opcional) para compilar el fixture C `userland/pthread.c` con
  `-O2 -pthread`; sin compilador, `build.sh` lo omite con el aviso
  `pthread: fixture omitido (sin gcc)` y la matriz omite el paso pthread.
- `cache/rootfs` (fixture del workspace, fuera de este repo) para que el cpio
  incluya `usr/bin/hello-dyn`, la closure de bash/coreutils y las bibliotecas
  del `CpioFs`; si no existe, `build.sh` genera el initramfs sin esa closure y
  `filemap` imprime `filemap: cpio skip`, que el smoke acepta. `dyn-smoke.py`,
  `bash-smoke.py` y `pty-smoke.py` son más estrictos: inspeccionan el cpio y
  fallan con un mensaje claro si faltan `usr/bin/hello-dyn`,
  `lib64/ld-linux-x86-64.so.2` o `usr/lib/libc.so.6`, o la closure de bash
  (`usr/bin/bash`, `libreadline.so.8`, `libncursesw.so.6`, `libcap.so.2`, los
  coreutils `cat`/`ls`/`head` y el intérprete). `pty-smoke.py` exige además
  `bin/pty` (lo empaqueta `build.sh` siempre) y la closure de bash para
  `bash -i`. `pthread-smoke.py` exige `usr/bin/pthread` (solo se empaqueta si
  `build.sh` encontró `gcc`/`cc` y `cache/rootfs`), el intérprete y libc.
- `e2fsprogs` (`mkfs.ext4`, `debugfs`, `e2fsck`) para los smokes ext4, nvme y partition; `util-linux`
  (`sfdisk`) y `gdisk` (`sgdisk`) para el smoke partition. Si falta la
  herramienta correspondiente, el paso se omite con un aviso y código 0.
- `userland/build/busybox` (fixture opcional, no versionado) para el smoke
  overlay (`bb sh`, escrituras, whiteout, hard link, rename y set/remove de
  xattrs con el applet `setfattr`), para `fsmeta` (applets `rm`, `mkdir`,
  `dd`, `ln`, `mv`, `chmod`, `chown`, `stat`, `readlink` y `touch`), para los
  checks de `/dev/vda1` de `partition` (`stat`, `mkdir`, `mount`, `cat` y
  `umount`), para `9p` (`bb` y `bb sh`) y para `xpm-net` (`bb sh`). Si falta,
  overlay se omite con un aviso y código 0, partition omite solo los checks de
  bloque, fsmeta y 9p fallan (no hacen preflight del fixture) y xpm-net se omite
  con un aviso.
- `bash`, `timeout` y `grep` para `boot-smoke.sh` y `matrix-smoke.sh`.
- `objcopy`/`objdump` (binutils) solo para `build-kbi.sh`.
- `cache/f6/arch-rootfs.img` (rootfs Arch de laboratorio F6, 2 GiB, con Mesa
  26.3.1/llvmpipe, libdrm, Wayland, weston, libinput/seatd, systemd 262 y los
  probes `mesa_probe`/`wl_shm_probe`/`gap_probe` instalados por
  `cache/f6/install-wayland-lab.sh`) para `mesa-smoke.py` y `wayland-smoke.py`.
  `ROOTFS_IMG` permite otra ruta y `ROOTFS_BUS=virtio|nvme` elige el bus.
- OVMF Secure Boot (`OVMF_CODE.secboot.4m.fd`, `OVMF_VARS.4m.fd`), `openssl`,
  `sbsign`/`sbverify` (`sbsigntools`) y `virt-fw-vars` (`virt-firmware` con
  `python-cryptography`) para `secureboot-smoke.py`; se pueden dejar en
  `cache/tools/root` o indicar `SB_TOOLS_DIR`. `objcopy`/`objdump` habilitan el
  arranque del KBI firmado (`SB_KBI=1` por defecto; si faltan herramientas,
  `initramfs.cpio` o `build-kbi.sh`, solo se omite el KBI). `SB_STRICT=1`
  convierte un prerrequisito ausente en fallo (código 2).
- `swtpm` para `tpm-smoke.py` (`tpmdev emulator` + `tpm-crb`); `TPM_STRICT=1`
  convierte un prerrequisito ausente en fallo (código 2). Los logs de Secure
  Boot y TPM se guardan en `cache/sb/logs/` (work dir `cache/sb`, configurable
  con `SB_WORK_DIR`/`SB_LOG_DIR` y `TPM_WORK_DIR`/`TPM_LOG_DIR`).
- Los smokes `mesa`, `wayland`, `secureboot`, `tpm` y `sandbox` **no están
  cableados** en `matrix-smoke.sh` (no hay variables `MESA`/`WAYLAND`/
  `SECUREBOOT`/`TPM`/`SANDBOX`); se ejecutan a mano con
  `python3 repos/kernel-tests/qemu/<script>.py esp`. `F6_SYSTEMD_SHIM=0` y
  `WAYLAND_SMOKE_SHIM=0` son los valores por defecto.

## Smokes de laboratorio F6 y seguridad

- `mesa-smoke.py [ESP_DIR]`: EGL/GLES llvmpipe sobre `cache/f6/arch-rootfs.img`
  (virtio-blk o `ROOTFS_BUS=nvme`); monta el rootfs, entra con `chroot` y
  ejecuta `mesa-lab-probe.sh`; exige `mesa-probe: OK` y `mesa-lab: OK` con
  renderer `llvmpipe`/`softpipe`. Variables `ROOTFS_IMG`, `ROOTFS_BUS`,
  `TIMEOUT` (240), `ACCEL`, `SERIAL_LOG` (`cache/f6/logs/mesa-smoke.log`) y
  `QEMU_EXTRA_ARGS`. Detalle y bloqueos en
  [`docs/tecnica/03-smokes/06-wayland-mesa.md`](../docs/tecnica/03-smokes/06-wayland-mesa.md).
- `wayland-smoke.py [ESP_DIR]`: systemd 262 como PID 1 en modo host, login
  serie y `wayland-lab-probe.sh`; exige los `WLCHK-*` (`session-env`,
  `session-runtime`, `runtime-dir`, `logind`, `seat`, `user-manager`,
  `user-bus`, `weston-headless`, `wayland-info`, `wl-shm`). Variables
  `ROOTFS_IMG`, `ROOTFS_BUS`, `TIMEOUT` (300), `ACCEL`, `SERIAL_LOG`
  (`cache/f6/logs/wayland-smoke.log`), `WAYLAND_SMOKE_DEVICES` (1),
  `WAYLAND_SMOKE_SHIM` (0; `1` activa el shim legado), `WAYLAND_SMOKE_COMMAND`,
  `WAYLAND_SMOKE_REQUIRED`, `WAYLAND_SMOKE_PROMPT` y `QEMU_EXTRA_ARGS`.
- `secureboot-smoke.py [ESP_DIR]`: OVMF Secure Boot con claves PK/KEK/db
  desechables y `OVMF_VARS` privada; exige rechazo del PE sin firmar
  (`sbverify` y arranque negativo), arranque del PE firmado con initramfs
  externo o embebido y, con `SB_KBI=1` (por defecto), arranque del KBI firmado
  si existen `build-kbi.sh`, `initramfs.cpio`, `objcopy` y `objdump` (si
  faltan, omite solo el KBI). Variables
  `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `ACCEL` (tcg por defecto), `TIMEOUT` (90),
  `NEG_TIMEOUT` (20), `SB_TOOLS_DIR`, `SBSIGN`, `SBVERIFY`, `VIRT_FW_VARS`,
  `OPENSSL`, `SB_WORK_DIR` (`cache/sb`), `SB_LOG_DIR` (`cache/sb/logs/`),
  `SB_KBI`, `SB_KEEP` y `SB_STRICT`. Logs: `secureboot-unsigned.log`,
  `secureboot-signed.log` y `secureboot-kbi.log`. Prerrequisitos ausentes:
  `SKIP` con 0 (`SB_STRICT=1` falla con 2).
- `tpm-smoke.py [ESP_DIR]`: `swtpm` + `tpm-crb`; comprueba arranque sin
  regresión, tabla ACPI TPM2 CRB por QMP `pmemsave`, comandos TPM2 en `swtpm`
  (`PCR_Extend`) y estado no vacío, `kernel: acpi tpm2 rev=`,
  `kernel: acpi rsdp=`, `kernel: tpm2 ready`, `kernel: tpm2 pcr16 extend ok`,
  `/sys/class/tpm/tpm0` (`dev=10:224`, `tpm_version_major=2`) y `/dev/tpm0`.
  Variables `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `SWTPM`, `ACCEL` (tcg por
  defecto), `TIMEOUT` (90), `TPM_WORK_DIR`, `TPM_STATE_DIR`, `TPM_LOG_DIR`,
  `TPM_KEEP` y `TPM_STRICT`. Logs: `tpm-boot.log`, `tpm-swtpm.log` y
  `tpm-acpi.txt`. Prerrequisitos ausentes: `SKIP` con 0 (`TPM_STRICT=1` falla
  con 2).
- `sandbox-smoke.py [ESP_DIR]`: ejecuta `/bin/sandbox`; valida namespace de
  montaje (`unshare`, tmpfs, `open_tree`/`move_mount`/`mount_setattr`), DAC y
  sticky, seccomp BPF (`ERRNO`/`KILL_PROCESS` y herencia exec), file caps,
  `no_new_privs`, nodo VFS de AF_UNIX, opciones tmpfs y timeouts de futex.
  Exige los marcadores `sandbox: <check> ok`, `sandbox: ok` y
  `sandbox: status=0`. Variables comunes (`OVMF_CODE`, `OVMF_VARS`, `QEMU`,
  `ACCEL`, `TIMEOUT`, `SERIAL_LOG`).

Los scripts de laboratorio se omiten con código 0 si faltan sus prerrequisitos
(o con 2 si se pide `*_STRICT=1`), salvo un fallo real del guest/probe, que
devuelve 1. Ninguno de `mesa`, `wayland`, `secureboot`, `tpm` ni `sandbox` está
cableado todavía en `matrix-smoke.sh`.

## KMA-M1

`kma-smoke.py [ESP_DIR]` arranca la ESP con QEMU/OVMF y exige
`kernel: boot ok`, `kernel: kma init=0x4b4d41`, `kernel: kma exit=ok`,
`kernel: kma imports=ok` y `kernel: kma tampered=rejected` (el fixture
manipulado no debe cargar). Falla si aparece `kernel: kma error`,
`imports error` o `tampered=accepted`. No espera al prompt: el
cargador se ejecuta después de paging/APs y antes de la primera sonda.

El fixture `repos/kernel-libs/kma/fixtures/demo.kmod` va embebido en el kernel;
se firma con `cargo xtask kma-sign repos/kernel-libs/kma/fixtures/demo.kmod`
(clave de desarrollo, `key_id 031520c1...`) y `demo-bad.kmod` es una copia con
un byte de `.text` alterado. No hay que copiarlos a la ESP.
Variables: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `ACCEL` (tcg), `CPUS` (1),
`TIMEOUT` (30) y `SERIAL_LOG`. Con `CPUS=4` valida el mismo camino con APs
aparcadas.

```sh
python3 repos/kernel-tests/qemu/kma-smoke.py esp
CPUS=4 TIMEOUT=40 python3 repos/kernel-tests/qemu/kma-smoke.py esp
KMA=1 SMP=1 TIMEOUT=90 bash repos/kernel-tests/qemu/matrix-smoke.sh
# Matriz con el fallback e1000e (sin virtio-net)
SMP=1 KMA=1 NVME=1 XHCI=1 E1000E=1 IOMMU=1 IOMMU_IR=1 AML=1 TIMEOUT=90 bash repos/kernel-tests/qemu/matrix-smoke.sh
# Matriz focalizada con inventario ACPI/DMAR
SMP=1 KMA=1 NVME=1 XHCI=1 E1000E=1 IOMMU=1 SCREENSHOT=0 TIMEOUT=90 bash repos/kernel-tests/qemu/matrix-smoke.sh
```

## KBI: initramfs embebido

`build-kbi.sh <BOOTX64.EFI> <initramfs.cpio> <out.efi>` construye un Kavrion
Boot Image: el mismo PE del stub con una sección `.kavrion` que contiene el
initramfs. PE limita el nombre de sección a ocho bytes, así que
`.kavrion.initrd` se guarda como `.kavrion`; el stub busca exactamente ese
nombre. El script calcula la VMA (`ImageBase + align_up(SizeOfImage,
SectionAlignment)`) y ejecuta:

```sh
objcopy \
  --add-section .kavrion.initrd=initramfs.cpio \
  --set-section-flags .kavrion.initrd=alloc,load,readonly,data \
  --change-section-vma .kavrion.initrd=<VMA> \
  BOOTX64.EFI out.efi
```

Sin `--change-section-vma`, GNU objcopy coloca la sección en una VMA por
debajo de la imagen y no actualiza `SizeOfImage`; OVMF no la mapea y el stub
cae al fichero externo. Con la VMA explícita, el PE sigue siendo
`Subsystem = EFI application` y `objdump -h` muestra `.kavrion` con
`CONTENTS, ALLOC, LOAD, READONLY, DATA`.

Prueba de arranque con una ESP que solo lleva el KBI:

```bash
./build-kbi.sh ../esp/EFI/BOOT/BOOTX64.EFI \
  ../userland/build/initramfs.cpio /tmp/kbi.efi
mkdir -p /tmp/kbi-esp/EFI/BOOT
cp /tmp/kbi.efi /tmp/kbi-esp/EFI/BOOT/BOOTX64.EFI
INITRD_MODE=embedded ./boot-smoke.sh /tmp/kbi-esp
```

El log debe incluir `initrd: embedded size=<n>`, `kernel: initrd len=<n>`,
`kernel: boot ok` y `kernel> `. Para el fallback sin sección, arranca la ESP
normal con `INITRD_MODE=file ./boot-smoke.sh ../esp`; el log muestra
`initrd: embedded none` e `initrd: file size=<n>`. `INITRD_MODE` es opcional:
sin él, `boot-smoke.sh` solo exige los patrones de arranque de siempre.

## Smokes

| Script | Qué prueba | Necesita busybox |
|---|---|---|
| `boot-smoke.sh` | Arranque UEFI: exige `kernel: boot ok`, `cpu ok`, `syscall ok`, `framebuffer`, `memory free_mib=`, `paging root=`, `paging active`, `acpi madt cpus=`, `acpi fadt ok`, `apic ok`, `ap parked=`, `timer ok`, `timer post-cr3`, `processes ok`, `entering userland` y `kernel> `. Acepta una ESP (incluida solo-KBI) o una imagen de disco; `CPUS=1` y `ACCEL=tcg` por defecto; `INITRD_MODE=embedded|file` exige `initrd: embedded size=` o `initrd: file size=` y `kernel: initrd len=`. | No |
| `kbi-smoke.sh` | Construye un KBI con `build-kbi.sh` y arranca una ESP que solo contiene `EFI/BOOT/BOOTX64.EFI` (sin `initramfs.cpio`), exigiendo `initrd: embedded size=` y `kernel: boot ok`. La matriz lo ejecuta con `KBI=1` (por defecto) y `KBI=0` lo omite. | No |
| `smp-park-smoke.py` | Gate F5/ADR-0021: arranca con `-smp 4` (configurable con `CPUS`, admite lista `4,12,16`), exige `kernel: ap parked=N-1`, `kernel: ap online=N-1`, `kernel: ap ipi ok` y `kernel: tlb shootdown ok` (con CPUS=1 exige `online=0`), rechaza `ap error`/`ap timeout`/`ipi fail`/`shootdown fail` y ejecuta `ls`, `cat /hello.txt` y `exit`. Usa `MEMORY` (8G por defecto) para colocar la imagen del kernel por encima de la ventana de usuario. | No |
| `ps2-tui-smoke.py` | Teclado PS/2/VGA sobre el TUI de `xinstall`: arranca la ISO con `-display none` (VGA por defecto) y monitor HMP, inyecta `sendkey` (`ret`, `down`, `up`, `kp_enter` y texto) y recorre el configurador completo hasta la confirmación de `Dualboot: X will be installed...` (disco, modo, idioma, teclado, zona horaria, hostname, usuario/contraseña, perfil, escritorio, extras, virtualización y NetworkManager). Cubre Enter/Enter numérico como CR, flechas como secuencias de escape y entrada de texto fuera de la UART; valida con `screendump` que la pantalla final es consola monocroma sin bandas de color y se detiene antes de reparticionar. Requiere la ISO y `qemu-img`. | No |
| `fbcon-smoke.py` | Vista previa F4.0 de la consola de framebuffer: exige `kernel: fbcon ok`, espera `kernel> `, ejecuta `clear` y `echo FBCON_PROBE_12345` y comprueba el marcador; con `FBCON=0` se omite con código 0. No muestrea píxeles: eso queda en los tests de `kernel-gfx` y en `cargo xtask screenshot`. | No |
| `drm-smoke.py` | F4.1 `/dev/dri/card0` y dumb buffers: exige `kernel: drm ok`, `card0` en `ls /dev/dri`, ejecuta el builtin `drm` y comprueba `drm: version ok`, `dumb ok`, `map ok`, `flip ok` y `ok`; con `DRM=0` se omite con código 0. El fixture crea un dumb 256x128, lo mapea `MAP_SHARED`, rellena un patrón, hace `ADDFB2`/`SETCRTC`/`PAGE_FLIP` y limpia con `RMFB`/`munmap`/`DESTROY_DUMB`. | No |
| `gpu-smoke.py` | F4.1b moderno: arranca con `virtio-gpu-pci,disable-legacy=on` y exige `kernel: virtio-gpu ok width=... height=...`, `kernel: drm backend=virtio-gpu`, `kernel: drm ok`, `card0` y los mismos marcadores del fixture `drm`; con `GPU=0` o sin `virtio-gpu-pci` en QEMU se omite con código 0. | No |
| `compositor-smoke.py` | F4.3 presentación: arranca con `virtio-gpu-pci,disable-legacy=on`, exige `kernel: virtio-gpu ok`, `kernel: drm backend=virtio-gpu`, `kernel: drm ok` y ejecuta el builtin `compositor`. El fixture enlaza el rlib real de `kernel-gfx`, compone terminal/editor/monitor en 640x400, copia la superficie al dumb buffer con `pitch / 4`, presenta con `ADDFB2`/`SETCRTC`/`PAGE_FLIP` y relee píxeles del mapping. Marcadores: `compositor: drm ok`, `render ok`, `flip ok`, `ok` y `status=0`. Se omite con `COMPOSITOR=0`, sin `virtio-gpu-pci`, sin `python3` o si el cpio no lleva `bin/compositor`. | No |
| `input-smoke.py` | F4.2b virtio-input: arranca con `virtio-keyboard-pci,disable-legacy=on` y monitor HMP, exige `kernel: virtio-input name=...`, ejecuta el builtin `input`, espera `input: name=`/`input: bits ok`, inyecta `sendkey a` y exige `input: key ok`, `input: ok` e `input: status=0`; con `INPUT=0` o sin `virtio-keyboard-pci` en QEMU se omite con código 0. | No |
| `xhci-input-smoke.py` | F5 fallback xHCI: arranca con `qemu-xhci` + `usb-kbd` (sin virtio), exige `kernel: virtio-input none`, `kernel: xhci ready` y `kernel: xhci msix=1`, ejecuta el builtin `input` con `input: name=xhci-kbd`, inyecta `sendkey a` y exige `input: key ok`, `input: ok`, `input: status=0` y, si hay MSI-X, `xhci irq=N>0`; rechaza `kernel: xhci error`/`input: fail`. Con `XHCI=0` (por defecto), sin `python3`, sin ESP o sin `qemu-xhci`/`usb-kbd` se omite con código 0. | No |
| `interactive-smoke.py` | Shell interactiva: `ls`, `cat`, `pid`, `fork`, `run`, `exit`; con `BUSYBOX=1`, `bb`, applets y `bsh`. | Opcional |
| `ash-smoke.py` | Aceptación F1/F2: ash interactiva, `ls -l`, pipes, `dd`, redirecciones, `/dev/null` y procfs. | Sí (si falta, se omite con código 0) |
| `signal-smoke.py` | `sig` (`rt_sigaction`/`rt_sigreturn`, `SIG_IGN`) y `Ctrl-C` (0x03) sobre ash. | Sí |
| `poll-smoke.py` | `poll`: bloqueo real en `poll(POLLIN, -1)` hasta que un hijo escribe, luego `epoll_create1`/`epoll_ctl`/`epoll_wait`; exige `poll ok`, `epoll ok` y `poll: status=0`. El kernel cubre `EPOLLET`/`EPOLLONESHOT` por registro; faltan `epoll_create`, `EPOLLEXCLUSIVE` y anidamiento. | No |
| `preempt-smoke.py` | Preempción por timer con `spin`: exige `kernel: preempt `. | No |
| `fpu-smoke.py` | Estado FPU/SSE2 por tarea con `fpu`: `fpu ok` y `fpu: status=0`. | No |
| `high-smoke.py` | Región alta de usuario (base de 64 GiB, 4 GiB) con `highmem`: `mmap`/`mprotect`/`munmap`, W+X anónimo privado y transiciones RW/RWX/RX, `EFAULT` y `SIGSEGV` en hijos; exige `highmem: ok` y `highmem: status=0`. Falla contra un kernel sin la región alta. | No |
| `filemap-smoke.py` | `mmap` file-backed con `filemap`: `/hello.txt` en tmpfs con `MAP_SHARED\|PROT_WRITE`, segundo mapping compartido, writeback con `msync` y `mprotect` RO->RW, más `/usr/bin/hello-dyn` en el `CpioFs` de `/usr` (donde `MAP_SHARED\|PROT_WRITE` y `mprotect` RO->RW siguen `EINVAL`); valida pins compartidos con `/proc/meminfo` y exige `filemap: share ok` cuando hay `CpioFs`. Exige `filemap: shared rw ok`, `filemap: ok` y `filemap: status=0` y acepta/registra `filemap: cpio skip`. | No |
| `fsmeta-smoke.py` | Metadatos locales F3.1-a con trece comandos `bb`: symlink, hard link, rename, chmod, chown y utimensat; exige `600:1000:1000:2`, `symbolic link`, el destino `a` y `1234567890` y anuncia `fsmeta-smoke: OK`. | Sí (sin fixture falla) |
| `fsat-smoke.py` | `*at` con `dirfd` real (F3.1-b): `openat`, `newfstatat`, `mkdirat`, `symlinkat`, `readlinkat`, `linkat`, `renameat`, `fchmodat`, `fchownat`, `utimensat` y `unlinkat`; `EBADF`, `ENOTDIR` y ruta absoluta con fd inválido; exige `fsat: ok` y `fsat: status=0`. | No |
| `xattrflock-smoke.py` | xattrs y `flock` (F3.1-b): xattrs por fd y por ruta, `XATTR_CREATE`/`REPLACE`, `ENODATA`, `flock` `SH`/`EX`/`NB`/`UN`, `dup` comparte OFD y bloqueo real con `fork`+`pipe`; exige `xattrflock: ok` y `xattrflock: status=0`. | No |
| `mknod-smoke.py` | `mknod`/`mknodat` y FIFOs (F3.1-c): FIFO y regulares con `mknodat`, `mknod` absoluto, tipos con `newfstatat`, I/O no bloqueante, EOF y limpieza; exige `mknod: ok` y `mknod: status=0`. | No |
| `dhcp-smoke.py` | Cliente DHCP del arranque sobre virtio-net legacy y el DHCP integrado de QEMU user-mode: espera el prompt y exige `kernel: dhcp lease ip=10.0.2.15 gw=... dns=<no vacío>`; después ejecuta `cat /etc/resolv.conf` y exige `nameserver <dns>` (el DNS del lease) si el fichero existe; en modo fallback exige una línea `nameserver`. Con `DHCP_FALLBACK=1` arranca con `ipv4=off`, fuerza el timeout de la sonda y exige `kernel: dhcp fallback static`. El kernel aplica renovación/rebinding T1/T2; el smoke valida el lease inicial. | No |
| `net-smoke.py` | UDP sobre virtio-net legacy y red user-mode (F3.2): `socket`, `bind` efímero, `getsockname`, `sendto` a `10.0.2.2:45678` y `recvfrom` bloqueante con ping/pong; exige `net: ok` y `net: status=0` y que el servidor reciba el datagrama. El kernel soporta `O_NONBLOCK`/`SOCK_NONBLOCK`/`MSG_DONTWAIT`, `sendmsg`/`sendmmsg`/`recvmsg` e ICMP `SOCK_DGRAM`/`SOCK_RAW` con `ping_group_range`. Requiere el puerto UDP 45678 libre; smoke hermético sin Internet ni DNS externo. | No |
| `tcp-smoke.py` | TCP cliente sobre virtio-net legacy y red user-mode (F3.2): `socket`, `connect` a `10.0.2.2:45679` con reintento `EAGAIN`, `write`/`read` ping/pong y cierre; exige `tcp: ok` y `tcp: status=0` y que el servidor reciba el `ping`. El kernel implementa TCP fiable (retransmisión SYN/datos/FIN, RTO, timers, OOO, ventana con scaling, congestión mínima, keepalive y TIME_WAIT 60 s; sin SACK/SYN cookies/PMTU). Requiere el puerto TCP 45679 libre; smoke hermético sin Internet ni DNS externo. | No |
| `e1000e-smoke.py` | Fallback e1000e (F5) sin virtio-net: arranca con `-netdev user,id=n0 -device e1000e,netdev=n0`, exige `kernel: virtio-net none`, `kernel: e1000e msix=1`, `kernel: e1000e mac=... link=up`, `kernel: e1000e irq=N` con N>0, `kernel: net device=e1000e`, lease DHCP `10.0.2.15`, `cat /etc/resolv.conf` con nameserver y el UDP echo del builtin `net`; rechaza `e1000e none/error`. Requiere el puerto UDP 45678 libre. La matriz lo activa con `E1000E=1` (por defecto 0). | No |
| `tcp-server-smoke.py` | TCP servidor pasivo sobre virtio-net legacy y `hostfwd` de QEMU: el guest ejecuta `tcp-server` (`bind`/`listen`/`accept` bloqueante en `0.0.0.0:45679`), el host conecta a `127.0.0.1:45682` (hostfwd `45682->45679`), envía `hello\n` y exige `tcp-server: hello\n`; exige además `tcp-server: ok` y `tcp-server: status=0`. Requiere el puerto TCP 45682 libre. El puerto 45679 del guest es independiente del 45679 del host que usa `tcp-smoke.py`. | No |
| `9p-smoke.py` | 9p read-write sobre virtio-9p legacy (F3.3-c): share `host0` en `/host`, `ls`/`cat`, `subdir/nested.txt`, `bb stat -c %F` (`regular file`), fase RW (create/mkdir/symlink/hard link/FIFO/rename/chmod/truncate) y verificación del share en el host. | Sí (`bb` y `bb sh`; sin busybox falla) |
| `persist-smoke.py` | Overlay persistente `/persist` sobre 9p (F3.4): dos arranques sobre el mismo share `host0`, escritura de `/persist/file.txt`, comprobación de `root/upper/file.txt` y `root/lower` en el host y lectura tras el reinicio; exige `kernel: persist overlay ok` en ambos arranques. | Sí (`bb sh`; la matriz lo omite si falta el fixture o `python3`) |
| `xpm-smoke.py` | Instalación local de `xpm` (F3.4): `bb sh /usr/opt/xpm/xpm-local.sh`, `xpm 0.1.1`, `XPM-VERSION=0`, `XPM-INSTALL=0`, symlink `xaudit-link -> xaudit-hello`, payload `payload` y `XPM-SMOKE-DONE`. | Sí (`bb sh`); además, fixture externo `cache/xpm/xpm-local`; la matriz omite el paso si falta y el smoke individual falla sin el bundle |
| `xpm-net-smoke.py` | Sincronización, búsqueda e instalación HTTP de `xpm` (F3.2-a/b): repositorio `xaudit` generado y servido en `0.0.0.0:45680`, QEMU user-net y virtio-net legacy, `xpm -Sy`/`-Ss xaudit-hello`/instalación de `xaudit-hello`, `XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, `XPM-NET-INSTALL=0`, `XPM-NET-BIN=0`, `XPM-NET-LINK=0`, `XPM-NET-PAYLOAD=0`, `XPM-NET-DB=0`, `xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`; valida binario, symlink, payload y base de datos local; HTTP plano con `sig_level`/`database_sig_level="never"` e inyecta `userland/xpm-net.sh` en una ESP temporal. TLS/GPG tienen smokes propios. | Sí (`bb sh`); además, `cache/xpm/xpm-local` y el puerto 45680 libre; la matriz y el script se omiten si falta la cache o el fixture busybox |
| `xpm-aur-smoke.py` | Tier-0 hermético del binario `xpm-aur 0.1.4` (F3.3): inyecta el PIE dinámico y, si faltan, `liblzma.so.5`/`libgcc_s.so.1` en una ESP temporal, ejecuta `userland/xpm-aur.sh` con `LD_LIBRARY_PATH=/usr/opt/xpm/lib` y exige `xpm-aur 0.1.4` en `--version`, código 0 en `--help`, `XPM-AUR-VERSION=0`, `XPM-AUR-HELP=0` y `XPM-AUR-SMOKE-DONE`. Prueba la carga PIE y la ABI; el flujo AUR real se validó en el E2E del instalador online (sin smoke QEMU AUR dedicado) y la integración del helper se prueba en el repo externo `xpm-aur`; las compilaciones quedan fuera de este smoke. | Sí (`bb sh`); además, `cache/xpm/xpm-aur/bin/xpm-aur` y las bibliotecas de `cache/xpm/xpm-local/lib` o `cache/xpm/bundle/lib`; se omite con código 0 si falta el binario, las bibliotecas o busybox |
| `gpg-smoke.py` | Verificación de firmas GPG (F3): clave RSA desechable generada con `--faked-system-time 20200101T000000`, `pubring.gpg` legado sin keyboxd/common.conf, payload firmado y copia manipulada; inyecta `gpg` más su closure `ldd` de `cache/rootfs` y los fixtures en una ESP temporal, el guest copia el anillo a `/tmp` (chmod 700) y ejecuta `gpg --verify`; exige `Good signature`, `GPG-GOOD=0`, `GPG-BAD=0` y `GPG-SMOKE-DONE`. | Sí (`bb sh`); además, `gpg` del host, `ldd` y `cache/rootfs/usr/bin/gpg`; se omite si falta alguno |
| `tls-smoke.py` | TLS verificado (F3): CA, CA incorrecta y certificado de servidor para `10.0.2.2` con validez retrasada, HTTPS en `0.0.0.0:45681` y cliente hermético (OpenSSL/gnutls-cli/python de `cache/rootfs` o cliente C compilado contra OpenSSL del host); exige el payload servido, `TLS-SMOKE=OK`, `TLS-SMOKE-GOOD=0`, `TLS-SMOKE-BAD-CA=0` y `TLS-SMOKE-DONE`, con preflight en el host (127.0.0.1) antes del arranque. | Sí (`bb sh`); además, `openssl` del host, el puerto 45681 libre y un cliente hermético; se omite con motivo preciso si falta |
| `job-smoke.py` | Job control con `job`: `SIGSTOP`/`WUNTRACED`, `SIGCONT`/`WCONTINUED`, segundo stop y `SIGKILL` por grupo; exige `job: ok` y `job: status=0`. | No |
| `dyn-smoke.py` | Bloque 3: `dyn` ejecuta `/usr/bin/hello-dyn` (`ET_DYN` con `PT_INTERP` a `ld.so`); exige `hello dynamic` y `dyn: status=0` y falla con un mensaje claro si el cpio no lleva la closure dinámica. | No |
| `bash-smoke.py` | Bloque 4: `bash` ejecuta `/usr/bin/bash -c` con `echo` y un pipeline hacia `cat`; exige `bash-ok`, `pipe-ok` y `bash: status=0` y falla con un mensaje claro si el cpio no lleva bash/readline/coreutils. | No |
| `pty-smoke.py` | Bloque 6: `pty` abre `/dev/ptmx`, desbloquea el esclavo (`TIOCSPTLCK`), obtiene `N` (`TIOCGPTN`), abre `/dev/pts/<N>`, hace `setsid`/`TIOCSCTTY`/`dup2` y ejecuta `bash -i`; exige `pty-ok`, `pty: ok` y `pty: status=0` y falla claro si faltan `bin/pty`, la closure de bash o `/dev/ptmx`. | No |
| `ptyjob-smoke.py` | `ptyjob` ejecuta `bash -i` sobre el esclavo y valida `SIGWINCH` con `trap`, Ctrl-Z (`SIGTSTP`), `jobs`, `bg`, `fg`, `kill -9 %1` y `exit`; exige `ptyjob: ok` y `ptyjob: status=0` y hace preflight de `bin/ptyjob` más la closure de bash. | No |
| `pthread-smoke.py` | Bloque 7: `pthread` ejecuta `/usr/bin/pthread` (`gcc -O2 -pthread`, dinámico glibc), con dos hilos de contador y mutex, `join` y condición; exige `pthread: join ok`, `pthread: cond ok`, `pthread: ok` y `pthread: status=0`, y falla claro si faltan el fixture, libc, `ld.so` o el soporte `CLONE_THREAD`/futex. | No |
| `virtio-smoke.py` | virtio-blk legacy de lectura (disco temporal de 1 MiB) y virtio-rng. | No |
| `ext4-smoke.py` | ext4 read-only sobre virtio-blk: imagen real de 16 MiB con `mkfs.ext4 -d`, `ls /mnt`, `cat /mnt/hello.txt` y salida. | No |
| `ext4-rw-smoke.py` | ext4 read-write sobre virtio-blk: imagen real de 16 MiB con `mkfs.ext4 -d`, el fixture estático `ext4rw` hace umount/remount RW, crea/escribe, `mkdir`, rename, append, `O_TRUNC`, hard link, symlink/readlink, unlink y rmdir; el host verifica con `debugfs` y `e2fsck -fn`. | No (fixture estático incluido en el initramfs; `debugfs`/`e2fsck` son opcionales para los checks de host) |
| `nvme-smoke.py` | F5 NVMe real sobre QEMU: imagen ext4 de 16 MiB (`mkfs.ext4 -d`) como namespace de `-device nvme,serial=deadbeef,drive=...`; exige `kernel: nvme ready`, capacidad y `/dev/nvme0n1`, monta en `/mnt` con el builtin `mount`, hace `ls`/`cat`, `write` de un fichero nuevo, `sync`, `umount` y salida; el host valida el fichero con `debugfs` y `e2fsck -fn`. | No; se omite si falta `mkfs.ext4` o QEMU no tiene `nvme`; `debugfs`/`e2fsck` opcionales |
| `iommu-smoke.py` | F5 ACPI/DMAR + VT-d: arranca q35 con `-device intel-iommu` y exige `kernel: acpi tables=N dsdt=yes|no ssdt=N`, `kernel: iommu dmar units=N` con `N>0`, `kernel: iommu remap ok`, `kernel: boot ok` y prompt, sin `acpi error`/`iommu error`/`iommu remap error`; repite sin `intel-iommu` y acepta `iommu dmar none` o la ausencia de la línea. Con `IOMMU=0` (por defecto), sin `python3` o sin `intel-iommu` en QEMU se omite. | No |
| `nvme-smoke.py` con `IOMMU_DEV=1` | Añade `-device intel-iommu` al arranque NVMe y exige `kernel: iommu remap ok` además de los marcadores NVMe/`nvme msix=1`/`irq>0`; la matriz lo ejecuta como `nvme+iommu` cuando `NVME=1` e `IOMMU=1`. | No |
| `iommu-ir-smoke.py` | VT-d interrupt remapping: arranca con `intel-iommu,intremap=on,caching-mode=on` + e1000e y exige `iommu remap ok`, `iommu ir ok`, `iommu domains=N>0`, `e1000e msix=1` e `irq>0`; repite con `intremap=off` y exige que no aparezca `iommu ir`. La matriz lo activa con `IOMMU=1` e `IOMMU_IR=1`. | No |
| `aml-poweroff-smoke.py` | F5 AML/power: exige `kernel: acpi aml objects=N s5=yes`, envía `poweroff`, espera `kernel: acpi poweroff` y que QEMU termine; rechaza `poweroff: ` y pánicos. La matriz lo activa con `AML=1` (por defecto 1). | No |
| `partition-smoke.py` | MBR/GPT sobre virtio-blk: dos imágenes de 32 MiB (`sfdisk` tipo 83 en 2048/32768 y `sgdisk -n 1:2048:32767 -t 1:8300`), ext4 con `-E offset` sin loop/root, `ls /mnt`, `cat /mnt/hello.txt` y `hello from partition`; con busybox, `/dev/vda1` como block special file y montaje por fuente en `/mnt2`. | Opcional (sin busybox omite los checks de bloque) |
| `overlay-smoke.py` | Demo overlay en `/overlay`: lower `hello.txt`/`dir`, copy-up con `echo >`, `cat` del archivo nuevo, symlink/readlink/`stat %F`, copy-up de metadatos con chmod 640, chown 1000:1000 y `touch @1234567890` sobre archivo/directorio del lower, set/remove de xattr (`user.k`), hard link (`nlink` 2→1), rename de fichero con comprobación del nombre viejo, y whiteout tras `rm` (cat con ENOENT); ash y shell salen con 0. | Sí (si falta, se omite con código 0) |
| `sandbox-smoke.py` | Sandbox: namespace de montaje (`unshare`, tmpfs, `open_tree`/`move_mount`/`mount_setattr`), VFS DAC/sticky, seccomp BPF, file capabilities/`no_new_privs`, nodo AF_UNIX, opciones tmpfs y futex con timeout; marcadores `sandbox: * ok` y `sandbox: status=0`. No cableado en la matriz (manual). | No |
| `mesa-smoke.py` | Laboratorio F4.4: EGL/GLES llvmpipe sobre `cache/f6/arch-rootfs.img`; exige `mesa-probe: OK` y `mesa-lab: OK` con renderer `llvmpipe`/`softpipe` (pasa con 4 GiB/1024 VMAs; evidencia original con 1 GiB). No cableado en la matriz (manual). | No |
| `wayland-smoke.py` | Laboratorio F4.4: systemd/logind/seat, `systemd --user`, D-Bus, `weston --backend=headless`, `wayland-info` y `wl_shm_probe` con marcadores `WLCHK-*=ok`; pasa con `WAYLAND_SMOKE_SHIM=0`. No cableado en la matriz (manual). | No (usa la imagen F6) |
| `secureboot-smoke.py` | Secure Boot con OVMF secboot y claves locales: rechazo del PE sin firmar, arranque del PE firmado y, con `SB_KBI=1` (por defecto) si hay herramientas, del KBI firmado; `sbverify` coherente. No cableado en la matriz (manual). | No |
| `tpm-smoke.py` | TPM 2.0 con `swtpm`: ACPI TPM2 CRB por QMP, comandos TPM2 en `swtpm`, sin regresión, `kernel: acpi tpm2 rev=`, `kernel: tpm2 ready`, PCR 16 extendida, `/sys/class/tpm/tpm0` y `/dev/tpm0`. No cableado en la matriz (manual). | No |
| `matrix-smoke.sh` | Orquesta todos los anteriores y, opcionalmente, el screenshot. | Según el paso |

`sandbox-smoke.py`, `mesa-smoke.py`, `wayland-smoke.py`, `secureboot-smoke.py`
y `tpm-smoke.py` no están cableados en `matrix-smoke.sh`: no existen variables
`MESA`, `WAYLAND`, `SECUREBOOT`, `TPM` ni `SANDBOX` en la matriz. Se lanzan a
mano (`python3 repos/kernel-tests/qemu/<script>.py esp`) y los de laboratorio
omiten con código 0 si faltan `cache/f6/arch-rootfs.img`,
`cache/sb`/herramientas locales o `swtpm` (modo estricto `*_STRICT=1` falla con
2). El estado de Mesa/Wayland está en
[`docs/tecnica/03-smokes/06-wayland-mesa.md`](../docs/tecnica/03-smokes/06-wayland-mesa.md);
Secure Boot/TPM, en
[`docs/tecnica/03-smokes/05-red-seguridad-consola.md`](../docs/tecnica/03-smokes/05-red-seguridad-consola.md).

`matrix-smoke.sh` ejecuta, en este orden: boot TCG, boot KVM si `/dev/kvm` está
disponible, KBI, KMA (con `KMA=1`), smp-park, fbcon, drm, gpu, compositor, input,
xhci (con `XHCI=1`), virtio, ext4, ext4 rw, nvme (con `NVME=1`), iommu (con
`IOMMU=1`), partition, overlay, interactivo, ash, signal, poll,
preempt, fpu, high, filemap, fsmeta, fsat, xattrflock, mknod, dhcp, net, tcp,
e1000e (con `E1000E=1`), tcp-server, 9p, persist, xpm, xpm-net, xpm-aur, gpg,
tls, job, dyn, bash, pty, ptyjob, pthread y screenshot. El paso fbcon va después de los dos arranques y antes de virtio: se ejecuta por
defecto (`FBCON=1`), se omite con `FBCON=0`, si falta `python3` o si la entrada
no es una ESP, y usa `ACCEL=tcg` y el mismo `TIMEOUT`. El paso fsmeta va después
del filemap y antes de fsat: se
ejecuta por defecto (`FSMETA=1`), usa `ACCEL=tcg` y el mismo `TIMEOUT`, se omite
con `FSMETA=0` o si falta `python3`, y falla si falta el script o si la imagen
no lleva los applets de metadatos (no hace preflight de busybox). Los pasos
fsat, xattrflock, mknod, dhcp, net, tcp, tcp-server, 9p, persist, xpm, xpm-net,
xpm-aur, gpg y tls van entre fsmeta y job, se ejecutan por defecto (`FSAT=1`,
`XATTRFLOCK=1`, `MKNOD=1`, `DHCP=1`, `NET=1`, `TCP=1`, `TCPSRV=1`, `NINEP=1`,
`PERSIST=1`, `XPM=1`, `XPMNET=1`, `XPMAUR=1`, `GPG=1`, `TLS=1`), usan
`ACCEL=tcg` y el mismo
`TIMEOUT`, se omiten con `0` o si falta `python3`, y fallan si falta el script
o si el guest reporta `fsat: fail`/`xattrflock: fail`/`mknod: fail`/
`net: fail`/`tcp: fail`/`tcp-server: fail`, falla la fase RW o no llegan los
marcadores de 9p.
`dhcp` va antes de `net` y `tcp`: comprueba el lease del DHCP integrado de QEMU
(`kernel: dhcp lease ip=10.0.2.15 ... dns=...`), la escritura de
`/etc/resolv.conf` y, con `DHCP_FALLBACK=1`, el camino `kernel: dhcp fallback
static`; se omite con `DHCP=0` o sin `python3` y no necesita busybox ni
`cache/rootfs`. `net` y `tcp` usan virtio-net legacy y la red user-mode de
QEMU; requieren los puertos 45678/45679 libres y no necesitan busybox ni
`cache/rootfs`. `xpm-net`
usa la misma red y virtio-net legacy con el puerto 45680, sirve un repositorio
local `xaudit`, inyecta `userland/xpm-net.sh` en una ESP temporal y exige
`cache/xpm/xpm-local` y busybox; sincroniza, busca e instala `xaudit-hello` por
HTTP plano (`sig_level`/`database_sig_level="never"`) y valida
`XPM-NET-SYNC=0`/`SEARCH=0`/`INSTALL=0`/`BIN=0`/`LINK=0`/`PAYLOAD=0`/`DB=0` y
`XPM-NET-SMOKE-DONE`, además de binario, symlink, payload y base de datos local.
`9p` usa virtio-9p legacy, no necesita
`cache/rootfs` y usa `bb`/`bb sh`, así que sin busybox falla; la fase RW se
contrasta en el share del host. `persist` usa el mismo virtio-9p legacy, hace
dos arranques, exige busybox y la matriz lo omite si falta el fixture o
`python3`. `xpm` requiere el fixture externo `cache/xpm/xpm-local`; la matriz lo
omite si falta, mientras que el smoke individual falla si la imagen no lleva el
bundle en `/usr/opt/xpm`. `xpm-net` se omite en la matriz y en el script si
falta la cache o el fixture busybox; si el puerto 45680 está ocupado, falla
antes de arrancar QEMU. `xpm-aur` inyecta el binario externo
`cache/xpm/xpm-aur/bin/xpm-aur` y sus bibliotecas en una ESP temporal y exige
`xpm-aur 0.1.4`, `--help` con código 0 y los marcadores
`XPM-AUR-VERSION=0`/`XPM-AUR-HELP=0`/`XPM-AUR-SMOKE-DONE`; es un tier-0
hermético que prueba la carga PIE dinámica y la ABI, no el RPC de AUR ni las
compilaciones (el flujo AUR real se validó en el E2E del instalador online y la
integración del helper se prueba en el repo externo `xpm-aur`). La matriz y el
script lo omiten si falta el binario, las bibliotecas o busybox. `gpg` usa
`bb sh`, inyecta `gpg` y su closure en una
ESP temporal y verifica una firma buena y una manipulada; se omite si falta
`gpg` del host, la cache, `ldd` o busybox. `tls` usa la misma red user-mode con
el puerto 45681, inyecta el cliente hermético y las CA en una ESP temporal,
comprueba el payload por TLS y rechaza una CA incorrecta; se omite si falta
`openssl` del host, busybox o no hay cliente hermético.
El paso partition se ejecuta por defecto (`PARTITION=1`) tras ext4, usa
`ACCEL=tcg` y el mismo `TIMEOUT` por arranque, y requiere `sfdisk`, `sgdisk`,
`mkfs.ext4` y un kernel que lea la tabla y monte la primera partición en
`/mnt`; con busybox exige además `/dev/vda1` como block special file y el
montaje por fuente en `/mnt2`, y sin busybox omite esos checks. Se omite con
`PARTITION=0` o si falta alguna herramienta, y falla si el kernel no expone
`kernel-fs::partition::read_partitions` o `/mnt`.
Los logs de boot quedan en `target/kernel-tests/`. El paso dyn se ejecuta por
defecto (`DYN=1`) y requiere el loader de `PT_INTERP` del Bloque 3; si falta,
falla con `ENOEXEC` o marcadores ausentes y se omite con `DYN=0`. El paso bash
se ejecuta por defecto (`BASH=1`), va después del dyn y requiere la closure de
bash/coreutils en la imagen y el loader dinámico integrado; se omite con
`BASH=0` (exportada en el entorno del comando, porque bash sobrescribe la
variable `BASH` con la ruta del shell) y falla con
`ENOEXEC`/`ENOENT`/marcadores ausentes si el kernel no integra el Bloque 4.
El paso pty se ejecuta por defecto (`PTY=1`), va después del bash y requiere
`/dev/ptmx`, `/dev/pts/N` y los ioctls del Bloque 6; se omite con `PTY=0` y
falla con `pty: fail open-master`/`open-slave`/`ptnum` si falta el soporte de
PTY. El paso ptyjob se ejecuta por defecto (`PTYJOB=1`) después del pty y
requiere `/dev/ptmx`, `/dev/pts/N`, `SIGTSTP`/`SIGCONT` y el control de trabajos
de `bash -i`; se omite con `PTYJOB=0` y falla con `ptyjob: fail <step>` si falta
el fixture o el soporte. El paso pthread se ejecuta por defecto (`PTHREAD=1`),
va después del ptyjob y requiere el fixture `usr/bin/pthread` en la imagen y el
soporte de hilos
del Bloque 7 (`CLONE_THREAD`/`CLONE_VM`, futex compartido y `exit_group`); se
omite con `PTHREAD=0` y, si el fixture no se compiló (sin `gcc`/`cc` o sin
`cache/rootfs`), se omite con un aviso. Si el fixture está en la imagen pero el
kernel no tiene hilos reales, falla con `pthread: fail <step>` o marcadores
ausentes.

## Uso

Desde la raíz del workspace:

```bash
cargo xtask image
bash repos/kernel-tests/qemu/matrix-smoke.sh

# Solo boot, sin screenshot
SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Smokes individuales
python3 repos/kernel-tests/qemu/interactive-smoke.py
BUSYBOX=1 python3 repos/kernel-tests/qemu/interactive-smoke.py
python3 repos/kernel-tests/qemu/ash-smoke.py
python3 repos/kernel-tests/qemu/signal-smoke.py
python3 repos/kernel-tests/qemu/poll-smoke.py
python3 repos/kernel-tests/qemu/preempt-smoke.py
python3 repos/kernel-tests/qemu/smp-park-smoke.py
python3 repos/kernel-tests/qemu/fpu-smoke.py
python3 repos/kernel-tests/qemu/high-smoke.py
python3 repos/kernel-tests/qemu/filemap-smoke.py
python3 repos/kernel-tests/qemu/fsmeta-smoke.py
python3 repos/kernel-tests/qemu/fsat-smoke.py
python3 repos/kernel-tests/qemu/xattrflock-smoke.py
python3 repos/kernel-tests/qemu/mknod-smoke.py
python3 repos/kernel-tests/qemu/dhcp-smoke.py
python3 repos/kernel-tests/qemu/net-smoke.py
python3 repos/kernel-tests/qemu/tcp-smoke.py
python3 repos/kernel-tests/qemu/e1000e-smoke.py
python3 repos/kernel-tests/qemu/tcp-server-smoke.py
python3 repos/kernel-tests/qemu/9p-smoke.py
python3 repos/kernel-tests/qemu/persist-smoke.py
python3 repos/kernel-tests/qemu/compositor-smoke.py
python3 repos/kernel-tests/qemu/xpm-smoke.py
python3 repos/kernel-tests/qemu/xpm-net-smoke.py
python3 repos/kernel-tests/qemu/xpm-aur-smoke.py
python3 repos/kernel-tests/qemu/gpg-smoke.py
python3 repos/kernel-tests/qemu/tls-smoke.py
python3 repos/kernel-tests/qemu/job-smoke.py
python3 repos/kernel-tests/qemu/dyn-smoke.py
python3 repos/kernel-tests/qemu/bash-smoke.py
python3 repos/kernel-tests/qemu/pty-smoke.py
python3 repos/kernel-tests/qemu/ptyjob-smoke.py
python3 repos/kernel-tests/qemu/pthread-smoke.py
python3 repos/kernel-tests/qemu/virtio-smoke.py
python3 repos/kernel-tests/qemu/ext4-smoke.py
python3 repos/kernel-tests/qemu/ext4-rw-smoke.py
python3 repos/kernel-tests/qemu/partition-smoke.py
python3 repos/kernel-tests/qemu/overlay-smoke.py
cargo xtask screenshot
```

Desde este directorio, con una ESP concreta:

```bash
./boot-smoke.sh ../esp
INITRD_MODE=file ./boot-smoke.sh ../esp
./build-kbi.sh ../esp/EFI/BOOT/BOOTX64.EFI \
  ../userland/build/initramfs.cpio /tmp/kbi.efi
mkdir -p /tmp/kbi-esp/EFI/BOOT && cp /tmp/kbi.efi /tmp/kbi-esp/EFI/BOOT/BOOTX64.EFI
INITRD_MODE=embedded ./boot-smoke.sh /tmp/kbi-esp
bash matrix-smoke.sh ../esp
python3 compositor-smoke.py ../esp
python3 interactive-smoke.py ../esp
python3 ash-smoke.py ../esp
python3 signal-smoke.py ../esp
python3 poll-smoke.py ../esp
python3 preempt-smoke.py ../esp
python3 fpu-smoke.py ../esp
python3 high-smoke.py ../esp
python3 filemap-smoke.py ../esp
python3 fsmeta-smoke.py ../esp
python3 fsat-smoke.py ../esp
python3 xattrflock-smoke.py ../esp
python3 mknod-smoke.py ../esp
python3 dhcp-smoke.py ../esp
python3 net-smoke.py ../esp
python3 tcp-smoke.py ../esp
python3 e1000e-smoke.py ../esp
python3 tcp-server-smoke.py ../esp
python3 9p-smoke.py ../esp
python3 persist-smoke.py ../esp
python3 xpm-smoke.py ../esp
python3 xpm-net-smoke.py ../esp
python3 xpm-aur-smoke.py ../esp
python3 gpg-smoke.py ../esp
python3 tls-smoke.py ../esp
python3 job-smoke.py ../esp
python3 dyn-smoke.py ../esp
python3 bash-smoke.py ../esp
python3 pty-smoke.py ../esp
python3 ptyjob-smoke.py ../esp
python3 pthread-smoke.py ../esp
python3 virtio-smoke.py ../esp
python3 ext4-smoke.py ../esp
python3 ext4-rw-smoke.py ../esp
python3 partition-smoke.py ../esp
python3 overlay-smoke.py ../esp
```

## Variables

Comunes: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `TIMEOUT` (segundos, 60 por
defecto), `ACCEL` (`tcg` por defecto) y `SERIAL_LOG` (opcional; guarda la
consola cruda).

`boot-smoke.sh` añade `CPUS` (1 por defecto), `OVMF_VARS_TMP` e
`INITRD_MODE` (`embedded` o `file`; vacío por defecto), y usa `SERIAL_LOG` con
un valor por defecto propio. La matriz usa `KBI=1` por defecto para arrancar el KBI embebido y `KBI=0` para omitirlo. `smp-park-smoke.py` acepta
`CPUS` (4 por defecto, o lista `4,12,16`) y `MEMORY` (8G por defecto); `ps2-tui-smoke.py` acepta la ruta de la ISO (o `ISO`) y usa `MEMORY` (8G por defecto). `matrix-smoke.sh` añade `KVM`, `SMP`, `FBCON`, `DRM`,
`GPU`, `COMPOSITOR`, `INPUT`,
`VIRTIO`, `EXT4`, `EXT4RW`, `PARTITION`,
`OVERLAY`, `INTERACTIVE`, `ASH`, `SIGNAL`, `POLL`, `PREEMPT`, `FPU`, `HIGH`,
`FILEMAP`, `FSMETA`, `FSAT`, `XATTRFLOCK`, `MKNOD`, `DHCP`, `NET`, `TCP`,
`TCPSRV`, `NINEP`,
`PERSIST`, `XPM`, `XPMNET`, `XPMAUR`, `GPG`, `TLS`, `JOB`, `DYN`, `BASH`,
`PTY`, `PTYJOB`, `PTHREAD` y `SCREENSHOT`; cada uno se omite con `0`. `BASH`
es una variable especial de bash, así que el script recupera el valor exportado
desde `/proc/$$/environ`; para omitir el paso hay que pasarla en el entorno
(`BASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh`).
`job-smoke.py` no necesita fixtures opcionales: usa `/bin/job` y `/proc` ya
presentes en la imagen. `ptyjob-smoke.py` inspecciona el cpio y exige
`bin/ptyjob` y la closure de bash antes de arrancar.
`pthread-smoke.py` se omite en la matriz si no existe
`userland/build/pthread.elf` (sin `gcc`/`cc` o sin `cache/rootfs`).
`ext4-smoke.py` se omite solo si falta `mkfs.ext4` (o `python3` en la matriz).
`ext4-rw-smoke.py` se omite por la misma condición; si falta `userland/build/ext4rw.elf`
intenta ejecutar `userland/build.sh` y refresca `EFI/BOOT/initramfs.cpio` en la ESP
cuando el cpio es más nuevo. Los checks de host con `debugfs`/`e2fsck -fn` se
omiten si falta el binario correspondiente.
`partition-smoke.py` se omite si falta `sfdisk`, `sgdisk` o `mkfs.ext4` (o
`python3` en la matriz); usa un `TIMEOUT` por arranque (MBR y GPT) y, si se
define `SERIAL_LOG`, escribe ambos flujos en orden.
`overlay-smoke.py` se omite si falta `userland/build/busybox` (o `python3` en la
matriz) porque necesita `bb sh`; el applet `setfattr` es necesario para el
tramo de xattrs.
`fsmeta-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 90 s por
defecto si no se define `TIMEOUT` (la matriz le pasa su valor, 60 s por
defecto) y necesita el fixture busybox con los applets de metadatos; no se
omite si falta el fixture.
`fsat-smoke.py` y `xattrflock-smoke.py` aceptan las comunes más `SERIAL_LOG`
(opcional), usan 60 s por defecto y no necesitan busybox ni `cache/rootfs`:
`build.sh` empaqueta siempre `bin/fsat` y `bin/xattrflock`.
`mknod-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 60 s por
defecto y tampoco necesita busybox ni `cache/rootfs`: `build.sh` empaqueta
siempre `bin/mknod`.
`dhcp-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 90 s por
defecto (la matriz le pasa su `TIMEOUT`, 60 s por defecto) y no necesita
busybox ni `cache/rootfs`. `DHCP_EXPECT_IP` cambia la IP esperada (por defecto
`10.0.2.15`) y `DHCP_FALLBACK=1` arranca con `ipv4=off` para forzar el timeout
de la sonda y exigir `kernel: dhcp fallback static`; en ese modo la comprobación
de `resolv.conf` solo exige una línea `nameserver`.
`net-smoke.py`, `tcp-smoke.py` y `tcp-server-smoke.py` aceptan las comunes
más `SERIAL_LOG` (opcional), usan 90 s por defecto en el script (la matriz les
pasa su `TIMEOUT`, 60 s por defecto) y no necesitan busybox ni `cache/rootfs`:
`build.sh` empaqueta siempre `bin/net`, `bin/tcp` y `bin/tcp-server`. Los tres
requieren los puertos 45682/45679 libres en el host (45678 para UDP); si están ocupados,
fallan antes de arrancar QEMU. `tcp-server-smoke.py` además se omite en la
matriz si falta `userland/build/tcp-server.elf`.
`9p-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 90 s por
defecto en el script (la matriz le pasa su `TIMEOUT`, 60 s por defecto), no
necesita `mkfs` ni `cache/rootfs` y no hace preflight de busybox: `bb` y
`bb sh` son obligatorios y, sin `/bin/busybox`, falla. La fase RW se verifica
en el share del host tras cerrar QEMU.
`persist-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional; acumula los
dos arranques), aplica `TIMEOUT` por arranque (60 s por defecto), se omite si
falta el fixture busybox y falla si el fixture existe pero la imagen no lleva
`/bin/busybox`.
`xpm-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 240 s por
defecto (la matriz le pasa su `TIMEOUT`, 60 s por defecto), necesita busybox
(`bb sh`) y no hace preflight del bundle: si la imagen no lleva `/usr/opt/xpm`
o `/bin/busybox`, falla; la matriz omite el paso si falta
`cache/xpm/xpm-local`.
`xpm-net-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 240 s
por defecto (la matriz le pasa su `TIMEOUT`, 60 s por defecto), necesita
`cache/xpm/xpm-local`, busybox (`bb sh`) y el puerto HTTP 45680 libre;
sincroniza, busca e instala `xaudit-hello` por HTTP plano
(`sig_level`/`database_sig_level="never"`) y valida `XPM-NET-SYNC=0`,
`XPM-NET-SEARCH=0`, `XPM-NET-INSTALL=0`, `XPM-NET-BIN=0`, `XPM-NET-LINK=0`,
`XPM-NET-PAYLOAD=0`, `XPM-NET-DB=0` y `XPM-NET-SMOKE-DONE`, además de binario,
symlink, payload y base de datos local. Se omite si falta la cache o el fixture
busybox; si el puerto está ocupado, falla antes de arrancar QEMU.
`xpm-aur-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 240 s
por defecto (la matriz le pasa su `TIMEOUT`, 60 s por defecto), necesita
`cache/xpm/xpm-aur/bin/xpm-aur`, las bibliotecas de `cache/xpm/xpm-local/lib`
o `cache/xpm/bundle/lib` y busybox (`bb sh`), e inyecta el binario, las
bibliotecas que falten y `userland/xpm-aur.sh` en una ESP temporal. Se omite
con código 0 si falta el binario, las bibliotecas o el fixture busybox; si el
binario no arranca por un problema de loader/ABI, falla e imprime el tail
serial.
`gpg-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 180 s por
defecto (la matriz le pasa su `TIMEOUT`), necesita `gpg` del host, `ldd`,
`cache/rootfs/usr/bin/gpg` y busybox, y se omite con código 0 si falta alguno.
`tls-smoke.py` acepta las comunes más `SERIAL_LOG` (opcional), usa 180 s por
defecto, necesita `openssl` del host, busybox y el puerto 45681 libre, y se
omite con un motivo preciso cuando no hay cliente hermético. Si el handshake
falla en el guest, imprime el error de OpenSSL y el `SERIAL_LOG` conserva la
causa a nivel de syscall (por ejemplo `EAGAIN`/`ENOSYS`).
`interactive-smoke.py` añade `BUSYBOX` (`0` por defecto; `1` ejecuta la
secuencia busybox si existe el fixture).

## Artefactos

- `target/kernel-tests/boot-smoke-tcg.log` y `boot-smoke-kvm.log`.
- `target/kernel-tests/ovmf-vars-*.fd` (copias temporales de las variables).
- `/tmp/kernel-screenshot.ppm` y `/tmp/kernel-screenshot-serial.log` con
  `cargo xtask screenshot`.
- `userland/build/busybox` es el fixture opcional, no versionado.
- `userland/build/pthread.elf` es el fixture C opcional; solo existe si
  `build.sh` encontró `gcc`/`cc` y `cache/rootfs`.
- `xpm-net-smoke.py`, `xpm-aur-smoke.py`, `gpg-smoke.py` y `tls-smoke.py`
  trabajan sobre una copia temporal de la ESP en el directorio temporal del
  sistema y la borran al terminar; `esp/` no se modifica.

Para el detalle de comandos y marcadores, consulta el
[`README` del repo](../README.md), el índice
[`docs/tecnica.md`](../docs/tecnica.md) y el catálogo
[`docs/tecnica/03-smokes.md`](../docs/tecnica/03-smokes.md), con una subpágina
por tema:
[arranque y shell](../docs/tecnica/03-smokes/01-arranque-y-shell.md),
[gráficos](../docs/tecnica/03-smokes/02-graficos.md),
[almacenamiento y red](../docs/tecnica/03-smokes/03-almacenamiento-y-red.md) y
[ejecución y criterios](../docs/tecnica/03-smokes/04-ejecucion-y-criterios.md).

## F6 rootfs Arch

`f6-rootfs-smoke.py` monta `cache/f6/arch-rootfs.img` y prueba `chroot` + exec
de binarios dinámicos (`systemctl --version`, bash). `F6_SYSTEMD=1` arranca
`/usr/lib/systemd/systemd` como PID1 con el laboratorio de `cache/f6/`
(`container=docker`, cgroup2 pre-montado; el shim legado está desactivado por
defecto con `F6_SYSTEMD_SHIM=0`); el marcador por defecto es
`Startup finished in`. `F6_STRESS=1` ejecuta el estrés de librerías.

`F6_SYSTEMD_NOCONTAINER=1` mantiene los mismos pre-montajes y quita
`container=docker`, de modo que systemd corre como init de host (implica
`F6_SYSTEMD=1`). `F6_SYSTEMD_TERM` (por defecto `dumb`), `F6_SYSTEMD_SHIM`
(por defecto `0`; `1` activa el shim legado de sysconf) y `F6_SYSTEMD_XTGETTCAP`
(`auto`, `0` o `1`) ajustan el entorno. En los modos RAW/NOCONTAINER el smoke
responde por la entrada serie las consultas de terminal de systemd (XTGETTCAP
del nombre y CSI 18 del tamaño); sin la respuesta de tamaño, systemd se queda
en `terminal_fix_size()` porque el `ppoll` de espera no expira.

El modo sin contenedor llega a `Multi-User System` con `Detected virtualization
kvm` y el login serie (`serial-getty@ttyS0`, autologin root) da shell
interactiva en `/dev/ttyS0` (verificado con sonda 2026-12-14: `id -u=0` y
`F6-LOGIN-OK`); `dev-ttyS0.device`, udev, `prctl(PR_CAP_AMBIENT)`, `clone3` y la
API nueva de montaje están implementados y se validan con
`F6_SYSTEMD_SHIM=0`. `devtmpfs` implementa `set_owner`/`set_mode`;
`PR_GET_DUMPABLE`, `getpriority`/`setpriority`, `alarm`/`setitimer`, `vhangup`
y `keyctl` básico/no-op están implementados; solo queda opcional la
verificación de `NETLINK_AUDIT` y un smoke permanente de login.

## Aceptación libvirt real

`libvirt-live-smoke.py` es el smoke de aceptación de la ISO online en libvirt
real (no usa QEMU directo). Requiere `virsh` con acceso a `qemu:///system`,
OVMF 4m (`/usr/share/edk2/x64/OVMF_CODE.4m.fd` + `OVMF_VARS.4m.fd`),
`qemu-system-x86_64`, `qemu-img`, `mkfs.fat`/`mkfs.vfat`, `mcopy` y `script`
(util-linux), además de red libvirt `default`.

```bash
python3 repos/kernel-tests/qemu/libvirt-live-smoke.py \
  --iso out/kavrion-live-final69/kavrion-2026.12.20-x86_64.iso \
  --phase all --keep --workdir /tmp/kav-all --timeout-install 1500
```

Fases: `live` (arranque UEFI con Kavrion, ISO9660/SquashFS/loop/overlay,
marcadores de branding, `/proc/version`, nodos `/dev` y captura de pantalla),
`auto` (autoinstalación `core` por `cidata`, con `X_AUR_TOOLS=0`, hasta
`KAVRION_INSTALL_DONE` y comprobaciones de validación post-instalación) e
`installed` (arranque del disco solo, login `x`/`kavrion`, `/proc/version`
Kavrion y `os-release` X). `--phase auto` incluye `installed` al terminar y
`--phase all` encadena las tres. Crea dominios temporales con UUID propio, q35,
OVMF 4m + NVRAM privada, virtio-blk, virtio-gpu, virtio-rng, xHCI, CD SATA,
PS/2 y red virtio; no toca dominios ni UUID del usuario. Los artefactos quedan
en `--workdir` si se pasa `--keep` (o siempre en caso de fallo):
`*-serial.log`, `disk.qcow2`, XML de los dominios, `live-screen.ppm` y
`x-install.json`/`x-install.env`.

**Validación vigente (2026-12-25):** ISO
`out/kavrion-live-final69/kavrion-2026.12.20-x86_64.iso` (871.362.560 bytes,
SHA-256
`bb7c9166efcc76690623df12dda4ddad0a54dc50f8584d3664b7c623cb87e038`,
systemd 263-1), reproducible bit a bit con `out/kavrion-live-final70/`.
`--phase all` pasó `live`, `auto` (`core`, `X_AUR_TOOLS=0`) e `installed`;
evidencia en `.local/tmp/final69-all/`. `ps2-tui-smoke.py` recorre el
configurador completo con teclado PS/2/VGA hasta la confirmación de dualboot,
y `smp-park-smoke.py` valida 12 y 16 vCPU (`ap parked/online=11/11` y `15/15`). El `screendump` final del TUI y la captura live de libvirt son monocromos (sin bandas de color).

Validación histórica (2026-12-23): ISO final
`out/kavrion-live-final65/kavrion-2026.12.20-x86_64.iso` (870.498.304 bytes,
SHA-256
`616997ff3358909a37fbee90251b6f1ecc8ce667f5e96a9510e171d2924cb665`,
`SOURCE_DATE_EPOCH=1797724800`), reproducible bit a bit con el segundo build
`out/kavrion-live-final66/` (mismo SHA-256). `--phase all` pasó `live`, `auto`
(`core`, `X_AUR_TOOLS=0`) e `installed` en 13 min 25 s en la VM de 14 GiB/4
vCPU; la autoinstalación core quedó en ~12 min 20 s (frente a ~23-24 min antes) tras
amortiguar la extracción regular de `xpm` con `BufWriter` de 1 MiB, fijar
`parallel_downloads = 32` en el instalador y usar bins por tamaño en el heap del
kernel (`free-list-alloc`). El harness drena la salida serie del invitado tras
`shut off` antes de declarar ausente `KAVRION_INSTALL_DONE`, evitando falsos
negativos cuando `poweroff -f` cierra el chardev con bytes en vuelo.
Marcadores observados: `X (Kavrion): medium /dev/sr0`, `ISO9660 mounted`, `loop
attached /dev/loop0`, `SquashFS mounted`, `overlay ready`,
`Startup finished in 3.628s`, `kavrion-init: root mounted /dev/vda2
init=/usr/lib/systemd/systemd`, `KAVRION_INSTALL_DONE`, `post-install
validation passed`, login `x`/`kavrion`, `/proc/version`
`Kavrion version 0.1.0-kavrion (Kavrion) #1 Kavrion 0.1.0` y `os-release`
`NAME="X"`/`PRETTY_NAME="X"`/`ID=x`/`ID_LIKE=arch`; sin `Linux version`,
`target is busy` ni `warning: target filesystems busy`. Evidencia: logs
locales de validación (no versionados) con `live-serial.log`,
`autoinstall-serial.log`, `installed-serial.log` y `live-screen.ppm`. El E2E
interactivo full/Hyprland con `final65` instaló 623 paquetes oficiales, 6 bases
AUR y `xfetch`/`xtop`; el wrapper de 3 h agotó el tiempo en el último paso de
`x setup --user`, la finalización se completó manualmente y el disco instalado
arranca con KBI/systemd-boot y SDDM activo. El login gráfico Hyprland con
contraseña y con autologin funciona (Hyprland 0.57.2 + Quickshell; `hyprctl
version` responde). La limitación previa de `dbus-broker` de usuario quedó
resuelta en el kernel (`SCM_RIGHTS` compartido, `FIONREAD` de inotify,
notificación en `listen` y registro actualizado en `rename` de sockets Unix).
Quedan pendientes el release firmado de producción y la validación en hardware
físico UEFI/Secure Boot/TPM.
