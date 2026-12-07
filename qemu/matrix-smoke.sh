#!/usr/bin/env bash
# Matrix smoke for F0.2b: boot the staged ESP with TCG and, when /dev/kvm is
# available, with KVM. Optionally verify the framebuffer pixels with
# `cargo xtask screenshot`.
#
# Usage: matrix-smoke.sh [IMAGE]
#   IMAGE   ESP directory or raw disk image (default: <workspace>/esp)
#
# Env:
#   SCREENSHOT  (default 1; 0 skips cargo xtask screenshot)
#   KVM         (default 1; 0 skips KVM even if /dev/kvm exists)
#   TIMEOUT     (default 60; forwarded to boot-smoke.sh)
#   QEMU        (default qemu-system-x86_64)
#   OVMF_CODE   (default Arch path in boot-smoke.sh)
#   OVMF_VARS   (default Arch path in boot-smoke.sh)
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
workspace_root="$(cd -- "$script_dir/../../.." && pwd)"
boot_smoke="$script_dir/boot-smoke.sh"
image="${1:-$workspace_root/esp}"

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

run_boot tcg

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
