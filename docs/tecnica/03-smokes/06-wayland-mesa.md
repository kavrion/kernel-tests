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

**Resultado actual (kernel release del 2026-12-15).** Pasa con llvmpipe
(LLVM 23.1.5): `mesa-probe: OK` y `mesa-lab: OK` con píxel `(0, 128, 255, 255)`
(logs de laboratorio en `cache/f6/logs/`). El kernel usa región alta de 4 GiB y
`MAX_VMAS = 1024` (la evidencia original se tomó con 1 GiB), suficientes para
`libLLVM` (~165 MiB) y `libgallium` (~55 MiB) junto con su clausura. Los
bloqueos previos de VA/VMA y de la ruta `fsconfig` quedaron resueltos.

## 4. `qemu/wayland-smoke.py`

**Qué valida.** Arranca el ESP y la imagen del lab, ejecuta los mismos
pre-montajes que el modo `F6_SYSTEMD_NOCONTAINER=1` de `f6-rootfs-smoke.py` y
lanza `systemd` 262 como PID 1 en modo host (sin `container=docker`), sin
`LD_PRELOAD` por defecto (`WAYLAND_SMOKE_SHIM=0`; `1` activa el shim legado
`/usr/local/lib/f6-sysconf.so`). Responde por la consola
serie las consultas de terminal de systemd (XTGETTCAP, CSI 18 y CPR), espera el
prompt de login serie (`[root@kavrion ~]# ` por defecto, configurable con
`WAYLAND_SMOKE_PROMPT`; la identidad visible instalada usa hostname `x`) y
ejecuta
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
librerías y los `kernel: enosys <n>` encontrados. El aviso `kernel: enosys 467`
(`open_tree_attr`) es benigno y no bloquea la sesión.

**Entorno.** `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `ROOTFS_IMG`, `ROOTFS_BUS`,
`TIMEOUT` (300 s), `ACCEL`, `SERIAL_LOG` (por defecto
`cache/f6/logs/wayland-smoke.log`), `WAYLAND_SMOKE_DEVICES`,
`WAYLAND_SMOKE_SHIM`, `WAYLAND_SMOKE_COMMAND`, `WAYLAND_SMOKE_REQUIRED`,
`WAYLAND_SMOKE_PROMPT` y `QEMU_EXTRA_ARGS`.

**Resultado actual (kernel release del 2026-12-15).** Pasa con
`WAYLAND_SMOKE_SHIM=0`: todos los `WLCHK` exigidos están en `ok` (`session-env`,
`session-runtime`, `runtime-dir`, `logind`, `seat`, `user-manager`, `user-bus`,
`weston-headless`, `wayland-info`, `wl-shm`) y `WLCHK-DONE=ok` (logs de
laboratorio en `cache/f6/logs/`). El `tmpfs` de `/run/user/0` recibe sus
opciones vía `fsconfig`, `systemd --user`/setup_pam dispone de
`rt_sigtimedwait`, y `weston`/`libgmodule` caben en la región alta de 4 GiB con
1024 VMAs.

## 5. Estado de bloqueos y límites actuales

Mesa y Wayland ya no tienen bloqueos de kernel en el laboratorio: pasan con
región alta de 4 GiB, `MAX_VMAS = 1024` (la evidencia original se tomó con
1 GiB), `fsconfig` aplicando `tmpfs mode=`/`size=`,
`rt_sigtimedwait`/`kcmp` implementados, nodo `S_IFSOCK` de `AF_UNIX` y
`WAYLAND_SMOKE_SHIM=0`. Los antiguos fallos de VA/VMA, `fsconfig`, `setup_pam`
y permisos de sockets están resueltos y sus evidencias quedan como histórico en
`cache/f6/logs/`.

Límites vigentes que no bloquean estos smokes:

- `openat2` con `RESOLVE_*` (best-effort), `rseq` validado (registro devuelve
  `EOPNOTSUPP` y desregistro es idempotente), `timer_create`/`sigaltstack`
  implementados, y `copy_file_range`, `bpf`, `setxattrat`, `add_key`,
  `fadvise64`, `settimeofday` y `name_to_handle_at` despachados con validación
  y errores honestos (sin log de `ENOSYS`). UTS namespaces
  (`CLONE_NEWUTS`/`unshare`/`setns`, `sethostname`/`setdomainname`,
  `/proc/.../ns/uts`) también están soportados para `ProtectHostname`.
- En la validación local histórica de la instalación offline (QEMU/OVMF, disco
  instalado, ~28 s de pared a login) no hubo crash de GLib y el único
  `kernel: enosys` observado fue `467` (`open_tree_attr`), benigno. Esa
  validación no reejecuta Mesa/Wayland; los resultados de §3 y §4 corresponden
  al kernel release del 2026-12-15. La validación local de referencia del
  2026-12-20 (matriz 16 PASS / 0 FAIL / 7 SKIP, ISO online reproducible y E2E
  `core`/`full`+Hyprland) está en `docs/README.md` §2.
- DRM/KMS mantiene las limitaciones documentadas en la documentación externa
  del kernel (`repos/kernel/docs/11-deuda-y-limites.md`, fuera de este repo):
  sin cursor, flip asíncrono, modifiers, PRIME (`EOPNOTSUPP`), syncobj ni
  leases; un plano primario a pantalla completa.
- `epoll` cubre `EPOLLET`/`EPOLLONESHOT` por registro; faltan `epoll_create`
  clásico, `EPOLLEXCLUSIVE` y anidamiento. `sched_getparam`/
  `sched_getscheduler` pueden seguir devolviendo ENOSYS (avisos de CPU usage en
  logind/dbus-broker).

## 6. Integración y wiring en la matriz

`matrix-smoke.sh` no define `MESA`, `WAYLAND`, `SECUREBOOT`, `TPM` ni
`SANDBOX`; `mesa-smoke.py`, `wayland-smoke.py`, `secureboot-smoke.py`,
`tpm-smoke.py` y `sandbox-smoke.py` se ejecutan a mano con
`python3 repos/kernel-tests/qemu/<script>.py esp`. `f6-rootfs-smoke.py` y
`wayland-smoke.py` usan `F6_SYSTEMD_SHIM=0` y `WAYLAND_SMOKE_SHIM=0` por
defecto. No hay CI remoto: la matriz y los smokes se ejecutan en local; los
workflows solo pueden ser `workflow_dispatch` manuales y no se depende de
ellos.

Si se decide cablearlos en la matriz local:

- Añadir variables `MESA`, `WAYLAND`, `SECUREBOOT`, `TPM` y `SANDBOX` (por
  defecto `0` en la matriz general; `1` en la ejecución local de release). Omitir
  con código 0 si falta `cache/f6/arch-rootfs.img` (Mesa/Wayland),
  `cache/sb`/herramientas locales (Secure Boot/TPM), igual que hace
  `f6-rootfs-smoke.py`.
- Pasar `ACCEL=kvm`, `TIMEOUT` (240 s Mesa, 300 s Wayland) y `SERIAL_LOG` a
  `cache/f6/logs/`; los scripts ya aceptan `QEMU`, `OVMF_CODE`, `OVMF_VARS`,
  `ESP_DIR` y `ROOTFS_IMG`.
- En TCG local, usar timeouts amplios o marcar ambos smokes como KVM-only: la
  imagen del lab (2 GiB, ~1.1 GiB usados) no está en el repo y el arranque
  systemd + probes es lento sin KVM.
- No fijar `ROOTFS_IMG` al backup `arch-rootfs.img.pre-wayland`; ese archivo es
  solo rollback local.
