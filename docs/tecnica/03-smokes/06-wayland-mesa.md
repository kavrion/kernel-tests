# 06 — Wayland genérico y Mesa llvmpipe (F4.4)

Parte de la [documentación técnica](../../tecnica.md) de `kernel-tests` y del
[catálogo de smokes](../03-smokes.md).

Esta página describe el laboratorio local de `cache/f6`, los smokes
`qemu/mesa-smoke.py` y `qemu/wayland-smoke.py`, las variables de entorno y los
bloqueos actuales del kernel. El criterio es Wayland/Linux genérico: DRM/KMS,
libdrm, GBM, EGL/GLES con Mesa llvmpipe, libinput/libseat, Wayland,
systemd/logind, D-Bus, xkbcommon y fontconfig. No hay dependencia de Hyprland ni
de un compositor concreto; `weston --backend=headless` es solo el compositor de
referencia del laboratorio.

## 1. Laboratorio y reproducibilidad

| Artifact | Ruta | Notes |
|---|---|---|
| Rootfs Arch de laboratorio | `cache/f6/arch-rootfs/` | systemd 262, glibc 2.44, dbus-broker, pacman; se le añade la pila gráfica y los probes. |
| Imagen ext4 | `cache/f6/arch-rootfs.img` | 2 GiB, etiqueta `f6rootfs`, ~1.1 GiB usados tras instalar la pila. |
| Backup de imagen | `cache/f6/arch-rootfs.img.pre-wayland` | Copia dispersa de la imagen anterior a la instalación. |
| Backup del árbol | `cache/f6/arch-rootfs.pre-wayland/` | Referencia para calcular altas/upgrades del manifiesto. |
| Instalador | `cache/f6/install-wayland-lab.sh` | Reproducible; `--no-image` omite `build-rootfs-img.sh`. |
| Config pacman del lab | `cache/f6/wayland-pacman.conf` | `SigLevel = Never` solo para este rootfs local; mirror `geo.mirror.pkgbuild.com`. |
| Caché de paquetes | `cache/f6/pkgcache/` | Fuera del rootfs; se enlaza con bind mount durante la transacción. |
| Manifiesto de paquetes | `cache/f6/wayland-packages.txt` | Solicitados, clausura de dependencias y delta frente al backup, con versiones exactas. |
| Log de instalación | `cache/f6/logs/wayland-pacman.log` | Salida de pacman y hooks. |
| Probes C | `cache/f6/probes/src/` | `mesa_probe.c`, `wl_shm_probe.c`, `gap_probe.c`. |
| Binarios y scripts | `cache/f6/probes/bin/`, `cache/f6/probes/rootfs/usr/local/bin/` | Se copian a `/usr/local/bin/` dentro del rootfs. |
| Helper de ejecución local | `cache/f6/guest-run.py` | Arranca la imagen, hace chroot y ejecuta una orden; escribe el script por `write` en trozos por el límite de 128 bytes de argumento del shell del kernel. |
| Wrappers | `cache/f6/run-mesa-smoke.sh`, `cache/f6/run-wayland-smoke.sh` | KVM por defecto y log en `cache/f6/logs/`. |

`install-wayland-lab.sh` no necesita root en el host: ejecuta el `pacman` del
rootfs como root de un user namespace (`unshare -Urm`) con `chroot`, monta en
ese namespace privado la configuración de pacman y `pkgcache`, y expone
temporalmente `/dev/null`, `/dev/zero`, `/dev/random` y `/dev/urandom` para los
hooks. Después compila los probes con `gcc`, los instala en el rootfs, genera
`wayland-packages.txt` y reconstruye la imagen con `build-rootfs-img.sh`
(`fakeroot` + `chown -R 0:0` + `mkfs.ext4 -d`). Requiere `unshare`, `chroot`,
`gcc`, `python3`, `fakeroot`, `mkfs.ext4` y `e2fsck` en el host.

El paquete `seatd` aporta `libseat.so`; `mesa-utils` aporta `eglinfo`,
`es2_info` y `glxinfo`; `ttf-dejavu` y `xkeyboard-config` cubren fuentes y
teclado. Mesa 26.3.1 usa `libgallium-26.3.1-arch1.3.so` (54 MiB, 55.2 MiB de
span de VA) y `libLLVM.so.23.1` (165 MiB, 165.4 MiB de span).

## 2. Paquetes instalados

Solicitados (versión instalada): `mesa 1:26.3.1-3`, `libdrm 2.4.134-1`,
`wayland 1.26.0-1`, `wayland-protocols 1.50-1`, `libinput 1.32.0-2`,
`seatd 0.9.3-1`, `xkeyboard-config 2.49-1`, `fontconfig 2:2.18.4-1`,
`freetype2 2.15.0-1`, `ttf-dejavu 2.37+18+g9b5d1b2f-8`, `expat 2.11.0-1`,
`libffi 3.8.3-1`, `libxkbcommon 1.13.3-1`, `weston 15.0.1-3`,
`wayland-utils 1.3.0-1`, `mesa-utils 9.0.0-7`.

La transacción instala o actualiza 78 paquetes (incluye `cairo`, `colord`,
`libglvnd`, `llvm-libs 23.1.7-1`, `pango`, `pixman`, `polkit`, `seatd`,
`spirv-tools`, `vulkan-icd-loader`, etc.) y actualiza `expat` y `libffi`. La
lista exacta con versiones, la clausura transitiva y el delta están en
`cache/f6/wayland-packages.txt`. El rootfs conserva las versiones base de
systemd/glibc del bootstrap; no se ejecutó una actualización completa del
sistema.

## 3. `qemu/mesa-smoke.py`

**Qué valida.** Arranca el ESP con el kernel release y la imagen del lab como
virtio-blk (o NVMe con `ROOTFS_BUS=nvme`), monta `/mnt`, `/proc`, `/sys`,
`/dev`, `/dev/pts`, `/dev/shm` y `/run`, entra con `chroot` y ejecuta
`/usr/local/bin/mesa-lab-probe.sh`. El probe (`mesa_probe`) hace `dlopen` de
`libEGL_mesa.so.0` (diagnóstico), `libEGL.so.1` y `libGLESv2.so.2`, crea un
display EGL surfaceless (`EGL_PLATFORM_SURFACELESS_MESA`, con fallback a
pbuffer), un contexto GLES2, un FBO RGBA8/RGBA4, hace
`glClearColor(0.0, 0.5, 1.0, 1.0)` + `glClear` y lee un píxel con
`glReadPixels`, esperando `(0, 128, 255, 255)` con tolerancia. El script exporta
`EGL_PLATFORM=surfaceless`, `LIBGL_ALWAYS_SOFTWARE=1`,
`GALLIUM_DRIVER=llvmpipe` y `LP_NUM_THREADS=1` (override con `MESA_LAB_*`).
`eglinfo -B -p surfaceless` se ejecuta como evidencia adicional si existe.

**Marcadores exigidos.** `mesa-probe: EGL initialised`, `mesa-probe: context
created`, `mesa-probe: renderer = ... (llvmpipe|softpipe)`, `mesa-probe: pixel
ok`, `mesa-probe: OK` y `mesa-lab: OK`.

**Entorno.** `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `ROOTFS_IMG`, `ROOTFS_BUS`
(`virtio` por defecto), `TIMEOUT` (240 s), `ACCEL` (`kvm` si `/dev/kvm` es
usable, si no `tcg`), `SERIAL_LOG` (por defecto
`cache/f6/logs/mesa-smoke.log`) y `QEMU_EXTRA_ARGS`.

**Resultado actual (kernel release del 2026-12-15, tras wave-1).** Falla antes
de crear EGL:

```text
kernel> exec /bin/bash /usr/local/bin/mesa-lab-probe.sh
mesa-probe: libEGL_mesa load failed: libLLVM.so.23.1: failed to map segment from shared object
mesa-probe: platform display failed (egl error 0x300c), falling back to eglGetDisplay
mesa-probe: no EGL display (errno=2 No such file or directory, egl 0x300c)
mesa-lab: eglinfo: eglinfo: eglInitialize failed
mesa-lab: FAIL
```

Log: `cache/f6/logs/mesa-smoke-kvm2.log`. La causa es la ventana de VA alta de
usuario (ver §5): `libgallium` (55.2 MiB) y `libLLVM` (165.4 MiB) no caben
juntas en el presupuesto de mmap medido (`mmap-max-mib=208`). En cambio, el
mismo rootfs en chroot sobre el kernel del host pasa el probe completo con
`renderer = llvmpipe`, `pixel ok` y `mesa-lab: OK`
(`cache/f6/logs/host-chroot-wayland-mesa.log`), lo que valida el probe y el
script de laboratorio.

Tras el bloque wave-1 (mremap/fchdir/splice/ioprio, `EPOLLET`/`EPOLLONESHOT`,
inotify real y `renderD128` en el kernel) el bloqueo de Mesa no cambia: sigue
siendo la ventana de VA de 256 MiB y `MAX_VMAS = 256`. El kernel ya tiene
`mremap` (25), `fchdir` (81), `splice` (275), `ioprio_set`/`ioprio_get`
(251/252), epoll edge/oneshot y ambos nodos DRM (`card0`/`renderD128`); las
opciones `tmpfs mode=`/`size=` están implementadas en `kernel-fs` y el montaje
clásico de `kernel` ya las reenvía, pero `fsconfig` (ruta de la API nueva)
sigue creando `Tmpfs::new()` sin aplicar las opciones de cadena.

## 4. `qemu/wayland-smoke.py`

**Qué valida.** Arranca el ESP y la imagen del lab, ejecuta los mismos
pre-montajes que el modo `F6_SYSTEMD_NOCONTAINER=1` de `f6-rootfs-smoke.py` y
lanza `systemd` 262 como PID 1 en modo host (sin `container=docker`), con
`LD_PRELOAD=/usr/local/lib/f6-sysconf.so` por defecto. Responde por la consola
serie las consultas de terminal de systemd (XTGETTCAP, CSI 18 y CPR), espera el
prompt de login serie (`[root@kavrion ~]# `) y ejecuta
`/usr/local/bin/wayland-lab-probe.sh`. Por defecto añade
`virtio-gpu-pci,disable-legacy=on`, `virtio-keyboard-pci` y
`virtio-mouse-pci` para que logind cree `seat0` por la vía gráfica genérica;
`WAYLAND_SMOKE_DEVICES=0` los quita.

El probe de sesión valida, sin compositor específico:

| Check (`WLCHK-*`) | Qué hace |
|---|---|
| `session-env` | `XDG_RUNTIME_DIR` y `XDG_SESSION_ID` presentes en el shell de login. |
| `session-runtime` | El `XDG_RUNTIME_DIR` creado por logind es tmpfs, 0700 y de uid 0 antes de tocar nada. |
| `runtime-dir` | Tras el fallback de laboratorio (`chmod 700`), el directorio es tmpfs 0700 y admite escritura. |
| `logind` | `systemctl is-active systemd-logind.service`. |
| `seat` | `loginctl list-seats` (o `busctl` a logind) contiene `seat0`. |
| `user-manager` | Existe `/run/user/0/systemd/private` y `systemctl --user is-system-running` responde `running` o `degraded`; también muestra el estado de `user@0.service` y `user-runtime-dir@0.service`. |
| `user-bus` | Prueba el socket de usuario de systemd `/run/user/0/bus`; si no existe, arranca un `dbus-daemon --session` independiente y lista el bus con `busctl`. |
| `weston-headless` | Arranca `weston --backend=headless --renderer=pixman --shell=kiosk --socket=wayland-lab --idle-time=0 --no-config`; no depende de `/dev/dri`. |
| `wayland-info` | `wayland-info` contra el socket de weston; exige `wl_compositor` y `wl_shm`. |
| `wl-shm` | `wl_shm_probe`: `memfd_create` + `F_ADD_SEALS` + `ftruncate` + dos `mmap(MAP_SHARED)` con visibilidad compartida, `wl_shm_create_pool`, `wl_shm_pool_create_buffer` XRGB8888, `wl_surface.attach/damage/commit` y `wl_display_roundtrip`. |
| `gap-probe` | Ejecuta `gap_probe` y deja las líneas `gap:` en el log. |

`wayland-lab-probe.sh` imprime `WLCHK-<nombre>=ok|fail`, `WLCHK-summary-failures=<n>`
y `WLCHK-DONE=ok`. El smoke exige todos los checks por defecto
(`session-env`, `session-runtime`, `runtime-dir`, `logind`, `seat`,
`user-manager`, `user-bus`, `weston-headless`, `wayland-info`, `wl-shm`) y
falla enumerando los que no están en `ok`, las líneas de `Assertion`/mapeo de
librerías y los `kernel: enosys <n>` encontrados.

**Entorno.** `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `ROOTFS_IMG`, `ROOTFS_BUS`,
`TIMEOUT` (300 s), `ACCEL`, `SERIAL_LOG` (por defecto
`cache/f6/logs/wayland-smoke.log`), `WAYLAND_SMOKE_DEVICES`,
`WAYLAND_SMOKE_SHIM`, `WAYLAND_SMOKE_COMMAND`, `WAYLAND_SMOKE_REQUIRED`,
`WAYLAND_SMOKE_PROMPT` y `QEMU_EXTRA_ARGS`.

**Resultado actual (kernel release del 2026-12-15).** Log:
`cache/f6/logs/wayland-smoke-kvm3.log`.

- Pasan: `logind=ok`, `seat=ok` (`seat0` presente; `loginctl list-sessions`
  muestra la sesión `c1` en `ttyS0`), `session-env=ok`, `runtime-dir=ok`
  (con `chmod 700` de laboratorio), `user-bus=ok` (vía `dbus-daemon`
  independiente + `busctl`, pese al aviso de `chmod` del socket) y
  `gap-probe=ok`.
- Fallan: `session-runtime` (`/run/user/0` está en modo 0755; systemd monta un
  tmpfs con `mode=0700,uid=...,size=...`; `kernel-fs` ya parsea y aplica esas
  opciones en el montaje clásico, pero la ruta `fsconfig` de systemd sigue
  creando `Tmpfs::new()` sin opciones), `user-manager`
  (`user@0.service` aborta en `setup_pam` por `rt_sigtimedwait` ENOSYS y falta
  `/run/user/0/systemd/private`), `weston-headless`
  (`libgmodule-2.0.so.0: failed to map segment from shared object`, con la
  tabla de VMAs del proceso agotada), y en consecuencia `wayland-info` y
  `wl-shm`.

El probe completo contra weston con el kernel del host pasa
`wayland-info`, `wl_shm_probe` y `mesa_probe`
(`cache/f6/logs/host-chroot-wayland-mesa.log`).

## 5. Bloqueos actuales del kernel y evidencia

Prioridad alta:

1. **Ventana de VA alta de usuario insuficiente para Mesa.** El kernel reserva
   256 MiB (`USER_HIGH_SIZE`) con ~216 MiB de mmap útil; `gap_probe` mide
   `mmap-max-mib=208`. `libLLVM.so.23.1` solo carga (`LD_PRELOAD` de
   `libLLVM` con `/bin/true` rc=0), pero `libgallium`/`libEGL_mesa` fallan al
   mapear `libLLVM` (`failed to map segment from shared object`); evidencia en
   `cache/f6/logs/guest-mesa-preload.log`, `mesa-smoke-kvm2.log` y
   `wayland-smoke-kvm3.log` (`MESA-LOADER: failed to open dri: libLLVM.so.23.1`).
   `USER_HIGH_BASE` está alineado a 1 GiB y la región cabe en el mismo
   `PDPT[64]`/PD alta hasta 1 GiB; ampliar `USER_HIGH_SIZE` a 512 MiB o 1 GiB
   (con los tests de layout) desbloquea llvmpipe y el GBM software.
2. **Tabla de VMAs por proceso (`MAX_VMAS = 256`).** `gap_probe` agota la tabla
   a `vma-max=242` (errno=12 ENOMEM) con 14 VMAs base. Weston headless alcanza
   251 mapas en `/proc/<pid>/maps` antes de fallar al cargar
   `libgmodule-2.0.so.0` (`cache/f6/logs/guest-weston-vma.log`); su clausura
   tiene 50 bibliotecas y 200 segmentos `LOAD`, más los splits de `mprotect` de
   RELRO. Subir `MAX_VMAS` a 1024/2048 o hacer la tabla dinámica.
3. **`rt_sigtimedwait` (128) ENOSYS -> `systemd --user` roto.**
   `user@0.service: Assertion 'sigwait(&ss, &sig) == 0' failed at
   src/core/exec-invoke.c:1438, function setup_pam(). Aborting.`; no se crea
   `/run/user/0/systemd/private` y no arranca el manager de usuario ni el
   `dbus-broker` de usuario por systemd. `kcmp` (312) también devuelve ENOSYS
   en el mismo arranque.
4. **Opciones de montaje de tmpfs ignoradas (kernel-fs ya corregido; falta
   cableado en `kernel`).** `systemd-user-runtime-dir` monta `/run/user/0` con
   datos `mode=0700,uid=0,gid=0,size=...` y queda en 0755
   (`session-runtime=fail`). `mkdir(0700)`, `chmod`, `fchmod`, `fchmodat2` con
   `AT_EMPTY_PATH` y `fchmod` sobre fd de directorio dan `mode-700` en
   `gap_probe`. `kernel-fs` implementa `TmpfsMountOptions` (`mode=` octal y
   `size=` con K/M/G binario, contabilidad y `ENOSPC`); el montaje clásico de
   `kernel` ya reenvía `data` con `mount_fs_with_data`, pero `fd/mount.rs`
   (`fsconfig`) sigue usando `Tmpfs::new()` sin opciones de cadena. Falta
   conectar esa ruta a `Tmpfs::with_mount_data`/`apply_mount_options`.
5. **AF_UNIX con pathname sin nodo en el VFS.** `bind()` crea el nombre solo en
   el registro del kernel: `stat()` da ENOENT (`unix-pathname-node=missing`),
   `chmod()` da ENOENT (`unix-pathname-chmod=fail errno=2`) y `test -S` es
   falso, aunque `connect()` funciona (`unix-pathname-connect=ok accept=5`).
   `dbus-daemon` avisa `Could not set mode 0777 on socket /run/user/0/lab-bus`.
   Afecta a clientes/servidores estándar que comprueban o cambian permisos de
   sockets Wayland/D-Bus; debe crearse un inodo `S_IFSOCK` real con modo y
   limpieza al cerrar/`unlink`.

Prioridad media (estado tras wave-1):

- **Syscalls base del escritorio:** `mremap` (25), `fchdir` (81), `splice`
  (275), `ioprio_set`/`ioprio_get` (251/252), `EPOLLET`/`EPOLLONESHOT`, inotify
  real y `renderD128` quedaron implementados en el kernel durante wave-1.
  Siguen fuera `kcmp` (312), `rt_sigtimedwait` (128),
  `sched_getparam`/`sched_getscheduler` (143/145; logind y dbus-broker avisan
  `Failed to get CPU usage`), `statfs`/`fstatfs`, `unshare`, `openat2`,
  `mount_setattr`, `open_tree`, `name_to_handle_at`, `rseq`,
  `copy_file_range`, `bpf`, `setxattrat`, `add_key`, `fadvise64`, `timer_create`
  y `sigaltstack` (lista de ENOSYS observada). `futex` privado básico funciona
  (`FUTEX_WAIT` sin timeout y `FUTEX_WAKE`), pero `FUTEX_WAIT` con timeout
  devuelve ENOSYS (`futex-timeout=unsupported`) y `FUTEX_WAIT_BITSET` ignora el
  deadline.
- **epoll:** en la ejecución de laboratorio previa a wave-1, `EPOLLET`
  re-despertaba un fd ya listo tras actividad ajena
  (`epoll-et-spurious=yes first=1 second=2 third=1`) y `EPOLLONESHOT` no
  desarmaba el fd (`epoll-oneshot=fail n1=1 n2=1 n3=-1`). El kernel actual usa
  estado por registro con contador de pipe/eventfd y desarma/rearma
  `EPOLLONESHOT` con `EPOLL_CTL_MOD`; falta repetir el arranque del laboratorio
  para confirmar el nuevo resultado.
- **DRM/GBM:** `/dev/dri/card0` funciona (backend memoria o `virtio-gpu`,
  `DRM_IOCTL_VERSION` = `1.0.0 kavrion`, `DRM_CAP_DUMB_BUFFER=1`,
  `DRM_CAP_PRIME=0`) y wave-1 añadió `/dev/dri/renderD128` (no master), plano
  primario, propiedades/blobs, `MODE_ATOMIC` y eventos vblank; `PRIME` sigue
  `EOPNOTSUPP`. `gbm_create_device` falla por el mapeo de `libLLVM`
  (`MESA-LOADER`) mientras la ventana de VA siga en 256 MiB; Mesa surfaceless no
  necesita GBM, pero compositores KMS/GBM sí necesitarán el backend GBM software.

Prioridad baja / observaciones:

- `systemctl is-active user@0.service` y `systemctl show` responden
  `ActiveState=active`, `Result=success` pese al abort de `setup_pam` y a la
  ausencia del socket del manager; revisar el estado de unidades/cgroup cuando
  se corrija `rt_sigtimedwait`.
- `XDG_SEAT` no aparece en el entorno del shell de `ttyS0` y la sesión `c1` de
  `loginctl` figura sin asiento (`-`), aunque `seat0` existe por los dispositivos
  virtio.
- Syscalls con ENOSYS tolerado durante el arranque de systemd: `rseq` (334),
  `settimeofday` (164), `copy_file_range` (326), `bpf` (321), `setxattrat`
  (463), `name_to_handle_at` (303), `open_tree` (428), `openat2` (437),
  `mount_setattr` (442), `unshare` (272), `add_key` (248), `fadvise64` (221),
  `timer_create` (222) y `sigaltstack` (131).

## 6. Integración y wiring pendiente

No se modificaron `matrix-smoke.sh` ni `f6-rootfs-smoke.py`. Los smokes
`secureboot-smoke.py` y `tpm-smoke.py` tampoco están cableados en la matriz. Para
integrar los cuatro smokes nuevos en la matriz/CI:

- Añadir variables `MESA`, `WAYLAND`, `SECUREBOOT` y `TPM` (por defecto `0` en
  la matriz general por el coste de arranque y el tamaño de la imagen de
  laboratorio; `1` en el job KVM/release nocturno). Omitir con código 0 si falta
  `cache/f6/arch-rootfs.img` (Mesa/Wayland), `cache/sb`/herramientas locales
  (Secure Boot/TPM), igual que hace `f6-rootfs-smoke.py`.
- Pasar `ACCEL=kvm`, `TIMEOUT` (240 s Mesa, 300 s Wayland) y `SERIAL_LOG` a
  `cache/f6/logs/`; los scripts ya aceptan `QEMU`, `OVMF_CODE`, `OVMF_VARS`,
  `ESP_DIR` y `ROOTFS_IMG`.
- En CI TCG, usar timeouts amplios o marcar ambos smokes como KVM-only: la
  imagen del lab (2 GiB, ~1.1 GiB usados) no está en el repo y el arranque
  systemd + probes es lento sin KVM.
- No fijar `ROOTFS_IMG` al backup `arch-rootfs.img.pre-wayland`; ese archivo es
  solo rollback local.
- Documentación: enlazar esta página desde `docs/README.md`,
  `docs/tecnica.md` y `docs/tecnica/03-smokes.md` cuando se actualicen los
  índices compartidos.
