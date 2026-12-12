#!/usr/bin/env bash
# Build a Kavrion Boot Image (KBI) and boot it with only the PE on the ESP.
# This exercises the embedded `.kavrion` initramfs path, not the external
# EFI/BOOT/initramfs.cpio fallback.
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
esp="${1:-esp}"
efi="$esp/EFI/BOOT/BOOTX64.EFI"
initrd="$esp/EFI/BOOT/initramfs.cpio"

if [[ ! -f "$efi" ]]; then
  echo "kbi-smoke: missing $efi" >&2
  exit 1
fi
if [[ ! -f "$initrd" ]]; then
  echo "kbi-smoke: missing $initrd" >&2
  exit 1
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/EFI/BOOT"

bash "$script_dir/build-kbi.sh" "$efi" "$initrd" "$tmp/EFI/BOOT/BOOTX64.EFI"

echo "kbi-smoke: booting KBI-only ESP (embedded initramfs)"
INITRD_MODE=embedded TIMEOUT="${TIMEOUT:-60}" bash "$script_dir/boot-smoke.sh" "$tmp"
