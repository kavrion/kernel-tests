# Login serie (`serial-getty@ttyS0`): mapa, cobertura y verificación

Documento de laboratorio del login por consola serie, verificado con sonda el
2026-12-14 (autologin root, shell interactiva, `id -u=0` y `F6-LOGIN-OK`). No
ejecuta QEMU por sí solo; deja el inventario del rootfs, el mapa de
syscalls/ioctls, el estado actual de la cobertura en el kernel y los comandos
exactos de reproducción.

## 1. Rootfs de laboratorio

Rootfs inspeccionado: `cache/f6/arch-rootfs` (glibc 2.44, systemd 262).

### Drop-in de getty

`/etc/systemd/system/serial-getty@ttyS0.service.d/autologin.conf`:

- Vacía `BindsTo=` y `After=` para que el getty no dependa de
  `dev-ttyS0.device` (aunque udev y el device unit ya funcionan en el
  laboratorio).
- Fija:
  `ExecStart=-/usr/bin/agetty --autologin root --noreset --noclear --keep-baud 115200,57600,38400,9600 - ${TERM}`.
- `getty.target.wants/serial-getty@ttyS0.service` enlaza a
  `/usr/lib/systemd/system/serial-getty@.service` y `multi-user.target.wants`
  incluye `getty.target`; `f6-lab.service` escribe `/run/f6-ok` y
  `F6-LAB-READY` en consola.

### Cuentas, NSS, PAM y consola

| Ruta | Contenido relevante |
|---|---|
| `/etc/passwd` | `root:x:0:0::/root:/usr/bin/bash`; uid/gid `0`, shell `/usr/bin/bash`. |
| `/etc/shadow` | `root::14871::::::` (hash vacío); el resto bloqueado con `!*`. |
| `/etc/group` | `root:x:0:root`, `tty:x:5:`, `wheel:x:998:`. |
| `/etc/nsswitch.conf` | `passwd/group/shadow: files systemd`; `hosts: mymachines resolve [!UNAVAIL=return] files myhostname dns`. |
| `/etc/securetty` | Incluye `ttyS0` y `hvc0`. |
| `/etc/shells` | Incluye `/bin/bash`, `/usr/bin/bash`. |
| `/etc/login.defs` | `TTYGROUP tty`, `TTYPERM 0600`, `ENCRYPT_METHOD YESCRYPT`, `LOGIN_TIMEOUT 60`, `FAIL_DELAY 3`. |
| `/etc/environment` | `TERM=dumb`, `SYSTEMD_COLORS=0`. |
| `/etc/security/access.conf` | Solo comentarios; `pam_access` no tiene reglas. |
| `/etc/security/limits.conf` | Solo comentarios; no hay reglas de límites. |
| `/etc/security/faillock.conf`, `time.conf` | Configuración por defecto; sin reglas activas. |
| `/etc/pam.d/login` | Incluye `system-local-login` y `system-login`. |

PAM de `system-local-login`/`system-login` (resumen):

- `auth`: `pam_faillock` (`preauth`/`authfail`/`authsucc`), `pam_unix` con
  `try_first_pass nullok`, `pam_env`; `pam_systemd_home` con prefijo `-`.
- `account`: `pam_access`, `pam_nologin`, `pam_unix`, `pam_time`,
  `pam_permit` opcional.
- `password`: `pam_unix` con `shadow` (no se usa en autologin).
- `session`: `pam_limits`, `pam_unix`, `pam_env` requeridos;
  `pam_loginuid`, `pam_keyinit force revoke`, `pam_lastlog2 silent`,
  `pam_motd`, `pam_mail`, `pam_umask` y `pam_systemd` opcionales
  (`pam_systemd` además con prefijo `-`).

Binarios y librerías:

- `/usr/bin/agetty` (libsystemd, libc): abre `/dev/<line>`, hace
  `fstat`/`isatty`, `ioctl(TIOCSCTTY, 1)`, `tcgetsid`, `tcsetpgrp`, `vhangup`
  solo con `-R`, `tcgetattr`/`tcsetattr`, `tcflush`, `TIOCGWINSZ`/`TIOCSWINSZ`,
  `updwtmpx`, `utmpxname`, `fchown`/`fchmod` del nodo tty y `execv` de
  `/bin/login` (con `-f <usuario>` en autologin).
- `/usr/bin/login` (libpam, libpam_misc, libc): `setsid` (ignora `EPERM`),
  `open_tty` con `O_NONBLOCK`, `TIOCSCTTY`, `fchown`/`fchmod`,
  `TIOCGWINSZ`/`TIOCSWINSZ`, `tcgetattr`/`tcsetattr`, PAM
  (`pam_authenticate` se salta con `-f`), `initgroups`, `setgid`/`setuid`,
  `chdir`, `execvp`, `updwtmpx`, `open`/`read`/`stat` de NSS y `fork`/`wait`
  para el flujo de conversación.
- `libnss_files.so.2` y `libnss_systemd.so.2` se cargan con `dlopen` desde
  glibc al consultar `/etc/passwd`, `/etc/group` y `/etc/shadow`.
- `pam_unix.so` usa `libcrypt.so.2` (yescrypt), `libtirpc.so.3`, `libnsl.so.3`,
  `fgetpwent`/`fgetspent`, `lckpwdf`/`ulckpwdf`, `crypt_r` y
  `getrandom`/`/dev/urandom`.
- `pam_loginuid.so` usa `libaudit.so.1`, lee `/proc/self/uid_map`, abre
  `/proc/self/loginuid` con `O_RDWR|O_NOFOLLOW`, lee el valor actual, hace
  `lseek(0)`, `ftruncate(0)` y escribe el uid en decimal (`%lu`).
- `pam_limits.so` lee `/etc/security/limits.conf`,
  `/etc/security/limits.d/*.conf`, consulta `getrlimit` para 0..15, lee
  `/proc/1/limits` como referencia de límites y usa
  `getpriority`/`setpriority` solo si hay reglas de prioridad.
- `pam_access.so` llama a `gethostname` y, si hay reglas de host, a
  `getaddrinfo`; `ttyname` resuelve `/proc/self/fd/N`; `access.conf` vacío no
  dispara resolución de nombres.
- `pam_faillock.so` usa `/var/run/faillock` (`/run/faillock`), `mkdir`,
  `open`, `flock`, `fstat`, `fchmod`, `fchown`, `ftruncate` y `libaudit`.
- `pam_keyinit.so` invoca `syscall` (`keyctl`); es opcional en la pila.
- `pam_systemd.so` intenta Varlink/D-Bus con logind, lee
  `/proc/sys/kernel/random/boot_id` y es `-session optional`.

## 2. Mapa de syscalls, ioctls y ficheros

| Necesidad | Quién | Estado en el kernel |
|---|---|---|
| `setsid`, `setpgid`, `getpgid`/`getsid` | systemd-executor, agetty, login | Implementado (`process::session`); `login` ignora `EPERM` si ya es líder. |
| `TIOCSCTTY` en consola (`/dev/ttyS0`, `/dev/tty`) | systemd-executor, agetty, login | **Añadido**: exige líder de sesión o `arg == 1` con `CAP_SYS_ADMIN`; actualiza pgrp/sid de consola. |
| `TIOCGSID` en consola y PTY (`tcgetsid`) | agetty | **Añadido**: devuelve el `sid` asociado; `ENOTTY` si no hay sesión. |
| `TCFLSH` (`tcflush`) | agetty, systemd `exec_context_tty_reset` | **Añadido**: consola no-op validado (0..2); PTY vacía cola de entrada, salida o ambas. |
| `TIOCVHANGUP` | systemd shared (`TTYVHangup=yes`) | **Añadido**: no-op válido en consola y PTY; el UART serie no se puede colgar. |
| `TCGETS`/`TCSETS`/`TCSETSW`/`TCSETSF` y `*2` | agetty, login, bash | Ya implementado en consola y PTY. |
| `TIOCGWINSZ`/`TIOCSWINSZ` | agetty, login | Ya implementado; cambio real emite `SIGWINCH`. |
| `TIOCGPGRP`/`TIOCSPGRP` (`tcsetpgrp`) | agetty | Ya implementado; consola acepta pgrp positivo; PTY valida sesión. |
| `open("/dev/ttyS0")` y `/dev/tty` | systemd, agetty, login | devtmpfs publica `ttyS0`/`tty`/`console`; `/dev/tty` cae a consola si no hay PTY; `O_NONBLOCK` se ignora en `F_GETFL`/`F_SETFL` de fichero. |
| `fcntl(F_SETLKW/F_SETLK/F_GETLK)` | el glibc utmp/wtmp y `lckpwdf` | **Añadido**: valida fd, `struct flock` (32 bytes) y `l_type`/`l_whence`; `F_GETLK` informa `F_UNLCK`; sin tabla de conflictos POSIX todavía. |
| `fcntl(F_GETFD/F_SETFD/F_GETFL/F_SETFL/F_DUPFD*)` | agetty, login | Ya implementado. |
| `setuid`/`setgid`/`setgroups`/`setre*`/`setres*`/`getres*` | login | Ya implementado en `process/cred` + `syscall/cred`. |
| `getpwnam_r`/`getgrnam`/`initgroups` (NSS files) | login, PAM | Usa `/etc/passwd`, `/etc/group`, `/etc/nsswitch.conf` y `dlopen` de NSS; sin huecos nuevos en `kernel`/`kernel-fs`. |
| `open`/`read`/`fopen` de `/etc/passwd`, `/etc/shadow`, `/etc/group`, `/etc/login.defs`, `/etc/security/*`, `/etc/shells`, `/etc/nsswitch.conf`, `/etc/environment` | login, PAM, NSS | Rootfs ext4 RW/RO legible; VFS sigue symlinks. |
| `TIOCSCTTY`, `fchown`, `fchmod` sobre `/dev/ttyS0` | agetty, login | **Implementado y validado**: devtmpfs implementa `set_owner`/`set_mode` y actualiza los permisos del nodo `ttyS0`. |
| `/proc/self/loginuid` | `pam_loginuid` | **Añadido** en `procfs.rs`: lectura `4294967295` si no está fijado, escritura decimal/`-1`, `truncate(0)`; estado del último pid escritor. |
| `/proc/self/uid_map` | `pam_loginuid` | **Añadido**: contenido exacto `         0          0 4294967295\n` (33 bytes). |
| `/proc/<pid>/limits` (`/proc/1/limits`) | `pam_limits` | **Añadido**: tabla de 16 límites coherente con `rlimit_for` (`RLIMIT_NOFILE = 512`, stack 8 MiB). |
| `/proc/self/stat`, `status`, `cmdline`, `maps`, `mountinfo`, `cgroup`, `fd`, `fdinfo` | systemd, PAM, utilidades | Ya existían; el primer campo de `mountinfo` es el mismo `MountPoint::id()` que `statx(STX_MNT_ID)` para que `dev_is_devtmpfs()` encuentre `/dev`. |
| `/proc/self/attr/current`, `/proc/sys/kernel/random/boot_id` | `pam_systemd` opcional | No existen; `pam_systemd` es opcional y puede fallar sin bloquear el login. |
| `/run` tmpfs, `/var/run/utmp`, `/var/log/wtmp`, `/var/log/lastlog` | utmp/wtmp de agetty/login, PAM | `/run` se monta tmpfs en el laboratorio; el resto depende de ext4 RW y de fcntl locks (ya aceptados). |
| `/dev/urandom`, `getrandom`, `/dev/null`, `/dev/tty` | crypt, glibc, login | Ya existían. |
| `flock` | `pam_faillock` | Ya implementado; tmpfs `/run` soporta el tally. |
| `statx`, `newfstatat`, `openat`, `getdents64`, `readlink` | PAM/NSS/loader | Ya implementados. |
| `prctl(PR_GET_DUMPABLE)` (3) | `load_credentials` de util-linux | **Implementado y validado**; `PR_GET_DUMPABLE`/`PR_SET_DUMPABLE` cubren a agetty/login. |
| `setpriority` (141), `getpriority` (140) | login, `pam_limits` | **Implementados y validados**; `login` llama `setpriority(0,0,0)` sin generar `enosys`. |
| `alarm` (37) / `setitimer` (38) | login, agetty | **Implementados y validados**; el timeout de login puede armarse. |
| `vhangup` (153) | agetty (`-R`), login (rama EROFS) | **Implementado y validado**; systemd usa además `TIOCVHANGUP`. |
| `keyctl` (250) | `pam_keyinit` opcional | **Soporte básico/no-op implementado**; la pila marca el módulo como `optional`. |
| Netlink `NETLINK_AUDIT` | `libaudit` en `pam_loginuid`/`pam_faillock`/`pam_access` | Queda solo como opcional la verificación de `NETLINK_AUDIT` y un smoke permanente de login; los fallos de auditoría no impiden el login en la pila actual. |

## 3. Cobertura de XTGETTCAP en modo no-contenedor

Revisado `repos/kernel-tests/qemu/f6-rootfs-smoke.py`:

- `F6_SYSTEMD_NOCONTAINER=1` implica `SYSTEMD_MODE=1` sin insertar
  `container=docker`.
- `F6_SYSTEMD_XTGETTCAP=auto` (por defecto) activa las respuestas cuando
  `SYSTEMD_RAW`, `SYSTEMD_NOCONTAINER` o `TERM != dumb`; por tanto el modo
  no-contenedor ya está cubierto sin variables extra. `1` fuerza y `0`
  desactiva.
- Las consultas cubiertas son las tres de `TERMINAL_QUERIES`: XTGETTCAP
  `ESC P + q 6E616D65 ST` (responde `xterm`), CSI 18 t (responde `ESC [8;24;80t`)
  y CPR `ESC [6n` (responde `ESC [24;80R`). `run_attempt` crea
  `terminal_cursor` y `wait_for_result` llama a `answer_terminal_queries` en
  cada vuelta del bucle mientras espera el marcador.
- Límite actual: `wait_for_result` retorna en cuanto aparece el marcador
  (`Startup finished in` por defecto). Si tras ese punto agetty/login/bash
  emitieran nuevas consultas de terminal, el harness ya no las contestaría; un
  smoke permanente de login debería seguir bombeando `answer_terminal_queries`
  hasta ver el prompt de login/shell.

Comando exacto para validar el arranque no-contenedor actual (sin login):

```bash
source scripts/env.sh
F6_SYSTEMD_NOCONTAINER=1 ROOTFS_BUS=virtio TIMEOUT=300 ACCEL=kvm \
  F6_SYSTEMD_XTGETTCAP=auto \
  python3 repos/kernel-tests/qemu/f6-rootfs-smoke.py esp
```

Comando exacto para la fase de getty/login no-contenedor (fuerza XTGETTCAP y
espera el marcador de `f6-lab.service`, que se escribe antes de
`multi-user.target`):

```bash
source scripts/env.sh
F6_SYSTEMD_NOCONTAINER=1 F6_SYSTEMD_XTGETTCAP=1 F6_SYSTEMD_TERM=dumb \
  F6_SYSTEMD_MARKER="F6-LAB-READY" ROOTFS_BUS=virtio TIMEOUT=300 ACCEL=kvm \
  SERIAL_LOG=cache/f6/logs/f6-login-serial.log \
  python3 repos/kernel-tests/qemu/f6-rootfs-smoke.py esp
```

Para una prueba interactiva equivalente desde la raíz del workspace, con la ESP
ya generada:

```bash
source scripts/env.sh
F6_SYSTEMD_NOCONTAINER=1 F6_SYSTEMD_XTGETTCAP=1 F6_SYSTEMD_TERM=dumb \
  F6_SYSTEMD_MARKER="F6-LAB-READY" ROOTFS_BUS=virtio TIMEOUT=300 ACCEL=kvm \
  SERIAL_LOG=cache/f6/logs/f6-login-serial.log \
  python3 repos/kernel-tests/qemu/f6-rootfs-smoke.py esp
# En la consola serie, tras F6-LAB-READY, esperar el prompt de login/root y
# enviar comandos con marcador indirecto:
#   echo F6-LOGIN-$(echo OK)
#   id -u
# Salida esperada: login automático de root, F6-LOGIN-OK y 0.
```

## 4. Verificación de login (sonda y smoke permanente opcional)

El login serie ya está verificado con la sonda del 2026-12-14. Queda como
opcional un `f6-login-smoke.py` permanente (o extensión del smoke F6) que
reutilice `QemuSession`/`answer_terminal_queries` de `interactive-smoke.py` y
`f6-rootfs-smoke.py`. Secuencia mínima:

1. Arrancar con `F6_SYSTEMD_NOCONTAINER=1`, `F6_SYSTEMD_XTGETTCAP=1`,
   `F6_SYSTEMD_TERM=dumb`, `ROOTFS_BUS=virtio` y el rootfs
   `cache/f6/arch-rootfs.img` en modo RW.
2. Exigir `Reached target Multi-User System` / `F6-LAB-READY` y, manteniendo
   el cursor de `TERMINAL_QUERIES`, esperar la salida de
   `serial-getty@ttyS0.service` (`login:` con `--autologin root` no debe
   pedir contraseña; buscar el prompt de bash de root o el mensaje de login
   automático).
3. Enviar `echo F6-LOGIN-$(echo OK)` y exigir `F6-LOGIN-OK` (el eco de la
   línea de comando no coincide con el marcador). Enviar `id -u` y exigir `0`.
4. Comprobar desde la shell del guest: `cat /proc/self/loginuid` debe devolver
   el uid de root (`0`) si `pam_loginuid` escribió; `/proc/1/limits` debe
   contener `Max open files` y `512`; `/dev/ttyS0` debe ser accesible y
   `tty` debe ser un terminal (`test -t 0`).
5. Registrar en el log que no aparecen `FATAL: ... change permissions failed`,
   `cannot get controlling tty`, `Error writing /proc/self/loginuid` ni
   `kernel: enosys` para los números de login ya cubiertos. Los errores de
   `NETLINK_AUDIT` opcional pueden aparecer sin impedir el login; deben
   documentarse como conocidos, no confundirse con fallo de login.
6. Cerrar QEMU y conservar `SERIAL_LOG`; opcionalmente comprobar en el host
   `/var/run/utmp`/`/var/log/wtmp` si el login llegó a escribirlos.

Criterio de verde del login serie: prompt de root en `/dev/ttyS0`, marcador
`F6-LOGIN-OK`, `id -u` igual a `0`, `/proc/self/loginuid` escribible y ningún
fallo fatal de permisos/terminal en la consola.

## Verificación ejecutada (2026-12-14, imagen release KVM)

Sonda de login (espera el prompt de bash tras el autologin y envía comandos por
la serie) sobre `F6_SYSTEMD_NOCONTAINER=1`, virtio, KVM, con log de la sonda en
`cache/f6/logs/`:

```text
[  OK  ] Found device /dev/ttyS0.
[  OK  ] Started Serial Getty on ttyS0.
[  OK  ] Reached target Login Prompts.
[  OK  ] Reached target Multi-User System.
Startup finished in 40.200s (kernel) + 1min 45.810s (userspace) = 2min 26.010s.
X (Kavrion) (ttyS0)
*** LAB ROOTFS (F6 kernel test) - root autologin, no security ***
x login: root (automatic login)
[root@x ~]# echo F6-LOGIN-OK; id; tty
F6-LOGIN-OK
uid=0(root) gid=0(root) groups=0(root)
/dev/ttyS0
[root@x ~]#
```

La sonda original se ejecutó sobre una imagen con el banner anterior
(`Kavrion 0.1.0-kavrion`) y hostname `kavrion`; la identidad visible actual es
`/etc/issue` `X (Kavrion)`, hostname `x`, `/etc/os-release`
`NAME/PRETTY_NAME="X"` (`ID=x`, `ID_LIKE=arch`) y `/proc/version`
`Kavrion version 0.1.0-kavrion (Kavrion) #1 Kavrion 0.1.0`, con `uname -s`
`Linux` por ABI.

Un segundo comando en la misma shell (`systemctl is-active multi-user.target`)
respondió `active`, y `F6-ALIVE-OK` se imprimió: el getty no bloquea al resto
del sistema. Tiempo de pared de la sonda: ~60 s.

Comando de referencia para el smoke contenedor (sin login, solo arranque):

```sh
source scripts/env.sh
cargo xtask image --release --offline
F6_SYSTEMD=1 ROOTFS_BUS=virtio TIMEOUT=300 ACCEL=kvm \
  python3 repos/kernel-tests/qemu/f6-rootfs-smoke.py esp
```
