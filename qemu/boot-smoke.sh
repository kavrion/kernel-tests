#!/usr/bin/env bash
# Boot smoke test for the kernel (UEFI/OVMF).
#
# Usage: ./boot-smoke.sh <disk-image-or-esp-dir>
# Env:
#   OVMF_CODE    (default /usr/share/edk2/x64/OVMF_CODE.4m.fd)
#   OVMF_VARS    (default /usr/share/edk2/x64/OVMF_VARS.4m.fd)
#   OVMF_VARS_TMP(default /tmp/kernel-ovmf-vars.fd)
#   TIMEOUT      (default 60 seconds)
#   CPUS         (default 1; QEMU -smp value; APs park themselves for >1)
#   ACCEL        (default tcg; e.g. kvm)
#   SERIAL_LOG   (default /tmp/kernel-boot-smoke.log)
#   QEMU         (default qemu-system-x86_64)
#   INITRD_MODE  (optional: embedded|file) require the matching stub log
set -euo pipefail

image="${1:?usage: boot-smoke.sh <disk-image-or-esp-dir>}"
OVMF_CODE="${OVMF_CODE:-/usr/share/edk2/x64/OVMF_CODE.4m.fd}"
OVMF_VARS="${OVMF_VARS:-/usr/share/edk2/x64/OVMF_VARS.4m.fd}"
OVMF_VARS_TMP="${OVMF_VARS_TMP:-/tmp/kernel-ovmf-vars.fd}"
TIMEOUT="${TIMEOUT:-60}"
CPUS="${CPUS:-1}"
ACCEL="${ACCEL:-tcg}"
SERIAL_LOG="${SERIAL_LOG:-/tmp/kernel-boot-smoke.log}"
QEMU="${QEMU:-qemu-system-x86_64}"
INITRD_MODE="${INITRD_MODE:-}"

if [[ -d "$image" ]]; then
  drive="fat:rw:$image"
else
  [[ -f "$image" ]] || { echo "boot-smoke: image not found: $image" >&2; exit 1; }
  drive="$image"
fi

[[ -f "$OVMF_CODE" ]] || { echo "boot-smoke: OVMF_CODE not found: $OVMF_CODE" >&2; exit 1; }
[[ -f "$OVMF_VARS" ]] || { echo "boot-smoke: OVMF_VARS not found: $OVMF_VARS" >&2; exit 1; }
cp "$OVMF_VARS" "$OVMF_VARS_TMP"

: > "$SERIAL_LOG"
set +e
timeout "$TIMEOUT" "$QEMU" \
  -machine q35 -m 2G -smp "$CPUS" -accel "$ACCEL" \
  -drive if=pflash,format=raw,readonly=on,file="$OVMF_CODE" \
  -drive if=pflash,format=raw,file="$OVMF_VARS_TMP" \
  -drive format=raw,file="$drive" \
  -serial file:"$SERIAL_LOG" -display none -no-reboot
status=$?
set -e

if grep -q "kernel: boot ok" "$SERIAL_LOG"; then
  for pattern in \
    "kernel: arch ok" \
    "kernel: syscall ok" \
    "kernel: framebuffer " \
    "kernel: memory free_mib=" \
    "kernel: paging root=" \
    "kernel: paging active" \
    "kernel: acpi madt cpus=" \
    "kernel: acpi fadt ok" \
    "kernel: apic ok" \
    "kernel: ap parked=" \
    "kernel: timer ok" \
    "kernel: paging active" \
    "kernel: timer post-cr3" \
    "kernel: processes ok" \
    "kernel: entering userland" \
    "kernel> "; do
    if ! grep -q "$pattern" "$SERIAL_LOG"; then
      echo "boot-smoke: missing expected line: $pattern" >&2
      tail -40 "$SERIAL_LOG" >&2 || true
      exit 1
    fi
  done
  case "$INITRD_MODE" in
    "")
      ;;
    embedded)
      for pattern in "initrd: embedded size=" "kernel: initrd len="; do
        if ! grep -q "$pattern" "$SERIAL_LOG"; then
          echo "boot-smoke: missing KBI line: $pattern" >&2
          tail -40 "$SERIAL_LOG" >&2 || true
          exit 1
        fi
      done
      ;;
    file)
      for pattern in "initrd: file size=" "kernel: initrd len="; do
        if ! grep -q "$pattern" "$SERIAL_LOG"; then
          echo "boot-smoke: missing file-initrd line: $pattern" >&2
          tail -40 "$SERIAL_LOG" >&2 || true
          exit 1
        fi
      done
      ;;
    *)
      echo "boot-smoke: invalid INITRD_MODE: $INITRD_MODE (use embedded or file)" >&2
      exit 2
      ;;
  esac
  echo "boot-smoke: OK"
  exit 0
fi

echo "boot-smoke: FAILED (qemu exit $status)" >&2
echo "boot-smoke: serial log: $SERIAL_LOG" >&2
tail -40 "$SERIAL_LOG" >&2 || true
exit 1
