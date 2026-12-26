# Ejecución

Comandos de uso de la matriz y de cada smoke. Las variables, el orden interno
de la matriz y los criterios de fallo están en
[`matriz-y-variables.md`](matriz-y-variables.md); los requisitos de
QEMU/OVMF, en [`../qemu/README.md`](../qemu/README.md).

## Comandos

```bash
# Desde el workspace
cargo xtask image
cargo xtask screenshot

# Matriz: TCG + KVM (si /dev/kvm) + KBI + KMA (opcional) + smp-park + fbcon +
# drm + gpu + compositor + input + xhci-input (opcional) + virtio + ext4 +
# ext4 rw + AML + nvme (opcional) + iommu/iommu-ir (opcional) + partition +
# overlay + interactivo + ash + signal + poll + preempt + fpu + high + filemap
# + fsmeta + fsat + xattrflock + mknod + dhcp + net + tcp + e1000e (opcional)
# + tcp-server + 9p + persist + xpm + xpm-net + xpm-aur + gpg + tls + job +
# dyn + bash + pty + ptyjob + pthread + screenshot
bash repos/kernel-tests/qemu/matrix-smoke.sh

# Solo el smoke, sin screenshot
SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Matriz focalizada con VT-d/IR, NVMe, xHCI, e1000e y AML
SMP=1 KMA=1 NVME=1 XHCI=1 E1000E=1 IOMMU=1 IOMMU_IR=1 AML=1 SCREENSHOT=0 \
  bash repos/kernel-tests/qemu/matrix-smoke.sh

# Smoke de arranque KBI embebido y KMA
./repos/kernel-tests/qemu/kbi-smoke.sh esp
python3 repos/kernel-tests/qemu/kma-smoke.py esp
python3 repos/kernel-tests/qemu/smp-park-smoke.py esp
python3 repos/kernel-tests/qemu/f6-rootfs-smoke.py esp

# Solo el smoke de la consola de framebuffer (F4.0 preview)
python3 repos/kernel-tests/qemu/fbcon-smoke.py

# DRM de memoria, virtio-gpu moderno, input y fallback xHCI
python3 repos/kernel-tests/qemu/drm-smoke.py esp
python3 repos/kernel-tests/qemu/gpu-smoke.py esp
python3 repos/kernel-tests/qemu/input-smoke.py esp
XHCI=1 python3 repos/kernel-tests/qemu/xhci-input-smoke.py esp
python3 repos/kernel-tests/qemu/ps2-tui-smoke.py out/kavrion-live-final69/kavrion-2026.12.20-x86_64.iso

# Solo el compositor F4.3 (kernel-gfx sobre dumb buffer + ADDFB2/SETCRTC/flip)
python3 repos/kernel-tests/qemu/compositor-smoke.py

# Solo el smoke virtio legacy (disco temporal de 1 MiB + virtio-rng)
python3 repos/kernel-tests/qemu/virtio-smoke.py

# Solo el smoke ext4 read-only (imagen real de 16 MiB con mkfs.ext4)
python3 repos/kernel-tests/qemu/ext4-smoke.py

# Solo el smoke ext4 read-write (fixture ext4rw + verificación con debugfs/e2fsck)
python3 repos/kernel-tests/qemu/ext4-rw-smoke.py

# Solo el smoke MBR/GPT de la primera partición (imágenes de 32 MiB sin loop)
python3 repos/kernel-tests/qemu/partition-smoke.py

# NVMe real (requiere mkfs.ext4 y QEMU con nvme) y AML/poweroff
python3 repos/kernel-tests/qemu/nvme-smoke.py esp
python3 repos/kernel-tests/qemu/aml-poweroff-smoke.py esp

# Solo el smoke de la demo overlay (lower, copy-up, whiteout, hard link, rename
# y xattrs; necesita busybox con setfattr)
python3 repos/kernel-tests/qemu/overlay-smoke.py

# Solo el smoke de metadatos locales F3.1-a (symlink, hard link, rename,
# chmod, chown y utimensat; necesita busybox con applets)
python3 repos/kernel-tests/qemu/fsmeta-smoke.py

# Solo el smoke de `*at` con dirfd real (F3.1-b)
python3 repos/kernel-tests/qemu/fsat-smoke.py

# Solo el smoke de xattrs y flock (F3.1-b)
python3 repos/kernel-tests/qemu/xattrflock-smoke.py

# Solo el smoke de mknod/FIFO (F3.1-c)
python3 repos/kernel-tests/qemu/mknod-smoke.py

# Solo el smoke DHCP del arranque (lease de QEMU user-mode y resolv.conf)
python3 repos/kernel-tests/qemu/dhcp-smoke.py

# Fallback estático forzado (sin DHCP; exige kernel: dhcp fallback static)
DHCP_FALLBACK=1 python3 repos/kernel-tests/qemu/dhcp-smoke.py

# Solo el smoke UDP (F3.2; socket, bind, sendto/recvfrom ping/pong; puerto
# 45678 libre en el host)
python3 repos/kernel-tests/qemu/net-smoke.py

# Solo el smoke TCP cliente (F3.2; connect, write/read ping/pong; puerto
# 45679 libre en el host)
python3 repos/kernel-tests/qemu/tcp-smoke.py

# Solo el fallback e1000e sin virtio-net (MAC/link/DHCP/resolv.conf + UDP)
python3 repos/kernel-tests/qemu/e1000e-smoke.py

# Solo el inventario ACPI/DMAR y VT-d (q35 con y sin -device intel-iommu)
python3 repos/kernel-tests/qemu/iommu-smoke.py esp
IOMMU=1 python3 repos/kernel-tests/qemu/iommu-ir-smoke.py esp

# Solo el smoke TCP servidor pasivo (bind/listen/accept y hostfwd; puerto
# 45682 libre en el host)
python3 repos/kernel-tests/qemu/tcp-server-smoke.py esp

# Solo el smoke 9p read-write (F3.3-b/F3.3-c; share host0 en /host)
python3 repos/kernel-tests/qemu/9p-smoke.py

# Solo el smoke de overlay persistente sobre 9p (F3.4; dos arranques, /persist)
python3 repos/kernel-tests/qemu/persist-smoke.py

# Solo el smoke de instalación local de xpm (F3.4; requiere cache/xpm/xpm-local)
python3 repos/kernel-tests/qemu/xpm-smoke.py

# Solo el smoke de sincronización/búsqueda/instalación HTTP de xpm (F3.2-a/b;
# requiere cache/xpm/xpm-local, busybox y el puerto 45680 libre)
python3 repos/kernel-tests/qemu/xpm-net-smoke.py esp

# xpm-aur tier 0, firmas GPG y TLS verificado (fixtures locales)
python3 repos/kernel-tests/qemu/xpm-aur-smoke.py esp
python3 repos/kernel-tests/qemu/gpg-smoke.py esp
python3 repos/kernel-tests/qemu/tls-smoke.py esp

# Laboratorio F6, Mesa/Wayland, Secure Boot/TPM y sandbox (manuales)
python3 repos/kernel-tests/qemu/f6-rootfs-smoke.py esp
python3 repos/kernel-tests/qemu/mesa-smoke.py esp
python3 repos/kernel-tests/qemu/wayland-smoke.py esp
python3 repos/kernel-tests/qemu/secureboot-smoke.py esp
python3 repos/kernel-tests/qemu/tpm-smoke.py esp
python3 repos/kernel-tests/qemu/sandbox-smoke.py esp

# Solo el smoke interactivo (espera el prompt y ejecuta comandos por serie)
python3 repos/kernel-tests/qemu/interactive-smoke.py

# Smoke interactivo con el fixture busybox y log serie completo
BUSYBOX=1 SERIAL_LOG=/tmp/kernel-interactive.log \
    python3 repos/kernel-tests/qemu/interactive-smoke.py

# Solo el smoke ash interactivo (se omite si falta el fixture busybox)
python3 repos/kernel-tests/qemu/ash-smoke.py

# Solo el smoke de señales y Ctrl-C (necesita busybox en la ESP)
python3 repos/kernel-tests/qemu/signal-smoke.py

# Solo el smoke de poll/epoll con bloqueo
python3 repos/kernel-tests/qemu/poll-smoke.py

# Solo el smoke de preempción por timer
python3 repos/kernel-tests/qemu/preempt-smoke.py

# Solo el smoke de estado FPU/SSE2 por tarea
python3 repos/kernel-tests/qemu/fpu-smoke.py

# Solo el smoke de la región alta de usuario (mmap/mprotect/munmap + SIGSEGV)
python3 repos/kernel-tests/qemu/high-smoke.py

# Solo el smoke de mmap file-backed (tmpfs + CpioFs y pins compartidos)
python3 repos/kernel-tests/qemu/filemap-smoke.py

# Solo el smoke de stop/continue (SIGSTOP/SIGCONT/WUNTRACED/WCONTINUED)
python3 repos/kernel-tests/qemu/job-smoke.py

# Solo el smoke dinámico (hello-dyn + ld.so; requiere el loader del Bloque 3)
python3 repos/kernel-tests/qemu/dyn-smoke.py

# Solo el smoke de bash/coreutils dinámicos (requiere el Bloque 4 integrado)
python3 repos/kernel-tests/qemu/bash-smoke.py

# Solo el smoke de PTY y bash -i (requiere el Bloque 6 integrado)
python3 repos/kernel-tests/qemu/pty-smoke.py

# Solo el smoke de job control sobre PTY (Ctrl-Z, jobs, bg, fg, kill)
python3 repos/kernel-tests/qemu/ptyjob-smoke.py

# Solo el smoke de pthread (requiere el Bloque 7 integrado)
python3 repos/kernel-tests/qemu/pthread-smoke.py

# Matriz sin pasos concretos (cada variable 0 omite el suyo; las que son 0
# por defecto, como XHCI/NVME/IOMMU/E1000E/KMA, se activan con 1)
FBCON=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
DRM=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
GPU=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
COMPOSITOR=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
INPUT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
VIRTIO=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
EXT4=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
EXT4RW=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
AML=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PARTITION=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
OVERLAY=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
INTERACTIVE=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
ASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
SIGNAL=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
POLL=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PREEMPT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
FPU=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
HIGH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
FILEMAP=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
FSMETA=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
FSAT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
XATTRFLOCK=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
MKNOD=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
DHCP=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
NET=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
TCP=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
TCPSRV=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
NINEP=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PERSIST=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
XPM=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
XPMNET=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
XPMAUR=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
GPG=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
TLS=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
JOB=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
DYN=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
BASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PTY=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PTYJOB=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PTHREAD=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Desde kernel-tests, con una ESP concreta
./qemu/boot-smoke.sh ../../esp
INITRD_MODE=file ./qemu/boot-smoke.sh ../../esp
./qemu/kbi-smoke.sh ../../esp
./qemu/build-kbi.sh ../../esp/EFI/BOOT/BOOTX64.EFI \
  userland/build/initramfs.cpio /tmp/kbi.efi
mkdir -p /tmp/kbi-esp/EFI/BOOT && cp /tmp/kbi.efi /tmp/kbi-esp/EFI/BOOT/BOOTX64.EFI
INITRD_MODE=embedded ./qemu/boot-smoke.sh /tmp/kbi-esp
bash qemu/matrix-smoke.sh ../../esp
python3 qemu/kma-smoke.py ../../esp
python3 qemu/smp-park-smoke.py ../../esp
python3 qemu/fbcon-smoke.py ../../esp
python3 qemu/drm-smoke.py ../../esp
python3 qemu/gpu-smoke.py ../../esp
python3 qemu/compositor-smoke.py ../../esp
python3 qemu/input-smoke.py ../../esp
XHCI=1 python3 qemu/xhci-input-smoke.py ../../esp
python3 qemu/ps2-tui-smoke.py ../../../out/kavrion-live-final69/kavrion-2026.12.20-x86_64.iso
python3 qemu/virtio-smoke.py ../../esp
python3 qemu/ext4-smoke.py ../../esp
python3 qemu/ext4-rw-smoke.py ../../esp
python3 qemu/aml-poweroff-smoke.py ../../esp
python3 qemu/nvme-smoke.py ../../esp
python3 qemu/iommu-smoke.py ../../esp
IOMMU=1 python3 qemu/iommu-ir-smoke.py ../../esp
python3 qemu/partition-smoke.py ../../esp
python3 qemu/overlay-smoke.py ../../esp
python3 qemu/interactive-smoke.py ../../esp
python3 qemu/ash-smoke.py ../../esp
python3 qemu/signal-smoke.py ../../esp
python3 qemu/poll-smoke.py ../../esp
python3 qemu/preempt-smoke.py ../../esp
python3 qemu/fpu-smoke.py ../../esp
python3 qemu/high-smoke.py ../../esp
python3 qemu/filemap-smoke.py ../../esp
python3 qemu/fsmeta-smoke.py ../../esp
python3 qemu/fsat-smoke.py ../../esp
python3 qemu/xattrflock-smoke.py ../../esp
python3 qemu/mknod-smoke.py ../../esp
python3 qemu/dhcp-smoke.py ../../esp
python3 qemu/net-smoke.py ../../esp
python3 qemu/tcp-smoke.py ../../esp
python3 qemu/e1000e-smoke.py ../../esp
python3 qemu/tcp-server-smoke.py ../../esp
python3 qemu/9p-smoke.py ../../esp
python3 qemu/persist-smoke.py ../../esp
python3 qemu/xpm-smoke.py ../../esp
python3 qemu/xpm-net-smoke.py ../../esp
python3 qemu/xpm-aur-smoke.py ../../esp
python3 qemu/gpg-smoke.py ../../esp
python3 qemu/tls-smoke.py ../../esp
python3 qemu/job-smoke.py ../../esp
python3 qemu/dyn-smoke.py ../../esp
python3 qemu/bash-smoke.py ../../esp
python3 qemu/pty-smoke.py ../../esp
python3 qemu/ptyjob-smoke.py ../../esp
python3 qemu/pthread-smoke.py ../../esp
python3 qemu/f6-rootfs-smoke.py ../../esp
python3 qemu/mesa-smoke.py ../../esp
python3 qemu/wayland-smoke.py ../../esp
python3 qemu/secureboot-smoke.py ../../esp
python3 qemu/tpm-smoke.py ../../esp
python3 qemu/sandbox-smoke.py ../../esp
```
