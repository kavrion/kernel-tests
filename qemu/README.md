# QEMU/OVMF requirements

- `qemu-system-x86_64` (q35).
- OVMF/edk2:
  - Arch: `edk2-ovmf`; files under `/usr/share/edk2/x64/`.
  - Defaults: `OVMF_CODE.4m.fd` and `OVMF_VARS.4m.fd`.
- A staged ESP directory (`esp/`) with `EFI/BOOT/BOOTX64.EFI`.
  `cargo xtask image` creates it.
- Serial output is captured to a file; the smoke test checks `kernel: boot ok`,
  framebuffer, free memory, FADT and MADT.
- `cargo xtask screenshot` additionally verifies the RGB/W bands by pixels.
- `matrix-smoke.sh` runs `boot-smoke.sh` with `ACCEL=tcg` and, when `/dev/kvm`
  exists and is accessible, with `ACCEL=kvm`; it then runs
  `cargo xtask screenshot` unless `SCREENSHOT=0`.

```bash
cargo xtask image
./boot-smoke.sh ../esp
bash matrix-smoke.sh ../esp
cargo xtask screenshot
```

The script accepts a directory (QEMU `fat:rw:`) or a raw disk image. If OVMF is
elsewhere, export `OVMF_CODE`/`OVMF_VARS`.
