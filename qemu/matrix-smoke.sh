#!/usr/bin/env bash
# Matrix smoke for F0/L0: boot the staged ESP with TCG and, when /dev/kvm is
# available, with KVM. Then run the legacy virtio-blk smoke, the read-only ext4
# smoke, the MBR/GPT partition smoke, the overlay demo smoke and, optionally,
# the interactive/ash/signal/poll/preempt/fpu/high/filemap/dyn/bash/pty/pthread
# smokes.
# Optionally verify the framebuffer pixels with `cargo xtask screenshot`.
#
# Usage: matrix-smoke.sh [IMAGE]
#   IMAGE   ESP directory or raw disk image (default: <workspace>/esp)
#
# Env:
#   SCREENSHOT  (default 1; 0 skips cargo xtask screenshot)
#   FBCON       (default 1; 0 skips the framebuffer console smoke; it is also
#                skipped when python3 is missing or the image is not an ESP
#                directory)
#   DRM         (default 1; 0 skips the /dev/dri/card0 + dumb-buffer mmap
#                smoke; when python3 is missing it is skipped)
#   GPU         (default 1; 0 skips the modern virtio-gpu + DRM smoke; when
#                python3 is missing or QEMU lacks virtio-gpu-pci it is skipped)
#   COMPOSITOR  (default 1; 0 skips the F4.3 userland compositor presentation
#                smoke; when python3 is missing, the image is not an ESP,
#                QEMU lacks virtio-gpu-pci or the bin/compositor fixture is
#                missing, it is skipped with a message)
#   INPUT       (default 1; 0 skips the virtio-input/evdev keyboard smoke; when
#                python3 is missing, the image is not an ESP, or QEMU lacks
#                virtio-keyboard-pci it is skipped)
#   XHCI        (default 0; 1 runs the xHCI/usb-kbd fallback evdev smoke with
#                `-device qemu-xhci -device usb-kbd` and no virtio keyboard;
#                skipped when python3 is missing, the image is not an ESP, or
#                QEMU lacks qemu-xhci/usb-kbd. Off by default to keep the
#                matrix boot count stable.)
#   OVERLAY     (default 1; 0 skips the overlay demo smoke; it is also skipped
#                when python3 or the busybox fixture is missing)
#   INTERACTIVE (default 1; 0 skips the serial interactive smoke; when python3
#                is missing it is skipped unless INTERACTIVE=1 was set explicitly)
#   ASH         (default 1; 0 skips the interactive BusyBox ash smoke; it is
#                also skipped when userland/build/busybox is missing)
#   SIGNAL      (default 1; 0 skips the signal/Ctrl-C smoke; when python3 is
#                missing it is skipped)
#   POLL        (default 1; 0 skips the blocking poll/epoll smoke; when
#                python3 is missing it is skipped)
#   PREEMPT     (default 1; 0 skips the timer-preemption spin smoke; when
#                python3 is missing it is skipped)
#   FPU         (default 1; 0 skips the FPU/SSE2 state smoke; when python3 is
#                missing it is skipped)
#   HIGH        (default 1; 0 skips the high user region smoke; when python3
#                is missing it is skipped)
#   FILEMAP     (default 1; 0 skips the file-backed mmap/CpioFs smoke; when
#                python3 is missing it is skipped)
#   JOB         (default 1; 0 skips the SIGSTOP/SIGCONT/wait4 job-control
#                smoke; when python3 is missing it is skipped)
#   FSMETA      (default 1; 0 skips the tmpfs metadata/links smoke; when
#                python3 is missing it is skipped)
#   FSAT        (default 1; 0 skips the real-dirfd *at smoke; when python3
#                is missing it is skipped)
#   XATTRFLOCK  (default 1; 0 skips the xattr + flock smoke; when python3 is
#                missing it is skipped)
#   MKNOD       (default 1; 0 skips the mknod/FIFO smoke; when python3 is
#                missing it is skipped)
#   DHCP        (default 1; 0 skips the boot DHCP lease/fallback smoke; when
#                python3 is missing it is skipped)
#   NET         (default 1; 0 skips the UDP/virtio-net smoke; when python3 is
#                missing it is skipped)
#   TCP         (default 1; 0 skips the TCP client/virtio-net smoke; when
#                python3 is missing it is skipped)
#   E1000E      (default 0; 1 runs the e1000e-only DHCP/UDP smoke with
#                `-device e1000e` and no virtio-net; when python3 is missing
#                it is skipped. Off by default to keep the matrix boot count
#                stable.)
#   TCPSRV      (default 1; 0 skips the passive TCP server/hostfwd smoke; it
#                is also skipped when python3 or the tcp-server fixture is
#                missing)
#   NINEP       (default 1; 0 skips the virtio-9p read-write mount smoke; when
#                python3 is missing it is skipped)
#   XPM         (default 1; 0 skips the local xpm install smoke; when python3
#                or the cache/xpm bundle is missing it is skipped)
#   XPMNET      (default 1; 0 skips the HTTP xpm database sync/search smoke;
#                when python3, busybox or the cache/xpm bundle is missing it is
#                skipped)
#   XPMAUR      (default 1; 0 skips the dynamic xpm-aur binary smoke; when
#                python3, busybox or the cache/xpm/xpm-aur fixture is missing
#                it is skipped)
#   GPG         (default 1; 0 skips the GPG detached-signature verification
#                smoke; when python3, host gpg, cache/rootfs gpg, ldd or the
#                busybox fixture is missing it is skipped)
#   TLS         (default 1; 0 skips the verified-TLS smoke; when python3, host
#                openssl, busybox or a hermetic guest client (cache/rootfs
#                openssl/gnutls-cli/python or a C toolchain with OpenSSL
#                headers/libraries) is missing it is skipped)
#   PERSIST     (default 1; 0 skips the persistent 9p overlay reboot smoke; it
#                is also skipped when python3 or the busybox fixture is missing)
#   DYN         (default 1; 0 skips the dynamic hello-dyn/ld.so smoke; when
#                python3 is missing it is skipped; it fails on a kernel whose
#                loader does not handle PT_INTERP yet)
#   BASH        (default 1; 0 skips the dynamic bash/coreutils smoke; when
#                python3 is missing it is skipped; it fails when the image
#                lacks the bash closure or the kernel does not run dynamic
#                binaries yet). BASH is a special bash variable, so the
#                exported value is recovered from /proc/$$/environ.
#   PTY         (default 1; 0 skips the /dev/ptmx + bash -i smoke; when
#                python3 is missing it is skipped; it fails when the image
#                lacks the pty fixture or the bash closure, or when the kernel
#                does not expose /dev/ptmx, /dev/pts/N and the PTY ioctls)
#   PTYJOB      (default 1; 0 skips the bash job-control smoke over a PTY;
#                when python3 is missing it is skipped)
#   PTHREAD     (default 1; 0 skips the pthread create/join/mutex/cond smoke;
#                when python3 is missing it is skipped; when the fixture could
#                not be compiled (no gcc/cc or no cache/rootfs) it is skipped
#                with a warning; it fails when the image lacks
#                usr/bin/pthread/libc/ld.so, or when the kernel does not
#                implement CLONE_THREAD/CLONE_VM/futex yet)
#   VIRTIO      (default 1; 0 skips the legacy virtio-blk smoke; when python3
#                is missing it is skipped)
#   EXT4        (default 1; 0 skips the read-only ext4 smoke; it is also
#                skipped when python3 or mkfs.ext4 is missing)
#   EXT4RW      (default 1; 0 skips the read-write ext4 smoke; it is also
#                skipped when python3 or mkfs.ext4 is missing)
#   NVME        (default 0; 1 adds the NVMe controller read/write smoke; it is
#                also skipped when python3, mkfs.ext4 or QEMU's nvme device is
#                missing. Off by default to keep the matrix boot count stable.)
#   IOMMU       (default 0; 1 runs the ACPI inventory/DMAR smoke with
#                `-machine q35 -device intel-iommu` and a second boot without
#                the IOMMU; skipped when python3 is missing or QEMU has no
#                intel-iommu device. Off by default to keep the matrix boot
#                count stable.)
#   PARTITION   (default 1; 0 skips the MBR/GPT partition smoke; it is also
#                skipped when python3, sfdisk, sgdisk or mkfs.ext4 is missing)
#   SMP         (default 1; 0 skips the AP parking smokes: -smp 4 in TCG and
#                -smp 4,12,16 in KVM when available)
#   SMP_MEMORY  (default 8G; forwarded to smp-park-smoke.py)
#   KMA         (default 0; 1 runs the KMA-M0 demo module smoke after the TCG
#                boot; the kernel always loads the embedded fixture, this only
#                adds the serial assertions; with SMP=1 it boots with -smp 4)
#   KVM         (default 1; 0 skips KVM even if /dev/kvm exists)
#   TIMEOUT     (default 60; forwarded to boot-smoke.sh, fbcon-smoke.py,
#                virtio-smoke.py,
#                ext4-smoke.py, partition-smoke.py, overlay-smoke.py,
#                interactive-smoke.py, ash-smoke.py, signal-smoke.py,
#                poll-smoke.py, preempt-smoke.py, fpu-smoke.py, high-smoke.py,
#                filemap-smoke.py, fsmeta-smoke.py, fsat-smoke.py,
#                xattrflock-smoke.py, job-smoke.py, dyn-smoke.py,
#                bash-smoke.py, pty-smoke.py, ptyjob-smoke.py,
#                pthread-smoke.py, dhcp-smoke.py, xpm-smoke.py,
#                nvme-smoke.py, iommu-smoke.py, compositor-smoke.py,
#                gpu-smoke.py, xpm-net-smoke.py, xpm-aur-smoke.py,
#                gpg-smoke.py, tls-smoke.py, drm-smoke.py, input-smoke.py,
#                xhci-input-smoke.py and nvme-smoke.py; persist-smoke.py
#                applies it per boot)
#   QEMU        (default qemu-system-x86_64)
#   OVMF_CODE   (default Arch path in boot-smoke.sh)
#   OVMF_VARS   (default Arch path in boot-smoke.sh)
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
workspace_root="$(cd -- "$script_dir/../../.." && pwd)"
boot_smoke="$script_dir/boot-smoke.sh"
image="${1:-$workspace_root/esp}"

if [[ -n "${INTERACTIVE+x}" ]]; then
  interactive_explicit=1
else
  interactive_explicit=0
fi
INTERACTIVE="${INTERACTIVE:-1}"
ASH="${ASH:-1}"
OVERLAY="${OVERLAY:-1}"
SIGNAL="${SIGNAL:-1}"
POLL="${POLL:-1}"
PREEMPT="${PREEMPT:-1}"
FPU="${FPU:-1}"
HIGH="${HIGH:-1}"
FILEMAP="${FILEMAP:-1}"
JOB="${JOB:-1}"
FSMETA="${FSMETA:-1}"
FSAT="${FSAT:-1}"
XATTRFLOCK="${XATTRFLOCK:-1}"
MKNOD="${MKNOD:-1}"
DHCP="${DHCP:-1}"
NET="${NET:-1}"
TCP="${TCP:-1}"
E1000E="${E1000E:-0}"
TCPSRV="${TCPSRV:-1}"
NINEP="${NINEP:-1}"
XPM="${XPM:-1}"
XPMNET="${XPMNET:-1}"
XPMAUR="${XPMAUR:-1}"
GPG="${GPG:-1}"
TLS="${TLS:-1}"
PERSIST="${PERSIST:-1}"
DYN="${DYN:-1}"
PTY="${PTY:-1}"
PTYJOB="${PTYJOB:-1}"
PTHREAD="${PTHREAD:-1}"
# `BASH` is a special bash variable that holds the shell path, so a plain
# assignment would always see /usr/bin/bash. Recover the value the user
# exported from the original environment; default to 1 (run the smoke).
bash_toggle=1
if [[ -r "/proc/$$/environ" ]]; then
  bash_env="$(tr '\0' '\n' < "/proc/$$/environ" | sed -n 's/^BASH=//p' | tail -n 1)"
  if [[ -n "$bash_env" ]]; then
    bash_toggle="$bash_env"
  fi
fi
FBCON="${FBCON:-1}"
DRM="${DRM:-1}"
GPU="${GPU:-1}"
COMPOSITOR="${COMPOSITOR:-1}"
INPUT="${INPUT:-1}"
XHCI="${XHCI:-0}"
VIRTIO="${VIRTIO:-1}"
EXT4="${EXT4:-1}"
EXT4RW="${EXT4RW:-1}"
NVME="${NVME:-0}"
IOMMU="${IOMMU:-0}"
IOMMU_IR="${IOMMU_IR:-1}"
PARTITION="${PARTITION:-1}"
SMP="${SMP:-1}"
KMA="${KMA:-0}"
AML="${AML:-1}"
TIMEOUT="${TIMEOUT:-60}"

if [[ ! -f "$boot_smoke" ]]; then
  echo "matrix-smoke: missing boot-smoke.sh at $boot_smoke" >&2
  exit 1
fi

if [[ ! -e "$image" ]]; then
  echo "matrix-smoke: image not found: $image" >&2
  echo "matrix-smoke: run 'cargo xtask image' from $workspace_root first" >&2
  exit 1
fi

if [[ -d "$image" && ! -f "$image/EFI/BOOT/BOOTX64.EFI" ]]; then
  echo "matrix-smoke: ESP has no EFI/BOOT/BOOTX64.EFI: $image" >&2
  echo "matrix-smoke: run 'cargo xtask image' from $workspace_root first" >&2
  exit 1
fi

qemu_bin="${QEMU:-qemu-system-x86_64}"
if ! command -v "$qemu_bin" >/dev/null 2>&1; then
  echo "matrix-smoke: QEMU not found: $qemu_bin (install qemu or set QEMU)" >&2
  exit 1
fi

case "$INTERACTIVE" in
  0|1) ;;
  *)
    echo "matrix-smoke: invalid INTERACTIVE=$INTERACTIVE (use 0 or 1)" >&2
    exit 1
    ;;
esac

case "$FBCON" in
  0|1) ;;
  *)
    echo "matrix-smoke: invalid FBCON=$FBCON (use 0 or 1)" >&2
    exit 1
    ;;
esac

case "$DRM" in
  0|1) ;;
  *)
    echo "matrix-smoke: invalid DRM=$DRM (use 0 or 1)" >&2
    exit 1
    ;;
esac

case "$GPU" in
  0|1) ;;
  *)
    echo "matrix-smoke: invalid GPU=$GPU (use 0 or 1)" >&2
    exit 1
    ;;
esac

case "$COMPOSITOR" in
  0|1) ;;
  *)
    echo "matrix-smoke: invalid COMPOSITOR=$COMPOSITOR (use 0 or 1)" >&2
    exit 1
    ;;
esac

case "$INPUT" in
  0|1) ;;
  *)
    echo "matrix-smoke: invalid INPUT=$INPUT (use 0 or 1)" >&2
    exit 1
    ;;
esac

case "$NVME" in
  0|1) ;;
  *)
    echo "matrix-smoke: invalid NVME=$NVME (use 0 or 1)" >&2
    exit 1
    ;;
esac

case "$IOMMU" in
  0|1) ;;
  *)
    echo "matrix-smoke: invalid IOMMU=$IOMMU (use 0 or 1)" >&2
    exit 1
    ;;
esac

case "$IOMMU_IR" in
  0|1) ;;
  *)
    echo "matrix-smoke: invalid IOMMU_IR=$IOMMU_IR (use 0 or 1)" >&2
    exit 1
    ;;
esac

case "$XHCI" in
  0|1) ;;
  *)
    echo "matrix-smoke: invalid XHCI=$XHCI (use 0 or 1)" >&2
    exit 1
    ;;
esac

case "$E1000E" in
  0|1) ;;
  *)
    echo "matrix-smoke: invalid E1000E=$E1000E (use 0 or 1)" >&2
    exit 1
    ;;
esac

case "$SMP" in
  0|1) ;;
  *)
    echo "matrix-smoke: invalid SMP=$SMP (use 0 or 1)" >&2
    exit 1
    ;;
esac

case "$KMA" in
  0|1) ;;
  *)
    echo "matrix-smoke: invalid KMA=$KMA (use 0 or 1)" >&2
    exit 1
    ;;
esac

case "$AML" in
  0|1) ;;
  *)
    echo "matrix-smoke: invalid AML=$AML (use 0 or 1)" >&2
    exit 1
    ;;
esac

KBI="${KBI:-1}"
case "$KBI" in
  0|1) ;;
  *)
    echo "matrix-smoke: invalid KBI=$KBI (use 0 or 1)" >&2
    exit 1
    ;;
esac

log_dir="$workspace_root/target/kernel-tests"
mkdir -p "$log_dir"

run_boot() {
  local accel="$1"
  local log="$log_dir/boot-smoke-$accel.log"
  local vars="$log_dir/ovmf-vars-$accel.fd"

  echo "matrix-smoke: boot smoke with $accel"
  if ! ACCEL="$accel" SERIAL_LOG="$log" OVMF_VARS_TMP="$vars" \
    bash "$boot_smoke" "$image"; then
    echo "matrix-smoke: $accel boot smoke failed; serial log: $log" >&2
    return 1
  fi
  echo "matrix-smoke: $accel boot smoke OK"
}

run_smp() {
  local accel="$1"
  local cpus="${2:-4}"
  local log="$log_dir/smp-park-$accel.log"

  echo "matrix-smoke: smp-park smoke with $accel (-smp $cpus)"
  if ! ACCEL="$accel" CPUS="$cpus" MEMORY="${SMP_MEMORY:-8G}" TIMEOUT="$TIMEOUT" \
    SERIAL_LOG="$log" python3 "$script_dir/smp-park-smoke.py" "$image"; then
    echo "matrix-smoke: $accel smp-park smoke failed; serial log: $log" >&2
    return 1
  fi
  echo "matrix-smoke: $accel smp-park smoke OK"
}

run_kbi() {
  local accel="$1"
  local log="$log_dir/kbi-smoke-$accel.log"

  echo "matrix-smoke: KBI embedded-initramfs smoke with $accel"
  if ! ACCEL="$accel" TIMEOUT="$TIMEOUT" SERIAL_LOG="$log" \
    bash "$script_dir/kbi-smoke.sh" "$image"; then
    echo "matrix-smoke: $accel KBI smoke failed; serial log: $log" >&2
    return 1
  fi
  echo "matrix-smoke: $accel KBI smoke OK"
}

run_boot tcg

if [[ "$KBI" == "0" ]]; then
  echo "matrix-smoke: KBI smoke skipped (KBI=0)"
elif [[ ! -x "$script_dir/kbi-smoke.sh" ]]; then
  echo "matrix-smoke: missing kbi-smoke.sh at $script_dir" >&2
  exit 1
else
  run_kbi tcg
fi

if [[ "$KMA" == "0" ]]; then
  echo "matrix-smoke: kma smoke skipped (KMA=0)"
elif ! command -v python3 >/dev/null 2>&1; then
  echo "matrix-smoke: kma smoke skipped (python3 not found)"
elif [[ ! -d "$image" ]]; then
  echo "matrix-smoke: kma smoke skipped (requires an ESP directory)"
elif [[ ! -f "$script_dir/kma-smoke.py" ]]; then
  echo "matrix-smoke: missing kma-smoke.py at $script_dir" >&2
  exit 1
else
  kma_cpus=1
  if [[ "$SMP" == "1" ]]; then
    kma_cpus=4
  fi
  echo "matrix-smoke: kma smoke with tcg -smp $kma_cpus"
  if ! ACCEL=tcg CPUS="$kma_cpus" TIMEOUT="$TIMEOUT" SERIAL_LOG="$log_dir/kma-smoke.log" \
    python3 "$script_dir/kma-smoke.py" "$image"; then
    echo "matrix-smoke: kma smoke failed; serial log: $log_dir/kma-smoke.log" >&2
    exit 1
  fi
  echo "matrix-smoke: kma smoke OK"
fi

if [[ "$SMP" == "0" ]]; then
  echo "matrix-smoke: smp-park smoke skipped (SMP=0)"
elif ! command -v python3 >/dev/null 2>&1; then
  echo "matrix-smoke: smp-park smoke skipped (python3 not found)"
elif [[ ! -d "$image" ]]; then
  echo "matrix-smoke: smp-park smoke skipped (requires an ESP directory)"
elif [[ ! -f "$script_dir/smp-park-smoke.py" ]]; then
  echo "matrix-smoke: missing smp-park-smoke.py at $script_dir" >&2
  exit 1
else
  run_smp tcg 4
fi

if [[ "${KVM:-1}" == "0" ]]; then
  echo "matrix-smoke: KVM skipped (KVM=0)"
elif [[ ! -e /dev/kvm ]]; then
  echo "matrix-smoke: KVM skipped (/dev/kvm not found)"
else
  if [[ ! -r /dev/kvm || ! -w /dev/kvm ]]; then
    echo "matrix-smoke: /dev/kvm exists but is not readable/writable" >&2
    echo "matrix-smoke: fix permissions or run with KVM=0" >&2
    exit 1
  fi
  run_boot kvm
  if [[ "$SMP" == "1" ]] && command -v python3 >/dev/null 2>&1 && [[ -d "$image" ]] \
    && [[ -f "$script_dir/smp-park-smoke.py" ]]; then
    run_smp kvm "4,12,16"
  fi
fi

if [[ "$FBCON" == "0" ]]; then
  echo "matrix-smoke: fbcon smoke skipped (FBCON=0)"
else
  fbcon_smoke="$script_dir/fbcon-smoke.py"
  if [[ ! -f "$fbcon_smoke" ]]; then
    echo "matrix-smoke: missing fbcon-smoke.py at $fbcon_smoke" >&2
    exit 1
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: fbcon smoke skipped (python3 not found)"
  elif [[ ! -d "$image" ]]; then
    echo "matrix-smoke: fbcon smoke skipped (requires an ESP directory)"
  else
    echo "matrix-smoke: fbcon smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" SERIAL_LOG="$log_dir/fbcon-smoke.log" \
      python3 "$fbcon_smoke" "$image"; then
      echo "matrix-smoke: fbcon smoke failed; serial log: $log_dir/fbcon-smoke.log" >&2
      exit 1
    fi
    echo "matrix-smoke: fbcon smoke OK"
  fi
fi

if [[ "$DRM" == "0" ]]; then
  echo "matrix-smoke: drm smoke skipped (DRM=0)"
else
  drm_smoke="$script_dir/drm-smoke.py"
  if [[ ! -f "$drm_smoke" ]]; then
    echo "matrix-smoke: missing drm-smoke.py at $drm_smoke" >&2
    exit 1
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: drm smoke skipped (python3 not found)"
  elif [[ ! -d "$image" ]]; then
    echo "matrix-smoke: drm smoke skipped (requires an ESP directory)"
  else
    echo "matrix-smoke: drm smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" SERIAL_LOG="$log_dir/drm-smoke.log" \
      python3 "$drm_smoke" "$image"; then
      echo "matrix-smoke: drm smoke failed; serial log: $log_dir/drm-smoke.log" >&2
      exit 1
    fi
    echo "matrix-smoke: drm smoke OK"
  fi
fi

if [[ "$GPU" == "0" ]]; then
  echo "matrix-smoke: gpu smoke skipped (GPU=0)"
else
  gpu_smoke="$script_dir/gpu-smoke.py"
  if [[ ! -f "$gpu_smoke" ]]; then
    echo "matrix-smoke: missing gpu-smoke.py at $gpu_smoke" >&2
    exit 1
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: gpu smoke skipped (python3 not found)"
  elif [[ ! -d "$image" ]]; then
    echo "matrix-smoke: gpu smoke skipped (requires an ESP directory)"
  else
    echo "matrix-smoke: gpu smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" SERIAL_LOG="$log_dir/gpu-smoke.log" \
      python3 "$gpu_smoke" "$image"; then
      echo "matrix-smoke: gpu smoke failed; serial log: $log_dir/gpu-smoke.log" >&2
      exit 1
    fi
    echo "matrix-smoke: gpu smoke OK"
  fi
fi

if [[ "$COMPOSITOR" == "0" ]]; then
  echo "matrix-smoke: compositor smoke skipped (COMPOSITOR=0)"
else
  compositor_smoke="$script_dir/compositor-smoke.py"
  if [[ ! -f "$compositor_smoke" ]]; then
    echo "matrix-smoke: missing compositor-smoke.py at $compositor_smoke" >&2
    exit 1
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: compositor smoke skipped (python3 not found)"
  elif [[ ! -d "$image" ]]; then
    echo "matrix-smoke: compositor smoke skipped (requires an ESP directory)"
  else
    echo "matrix-smoke: compositor smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" SERIAL_LOG="$log_dir/compositor-smoke.log" \
      python3 "$compositor_smoke" "$image"; then
      echo "matrix-smoke: compositor smoke failed; serial log: $log_dir/compositor-smoke.log" >&2
      exit 1
    fi
    echo "matrix-smoke: compositor smoke OK"
  fi
fi

if [[ "$INPUT" == "0" ]]; then
  echo "matrix-smoke: input smoke skipped (INPUT=0)"
else
  input_smoke="$script_dir/input-smoke.py"
  if [[ ! -f "$input_smoke" ]]; then
    echo "matrix-smoke: missing input-smoke.py at $input_smoke" >&2
    exit 1
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: input smoke skipped (python3 not found)"
  elif [[ ! -d "$image" ]]; then
    echo "matrix-smoke: input smoke skipped (requires an ESP directory)"
  else
    echo "matrix-smoke: input smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" SERIAL_LOG="$log_dir/input-smoke.log" \
      python3 "$input_smoke" "$image"; then
      echo "matrix-smoke: input smoke failed; serial log: $log_dir/input-smoke.log" >&2
      exit 1
    fi
    echo "matrix-smoke: input smoke OK"
  fi
fi

if [[ "$XHCI" == "0" ]]; then
  echo "matrix-smoke: xhci input smoke skipped (XHCI=0)"
else
  xhci_smoke="$script_dir/xhci-input-smoke.py"
  if [[ ! -f "$xhci_smoke" ]]; then
    echo "matrix-smoke: missing xhci-input-smoke.py at $xhci_smoke" >&2
    exit 1
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: xhci input smoke skipped (python3 not found)"
  elif [[ ! -d "$image" ]]; then
    echo "matrix-smoke: xhci input smoke skipped (requires an ESP directory)"
  else
    echo "matrix-smoke: xhci input smoke with tcg"
    if ! XHCI=1 ACCEL=tcg TIMEOUT="$TIMEOUT" SERIAL_LOG="$log_dir/xhci-input-smoke.log" \
      python3 "$xhci_smoke" "$image"; then
      echo "matrix-smoke: xhci input smoke failed; serial log: $log_dir/xhci-input-smoke.log" >&2
      exit 1
    fi
    echo "matrix-smoke: xhci input smoke OK"
  fi
fi

if [[ "$VIRTIO" == "0" ]]; then
  echo "matrix-smoke: virtio smoke skipped (VIRTIO=0)"
else
  virtio_smoke="$script_dir/virtio-smoke.py"
  if [[ ! -f "$virtio_smoke" ]]; then
    echo "matrix-smoke: missing virtio-smoke.py at $virtio_smoke" >&2
    exit 1
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: virtio smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: virtio smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$virtio_smoke" "$image"; then
      echo "matrix-smoke: virtio smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: virtio smoke OK"
  fi
fi

if [[ "$EXT4" == "0" ]]; then
  echo "matrix-smoke: ext4 smoke skipped (EXT4=0)"
else
  ext4_smoke="$script_dir/ext4-smoke.py"
  if [[ ! -f "$ext4_smoke" ]]; then
    echo "matrix-smoke: missing ext4-smoke.py at $ext4_smoke" >&2
    exit 1
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: ext4 smoke skipped (python3 not found)"
  elif ! command -v mkfs.ext4 >/dev/null 2>&1; then
    echo "matrix-smoke: ext4 smoke skipped (mkfs.ext4 not found)"
  else
    echo "matrix-smoke: ext4 smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$ext4_smoke" "$image"; then
      echo "matrix-smoke: ext4 smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: ext4 smoke OK"
  fi
fi

if [[ "$EXT4RW" == "0" ]]; then
  echo "matrix-smoke: ext4 rw smoke skipped (EXT4RW=0)"
else
  ext4_rw_smoke="$script_dir/ext4-rw-smoke.py"
  if [[ ! -f "$ext4_rw_smoke" ]]; then
    echo "matrix-smoke: missing ext4-rw-smoke.py at $ext4_rw_smoke" >&2
    exit 1
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: ext4 rw smoke skipped (python3 not found)"
  elif ! command -v mkfs.ext4 >/dev/null 2>&1; then
    echo "matrix-smoke: ext4 rw smoke skipped (mkfs.ext4 not found)"
  else
    echo "matrix-smoke: ext4 rw smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$ext4_rw_smoke" "$image"; then
      echo "matrix-smoke: ext4 rw smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: ext4 rw smoke OK"
  fi
fi

if [[ "$AML" == "0" ]]; then
  echo "matrix-smoke: aml poweroff smoke skipped (AML=0)"
else
  aml_smoke="$script_dir/aml-poweroff-smoke.py"
  if [[ ! -f "$aml_smoke" ]]; then
    echo "matrix-smoke: missing aml-poweroff-smoke.py at $aml_smoke" >&2
    exit 1
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: aml poweroff smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: aml poweroff smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" SERIAL_LOG="$log_dir/aml-poweroff-smoke.log" \
      python3 "$aml_smoke" "$image"; then
      echo "matrix-smoke: aml poweroff smoke failed; serial log: $log_dir/aml-poweroff-smoke.log" >&2
      exit 1
    fi
    echo "matrix-smoke: aml poweroff smoke OK"
  fi
fi

if [[ "$NVME" == "0" ]]; then
  echo "matrix-smoke: nvme smoke skipped (NVME=0)"
else
  nvme_smoke="$script_dir/nvme-smoke.py"
  if [[ ! -f "$nvme_smoke" ]]; then
    echo "matrix-smoke: missing nvme-smoke.py at $nvme_smoke" >&2
    exit 1
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: nvme smoke skipped (python3 not found)"
  elif ! command -v mkfs.ext4 >/dev/null 2>&1; then
    echo "matrix-smoke: nvme smoke skipped (mkfs.ext4 not found)"
  elif ! "$qemu_bin" -device help 2>/dev/null | grep -q 'name "nvme"'; then
    echo "matrix-smoke: nvme smoke skipped (QEMU has no nvme device)"
  else
    echo "matrix-smoke: nvme smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" SERIAL_LOG="$log_dir/nvme-smoke.log" \
      python3 "$nvme_smoke" "$image"; then
      echo "matrix-smoke: nvme smoke failed; serial log: $log_dir/nvme-smoke.log" >&2
      exit 1
    fi
    echo "matrix-smoke: nvme smoke OK"
  fi
fi

if [[ "$IOMMU" == "0" ]]; then
  echo "matrix-smoke: iommu smoke skipped (IOMMU=0)"
else
  iommu_smoke="$script_dir/iommu-smoke.py"
  if [[ ! -f "$iommu_smoke" ]]; then
    echo "matrix-smoke: missing iommu-smoke.py at $iommu_smoke" >&2
    exit 1
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: iommu smoke skipped (python3 not found)"
  elif ! "$qemu_bin" -device help 2>/dev/null | grep -q 'name "intel-iommu"'; then
    echo "matrix-smoke: iommu smoke skipped (QEMU has no intel-iommu device)"
  else
    echo "matrix-smoke: iommu smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" SERIAL_LOG="$log_dir/iommu-smoke.log" \
      python3 "$iommu_smoke" "$image"; then
      echo "matrix-smoke: iommu smoke failed; serial log: $log_dir/iommu-smoke.log (and .noiommu)" >&2
      exit 1
    fi
    echo "matrix-smoke: iommu smoke OK"
  fi
fi

if [[ "$NVME" == "1" && "$IOMMU" == "1" ]]; then
  nvme_smoke="$script_dir/nvme-smoke.py"
  if command -v python3 >/dev/null 2>&1 && command -v mkfs.ext4 >/dev/null 2>&1 \
    && "$qemu_bin" -device help 2>/dev/null | grep -q 'name "intel-iommu"'; then
    echo "matrix-smoke: nvme+iommu smoke with tcg"
    if ! IOMMU_DEV=1 ACCEL=tcg TIMEOUT="$TIMEOUT" SERIAL_LOG="$log_dir/nvme-iommu-smoke.log" \
      python3 "$nvme_smoke" "$image"; then
      echo "matrix-smoke: nvme+iommu smoke failed; serial log: $log_dir/nvme-iommu-smoke.log" >&2
      exit 1
    fi
    echo "matrix-smoke: nvme+iommu smoke OK"
  else
    echo "matrix-smoke: nvme+iommu smoke skipped (missing tools/device)"
  fi
fi

if [[ "$IOMMU" == "1" && "$IOMMU_IR" == "1" ]]; then
  iommu_ir_smoke="$script_dir/iommu-ir-smoke.py"
  if [[ ! -f "$iommu_ir_smoke" ]]; then
    echo "matrix-smoke: missing iommu-ir-smoke.py at $iommu_ir_smoke" >&2
    exit 1
  fi
  if command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: iommu interrupt-remapping smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" SERIAL_LOG="$log_dir/iommu-ir-smoke.log" \
      python3 "$iommu_ir_smoke" "$image"; then
      echo "matrix-smoke: iommu ir smoke failed; serial log: $log_dir/iommu-ir-smoke.log" >&2
      exit 1
    fi
    echo "matrix-smoke: iommu ir smoke OK"
  else
    echo "matrix-smoke: iommu ir smoke skipped (python3 not found)"
  fi
fi

if [[ "$PARTITION" == "0" ]]; then
  echo "matrix-smoke: partition smoke skipped (PARTITION=0)"
else
  partition_smoke="$script_dir/partition-smoke.py"
  if [[ ! -f "$partition_smoke" ]]; then
    echo "matrix-smoke: missing partition-smoke.py at $partition_smoke" >&2
    exit 1
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: partition smoke skipped (python3 not found)"
  elif ! command -v sfdisk >/dev/null 2>&1; then
    echo "matrix-smoke: partition smoke skipped (sfdisk not found)"
  elif ! command -v sgdisk >/dev/null 2>&1; then
    echo "matrix-smoke: partition smoke skipped (sgdisk not found)"
  elif ! command -v mkfs.ext4 >/dev/null 2>&1; then
    echo "matrix-smoke: partition smoke skipped (mkfs.ext4 not found)"
  else
    echo "matrix-smoke: partition smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$partition_smoke" "$image"; then
      echo "matrix-smoke: partition smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: partition smoke OK"
  fi
fi

if [[ "$OVERLAY" == "0" ]]; then
  echo "matrix-smoke: overlay smoke skipped (OVERLAY=0)"
else
  overlay_smoke="$script_dir/overlay-smoke.py"
  busybox_fixture="$script_dir/../userland/build/busybox"
  if [[ ! -f "$busybox_fixture" ]]; then
    echo "matrix-smoke: overlay smoke skipped (busybox fixture missing: $busybox_fixture)"
  elif [[ ! -f "$overlay_smoke" ]]; then
    echo "matrix-smoke: missing overlay-smoke.py at $overlay_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: overlay smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: overlay smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$overlay_smoke" "$image"; then
      echo "matrix-smoke: overlay smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: overlay smoke OK"
  fi
fi

if [[ "$INTERACTIVE" == "0" ]]; then
  echo "matrix-smoke: interactive smoke skipped (INTERACTIVE=0)"
else
  interactive_smoke="$script_dir/interactive-smoke.py"
  if [[ ! -f "$interactive_smoke" ]]; then
    echo "matrix-smoke: missing interactive-smoke.py at $interactive_smoke" >&2
    exit 1
  fi
  if ! command -v python3 >/dev/null 2>&1; then
    if [[ "$interactive_explicit" == "1" ]]; then
      echo "matrix-smoke: python3 not found (required by explicit INTERACTIVE=1)" >&2
      exit 1
    fi
    echo "matrix-smoke: interactive smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: interactive smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$interactive_smoke" "$image"; then
      echo "matrix-smoke: interactive smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: interactive smoke OK"
  fi
fi

if [[ "$ASH" == "0" ]]; then
  echo "matrix-smoke: ash smoke skipped (ASH=0)"
else
  ash_smoke="$script_dir/ash-smoke.py"
  busybox_fixture="$script_dir/../userland/build/busybox"
  if [[ ! -f "$busybox_fixture" ]]; then
    echo "matrix-smoke: ash smoke skipped (busybox fixture missing: $busybox_fixture)"
  elif [[ ! -f "$ash_smoke" ]]; then
    echo "matrix-smoke: missing ash-smoke.py at $ash_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: ash smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: ash smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$ash_smoke" "$image"; then
      echo "matrix-smoke: ash smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: ash smoke OK"
  fi
fi

if [[ "$SIGNAL" == "0" ]]; then
  echo "matrix-smoke: signal smoke skipped (SIGNAL=0)"
else
  signal_smoke="$script_dir/signal-smoke.py"
  if [[ ! -f "$signal_smoke" ]]; then
    echo "matrix-smoke: missing signal-smoke.py at $signal_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: signal smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: signal smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$signal_smoke" "$image"; then
      echo "matrix-smoke: signal smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: signal smoke OK"
  fi
fi

if [[ "$POLL" == "0" ]]; then
  echo "matrix-smoke: poll smoke skipped (POLL=0)"
else
  poll_smoke="$script_dir/poll-smoke.py"
  if [[ ! -f "$poll_smoke" ]]; then
    echo "matrix-smoke: missing poll-smoke.py at $poll_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: poll smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: poll smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$poll_smoke" "$image"; then
      echo "matrix-smoke: poll smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: poll smoke OK"
  fi
fi

if [[ "$PREEMPT" == "0" ]]; then
  echo "matrix-smoke: preempt smoke skipped (PREEMPT=0)"
else
  preempt_smoke="$script_dir/preempt-smoke.py"
  if [[ ! -f "$preempt_smoke" ]]; then
    echo "matrix-smoke: missing preempt-smoke.py at $preempt_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: preempt smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: preempt smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$preempt_smoke" "$image"; then
      echo "matrix-smoke: preempt smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: preempt smoke OK"
  fi
fi

if [[ "$FPU" == "0" ]]; then
  echo "matrix-smoke: fpu smoke skipped (FPU=0)"
else
  fpu_smoke="$script_dir/fpu-smoke.py"
  if [[ ! -f "$fpu_smoke" ]]; then
    echo "matrix-smoke: missing fpu-smoke.py at $fpu_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: fpu smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: fpu smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$fpu_smoke" "$image"; then
      echo "matrix-smoke: fpu smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: fpu smoke OK"
  fi
fi

if [[ "$HIGH" == "0" ]]; then
  echo "matrix-smoke: high smoke skipped (HIGH=0)"
else
  high_smoke="$script_dir/high-smoke.py"
  if [[ ! -f "$high_smoke" ]]; then
    echo "matrix-smoke: missing high-smoke.py at $high_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: high smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: high smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$high_smoke" "$image"; then
      echo "matrix-smoke: high smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: high smoke OK"
  fi
fi

if [[ "$FILEMAP" == "0" ]]; then
  echo "matrix-smoke: filemap smoke skipped (FILEMAP=0)"
else
  filemap_smoke="$script_dir/filemap-smoke.py"
  if [[ ! -f "$filemap_smoke" ]]; then
    echo "matrix-smoke: missing filemap-smoke.py at $filemap_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: filemap smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: filemap smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$filemap_smoke" "$image"; then
      echo "matrix-smoke: filemap smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: filemap smoke OK"
  fi
fi

if [[ "$FSMETA" == "0" ]]; then
  echo "matrix-smoke: fsmeta smoke skipped (FSMETA=0)"
else
  fsmeta_smoke="$script_dir/fsmeta-smoke.py"
  if [[ ! -f "$fsmeta_smoke" ]]; then
    echo "matrix-smoke: missing fsmeta-smoke.py at $fsmeta_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: fsmeta smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: fsmeta smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$fsmeta_smoke" "$image"; then
      echo "matrix-smoke: fsmeta smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: fsmeta smoke OK"
  fi
fi

if [[ "$FSAT" == "0" ]]; then
  echo "matrix-smoke: fsat smoke skipped (FSAT=0)"
else
  fsat_smoke="$script_dir/fsat-smoke.py"
  if [[ ! -f "$fsat_smoke" ]]; then
    echo "matrix-smoke: missing fsat-smoke.py at $fsat_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: fsat smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: fsat smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$fsat_smoke" "$image"; then
      echo "matrix-smoke: fsat smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: fsat smoke OK"
  fi
fi

if [[ "$XATTRFLOCK" == "0" ]]; then
  echo "matrix-smoke: xattrflock smoke skipped (XATTRFLOCK=0)"
else
  xattrflock_smoke="$script_dir/xattrflock-smoke.py"
  if [[ ! -f "$xattrflock_smoke" ]]; then
    echo "matrix-smoke: missing xattrflock-smoke.py at $xattrflock_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: xattrflock smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: xattrflock smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$xattrflock_smoke" "$image"; then
      echo "matrix-smoke: xattrflock smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: xattrflock smoke OK"
  fi
fi

if [[ "$MKNOD" == "0" ]]; then
  echo "matrix-smoke: mknod smoke skipped (MKNOD=0)"
else
  mknod_smoke="$script_dir/mknod-smoke.py"
  if [[ ! -f "$mknod_smoke" ]]; then
    echo "matrix-smoke: missing mknod-smoke.py at $mknod_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: mknod smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: mknod smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$mknod_smoke" "$image"; then
      echo "matrix-smoke: mknod smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: mknod smoke OK"
  fi
fi

if [[ "$DHCP" == "0" ]]; then
  echo "matrix-smoke: dhcp smoke skipped (DHCP=0)"
else
  dhcp_smoke="$script_dir/dhcp-smoke.py"
  if [[ ! -f "$dhcp_smoke" ]]; then
    echo "matrix-smoke: missing dhcp-smoke.py at $dhcp_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: dhcp smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: dhcp smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$dhcp_smoke" "$image"; then
      echo "matrix-smoke: dhcp smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: dhcp smoke OK"
  fi
fi

if [[ "$NET" == "0" ]]; then
  echo "matrix-smoke: net smoke skipped (NET=0)"
else
  net_smoke="$script_dir/net-smoke.py"
  if [[ ! -f "$net_smoke" ]]; then
    echo "matrix-smoke: missing net-smoke.py at $net_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: net smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: net smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$net_smoke" "$image"; then
      echo "matrix-smoke: net smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: net smoke OK"
  fi
fi

if [[ "$TCP" == "0" ]]; then
  echo "matrix-smoke: tcp smoke skipped (TCP=0)"
else
  tcp_smoke="$script_dir/tcp-smoke.py"
  if [[ ! -f "$tcp_smoke" ]]; then
    echo "matrix-smoke: missing tcp-smoke.py at $tcp_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: tcp smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: tcp smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$tcp_smoke" "$image"; then
      echo "matrix-smoke: tcp smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: tcp smoke OK"
  fi
fi

if [[ "$E1000E" == "0" ]]; then
  echo "matrix-smoke: e1000e smoke skipped (E1000E=0)"
else
  e1000e_smoke="$script_dir/e1000e-smoke.py"
  if [[ ! -f "$e1000e_smoke" ]]; then
    echo "matrix-smoke: missing e1000e-smoke.py at $e1000e_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: e1000e smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: e1000e smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$e1000e_smoke" "$image"; then
      echo "matrix-smoke: e1000e smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: e1000e smoke OK"
  fi
fi

if [[ "$TCPSRV" == "0" ]]; then
  echo "matrix-smoke: tcp-server smoke skipped (TCPSRV=0)"
else
  tcpsrv_smoke="$script_dir/tcp-server-smoke.py"
  tcpsrv_fixture="$script_dir/../userland/build/tcp-server.elf"
  if [[ ! -f "$tcpsrv_fixture" ]]; then
    echo "matrix-smoke: tcp-server smoke skipped (tcp-server fixture missing: $tcpsrv_fixture; rebuild it with userland/build.sh)"
  elif [[ ! -f "$tcpsrv_smoke" ]]; then
    echo "matrix-smoke: missing tcp-server-smoke.py at $tcpsrv_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: tcp-server smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: tcp-server smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$tcpsrv_smoke" "$image"; then
      echo "matrix-smoke: tcp-server smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: tcp-server smoke OK"
  fi
fi

if [[ "$NINEP" == "0" ]]; then
  echo "matrix-smoke: 9p smoke skipped (NINEP=0)"
else
  ninep_smoke="$script_dir/9p-smoke.py"
  if [[ ! -f "$ninep_smoke" ]]; then
    echo "matrix-smoke: missing 9p-smoke.py at $ninep_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: 9p smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: 9p smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$ninep_smoke" "$image"; then
      echo "matrix-smoke: 9p smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: 9p smoke OK"
  fi
fi

if [[ "$PERSIST" == "0" ]]; then
  echo "matrix-smoke: persist smoke skipped (PERSIST=0)"
else
  persist_smoke="$script_dir/persist-smoke.py"
  busybox_fixture="$script_dir/../userland/build/busybox"
  if [[ ! -f "$busybox_fixture" ]]; then
    echo "matrix-smoke: persist smoke skipped (busybox fixture missing: $busybox_fixture)"
  elif [[ ! -f "$persist_smoke" ]]; then
    echo "matrix-smoke: missing persist-smoke.py at $persist_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: persist smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: persist smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$persist_smoke" "$image"; then
      echo "matrix-smoke: persist smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: persist smoke OK"
  fi
fi

if [[ "$XPM" == "0" ]]; then
  echo "matrix-smoke: xpm smoke skipped (XPM=0)"
else
  xpm_smoke="$script_dir/xpm-smoke.py"
  if [[ ! -f "$xpm_smoke" ]]; then
    echo "matrix-smoke: missing xpm-smoke.py at $xpm_smoke" >&2
    exit 1
  elif [[ ! -d "$script_dir/../../../cache/xpm/xpm-local" ]]; then
    echo "matrix-smoke: xpm smoke skipped (cache/xpm/xpm-local missing)"
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: xpm smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: xpm smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$xpm_smoke" "$image"; then
      echo "matrix-smoke: xpm smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: xpm smoke OK"
  fi
fi

if [[ "$XPMNET" == "0" ]]; then
  echo "matrix-smoke: xpm-net smoke skipped (XPMNET=0)"
else
  xpmnet_smoke="$script_dir/xpm-net-smoke.py"
  if [[ ! -f "$xpmnet_smoke" ]]; then
    echo "matrix-smoke: missing xpm-net-smoke.py at $xpmnet_smoke" >&2
    exit 1
  elif [[ ! -d "$script_dir/../../../cache/xpm/xpm-local" ]]; then
    echo "matrix-smoke: xpm-net smoke skipped (cache/xpm/xpm-local missing)"
  elif [[ ! -f "$script_dir/../userland/build/busybox" ]]; then
    echo "matrix-smoke: xpm-net smoke skipped (busybox fixture missing)"
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: xpm-net smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: xpm-net smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT"       python3 "$xpmnet_smoke" "$image"; then
      echo "matrix-smoke: xpm-net smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: xpm-net smoke OK"
  fi
fi

if [[ "$XPMAUR" == "0" ]]; then
  echo "matrix-smoke: xpm-aur smoke skipped (XPMAUR=0)"
else
  xpmaur_smoke="$script_dir/xpm-aur-smoke.py"
  xpmaur_bin="$script_dir/../../../cache/xpm/xpm-aur/bin/xpm-aur"
  xpmaur_lib="$script_dir/../../../cache/xpm/xpm-local/lib"
  xpmaur_alt_lib="$script_dir/../../../cache/xpm/bundle/lib"
  busybox_fixture="$script_dir/../userland/build/busybox"
  xpmaur_libs_ok=0
  if [[ -f "$xpmaur_lib/liblzma.so.5" && -f "$xpmaur_lib/libgcc_s.so.1" ]]; then
    xpmaur_libs_ok=1
  elif [[ -f "$xpmaur_alt_lib/liblzma.so.5" && -f "$xpmaur_alt_lib/libgcc_s.so.1" ]]; then
    xpmaur_libs_ok=1
  fi
  if [[ ! -f "$xpmaur_smoke" ]]; then
    echo "matrix-smoke: missing xpm-aur-smoke.py at $xpmaur_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: xpm-aur smoke skipped (python3 not found)"
  elif [[ ! -f "$xpmaur_bin" ]]; then
    echo "matrix-smoke: xpm-aur smoke skipped (cache/xpm/xpm-aur/bin/xpm-aur missing)"
  elif [[ "$xpmaur_libs_ok" == "0" ]]; then
    echo "matrix-smoke: xpm-aur smoke skipped (xpm runtime libraries missing)"
  elif [[ ! -f "$busybox_fixture" ]]; then
    echo "matrix-smoke: xpm-aur smoke skipped (busybox fixture missing: $busybox_fixture)"
  else
    echo "matrix-smoke: xpm-aur smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$xpmaur_smoke" "$image"; then
      echo "matrix-smoke: xpm-aur smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: xpm-aur smoke OK"
  fi
fi

if [[ "$GPG" == "0" ]]; then
  echo "matrix-smoke: gpg smoke skipped (GPG=0)"
else
  gpg_smoke="$script_dir/gpg-smoke.py"
  cache_gpg="$script_dir/../../../cache/rootfs/usr/bin/gpg"
  busybox_fixture="$script_dir/../userland/build/busybox"
  if [[ ! -f "$gpg_smoke" ]]; then
    echo "matrix-smoke: missing gpg-smoke.py at $gpg_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: gpg smoke skipped (python3 not found)"
  elif ! command -v gpg >/dev/null 2>&1; then
    echo "matrix-smoke: gpg smoke skipped (host gpg not found)"
  elif ! command -v ldd >/dev/null 2>&1; then
    echo "matrix-smoke: gpg smoke skipped (ldd not found)"
  elif [[ ! -f "$cache_gpg" ]]; then
    echo "matrix-smoke: gpg smoke skipped (cache/rootfs gpg missing)"
  elif [[ ! -f "$busybox_fixture" ]]; then
    echo "matrix-smoke: gpg smoke skipped (busybox fixture missing: $busybox_fixture)"
  else
    echo "matrix-smoke: gpg smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$gpg_smoke" "$image"; then
      echo "matrix-smoke: gpg smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: gpg smoke OK"
  fi
fi

if [[ "$TLS" == "0" ]]; then
  echo "matrix-smoke: tls smoke skipped (TLS=0)"
else
  tls_smoke="$script_dir/tls-smoke.py"
  busybox_fixture="$script_dir/../userland/build/busybox"
  if [[ ! -f "$tls_smoke" ]]; then
    echo "matrix-smoke: missing tls-smoke.py at $tls_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: tls smoke skipped (python3 not found)"
  elif ! command -v openssl >/dev/null 2>&1; then
    echo "matrix-smoke: tls smoke skipped (host openssl not found)"
  elif [[ ! -f "$busybox_fixture" ]]; then
    echo "matrix-smoke: tls smoke skipped (busybox fixture missing: $busybox_fixture)"
  else
    echo "matrix-smoke: tls smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$tls_smoke" "$image"; then
      echo "matrix-smoke: tls smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: tls smoke OK"
  fi
fi

if [[ "$JOB" == "0" ]]; then
  echo "matrix-smoke: job smoke skipped (JOB=0)"
else
  job_smoke="$script_dir/job-smoke.py"
  if [[ ! -f "$job_smoke" ]]; then
    echo "matrix-smoke: missing job-smoke.py at $job_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: job smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: job smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$job_smoke" "$image"; then
      echo "matrix-smoke: job smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: job smoke OK"
  fi
fi

if [[ "$DYN" == "0" ]]; then
  echo "matrix-smoke: dyn smoke skipped (DYN=0)"
else
  dyn_smoke="$script_dir/dyn-smoke.py"
  if [[ ! -f "$dyn_smoke" ]]; then
    echo "matrix-smoke: missing dyn-smoke.py at $dyn_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: dyn smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: dyn smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$dyn_smoke" "$image"; then
      echo "matrix-smoke: dyn smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: dyn smoke OK"
  fi
fi

if [[ "$bash_toggle" == "0" ]]; then
  echo "matrix-smoke: bash smoke skipped (BASH=0)"
else
  bash_smoke="$script_dir/bash-smoke.py"
  if [[ ! -f "$bash_smoke" ]]; then
    echo "matrix-smoke: missing bash-smoke.py at $bash_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: bash smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: bash smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$bash_smoke" "$image"; then
      echo "matrix-smoke: bash smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: bash smoke OK"
  fi
fi

if [[ "$PTY" == "0" ]]; then
  echo "matrix-smoke: pty smoke skipped (PTY=0)"
else
  pty_smoke="$script_dir/pty-smoke.py"
  if [[ ! -f "$pty_smoke" ]]; then
    echo "matrix-smoke: missing pty-smoke.py at $pty_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: pty smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: pty smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$pty_smoke" "$image"; then
      echo "matrix-smoke: pty smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: pty smoke OK"
  fi
fi

if [[ "$PTYJOB" == "0" ]]; then
  echo "matrix-smoke: ptyjob smoke skipped (PTYJOB=0)"
else
  ptyjob_smoke="$script_dir/ptyjob-smoke.py"
  if [[ ! -f "$ptyjob_smoke" ]]; then
    echo "matrix-smoke: missing ptyjob-smoke.py at $ptyjob_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: ptyjob smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: ptyjob smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$ptyjob_smoke" "$image"; then
      echo "matrix-smoke: ptyjob smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: ptyjob smoke OK"
  fi
fi

if [[ "$PTHREAD" == "0" ]]; then
  echo "matrix-smoke: pthread smoke skipped (PTHREAD=0)"
else
  pthread_smoke="$script_dir/pthread-smoke.py"
  pthread_fixture="$script_dir/../userland/build/pthread.elf"
  if [[ ! -f "$pthread_fixture" ]]; then
    echo "matrix-smoke: pthread smoke skipped (pthread fixture missing: $pthread_fixture; rebuild it with userland/build.sh, gcc/cc and cache/rootfs)"
  elif [[ ! -f "$pthread_smoke" ]]; then
    echo "matrix-smoke: missing pthread-smoke.py at $pthread_smoke" >&2
    exit 1
  elif ! command -v python3 >/dev/null 2>&1; then
    echo "matrix-smoke: pthread smoke skipped (python3 not found)"
  else
    echo "matrix-smoke: pthread smoke with tcg"
    if ! ACCEL=tcg TIMEOUT="$TIMEOUT" \
      python3 "$pthread_smoke" "$image"; then
      echo "matrix-smoke: pthread smoke failed" >&2
      exit 1
    fi
    echo "matrix-smoke: pthread smoke OK"
  fi
fi

if [[ "${SCREENSHOT:-1}" == "0" ]]; then
  echo "matrix-smoke: screenshot skipped (SCREENSHOT=0)"
else
  cargo_bin="${CARGO:-cargo}"
  if ! command -v "$cargo_bin" >/dev/null 2>&1; then
    echo "matrix-smoke: cargo not found: $cargo_bin" >&2
    exit 1
  fi
  if [[ "$image" != "$workspace_root/esp" ]]; then
    echo "matrix-smoke: screenshot uses $workspace_root/esp (xtask behavior), not $image" >&2
  fi
  echo "matrix-smoke: screenshot (cargo xtask screenshot)"
  if ! (cd "$workspace_root" && "$cargo_bin" xtask screenshot); then
    echo "matrix-smoke: screenshot failed" >&2
    exit 1
  fi
fi

echo "matrix-smoke: OK"
