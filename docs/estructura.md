# kernel-tests — estructura

Este documento describe qué hay en cada carpeta y archivo, dónde añadir pruebas
nuevas y qué no debe entrar en este repositorio. Es la referencia para no
duplicar drivers, no romper la matriz y no versionar artefactos.

## 1. Árbol

```text
kernel-tests/
├── README.md              # índice del repo y enlaces a docs/
├── LICENSE                # Doble licencia GPL-3.0-or-later/comercial
├── NOTICE                 # Copyright y atribución
├── rust-toolchain.toml    # Toolchain 1.100.0 y targets del workspace
├── .gitignore             # Ignora target/, logs, userland/build/ y __pycache__/
├── docs/
│   ├── README.md          # Portal, estado e inventario de smokes
│   ├── tecnica.md         # Índice de la documentación técnica
│   ├── tecnica/           # Detalle técnico por dominio
│   │   ├── 01-piramide-y-objetivos.md
│   │   ├── 02-qemu-y-sesiones.md
│   │   ├── 03-smokes.md   # Índice del catálogo
│   │   ├── 03-smokes/     # Catálogo por tema
│   │   │   ├── 01-arranque-y-shell.md
│   │   │   ├── 02-graficos.md
│   │   │   ├── 03-almacenamiento-y-red.md
│   │   │   ├── 04-ejecucion-y-criterios.md
│   │   │   ├── 05-red-seguridad-consola.md
│   │   │   └── 06-wayland-mesa.md
│   │   ├── 04-matriz-y-variables.md
│   │   ├── 05-abi-graficos-estres.md
│   │   ├── 06-ci-y-release.md
│   │   └── 07-proximos-pasos.md
│   └── estructura.md      # Este documento
├── ci/
│   ├── README.md          # Matriz F0/L0, requisitos, líneas serie y logs
│   └── github-actions.yml # Boceto de workflow; no está activo
├── qemu/
│   ├── README.md          # Requisitos de QEMU/OVMF y detalle de los smokes
│   ├── boot-smoke.sh      # Arranque UEFI y patrones serie mínimos (KBI/fichero)
│   ├── build-kbi.sh       # PE + sección .kavrion con objcopy (KBI)
│   ├── kbi-smoke.sh       # KBI embebido: construye y arranca una ESP solo-KBI
│   ├── kma-smoke.py       # KMA-M0..M3: fixtures, KmaManager, Busy/descarga/imports/tampered
│   ├── smp-park-smoke.py  # Parking de APs con -smp 4/12/16 y userland vivo
│   ├── ps2-tui-smoke.py   # Teclado PS/2/VGA sobre el TUI de xinstall
│   ├── fbcon-smoke.py     # F4.0: vista previa de consola framebuffer
│   ├── drm-smoke.py       # F4.1: /dev/dri/card0 y dumb buffers
│   ├── gpu-smoke.py       # F4.1b: virtio-gpu-pci moderno
│   ├── input-smoke.py     # F4.2b: virtio-input y /dev/input/event0
│   ├── xhci-input-smoke.py # F5: teclado boot USB sobre qemu-xhci (fallback)
│   ├── compositor-smoke.py # F4.3: escena kernel-gfx presentada por DRM
│   ├── mesa-smoke.py      # F4.4: EGL/GLES llvmpipe sobre rootfs F6 (no cableado en matriz)
│   ├── wayland-smoke.py   # F4.4: systemd/logind/seat/D-Bus/weston headless/wl_shm
│   ├── f6-rootfs-smoke.py # Laboratorio F6: chroot/exec, systemd y estrés
│   ├── sandbox-smoke.py   # sandbox: namespaces, open_tree/mount_setattr, DAC, seccomp, file caps, AF_UNIX y tmpfs
│   ├── secureboot-smoke.py # Secure Boot OVMF secboot + claves locales (PE/KBI firmados)
│   ├── tpm-smoke.py       # TPM 2.0 ACPI/CRB con swtpm, driver kernel (PCR16, /dev/tpm0)
│   ├── matrix-smoke.sh    # Orquestador de todos los smokes + screenshot
│   ├── interactive-smoke.py # Driver serie QemuSession/AnsiFilter + smoke de shell
│   ├── ash-smoke.py       # Aceptación F1/F2 con ash interactiva de busybox
│   ├── bash-smoke.py      # Bloque 4: bash y coreutils dinámicos
│   ├── signal-smoke.py    # Señales básicas y Ctrl-C (necesita busybox)
│   ├── poll-smoke.py      # poll/ppoll bloqueantes + epoll básico
│   ├── preempt-smoke.py   # Preempción por timer con el fixture spin
│   ├── fpu-smoke.py       # Estado FPU/SSE2 por tarea con el fixture fpu
│   ├── high-smoke.py      # Región alta de usuario con el fixture highmem
│   ├── filemap-smoke.py   # mmap file-backed, MAP_SHARED escribible en tmpfs y pins compartidos (tmpfs + CpioFs)
│   ├── fsmeta-smoke.py    # F3.1-a: symlink, hard link, rename y metadatos
│   ├── fsat-smoke.py      # F3.1-b: *at con dirfd real (openat, linkat, ...)
│   ├── xattrflock-smoke.py  # F3.1-b: xattrs y flock
│   ├── mknod-smoke.py     # F3.1-c: mknod/mknodat, FIFO y nodos regulares
│   ├── dhcp-smoke.py      # F3.2: lease DHCP, resolv.conf y fallback estático
│   ├── net-smoke.py       # F3.2: UDP socket/sendto/recvfrom sobre virtio-net
│   ├── tcp-smoke.py       # F3.2: TCP cliente connect/write/read sobre virtio-net
│   ├── e1000e-smoke.py    # F5: fallback e1000e sin virtio-net (MAC/link/DHCP/UDP)
│   ├── tcp-server-smoke.py # TCP servidor pasivo con bind/listen/accept y hostfwd
│   ├── 9p-smoke.py        # F3.3-c: 9p read-write sobre virtio-9p legacy
│   ├── job-smoke.py       # SIGSTOP/SIGCONT, WUNTRACED/WCONTINUED y SIGKILL
│   ├── dyn-smoke.py       # Bloque 3: hello-dyn dinámico (PT_INTERP/ld.so)
│   ├── pty-smoke.py       # Bloque 6: /dev/ptmx, /dev/pts/N y bash -i
│   ├── ptyjob-smoke.py    # Job control de bash -i sobre PTY
│   ├── pthread-smoke.py   # Bloque 7: pthread create/join, mutex y condición
│   ├── virtio-smoke.py    # virtio-blk legacy de lectura + virtio-rng
│   ├── ext4-smoke.py      # ext4 read-only sobre virtio-blk (imagen real)
│   ├── ext4-rw-smoke.py   # ext4 read-write acotado sobre virtio-blk
│   ├── nvme-smoke.py      # F5: NVMe real, /dev/nvme0n1, ext4 RW y host checks
│   ├── iommu-smoke.py     # F5: ACPI/DMAR y VT-d con y sin -device intel-iommu
│   ├── iommu-ir-smoke.py  # F5: VT-d interrupt remapping y dominios por BDF
│   ├── aml-poweroff-smoke.py # F5: AML/S5 y poweroff ACPI
│   ├── partition-smoke.py # MBR/GPT, primera partición en /mnt y /dev/vda1
│   ├── overlay-smoke.py   # /overlay: copy-up, whiteout, links, rename y xattrs
│   ├── persist-smoke.py   # F3.4: overlay persistente /persist sobre 9p (dos arranques)
│   ├── xpm-smoke.py       # F3.4: instalación local de xpm desde /usr/opt/xpm
│   ├── xpm-net-smoke.py   # F3.2-a/b: sync/search/install HTTP de xpm (QEMU user-net)
│   ├── xpm-aur-smoke.py   # Tier 0 de xpm-aur: PIE dinámico y --version/--help
│   ├── gpg-smoke.py       # Firmas GPG con anillo legacy y copia manipulada
│   ├── tls-smoke.py       # TLS verificado con CA local y CA incorrecta
│   └── __pycache__/       # Generado por Python; ignorado
└── userland/
    ├── README.md          # Fixtures, ELF, ABI, build.sh y stack SysV
    ├── build.sh           # Compila los .rs, crea el cpio y lo verifica
    ├── user.ld            # Linker script: entry 0x400000, R-X y RW, .bss
    ├── user-compositor.ld # Linker script F4.3: + arena NOBITS en ventana alta
    ├── hello.rs           # Fixture de compatibilidad con int 0x80
    ├── shell.rs           # init interactivo; builtins (incl. mount/umount/sync/write) y lanzadores
    ├── echo.rs            # /bin/echo con argc/argv en el stack inicial
    ├── spin.rs            # /bin/spin: bucle sin syscalls para preempción
    ├── fpu.rs             # /bin/fpu: XMM0..XMM7 a través de syscalls y spin
    ├── sig.rs             # /bin/sig: rt_sigaction, rt_sigreturn y SIG_IGN
    ├── polltest.rs        # /bin/polltest: poll y epoll_wait bloqueantes
    ├── highmem.rs         # /bin/highmem: región alta, mmap y SIGSEGV
    ├── filemap.rs         # /bin/filemap: mmap file-backed, MAP_SHARED/msync/mprotect y pins compartidos
    ├── fsat.rs            # /bin/fsat: *at con dirfd real
    ├── xattrflock.rs      # /bin/xattrflock: xattrs y flock
    ├── mknod.rs           # /bin/mknod: mknod/mknodat, FIFO y regulares
    ├── sandbox.rs         # /bin/sandbox: namespaces, seccomp, file caps, AF_UNIX y tmpfs
    ├── drm.rs             # /bin/drm: DRM VERSION/dumb/mmap/flip
    ├── input.rs           # /bin/input: evdev virtio-input/xHCI
    ├── compositor.rs      # /bin/compositor: escena kernel-gfx + dumb/ADDFB2
    ├── ext4rw.rs          # /bin/ext4rw: ext4 read-write acotado
    ├── net.rs             # /bin/net: UDP ping/pong contra QEMU user-mode
    ├── tcp.rs             # /bin/tcp: TCP cliente ping/pong contra QEMU user-mode
    ├── tcp-server.rs      # /bin/tcp-server: TCP servidor pasivo
    ├── job.rs             # /bin/job: SIGSTOP/SIGCONT/WUNTRACED/WCONTINUED
    ├── pty.rs             # /bin/pty: PTY maestro/esclavo y bash -i
    ├── ptyjob.rs          # /bin/ptyjob: job control de bash -i sobre PTY
    ├── pthread.c          # /usr/bin/pthread: pthreads glibc (C, dinámico)
    ├── xpm-local.sh       # F3.4: config e instalación local del .xp con xpm
    ├── xpm-net.sh         # F3.2-a/b: script guest de sync/search/install HTTP de xpm
    ├── xpm-aur.sh         # Tier 0: --version/--help de xpm-aur
    ├── gpg-smoke.sh       # Firma GPG buena y manipulada
    ├── tls-smoke.sh       # TLS verificado con CA buena y mala
    └── build/             # Generado e ignorado (elf, cpio, staging, busybox,
                           #   closure dinámica de cache/rootfs, pthread.elf);
                           #   incluye mknod.elf, net.elf, tcp.elf, tcp-server.elf,
                           #   drm.elf, input.elf, compositor.elf y bin/net, bin/tcp
```

## 2. Responsabilidad de cada archivo

### Raíz y documentación

| Archivo | Responsabilidad |
|---|---|
| `README.md` | Índice del repositorio; el contenido vive en `docs/`. |
| `docs/README.md` | Portal: estado resumido, inventario de smokes y orden recomendado de lectura/ejecución. |
| `docs/tecnica.md` | Índice de la documentación técnica: tabla archivo -> contenido y orden de lectura. |
| `docs/tecnica/01-piramide-y-objetivos.md` | Propósito, estado, pirámide de pruebas y criterios generales. |
| `docs/tecnica/02-qemu-y-sesiones.md` | QEMU/OVMF, arranque, driver de consola y depuración. |
| `docs/tecnica/03-smokes.md` | Índice del catálogo de fixtures y smokes y regla de lectura. |
| `docs/tecnica/03-smokes/01-arranque-y-shell.md` | Arranque UEFI/KBI/KMA, parking de APs, shell, ash, señales, poll, preempt, FPU, memoria de usuario, filemap, job control, loader dinámico, bash, PTY y pthread. |
| `docs/tecnica/03-smokes/02-graficos.md` | DRM, virtio-gpu, compositor, virtio-input y screenshot. |
| `docs/tecnica/03-smokes/03-almacenamiento-y-red.md` | virtio-blk/rng, ext4, overlay, metadatos, particiones, red, 9p, `xpm` y persistencia. |
| `docs/tecnica/03-smokes/04-ejecucion-y-criterios.md` | Tabla resumen de smokes y empaquetado de fixtures. |
| `docs/tecnica/03-smokes/05-red-seguridad-consola.md` | Red avanzada, GPG, TLS, `xpm-aur`, fbcon, Secure Boot y TPM firmware. |
| `docs/tecnica/03-smokes/06-wayland-mesa.md` | Laboratorio F6 (`cache/f6`), `mesa-smoke.py`, `wayland-smoke.py`, resultados actuales (pasan sin shim) y wiring manual en la matriz. |
| `docs/tecnica/04-matriz-y-variables.md` | Orden de la matriz, variables, KVM/TCG, timeouts, logs y criterios verdes. |
| `docs/tecnica/05-abi-graficos-estres.md` | Cobertura ABI, gráficos e2e y estrés/fuzz. |
| `docs/tecnica/06-ci-y-release.md` | Validación local, criterio de merge y puertas de release. |
| `docs/tecnica/07-proximos-pasos.md` | Próximos pasos y deuda acumulada. |
| `docs/estructura.md` | Árbol, responsabilidades, puntos de extensión, tests y límites de este repo. |
| `rust-toolchain.toml` | Fija Rust 1.100.0 y los targets `x86_64-unknown-none`/`x86_64-unknown-uefi`. |
| `.gitignore` | Evita versionar `target/`, `*.log`, `userland/build/` y `__pycache__/`. |
| `LICENSE`, `NOTICE` | Licencia dual GPL-3.0-or-later/comercial y atribución. |

### `ci/`

| Archivo | Responsabilidad |
|---|---|
| `ci/README.md` | Matriz F0/L0 ejecutable: comandos, criterios, requisitos, variables, líneas serie esperadas, logs y criterio de merge. |
| `ci/github-actions.yml` | Boceto histórico de workflow (fmt, clippy, test, UEFI offline, boot TCG, screenshot). No está activo ni se usa: no hay CI remoto y toda la validación se ejecuta en local; si se conserva algún workflow, queda limitado a `workflow_dispatch` manual. |

`ci/` no contiene lógica de prueba: documenta y orquesta lo que ya existe en
`qemu/` y en `kernel-tools`.

### `qemu/`

| Archivo | Responsabilidad |
|---|---|
| `boot-smoke.sh` | Acepta un directorio ESP (incluida una ESP solo-KBI) o una imagen de disco; arranca QEMU/OVMF (`CPUS=1`, `ACCEL=tcg` por defecto) y exige `kernel: boot ok`, `kernel: cpu ok`, `kernel: syscall ok`, `kernel: framebuffer `, `kernel: memory free_mib=`, `kernel: paging root=`, `kernel: paging active`, `kernel: acpi madt cpus=`, `kernel: acpi fadt ok`, `kernel: apic ok`, `kernel: ap parked=`, `kernel: timer ok`, `kernel: timer post-cr3`, `kernel: processes ok`, `kernel: entering userland` y `kernel> `. Con `INITRD_MODE=embedded` exige además `initrd: embedded size=` y `kernel: initrd len=`; con `INITRD_MODE=file`, `initrd: file size=` y `kernel: initrd len=`. `kernel: acpi rsdp=` y `kernel: acpi mcfg entries=` son informativos y no se exigen. |
| `build-kbi.sh` | Construye un KBI: valida el PE de entrada, calcula `ImageBase + align_up(SizeOfImage, SectionAlignment)`, ejecuta `objcopy --add-section .kavrion.initrd=... --set-section-flags ... --change-section-vma ...` y comprueba `.kavrion` y `Subsystem = EFI application` en la salida. No forma parte de `matrix-smoke.sh`: se usa antes de un `boot-smoke.sh` con `INITRD_MODE=embedded`. |
| `kbi-smoke.sh` | Construye un KBI con `build-kbi.sh` y arranca una ESP que solo lleva `EFI/BOOT/BOOTX64.EFI`, exigiendo el initrd embebido; la matriz lo ejecuta con `KBI=1` y `KBI=0` lo omite. |
| `smp-park-smoke.py` | Arranca con `-smp 4` (`CPUS`, o lista `4,12,16`), exige `kernel: ap parked=N-1`/`online=N-1` y ausencia de `ap error`/`ap timeout`, y ejecuta `ls`/`cat /hello.txt`/`exit` para probar el userland tras el parking. Usa `MEMORY` (8G por defecto). |
| `ps2-tui-smoke.py` | Arranca la ISO con VGA/PS/2 y monitor HMP, inyecta `ret`/`down`/`up`/`kp_enter` y texto, y recorre el configurador hasta la confirmación de `Dualboot: X will be installed...`; valida CR para Enter/Enter numérico, secuencias de escape de flechas y entrada de texto por la ruta PS/2 sin reparticionar el disco. |
| `kma-smoke.py` | Arranca la ESP y exige `kernel: boot ok`, `kernel: kma init=0x4b4d41`, `kernel: kma exit=ok`, `kernel: kma imports=ok` y `kernel: kma tampered=rejected`, rechazando `kernel: kma error`. No espera al prompt; con `CPUS=4` valida el camino con APs aparcadas. Los fixtures van dentro del kernel (`repos/kernel-libs/kma/fixtures/`). |
| `matrix-smoke.sh` | Ejecuta, en este orden, boot TCG, KBI embebido salvo `KBI=0`, KMA-M0..M3 si `KMA=1`, SMP parking TCG, boot KVM si existe `/dev/kvm`, SMP parking KVM, fbcon, drm, gpu, compositor, input, xhci input si `XHCI=1`, virtio, ext4, ext4 rw, AML poweroff, nvme si `NVME=1`, iommu si `IOMMU=1` (e `iommu-ir` con `IOMMU_IR=1`), partition, overlay, interactivo, ash, signal, poll, preempt, fpu, high, filemap, fsmeta, fsat, xattrflock, mknod, dhcp, net, tcp, e1000e si `E1000E=1`, tcp-server, 9p, persist, xpm, xpm-net, xpm-aur, gpg, tls, job, dyn, bash, pty, ptyjob, pthread y screenshot. Guarda logs en `target/kernel-tests/` y permite omitir cada paso con variables (`SMP=0`, `KBI=0`, `KMA=0`, `FBCON=0`, `DRM=0`, `GPU=0`, `COMPOSITOR=0`, `INPUT=0`, `XHCI=0`, `EXT4=0`, `EXT4RW=0`, `AML=0`, `NVME=0`, `IOMMU=0`, `IOMMU_IR=0`, `PARTITION=0`, `OVERLAY=0`, `INTERACTIVE=0`, `ASH=0`, `SIGNAL=0`, `POLL=0`, `PREEMPT=0`, `FPU=0`, `HIGH=0`, `FILEMAP=0`, `FSMETA=0`, `FSAT=0`, `XATTRFLOCK=0`, `MKNOD=0`, `DHCP=0`, `NET=0`, `TCP=0`, `E1000E=0`, `TCPSRV=0`, `NINEP=0`, `PERSIST=0`, `XPM=0`, `XPMNET=0`, `XPMAUR=0`, `GPG=0`, `TLS=0`, `JOB=0`, `DYN=0`, `BASH=0`, `PTY=0`, `PTYJOB=0`, `PTHREAD=0`, ...). `BASH` se recupera de `/proc/$$/environ` porque bash la sobrescribe. |
| `fbcon-smoke.py` | F4.0: exige `kernel: fbcon ok`, espera `kernel> `, ejecuta `clear` y `echo FBCON_PROBE_12345`; no muestrea píxeles. Se omite con `FBCON=0`. |
| `drm-smoke.py` | F4.1: exige `kernel: drm ok`, `card0` en `/dev/dri` y ejecuta el fixture `drm` (`version`/`dumb`/`map`/`flip`/`ok`); se omite con `DRM=0`. |
| `gpu-smoke.py` | F4.1b: arranca con `virtio-gpu-pci,disable-legacy=on`, exige `kernel: virtio-gpu ok`, `kernel: drm backend=virtio-gpu` y repite el fixture `drm`; se omite con `GPU=0` o sin el dispositivo. |
| `input-smoke.py` | F4.2b: `virtio-keyboard-pci` con monitor HMP, `sendkey a` y el fixture `input` (`name`/`bits ok`/`key ok`/`ok`/`status=0`); se omite con `INPUT=0` o sin el dispositivo. |
| `compositor-smoke.py` | F4.3: arranca con `virtio-gpu-pci,disable-legacy=on`, exige `kernel: drm backend=virtio-gpu` y ejecuta `compositor`; verifica `compositor: drm ok`/`render ok`/`flip ok`/`ok`/`status=0`. El fixture enlaza `kernel-gfx`, compone terminal/editor/monitor 640x400, copia con `pitch / 4` y presenta con `ADDFB2`/`SETCRTC`/`PAGE_FLIP`. Se omite con `COMPOSITOR=0`, sin `python3`, sin `virtio-gpu-pci` o si el cpio no lleva `bin/compositor`. |
| `sandbox-smoke.py` | Ejecuta `sandbox` y valida namespace de montaje (`unshare`, tmpfs, `open_tree`/`move_mount`/`mount_setattr`), VFS DAC/sticky/`CAP_SYS_ADMIN`, seccomp BPF (`ERRNO`/`KILL_PROCESS` y herencia), file capabilities/`no_new_privs`, nodo VFS de AF_UNIX, opciones tmpfs y timeouts de futex; exige los marcadores `sandbox: <check> ok`, `sandbox: ok` y `sandbox: status=0`. No cableado en la matriz (manual). |
| `mesa-smoke.py` | F4.4: arranca el ESP con `cache/f6/arch-rootfs.img` (virtio-blk o `ROOTFS_BUS=nvme`), monta `/mnt`, `/proc`, `/sys`, `/dev`, `/dev/pts`, `/dev/shm` y `/run`, entra con `chroot` y ejecuta `mesa-lab-probe.sh` (EGL surfaceless, GLES2, clear y `glReadPixels`); exige `mesa-probe: OK` y `mesa-lab: OK` con renderer `llvmpipe`/`softpipe` (pasa con 4 GiB/1024 VMAs; evidencia original con 1 GiB). No cableado en la matriz (manual). Variables `ROOTFS_IMG`, `ROOTFS_BUS`, `TIMEOUT=240`, `ACCEL`, `SERIAL_LOG`, `QEMU_EXTRA_ARGS`. |
| `wayland-smoke.py` | F4.4: arranca systemd 262 como PID 1 en modo host (pre-montajes y respuestas de consola de `f6-rootfs-smoke.py`), espera el login serie y ejecuta `wayland-lab-probe.sh`; exige los `WLCHK-*` por defecto (`session-env`, `session-runtime`, `runtime-dir`, `logind`, `seat`, `user-manager`, `user-bus`, `weston-headless`, `wayland-info`, `wl-shm`); pasa con `WAYLAND_SMOKE_SHIM=0`. Añade `virtio-gpu-pci`/`virtio-keyboard-pci`/`virtio-mouse-pci` salvo `WAYLAND_SMOKE_DEVICES=0`. No cableado en la matriz (manual). |
| `f6-rootfs-smoke.py` | Laboratorio F6: `chroot` + exec de binarios dinámicos, `F6_SYSTEMD=1`/`F6_SYSTEMD_NOCONTAINER=1` para systemd 262, login serie, `F6_STRESS=1` y variables `F6_SYSTEMD_*`, `ROOTFS_IMG`, `ROOTFS_BUS`, `QEMU_EXTRA_ARGS`. |
| `secureboot-smoke.py` | Secure Boot con OVMF secboot: genera claves PK/KEK/db desechables, las inscribe con `virt-fw-vars` en una copia privada de `OVMF_VARS`, exige rechazo del PE sin firmar (negativo, `sbverify` incluido), arranque del PE firmado con initramfs externo o embebido (positivo) y, con `SB_KBI=1` (por defecto), arranque del KBI firmado si existen `build-kbi.sh`, `initramfs.cpio`, `objcopy` y `objdump`; si faltan, omite solo el KBI. Herramientas locales en `cache/tools/root` o `SB_TOOLS_DIR`; work dir `cache/sb` (`SB_WORK_DIR`) y logs en `cache/sb/logs/` (`SB_LOG_DIR`: `secureboot-unsigned.log`, `secureboot-signed.log`, `secureboot-kbi.log`). Prerrequisitos ausentes: `SKIP` con 0 (`SB_STRICT=1` falla con 2). No cableado en la matriz (manual). |
| `tpm-smoke.py` | TPM 2.0 con `swtpm` + `tpm-crb`: sin regresión de arranque, lee la tabla ACPI TPM2 por QMP `pmemsave` (start method CRB, control address) y exige `kernel: acpi tpm2 rev=`, `kernel: acpi rsdp=`, `kernel: tpm2 ready`, `kernel: tpm2 pcr16 extend ok`, comandos TPM2 en `swtpm` (`PCR_Extend`), estado no vacío, `/sys/class/tpm/tpm0` (`10:224`, versión 2) y `/dev/tpm0`; work dir `cache/sb` (`TPM_WORK_DIR`) y logs en `cache/sb/logs/` (`TPM_LOG_DIR`: `tpm-boot.log`, `tpm-swtpm.log`, `tpm-acpi.txt`). Prerrequisitos ausentes: `SKIP` con 0 (`TPM_STRICT=1` falla con 2). No cableado en la matriz (manual). |
| `interactive-smoke.py` | Define el driver `QemuSession`/`AnsiFilter` y el smoke de shell: `ls`, `cat`, `pid`, `fork`, `run`, `exit`. Con `BUSYBOX=1` añade `bb`, applets y `bsh`. |
| `xhci-input-smoke.py` | F5: arranca con `qemu-xhci` + `usb-kbd` (sin virtio), exige `kernel: virtio-input none` y `kernel: xhci ready`, ejecuta `input` con `input: name=xhci-kbd`, inyecta `sendkey a` y exige `input: key ok`/`ok`/`status=0`; rechaza `kernel: xhci error`/`input: fail`. Se omite con `XHCI=0` (por defecto), sin `python3`, sin ESP o sin `qemu-xhci`/`usb-kbd`. |
| `ash-smoke.py` | Test de aceptación de ash interactiva: builtins, `ls -l` (modo y tamaño), pipes, `dd`, redirecciones, `/dev/null` y procfs. Se omite con código 0 si falta el fixture busybox. |
| `signal-smoke.py` | Verifica `sig` (`rt_sigaction`, `rt_sigreturn`, `SIG_IGN`) y `Ctrl-C` (byte 0x03) sobre ash; necesita busybox en la imagen. |
| `poll-smoke.py` | Ejecuta `poll` y exige `poll ok`, `epoll ok` y `poll: status=0`; valida `Pending::Poll`/`Epoll`, `epoll_create1`/`epoll_ctl`/`epoll_wait` y la lectura posterior de los pipes. |
| `preempt-smoke.py` | Ejecuta `spin` y exige al menos una línea `kernel: preempt `; no necesita busybox. |
| `fpu-smoke.py` | Ejecuta `fpu` y exige `fpu ok`/`fpu: status=0`; valida `FXSAVE`/`FXRSTOR` y `CR4.OSFXSR`; no necesita busybox. |
| `high-smoke.py` | Ejecuta `highmem` y exige `highmem: ok`/`highmem: status=0`; valida la región alta (base de 64 GiB, 4 GiB), `mmap`/`mprotect`/`munmap`, W+X anónimo privado y transiciones `mprotect` RW/RWX/RX, `EFAULT` y `SIGSEGV`; no necesita busybox y falla si el kernel no soporta la región. |
| `filemap-smoke.py` | Ejecuta `filemap` y exige `filemap: shared rw ok`, `filemap: ok` y `filemap: status=0`; valida `mmap` file-backed sobre tmpfs (`/hello.txt`, con `MAP_SHARED\|PROT_WRITE`, segundo mapping, `msync` y `mprotect` RO->RW) y el `CpioFs` en `/usr` (`/usr/bin/hello-dyn`, donde `MAP_SHARED\|PROT_WRITE` y `mprotect` RO->RW siguen `EINVAL`), con `EINVAL` para `offset` no alineado; con `CpioFs` valida pins en `/proc/meminfo` y exige `filemap: share ok`; el kernel actual monta `/usr` como `CpioFs` y valida `filemap: cpio ok`, pero el smoke sigue aceptando y registrando `filemap: cpio skip` como compatibilidad; no necesita busybox. |
| `fsmeta-smoke.py` | Ejecuta trece comandos `bb` sobre `/tmp/fsmeta` y exige `600:1000:1000:2`, `symbolic link`, el destino `a` y `1234567890`; valida symlink, hard link, rename, chmod, chown y utimensat con `stat`/`readlink` (F3.1-a). Necesita busybox con los applets de metadatos y no se omite si falta el fixture; no necesita `cache/rootfs` ni bash. |
| `fsat-smoke.py` | Ejecuta `fsat` y exige `fsat: ok`/`fsat: status=0`; valida `openat`, `newfstatat`, `mkdirat`, `symlinkat`, `readlinkat`, `linkat`, `renameat`, `fchmodat`, `fchownat`, `utimensat` y `unlinkat` relativos a un `dirfd` real, más `EBADF`, `ENOTDIR` y ruta absoluta con fd inválido (F3.1-b). No necesita busybox ni `cache/rootfs`. |
| `xattrflock-smoke.py` | Ejecuta `xattrflock` y exige `xattrflock: ok`/`xattrflock: status=0`; valida xattrs por fd y por ruta, `XATTR_CREATE`/`XATTR_REPLACE`, `ENODATA`, `flock` `SH`/`EX`/`NB`/`UN`, `dup` compartiendo OFD y bloqueo real con `fork`+`pipe` (F3.1-b). No necesita busybox ni `cache/rootfs`. |
| `mknod-smoke.py` | Ejecuta `mknod` y exige `mknod: ok`/`mknod: status=0`; valida `mknodat` de FIFO y regular, `mknod` absoluto, tipos con `newfstatat`, I/O no bloqueante sobre la FIFO, EOF al cerrar el último escritor y limpieza con `unlinkat`/`AT_REMOVEDIR` (F3.1-c). No necesita busybox ni `cache/rootfs`. |
| `dhcp-smoke.py` | Cliente DHCP del arranque sobre virtio-net legacy y QEMU user-mode: exige `kernel: dhcp lease ip=10.0.2.15 gw=... dns=...`, `cat /etc/resolv.conf` con `nameserver <dns>` si existe y, con `DHCP_FALLBACK=1`, `kernel: dhcp fallback static`. El kernel aplica renovación/rebinding T1/T2; el smoke valida el lease inicial. |
| `net-smoke.py` | Ejecuta `net` y exige `net: ok`/`net: status=0`; valida UDP sobre virtio-net legacy y red user-mode: `socket(AF_INET, SOCK_DGRAM)`, `bind(0.0.0.0:0)`, `getsockname`, `sendto` a `10.0.2.2:45678` y `recvfrom` bloqueante con `ping`/`pong` (F3.2). Requiere el puerto UDP 45678 libre; no necesita busybox ni `cache/rootfs`. |
| `tcp-smoke.py` | Ejecuta `tcp` y exige `tcp: ok`/`tcp: status=0`; valida TCP cliente fiable sobre virtio-net legacy: `socket(AF_INET, SOCK_STREAM)`, `connect` a `10.0.2.2:45679` con reintento `EAGAIN`, `write`/`read` ping/pong y cierre (F3.2). Requiere el puerto TCP 45679 libre; no necesita busybox ni `cache/rootfs`. |
| `tcp-server-smoke.py` | TCP servidor pasivo con `bind`/`listen`/`accept` (`Pending::NetAccept`), `hostfwd` `45682->45679`, `hello\n` y `tcp-server: hello\n`; requiere `userland/build/tcp-server.elf` y el puerto 45682 libre. |
| `e1000e-smoke.py` | F5: arranca con `-netdev user,id=n0 -device e1000e,netdev=n0` y sin virtio-net; exige `kernel: virtio-net none`, `kernel: e1000e mac=... link=up`, `kernel: net device=e1000e`, lease DHCP, `cat /etc/resolv.conf` y el UDP echo del builtin `net` (`net: ok`/`net: status=0`). Requiere el puerto UDP 45678 libre; no necesita busybox ni `cache/rootfs`. La matriz lo activa con `E1000E=1`. |
| `9p-smoke.py` | Ejecuta el share 9p read-write: arranca QEMU/OVMF con `virtio-9p-pci` legacy (`mount_tag=host0`, `security_model=none`), exige la fase de lectura (`ls /host`, `cat /host/hello.txt`, `bb stat -c %F`, `cat /host/subdir/nested.txt`, `9p-ok`) y la fase RW en ash (create/mkdir/symlink/hard link/FIFO/rename/chmod/truncate), y verifica el share en el host al cerrar QEMU (contenido, modo, mtime, `nlink`, ausencia de nombres viejos) (F3.3-c). No necesita fixture propio, pero exige busybox (`bb` y `bb sh`); sin él falla. |
| `persist-smoke.py` | Arranca dos veces la ESP contra el mismo directorio temporal exportado por virtio-9p legacy (`mount_tag=host0`); el kernel monta `/host` y apila `/persist` sobre `/host/root/{lower,upper,work}`. El primer arranque escribe `/persist/file.txt` con `bb sh`; el host exige `root/upper/file.txt` y que `root/lower` no cambie; el segundo arranque lee el archivo. Exige `kernel: persist overlay ok` en ambos arranques (F3.4). Requiere busybox; la matriz lo omite si falta el fixture o `python3`. |
| `xpm-smoke.py` | Arranca la ESP y ejecuta `bb sh /usr/opt/xpm/xpm-local.sh`; exige `xpm 0.1.1`, `XPM-VERSION=0`, `XPM-INSTALL=0`, el symlink `xaudit-link -> xaudit-hello`, el payload `payload` y `XPM-SMOKE-DONE`. El bundle externo `cache/xpm/xpm-local` (`bin/xpm`, `lib/`, `share/*.xp`) lo copia `build.sh` a `/usr/opt/xpm` (F3.4). Necesita busybox (`bb sh`); la matriz omite el paso si falta el fixture y el smoke individual falla si la imagen no lleva el bundle. |
| `xpm-net-smoke.py` | Genera un repositorio `xaudit` desde `cache/xpm/xpm-local/share/xaudit-hello-1.0.0-1-x86_64.xp`, lo sirve en `0.0.0.0:45680` y arranca QEMU con red user-mode y virtio-net legacy. Inyecta `userland/xpm-net.sh` en una copia temporal del initramfs, ejecuta `bb sh` y exige `xpm -Sy`, `-Ss xaudit-hello` e instalación de `xaudit-hello` con `XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, `XPM-NET-INSTALL=0`, `XPM-NET-BIN=0`, `XPM-NET-LINK=0`, `XPM-NET-PAYLOAD=0`, `XPM-NET-DB=0`, la entrada `xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE` (F3.2-a/b); valida binario, symlink, payload y base de datos local. Usa HTTP plano con `sig_level`/`database_sig_level="never"`; no modifica la ESP. Requiere la cache, busybox y el puerto 45680; se omite si faltan la cache o el fixture busybox. |
| `xpm-aur-smoke.py` | Inyecta `cache/xpm/xpm-aur/bin/xpm-aur`, sus bibliotecas y `userland/xpm-aur.sh` en una ESP temporal; exige `xpm-aur 0.1.4`, `--help` con 0 y `XPM-AUR-VERSION=0`/`XPM-AUR-HELP=0`/`XPM-AUR-SMOKE-DONE`. Tier 0 hermético de carga PIE/ABI; el flujo AUR real se validó en el E2E del instalador online y la integración del helper se prueba en `xpm-aur`. |
| `gpg-smoke.py` | Genera clave RSA desechable, anillo `pubring.gpg` legacy, payload firmado y copia manipulada; inyecta `gpg` y su closure de `cache/rootfs` en una ESP temporal y exige `Good signature`, `GPG-GOOD=0`, `GPG-BAD=0` y `GPG-SMOKE-DONE`. |
| `tls-smoke.py` | Genera CA buena/mala y certificado para `10.0.2.2`, sirve HTTPS en `0.0.0.0:45681` con preflight en `127.0.0.1` e inyecta cliente hermético, CA y script en una ESP temporal; exige `TLS-SMOKE=OK`, `TLS-SMOKE-GOOD=0`, `TLS-SMOKE-BAD-CA=0` y `TLS-SMOKE-DONE`. |
| `job-smoke.py` | Ejecuta `job` y exige `job: ok`/`job: status=0`; valida `SIGSTOP` con `WUNTRACED`, `SIGCONT` con `WCONTINUED`, segundo stop y `SIGKILL` por grupo; no necesita busybox. |
| `dyn-smoke.py` | Ejecuta `dyn` y exige `hello dynamic`/`dyn: status=0` y el prompt siguiente; valida `/usr/bin/hello-dyn` (`ET_DYN`, `PT_INTERP` a `/lib64/ld-linux-x86-64.so.2`) a través del loader. Inspecciona el `initramfs.cpio` y falla con un mensaje claro si falta la closure dinámica; no necesita busybox. Se ejecuta por defecto (`DYN=1`) y requiere el loader del Bloque 3. |
| `bash-smoke.py` | Ejecuta `bash` y exige `bash-ok`, `pipe-ok` y `bash: status=0` y el prompt siguiente; valida `/usr/bin/bash -c` con pipe, `cat` y `ls`/`head`, el loader y las bibliotecas readline/ncurses/libcap. Inspecciona el `initramfs.cpio` y falla claro si falta la closure de bash/coreutils; no necesita busybox. Se ejecuta por defecto (`BASH=1`) y requiere el Bloque 4 integrado. |
| `pty-smoke.py` | Ejecuta `pty` y exige `pty-ok`, `pty: ok` y `pty: status=0` y el prompt siguiente; valida `/dev/ptmx`, `TIOCSPTLCK`/`TIOCGPTN`/`TIOCSCTTY`, `/dev/pts/<N>`, `setsid`/`dup2` y `bash -i` con `TERM=dumb`. Inspecciona el `initramfs.cpio` y falla claro si faltan `bin/pty` o la closure de bash; reporta `pty: fail open-master`/`open-slave`/`ptnum`. No necesita busybox. Se ejecuta por defecto (`PTY=1`) y requiere el Bloque 6 integrado. |
| `ptyjob-smoke.py` | Ejecuta `ptyjob` y exige `ptyjob: ok`/`ptyjob: status=0` y el prompt siguiente; valida `bash -i` sobre `/dev/pts/<N>` con `SIGWINCH` (`trap` + `TIOCSWINSZ`), Ctrl-Z, `jobs`, `bg`, `fg`, `kill -9 %1`, `wait` y `exit`. Hace preflight de `bin/ptyjob` y la closure de bash; no envía Ctrl-C. No necesita busybox. Se ejecuta por defecto (`PTYJOB=1`) después del pty. |
| `pthread-smoke.py` | Ejecuta `pthread` y exige `pthread: join ok`, `pthread: cond ok`, `pthread: ok`, `pthread: status=0` y el prompt siguiente; valida `/usr/bin/pthread` (C, glibc dinámica, mutex y condición). Inspecciona el `initramfs.cpio` y falla claro si faltan el fixture, libc o `ld.so`; reporta `pthread: fail <step>` como falta de `CLONE_THREAD`/futex. No necesita busybox. Se ejecuta por defecto (`PTHREAD=1`), se omite si el fixture no se compiló y requiere el Bloque 7 integrado. |
| `virtio-smoke.py` | Arranca con un disco raw temporal de 1 MiB (`KERNEL0!`) y virtio-rng; exige capacidad 2048, sector 0 y `virtio-rng ok`; comprueba que el disco no cambió. El disco no es ext4, así que exige además el flujo normal con `kernel: ext4 none` implícito. |
| `ext4-smoke.py` | Crea una imagen ext4 de 16 MiB con `mkfs.ext4 -d` (`hello.txt`, `subdir/`), la adjunta como virtio-blk legacy y exige `kernel: ext4 mounted`, `ls /mnt`, `cat /mnt/hello.txt` y `kernel: userland exit status=0`; se omite si falta `mkfs.ext4`. |
| `ext4-rw-smoke.py` | Ext4 RW acotado sobre virtio-blk con el fixture `ext4rw` (create/write/mkdir/rename/append/`O_TRUNC`/hard link/symlink/unlink/rmdir); valida con `debugfs` y `e2fsck -fn` si están. |
| `nvme-smoke.py` | Crea una imagen ext4 de 16 MiB (`hello.txt`, `subdir/`), la adjunta como `-device nvme,serial=deadbeef` y exige `kernel: nvme ready`, `kernel: nvme capacity=`, `kernel: nvme block devices nvme0n1`, el builtin `mount` con `mount: status=0`, `ls /mnt`, `cat /mnt/hello.txt`, `write /mnt/nvme-smoke.txt ...`, `sync` y `umount`; al cerrar QEMU valida el fichero con `debugfs` y el FS con `e2fsck -fn`. Se omite si falta `mkfs.ext4`; los checks de host son opcionales (F5). |
| `iommu-smoke.py` | F5: arranca q35 con `-device intel-iommu` y exige `kernel: acpi tables=N dsdt=yes|no ssdt=N`, `kernel: iommu dmar units=N` con `N>0`, `kernel: iommu remap ok`, `kernel: boot ok` y prompt, sin `acpi error`/`iommu error`; repite sin `intel-iommu` y acepta `iommu dmar none` o la ausencia de la línea, rechazando unidades DMAR/remap inesperados. Valida el parseo DRHD/RMRR/ATSR y que el kernel habilita la traducción; quedan context tables de usuario, fault queues, IOTLB avanzado y validación física. Se omite con `IOMMU=0`, sin `python3` o sin `intel-iommu` en QEMU. |
| `iommu-ir-smoke.py` | F5: arranca con `intel-iommu,intremap=on,caching-mode=on` + e1000e y exige `kernel: iommu remap ok`, `kernel: iommu ir ok`, `kernel: iommu domains=N>0`, `e1000e msix=1` e `irq>0`; repite con `intremap=off` y exige ausencia de `iommu ir`. Se activa con `IOMMU=1` e `IOMMU_IR=1`. |
| `aml-poweroff-smoke.py` | F5: exige `kernel: acpi aml objects=N s5=yes`, envía `poweroff`, espera `kernel: acpi poweroff` y que QEMU termine; rechaza `poweroff: ` y pánicos. Se activa con `AML=1` (por defecto). |
| `partition-smoke.py` | Crea dos imágenes de 32 MiB (MBR con `sfdisk` tipo 83 en 2048/32768 y GPT con `sgdisk -n 1:2048:32767 -t 1:8300`), formatea la partición con `mkfs.ext4 -E offset` sin loop/root, valida tabla y magic ext4, y exige `ls /mnt`, `cat /mnt/hello.txt` (`hello from partition`) y el prompt siguiente en cada arranque; con busybox exige además `/dev/vda1` como block special file y el montaje por fuente en `/mnt2`; se omite si faltan `sfdisk`, `sgdisk` o `mkfs.ext4`. |
| `overlay-smoke.py` | Ejecuta `ls /overlay` y `cat /overlay/hello.txt`, entra en ash (`bb sh`), crea `new.txt` (copy-up), crea un symlink y comprueba `readlink`/`stat %F`, fuerza copy-up de metadatos con chmod 640, chown 1000:1000 y `touch @1234567890` sobre archivo/directorio del lower, hace set/remove de xattr (`user.k`), crea un hard link y comprueba `nlink` 2→1, renombra `new.txt` y verifica el nombre viejo, borra `hello.txt` (whiteout `.wh.hello.txt`) y comprueba ENOENT; necesita el fixture busybox (`bb sh` y `setfattr`) y se omite si falta. |
| `__pycache__/` | Caché de Python generada al ejecutar los smokes; no se edita ni se versiona. |

Los smokes de consola comparten el driver de `interactive-smoke.py` mediante
`importlib`. No añadas otro driver ni `pexpect`: usa `QemuSession` y
`AnsiFilter`, y mantén las variables comunes `OVMF_CODE`, `OVMF_VARS`, `QEMU`,
`TIMEOUT`, `ACCEL` y `SERIAL_LOG`.

### `userland/`

| Archivo | Responsabilidad |
|---|---|
| `hello.rs` | Fixture mínimo con `int 0x80` (ABI i386): valida carga de `.data`/`.bss` y la gate de compatibilidad. |
| `shell.rs` | `init` interactivo con ABI `syscall` x86_64. Implementa builtins de consola, archivos, procesos (`fork`, `run`, `spin`, `fpu`, `sig`, `poll`, `highmem`, `filemap`, `fsat`, `xattrflock`, `mknod`, `net`, `tcp`, `drm`, `compositor`, `input`, `job`, `dyn`, `bash`, `pty`, `ptyjob`, `pthread`) y busybox (`bb`, `bsh`). Los builtins `fsat`, `xattrflock`, `mknod`, `net`, `tcp`, `drm`, `compositor` e `input` usan el helper `run_fixture_builtin`. |
| `echo.rs` | `/bin/echo`: `_start` naked, lee `argc`/`argv` del stack inicial SysV y usa `write`/`exit`. |
| `spin.rs` | `/bin/spin`: bucle de usuario de 300M iteraciones sin syscalls; al terminar escribe `spin done`. |
| `fpu.rs` | `/bin/fpu`: carga XMM0..XMM7 con SSE2, los conserva durante 1000 `sched_yield` y un spin, y verifica la copia. |
| `sig.rs` | `/bin/sig`: handler de `SIGUSR1` con restorer naked (`rt_sigreturn`), `SIGTERM` con `SIG_IGN` y salida 0. |
| `polltest.rs` | `/bin/polltest`: bloqueo en `poll(POLLIN, -1)` y `epoll_wait(-1)` hasta que un hijo escribe en un pipe; verifica payload, `events` y `data`, e imprime `poll ok`/`epoll ok`. |
| `highmem.rs` | `/bin/highmem`: `mmap` anónimo en la región alta (base de 64 GiB, 4 GiB), patrón por página, W+X anónimo privado, `mprotect` RW->RWX->RX->RW, `munmap`, hijos que mueren con `SIGSEGV` y `EFAULT` en `write`; imprime `highmem: ok` o `highmem: fail`. |
| `filemap.rs` | `/bin/filemap`: `mmap` file-backed de `/hello.txt` (tmpfs, con `MAP_SHARED\|PROT_WRITE`, segundo mapping, writeback con `msync` y `mprotect` RO->RW) y `/usr/bin/hello-dyn` (`CpioFs` en `/usr`), magic ELF, `EINVAL` para `offset` no alineado y para `MAP_SHARED\|PROT_WRITE`/`mprotect` sobre inodos sin `shared_writable`, pins compartidos con `/proc/meminfo` y `filemap: share ok`; imprime `filemap: shared rw ok`, `filemap: cpio ok`/`filemap: cpio skip`, `filemap: ok` o `filemap: fail`. |
| `fsat.rs` | `/bin/fsat`: abre `/tmp` con `openat(AT_FDCWD, O_DIRECTORY)` y usa ese `dirfd` para `openat`, `newfstatat`, `mkdirat`, `symlinkat`, `readlinkat`, `linkat`, `renameat`, `fchmodat`, `fchownat`, `utimensat` y `unlinkat`; comprueba `EBADF`, `ENOTDIR` y ruta absoluta con fd inválido; imprime `fsat: ok` o `fsat: fail`. |
| `xattrflock.rs` | `/bin/xattrflock`: xattrs por fd (`fsetxattr`/`fgetxattr`/`flistxattr`/`fremovexattr`) y por ruta, `XATTR_CREATE`/`XATTR_REPLACE`, `ENODATA`; `flock` `SH`/`EX`/`NB`/`UN`, `dup` compartiendo OFD y bloqueo real con `fork`+`pipe`; imprime `xattrflock: ok` o `xattrflock: fail`. |
| `mknod.rs` | `/bin/mknod`: `mknodat` de FIFO (`S_IFIFO`) y regular (`S_IFREG`), `mknod` con ruta absoluta, tipos con `newfstatat`, I/O no bloqueante sobre la FIFO, EOF al cerrar el último escritor y limpieza con `unlinkat`/`AT_REMOVEDIR`; imprime `mknod: ok` o `mknod: fail`. |
| `sandbox.rs` | `/bin/sandbox`: namespace de montaje (`unshare`, tmpfs, `open_tree`/`move_mount`/`mount_setattr`), DAC/sticky/`CAP_SYS_ADMIN`, seccomp BPF, file caps/`no_new_privs`, nodo `S_IFSOCK` de AF_UNIX, opciones tmpfs y futex con timeout; imprime `sandbox: <check> ok`, `sandbox: ok` o `sandbox: fail`. |
| `drm.rs` | `/bin/drm` (F4.1): VERSION/GET_CAP/GETRESOURCES/GETCONNECTOR, dumb 256x128, `mmap` compartido, `ADDFB2`/`SETCRTC`/`PAGE_FLIP` y teardown; marcadores `drm: version ok`/`dumb ok`/`map ok`/`flip ok`/`ok`. |
| `input.rs` | `/bin/input` (F4.2b): evdev `EVIOCGVERSION`/`EVIOCGID`/`EVIOCGNAME`/`EVIOCGBIT`, `poll(POLLIN)` y espera de `KEY_A`; marcadores `input: name=`/`bits ok`/`key ok`/`ok`. |
| `compositor.rs` | `/bin/compositor` (F4.3): bump allocator `no_std` de 16 MiB, `Compositor` de `kernel-gfx`, escena terminal/editor/monitor 640x400, copia al dumb buffer con `pitch / 4`, `ADDFB2`/`SETCRTC`/`PAGE_FLIP` y verificación de bordes/títulos/texto desde el mapping; imprime `compositor: drm ok`/`render ok`/`flip ok`/`ok` o `fail step=<n>`. |
| `ext4rw.rs` | `/bin/ext4rw`: fixture de ext4 RW acotado (remonta RW, crea/escribe, mkdir, rename, append, `O_TRUNC`, hard link, symlink, unlink y rmdir). |
| `user-compositor.ld` | Linker script del compositor: layout de `user.ld` más `.arena` NOBITS de 16 MiB en `0x0000001006000000`, asignada a `PT_NULL` para que el cargador no la mapee; el fixture la materializa con `mmap(MAP_FIXED)`. |
| `net.rs` | `/bin/net`: UDP sobre `10.0.2.2:45678` (QEMU user-mode): `socket(AF_INET, SOCK_DGRAM)`, `bind(0.0.0.0:0)`, `getsockname`, `sendto` de `ping` y `recvfrom` bloqueante de `pong`; imprime `net: ok` o `net: fail`. |
| `tcp.rs` | `/bin/tcp`: TCP cliente contra `10.0.2.2:45679`: `socket(AF_INET, SOCK_STREAM)`, `connect` con reintento `EAGAIN`, `write` de `ping`, `read` bloqueante de `pong` y cierre; imprime `tcp: ok` o `tcp: fail`. |
| `tcp-server.rs` | `/bin/tcp-server`: TCP servidor pasivo en `0.0.0.0:45679` (`bind`/`listen`/`accept` y `Pending::NetAccept`), lee `hello\n`, responde `tcp-server: hello\n` y cierra; marcadores `tcp-server: ok`/`fail`. |
| `job.rs` | `/bin/job`: hijo en spin, `setpgid`, `SIGSTOP`/`WUNTRACED`, `SIGCONT`/`WCONTINUED`, segundo stop y `SIGKILL` por grupo; imprime `job: ok` o `job: fail`. |
| `pty.rs` | `/bin/pty`: abre `/dev/ptmx`, desbloquea con `TIOCSPTLCK`, obtiene `N` con `TIOCGPTN`, abre `/dev/pts/<N>`, hace `setsid`/`TIOCSCTTY`/`dup2` en el hijo y ejecuta `bash -i`; el padre escribe `echo pty-ok`, lee con `poll` y cosecha; imprime `pty: ok` o `pty: fail <step> [<errno>]`. |
| `ptyjob.rs` | `/bin/ptyjob`: igual que `pty` pero con `bash -i` y `PS1=job$ `; valida `SIGWINCH` con `trap` y `TIOCSWINSZ`, Ctrl-Z, `jobs`, `bg`, `fg`, `kill -9 %1` y `exit`; imprime `ptyjob: ok` o `ptyjob: fail <step> [<errno>]`. |
| `pthread.c` | `/usr/bin/pthread`: fixture C con glibc dinámica; dos hilos incrementan un contador con mutex 10000 veces cada uno, `pthread_join` y comprobación de 20000, y condición con `signal`/`wait`; imprime `pthread: join ok`/`cond ok`/`ok` o `pthread: fail <step>`. |
| `xpm-local.sh` | Script guest versionado de F3.4: escribe la configuración de `xpm`, ejecuta `xpm --version`, instala el paquete `.xp` en una raíz temporal (`/tmp/xpmsmoke/root`), comprueba el symlink y el payload e imprime `XPM-SMOKE-DONE`. `build.sh` lo copia a `/usr/opt/xpm` cuando existe el bundle externo. |
| `xpm-net.sh` | Script guest versionado de F3.2-a/b: configura la raíz temporal `/tmp/xpmnet`, el repositorio `xaudit` en `http://10.0.2.2:45680` y `sig_level`/`database_sig_level = "never"`, ejecuta `xpm -Sy`, `xpm -Ss xaudit-hello` e instalación de `xaudit-hello`, imprime `XPM-NET-SYNC=<code>`, `XPM-NET-SEARCH=<code>`, `XPM-NET-INSTALL=<code>`, `XPM-NET-BIN=<code>`, `XPM-NET-LINK=<code>`, `XPM-NET-PAYLOAD=<code>`, `XPM-NET-DB=<code>` y `XPM-NET-SMOKE-DONE`, y verifica binario, symlink, payload y base de datos local. `xpm-net-smoke.py` lo inyecta en una copia temporal del initramfs; `build.sh` no lo empaqueta. |
| `xpm-aur.sh` | Script guest versionado del tier 0 de `xpm-aur`: fija `LD_LIBRARY_PATH=/usr/opt/xpm/lib`, ejecuta `xpm-aur --version`/`--help` e imprime `XPM-AUR-VERSION=<code>`, `XPM-AUR-HELP=<code>` y `XPM-AUR-SMOKE-DONE`. Lo inyecta `xpm-aur-smoke.py`; `build.sh` no lo empaqueta. |
| `gpg-smoke.sh` | Script guest de firmas GPG: verifica el payload bueno y la copia manipulada con el anillo legacy e imprime `GPG-GOOD=0`, `GPG-BAD=0` y `GPG-SMOKE-DONE`. Lo inyecta `gpg-smoke.py`; `build.sh` no lo empaqueta. |
| `tls-smoke.sh` | Script guest de TLS verificado: obtiene el payload con la CA buena y rechaza la CA incorrecta; imprime `TLS-SMOKE-GOOD=0`, `TLS-SMOKE-BAD-CA=0` y `TLS-SMOKE-DONE`. Lo inyecta `tls-smoke.py`; `build.sh` no lo empaqueta. |
| `user.ld` | Script de enlace: base `0x400000`, `ENTRY(_start)`, `PT_LOAD` R-X y RW, `.bss` al final del segmento RW. |
| `build.sh` | Compila `kernel-gfx` como rlib no_std y los fixtures `hello`, `shell`, `echo`, `spin`, `fpu`, `sig`, `polltest`, `highmem`, `filemap`, `fsat`, `xattrflock`, `mknod`, `sandbox`, `ext4rw`, `net`, `tcp`, `tcp-server`, `drm`, `input`, `job`, `pty`, `ptyjob` y `compositor` (este último si hay rlib); si hay `gcc`/`cc` y `cache/rootfs`, compila `pthread.c -O2 -pthread`, lo empaqueta como `usr/bin/pthread` y valida su intérprete/`NEEDED`; copia la closure dinámica mínima de `cache/rootfs` (hello-dyn y bash/coreutils) si existe; si existe `cache/xpm/xpm-local`, copia el binario, las bibliotecas, el `.xp` y `xpm-local.sh` a `/usr/opt/xpm` (no copia `xpm-net.sh` ni `xpm-aur.sh`/`gpg-smoke.sh`/`tls-smoke.sh`, que inyectan sus smokes); crea el staging, copia `bin/ext4rw` y empaqueta `newc` con `bsdcpio`/`cpio`, verificando entry, segmentos y contenido (la lista comprobada incluye `bin/fsat`, `bin/xattrflock`, `bin/mknod`, `bin/sandbox`, `usr/bin/sandbox`, `bin/net`, `bin/tcp`, `bin/tcp-server`, `bin/drm`, `bin/input`, `bin/job`, `bin/pty`, `bin/ptyjob` y `bin/compositor` cuando hay rlib; `bin/ext4rw` se copia aunque no figure en la lista de comprobación del cpio). |
| `build/` | Salida generada: `.elf` (incluidos `fsat.elf`, `xattrflock.elf`, `mknod.elf`, `sandbox.elf`, `ext4rw.elf`, `net.elf`, `tcp.elf`, `tcp-server.elf`, `drm.elf`, `input.elf`, `compositor.elf`, `job.elf`, `pty.elf` y `ptyjob.elf`), `initramfs.cpio`, `initramfs-root/`, la closure de `cache/rootfs` (hello-dyn y bash/coreutils), el bundle `cache/xpm/xpm-local` en `usr/opt/xpm` y, si existe, `busybox`. Ignorado por git. |
| `README.md` | Contrato de los fixtures: layout ELF, ABI de syscalls, builtins, stack inicial y verificación manual. |

`build/busybox` es un fixture opcional que el usuario deja manualmente. No se
descarga ni se versiona; `build.sh` lo copia a `bin/busybox` y crea los 36
symlinks de `APPLETS` solo si existe, incluidos los de metadatos `chmod`,
`chown`, `readlink`, `stat` y `touch`. El kernel mantiene su propia lista de
entradas ejecutables en `/bin` (fuera de este repo), que incluye estos
applets, para que `ash` las vea con `stat`; `fsmeta-smoke.py` las ejecuta con
`bb <applet>`.

`cache/rootfs` (en la raíz del workspace, fuera de este repo) es la cache del
rootfs Arch de pruebas. `build.sh` no la copia entera: cuando existe, toma solo
la closure dinámica mínima (`usr/bin/hello-dyn`, los `ld-linux-x86-64.so.2` de
`lib64/` y `lib/`, `usr/lib/libc.so.6` y, si están,
`usr/lib/ld-linux-x86-64.so.2` y `usr/lib/libm.so.6`) más la closure de
bash/coreutils del Bloque 4 (`usr/bin/bash`, `ls`, `cat`, `grep`, `sort`,
`wc`, `head`, `env`, `id`, `uname`, `echo`, `pwd`, `true`, `false`, `sleep` y
`usr/lib/libreadline.so.8`, `libncursesw.so.6`, `libcap.so.2`,
`libpcre2-8.so.0`, solo los que existan) con `cp -a`, y la verifica en el cpio.
El kernel actual monta `/usr`, `/lib` y `/lib64` como `CpioFs`; el smoke
`filemap` valida `filemap: cpio ok`/`share ok`, aunque sigue aceptando
`filemap: cpio skip` como compatibilidad si no encuentra el montaje.
`dyn-smoke.py`, `bash-smoke.py` y `pty-smoke.py` son más estrictos e
inspeccionan el cpio para exigir la closure de hello-dyn, la de bash/coreutils
y `bin/pty` con la closure de bash, respectivamente; `fsat`, `xattrflock`,
`mknod`, `sandbox`, `ext4rw`, `net`, `tcp`, `tcp-server`, `drm`, `input`,
`job`, `pty` y `ptyjob` se empaquetan siempre como `bin/fsat`,
`bin/xattrflock`, `bin/mknod`, `bin/sandbox`, `bin/ext4rw`, `bin/net`,
`bin/tcp`, `bin/tcp-server`, `bin/drm`, `bin/input`, `bin/job`, `bin/pty` y
`bin/ptyjob` (más `usr/bin/sandbox` para el sandbox).
`pthread.elf` no viene de
`cache/rootfs`: lo genera `build.sh` con `gcc`/`cc -O2 -pthread` cuando la cache
existe y lo exige `pthread-smoke.py` junto con libc y `ld.so`.

`cache/xpm/xpm-local` (también fuera del repo) es el fixture externo de los
smokes `xpm` y `xpm-net`: aporta el binario `bin/xpm`, las bibliotecas de `lib/`
y el paquete `share/*.xp`. `build.sh` los copia a `usr/opt/xpm` junto con el
script versionado `userland/xpm-local.sh` y exige esas entradas en el cpio. Si
la cache no existe, el cpio sigue siendo válido, `build.sh` avisa y la matriz
omite los pasos `xpm` y `xpm-net`; el smoke individual de `xpm` no hace
preflight y falla si la imagen no lleva el bundle, y el de `xpm-net` se omite
si falta la cache o el fixture busybox. `userland/xpm-net.sh` se versiona pero
no se empaqueta: `xpm-net-smoke.py` lo inyecta en una copia temporal del
initramfs para no alterar la ESP. `cache/xpm/xpm-aur/bin/xpm-aur` (con sus
bibliotecas en `cache/xpm/xpm-local/lib` o `cache/xpm/bundle/lib`) es el
fixture externo de `xpm-aur-smoke.py`, que inyecta también
`userland/xpm-aur.sh`; `xpm-aur` tier 0 no ejecuta RPC AUR ni builds (el flujo
AUR real se validó en el E2E del instalador online y la integración del helper
se prueba en el repo externo `xpm-aur`). `gpg`/`tls` usan fixtures locales y
`userland/gpg-smoke.sh`/`userland/tls-smoke.sh`, inyectados en una ESP
temporal.

## 3. Dónde añadir código nuevo

### Un smoke nuevo

1. Crea el script en `qemu/`:
   - shell: `qemu/<nombre>-smoke.sh` siguiendo `boot-smoke.sh` (ESP o imagen,
     `set -euo pipefail`, timeout, cleanup);
   - consola interactiva: `qemu/<nombre>-smoke.py` reutilizando
     `interactive-smoke.py` con `importlib` y el driver `QemuSession`.
2. Acepta el mismo contrato de argumentos y entorno que los demás:
   `[ESP_DIR]` (por defecto `esp/` del workspace), `OVMF_CODE`, `OVMF_VARS`,
   `QEMU`, `TIMEOUT`, `ACCEL` y `SERIAL_LOG` opcional.
3. Si necesita un binario o comportamiento nuevo, añade el fixture en
   `userland/` (ver abajo) y actualiza su README.
4. Regístralo en `qemu/matrix-smoke.sh` con una variable de omisión
   (`<NOMBRE>=1` por defecto, `0` lo omite), el mismo `TIMEOUT` y `ACCEL=tcg`;
   actualiza `qemu/README.md`, el índice `docs/README.md`, `docs/tecnica.md`,
   el índice `docs/tecnica/03-smokes.md`, la subpágina correspondiente de
   `docs/tecnica/03-smokes/`, `userland/README.md` (si trae fixture) y la tabla
   de `ci/README.md`.
   `job-smoke.py` y `ptyjob-smoke.py` son los ejemplos F2.1:
   `job` usa `/bin/job` y `ptyjob` hace preflight del cpio. `ext4-smoke.py` es
   el ejemplo F3 que comprueba `mkfs.ext4` y sale con 0 si falta;
   `partition-smoke.py` hace lo mismo con `sfdisk`, `sgdisk` y `mkfs.ext4`;
   `overlay-smoke.py` es el ejemplo F3 que necesita el fixture busybox y se
   omite si falta; `fsmeta-smoke.py` es el ejemplo F3.1-a que usa `bb` y falla
   si faltan busybox o los applets de metadatos. `fsat-smoke.py`,
   `xattrflock-smoke.py` y `mknod-smoke.py` son los ejemplos F3.1-b/F3.1-c con
   fixture estático propio, builtin que usa `run_fixture_builtin` y sin
   busybox ni `cache/rootfs`; `net-smoke.py`, `tcp-smoke.py` y
   `e1000e-smoke.py` son los ejemplos
   F3.2 que añaden un servidor de host en un puerto fijo y virtio-net legacy;
   `9p-smoke.py` es el ejemplo F3.3-c que añade un share temporal read-write y
   `virtio-9p-pci` legacy; usa busybox (`bb` y `bb sh`) y verifica el share en
   el host al cerrar QEMU. `persist-smoke.py` es el ejemplo F3.4 de dos
   arranques sobre el mismo share 9p y verificación de `/persist` en el host;
    `xpm-smoke.py` es el ejemplo F3.4 de fixture externo opcional
    (`cache/xpm/xpm-local`) que la matriz omite si falta y que el smoke
    individual no omite; `xpm-net-smoke.py` es el ejemplo F3.2-a/b que combina
    un servidor HTTP de host en un puerto fijo, QEMU user-net, virtio-net
    legacy y la inyección de un script guest en una copia temporal del
    initramfs, sin tocar la ESP versionada; sirve un repositorio local, instala
    `xaudit-hello` con `sig_level`/`database_sig_level="never"` y valida los
    marcadores `XPM-NET-SYNC=0`/`SEARCH=0`/`INSTALL=0`/`BIN=0`/`LINK=0`/
    `PAYLOAD=0`/`DB=0`/`XPM-NET-SMOKE-DONE`, además de binario, symlink,
    payload y base de datos local. `xpm-aur-smoke.py`, `gpg-smoke.py` y
    `tls-smoke.py` son los ejemplos de inyección de un binario/closure y
    fixture externos sin modificar la ESP versionada.
5. Si el smoke debe correr en la validación local, añádelo a
   `ci/README.md` y al criterio de merge local; no hay CI remoto ni se activa
   `ci/github-actions.yml`.

### Un fixture de userland nuevo

1. Crea `userland/<nombre>.rs` con `#![no_std]`, `#![no_main]`, `_start` y
   panic handler; usa `user.ld` y el ABI `syscall` (o `int 0x80` solo si el
   fixture prueba esa entrada). La excepción es un fixture C con libc como
   `pthread.c`: se declara la dependencia de `gcc`/`cc`, se compila aparte y se
   omite con aviso si falta el compilador o la cache. `job.rs` y `ptyjob.rs` son
   los ejemplos de F2.1: estáticos, sin busybox y con marcadores `job:`/
   `ptyjob:`. `fsat.rs`, `xattrflock.rs` y `mknod.rs` son los ejemplos de
   F3.1-b/F3.1-c: fixtures estáticos con builtin propio y marcadores
   `fsat:`/`xattrflock:`/`mknod:`. `net.rs` y `tcp.rs` son los ejemplos F3.2:
   sockets `AF_INET` (`SOCK_DGRAM`/`SOCK_STREAM`), buffers de usuario y
   ping/pong contra la red user-mode de QEMU.
2. Añade el programa a la lista `for program in ...` de `userland/build.sh`,
   a la copia del staging (`init` o `bin/<nombre>`) y a la verificación del
   cpio.
3. Si el fixture debe ejecutarse desde la shell, añade el builtin o el argv
   correspondiente en `shell.rs` y actualiza `userland/README.md`.
4. Añade o amplía el smoke de `qemu/` que lo ejercita; no lo pruebes solo con
   inspección manual.

### Un applet de busybox nuevo

1. Añádelo a `APPLETS` en `userland/build.sh`; el script crea el symlink
   `bin/<applet> -> busybox` y lo verifica en el cpio cuando existe
   `build/busybox`.
2. Añade la entrada ejecutable equivalente a la lista `/bin` del kernel
   (`src/vfs/`, fuera de este repo) para que `ash` la resuelva con `stat`.
3. Ejercítalo desde un smoke con `bb <applet>` o desde `bb sh`, y actualiza
   `userland/README.md` si cambia el contrato del fixture.

### Una línea serie obligatoria nueva

Actualiza la lista de patrones de `qemu/boot-smoke.sh`, la tabla de líneas de
`ci/README.md` y el ejemplo de salida del README si cambia el contrato. No
hagas que un patrón informativo rompa el smoke sin documentarlo.

### CI

No hay CI remoto: toda la matriz y las verificaciones se ejecutan en local.
`ci/README.md` documenta la matriz F0/L0 y `ci/github-actions.yml` es un boceto
histórico no activo; no debe copiarse ni crearse workflows que se disparen
solos. Si se conserva un workflow, queda limitado a `workflow_dispatch` manual y
no se usa como gate ni como dependencia. Un paso nuevo se documenta en
`ci/README.md`, `docs/README.md` y el ejecutor local; respeta Rust 1.100.0,
build offline, QEMU/OVMF, `python3` y ausencia de red externa salvo el job
explícito de pacman. Los smokes `net`/`tcp` usan la red user-mode local de QEMU
y puertos del host (sin Internet ni DNS externo).

## 4. Dónde van los tests

- **Tests de host**: en cada crate del workspace (`kernel-*`), no aquí.
- **Self-tests de guest**: en el kernel, no aquí.
- **Tests e2e**: en `qemu/`; son la razón de ser de este repo.
- **Fixtures**: en `userland/`; se compilan y empaquetan con `build.sh`.
- No hay `Cargo.toml` ni tests de `cargo` en `kernel-tests`. No añadas un crate
  solo para probar scripts: usa los smokes y `ci/`.

## 5. Qué no debe entrar

- Código del kernel, drivers o librerías internas; este repo solo prueba el
  sistema desde fuera.
- Crates o dependencias externas para los smokes; Python debe usar solo la
  biblioteca estándar y bash las herramientas del sistema.
- `busybox` versionado, binarios descargados, initramfs generados o `.elf`.
- El bundle `cache/xpm/xpm-local`, el binario `xpm`, `cache/xpm/xpm-aur` y los
  binarios/closure de `gpg`/TLS; solo se versionan los scripts
  `userland/xpm-local.sh`, `userland/xpm-net.sh`, `userland/xpm-aur.sh`,
  `userland/gpg-smoke.sh` y `userland/tls-smoke.sh`.
- Logs, screenshots, `target/`, `__pycache__/` o `userland/build/`.
- Rutas locales absolutas en scripts o documentación (usa rutas relativas al
  workspace o variables de entorno).
- Smokes que necesiten red externa, salvo el job explícito de pacman
  documentado en `ci/`. La red user-mode local de QEMU (`net`/`tcp`) sí entra:
  no sale a Internet y usa puertos del host.

## 6. Artefactos generados e ignorados

| Ruta | Origen | Estado |
|---|---|---|
| `userland/build/` | `userland/build.sh` | Ignorado por `.gitignore`; incluye `.elf` (también `fsat.elf`, `xattrflock.elf`, `mknod.elf`, `sandbox.elf`, `ext4rw.elf`, `net.elf`, `tcp.elf`, `tcp-server.elf`, `drm.elf`, `input.elf`, `compositor.elf`, `job.elf`, `pty.elf`, `ptyjob.elf`), `initramfs.cpio`, `initramfs-root/` (con `usr/opt/xpm` si existe el bundle), `busybox` opcional y el bundle xpm copiado. |
| `qemu/__pycache__/` | Python al importar los smokes | Ignorado. |
| `target/` | Cargo/xtask | Ignorado. |
| `target/kernel-tests/*.log` | `matrix-smoke.sh` | Logs de boot TCG/KVM y variables OVMF temporales. |
| `esp/` | `cargo xtask image` (raíz del workspace) | Fuera de este repo; no se versiona. |
| `/tmp/kernel-xpm-net-*` | `xpm-net-smoke.py` | Temporal con la copia de la ESP, el repositorio `xaudit` y la config; se borra siempre y no toca `esp/`. |
| `/tmp/kernel-*.log`, `/tmp/kernel-screenshot.*` | Smokes y `cargo xtask screenshot` | Temporales del sistema; no forman parte del repo. |

Si un artefacto nuevo debe conservarse para depuración, documéntalo en
`ci/README.md` y añade el patrón a `.gitignore`; no lo dejes como archivo
versionado.
