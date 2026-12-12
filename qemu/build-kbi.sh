#!/usr/bin/env bash
# Build a Kavrion Boot Image (KBI) from a plain UEFI stub and an initramfs.
#
# Usage: ./build-kbi.sh <BOOTX64.EFI> <initramfs.cpio> <out.efi>
# Env:
#   OBJCOPY  (default objcopy)
#   OBJDUMP  (default objdump)
#
# The KBI is the stub PE/COFF image plus a `.kavrion.initrd` section. PE
# section names are limited to eight bytes, so the header field and the
# resulting objdump name are `.kavrion`; the stub looks up that exact name.
#
# GNU objcopy assigns a default VMA below the image base when the section is
# added to a PE image, and the UEFI loader would not map it. The section is
# placed at `ImageBase + align_up(SizeOfImage, SectionAlignment)` and objcopy
# updates `SizeOfImage` so firmware maps the new range. The section flags are
# alloc/load/readonly/data.
set -euo pipefail

usage() {
  echo "usage: build-kbi.sh <BOOTX64.EFI> <initramfs.cpio> <out.efi>" >&2
  exit 2
}

[[ $# -eq 3 ]] || usage
efi="$1"
initrd="$2"
out="$3"
OBJCOPY="${OBJCOPY:-objcopy}"
OBJDUMP="${OBJDUMP:-objdump}"

[[ -f "$efi" ]] || { echo "build-kbi: EFI not found: $efi" >&2; exit 1; }
[[ -f "$initrd" ]] || { echo "build-kbi: initramfs not found: $initrd" >&2; exit 1; }

pe_field() {
  local field="$1" value
  value=$("$OBJDUMP" -p "$efi" | awk -v field="$field" '$1 == field { print $2; exit }')
  [[ -n "$value" ]] || { echo "build-kbi: missing $field in $efi" >&2; exit 1; }
  printf '%s' "$value"
}

if grep -q '\.kavrion' <<<"$("$OBJDUMP" -h "$efi")"; then
  echo "build-kbi: $efi already has a .kavrion section" >&2
  exit 1
fi

image_base=$((0x$(pe_field ImageBase)))
size_of_image=$((0x$(pe_field SizeOfImage)))
section_align=$((0x$(pe_field SectionAlignment)))
(( section_align > 0 )) || { echo "build-kbi: invalid SectionAlignment" >&2; exit 1; }

rva=$(( (size_of_image + section_align - 1) / section_align * section_align ))
vma=$(printf '0x%x' $(( image_base + rva )))

"$OBJCOPY" \
  --add-section ".kavrion.initrd=$initrd" \
  --set-section-flags ".kavrion.initrd=alloc,load,readonly,data" \
  --change-section-vma ".kavrion.initrd=$vma" \
  "$efi" "$out"

sections=$("$OBJDUMP" -h "$out")
headers=$("$OBJDUMP" -p "$out")
grep -q '\.kavrion' <<<"$sections" || {
  echo "build-kbi: output has no .kavrion section" >&2
  exit 1
}
grep -q 'Subsystem.*EFI application' <<<"$headers" || {
  echo "build-kbi: output is not an EFI application" >&2
  exit 1
}

echo "kbi: section=.kavrion rva=0x$(printf '%x' "$rva") vma=$vma initrd_bytes=$(stat -c '%s' "$initrd") out=$out"
