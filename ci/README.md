# CI y matriz de pruebas — F0.2b

Este directorio contiene la matriz ejecutable de F0.2b y un boceto del workflow
de GitHub Actions. El diseño de referencia sigue en
la documentación del proyecto; aquí se concreta en comandos,
criterios y artefactos.

## 1. Matriz F0.2b

F0.2b valida el arranque verificable: PE UEFI, `ExitBootServices`, `BootInfo`,
GOP, RSDP/ACPI y framebuffer. La máquina es fija (`q35`, 2 GiB, 2 vCPU, OVMF,
sin legacy BIOS) para que los fallos sean reproducibles. La matriz completa de
CPUs, RAM, discos y UKI llega en fases posteriores.

| Test | Comando | Criterio | Artefacto |
|---|---|---|---|
| `fmt` | `cargo fmt --all -- --check` | sin diferencias | — |
| `clippy` | `cargo clippy --workspace --all-targets -- -D warnings` | sin warnings | — |
| `host` | `cargo test --workspace` | todos los tests de host verdes | log de CI |
| `uefi-offline` | `CARGO_NET_OFFLINE=true cargo xtask uefi --release` | existe `target/x86_64-unknown-uefi/release/kernel-uefi.efi` | PE UEFI |
| `boot-tcg` | `SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh` | `kernel: boot ok` + líneas ACPI/GOP/memoria | log serie |
| `boot-kvm` | igual, si existe `/dev/kvm` | mismas líneas que TCG | log serie |
| `screenshot` | `cargo xtask screenshot` | `screenshot: OK` y bandas RGB/W | PPM + log serie |

`matrix-smoke.sh` ejecuta TCG siempre y KVM solo cuando `/dev/kvm` existe y es
accesible. En un runner sin KVM, el paso KVM se omite con un mensaje; no es un
fallo. Si el dispositivo existe pero no es legible/escribible, el script falla
con un error claro: corrige permisos o usa `KVM=0` para omitir KVM.

## 2. Requisitos

- Linux x86_64 con `bash`, `timeout` y `grep`.
- Rust **1.100.0** vía rustup; `rust-toolchain.toml` fija toolchain, targets y
  componentes. Si `cargo` no resuelve, usa `source scripts/env.sh`.
- `qemu-system-x86_64`.
- OVMF/edk2. `boot-smoke.sh` busca por defecto
  `/usr/share/edk2/x64/OVMF_CODE.4m.fd` y `OVMF_VARS.4m.fd` (Arch). En
  Debian/Ubuntu se exportan las rutas de `/usr/share/OVMF/` (ver abajo).
- `vendor/` versionado en el checkout: los tests no descargan crates.

```bash
# Arch
sudo pacman -S --needed qemu-system-x86 edk2-ovmf

# Debian/Ubuntu
sudo apt-get update && sudo apt-get install -y qemu-system-x86 ovmf
export OVMF_CODE=/usr/share/OVMF/OVMF_CODE.fd
export OVMF_VARS=/usr/share/OVMF/OVMF_VARS.fd
```

`cargo xtask screenshot` detecta OVMF por su cuenta. Si la distribución solo
instala los ficheros `*_4M.fd`, crea los enlaces que espera
`/usr/share/OVMF/OVMF_CODE.fd` y `OVMF_VARS.fd`, o ejecuta el paso equivalente
del workflow.

## 3. Desde un checkout limpio

```bash
cd kernel
source scripts/env.sh
rustup show

cargo fmt --all -- --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace

# Gate de build offline: no debe tocar la red.
CARGO_NET_OFFLINE=true cargo xtask uefi --release
test -f target/x86_64-unknown-uefi/release/kernel-uefi.efi

# Staging de la ESP para el smoke (debug por defecto).
cargo xtask image
SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
```

El build UEFI deja el PE en:

- debug: `target/x86_64-unknown-uefi/debug/kernel-uefi.efi`
- release: `target/x86_64-unknown-uefi/release/kernel-uefi.efi`

`cargo xtask image [--release]` copia ese fichero a
`esp/EFI/BOOT/BOOTX64.EFI`. `esp/` es un artefacto local ignorado por git.
`cargo xtask screenshot` vuelve a compilar y a preparar `esp/` en debug, así que
no mezclar su salida con un staging release que se quiera conservar.

## 4. Matriz local

```bash
# TCG + KVM (si /dev/kvm) + screenshot.
bash repos/kernel-tests/qemu/matrix-smoke.sh

# Solo boot, sin screenshot (job de PR).
SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Forzar solo TCG en una máquina con KVM.
KVM=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
```

| Variable | Defecto | Uso |
|---|---|---|
| `SCREENSHOT` | `1` | `0` omite `cargo xtask screenshot` |
| `KVM` | `1` | `0` no prueba KVM aunque exista `/dev/kvm` |
| `TIMEOUT` | `60` | segundos por arranque (`boot-smoke.sh`) |
| `QEMU` | `qemu-system-x86_64` | binario de QEMU |
| `OVMF_CODE` | ruta Arch | firmware UEFI |
| `OVMF_VARS` | ruta Arch | variables UEFI |

Los logs de `matrix-smoke.sh` quedan en:

```text
target/kernel-tests/boot-smoke-tcg.log
target/kernel-tests/boot-smoke-kvm.log   # solo si se ejecutó KVM
```

El screenshot escribe `/tmp/kernel-screenshot.ppm` y
`/tmp/kernel-screenshot-serial.log`. El paso screenshot siempre usa `esp/`
(comportamiento de `cargo xtask screenshot`), aunque pases otra `IMAGE`; usa
`SCREENSHOT=0` si no aplica.

## 5. Líneas serie esperadas

Salida observada en F0.2b (los valores exactos dependen de QEMU/OVMF):

```text
kernel: boot ok
kernel: arch ok
kernel: framebuffer 1280x800 stride=5120 format=2
kernel: memory free_mib=1995 frames=510772
kernel: paging root=0x0000000000100000 pages=39
kernel: acpi rsdp=0x...
kernel: acpi fadt ok
kernel: acpi madt cpus=2 entries=9
kernel: acpi mcfg entries=1
kernel: paging activating
kernel: paging active
```

`boot-smoke.sh` exige estos patrones antes de dar el test por bueno:

| Patrón | Qué valida |
|---|---|
| `kernel: boot ok` | el kernel llegó al punto de arranque esperado |
| `kernel: arch ok` | GDT/TSS/IDT cargados |
| `kernel: framebuffer ` | GOP framebuffer inicializado |
| `kernel: memory free_mib=` | frame allocator con mapa UEFI |
| `kernel: paging root=` | page tables construidas |
| `kernel: paging active` | CR3 cambiado a tablas propias |
| `kernel: acpi fadt ok` | parser ACPI/FADT |
| `kernel: acpi madt cpus=` | parser ACPI/MADT |

`kernel: acpi rsdp=` y `kernel: acpi mcfg entries=` son informativos: se
esperan, pero el smoke no los exige. Si falta un patrón, el script imprime las
últimas 40 líneas del log y sale con código 1. El éxito se anuncia como
`boot-smoke: OK`.

## 6. Screenshot

`cargo xtask screenshot` compila y prepara `esp/`, arranca QEMU sin pantalla,
espera `kernel: framebuffer ` y pide `screendump` por el monitor Unix. Después
comprueba cuatro bandas horizontales en el PPM:

- rojo, verde, azul y blanco;
- en `x = width * (2 * banda + 1) / 8`, `y = height / 2`;
- tolerancia de 8 por canal.

El éxito se anuncia como `screenshot: OK /tmp/kernel-screenshot.ppm`. Este test
no necesita servidor gráfico ni `$DISPLAY`.

## 7. Workflow de GitHub Actions

`ci/github-actions.yml` es un boceto, no un workflow activo. Para usarlo,
cópialo a `.github/workflows/ci.yml` en el repo del workspace.

| Job | Qué ejecuta | Notas |
|---|---|---|
| `fmt` | `cargo fmt --all -- --check` | toolchain pinneada |
| `clippy` | `cargo clippy ... -D warnings` | caché de Rust |
| `test` | `cargo test --workspace` | tests de host |
| `uefi-offline` | `cargo xtask uefi --release --offline` | sube el PE UEFI |
| `boot-smoke-tcg` | `cargo xtask image --release` + `matrix-smoke.sh` con `SCREENSHOT=0` | en runner con `/dev/kvm` también corre KVM |
| `screenshot` | `cargo xtask screenshot` | sube PPM y log |

Los runners hosted de GitHub no exponen `/dev/kvm`; para cobertura KVM hace
falta un runner self-hosted con el dispositivo. El workflow instala
`qemu-system-x86` y `ovmf`, y selecciona las rutas de OVMF de Ubuntu.

## 8. Futuro: LTP y syzkaller

F0.2b **no** ejecuta LTP ni syzkaller: ambos necesitan syscalls y un rootfs
estable (F2/F3). El plan es:

- **LTP subset** (`syscalls/`, `fs/`, `mm/`, `sched/`) en guest, con tarball
  pinneado y cacheado; job nightly, no gate de PR.
- **strace diff** contra Arch para las syscalls usadas.
- **syzkaller** cuando L2 sea estable; corpus versionado y triage de crashes.
  Job nightly separado, sin red salvo el job explícito de pacman.
- Los fallos nuevos bloquean release, no cada PR.

La matriz completa (SMP, RAM, NVMe, UKI, hardware) también será nightly; ver
la documentación del proyecto, §4, §6 y §11.

## 9. Reglas

- Tests herméticos: sin red salvo el job explícito de pacman.
- Todo fallo deja log y, si aplica, screenshot.
- Un test que no se reproduce no cuenta.
- Gate de merge: `fmt` + `clippy` + `host` + `uefi-offline` + `boot-tcg` +
  `screenshot`.
- La matriz completa y el estrés corren en nightly.
