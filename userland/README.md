# userland — fixture mínimo para L0

Programas de usuario x86_64, estáticos y sin libc, pensados como **prueba de
humo** del cargador ELF y de las entradas de syscalls del kernel. `hello.rs`
escribe `hello from userland\n` por stdout, valida que `.data`/`.bss` se
cargaron bien y usa `int 0x80` (ABI i386) como fixture de compatibilidad.
`shell.rs` es el `init` interactivo del initramfs y usa la instrucción nativa
`syscall` con ABI Linux x86_64. `echo.rs` es el programa `/bin/echo`: lee
`argc`/`argv` del stack inicial estándar SysV y sirve para probar `execve`
desde el builtin `run` de la shell. `spin.rs` es `/bin/spin`: un bucle puro de
usuario sin syscalls que sirve para validar la preempción por timer desde el
builtin `spin`. `fpu.rs` es `/bin/fpu`: carga ocho patrones SSE2 en
XMM0..XMM7 con `movdqu`, los mantiene vivos durante 1000 `sched_yield` y un
spin largo sin syscalls, y comprueba que el kernel los guardó y restauró por
tarea (FXSAVE/FXRSTOR) antes de escribir `fpu ok`. `sig.rs` es `/bin/sig`:
instala un handler de `SIGUSR1` con `rt_sigaction`, comprueba la entrega y el
`rt_sigreturn` del restorer, y verifica que `SIGTERM` con `SIG_IGN` no mata al
proceso. `polltest.rs` es `/bin/polltest`: crea un pipe, se bloquea en
`poll(read_fd, POLLIN, -1)` hasta que un hijo escribe `poll ok\n`, verifica el
payload y repite el intercambio con `epoll_create1`/`epoll_ctl(ADD)`/
`epoll_wait(-1)` y `epoll ok\n`. `highmem.rs` es `/bin/highmem`: valida la
región alta de usuario (base `0x0000_0010_0000_0000`, 4 GiB) con `mmap`
anónimo, `mprotect`/`munmap`, W+X anónimo privado con transiciones
`mprotect`, `EFAULT` en `write` y
`SIGSEGV` en hijos que tocan páginas read-only o desmunmapadas, y escribe
`highmem: ok\n`. `filemap.rs` es `/bin/filemap`: mapea `/hello.txt` (tmpfs) en
solo lectura, prueba `EINVAL` con `offset` no alineado, valida
`MAP_SHARED|PROT_WRITE` sobre el tmpfs `shared_writable` (segundo mapping,
writeback con `msync` y `mprotect` RO->RW), exige `EINVAL` para
`MAP_SHARED|PROT_WRITE` y `mprotect` RO->RW sobre el `CpioFs`, mapea
`/usr/bin/hello-dyn` desde el `CpioFs` del initramfs para comprobar el magic
ELF (`filemap: cpio ok`, o `filemap: cpio skip` si aún no está montado) y,
cuando hay `CpioFs`, valida los pins compartidos de page cache con
`PageCacheRefs:` de `/proc/meminfo` (`filemap: share ok`). `drm.rs` es
`/bin/drm` (F4.1): abre
`/dev/dri/card0`, ejecuta VERSION/GET_CAP/GETRESOURCES/GETCONNECTOR, crea un
dumb buffer 256x128 `XRGB8888`, lo mapea `MAP_SHARED` con `PROT_READ|PROT_WRITE`,
lo rellena con un patrón, añade `ADDFB2`, hace `SETCRTC`/`PAGE_FLIP` síncrono,
deshabilita el CRTC, hace `RMFB`, `munmap` y `DESTROY_DUMB`, y escribe
`drm: version ok`, `drm: dumb ok`, `drm: map ok`, `drm: flip ok` y `drm: ok`.
`input.rs` es `/bin/input` (F4.2b): abre `/dev/input/event0`, valida
`EVIOCGVERSION`, `EVIOCGID`, `EVIOCGNAME(256)`, `EVIOCGBIT(0,4)` y
`EVIOCGBIT(EV_KEY,96)`, se bloquea en `poll(POLLIN)` y espera un
`EV_KEY`/`KEY_A`/press inyectado por el monitor de QEMU; escribe
`input: name=...`, `input: bits ok`, `input: key ok` e `input: ok`.
`compositor.rs` es `/bin/compositor` (F4.3): enlaza el rlib real de
`kernel-gfx` para `x86_64-unknown-none`, compone una escena determinista
(terminal, editor y monitor) en una superficie de 640x400, la copia a un dumb
buffer `XRGB8888` con `pitch / 4`, la presenta con
`ADDFB2`/`SETCRTC`/`PAGE_FLIP` y relee píxeles del mapping para comprobar
bordes, títulos y texto. Marcadores: `compositor: drm ok`, `render ok`,
`flip ok` y `ok`; un fallo imprime `compositor: fail step=<n>`.
`fsat.rs` es `/bin/fsat`: abre `/tmp` con
`openat(AT_FDCWD, O_RDONLY|O_DIRECTORY)` y usa ese descriptor en
`newfstatat`, `mkdirat`, `symlinkat`, `readlinkat`, `linkat`, `renameat`,
`fchmodat`, `fchownat`, `utimensat` y `unlinkat`; comprueba `EBADF`, `ENOTDIR`
y que una ruta absoluta funciona con un `dirfd` inválido. `xattrflock.rs` es
`/bin/xattrflock`: ejercita xattrs por fd y por ruta (`XATTR_CREATE`/
`XATTR_REPLACE`, `ENODATA`) y `flock` (`SH`/`EX`/`NB`/`UN`), incluido el
bloqueo real entre padre e hijo a través de un pipe. `mknod.rs` es
`/bin/mknod`: crea con `mknodat` una FIFO y ficheros regulares (y otro regular
con `mknod` absoluto), comprueba los tipos con `newfstatat`, hace I/O no
bloqueante sobre la FIFO, verifica el EOF al cerrar el último escritor y
limpia con `unlinkat`. `net.rs` es `/bin/net`: crea un socket UDP, hace `bind`
a un puerto efímero, envía `ping` con `sendto` a `10.0.2.2:45678` y espera
`pong` con `recvfrom` bloqueante. `tcp.rs` es `/bin/tcp`: crea un socket TCP,
conecta a `10.0.2.2:45679` con reintento `EAGAIN`, escribe `ping` y lee `pong`
con `read` bloqueante. `tcp-server.rs` es `/bin/tcp-server`: escucha en
`0.0.0.0:45679` con `bind`/`listen`, bloquea en `accept`, lee una línea de
petición, responde `tcp-server: hello` y cierra. `job.rs` es `/bin/job`:
para y reanuda un hijo con
`SIGSTOP`/`SIGCONT` y comprueba `WUNTRACED`, `WCONTINUED` y la muerte por
`SIGKILL` al grupo. `pty.rs` es `/bin/pty`: abre
`/dev/ptmx`, desbloquea el esclavo con `TIOCSPTLCK`, obtiene `N` con
`TIOCGPTN`, abre `/dev/pts/<N>`, y en el hijo hace `setsid`/`TIOCSCTTY`/
`dup2` y ejecuta `bash -i` con `TERM=dumb`; el padre escribe
`echo pty-ok`, lee el maestro con `poll` y cosecha al hijo. `ptyjob.rs` es
`/bin/ptyjob`: reutiliza el PTY, lanza `bash -i` con `PS1=job$ ` y valida
`SIGWINCH` con `trap` y `TIOCSWINSZ`, Ctrl-Z, `jobs`, `bg`, `fg`,
`kill -9 %1` y `exit`; es el fixture de job control de F2.1. El builtin `dyn`
ejecuta
`/usr/bin/hello-dyn` (`ET_DYN` con `PT_INTERP` a `/lib64/ld-linux-x86-64.so.2`)
para el test del Bloque 3; no hay binario `/bin/dyn`, el builtin vive en la
shell. El builtin `bash` ejecuta `/usr/bin/bash -c "echo bash-ok; echo pipe-ok
| cat; ls /usr | head -n 1"` para el test del Bloque 4 (bash y coreutils
dinámicos, con pipe y `fork`/`exec`/`wait` internos de bash), con argv fijo
porque el parser no admite comillas. `pthread.c` es el fixture C del Bloque 7:
con glibc y `-pthread`, crea dos hilos que incrementan un contador con mutex
10000 veces cada uno, hace `join` y comprueba 20000, y valida una variable de
condición con `signal`/`wait`; imprime `pthread: join ok`, `pthread: cond ok` y
`pthread: ok`, o `pthread: fail <step>`. Es el único fixture con libc y
compilador C; `build.sh` lo compila y empaqueta como `usr/bin/pthread` solo si
existen `gcc`/`cc` y `cache/rootfs`. El initramfs se empaqueta como
`newc` con `init` (copia de `shell.elf`), `bin/echo` (copia de `echo.elf`),
`bin/spin` (copia de `spin.elf`), `bin/fpu` (copia de `fpu.elf`), `bin/sig`
(copia de `sig.elf`), `bin/polltest` (copia de `polltest.elf`),
`bin/highmem` (copia de `highmem.elf`), `bin/filemap` (copia de
`filemap.elf`), `bin/fsat` (copia de `fsat.elf`), `bin/xattrflock` (copia de
`xattrflock.elf`), `bin/mknod` (copia de `mknod.elf`), `bin/net` (copia de
`net.elf`), `bin/tcp` (copia de `tcp.elf`), `bin/tcp-server` (copia de
`tcp-server.elf`), `bin/job` (copia de
`job.elf`), `bin/pty` (copia de `pty.elf`) y `bin/ptyjob` (copia de
`ptyjob.elf`), e incluye el directorio
`bin`; cuando hay `gcc`/`cc` y `cache/rootfs`, añade `usr/bin/pthread` (copia
de `build/pthread.elf`). Si existe
`cache/rootfs` en el workspace, se añade además la closure dinámica mínima
(`usr/bin/hello-dyn`, `lib64/ld-linux-x86-64.so.2`,
`lib/ld-linux-x86-64.so.2`, `usr/lib/libc.so.6` y, si están,
`usr/lib/ld-linux-x86-64.so.2` y `usr/lib/libm.so.6`) y la closure de
bash/coreutils del Bloque 4 (`usr/bin/bash`, `ls`, `cat`, `grep`, `sort`,
`wc`, `head`, `env`, `id`, `uname`, `echo`, `pwd`, `true`, `false`, `sleep` y
`usr/lib/libreadline.so.8`, `libncursesw.so.6`, `libcap.so.2`,
`libpcre2-8.so.0`, solo los que existan). Si existe
`build/busybox`, un
busybox estático oficial, se añade además `bin/busybox`, los builtins `bb`
(argumentos libres) y `bsh` (ash no interactiva con argv fijo) de la shell
permiten ejecutarlo, y se crean symlinks relativos de applets
(`bin/ls -> busybox`, `bin/cat -> busybox`, ...) para que ash interactivo
encuentre los comandos en el `PATH` (fixture opcional, fuera de git). Entre
ellos están los de metadatos `chmod`, `chown`, `readlink`, `stat` y `touch`,
que usa `../qemu/fsmeta-smoke.py` (F3.1-a) a través de `bb`. El kernel
resuelve esos symlinks dentro del initramfs durante `execve`. El kernel monta
además un `tmpfs` en `/` con `/hello.txt` (contenido `hello from tmpfs\n`),
`/motd` y los directorios `/dev`, `/etc` y `/tmp`, para que la shell pueda
recorrerlos con `ls` y leerlos con `cat`. Si existe `cache/xpm/xpm-local`,
`build.sh` copia el binario `xpm`, sus bibliotecas y el paquete `.xp` a
`usr/opt/xpm`, junto con el script versionado `xpm-local.sh`; sin esa cache el
cpio sigue siendo válido y la matriz omite los smokes `xpm` y `xpm-net`.
`xpm-net.sh` también se versiona, pero no forma parte del cpio generado:
`qemu/xpm-net-smoke.py` lo inyecta en una copia temporal del initramfs para
probar la sincronización, búsqueda e instalación HTTP de `xpm` (F3.2-a/b).
`xpm-aur.sh` sigue el mismo patrón: `qemu/xpm-aur-smoke.py` lo inyecta junto
con el binario externo `cache/xpm/xpm-aur/bin/xpm-aur` y sus bibliotecas para
comprobar `--version`/`--help` del PIE dinámico; no lo empaqueta `build.sh`.
`gpg-smoke.sh` y `tls-smoke.sh` siguen el mismo patrón: `qemu/gpg-smoke.py` y
`qemu/tls-smoke.py` los inyectan en una ESP temporal junto con el binario
`gpg`/cliente TLS, sus bibliotecas y los fixtures (anillo GPG o CA y
certificados), sin tocar el initramfs versionado ni `build.sh`.

> **Esto es un fixture de pruebas, no un producto.** Los fixtures Rust no usan
> `std`, libc, TLS, constructores ni enlazador dinámico; `compositor.rs` es la
> excepción deliberada en asignación (bump allocator `no_std` de 16 MiB) y
> `pthread.c` la excepción deliberada en C + glibc dinámica para el Bloque 7.
> No hay ABI estable. Puede cambiar o desaparecer cuando el kernel avance de
> nivel.

## Contenido

| Archivo | Descripción |
|---|---|
| `hello.rs` | Fixture de compatibilidad: `#![no_std]`, `#![no_main]`, `_start`, panic handler, wrappers `int 0x80`. |
| `shell.rs` | Shell interactiva instalada como `init`: wrappers `syscall` (ABI Linux x86_64), builtins de consola, de archivos (`ls`, `cat`), de procesos (`fork`, `run`, `spin`, `fpu`, `sig`, `poll`, `highmem`, `filemap`, `fsat`, `xattrflock`, `mknod`, `sandbox`, `net`, `tcp`, `tcp-server`, `drm`, `compositor`, `input`, `job`, `dyn`, `bash`, `pty`, `ptyjob`, `pthread`) y de busybox (`bb [args]`, `bsh`). Los builtins `fsat`, `xattrflock`, `mknod`, `sandbox`, `net`, `tcp`, `tcp-server`, `drm`, `compositor` e `input` usan el helper `run_fixture_builtin`. |
| `echo.rs` | Programa `/bin/echo`: `_start` naked, stack inicial SysV, `strlen` acotado y `write`/`exit` por `syscall`. |
| `spin.rs` | Programa `/bin/spin`: `_start` naked, bucle de usuario con `core::hint::black_box` sin syscalls y `write`/`exit` al terminar. |
| `fpu.rs` | Programa `/bin/fpu`: `_start` naked con `movdqu` SSE2, 1000 `sched_yield`, spin sin syscalls, verificación de XMM0..XMM7 y `write`/`exit`. |
| `sig.rs` | Programa `/bin/sig`: `rt_sigaction` de `SIGUSR1` con handler + restorer naked (`rt_sigreturn`), comprobación de la entrega y `SIGTERM` ignorado con `SIG_IGN`. |
| `polltest.rs` | Programa `/bin/polltest`: `poll` y `epoll_wait` bloqueantes sobre pipes, hijo con spin de ~100M iteraciones, verificación de `pollfd.revents` y `epoll_event.data`, y marcadores `poll ok`/`epoll ok`. |
| `highmem.rs` | Programa `/bin/highmem`: `mmap` anónimo en la región alta (base de 64 GiB, 4 GiB), patrón por página, W+X anónimo privado y `mprotect` RW->RWX->RX->RW, `munmap`, hijos que mueren con `SIGSEGV` y `EFAULT` en `write`, con marcador `highmem: ok`. |
| `filemap.rs` | Programa `/bin/filemap`: `mmap` file-backed de `/hello.txt` (tmpfs, con `MAP_SHARED\|PROT_WRITE`, `msync` y `mprotect` RO->RW) y `/usr/bin/hello-dyn` (`CpioFs`), `EINVAL` para `offset` no alineado y `MAP_SHARED\|PROT_WRITE`/`mprotect` sobre inodos sin `shared_writable`, magic ELF, pins compartidos con `/proc/meminfo` y marcadores `filemap: shared rw ok`/`cpio ok`/`share ok`/`cpio skip`/`ok`/`fail`. |
| `fsat.rs` | Programa `/bin/fsat`: `openat` con `O_DIRECTORY` sobre `/tmp`, `newfstatat`, `mkdirat`, `symlinkat`, `readlinkat`, `linkat`, `renameat`, `fchmodat`, `fchownat`, `utimensat` y `unlinkat` relativos al `dirfd`; `EBADF`, `ENOTDIR` y ruta absoluta con fd inválido; marcadores `fsat: ok`/`fail`. |
| `xattrflock.rs` | Programa `/bin/xattrflock`: `fsetxattr`/`fgetxattr`/`flistxattr`/`fremovexattr` y variantes por ruta, `XATTR_CREATE`/`XATTR_REPLACE`, `ENODATA`; `flock` `SH`/`EX`/`NB`/`UN`, `dup` comparte OFD y bloqueo real con `fork`+`pipe`; marcadores `xattrflock: ok`/`fail`. |
| `mknod.rs` | Programa `/bin/mknod`: `mknodat` de FIFO (`S_IFIFO`) y regular (`S_IFREG`), `mknod` absoluto, tipos con `newfstatat`, I/O no bloqueante sobre la FIFO, EOF al cerrar el último escritor y limpieza con `unlinkat`/`AT_REMOVEDIR`; marcadores `mknod: ok`/`fail`. |
| `sandbox.rs` | Programa `/bin/sandbox`: namespace de montaje (`unshare`, tmpfs, `open_tree`/`move_mount`/`mount_setattr`), DAC/sticky/`CAP_SYS_ADMIN`, seccomp BPF (`ERRNO`/`KILL_PROCESS`, herencia), file capabilities/`no_new_privs`, nodo `S_IFSOCK` de AF_UNIX, opciones tmpfs y futex con timeout; marcadores `sandbox: <check> ok`, `sandbox: ok`/`fail`. |
| `net.rs` | Programa `/bin/net`: UDP (`AF_INET`/`SOCK_DGRAM`), `bind(0.0.0.0:0)`, `getsockname`, `sendto` a `10.0.2.2:45678` y `recvfrom` bloqueante con `ping`/`pong`; marcadores `net: ok`/`fail`. |
| `tcp.rs` | Programa `/bin/tcp`: TCP cliente (`AF_INET`/`SOCK_STREAM`), `connect` a `10.0.2.2:45679` con reintento `EAGAIN`, `write` de `ping` y `read` bloqueante de `pong`; marcadores `tcp: ok`/`fail`. |
| `tcp-server.rs` | Programa `/bin/tcp-server`: TCP servidor (`AF_INET`/`SOCK_STREAM`), `bind(0.0.0.0:45679)`, `listen(8)`, `accept` bloqueante, lectura de `hello\n`, respuesta `tcp-server: hello\n` y cierre; marcadores `tcp-server: ok`/`fail`. |
| `drm.rs` | Programa `/bin/drm` (F4.1): VERSION, GET_CAP `DUMB_BUFFER`, GETRESOURCES, GETCONNECTOR, `CREATE_DUMB` 256x128, `MAP_DUMB`, `mmap(MAP_SHARED, PROT_READ\|PROT_WRITE)` y patrón, `ADDFB2`, `SETCRTC` 256x128, `PAGE_FLIP` síncrono, teardown (`SETCRTC` disable, `RMFB`, `munmap`, `DESTROY_DUMB`); marcadores `drm: version ok`/`dumb ok`/`map ok`/`flip ok`/`ok`. |
| `input.rs` | Programa `/bin/input` (F4.2b): abre `/dev/input/event0`, valida `EVIOCGVERSION`, `EVIOCGID`, `EVIOCGNAME(256)`, `EVIOCGBIT(0,4)` (`EV_SYN`/`EV_KEY`) y `EVIOCGBIT(EV_KEY,96)` (`KEY_A`), se bloquea en `poll(POLLIN)` y escanea registros `input_event` de 24 bytes hasta ver `EV_KEY`/`KEY_A`/press; marcadores `input: name=...`/`bits ok`/`key ok`/`ok`/`fail step=<n>`. |
| `compositor.rs` | Programa `/bin/compositor` (F4.3): enlaza el rlib de `kernel-gfx` para `x86_64-unknown-none`, crea un dumb 640x400 `XRGB8888`, compone terminal/editor/monitor, copia con `pitch / 4`, presenta con `ADDFB2`/`SETCRTC`/`PAGE_FLIP` y verifica píxeles releídos del mapping; marcadores `compositor: drm ok`/`render ok`/`flip ok`/`ok`/`fail step=<n>`. |
| `user-compositor.ld` | Script de enlace del compositor: layout bajo habitual más la sección NOBITS `.arena` de 16 MiB en la ventana alta, asignada a un `PT_NULL` para que el cargador no la mapee; el fixture la materializa con `mmap(MAP_FIXED)`. |
| `job.rs` | Programa `/bin/job`: `setpgid`, `SIGSTOP`/`WUNTRACED`, `SIGCONT`/`WCONTINUED`, segundo stop y `SIGKILL` al grupo; marcadores `job: ok`/`fail`. |
| `pty.rs` | Programa `/bin/pty`: `/dev/ptmx`, `TIOCSPTLCK`/`TIOCGPTN`/`TIOCSCTTY`, `/dev/pts/<N>`, `setsid`/`dup2` y `bash -i`; marcadores `pty: ok`/`pty: fail`. |
| `ptyjob.rs` | Programa `/bin/ptyjob`: PTY + `bash -i` con `PS1=job$ `, `SIGWINCH`/`trap`, Ctrl-Z, `jobs`, `bg`, `fg`, `kill -9 %1` y `exit`; marcadores `ptyjob: ok`/`fail`. |
| `pthread.c` | Programa C `/usr/bin/pthread` (glibc dinámica): dos hilos con contador y mutex (10000 incrementos cada uno), `pthread_join`, condición con `signal`/`wait`; marcadores `pthread: join ok`/`cond ok`/`ok`/`fail`. |
| `xpm-local.sh` | Script guest versionado (F3.4): escribe la configuración de `xpm`, ejecuta `xpm --version`, instala el `.xp` en `/tmp/xpmsmoke/root`, comprueba el symlink `xaudit-link -> xaudit-hello` y el payload e imprime `XPM-SMOKE-DONE`. `build.sh` lo copia a `usr/opt/xpm` cuando existe `cache/xpm/xpm-local`. |
| `xpm-net.sh` | Script guest versionado (F3.2-a/b): configura `/tmp/xpmnet` con el repositorio `xaudit` en `http://10.0.2.2:45680`, `sig_level`/`database_sig_level = "never"` y `scriptlet_mode = "skip"`, ejecuta `xpm -Sy`, `xpm -Ss xaudit-hello` e instalación de `xaudit-hello`, y emite `XPM-NET-SYNC=<code>`, `XPM-NET-SEARCH=<code>`, `XPM-NET-INSTALL=<code>`, `XPM-NET-BIN=<code>`, `XPM-NET-LINK=<code>`, `XPM-NET-PAYLOAD=<code>`, `XPM-NET-DB=<code>` y `XPM-NET-SMOKE-DONE`; verifica binario, symlink, payload y base de datos local. `qemu/xpm-net-smoke.py` lo inyecta en una copia temporal del initramfs; `build.sh` no lo empaqueta. |
| `xpm-aur.sh` | Script guest versionado (F3.3, tier-0 de `xpm-aur`): fija `LD_LIBRARY_PATH=/usr/opt/xpm/lib`, ejecuta `/usr/opt/xpm/bin/xpm-aur --version` (debe imprimir `xpm-aur 0.1.4`) y `--help`, e imprime `XPM-AUR-VERSION=<code>`, `XPM-AUR-HELP=<code>` y `XPM-AUR-SMOKE-DONE`. `qemu/xpm-aur-smoke.py` lo inyecta junto con el binario externo y sus bibliotecas en una ESP temporal; `build.sh` no lo empaqueta ni lo ejecuta. El flujo AUR real se validó en el E2E del instalador online y la integración del helper se prueba en `xpm-aur` (sin smoke QEMU AUR dedicado). |
| `gpg-smoke.sh` | Script guest versionado (F3, firmas GPG): copia `pubring.gpg` a `/tmp/f3gpg` (chmod 700), ejecuta `gpg --batch --no-tty --no-default-keyring --homedir ... --verify` sobre el payload bueno y sobre la copia manipulada, e imprime `GPG-GOOD=0` (código 0 y `Good signature`), `GPG-BAD=0` (rechazo con código distinto de 0) y `GPG-SMOKE-DONE`. `qemu/gpg-smoke.py` lo inyecta en una ESP temporal; `build.sh` no lo empaqueta. |
| `tls-smoke.sh` | Script guest versionado (F3, TLS verificado): fija `LD_LIBRARY_PATH=/usr/opt/f3/lib`, ejecuta `/usr/opt/f3/bin/tls-fetch 10.0.2.2 45681 <ca>` para obtener el payload servido y repite con la CA incorrecta; exige `TLS-SMOKE=OK` con el payload, rechazo de la CA mala y emite `TLS-SMOKE-GOOD=0`, `TLS-SMOKE-BAD-CA=0` y `TLS-SMOKE-DONE`. `qemu/tls-smoke.py` lo inyecta en una ESP temporal; `build.sh` no lo empaqueta. |
| `user.ld` | Script del linker: base `0x400000`, `ENTRY(_start)`, segmentos R-X y RW. |
| `build.sh` | Compila `kernel-gfx` como rlib no_std (`cargo build -p kernel-gfx --target x86_64-unknown-none --release --offline`) y los fixtures Rust (incluidos `fsat`, `xattrflock`, `mknod`, `net`, `tcp`, `tcp-server`, `drm`, `input` y `compositor`), compila `pthread.c` con `gcc`/`cc -O2 -pthread` si hay compilador y `cache/rootfs`, empaqueta la closure de `cache/rootfs` (hello-dyn y bash/coreutils), crea los symlinks de `APPLETS` si existe `build/busybox`, copia el bundle `cache/xpm/xpm-local` y `xpm-local.sh` a `usr/opt/xpm` si existe (no copia `xpm-net.sh` ni `xpm-aur.sh`, que inyectan sus smokes), crea el cpio y verifica el resultado (incluidos `bin/fsat`, `bin/xattrflock`, `bin/mknod`, `bin/net`, `bin/tcp`, `bin/tcp-server`, `bin/drm`, `bin/input`, `bin/compositor` cuando hay rlib, el intérprete de `pthread.elf` y el bundle xpm cuando se copió). Si falta cargo o el rlib, avisa y omite solo el compositor. |
| `build/hello.elf` | Salida generada: ELF64 estático del fixture. |
| `build/shell.elf` | Salida generada: ELF64 estático de la shell. |
| `build/echo.elf` | Salida generada: ELF64 estático de `/bin/echo`. |
| `build/spin.elf` | Salida generada: ELF64 estático de `/bin/spin`. |
| `build/fpu.elf` | Salida generada: ELF64 estático de `/bin/fpu`. |
| `build/sig.elf` | Salida generada: ELF64 estático de `/bin/sig`. |
| `build/polltest.elf` | Salida generada: ELF64 estático de `/bin/polltest`. |
| `build/highmem.elf` | Salida generada: ELF64 estático de `/bin/highmem`. |
| `build/filemap.elf` | Salida generada: ELF64 estático de `/bin/filemap`. |
| `build/fsat.elf` | Salida generada: ELF64 estático de `/bin/fsat`. |
| `build/xattrflock.elf` | Salida generada: ELF64 estático de `/bin/xattrflock`. |
| `build/mknod.elf` | Salida generada: ELF64 estático de `/bin/mknod`. |
| `build/net.elf` | Salida generada: ELF64 estático de `/bin/net`. |
| `build/tcp.elf` | Salida generada: ELF64 estático de `/bin/tcp`. |
| `build/tcp-server.elf` | Salida generada: ELF64 estático de `/bin/tcp-server`. |
| `build/drm.elf` | Salida generada: ELF64 estático de `/bin/drm` (fixture DRM F4.1). |
| `build/input.elf` | Salida generada: ELF64 estático de `/bin/input` (fixture virtio-input F4.2b). |
| `build/compositor.elf` | Salida generada (si hay rlib de `kernel-gfx`): ELF64 estático de `/bin/compositor` (F4.3), ~61 KiB, con un `PT_NULL` NOBITS para el arena. |
| `build/job.elf` | Salida generada: ELF64 estático de `/bin/job`. |
| `build/pty.elf` | Salida generada: ELF64 estático de `/bin/pty`. |
| `build/ptyjob.elf` | Salida generada: ELF64 estático de `/bin/ptyjob`. |
| `build/pthread.elf` | Salida generada (si hay `gcc`/`cc` y `cache/rootfs`): ELF64 dinámico glibc de `/usr/bin/pthread`, interpreter `/lib64/ld-linux-x86-64.so.2`, `NEEDED libc.so.6`. |
| `build/initramfs.cpio` | Salida generada: archivo `newc` con `init` (copia de `shell.elf`), el directorio `bin`, `bin/echo` (copia de `echo.elf`), `bin/spin` (copia de `spin.elf`), `bin/fpu` (copia de `fpu.elf`), `bin/sig` (copia de `sig.elf`), `bin/polltest` (copia de `polltest.elf`), `bin/highmem` (copia de `highmem.elf`), `bin/filemap` (copia de `filemap.elf`), `bin/fsat` (copia de `fsat.elf`), `bin/xattrflock` (copia de `xattrflock.elf`), `bin/mknod` (copia de `mknod.elf`), `bin/net` (copia de `net.elf`), `bin/tcp` (copia de `tcp.elf`), `bin/tcp-server` (copia de `tcp-server.elf`), `bin/drm` (copia de `drm.elf`), `bin/input` (copia de `input.elf`), `bin/compositor` (copia de `compositor.elf`) cuando hay rlib, `bin/job` (copia de `job.elf`), `bin/pty` (copia de `pty.elf`), `bin/ptyjob` (copia de `ptyjob.elf`), `usr/bin/pthread` (copia de `pthread.elf`) cuando se compiló, la closure dinámica de `cache/rootfs` (hello-dyn y bash/coreutils) cuando existe, el bundle `cache/xpm/xpm-local` en `usr/opt/xpm` más `usr/opt/xpm/xpm-local.sh` cuando existe y, si existe, `bin/busybox` más los symlinks de applets `bin/<applet> -> busybox`. |
| `build/busybox` | Fixture opcional, **no generado ni versionado** (`build/` está ignorado): busybox estático oficial que `build.sh` empaqueta como `/bin/busybox` y como destino de los symlinks de applets. |

## Requisitos

- Rust con el target `x86_64-unknown-none`. El repo fija `1.100.0` en
  `rust-toolchain.toml`; con ese toolchain el target ya está instalado.
  Si faltara: `rustup target add x86_64-unknown-none`.
- `cargo` (offline) para compilar el rlib de `kernel-gfx` que enlaza
  `compositor.rs`. Si no está o el rlib no se genera, `build.sh` omite el
  fixture con un aviso y el cpio sigue siendo válido; la matriz omite
  `COMPOSITOR` si el cpio no lleva `bin/compositor`.
- `bsdcpio` (libarchive) o `cpio` (GNU) para el initramfs.
- `gcc` o `cc` y `cache/rootfs` (workspace) para el fixture `pthread.c`; sin
  ellos el build sigue en verde, avisa `pthread: fixture omitido (sin gcc)` (o
  `sin cache/rootfs`) y no empaqueta `usr/bin/pthread`.
- `cache/xpm/xpm-local` (workspace, opcional) para los smokes `xpm` y
  `xpm-net`: aporta `bin/xpm`, `lib/` y `share/*.xp`; `xpm-local.sh` y
  `xpm-net.sh` se versionan en este directorio. Si falta, el build sigue en
  verde y la matriz omite `xpm` y `xpm-net`. `xpm-net` también necesita el
  fixture busybox (`bb sh`) y el puerto 45680 libre.
- `cache/xpm/xpm-aur/bin/xpm-aur` (workspace, opcional) para
  `qemu/xpm-aur-smoke.py`: binario PIE dinámico `xpm-aur 0.1.4` no versionado;
  sus bibliotecas salen de `cache/xpm/xpm-local/lib` o `cache/xpm/bundle/lib`.
  El smoke inyecta el binario, las bibliotecas que falten y `xpm-aur.sh` en
  una ESP temporal. Si falta el binario, las bibliotecas o busybox, se omite
  con código 0; el flujo AUR real se validó en el E2E del instalador online
  (sin smoke QEMU AUR dedicado) y las compilaciones quedan fuera de este smoke;
  la integración del helper se prueba en el repo externo `xpm-aur`.
- `gpg` del host, `ldd` y `cache/rootfs/usr/bin/gpg` (workspace) para
  `qemu/gpg-smoke.py`: el smoke genera una clave desechable, inyecta el binario
  y su closure en una ESP temporal y ejecuta `gpg-smoke.sh`. Si falta el
  binario, la cache, `ldd` o busybox, el smoke se omite con código 0.
- `openssl` y `ldd` del host y un cliente HTTP/TLS hermético para
  `qemu/tls-smoke.py`:
  `openssl`, `gnutls-cli` o `python3` de `cache/rootfs`, o `gcc`/`cc` con
  headers y `libssl` del host para compilar el cliente C. Sin cliente el smoke
  se omite con el motivo; el puerto 45681 debe estar libre.
- Opcionales para verificación: `file`, `readelf`, `objdump`.

Los fixtures Rust no usan crates externos; `pthread.c` es la única excepción
con C y glibc, deliberada para el Bloque 7.

## Build

```bash
cd <workspace>/repos/kernel-tests/userland
bash build.sh
```

El script:

1. Hace `source ../../../scripts/env.sh` si existe; si no,
   antepone `$HOME/.cargo/bin` al `PATH`. Usa `$HOME/.cargo/bin/rustc` si está
   disponible y, en último término, el `rustc` del `PATH`.
2. Compila con:

   ```bash
   for program in hello shell echo spin fpu sig polltest highmem filemap job pty ptyjob fsat xattrflock mknod net tcp tcp-server drm input; do
       rustc --edition 2024 --target x86_64-unknown-none \
           -C panic=abort -C relocation-model=static \
           -C strip=symbols \
           -C link-arg=-nostdlib -C link-arg=-Tuser.ld \
           -C link-arg=--build-id=none \
           -o build/$program.elf $program.rs
   done
   ```

   (si encuentra `rust-lld` en el sysroot lo usa como linker; si no, deja el
   driver por defecto de `rustc`). Después compila `kernel-gfx` como rlib con
   `cargo build -p kernel-gfx --target x86_64-unknown-none --release --offline`
   y enlaza `compositor.rs` con `--extern kernel_gfx=<rlib>`,
   `-L dependency=<target>/release/deps`, `-C code-model=large` y
   `-C link-arg=-Tuser-compositor.ld`. Si cargo o el rlib faltan, imprime
   `compositor: fixture omitido (kernel-gfx rlib no disponible)` y continúa.
3. Si existen `gcc`/`cc` y `cache/rootfs`, compila el fixture C con
   `gcc -O2 -pthread -o build/pthread.elf pthread.c` (enlazado dinámico
   normal, sin `-static`), lo copia a `build/initramfs-root/usr/bin/pthread` y
   falla si el ELF no es `ET_DYN`/`ET_EXEC`, si su interpreter no es
   `/lib64/ld-linux-x86-64.so.2` o si no tiene `NEEDED libc.so.6`. Sin
   compilador o sin cache imprime el aviso y continúa.
4. Crea un staging con `init` (copia de `shell.elf`), `bin/`, `bin/echo`
   (copia de `echo.elf`), `bin/spin` (copia de `spin.elf`), `bin/fpu` (copia
   de `fpu.elf`), `bin/sig` (copia de `sig.elf`), `bin/polltest` (copia de
    `polltest.elf`), `bin/highmem` (copia de `highmem.elf`), `bin/filemap`
    (copia de `filemap.elf`), `bin/fsat` (copia de `fsat.elf`),
    `bin/xattrflock` (copia de `xattrflock.elf`), `bin/mknod` (copia de
    `mknod.elf`), `bin/net` (copia de `net.elf`), `bin/tcp` (copia de
    `tcp.elf`), `bin/tcp-server` (copia de `tcp-server.elf`), `bin/drm` (copia de `drm.elf`), `bin/input` (copia de `input.elf`), `bin/compositor` (copia de `compositor.elf`) cuando hay rlib, `bin/job` (copia de `job.elf`), `bin/pty` (copia de
    `pty.elf`) y `bin/ptyjob` (copia de `ptyjob.elf`), los ejecutables del
    initramfs (0755). Si
    existe `cache/rootfs` en el workspace, copia con `cp -a` la closure
    dinámica mínima a `usr/bin/hello-dyn`, `lib64/ld-linux-x86-64.so.2`,
    `lib/ld-linux-x86-64.so.2`, `usr/lib/libc.so.6` y, cuando están,
    `usr/lib/ld-linux-x86-64.so.2` y `usr/lib/libm.so.6`; desde el Bloque 4
    copia además los binarios de bash/coreutils que existan (`bash`, `ls`,
    `cat`, `grep`, `sort`, `wc`, `head`, `env`, `id`, `uname`, `echo`, `pwd`,
    `true`, `false`, `sleep`) y `usr/lib/libreadline.so.8`,
    `libncursesw.so.6`, `libcap.so.2` y `libpcre2-8.so.0`. Crea los
    directorios que falten, informa
    `cache rootfs: incluida (N archivos, M de bash/coreutils)` (o
    `cache rootfs: no encontrada`), avisa si falta `bash` o `readline` y nunca
    copia el rootfs completo. Si existe
   `build/busybox`,
   lo copia a `bin/busybox` (0755), crea en `bin/` symlinks relativos a
   `busybox` para los applets útiles (`ls`, `cat`, `sh`, `pwd`, `true`, `false`,
    `mkdir`, `rmdir`, `rm`, `mv`, `cp`, `ln`, `sleep`, `mount`, `umount`, `ps`,
    `kill`, `grep`, `sed`, `wc`, `head`, `tail`, `sort`, `uniq`, `env`, `id`,
    `df`, `du`, `find`, `tar`, `gzip`, `chmod`, `chown`, `readlink`, `stat` y
    `touch`) con `ln -sfn busybox bin/<applet>`, y los exige al verificar el
    cpio; si no existe, avisa y sigue sin busybox ni symlinks. Genera
   `build/initramfs.cpio` con `bsdcpio -o --format newc` o
   `cpio -o -H newc`. El `find` recorre todo el árbol (sin `-maxdepth`) para
   incluir `bin` y los symlinks. Si existe `cache/xpm/xpm-local`, copia
   `bin/xpm`, las bibliotecas de `lib/` y `share/*.xp` a
   `build/initramfs-root/usr/opt/xpm/`, copia el versionado `xpm-local.sh` y
   exige esas entradas al verificar el cpio; si la cache no existe, avisa y
   sigue sin el bundle. `xpm-net.sh` y `xpm-aur.sh` no se copian aquí: los
   inyectan `qemu/xpm-net-smoke.py` y `qemu/xpm-aur-smoke.py` en una copia
   temporal del initramfs.
5. Verifica con `file` y `readelf` (si están), comprueba que la entry sea
   `0x400000` en `hello.elf`, `shell.elf`, `echo.elf`, `spin.elf`,
    `fpu.elf`, `sig.elf`, `polltest.elf`, `highmem.elf`, `filemap.elf`,
    `fsat.elf`, `xattrflock.elf`, `mknod.elf`, `net.elf`, `tcp.elf`,
    `tcp-server.elf`,
    `job.elf`, `pty.elf` y `ptyjob.elf`, que exista el segmento R-X en
    `0x400000`, que `.bss` de `hello.elf` sea `NOBITS`, y que el cpio contenga
    `init`, `bin`, `bin/echo`, `bin/spin`, `bin/fpu`, `bin/sig`,
    `bin/polltest`, `bin/highmem`, `bin/filemap`, `bin/fsat`,
    `bin/xattrflock`, `bin/mknod`, `bin/net`, `bin/tcp`, `bin/tcp-server`,
    `bin/drm`, `bin/input`, `bin/compositor` cuando hay rlib, `bin/job`,
    `bin/pty` y `bin/ptyjob`,
    `usr/bin/pthread` cuando se compiló, la
    closure de cache (`usr/bin/hello-dyn` y `usr/lib/libc.so.6`) cuando existe,
    `usr/bin/bash` y `usr/lib/libreadline.so.8` cuando la cache los trae,
    `usr/opt/xpm/bin/xpm`, `usr/opt/xpm/xpm-local.sh` y el `.xp` cuando se
    copió el bundle `cache/xpm/xpm-local`, y, cuando se copió, `bin/busybox` y
    cada `bin/<applet>`. Con
   `bsdcpio -itv` (o `cpio -itv`)
   comprueba además que `bin/ls` y `bin/sh` (y el resto de applets) aparecen
   como `bin/<applet> -> busybox`, no como copias. Para `pthread.elf`
   comprueba `readelf -h`/`-l`/`-d`: tipo `ET_DYN`/`ET_EXEC`, interpreter
   `/lib64/ld-linux-x86-64.so.2` y `NEEDED libc.so.6`. Imprime tamaños.

### Presentación del compositor

El fixture `compositor.rs` no reimplementa la librería: enlaza el mismo rlib
`kernel-gfx` que usan el kernel y los tests de host. El camino de presentación
es:

1. `Compositor::with_background(640, 400)` crea una superficie en memoria con
   las ventanas `terminal`, `editor` y `monitor`.
2. `terminal.render`, `editor.render` y `monitor.render` pintan cada cliente;
   `Compositor::render` repinta el daño y compone la escena.
3. `copy_screen_to(&mut dst, pitch / 4)` copia la superficie al mapping del
   dumb buffer; `pitch` es el stride en bytes que devolvió `CREATE_DUMB` y
   `pitch / 4` el stride en píxeles.
4. `PAGE_FLIP` (tras `ADDFB2`/`SETCRTC`) publica el framebuffer; en el backend
   virtio-gpu el kernel hace `RESOURCE_FLUSH` de la misma memoria.
5. El fixture relee píxeles del mapping y comprueba que la copia es exacta y
   que hay píxeles de borde, título y texto distintos del fondo.

El arena de bump de 16 MiB es una sección `NOBITS` (`.arena`) en
`user-compositor.ld`, colocada en la ventana alta (64 GiB) y asignada a un
`PT_NULL` para que el cargador ELF no intente mapearla como un `PT_LOAD`. El
kernel solo admite la imagen estática en la ventana baja de 4 MiB, así que el
fixture la materializa antes de la primera asignación con
`mmap(MAP_FIXED|MAP_ANONYMOUS|MAP_PRIVATE)`; `dealloc` no hace nada y las
asignaciones se alinean. El binario final pesa unos 61 KiB porque el arena no
ocupa bytes en el ELF.

El build imprime los tamaños de cada `.elf` y del `initramfs.cpio`. No se fijan
cifras exactas en este documento porque cambian con el toolchain y con los
fixtures opcionales; el contrato es la entry `0x400000`, la disposición de
segmentos y el contenido del cpio. Los fixtures estáticos base incluyen
`fsat`, `xattrflock`, `mknod`, `net`, `tcp`, `tcp-server`, `job` y `ptyjob`. Con busybox y/o la closure completa de
`cache/rootfs` el cpio
crece, pero debe seguir por debajo del heap bump de 16 MiB que usa el stub UEFI
para leer el initramfs; la closure sin busybox cabe en el objetivo de 8 MiB del
initramfs dinámico descrito en el documento externo de kernel-meta
`docs/22-f2-dinamico-mmap-ldso.md`.

## ELF esperado

```text
ELF64, LSB, x86-64, ET_EXEC, static, stripped
Entry point: 0x400000

Type  Offset  VirtAddr          FileSiz  MemSiz  Flags  Align
LOAD  0x1000  0x0000000000400000  0x1040  0x1040  R E    0x1000   .text .rodata
LOAD  0x3000  0x0000000000402000  0x0008  0x1040  RW     0x1000   .data .bss
```

- `.text` empieza en `0x400000` y contiene `_start`.
- `.rodata` en `0x401000`: mensaje de 20 bytes y mensajes de error.
- `.data` en `0x402000`: 4 bytes con `0xC001D00D` (`DATA_MAGIC`), más relleno.
- `.bss` en `0x403000`, tipo `NOBITS`, 64 bytes: **no ocupa bytes en el
  archivo** y el cargador debe zerar la cola `p_memsz - p_filesz` del segmento
  RW (incluye el hueco entre `.data` y `.bss`).
- Sin `PT_INTERP`, sin relocations, sin secciones dinámicas.

`shell.elf`, `echo.elf`, `spin.elf`, `fpu.elf`, `sig.elf`, `polltest.elf`,
`highmem.elf`, `filemap.elf`, `fsat.elf`, `xattrflock.elf`, `mknod.elf`,
`net.elf`, `tcp.elf`, `tcp-server.elf`, `job.elf`, `pty.elf` y `ptyjob.elf` usan el
mismo script de enlace y comparten entry (`0x400000`); cambian los tamaños de
`.text`/`.rodata` y el contenido del segmento RW. `hello.elf`, `fpu.elf` y
`sig.elf` conservan un `.bss` `NOBITS` no vacío (64 bytes en `hello.elf`;
128 bytes en `fpu.elf` para el buffer `OUT`; 8 bytes en `sig.elf` para el
contador atómico `HANDLED`); en `shell.elf` y `echo.elf` el segmento RW solo
contiene `.data`. `spin.elf` es el más pequeño y solo tiene el `PT_LOAD` R-X:
no necesita segmento RW porque no declara `.data` ni `.bss`.

Los `p_offset` y `p_vaddr` de cada segmento son congruentes módulo 4 KiB, así
que un cargador simple puede copiar `p_filesz` bytes desde el archivo y zerar
el resto sin casos especiales.

## ABI de syscalls

El fixture usa dos entradas distintas, a propósito.

### `shell.rs` (init): `syscall` nativo x86_64

Usa la instrucción `syscall` con la ABI Linux x86_64:

- Número de syscall en `rax`.
- Argumentos en `rdi`, `rsi`, `rdx`, `r10`, `r8`, `r9`.
- Retorno en `rax`; un valor negativo es `-errno` en complemento a dos.
- `syscall` guarda la dirección de retorno en `rcx` y `rflags` en `r11`; el
  kernel retorna con `iretq` desde el `InterruptFrame` canónico, así que ambos
  registros quedan clobbered.

| `rax` | Syscall | Argumentos | Retorno |
|---|---|---|---|
| `0` | `read` | `rdi` = fd, `rsi` = buf, `rdx` = len | bytes leídos, o `-errno` |
| `1` | `write` | `rdi` = fd, `rsi` = buf, `rdx` = len | bytes escritos, o `-errno` |
| `3` | `close` | `rdi` = fd | 0, o `-errno` |
| `7` | `poll` | `rdi` = fds, `rsi` = nfds, `rdx` = timeout ms | nº de fds listos, 0 si expira, o `-errno` |
| `9` | `mmap` | `rdi` = addr, `rsi` = len, `rdx` = prot, `r10` = flags, `r8` = fd, `r9` = offset | dirección mapeada, o `-errno` |
| `10` | `mprotect` | `rdi` = addr, `rsi` = len, `rdx` = prot | 0, o `-errno` |
| `11` | `munmap` | `rdi` = addr, `rsi` = len | 0, o `-errno` |
| `13` | `rt_sigaction` | `rdi` = sig, `rsi` = act, `rdx` = oldact, `r10` = sigsetsize (8) | 0, o `-errno` |
| `15` | `rt_sigreturn` | sin argumentos; lo emite el restorer con `rsp` sobre el frame guardado | restaura el contexto, o `-errno` |
| `16` | `ioctl` | `rdi` = fd, `rsi` = request, `rdx` = arg | 0/valor, o `-errno` |
| `24` | `sched_yield` | sin argumentos | 0, o `-errno` |
| `33` | `dup2` | `rdi` = oldfd, `rsi` = newfd | newfd, o `-errno` |
| `39` | `getpid` | sin argumentos | pid, o `-errno` |
| `57` | `fork` | sin argumentos | 0 en el hijo, pid del hijo en el padre, o `-errno` |
| `59` | `execve` | `rdi` = ruta NUL, `rsi` = argv (NUL final), `rdx` = envp (puede ser NULL) | solo retorna `-errno` si falla |
| `60` | `exit` | `rdi` = status | no retorna |
| `61` | `wait4` | `rdi` = pid, `rsi` = puntero a status, `rdx` = options, `r10` = rusage | 0 si sigue vivo con `WNOHANG`, pid si terminó, o `-errno` |
| `62` | `kill` | `rdi` = pid, `rsi` = sig | 0, o `-errno` |
| `109` | `setpgid` | `rdi` = pid, `rsi` = pgid | 0, o `-errno` |
| `112` | `setsid` | sin argumentos | sid, o `-errno` |
| `217` | `getdents64` | `rdi` = fd, `rsi` = buf, `rdx` = len | bytes leídos, o `-errno` |
| `257` | `openat` | `rdi` = dirfd, `rsi` = ruta NUL, `rdx` = flags | fd, o `-errno` |

`/bin/net`, `/bin/tcp` y `/bin/tcp-server` usan la ABI `syscall` con sus propios wrappers:
`socket` (41), `bind` (49), `getsockname` (51), `sendto` (44), `recvfrom` (45),
`connect` (42), `listen` (50), `accept` (43), `read` (0), `write` (1),
`close` (3) y `sched_yield` (24). El
dominio es `AF_INET` (`2`), el tipo `SOCK_DGRAM` (`2`) o `SOCK_STREAM` (`1`) y
el protocolo `0`; `sockaddr_in` ocupa 16 bytes con `sin_family` en orden de host
y `sin_port`/`sin_addr` en orden de red. `recvfrom`/`read` bloquean y `connect`
puede devolver `EAGAIN`; el kernel soporta `O_NONBLOCK`/`SOCK_NONBLOCK`/
`MSG_DONTWAIT`, `sendmsg`/`sendmmsg`/`recvmsg`, `listen`/`accept`/`accept4` con
`Pending::NetAccept` e ICMP `SOCK_DGRAM`/`SOCK_RAW` con `ping_group_range`,
además de TCP fiable (retransmisión SYN/datos/FIN, backoff RTO, timers en
`poll`, reensamblado OOO, ventana del peer con scaling, congestión mínima,
keepalive y TIME_WAIT 60 s; sin SACK, SYN cookies ni PMTU). Los smokes de red
son herméticos (sin Internet ni DNS externo).

La shell usa las llamadas de proceso, consola y archivos; `/bin/sig` añade
`rt_sigaction` (13), `rt_sigreturn` (15) y `kill` (62) con la misma ABI,
`/bin/highmem` añade `mmap` (9), `mprotect` (10) y `munmap` (11), y
`/bin/filemap` usa `openat` (257), `close` (3), `mmap` (9) con `fd` y
`offset`, `mprotect` (10), `munmap` (11), `pread64` (17), `msync` (26) y
`write` (1). `/bin/job` usa `setpgid` (109), `kill`
(62) con pid negativo de grupo y `wait4` (61) con `WUNTRACED`/`WCONTINUED`.
`/bin/pty` usa además `ioctl` (16) con `TIOCSPTLCK` (`0x4004_5431`),
`TIOCGPTN` (`0x8004_5430`) y `TIOCSCTTY` (`0x540e`), `setsid` (112), `dup2`
(33), `poll` (7), `kill` (62) y `wait4` (61); `/dev/ptmx` y `/dev/pts/<N>` se
abren con `openat`. `/bin/ptyjob` añade `TIOCSWINSZ` (`0x5414`) y usa el mismo
job control de `bash -i`. `/bin/fsat` usa `openat` (257), `mkdirat` (258),
`fchownat` (260), `newfstatat` (262), `unlinkat` (263), `renameat` (264),
`linkat` (265), `symlinkat` (266), `readlinkat` (267), `fchmodat` (268) y
`utimensat` (280), casi siempre con un `dirfd` real. `/bin/xattrflock` usa
`pipe` (22), `dup` (32), `fork` (57), `wait4` (61), `flock` (73),
`setxattr`/`getxattr`/`listxattr`/`removexattr` (188/191/194/197), sus
variantes por fd (190/193/196/199), `openat` (257), `mkdirat` (258) y
`unlinkat` (263). `/bin/mknod` usa `mknod` (133), `mknodat` (259), `openat`
(257), `mkdirat` (258), `newfstatat` (262) y `unlinkat` (263); abre la FIFO
con `O_RDONLY|O_NONBLOCK` y `O_WRONLY|O_NONBLOCK`.

Reglas:

- `write` recibe la longitud explícita: **no** se asume terminación en NUL.
- `openat` se llama con `AT_FDCWD` (`-100`) y flags `O_RDONLY` (`0`) o
  `O_RDONLY | O_DIRECTORY` (`0o200000`). La ruta se copia a un buffer de pila
  de 256 bytes con NUL final; si no cabe, el wrapper devuelve `-ENAMETOOLONG`
  (`-36`) sin entrar al kernel.
- `wait4` usa cuatro argumentos: `pid`, puntero al `int` de status, `options`
  (`WNOHANG = 1`) y `rusage` (`0`). El cuarto viaja en `r10`, por eso el shell
  tiene el wrapper `syscall4`; `syscall3` se mantiene para el resto.
- `wait4` escribe el wait status de Linux (un `int`) en el buffer del llamante;
  el shell usa un `i32` local alineado y lo decodifica con
  `(status >> 8) & 0xff`.
- `fork` no recibe argumentos. El hijo hereda una copia del espacio de
  direcciones del shell y continúa justo después del `syscall` con `rax = 0`;
  el padre recibe el pid del hijo.
- `execve` reemplaza la imagen del proceso y arranca en el `_start` del nuevo
  ELF con un stack inicial SysV nuevo (ver más abajo). Solo retorna `-errno`
  si falla; en ese caso el proceso sigue ejecutando la imagen anterior.
- `exit` no vuelve; el bucle de `spin_loop` posterior solo existe para
  satisfacer al compilador.

### `hello.rs`: `int 0x80` como fixture de compatibilidad

Se mantiene la convención clásica i386 con registros de 32 bits:

| `eax` | Syscall | Argumentos | Retorno |
|---|---|---|---|
| `1` | `write` | `ebx` = fd, `ecx` = buf, `edx` = len | bytes escritos, o `-errno` |
| `60` | `exit` | `ebx` = status | no retorna |

Reglas:

- Número de syscall en `eax`; resultado en `eax`.
- Un valor negativo en `eax` es `-errno` en complemento a dos de 32 bits.
- `write` recibe la longitud explícita: **no** se asume terminación en NUL
  (el mensaje la lleva por comodidad, pero `len = 20` es lo que cuenta).
- El handler debe preservar `ebx`, `ecx`, `edx`, `esi`, `edi` y `ebp` al
  retornar de la interrupción; solo `eax` es de salida. El compilador asume
  esa convención en los wrappers.
- Los argumentos son de 32 bits: los punteros deben caber en 32 bits. El
  fixture está en `0x400000`/`0x402000`, así que cumple.
- `exit` no vuelve; el `ud2` que sigue solo existe para satisfacer al
  compilador.

**Numeración:** ambos usan `1`/`60` (estilo Linux x86_64). Si el kernel elige
la numeración i386 clásica (`4` = write, `1` = exit) para `int 0x80`, basta
cambiar `SYS_WRITE` y `SYS_EXIT` en `hello.rs`; el resto del fixture no
depende de esos valores.

## Qué ejecuta `shell.rs`

El `init` muestra el prompt `kernel> `, lee líneas de stdin (fd 0) byte a byte,
gestiona retroceso y ejecuta estos builtins:

| Builtin | Efecto |
|---|---|
| `help` | Lista los builtins. |
| `echo [texto]` | Escribe el resto de la línea y un salto de línea. |
| `hello` | Escribe `hello from kavrion userland`. |
| `pid` | Llama a `getpid` (`rax = 39`) e imprime `pid <n>\n`. |
| `fork` | Ejecuta `fork` (`rax = 57`), espera al hijo con `wait4` (`rax = 61`, `WNOHANG`) y `sched_yield` (`rax = 24`), e imprime `wait pid=<pid> status=<code>\n` en el padre. El hijo imprime `child pid <n>\n` y sale con `exit(7)`. |
| `run` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/echo", argv, NULL)` con `argv = ["echo", "hello", "from", "exec"]`. El padre espera con `wait4` + `sched_yield` e imprime `run: status=<code>\n`. |
| `spin` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/spin", argv, NULL)` con `argv = ["spin", NULL]`. El padre imprime `spin: parent alive\n` justo después del `fork`, espera con `wait4` (`WNOHANG`) + `sched_yield` e imprime `spin: status=<code>\n` al cosechar. El hijo gira en ring 3 sin syscalls hasta escribir `spin done\n` y salir con 0. |
| `fpu` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/fpu", argv, NULL)` con `argv = ["fpu", NULL]`. El padre espera con `wait4` (`WNOHANG`) + `sched_yield` e imprime `fpu: status=<code>\n`; si el `execve` falla, el hijo imprime `fpu: exec error <errno>\n`. El hijo mantiene XMM0..XMM7 en SSE2 a través de 1000 `sched_yield` y un spin preemptable, y escribe `fpu ok\n` o `fpu mismatch\n`. |
| `sig` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/sig", argv, NULL)` con `argv = ["sig", NULL]`. El padre espera con `wait4` (`WNOHANG`) + `sched_yield` e imprime `sig: status=<code>\n`; si el `execve` falla, el hijo imprime `sig: exec error <errno>\n`. El hijo prueba handler + `rt_sigreturn` con `SIGUSR1` y `SIG_IGN` con `SIGTERM`, y escribe `sig handler ok\n` y `sig ignore ok\n`. |
| `poll` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/polltest", argv, NULL)` con `argv = ["polltest", NULL]`. El padre espera con `wait4` (`WNOHANG`) + `sched_yield` e imprime `poll: status=<code>\n`; el fixture imprime `poll ok\n` y `epoll ok\n` tras verificar los pipes. |
| `highmem` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/highmem", argv, NULL)` con `argv = ["highmem", NULL]`. El padre espera con `wait4` (`WNOHANG`) + `sched_yield` e imprime `highmem: status=<code>\n`; si el hijo muere por señal añade ` raw=<status>`. El fixture valida la región alta y escribe `highmem: ok\n`. |
| `filemap` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/filemap", argv, NULL)` con `argv = ["filemap", NULL]`. El padre espera con `wait4` (`WNOHANG`) + `sched_yield` e imprime `filemap: status=<code>\n`; si el hijo muere por señal añade ` raw=<status>`. El fixture valida el `mmap` file-backed de tmpfs (con `MAP_SHARED\|PROT_WRITE`, `msync` y `mprotect` RO->RW) y `CpioFs`, los pins compartidos con `/proc/meminfo` y escribe `filemap: shared rw ok`/`filemap: share ok`/`filemap: ok\n`. |
| `fsat` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/fsat", argv, NULL)` con `argv = ["fsat", NULL]` mediante `run_fixture_builtin`. El padre espera con `wait4(WNOHANG)` + `sched_yield` e imprime `fsat: status=<code>\n`; el fixture valida las syscalls `*at` con `dirfd` real y escribe `fsat: ok\n` o `fsat: fail\n`. |
| `xattrflock` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/xattrflock", argv, NULL)` con `argv = ["xattrflock", NULL]` mediante `run_fixture_builtin`. El padre espera con `wait4(WNOHANG)` + `sched_yield` e imprime `xattrflock: status=<code>\n`; el fixture valida xattrs y `flock` y escribe `xattrflock: ok\n` o `xattrflock: fail\n`. |
| `mknod` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/mknod", argv, NULL)` con `argv = ["mknod", NULL]` mediante `run_fixture_builtin`. El padre espera con `wait4(WNOHANG)` + `sched_yield` e imprime `mknod: status=<code>\n`; el fixture valida `mknod`/`mknodat`, FIFO y regulares y escribe `mknod: ok\n` o `mknod: fail\n`. |
| `net` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/net", argv, NULL)` con `argv = ["net", NULL]` mediante `run_fixture_builtin`. El padre espera con `wait4(WNOHANG)` + `sched_yield` e imprime `net: status=<code>\n`; el fixture hace UDP ping/pong contra `10.0.2.2:45678` y escribe `net: ok\n` o `net: fail\n`. |
| `tcp` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/tcp", argv, NULL)` con `argv = ["tcp", NULL]` mediante `run_fixture_builtin`. El padre espera con `wait4(WNOHANG)` + `sched_yield` e imprime `tcp: status=<code>\n`; el fixture hace TCP cliente ping/pong contra `10.0.2.2:45679` y escribe `tcp: ok\n` o `tcp: fail\n`. |
| `tcp-server` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/tcp-server", argv, NULL)` con `argv = ["tcp-server", NULL]` mediante `run_fixture_builtin`. El padre espera con `wait4(WNOHANG)` + `sched_yield` e imprime `tcp-server: status=<code>\n`; el fixture escucha en `0.0.0.0:45679`, acepta una conexión, responde `tcp-server: hello\n` y escribe `tcp-server: ok\n` o `tcp-server: fail\n`. |
| `job` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/job", argv, NULL)` con `argv = ["job", NULL]`. El padre espera con `wait4` (`WNOHANG`) + `sched_yield` e imprime `job: status=<code>\n`; si el hijo muere por señal añade ` raw=<status>`. El fixture valida `SIGSTOP`/`WUNTRACED`, `SIGCONT`/`WCONTINUED` y `SIGKILL` al grupo y escribe `job: ok\n`. |
| `dyn` | Ejecuta `fork` y, en el hijo, `execve(59, "/usr/bin/hello-dyn", argv, NULL)` con `argv = ["hello-dyn", NULL]`. El padre espera con `wait4` (`WNOHANG`) + `sched_yield` e imprime `dyn: status=<code>\n`; si el hijo muere por señal añade ` raw=<status>`. El programa dinámico imprime `hello dynamic\n` y sale con 0 cuando el kernel carga `PT_INTERP`/`ld.so`. |
| `bash` | Ejecuta `fork` y, en el hijo, `execve(59, "/usr/bin/bash", argv, NULL)` con argv fijo `["bash", "-c", <comando>, NULL]`: `echo bash-ok`, un pipeline hacia `cat` con `pipe-ok` y `ls`/`head`. El padre espera con `wait4` (`WNOHANG`) + `sched_yield` e imprime `bash: status=<code>\n`; si el hijo muere por señal añade ` raw=<status>`. Bash, dinámico, imprime `bash-ok` y `pipe-ok`; es el fixture del Bloque 4. |
| `pty` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/pty", argv, NULL)` con `argv = ["pty", NULL]`. El padre espera con `wait4` (`WNOHANG`) + `sched_yield` e imprime `pty: status=<code>\n`; si el hijo muere por señal añade ` raw=<status>`. El fixture abre `/dev/ptmx`, crea `/dev/pts/<N>`, ejecuta `bash -i` sobre el esclavo y escribe `pty: ok\n` o `pty: fail <step> [<errno>]\n`. |
| `ptyjob` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/ptyjob", argv, NULL)` con `argv = ["ptyjob", NULL]`. El padre espera con `wait4` (`WNOHANG`) + `sched_yield` e imprime `ptyjob: status=<code>\n`; si el hijo muere por señal añade ` raw=<status>`. El fixture valida `bash -i` con `SIGWINCH`/`trap`, Ctrl-Z, `jobs`, `bg`, `fg`, `kill -9 %1` y `exit`, y escribe `ptyjob: ok\n` o `ptyjob: fail <step> [<errno>]\n`. |
| `pthread` | Ejecuta `fork` y, en el hijo, `execve(59, "/usr/bin/pthread", argv, NULL)` con `argv = ["pthread", NULL]`. El padre espera con `wait4` (`WNOHANG`) + `sched_yield` e imprime `pthread: status=<code>\n`; si el hijo muere por señal añade ` raw=<status>`. El fixture usa pthreads de glibc (create/join, mutex y condición) y escribe `pthread: join ok`, `pthread: cond ok`, `pthread: ok` o `pthread: fail <step>`. |
| `bb [args]` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/busybox", argv, NULL)` con `argv = ["busybox", args..., NULL]`; acepta hasta 8 argumentos separados por espacios o tabs, cada uno de hasta 63 bytes. El padre espera con `wait4` + `sched_yield` e imprime `bb: status=<code>\n`; si el `execve` falla, el hijo imprime `bb: exec error <errno>\n`. |
| `bsh` | Ejecuta `fork` y, en el hijo, `execve(59, "/bin/busybox", argv, NULL)` con `argv = ["busybox", "sh", "-c", "echo hi", NULL]`. El padre espera con `wait4` + `sched_yield` e imprime `bsh: status=<code>\n`; si el `execve` falla, el hijo imprime `bsh: exec error <errno>\n`. No acepta argumentos. |
| `ls [ruta]` | Abre el directorio (por defecto `/`) con `openat(257)` y lista las entradas con `getdents64(217)`, un nombre por línea; omite `.` y `..`. |
| `cat <ruta>` | Abre el archivo con `openat(257)`, copia su contenido a stdout con `read(0)` y lo cierra con `close(3)`. |
| `mount <origen> <destino> <tipo>` | Llama a `mount(165)` con los tres argumentos NUL-terminados y sin flags; imprime `mount: status=0` o `mount: error <errno>`. Lo usa `nvme-smoke.py` para `/dev/nvme0n1` en `/mnt`. |
| `umount <destino>` | Llama a `umount2(166, 0)`; imprime `umount: status=0` o `umount: error <errno>`. |
| `sync` | Llama a `sync(162)`; imprime `sync: status=0` o `sync: error <errno>`. |
| `write <ruta> <texto>` | Abre con `openat(257, O_WRONLY|O_CREAT|O_TRUNC, 0644)`, escribe el resto de la línea más `\n`, cierra e imprime `write: status=0` o `write: error <errno>`. |
| `clear` | Emite `ESC[2J ESC[H`. |
| `exit` | Termina con estado 0. |

Los comandos desconocidos se reportan por stdout. `ls` y `cat` aceptan la ruta
como primer argumento (sin espacios); en caso de error imprimen
`ls: error <errno>` o `cat: error <errno>` con el errno positivo.

### `fork`: ciclo fork/exit/wait sin exec

`fork` demuestra el ciclo completo de procesos sin `exec`:

1. El shell llama a `fork` (`rax = 57`). El kernel devuelve **dos veces**:
   0 en el hijo y el pid del hijo en el padre.
2. El hijo continúa después del `syscall` con una copia del espacio de
   direcciones del shell, imprime `child pid <getpid()>\n` y llama a
   `exit(7)`. No vuelve al bucle de la shell.
3. El padre, en bucle, llama a `wait4(pid, &status, WNOHANG, 0)`:
   - devuelve `0` si el hijo aún no terminó; entonces llama a `sched_yield`
     (`rax = 24`) y reintenta;
   - devuelve el pid cuando el hijo terminó; el padre imprime
     `wait pid=<pid> status=<code>\n`, con
     `code = (status >> 8) & 0xff`;
   - un valor negativo es `-errno` y el padre imprime
     `fork: wait error <errno>\n`, abandonando el builtin.
4. Si `fork` falla, el shell imprime `fork: error <errno>\n`.

El kernel ya soporta **`wait4` bloqueante**; el builtin `fork` (y el resto de
builtins que cosechan hijos) mantiene a propósito el sondeo con `WNOHANG` y
`sched_yield` entre intentos para no cambiar el flujo del fixture.

Ejemplo (el orden de las líneas del hijo y del padre puede variar según el
planificador; el pid es el que asigne el kernel):

```text
kernel> fork
child pid 2
wait pid=2 status=7
kernel>
```

### `run`: fork + execve(59)

`run` encadena `fork` y `execve`:

1. Construye en su frame de pila la ruta `/bin/echo\0` y el argv
   `["echo", "hello", "from", "exec"]` como un array local `[u64; 5]` de
   punteros terminado en NULL.
2. Llama a `fork` (`rax = 57`). En el hijo, `execve` (`rax = 59`) recibe
   `rdi` = ruta, `rsi` = argv y `rdx` = NULL (envp vacío). Si el kernel
   acepta la llamada, el hijo deja de ejecutar la shell y arranca en el
   `_start` de `/bin/echo` con un stack inicial nuevo.
3. Si `execve` devuelve un valor negativo, el hijo (que sigue siendo la
   shell) imprime `run: exec error <errno>\n` y sale con `exit(1)`.
4. El padre espera igual que en `fork` (`wait4` con `WNOHANG` y
   `sched_yield`) y, al cosechar, imprime `run: status=<code>\n` con
   `code = (status >> 8) & 0xff`.

Salida esperada (el orden de las líneas del hijo y del padre puede variar):

```text
kernel> run
hello from exec
run: status=0
kernel>
```

Los dos marcadores contractuales son `hello from exec` (lo escribe
`/bin/echo`) y `run: status=0` (lo escribe el padre tras el `exit(0)` del
programa ejecutado).

### `spin`: fixture de preempción por timer

`spin` valida la preempción por timer. El planificador combina las salidas de
syscall con la IRQ 32: un hijo que gira en ring 3 sin syscalls también puede
ser desalojado. El builtin encadena `fork` + `execve`:

1. Construye en su frame la ruta `/bin/spin\0`, el argv `["spin", NULL]` y
   llama a `fork` (`rax = 57`).
2. En el hijo, `execve` (`rax = 59`) recibe `rdi` = ruta, `rsi` = argv y
   `rdx` = NULL. Si falla, el hijo sigue ejecutando la shell, imprime
   `spin: exec error <errno>\n` y sale con `exit(1)`.
3. El padre imprime `spin: parent alive\n` inmediatamente después del `fork`
   y consulta `wait4(pid, &status, WNOHANG, 0)` en bucle, cediendo la CPU con
   `sched_yield` (`rax = 24`) mientras el hijo siga vivo. Al cosecharlo
   imprime `spin: status=<code>\n` con `code = (status >> 8) & 0xff`.
4. `/bin/spin` (`spin.rs`) ejecuta un bucle de 300.000.000 iteraciones con
   `core::hint::black_box` sobre el contador, sin ninguna syscall dentro del
   bucle. Al terminar escribe `spin done\n` por stdout (`write` 1) y sale con
   `exit(0)`; su panic handler sale con 1. La constante `SPIN_ITERS` se puede
   ajustar en el fuente. En QEMU/TCG el bucle tarda varios segundos, bastante
   más que el tick del LAPIC (`TIMER_INITIAL_COUNT = 100_000`, no calibrado).

Marcadores contractuales:

- `spin: parent alive`: el padre sobrevivió al `fork`, se ejecutó e imprime
  este marcador antes de entrar en el bucle de espera.
- `spin done`: el hijo completó el bucle; solo después usa `write`/`exit` para
  avisar y terminar.
- `spin: status=0`: el padre cosechó al hijo con `wait4` y el estado de salida
  es 0.

Para validar la preempción hay que mirar si el padre progresa **durante** el
bucle del hijo, no solo el orden de las líneas. Sin preempción por timer, una
vez que el planificador le da la CPU al hijo, este no vuelve al kernel hasta
terminar: el padre ya ha impreso `spin: parent alive` y queda desplanificado
en el bucle de `wait4`/`sched_yield` hasta que llega `spin done`. Con
preempción por timer, la interrupción del temporizador desaloja al hijo, el
kernel registra `kernel: preempt <n> from=<pid> to=<pid>` y el padre sigue
ejecutando su bucle de polling mientras el spin continúa; los tres marcadores
deben seguir apareciendo y el sistema no debe quedarse sin planificar al padre.
`qemu/preempt-smoke.py` automatiza esta comprobación y exige al menos una línea
`kernel: preempt `. El orden exacto entre las líneas del padre y del hijo
depende del planificador; lo contractual es que aparezcan las tres, que haya
preempción y que el último estado sea 0.

Salida esperada (el orden puede variar según el planificador):

```text
kernel> spin
kernel: preempt 1 from=2 to=1
spin: parent alive
kernel: preempt 2 from=1 to=2
...
spin done
spin: status=0
kernel>
```

### `fpu`: fixture de XMM a través de syscalls y preempción

`fpu` valida que el kernel conserva el estado FPU/SSE por tarea. El builtin
encadena `fork` + `execve` igual que `spin`:

1. Construye en su frame la ruta `/bin/fpu\0`, el argv `["fpu", NULL]` y llama
   a `fork` (`rax = 57`).
2. En el hijo, `execve` (`rax = 59`) recibe `rdi` = ruta, `rsi` = argv y
   `rdx` = NULL. Si falla, el hijo sigue ejecutando la shell, imprime
   `fpu: exec error <errno>\n` y sale con `exit(1)`.
3. El padre consulta `wait4(pid, &status, WNOHANG, 0)` en bucle, cediendo la
   CPU con `sched_yield` (`rax = 24`) mientras el hijo siga vivo. Al
   cosecharlo imprime `fpu: status=<code>\n` con `code = (status >> 8) & 0xff`.
4. `/bin/fpu` (`fpu.rs`) ejecuta esta secuencia usando solo SSE2 (sin AVX ni
   registros YMM):
   - `_start` naked carga ocho vectores de 16 bytes desde `.rodata` en
     XMM0..XMM7 con `movdqu`.
   - Ejecuta 1000 `sched_yield` (`rax = 24`) con el contador en `r8`. La ABI
     del kernel solo modifica `rax`, `rcx` y `r11` en cada syscall, así que
     `r8` debe sobrevivir; los XMM deben hacerlo gracias al FXSAVE/FXRSTOR por
     tarea.
   - Gira 300.000.000 iteraciones (`dec r9` / `jnz`) sin ninguna syscall. Solo
     la interrupción del timer puede desalojar la tarea, y el cambio de
     contexto debe guardar y restaurar los XMM.
   - Guarda XMM0..XMM7 en el buffer `OUT` de `.bss` con `movdqu`, llama a
     `verify_main` y ejecuta `ud2`.
   - `verify_main` compara `OUT` con los vectores de `.rodata`: si coinciden
     escribe `fpu ok\n` y sale con 0; si no, escribe `fpu mismatch\n` y sale
     con 1. El panic handler sale con 1.

Marcadores contractuales:

- `fpu ok`: el hijo verificó que los ocho registros XMM conservaron sus
  patrones a través de las 1000 syscalls y del spin preemptable.
- `fpu: status=0`: el padre cosechó al hijo con `wait4` y el estado de salida
  es 0.

Si el kernel no habilita SSE (`CR4.OSFXSR`) o no guarda/restaura el estado
FPU/SSE por tarea, el hijo puede fallar con `fpu mismatch` (estado 1) o
provocar un `#UD` en el primer `movdqu`; en ambos casos no aparece `fpu ok` y
el padre reporta un estado distinto de 0. El fixture no usa `fxsave` desde
usuario: se apoya en que el kernel lo haga en cada entrada/salida y en cada
cambio de contexto.

Salida esperada (el orden de `fpu ok` y `fpu: status=0` puede variar):

```text
kernel> fpu
fpu ok
fpu: status=0
kernel>
```

### `sig`: fixture de señales POSIX

`sig` valida el camino mínimo de señales sin libc: `rt_sigaction`, entrega de
`SIGUSR1`, `rt_sigreturn` desde el restorer y `SIG_IGN` para `SIGTERM`. El
builtin encadena `fork` + `execve` igual que `spin` y `fpu`:

1. Construye en su frame la ruta `/bin/sig\0`, el argv `["sig", NULL]` y llama
   a `fork` (`rax = 57`).
2. En el hijo, `execve` (`rax = 59`) recibe `rdi` = ruta, `rsi` = argv y
   `rdx` = NULL. Si falla, el hijo sigue ejecutando la shell, imprime
   `sig: exec error <errno>\n` y sale con `exit(1)`.
3. El padre consulta `wait4(pid, &status, WNOHANG, 0)` en bucle, cediendo la
   CPU con `sched_yield` (`rax = 24`) mientras el hijo siga vivo. Al
   cosecharlo imprime `sig: status=<code>\n` con
   `code = (status >> 8) & 0xff` (válido para salidas normales). Si el hijo
   muere por señal, ese decodificado simplificado también puede dar 0; por eso
   el contrato real son los marcadores del hijo y la ausencia de
   `sig ignore ok` delata la muerte por `SIGTERM`.
4. `/bin/sig` (`sig.rs`) hace:
   - Instala `handler` para `SIGUSR1` (10) con
     `rt_sigaction(13, SIGUSR1, &act, NULL, 8)`. El `struct sigaction` del
     kernel son cuatro `u64` (32 bytes): `handler`, `flags = 0`, `restorer` y
     `mask = 0`; `sigsetsize` es 8.
   - `kill(62, getpid(), SIGUSR1)`. El kernel entrega la señal al volver de la
     syscall: ejecuta `handler`, que guarda el número en el atómico `HANDLED`,
     y el `ret` del handler cae en el stub naked `restorer`
     (`mov eax, 15; syscall; ud2`). Ese stub ejecuta `rt_sigreturn` (15) con
     `rsp` apuntando al frame guardado y reanuda el contexto interrumpido.
   - Comprueba `HANDLED == 10`; si no, imprime `sig handler fail\n` y falla.
   - Instala `SIG_IGN` (`handler = 1`, `restorer = 0`, `mask = 0`) para
     `SIGTERM` (15) y ejecuta `kill(62, getpid(), SIGTERM)`. Si el kernel
     respeta `SIG_IGN`, el proceso sigue vivo e imprime `sig ignore ok\n`.
   - En éxito escribe `sig handler ok\n` y `sig ignore ok\n` y sale con
     `exit(0)`. Cualquier fallo de syscall imprime `sig: fail\n` y sale con 1;
     si el kernel mata al proceso con `SIGTERM`, no aparece `sig ignore ok` y
     el padre reporta un estado distinto de 0.

Marcadores contractuales:

- `sig handler ok`: el handler de `SIGUSR1` se ejecutó, guardó 10 en
  `HANDLED` y el restorer completó `rt_sigreturn` sin perder el flujo.
- `sig ignore ok`: el proceso sobrevivió a `kill(self, SIGTERM)` con
  `SIG_IGN` instalado.
- `sig: status=0`: el padre cosechó al hijo con `wait4` y el estado de salida
  es 0.

Salida esperada (el orden de las líneas del hijo y del padre puede variar):

```text
kernel> sig
sig handler ok
sig ignore ok
sig: status=0
kernel>
```

El fixture no usa libc, allocador ni crates; el handler es una función
`extern "C"` normal y el restorer es naked. `SIGKILL` no se prueba porque no
se puede capturar ni ignorar; `Ctrl-C` sobre la consola se valida de forma
interactiva, no desde este programa.

### `highmem`: región alta de usuario, mmap y SIGSEGV

`highmem` valida la región alta de F2 descrita en el documento externo de
kernel-meta `docs/22-f2-dinamico-mmap-ldso.md` §2. El builtin
encadena `fork` + `execve` igual que `poll`:

1. Construye `/bin/highmem\0` y argv `["highmem", NULL]`, hace `fork` (57) y,
   en el hijo, `execve(59, "/bin/highmem", argv, NULL)`. Si falla, el hijo
   sigue ejecutando la shell, imprime `highmem: exec error <errno>\n` y sale
   con 1.
2. El padre consulta `wait4(pid, &status, WNOHANG, 0)` en bucle y cede la CPU
   con `sched_yield` (24) mientras el hijo siga vivo. Al cosecharlo imprime
   `highmem: status=<code>\n` con `code = (status >> 8) & 0xff`; si el hijo
   murió por señal añade ` raw=<status>` a la misma línea para que el smoke
   distinga ese caso de una salida normal.
3. `/bin/highmem` (`highmem.rs`) usa syscalls crudas y `core::hint::black_box`
   para que el compilador no elimine los accesos. En orden:
   - `mmap(NULL, 64 KiB, PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS, -1,
     0)` debe devolver una dirección en
     `[USER_HIGH_BASE, USER_HIGH_BASE+4 GiB)` (`0x0000_0010_0000_0000`).
     Escribe un patrón de 64 bits al inicio de cada página y lo relee.
   - `mmap(..., PROT_READ|PROT_WRITE|PROT_EXEC, MAP_PRIVATE|MAP_ANONYMOUS,
     ...)` debe tener éxito (W+X anónimo privado compatible Linux); otro mapeo
     anónimo privado RW recorre `mprotect` RW -> RWX -> RX -> RW sin error.
   - `mprotect` de la primera página a `PROT_READ`; un hijo que escribe en
     ella debe morir con `SIGSEGV` (`(status & 0x7f) == 11`) y nunca imprimir
     el marcador de éxito.
   - `munmap` de los 64 KiB; un hijo que lee la primera dirección debe morir
     con `SIGSEGV`.
   - `write(1, USER_HIGH_BASE+0x0200_0000, 1)` sobre una dirección alta sin
     mapear debe devolver `-EFAULT` (-14); la dirección no se toca desde modo
     usuario.
   - `mmap(USER_HIGH_BASE+0x0100_0000, 4096, PROT_READ|PROT_WRITE,
     MAP_PRIVATE|MAP_ANONYMOUS|MAP_FIXED, -1, 0)` debe devolver exactamente
     esa dirección; escribe, relee y `munmap` de una página.
   - Imprime `highmem: ok\n` y sale con 0. Cualquier resultado inesperado
     (incluido un `fork` o `wait4` con error) imprime `highmem: fail\n` y sale
     con 1.

Marcadores contractuales: `highmem: ok` y `highmem: status=0`. El smoke
`../qemu/high-smoke.py` los exige y además espera el prompt `kernel> `
siguiente. Este fixture necesita el kernel con la región alta; contra un
kernel sin ella imprime `highmem: fail` y el smoke falla, así que no debe
usarse como gate hasta que la integración de F2 aterrice.

### `filemap`: mmap file-backed sobre tmpfs y CpioFs

`filemap` valida el `mmap` file-backed del Bloque 2 de F2 descrito en el
documento externo de kernel-meta `docs/22-f2-dinamico-mmap-ldso.md` §3.3/§4.5.
El builtin encadena `fork` + `execve` igual que
`highmem`:

1. Construye `/bin/filemap\0` y argv `["filemap", NULL]`, hace `fork` (57) y,
   en el hijo, `execve(59, "/bin/filemap", argv, NULL)`. Si falla, el hijo
   sigue ejecutando la shell, imprime `filemap: exec error <errno>\n` y sale
   con 1.
2. El padre consulta `wait4(pid, &status, WNOHANG, 0)` en bucle y cede la CPU
   con `sched_yield` (24) mientras el hijo siga vivo. Al cosecharlo imprime
   `filemap: status=<code>\n` con `code = (status >> 8) & 0xff`; si el hijo
   murió por señal añade ` raw=<status>` a la misma línea.
3. `/bin/filemap` (`filemap.rs`) usa syscalls crudas y
   `core::hint::black_box` para que el compilador no elimine los accesos. En
   orden:
   - `openat(AT_FDCWD, "/hello.txt", O_RDWR)` y
     `mmap(NULL, 4096, PROT_READ, MAP_PRIVATE, fd, 0)` deben exponer el
     contenido del tmpfs; comprueba el prefijo `hello from tmpfs\n` y
     desmapea con `munmap`.
   - `mmap(..., MAP_PRIVATE, fd, 1)` con `offset` no alineado a 4 KiB debe
     devolver `-EINVAL` (-22).
   - `mmap(NULL, 4096, PROT_READ|PROT_WRITE, MAP_SHARED, fd, 0)` sobre tmpfs
     (`shared_writable`) debe devolver una dirección válida y alineada y ver
     el contenido original. Un segundo `mmap` `MAP_SHARED` de solo lectura
     comparte la misma página: tras escribir `shared-write` por el primer
     mapping, el segundo lo lee sin desmapear.
   - `msync` con `MS_SYNC` escribe de vuelta al inodo mientras el mapping
     sigue vivo y `pread64` ve el patrón; `MS_ASYNC` y
     `MS_ASYNC|MS_INVALIDATE` devuelven 0; `0` y `MS_SYNC|MS_ASYNC` devuelven
     `-EINVAL`.
   - `mprotect` RO->RW sobre el segundo mapping `MAP_SHARED` de tmpfs devuelve
     0 y conserva pin y compartición: una escritura `mprotect-rw` se ve en el
     primer mapping y, tras `msync(MS_SYNC)`, en el inodo. Después restaura
     `hello from tmpfs\n` por el mapping compartido, hace `msync`, lo
     comprueba por el primer mapping y por `pread64`, desmapea ambos mappings
     y escribe `filemap: shared rw ok\n`.
   - `openat("/usr/bin/hello-dyn")`: si devuelve `-ENOENT` (-2) imprime
     `filemap: cpio skip\n` y continúa; cualquier otro error falla. Si abre,
     `mmap(..., PROT_READ|PROT_WRITE, MAP_SHARED, fd, 0)` debe devolver
     `-EINVAL` porque el `CpioFs` no es `shared_writable`; un `MAP_SHARED` de
     solo lectura seguido de `mprotect(PROT_WRITE)` también devuelve `-EINVAL`.
     Con `PageCacheRefs:` de `/proc/meminfo`, un `MAP_PRIVATE`
     `PROT_READ|PROT_EXEC` debe exponer el magic ELF (`\x7fELF`), añadir un
     pin, compartirlo al hacer `fork` y liberarlo con `munmap`; imprime
     `filemap: share ok\n` y `filemap: cpio ok\n`.
   - Imprime `filemap: ok\n` y sale con 0. Cualquier resultado distinto del
     esperado imprime `filemap: fail\n` y sale con 1.

Marcadores contractuales: `filemap: shared rw ok`, `filemap: ok` y
`filemap: status=0`; además, si el kernel ya monta el initramfs como `CpioFs`
en `/usr`, aparecen `filemap: share ok` y `filemap: cpio ok`.
`filemap: cpio skip` es válido y el smoke `../qemu/filemap-smoke.py` lo
registra sin fallar,
para que el fixture pueda usarse antes de que aterrice el montaje del
Bloque 2. El smoke exige también el prompt `kernel> ` siguiente.

### `dyn`: hello-dyn dinámico con ld.so

`dyn` es el builtin del test e2e del Bloque 3. No hay binario propio: la shell
hace `fork` y el hijo ejecuta `execve(59, "/usr/bin/hello-dyn", argv, NULL)`
con `argv = ["hello-dyn", NULL]`. El fichero viene de `cache/rootfs` y
`build.sh` lo empaqueta como `usr/bin/hello-dyn`; es un `ET_DYN` dinámico con
`PT_INTERP = /lib64/ld-linux-x86-64.so.2`, imprime `hello dynamic\n` y sale con
0 cuando el kernel mapea el intérprete, construye el auxv completo y entra en
`ld.so`. El padre espera con `wait4(WNOHANG)` + `sched_yield` e imprime
`dyn: status=<code>\n`; si el hijo muere por señal añade ` raw=<status>`. Si el
`execve` falla, el hijo imprime `dyn: exec error <errno>\n` y sale con 1.
Marcadores contractuales: `hello dynamic` y `dyn: status=0`. El smoke
`../qemu/dyn-smoke.py` los exige, espera el prompt siguiente y falla con un
mensaje claro si la imagen no contiene `/usr/bin/hello-dyn`, el intérprete o
`libc.so.6`, o si el loader devuelve `ENOEXEC`/`ENOENT`. Requiere el loader del
Bloque 3 integrado; contra un kernel sin él, el paso se omite con `DYN=0`.

### `bash`: bash y coreutils dinámicos

`bash` es el builtin del test e2e del Bloque 4. No hay binario propio: la shell
hace `fork` y el hijo ejecuta `execve(59, "/usr/bin/bash", argv, NULL)` con
`argv = ["bash", "-c", "echo bash-ok; echo pipe-ok | cat; ls /usr | head -n
1", NULL]`. La línea de comandos es una cadena estática NUL-terminada porque el
parser de la shell no admite comillas; el array local `[u64; 4]` solo guarda
sus punteros y el NULL final. El padre espera con `wait4(WNOHANG)` +
`sched_yield` e imprime `bash: status=<code>\n`; si el hijo muere por señal
añade ` raw=<status>`. Si el `execve` falla, el hijo imprime
`bash: exec error <errno>\n` y sale con 1.

Bash viene de `cache/rootfs` y `build.sh` lo empaqueta como `usr/bin/bash`
junto con `libreadline.so.8`, `libncursesw.so.6`, `libcap.so.2`,
`libpcre2-8.so.0` y los coreutils `ls`, `cat`, `grep`, `sort`, `wc`, `head`,
`env`, `id`, `uname`, `echo`, `true`, `false` y `sleep`. Es un binario
dinámico de Arch con `PT_INTERP = /lib64/ld-linux-x86-64.so.2`; el comando
ejercita el intérprete, `libc`, readline/ncurses, `pipe`/`fork`/`execve`/
`wait4` dentro de bash y las bibliotecas de `ls` (`libcap`) y `cat`. Marcadores
contractuales: `bash-ok`, `pipe-ok` y `bash: status=0`. El smoke
`../qemu/bash-smoke.py` los exige, espera el prompt siguiente y falla con un
mensaje claro si la imagen no contiene bash, readline, ncurses, libc, el
intérprete o los coreutils del comando, o si el loader devuelve
`ENOEXEC`/`ENOENT`. Requiere el Bloque 4 integrado; contra un kernel sin él, el
paso se omite con `BASH=0`.

### `pty`: terminal virtual y `bash -i`

`pty` es el fixture del Bloque 6. No hay binario oculto: la shell hace `fork`
y el hijo ejecuta `execve(59, "/bin/pty", ["pty", NULL])`; el programa es
`pty.rs` y enlaza con `user.ld` como el resto. Secuencia:

1. `openat(257, AT_FDCWD, "/dev/ptmx", O_RDWR)`; si falla imprime
   `pty: fail open-master <errno>` (por ejemplo, `2`/ENOENT si falta el nodo).
2. `ioctl(16, master, TIOCSPTLCK, &mut 0i32)` para desbloquear el esclavo
   (`0x4004_5431`) y `ioctl(16, master, TIOCGPTN, &mut 0u32)` para obtener el
   índice `N` (`0x8004_5430`).
3. Construye `/dev/pts/<N>` en un buffer fijo de 64 bytes y la abre con
   `openat` y `O_RDWR`; si falla imprime `pty: fail open-slave <errno>`.
4. `fork` (57). El hijo hace `setsid` (112), `ioctl(slave, TIOCSCTTY, 0)`
   (`0x540e`), `dup2` (33) del esclavo sobre 0, 1 y 2, cierra maestro y
   esclavo y ejecuta `/usr/bin/bash` con `["bash", "-i", NULL]` y entorno
   `["TERM=dumb", "PS1=pty$ ", NULL]`. Cada fallo imprime
   `pty: fail <step> <errno>` y sale con 1; el `execve` fallido usa el paso
   `exec`.
5. El padre cierra el esclavo, escribe `echo pty-ok\n` al maestro con `write`
   (1), refleja en stdout todo lo que lee del maestro y usa `poll` (7) con un
   timeout acotado por intentos para esperar el eco de la línea y la salida
   `pty-ok`. Exige **dos** apariciones del marcador (eco y salida); si no
   llegan, imprime `pty: fail timeout` y sale con 1.
6. Con los marcadores presentes escribe `exit\n`, espera al hijo con
   `wait4(61, pid, &status, WNOHANG)` + `sched_yield` (24) y comprueba que el
   estado sea 0; si no lo cosecha tras el límite, lo mata con `kill` (62,
   `SIGKILL`) y reintenta. En éxito imprime `pty: ok\n` y sale con 0; si el
   hijo murió por señal o el código no es 0 imprime `pty: fail status
   <raw>` y sale con 1.

Marcadores contractuales: `pty-ok` (el eco de la línea y la salida de bash;
el fixture refleja el transcript en la consola), `pty: ok` y
`pty: status=0` (lo imprime el builtin de la shell tras cosechar). El smoke
`../qemu/pty-smoke.py` exige los tres y el prompt `kernel> ` siguiente; además
falla con un mensaje claro si falta `bin/pty` o la closure de bash en el cpio,
o si el guest reporta `pty: fail open-master 2` (`/dev/ptmx` ausente),
`open-slave` (`/dev/pts/N` inaccesible) o `ptnum`/`unlock` (ioctls sin
implementar). Este fixture necesita el Bloque 6 integrado; contra un kernel
sin PTY falla con los marcadores `pty: fail`. Limitación: este fixture solo valida el eco y `exit`; el job control
de `bash -i` se prueba en `ptyjob`.

### `mknod`: FIFO y nodos regulares

`mknod` es el fixture de F3.1-c para `mknod`/`mknodat` y FIFOs con nombre. La
shell hace `fork` + `execve(59, "/bin/mknod", ["mknod", NULL])` mediante el
builtin `mknod` y `run_fixture_builtin`; el programa:

1. Abre `/tmp` con `openat(AT_FDCWD, O_RDONLY|O_DIRECTORY)`; si falla, sale con
   1.
2. Limpia restos de una ejecución anterior con `unlinkat` (incluido
   `AT_REMOVEDIR` para el directorio) y crea `/tmp/mknod` con `mkdirat`.
3. Crea una FIFO con `mknodat(dir, "mknod/fifo", S_IFIFO|0600, 0)` y comprueba
   con `newfstatat` que los bits de tipo de `st_mode` son `S_IFIFO`.
4. Abre el lector con `O_RDONLY|O_NONBLOCK` y el escritor con
   `O_WRONLY|O_NONBLOCK`; escribe un byte (`F`), lo lee del lector y comprueba
   que coincide.
5. Cierra el escritor (último escritor) y hace otra lectura: debe devolver 0
   (EOF) sin bloquear; después cierra el lector.
6. Crea un fichero regular con `mknodat(S_IFREG|0640)` y otro con `mknod`
   absoluto (`/tmp/mknod/abs`, `S_IFREG|0600`), y comprueba `S_IFREG` con
   `newfstatat`.
7. Borra las entradas con `unlinkat` (incluido `AT_REMOVEDIR` para el
   directorio), cierra el descriptor de `/tmp`, imprime `mknod: ok` y sale con
   0. Cualquier resultado inesperado imprime `mknod: fail` y sale con 1.

Marcadores contractuales: `mknod: ok` y `mknod: status=0` (lo imprime el
builtin de la shell). El smoke `../qemu/mknod-smoke.py` los exige junto con el
prompt `kernel> ` siguiente y no necesita busybox ni `cache/rootfs` porque
`build.sh` empaqueta siempre `bin/mknod`. Limitación: no cubre `O_RDWR` sobre
FIFO, nodos de carácter/bloque/socket, `dev_t`, apertura bloqueante ni permisos
efectivos.

### `net`: UDP ping/pong en QEMU user-mode

`net` es el fixture de F3.2 para UDP. La shell hace `fork` +
`execve(59, "/bin/net", ["net", NULL])` mediante el builtin `net` y
`run_fixture_builtin`; el programa:

1. Crea un socket `socket(41, AF_INET, SOCK_DGRAM, 0)`.
2. Hace `bind(49, fd, 0.0.0.0:0, 16)` para reservar un puerto efímero y
   comprueba con `getsockname(51, fd, &local, &len)` que la familia es
   `AF_INET` y el puerto no es cero.
3. Envía `ping` con
   `sendto(44, fd, "ping", 4, 0, 10.0.2.2:45678, 16)`.
4. Bloquea en `recvfrom(45, fd, buf, 32, 0, &source, &source_len)` hasta recibir
   `pong` y exige que el origen sea `10.0.2.2:45678`.
5. Cierra el socket, imprime `net: ok` y sale con 0; cualquier fallo imprime
   `net: fail` y sale con 1.

Marcadores contractuales: `net: ok` y `net: status=0` (este último lo imprime
el builtin de la shell). El smoke `../qemu/net-smoke.py` los exige junto con el
prompt `kernel> ` siguiente, levanta el servidor UDP del host en
`0.0.0.0:45678` y comprueba que recibió el datagrama. No necesita busybox ni
`cache/rootfs`: `build.sh` empaqueta siempre `bin/net`. Limitaciones: la red
user-mode es local (`10.0.2.15/24`, puerta de enlace `10.0.2.2`) y el smoke es
hermético (sin Internet ni DNS externo); el fixture usa `sendto` bloqueante y
no reintenta `EAGAIN`; si el ARP no está resuelto, falla. El kernel sí soporta
`O_NONBLOCK`/`SOCK_NONBLOCK`/`MSG_DONTWAIT`, `sendmsg`/`sendmmsg`/`recvmsg` e
ICMP `SOCK_DGRAM`/`SOCK_RAW` con `ping_group_range`; quedan fuera IPv6,
offloads/VLAN/jumbo/varias colas, NICs más allá de virtio/e1000e/r8169 y
cobertura incompleta de errores ICMP.

### `tcp`: TCP cliente ping/pong en QEMU user-mode

`tcp` es el fixture de F3.2 para TCP cliente. La shell hace `fork` +
`execve(59, "/bin/tcp", ["tcp", NULL])` mediante el builtin `tcp` y
`run_fixture_builtin`; el programa:

1. Crea un socket `socket(41, AF_INET, SOCK_STREAM, 0)`.
2. Hace `connect(42, fd, 10.0.2.2:45679, 16)` en un bucle acotado: si devuelve
   `EAGAIN` (11), cede la CPU con `sched_yield(24)` y reintenta; cualquier otro
   error falla.
3. Escribe `ping` con `write(1, fd, ...)`; como el kernel envía como mucho un
   MSS, un `EAGAIN` de escritura también cede la CPU y reintenta.
4. Lee `pong` con `read(0, fd, ...)` bloqueante hasta completar cuatro bytes.
5. Cierra el socket, imprime `tcp: ok` y sale con 0; cualquier fallo imprime
   `tcp: fail` y sale con 1.

Marcadores contractuales: `tcp: ok` y `tcp: status=0`. El smoke
`../qemu/tcp-smoke.py` los exige junto con el prompt siguiente, levanta el
servidor TCP del host en `0.0.0.0:45679` y comprueba que recibió el `ping`. No
necesita busybox ni `cache/rootfs`: `build.sh` empaqueta siempre `bin/tcp`.
Limitaciones: el smoke cubre un intercambio cliente simple; el kernel implementa
TCP fiable con retransmisión SYN/datos/FIN, backoff RTO, timers en `poll`,
reensamblado OOO, ventana del peer con scaling, congestión mínima, keepalive y
TIME_WAIT 60 s (sin SACK, SYN cookies ni PMTU), además de
`O_NONBLOCK`/`SOCK_NONBLOCK`/`MSG_DONTWAIT`, `sendmsg`/`sendmmsg`/`recvmsg` y
`listen`/`accept`/`accept4` con `Pending::NetAccept`; los smokes son herméticos
sin Internet ni DNS externo.

### `tcp-server`: TCP servidor pasivo en QEMU user-mode

`tcp-server` es el fixture del servidor TCP pasivo. La shell hace `fork` +
`execve(59, "/bin/tcp-server", ["tcp-server", NULL])` mediante el builtin
`tcp-server` y `run_fixture_builtin`; el programa:

1. Crea un socket `socket(41, AF_INET, SOCK_STREAM, 0)`.
2. Hace `bind(49, fd, 0.0.0.0:45679, 16)` y `listen(50, fd, 8, 0)`.
3. Bloquea en `accept(43, fd, NULL, NULL)`; el kernel registra
   `Pending::NetAccept` hasta que el host completa el handshake.
4. Lee la petición con `read(0, client, ...)` hasta encontrar `\n` y exige que
   empiece por `hello`.
5. Responde `tcp-server: hello\n` con `write(1, client, ...)` (un `EAGAIN`
   cede la CPU y reintenta) y cierra ambos sockets.
6. Imprime `tcp-server: ok` y sale con 0; cualquier fallo imprime
   `tcp-server: fail` y sale con 1.

Marcadores contractuales: `tcp-server: ok` y `tcp-server: status=0`. El smoke
`../qemu/tcp-server-smoke.py` los exige junto con el prompt siguiente y arranca
QEMU con `-netdev user,id=net0,hostfwd=tcp::45679-:45679`; el cliente del host
conecta a `127.0.0.1:45679`, envía `hello\n` y exige la respuesta
`tcp-server: hello\n`. No necesita busybox ni `cache/rootfs`: `build.sh`
empaqueta siempre `bin/tcp-server`. Limitaciones: el smoke ejercita un único
cliente y handshake/echo simple; el kernel implementa retransmisión/RTO,
temporizadores, ventana con scaling, keepalive, TIME_WAIT, `O_NONBLOCK`/
`SOCK_NONBLOCK`/`MSG_DONTWAIT`, `sendmsg`/`sendmmsg`/`recvmsg` y
`listen`/`accept`/`accept4` con `Pending::NetAccept` (sin SACK/SYN cookies/
PMTU); el backlog lo recorta `TCP_MAX_BACKLOG`.

### `job`: stop/continue y estados de `wait4`

`job` es el fixture de F2.1 para la semántica de parada y reanudación. La shell
hace `fork` + `execve(59, "/bin/job", ["job", NULL])`; el programa:

1. Crea un hijo que gira en ring 3 con `sched_yield` y lo pone en su propio
   grupo con `setpgid(109, pid, pid)`.
2. Envía `SIGSTOP` (19) al grupo con `kill(62, -pid, SIGSTOP)` y espera con
   `wait4(61, pid, &status, WNOHANG|WUNTRACED)`: el estado debe ser `0x7f` y la
   señal detenida 19.
3. Envía `SIGCONT` (18) al grupo y espera con
   `wait4(..., WNOHANG|WCONTINUED)` el estado `0xffff`.
4. Lo vuelve a parar igual que en el paso 2 y lo mata con `SIGKILL` (9) al
   grupo; el estado final debe tener señal 9.

Marcadores contractuales: `job: ok` y `job: status=0` (este último lo imprime
el builtin de la shell). El smoke `../qemu/job-smoke.py` los exige junto con el
prompt `kernel> ` siguiente y no necesita busybox. No usa PTY.

### `ptyjob`: job control de `bash -i`

`ptyjob` es el fixture de F2.1 para el job control real sobre un PTY. Repite la
apertura de `/dev/ptmx`, `TIOCSPTLCK`, `TIOCGPTN`, `/dev/pts/<N>`,
`setsid`/`TIOCSCTTY`/`dup2` de `pty`, pero lanza `bash -i` con
`PS1=job$ ` y desde el maestro valida:

1. Prompt `job$ ` y eco de un `echo` con comillas simples para no confundir el
   comando con su salida.
2. `trap 'echo ...' WINCH` y `TIOCSWINSZ` (40x120): debe aparecer la salida del
   trap.
3. `bash -c 'while :; do :; done'` en primer plano, byte `0x1a` (Ctrl-Z),
   `Stopped`; `jobs | grep Stopped`, `bg`, `jobs | grep Running`, `fg` y un
   segundo Ctrl-Z.
4. `bg`, `kill -9 %1; wait %1` y `exit`.

Marcadores contractuales: `ptyjob: ok` y `ptyjob: status=0`. El smoke
`../qemu/ptyjob-smoke.py` los exige y hace preflight de `bin/ptyjob` y la
closure de bash. No envía Ctrl-C: ese camino lo cubre `signal-smoke.py`.
Limitación: el fixture vive en el mismo `PTY` y usa `TERM=dumb`, así que no
prueba colores ni readline completo.

### `pthread`: hilos glibc del Bloque 7

`pthread` es el fixture del Bloque 7 (hilos reales y futex compartido). Es el
único fixture en C: `pthread.c` se compila con `gcc`/`cc -O2 -pthread` contra la
glibc del host (2.44, la misma que `cache/rootfs`) y queda enlazado
dinámicamente, con interpreter `/lib64/ld-linux-x86-64.so.2` y
`NEEDED libc.so.6` (glibc 2.34+ ya incluye pthread en libc; no se necesita
`libpthread.so.0`). `build.sh` lo empaqueta como `usr/bin/pthread` solo cuando
existen compilador y `cache/rootfs`; la shell lo lanza con `fork` +
`execve(59, "/usr/bin/pthread", ["pthread", NULL])`. Secuencia del fixture:

1. Crea dos hilos con `pthread_create`; cada uno ejecuta 10000 veces
   `pthread_mutex_lock`, incremento del contador y `pthread_mutex_unlock`.
2. Hace `pthread_join` de ambos y comprueba que el contador vale 20000; si no,
   imprime `pthread: fail counter` y sale con 1. En éxito imprime
   `pthread: join ok`.
3. Crea un tercer hilo que toma `cond_mutex` y espera con `pthread_cond_wait`
   mientras `cond_ready` sea 0. El principal toma el mismo mutex, pone
   `cond_ready = 1`, hace `pthread_cond_signal`, suelta el mutex y hace
   `pthread_join`; el hilo comprueba el predicado, marca `cond_done` y termina.
   Si el join o el predicado fallan, imprime `pthread: fail cond`; en éxito
   imprime `pthread: cond ok`.
4. Imprime `pthread: ok` y sale con 0. Cualquier fallo de creación, lock,
   unlock, signal o join imprime `pthread: fail <step>` y sale con 1.

Marcadores contractuales: `pthread: join ok`, `pthread: cond ok`,
`pthread: ok` y `pthread: status=0` (este último lo imprime el builtin de la
shell). El smoke `../qemu/pthread-smoke.py` los exige junto con el prompt
`kernel> ` siguiente; además inspecciona el cpio y falla claro si faltan
`usr/bin/pthread`, `lib64/ld-linux-x86-64.so.2` o `usr/lib/libc.so.6`, o si el
guest reporta `pthread: fail <step>`. Para pasar, el kernel necesita
`CLONE_THREAD`/`CLONE_VM`, un futex compartido por address space,
`exit_group`, `set_tid_address`/`CLONE_CHILD_CLEARTID` y stacks de hilo en la
región alta. Si `build.sh` no encontró `gcc`/`cc` o
`cache/rootfs`, imprime `pthread: fixture omitido (sin gcc)` (o
`sin cache/rootfs`), no hay `usr/bin/pthread` en el cpio y la matriz omite el
paso con un aviso.

### `bb`: fixture busybox opcional

`build.sh` no descarga nada: si el usuario deja un busybox estático oficial en
`build/busybox` (ELF64 `ET_EXEC`, *statically linked*; por ejemplo
busybox 1.35.0, ~1.13 MB), lo copia a `build/initramfs-root/bin/busybox` con
modo 0755, crea los symlinks relativos de applets (`bin/ls -> busybox`,
`bin/cat -> busybox`, ..., `ln -sfn busybox bin/<applet>`) y verifica que el
cpio contiene `bin/busybox` y que `bsdcpio -itv` muestra cada applet como
`bin/<applet> -> busybox`. La lista `APPLETS` tiene 36 applets, incluidos los
de metadatos `chmod`, `chown`, `readlink`, `stat` y `touch`. Si el fichero no
existe, avisa y genera el initramfs sin busybox ni symlinks; no es un error.
El binario **no entra en git**: `build/` está ignorado.

El builtin `bb [args]` reutiliza el ciclo de `run`:

1. Toma el resto de la línea (lo que sigue a `bb`) y lo parte por espacios o
   tabs; no hay comillas. Acepta como máximo **8 argumentos**. Cada argumento
   se copia a un buffer local NUL-terminado de **64 bytes**; si ocupa 64 bytes
   o más, imprime `bb: argument too long\n` y no ejecuta nada. Un noveno
   argumento imprime `bb: too many arguments\n` y tampoco ejecuta. Sin
   argumentos, `argv` queda como `["busybox", NULL]`.
2. Construye `argv` en un array local `[u64; 10]`: `"busybox"`, los argumentos
   copiados y el NULL final. Después hace `fork` (57) y, en el hijo, `execve`
   (59) con la ruta `/bin/busybox` y `envp = NULL`.
3. El padre consulta `wait4(pid, &status, WNOHANG, 0)` y cede la CPU con
   `sched_yield` (24) mientras el hijo siga vivo; al cosecharlo imprime
   `bb: status=<code>\n` con `code = (status >> 8) & 0xff`.
4. Si `execve` falla (por ejemplo, el initramfs no incluye busybox), el hijo
   sigue ejecutando la shell e imprime `bb: exec error <errno>\n` antes de
   salir con 1.

Ejemplos con el fixture presente (la versión y la salida exactas dependen del
binario; el orden de `ls` puede variar):

```text
kernel> bb
BusyBox v1.35.0 (2022-01-17 19:57:02 CET) multi-call binary.
...
bb: status=0
kernel> bb echo hello
hello
bb: status=0
kernel> bb cat /hello.txt
hello from tmpfs
bb: status=0
kernel> bb ls /
hello.txt  motd  dev  etc  tmp
bb: status=0
```

Con el kernel actual `bb` sin argumentos imprime el banner `BusyBox v1.35.0` y
sale con estado 0; `bb echo hello`, `bb cat /hello.txt`, `bb ls /` y `bsh`
también salen con 0. Los applets y ash dependen de más syscalls: si alguna no
está implementada, el kernel escribe `kernel: enosys <nr>\n` una vez por número
en la consola serie y el programa puede fallar o no progresar. La secuencia
exacta de ENOSYS se lee del log de cada ejecución y no es contractual; el smoke
ash interactivo puede provocar `readlink` (89) al resolver el `PATH`, que ash
tolera. El stub UEFI lee el initramfs completo en un heap bump estático de
**16 MiB**, suficiente para el cpio con busybox (~1.2 MB) frente a los ~47 KB
del fixture base; el log ENOSYS es permanente y no altera el retorno `-ENOSYS`.

Los symlinks `bin/<applet> -> busybox` se resuelven en `execve`: una ruta
absoluta como `/bin/ls /` ejecuta el applet y busybox imprime
`dev etc hello.txt motd tmp`. El smoke ash interactivo comprueba además el
camino corto `ls /` dentro de `bb sh`, los pipes y las redirecciones; si una
ruta o syscall falta, el fallo se ve en el log serie y en el smoke, no se
oculta.

Los applets de metadatos `chmod`, `chown`, `readlink`, `stat` y `touch` son
los que usa `../qemu/fsmeta-smoke.py` para F3.1-a; el smoke también ejecuta
`rm`, `mkdir`, `dd`, `ln` y `mv` con `bb <applet>` (no necesita `bb sh`).
`../qemu/9p-smoke.py` usa `bb` (banner) y `bb stat -c %F` en la fase de lectura
y `bb sh` con los applets `echo`, `mkdir`, `ln`, `mv`, `chmod`, `touch`, `rm`,
`cat`, `ls`, `readlink` y `mknod` en la fase RW; el share se inspecciona en el
host al cerrar QEMU. `../qemu/partition-smoke.py` usa `bb stat`, `mkdir`,
`mount`, `cat` y `umount` para los checks de `/dev/vda1` cuando busybox está en
el initramfs.
El kernel mantiene su propia lista de entradas ejecutables en `/bin` (fuera de
este repo), que incluye estos applets, para que `ash` las vea con `stat`; al
añadir un applet hay que sincronizar `APPLETS` en `build.sh` y esa lista del
kernel. F3.1-a cubre symlink, hard link, rename, chmod, chown, utimensat y
mkdir/rmdir sobre tmpfs;
F3.1-b añade `*at` con `dirfd` real (`fsat`), xattrs y `flock`
(`xattrflock`) y el copy-up de metadatos sobre overlay (`overlay`); F3.1-c
añade `mknod`/`mknodat` y FIFOs (`mknod`) y amplía el overlay con hard link,
rename de ficheros y xattrs. Todos ellos usan fixtures propios y no pasan por
busybox. Siguen fuera `O_RDWR` sobre FIFO, nodos de carácter/bloque/socket,
rename de directorios sobre overlay, un `dirfd` con la ruta ya borrada o
renombrada y `fcntl` locks.

`interactive-smoke.py` de `../qemu/` ejecuta con `BUSYBOX=1`, después de `run`
y antes de `exit`, la secuencia `bb`, `bb echo hello`, `bb cat /hello.txt`,
`bb ls /` y `bsh`. Exige el banner `BusyBox v1.35.0`, `hello` y `bb: status=0`
para `echo`, y `hello from tmpfs` y `bb: status=0` para `cat`. Los marcadores de
`bb ls /` (`hello.txt` y `bb: status=0`) son diagnósticos: si faltan se reporta
el log serie pero no se aborta por ese motivo. Para `bsh` exige `hi` y
`bsh: status=0`; si ash necesita syscalls ausentes el fallo no se oculta, se
acumula y se reporta con el final del log serie. El smoke espera el prompt tras
cada comando, así que ejecuta todos los applets aunque uno anterior falle y
acumula los marcadores obligatorios para fallar al final. Si un applet cuelga y
no aparece `bb: status`/`bsh: status`, el test lo reporta al no llegar el
prompt. Por defecto la secuencia está desactivada.

### `bsh`: ash no interactiva

El parser de la shell no soporta comillas, así que `bsh` no acepta argumentos:
la línea de comandos de ash es fija. Repite el ciclo de `run`:

1. En el frame de `bsh` viven las cadenas estáticas NUL-terminadas
   `/bin/busybox\0`, `busybox\0`, `sh\0`, `-c\0` y `echo hi\0`, y un array
   local `[u64; 5]` con sus punteros y el NULL final. No hay allocador ni
   buffers temporales.
2. `fork` (57). En el hijo, `execve(59, "/bin/busybox", argv, NULL)` con
   `argv = ["busybox", "sh", "-c", "echo hi", NULL]`.
3. El padre consulta `wait4(pid, &status, WNOHANG, 0)` y cede la CPU con
   `sched_yield` (24) mientras el hijo siga vivo; al cosecharlo imprime
   `bsh: status=<code>\n` con `code = (status >> 8) & 0xff`.
4. Si `execve` falla, el hijo sigue ejecutando la shell e imprime
   `bsh: exec error <errno>\n` antes de salir con 1. Los fallos de `fork` o
   `wait4` se reportan como `bsh: fork error <errno>` y
   `bsh: wait error <errno>`.

Salida esperada con busybox presente y ash funcional (el orden de las líneas
del hijo y del padre puede variar):

```text
kernel> bsh
hi
bsh: status=0
kernel>
```

Los marcadores contractuales son `hi` (lo escribe ash al ejecutar `echo hi`) y
`bsh: status=0`. Ash es más exigente que los applets sueltos: si necesita
syscalls que el kernel todavía no implementa, el kernel escribe
`kernel: enosys <nr>\n` una vez por número en la consola serie y ash puede
imprimir un error y salir con un código distinto de 0, en cuyo caso sigue
apareciendo `bsh: status=<code>`; si se cuelga, no aparece ni el status ni el
prompt. En ambos casos el smoke lo reporta y conserva el log serie
(`SERIAL_LOG=<ruta>`) en lugar de ocultarlo.

### `bb sh`: ash interactivo

`bb sh` arranca la ash de busybox sobre la consola serie. El test de aceptación
es `../qemu/ash-smoke.py`; con el kernel actual:

- El prompt `# ` aparece y los builtins funcionan (`echo hi`).
- `pwd` imprime `/`; `cd` y los builtins de ash no necesitan `execve`.
- `ls /`, `cat /hello.txt` y `ls -l /hello.txt` funcionan a través de los
  symlinks del initramfs; `ls -l` exige modo `-rw-r--r--` y tamaño 17.
- Los pipes (`echo pipe | cat`, `dd | cat`, `ls | head`) y las redirecciones
  (`> /tmp/redir`, `> /dev/null`) usan `pipe`/`pipe2`, `fork` y `dup2`.
- `mount -t proc proc /proc`, `ls /proc`, `cat /proc/version` (marcador
  `Kavrion version 0.1.0-kavrion (Kavrion) #1 Kavrion 0.1.0`) y `umount /proc`
  ejercitan el procfs estático.
- `exit` cierra ash y vuelve a `kernel> `, donde el padre imprime
  `bb: status=0`.

El smoke falla si ash imprime `can't access tty; job control turned off`: con
termios reales, `TIOCGPGRP`/`TIOCSPGRP` y grupos de proceso, ash pasa a ser el
grupo de primer plano y activa job control. Limitaciones: la entrega de
`SIGCHLD` es mínima y este smoke no ejerce `SIGTSTP`/`SIGCONT`; `job-smoke.py`
y `ptyjob-smoke.py` cubren la suspensión. procfs usa el backend del kernel y,
sin él, el fallback estático. El smoke `signal-smoke.py` amplía la cobertura
con `Ctrl-C` (byte 0x03) sobre ash.

### Sistema de archivos de prueba

El kernel monta un `tmpfs` en `/` con:

- `/hello.txt`, cuyo contenido es `hello from tmpfs\n`.
- `/motd`.
- Los directorios `/dev`, `/etc` y `/tmp`.

Ejemplo:

```text
kernel> ls /
hello.txt
motd
dev
etc
tmp
kernel> cat /hello.txt
hello from tmpfs
```

## Stack inicial y `echo.rs`

Cuando el kernel arranca un ELF (el `init` del initramfs o un `execve`), la
pila de usuario sigue el contrato SysV x86_64 que consume `echo.rs`:

```text
rsp + 0        argc (u64)
rsp + 8        argv[0] ... argv[argc-1] (punteros u64)
...            NULL
...            envp[0] ... envp[n-1] (punteros u64)
...            NULL
...            pares auxv (u64, u64), al menos AT_NULL (0), 0
```

- `rsp` apunta a `argc`; el resto de campos son contiguos y alineados a 8.
- `argv[i]` apunta a una cadena NUL terminada dentro de la misma pila.
- `rsp` está alineado a 16 bytes al entrar en `_start`.
- `echo.rs` no usa `envp` ni `auxv`, pero el kernel debe reservar espacio para
  ambos (aunque solo sea el par `AT_NULL, 0`) porque forman parte del formato.

`echo.rs`:

- `_start` es naked (`#[unsafe(naked)]` + `naked_asm!`): cero en `rbp`,
  `argc` desde `[rsp]` a `rdi`, `argv = rsp + 8` a `rsi`, `and rsp, -16` y
  `call echo_main`; tras la llamada, `ud2`.
- `echo_main` imprime `argv[1..]` separados por un espacio y termina con
  `\n`; con `argc <= 1` imprime solo `\n`. Cada argumento se mide con un
  `strlen` acotado a 4096 bytes y se escribe con `write(1, buf, len)`
  (`rax = 1`). Si `write` falla (valor negativo o escritura corta), sale con
  `exit(1)`; si todo va bien, `exit(0)` (`rax = 60`).
- No usa allocador, `std` ni crates externos. El panic handler sale con 1.

Ejemplo de ejecución directa:

```text
/bin/echo hello from exec
hello from exec
```

## Qué ejecuta `hello.rs`

1. `write(1, "hello from userland\n", 20)`.
2. Lee los primeros 4 bytes de `.bss`; si no son cero, escribe
   `userland: .bss not zero\n` por stderr (fd 2) y sale con 1.
3. Lee `.data` y comprueba que vale `0xC001D00D`; lo invierte, lo vuelve a
   escribir y lo relee; si algo falla, stderr + salida 1.
4. `exit(0)`.

El panic handler escribe `userland panic\n` por stderr y sale con 1 (nunca
debería alcanzarse en el camino feliz).

Salida esperada en el caso correcto:

```text
hello from userland
```

y código de salida `0`.

## Cómo lo consume el kernel

1. Localizar el initramfs `build/initramfs.cpio` (formato `newc`) y parsearlo.
   Contiene `init` (copia de `shell.elf`), el directorio `bin`, `bin/echo`
   (copia de `echo.elf`), `bin/spin` (copia de `spin.elf`), `bin/fpu` (copia
   de `fpu.elf`), `bin/sig` (copia de `sig.elf`), `bin/polltest` (copia de
   `polltest.elf`), `bin/highmem` (copia de `highmem.elf`), `bin/filemap`
   (copia de `filemap.elf`), `bin/fsat` (copia de `fsat.elf`),
   `bin/xattrflock` (copia de `xattrflock.elf`), `bin/job` (copia de
   `job.elf`), `bin/pty` (copia de `pty.elf`) y `bin/ptyjob` (copia de
   `ptyjob.elf`), más `bin/busybox`
   y los symlinks
   `bin/<applet> -> busybox` cuando el fixture opcional está presente; cuando
   existe `cache/rootfs`, añade `usr/bin/hello-dyn`, los `ld-linux` de `lib64/`
   y `lib/`, `usr/lib/libc.so.6`, la closure de bash/coreutils (`usr/bin/bash`,
   `ls`, `cat`, `grep`, `sort`, `wc`, `head`, `env`, `id`, `uname`, `echo`,
   `true`, `false`, `sleep`) y las bibliotecas `libreadline.so.8`,
   `libncursesw.so.6`, `libcap.so.2` y `libpcre2-8.so.0`, y, si están,
   `usr/lib/ld-linux-x86-64.so.2` y `usr/lib/libm.so.6` para el `CpioFs` de
   `/usr`, `/lib` y `/lib64`. Hay que respetar los subdirectorios y los
   `S_IFLNK` al extraer.
   El stub UEFI lee el archivo completo en un heap bump estático de 16 MiB
   antes de transferir el control al kernel.
2. Leer el ELF de `init` y validar `e_ident`, `ET_EXEC` y `EM_X86_64`.
3. Para cada `PT_LOAD`: mapear en `p_vaddr` con los permisos de `p_flags`,
   copiar `p_filesz` bytes desde `p_offset`, y zerar
   `p_memsz - p_filesz` (la cola `.bss`). En `hello.elf` el segmento RW está en
   `0x402000` con `p_filesz = 8` y `p_memsz = 0x1040`; `.bss` empieza en
   `0x403000`. En `fpu.elf` el segmento RW está en `0x402000` con
   `p_filesz = 0x20` y `p_memsz = 0x1080`; el buffer `OUT` ocupa 128 bytes en
   `.bss`, que empieza en `0x403000`. En `sig.elf` el segmento RW está en
   `0x402000` con `p_filesz = 8` y `p_memsz = 0x1008`; `HANDLED` ocupa 8 bytes
   en `.bss` en `0x403000`.
4. Preparar una pila de usuario escribible y alineada a 16 bytes con el stack
   inicial SysV (ver arriba): `argc`, `argv[]`, NULL, `envp[]`, NULL y `auxv`
   con al menos `AT_NULL, 0`. Es obligatoria para `shell.rs` (`call`/`ret` y
   variables locales), para que `echo.rs` lea sus argumentos y para que
   `spin.rs`, `fpu.rs`, `sig.rs`, `polltest.rs`, `highmem.rs`, `filemap.rs`,
   `fsat.rs`, `xattrflock.rs`, `mknod.rs`, `sandbox.rs`, `job.rs` y `ptyjob.rs` alineen y
   usen su propia
   pila.
5. Entrar en ring 3 en `e_entry` (`0x400000`).
6. Para `shell.elf` (init), habilitar la entrada `syscall`/`iretq` con ABI
   Linux x86_64 y despachar por `rax`: `0` read, `1` write, `3` close,
   `9` mmap, `10` mprotect, `11` munmap, `24` sched_yield, `39` getpid,
   `57` fork, `59` execve, `60` exit, `61` wait4, `217` getdents64 y
   `257` openat, con retorno en `rax` (`-errno` si falla). `fork` debe copiar el espacio de direcciones (o usar COW) y hacer
   que el hijo retorne al mismo RIP con `rax = 0`; `wait4` debe aceptar el
   puntero de status y devolver `0` con `WNOHANG` mientras el hijo siga vivo.
   Para job control, `wait4` debe reportar `WUNTRACED`/`WCONTINUED`,
   `kill` debe aceptar pid negativo (grupo) y `setpgid` (109) debe crear el
   grupo.
   Montar además un `tmpfs` en `/` con `/hello.txt` (contenido
   `hello from tmpfs\n`), `/motd` y los directorios `/dev`, `/etc` y `/tmp`.
   `/bin/polltest` usa `7` poll, `232` epoll_wait, `233` epoll_ctl, `291`
   epoll_create1 y `293` pipe2; el kernel debe bloquearlo en `Pending::Poll` y
   `Pending::Epoll` hasta que el hijo escriba en el pipe.
   `/bin/sig` usa además `13` rt_sigaction, `15` rt_sigreturn y `62` kill: el
   kernel debe entregar `SIGUSR1` al volver de `kill` ejecutando el handler y
   reanudar por el restorer (`rt_sigreturn`), y debe respetar `SIG_IGN` para
   `SIGTERM` sin terminar el proceso.
   `/bin/highmem` usa además `9` mmap, `10` mprotect y `11` munmap sobre la
   región alta `[0x0000_0010_0000_0000, +4 GiB)`: `mmap` anónimo debe
   colocar la reserva en esa ventana, `PROT_READ|PROT_WRITE|PROT_EXEC` sobre
   anónimo privado debe funcionar y `mprotect` RW->RWX->RX->RW debe cambiar
   permisos y PTEs de verdad, un page
   fault de ring 3 en una página no accesible debe terminar el proceso con
   `SIGSEGV` (no colgar el kernel) y `write` sobre una dirección alta sin
   mapear debe devolver `EFAULT` sin tocar memoria del kernel.
   `/bin/filemap` usa `257` openat, `3` close, `9` mmap con `fd`/`offset`,
   `10` mprotect, `11` munmap, `17` pread64, `26` msync y `1` write: el `mmap`
   file-backed de `/hello.txt` (tmpfs) debe exponer el page cache y `offset`
   no alineado debe devolver `EINVAL`; sobre tmpfs `MAP_SHARED|PROT_WRITE`
   debe devolver una dirección válida, compartir la página con un segundo
   mapping, escribir de vuelta con `msync` (flags válidos) y permitir
   `mprotect` RO->RW conservando la compartición; sobre el `CpioFs`
   `MAP_SHARED|PROT_WRITE` y `mprotect` a RW siguen devolviendo `EINVAL`, y
   `/usr/bin/hello-dyn` debe resolverse en el `CpioFs` montado en `/usr` con
   `PROT_READ|PROT_EXEC` (si aún no está montado, `openat` devuelve `ENOENT`
   y el fixture imprime `filemap: cpio skip`). Con `CpioFs`,
   `PageCacheRefs:` de `/proc/meminfo` debe subir con el pin, compartirse en
   `fork` y bajar con `munmap`.
   `/bin/job` usa `setpgid` (109), `kill` (62) con
   `SIGSTOP`/`SIGCONT`/`SIGKILL` y `wait4` con `WUNTRACED`/`WCONTINUED`;
   `/bin/ptyjob` añade `TIOCSWINSZ` y el job control de `bash -i` sobre el PTY.
   `/bin/pty` usa además `16` ioctl, `112` setsid, `33` dup2, `7` poll y `62`
   kill: `/dev/ptmx` debe devolver un maestro, `TIOCSPTLCK`/`TIOCGPTN`/
   `TIOCSCTTY` deben funcionar sobre él y el esclavo `/dev/pts/<N>` debe
    abrirse; el eco de línea y la salida de `bash -i` deben llegar al maestro
    para que `poll` despierte.
    `/bin/fsat` usa `257` openat, `258` mkdirat, `260` fchownat, `262`
    newfstatat, `263` unlinkat, `264` renameat, `265` linkat, `266` symlinkat,
    `267` readlinkat, `268` fchmodat y `280` utimensat con un `dirfd` real;
    un fd cerrado debe dar `EBADF`, un archivo como `dirfd` debe dar `ENOTDIR`
    y una ruta absoluta debe ignorar el `dirfd`. `/bin/xattrflock` usa `22`
    pipe, `32` dup, `57` fork, `61` wait4, `73` flock, `188`/`191`/`194`/`197`
    set/get/list/removexattr, sus variantes por fd `190`/`193`/`196`/`199`,
    `257` openat, `258` mkdirat y `263` unlinkat; `flock` debe compartir el
    lock por open-file-description (dup), devolver `EAGAIN` con `LOCK_NB` y
    despertar al hijo bloqueado en `LOCK_EX` cuando el padre libera el suyo.
    `/bin/mknod` usa `133` mknod, `259` mknodat, `257` openat, `258` mkdirat,
    `262` newfstatat y `263` unlinkat; debe crear FIFO y regulares, exponer los
    bits `S_IFIFO`/`S_IFREG` en `st_mode`, aceptar `O_NONBLOCK` en la FIFO y
    devolver EOF (0) al leer tras cerrar el último escritor.
    `/bin/net` usa `41` socket (`AF_INET`/`SOCK_DGRAM`), `49` bind, `51`
    getsockname, `44` sendto y `45` recvfrom; `recvfrom` duerme hasta que llega
    el datagrama y devuelve el origen. `/bin/tcp` usa `41` socket
    (`AF_INET`/`SOCK_STREAM`), `42` connect, `1` write, `0` read y `3` close;
    `connect` puede devolver `EAGAIN` y el fixture reintenta con `24`
    sched_yield; `read` bloquea y `write` envía como mucho un MSS. La pila debe
    estar publicada sobre virtio-net legacy con la configuración estática de
    QEMU user-mode (`10.0.2.15/24`, puerta de enlace `10.0.2.2`).
7. Implementar `execve` (`59`): leer la ruta NUL de `rdi` y el argv de `rsi`
   (envp en `rdx`, puede ser NULL), resolver los symlinks del initramfs
   (máximo 8 saltos, targets absolutos o relativos al directorio del link, con
   `..` acotado en `/`), cargar el ELF indicado (aquí `/bin/echo`,
   `/bin/spin`, `/bin/fpu`, `/bin/sig`, `/bin/polltest`, `/bin/highmem`,
    `/bin/filemap`, `/bin/fsat`, `/bin/xattrflock`, `/bin/mknod`, `/bin/net`,
    `/bin/tcp`, `/bin/job`, `/bin/pty`, `/bin/ptyjob` o `/bin/busybox`),
   construir
   un stack inicial nuevo con `argc`/`argv`/`envp` y `auxv`, y saltar a su
   `e_entry` (`0x400000`). Si la carga falla, devolver `-errno` sin modificar
   el proceso actual; si tiene éxito, no retorna. Para `envp = NULL`, el stack
   nuevo puede llevar solo el NULL de `envp` y `AT_NULL, 0`.
8. Para `hello.elf`, instalar una gate para el vector `0x80` y despachar
   `eax`:
   - `1`: copiar `edx` bytes desde `ecx` (memoria de usuario) al destino
     (consola o fd 1), devolver el número de bytes en `eax`.
   - `60`: terminar el proceso con estado `ebx`.
9. Resultado: `hello from userland` en stdout y salida 0 con `hello.elf`; la
   shell queda interactiva como `init`; `run` reemplaza al hijo por
   `/bin/echo`, que imprime `hello from exec`, y el padre reporta
   `run: status=0`. `spin` hace `fork` + `execve` de `/bin/spin`, cuyo bucle
   sin syscalls imprime `spin done` y sale con 0; el padre reporta
   `spin: parent alive` y `spin: status=0`. `fpu` hace `fork` + `execve` de
   `/bin/fpu`, que conserva XMM0..XMM7 a través de 1000 `sched_yield` y del
   spin preemptable, imprime `fpu ok` y sale con 0; el padre reporta
   `fpu: status=0`. Si el kernel no guarda el estado SSE por tarea, el hijo
   imprime `fpu mismatch` y sale con 1. `sig` hace `fork` + `execve` de
   `/bin/sig`, que instala el handler de `SIGUSR1`, valida la entrega y el
   `rt_sigreturn`, comprueba que `SIGTERM` con `SIG_IGN` no lo mata, imprime
   `sig handler ok` y `sig ignore ok`, y sale con 0; el padre reporta
   `sig: status=0`. Si la acción, la entrega o el retorno fallan, el hijo
   imprime `sig: fail` y sale con 1. `poll` y `highmem` hacen lo mismo con
   `/bin/polltest` y `/bin/highmem`: el primero se bloquea en `poll`/`epoll`
   hasta que un hijo escribe en el pipe; el segundo valida la región alta,
   imprime `highmem: ok` y sale con 0 (sus hijos internos que tocan páginas
   read-only o desmunmapadas mueren con `SIGSEGV` dentro del propio fixture,
   no en la shell). `filemap` hace lo mismo con `/bin/filemap`: valida el
   `mmap` file-backed de tmpfs (incluidos `MAP_SHARED|PROT_WRITE`, `msync` y
   `mprotect` RO->RW) y del `CpioFs`, imprime `filemap: shared rw ok`,
   `filemap: cpio ok` (o `filemap: cpio skip` si `/usr/bin/hello-dyn` aún no
   existe) y `filemap: ok`, y sale con 0; el padre reporta
   `filemap: status=0`. `pty` hace lo mismo con
   `/bin/pty`: abre el PTY, ejecuta `bash -i` sobre el esclavo, valida el eco y
   la salida `pty-ok`, imprime `pty: ok` y sale con 0; el padre reporta
   `pty: status=0`. Si falta `/dev/ptmx`, `/dev/pts/<N>` o un ioctl, el fixture
   imprime `pty: fail <step> <errno>`. `fsat` hace lo mismo con `/bin/fsat`:
   valida las syscalls `*at` con un `dirfd` real y las salidas `EBADF`/
   `ENOTDIR`, e imprime `fsat: ok`; el padre reporta `fsat: status=0`.
   `xattrflock` hace lo mismo con `/bin/xattrflock`: valida xattrs y `flock`,
   incluido el bloqueo real con `fork`+`pipe`, e imprime `xattrflock: ok`; el
   padre reporta `xattrflock: status=0`. `mknod` hace lo mismo con `/bin/mknod`:
   crea y comprueba FIFO y regulares, hace I/O no bloqueante, verifica el EOF y
   limpia, e imprime `mknod: ok`; el padre reporta `mknod: status=0`. `net` y
   `tcp` hacen lo mismo con `/bin/net` y `/bin/tcp`: UDP y TCP cliente contra
   `10.0.2.2` sobre virtio-net legacy, con `net: status=0` y `tcp: status=0` en
   el padre.
   `bb [args]` hace lo mismo con
   `/bin/busybox` y propaga los
   argumentos; con el fixture presente, `bb` sin argumentos imprime el banner
   `BusyBox v1.35.0` y sale con 0. `bsh` ejecuta la misma ruta con el argv fijo
   `["busybox", "sh", "-c", "echo hi", NULL]`, que imprime `hi` y sale con 0 si
   ash dispone de las syscalls que necesita. Los applets y ash pueden necesitar
   syscalls todavía no implementadas: el log `kernel: enosys <nr>` (una vez por
   número) indica cuáles faltan y el applet puede fallar o no progresar.

El shell no consume `argc`/`argv`, pero el kernel debe construir el mismo stack
inicial estándar para `init` y para `execve`; `echo.rs` sí lee `argc`/`argv`.
Los fixtures Rust no usan TLS, constructores ni enlazador dinámico; `pthread.c`
sí usa la glibc dinámica, TLS y el arranque de pthread del Bloque 7.
`hello.rs`
solo necesita un cargador ELF que respete los flags de los segmentos, una pila
válida y la gate de `int 0x80`; `shell.rs` necesita además la entrada `syscall`,
stdin (fd 0) para leer líneas y `execve`; `echo.rs` necesita la entrada
`syscall`, el stack inicial y `write`/`exit`; `spin.rs` solo necesita una pila
válida y `write`/`exit`, sin `argc`/`argv`. `fpu.rs` necesita además SSE2
disponible en ring 3 (`CR4.OSFXSR`) y que el kernel guarde/restaure el estado
XMM por tarea. `filemap.rs` necesita `openat`, `close`, `mmap` file-backed con
`fd`/`offset`, `mprotect`, `munmap`, `pread64`, `msync` y `write`, y que el
initramfs se pueda montar como `CpioFs` en `/usr` para el tramo `cpio`. `fsat.rs` necesita las syscalls `*at`
con resolución relativa a un `dirfd` real, incluidos `EBADF` y `ENOTDIR`;
`xattrflock.rs` necesita xattrs (`setxattr`/`getxattr`/`listxattr`/
`removexattr` y variantes por fd), `flock` con propietario por
open-file-description y el despertar de un `LOCK_EX` bloqueante.

## Verificación manual

```bash
file build/hello.elf build/shell.elf build/echo.elf build/spin.elf build/fpu.elf build/sig.elf build/polltest.elf build/highmem.elf build/filemap.elf build/fsat.elf build/xattrflock.elf build/mknod.elf build/net.elf build/tcp.elf build/tcp-server.elf build/pty.elf build/pthread.elf
readelf -h build/hello.elf
readelf -h build/echo.elf
readelf -h build/spin.elf
readelf -h build/fpu.elf
readelf -h build/sig.elf
readelf -h build/polltest.elf
readelf -h build/highmem.elf
readelf -h build/filemap.elf
readelf -h build/fsat.elf
readelf -h build/xattrflock.elf
readelf -h build/mknod.elf
readelf -h build/net.elf
readelf -h build/tcp.elf
readelf -h build/pty.elf
readelf -l build/hello.elf
readelf -l build/echo.elf
readelf -l build/spin.elf
readelf -l build/fpu.elf
readelf -l build/sig.elf
readelf -l build/polltest.elf
readelf -l build/highmem.elf
readelf -l build/filemap.elf
readelf -l build/fsat.elf
readelf -l build/xattrflock.elf
readelf -l build/mknod.elf
readelf -l build/net.elf
readelf -l build/tcp.elf
readelf -l build/pty.elf
readelf -h build/pthread.elf
readelf -l build/pthread.elf     # interpreter /lib64/ld-linux-x86-64.so.2
readelf -d build/pthread.elf     # NEEDED libc.so.6
objdump -d build/spin.elf
objdump -d build/fpu.elf
objdump -d build/sig.elf
objdump -d build/net.elf
objdump -d build/tcp.elf
bsdcpio -it < build/initramfs.cpio     # init, bin, bin/echo, bin/spin, bin/fpu, bin/sig, bin/polltest, bin/highmem, bin/filemap, bin/fsat, bin/xattrflock, bin/mknod, bin/net, bin/tcp, bin/tcp-server, bin/pty, bin/busybox, usr/bin/{pthread,hello-dyn,bash,ls,...} y usr/lib/*.so* de cache/rootfs
bsdcpio -itv < build/initramfs.cpio    # y bin/ls -> busybox, bin/sh -> busybox, ...
```

Comprobaciones útiles:

- `readelf -h` → `Entry point address: 0x400000` en `hello.elf`,
  `shell.elf`, `echo.elf`, `spin.elf`, `fpu.elf`, `sig.elf`,
  `polltest.elf`, `highmem.elf`, `filemap.elf`, `fsat.elf`,
  `xattrflock.elf`, `mknod.elf`, `net.elf`, `tcp.elf`, `tcp-server.elf` y `pty.elf`.
- `readelf -l build/hello.elf` → dos `LOAD`: R E en `0x400000`, RW en
  `0x402000` con `MemSiz > FileSiz`.
- `readelf -SW build/hello.elf` → `.bss` es `NOBITS`.
- `readelf -l build/echo.elf` → `LOAD` R E en `0x400000` y `LOAD` RW
  (solo `.data`; `echo.rs` no tiene `.bss`).
- `readelf -l build/spin.elf` → un único `LOAD` R E en `0x400000`; no hay
  segmento RW.
- `readelf -l build/fpu.elf` → `LOAD` R E en `0x400000` y `LOAD` RW en
  `0x402000` con `MemSiz > FileSiz`; `readelf -SW build/fpu.elf` muestra
  `.bss` `NOBITS` de 128 bytes en `0x403000` (buffer `OUT`).
- `readelf -l build/sig.elf` → `LOAD` R E en `0x400000` y `LOAD` RW en
  `0x402000` con `MemSiz > FileSiz`; `readelf -SW build/sig.elf` muestra
  `.bss` `NOBITS` de 8 bytes en `0x403000` (`HANDLED`).
- `readelf -r` → sin relocations.
- `objdump -d build/spin.elf` → un solo `syscall` en todo el binario, dentro
  del wrapper compartido por `write`/`exit`; el bucle de `spin_main` no
  contiene `syscall` ni llamadas al kernel (solo `black_box`, comparación,
  incremento y salto).
- `objdump -d build/fpu.elf` → ocho `movdqu` de carga desde `.rodata` a
  XMM0..XMM7, el bucle de 1000 `sched_yield` (`mov $0x18,%eax`, `syscall`,
  `dec %r8`, `jne`) y el spin `dec %r9` / `jne` sin ninguna `syscall` dentro,
  ocho `movdqu` de descarga a `OUT` (`0x403000`), `call` a `verify_main` y
  `ud2`. Solo hay dos instrucciones `syscall` en todo el binario: la del bucle
  de yields y la del wrapper compartido por `write`/`exit`. No aparece AVX
  (`vmovdqu`, `ymm`).
- `objdump -d build/echo.elf` → `_start` naked (`xor %ebp,%ebp`,
  `mov (%rsp),%rdi`, `lea 0x8(%rsp),%rsi`, `and $...f0,%rsp`, `call`,
  `ud2`) y la instrucción `syscall` en el wrapper de `write`/`exit`.
- `objdump -d build/hello.elf` → `int $0x80` en los wrappers (`eax = 1` y
  `eax = 0x3c`).
- `objdump -d build/shell.elf` → instrucción `syscall` en el wrapper
  (`rax = 0`, `1`, `3`, `24`, `39`, `57`, `59`, `60`, `61`, `217` y `257` en
  los puntos de llamada). La llamada a `execve` carga `0x3b` (59) en `edi`
  antes de entrar al wrapper. En la llamada a `wait4` se ve el cuarto
  argumento cargado en `r10`.
- `objdump -d build/sig.elf` → `_start` naked en `0x400000` (`xor %ebp,%ebp`,
  `and $...f0,%rsp`, `call`, `ud2`); el stub `restorer` en `0x400010` es
  exactamente `mov $0xf,%eax` (15), `syscall`, `ud2`. Los puntos de llamada
  cargan `0xd`/`0xa` (`rt_sigaction` de `SIGUSR1`), `0x3e`/`0xf` (`kill` de
  `SIGTERM`) y `0x27` (`getpid`) antes de los wrappers; el wrapper de cuatro
  argumentos mueve el cuarto a `r10` (`sigsetsize = 8`). El handler guarda el
  argumento (10) en `HANDLED` (`0x403000`), el cuerpo compara con `0xa` y el
  handler devuelve con `ret`.
- `objdump -d build/filemap.elf` → `_start` naked en `0x400000` y wrappers
  `syscall`; los puntos de llamada cargan `0x9` (mmap), `0xb` (munmap), `0x3`
  (close) y `0x101` (openat) en `eax`/`rax`; el `mmap` de seis argumentos pasa
  `fd` y `offset` en `r8`/`r9`.
- `objdump -d build/pty.elf` → `_start` naked en `0x400000` y wrappers
  `syscall`; los puntos de llamada cargan `0x10` (ioctl), `0x70` (setsid),
  `0x21` (dup2), `0x7` (poll), `0x3e` (kill) y `0x101` (openat).
- `objdump -d build/fsat.elf` → wrappers `syscall`; los puntos de llamada
  cargan `0x101` (openat), `0x102` (mkdirat), `0x104` (fchownat), `0x106`
  (newfstatat), `0x107` (unlinkat), `0x108` (renameat), `0x109` (linkat),
  `0x10a` (symlinkat), `0x10b` (readlinkat), `0x10c` (fchmodat) y `0x118`
  (utimensat). `objdump -d build/xattrflock.elf` muestra `0x49` (flock),
  `0xbc`/`0xbf`/`0xc2`/`0xc5` (set/get/list/removexattr por ruta) y
  `0xbe`/`0xc1`/`0xc4`/`0xc7` (variantes por fd), además de `0x101`.
  `objdump -d build/mknod.elf` muestra `0x85` (mknod), `0x103` (mknodat),
  `0x101` (openat), `0x102` (mkdirat), `0x106` (newfstatat) y `0x107`
  (unlinkat). `objdump -d build/net.elf` muestra `0x29` (socket), `0x31`
  (bind), `0x33` (getsockname), `0x2c` (sendto) y `0x2d` (recvfrom);
  `objdump -d build/tcp.elf` muestra `0x29` (socket), `0x2a` (connect), `0x18`
  (sched_yield), `0x1` (write) y `0x0` (read).
- `readelf -h build/pthread.elf` → `Type: DYN` (PIE) o `EXEC`, x86-64;
  `readelf -l` muestra `Requesting program interpreter:
  /lib64/ld-linux-x86-64.so.2` y `readelf -d` muestra `NEEDED libc.so.6`.
- `bsdcpio -it < build/initramfs.cpio` → además de los fixtures estáticos,
  `bin/filemap`, `bin/fsat`, `bin/xattrflock`, `bin/mknod`, `bin/net`, `bin/tcp`, `bin/tcp-server`
  y `bin/pty`; cuando
  existe
  `cache/rootfs`, `usr/bin/hello-dyn`,
  `usr/lib/libc.so.6`, `lib64/ld-linux-x86-64.so.2` y
  `lib/ld-linux-x86-64.so.2` (más `usr/lib/libm.so.6` y
  `usr/lib/ld-linux-x86-64.so.2` si están), la closure de bash/coreutils
  (`usr/bin/bash`, `ls`, `cat`, `grep`, ...) y sus bibliotecas
  (`libreadline.so.8`, `libncursesw.so.6`, `libcap.so.2`,
  `libpcre2-8.so.0`).

## Limpieza

```bash
rm -rf build
```

## Aviso

Fixture de pruebas L0. No es un producto, no tiene ABI estable, no está
endurecido y no pretende ser una base para aplicaciones. Su único objetivo es
ejercitar carga de ELF, segmentos RW/R-X, `.bss`, pila de usuario, el stack
inicial SysV, `execve`, la conservación del estado SSE por tarea, las señales
POSIX básicas (`rt_sigaction`/`rt_sigreturn`/`kill`, handler y `SIG_IGN`), la
región alta de usuario (`mmap`/`mprotect`/`munmap`, W+X anónimo privado, `EFAULT` y `SIGSEGV`),
el `mmap` file-backed de tmpfs y del `CpioFs` del initramfs, las syscalls `*at`
con `dirfd` real, xattrs y `flock`, `mknod`/`mknodat` con FIFOs y nodos
regulares, UDP y TCP cliente sobre virtio-net, el PTY maestro/esclavo con
`bash -i` (`/dev/ptmx`, `TIOCSPTLCK`/`TIOCGPTN`/`TIOCSCTTY`, `/dev/pts/<N>`),
pthreads glibc (`pthread_create`/`join`, mutex y condición) y las entradas
`syscall`
(init/echo/spin/fpu/sig/polltest/highmem/filemap/fsat/xattrflock/mknod/net/tcp/tcp-server/pty/pthread)
e `int 0x80` (hello) del kernel.
