# CI y matriz de pruebas — F0/L0

Este directorio contiene la matriz ejecutable de F0/L0. Los workflows reales de
GitHub Actions viven en la raíz del repo `kavrion/workspace`
(`.github/workflows/ci.yml` y `.github/workflows/ci-kvm.yml`); el antiguo
`ci/github-actions.yml` queda solo como referencia histórica superada. El
diseño de referencia sigue en la documentación del proyecto; aquí se concreta
en comandos, criterios, artefactos, secretos, etiquetas de runner y
aprovisionamiento de fixtures.

## 1. Matriz F0/L0

F0/L0 valida el arranque verificable: PE UEFI, `ExitBootServices`, `BootInfo`,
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
| `interactive` | `python3 repos/kernel-tests/qemu/interactive-smoke.py [ESP]` | prompt `kernel> ` + `ls`/`cat`/`pid`/`fork`/`run`/`exit` + `child pid 2`/`wait pid=2 status=7` + `hello from exec`/`run: status=0` | consola |
| `ash` | `python3 repos/kernel-tests/qemu/ash-smoke.py [ESP]` | `bb sh` sin aviso de tty + `ls`/`cat`/`ls -l`/`echo` + procfs `mount`/`ls`/`cat`/`umount` + `bb: status=0`; se omite sin fixture busybox | consola |
| `signal` | `python3 repos/kernel-tests/qemu/signal-smoke.py [ESP]` | `sig` + `sig handler ok` + `sig ignore ok` + `sig: status=0` + prompt + `bb sh` + Ctrl-C (0x03) devuelve el prompt + `after` + `bb: status=0` + `kernel: userland exit status=0`; necesita busybox en la imagen | consola |
| `poll` | `python3 repos/kernel-tests/qemu/poll-smoke.py [ESP]` | `poll ok` + `epoll ok` + `poll: status=0` + prompt; no necesita busybox | consola |
| `preempt` | `python3 repos/kernel-tests/qemu/preempt-smoke.py [ESP]` | `spin` + `spin: parent alive` + `spin done` + `spin: status=0` + `kernel: preempt ` + `kernel: userland exit status=0`; no necesita busybox | consola |
| `fpu` | `python3 repos/kernel-tests/qemu/fpu-smoke.py [ESP]` | `fpu` + `fpu ok` + `fpu: status=0` + prompt + `kernel: userland exit status=0`; no necesita busybox | consola |
| `high` | `python3 repos/kernel-tests/qemu/high-smoke.py [ESP]` | `highmem` + `highmem: ok` + `highmem: status=0` + prompt; valida la región alta (base de 64 GiB, 256 MiB), W^X, `EFAULT` y `SIGSEGV`; no necesita busybox y falla sin la región | consola |
| `filemap` | `python3 repos/kernel-tests/qemu/filemap-smoke.py [ESP]` | `filemap` + `filemap: ok` + `filemap: status=0` + prompt; valida `mmap` file-backed de tmpfs y `CpioFs`; acepta `filemap: cpio skip`; no necesita busybox | consola |
| `fsmeta` | `python3 repos/kernel-tests/qemu/fsmeta-smoke.py [ESP]` | `fsmeta-smoke: OK`; valida symlink, hard link, rename, chmod, chown y utimensat con `stat`/`readlink`; necesita busybox con los applets de metadatos y no se omite si faltan | consola |
| `fsat` | `python3 repos/kernel-tests/qemu/fsat-smoke.py [ESP]` | `fsat: ok` + `fsat: status=0` + prompt; valida `*at` con `dirfd` real, `EBADF`, `ENOTDIR` y ruta absoluta con fd inválido; no necesita busybox | consola |
| `xattrflock` | `python3 repos/kernel-tests/qemu/xattrflock-smoke.py [ESP]` | `xattrflock: ok` + `xattrflock: status=0` + prompt; valida xattrs, `XATTR_CREATE`/`REPLACE`, `ENODATA`, `flock` y `dup`/OFD; no necesita busybox | consola |
| `mknod` | `python3 repos/kernel-tests/qemu/mknod-smoke.py [ESP]` | `mknod` + `mknod: ok` + `mknod: status=0` + prompt; valida `mknodat` de FIFO y regular, `mknod` absoluto, tipos con `newfstatat`, I/O no bloqueante sobre FIFO, EOF y limpieza; no necesita busybox | consola |
| `net` | `python3 repos/kernel-tests/qemu/net-smoke.py [ESP]` | `net` + `net: ok` + `net: status=0` + prompt; valida UDP sobre virtio-net legacy: `socket`, `bind` efímero, `getsockname`, `sendto` a `10.0.2.2:45678` y `recvfrom` bloqueante con ping/pong; exige que el servidor reciba el datagrama; no necesita busybox | consola |
| `tcp` | `python3 repos/kernel-tests/qemu/tcp-smoke.py [ESP]` | `tcp` + `tcp: ok` + `tcp: status=0` + prompt; valida TCP cliente sobre virtio-net legacy: `connect` a `10.0.2.2:45679` con reintento `EAGAIN`, `write`/`read` ping/pong y cierre; exige que el servidor reciba el `ping`; no necesita busybox | consola |
| `9p` | `python3 repos/kernel-tests/qemu/9p-smoke.py [ESP]` | `9p-smoke: OK`; valida 9p read-write sobre virtio-9p legacy: fase de lectura (`ls`/`cat`/`bb stat`/`nested`/`9p-ok`) y fase RW (create/mkdir/symlink/hard link/FIFO/rename/chmod/truncate) con verificación del share en el host (contenido, modo `600`, mtime `1234567890`, `nlink = 2`); exige busybox (`bb` y `bb sh`); no necesita `mkfs` | consola |
| `persist` | `python3 repos/kernel-tests/qemu/persist-smoke.py [ESP]` | `persist-smoke: OK`; valida el overlay persistente `/persist` sobre 9p: dos arranques, `kernel: persist overlay ok`, escritura de `/persist/file.txt`, verificación de `root/upper/file.txt` y `root/lower` en el host y lectura tras el reinicio; requiere busybox (`bb sh`) y se omite si falta el fixture | consola |
| `xpm` | `python3 repos/kernel-tests/qemu/xpm-smoke.py [ESP]` | `xpm-smoke: OK`; instala localmente un `.xp` con el binario dinámico de `cache/xpm/xpm-local` en `/usr/opt/xpm`; exige `xpm 0.1.1`, `XPM-VERSION=0`, `XPM-INSTALL=0`, symlink `xaudit-link -> xaudit-hello`, payload y `XPM-SMOKE-DONE`; necesita busybox (`bb sh`); la matriz omite el paso si falta el fixture y el smoke individual falla sin el bundle | consola |
| `xpm-net` | `python3 repos/kernel-tests/qemu/xpm-net-smoke.py [ESP]` | `xpm-net-smoke: OK`; sincroniza y busca la base de datos HTTP de `xpm` (F3.2-a): repositorio `xaudit` servido en `0.0.0.0:45680`, QEMU user-net y virtio-net legacy, `xpm -Sy`/`-Ss xaudit-hello`, `XPM-NET-SYNC=0`, `XPM-NET-SEARCH=0`, `xaudit/xaudit-hello 1.0.0-1` y `XPM-NET-SMOKE-DONE`; inyecta `userland/xpm-net.sh` en una ESP temporal y no toca `esp/`; no descarga ni instala paquetes; requiere `cache/xpm/xpm-local`, busybox (`bb sh`) y el puerto 45680 libre | consola |
| `job` | `python3 repos/kernel-tests/qemu/job-smoke.py [ESP]` | `job: ok` + `job: status=0` + prompt; valida `SIGSTOP`/`SIGCONT`, `WUNTRACED`/`WCONTINUED` y `SIGKILL` por grupo; no necesita busybox | consola |
| `dyn` | `python3 repos/kernel-tests/qemu/dyn-smoke.py [ESP]` | `dyn` + `hello dynamic` + `dyn: status=0` + prompt; valida `/usr/bin/hello-dyn` (`ET_DYN` con `PT_INTERP` a `ld.so`) y falla claro si falta la closure; requiere el loader del Bloque 3 | consola |
| `bash` | `python3 repos/kernel-tests/qemu/bash-smoke.py [ESP]` | `bash` + `bash-ok` + `pipe-ok` + `bash: status=0` + prompt; valida `/usr/bin/bash -c` con pipe, `cat` y `ls`/`head` y falla claro si falta la closure de bash/coreutils; requiere el loader del Bloque 3 y el empaquetado del Bloque 4 | consola |
| `pty` | `python3 repos/kernel-tests/qemu/pty-smoke.py [ESP]` | `pty` + `pty-ok` + `pty: ok` + `pty: status=0` + prompt; valida `/dev/ptmx`, `TIOCSPTLCK`/`TIOCGPTN`/`TIOCSCTTY`, `/dev/pts/<N>`, `setsid`/`dup2` y `bash -i`; falla claro si faltan `bin/pty`, la closure de bash o `/dev/ptmx`; requiere el Bloque 6 | consola |
| `ptyjob` | `python3 repos/kernel-tests/qemu/ptyjob-smoke.py [ESP]` | `ptyjob: ok` + `ptyjob: status=0` + prompt; valida `bash -i` sobre PTY con `SIGWINCH`, Ctrl-Z, `jobs`, `bg`, `fg`, `kill -9 %1` y `exit`; hace preflight de `bin/ptyjob` y la closure de bash | consola |
| `pthread` | `python3 repos/kernel-tests/qemu/pthread-smoke.py [ESP]` | `pthread` + `pthread: join ok` + `pthread: cond ok` + `pthread: ok` + `pthread: status=0` + prompt; valida `usr/bin/pthread` (C, glibc dinámica, create/join, mutex y condición) y falla claro si faltan el fixture, libc o `ld.so`; requiere el Bloque 7 y se omite si el fixture no se compiló | consola |
| `virtio` | `python3 repos/kernel-tests/qemu/virtio-smoke.py [ESP]` | `kernel: virtio-blk capacity=2048` + `kernel: virtio-blk sector0=0x000000004e52454b` + `kernel: virtio-rng ok`; disco temporal intacto | consola |
| `ext4` | `python3 repos/kernel-tests/qemu/ext4-smoke.py [ESP]` | `kernel: ext4 mounted` + `ls /mnt` (`hello.txt`, `subdir`) + `cat /mnt/hello.txt` (`hello from ext4`) + `kernel: userland exit status=0`; se omite sin `mkfs.ext4` | consola |
| `partition` | `python3 repos/kernel-tests/qemu/partition-smoke.py [ESP]` | `partition-smoke: MBR OK` + `partition-smoke: GPT OK` + `ls /mnt` (`hello.txt`, `subdir`) + `cat /mnt/hello.txt` (`hello from partition`) + prompt; con busybox, `/dev/vda1` como block special file y montaje por fuente en `/mnt2`; se omite sin `sfdisk`, `sgdisk` o `mkfs.ext4` | consola |
| `overlay` | `python3 repos/kernel-tests/qemu/overlay-smoke.py [ESP]` | `ls /overlay` (`hello.txt`, `dir`) + `cat /overlay/hello.txt` (`hello from overlay`) + `bb sh` + `echo >`/`cat` del archivo nuevo (`new`) + symlink/readlink/`stat %F` + copy-up de metadatos + set/remove de xattr + hard link (`nlink` 2→1) + rename de fichero + `rm` + `cat` con ENOENT (whiteout) + `bb: status=0` + `kernel: userland exit status=0`; se omite sin fixture busybox | consola |
| `screenshot` | `cargo xtask screenshot` | `screenshot: OK` y bandas RGB/W | PPM + log serie |

`matrix-smoke.sh` ejecuta TCG siempre y KVM solo cuando `/dev/kvm` existe y es
accesible. En un runner sin KVM, el paso KVM se omite con un mensaje; no es un
fallo. Si el dispositivo existe pero no es legible/escribible, el script falla
con un error claro: corrige permisos o usa `KVM=0` para omitir KVM.

Después de los boot smoke y antes del screenshot, `matrix-smoke.sh` ejecuta el
smoke interactivo con `ACCEL=tcg` y el mismo `TIMEOUT`; `INTERACTIVE=0` lo
omite. Si `python3` no está instalado, se omite con un aviso para no romper la
matriz, salvo que `INTERACTIVE=1` se haya definido explícitamente: en ese caso
falla con un mensaje claro. La matriz completa encadena los smokes virtio,
ext4, partition, overlay, interactivo, ash, signal, poll, preempt, fpu, high,
filemap, fsmeta, fsat, xattrflock, mknod, net, tcp, 9p, persist, xpm, xpm-net,
job, dyn, bash, pty, ptyjob y pthread antes del screenshot; net/tcp van después
de mknod y antes de job, usan virtio-net legacy y la red user-mode de QEMU;
xpm-net va después de xpm y antes de job, usa la misma red y virtio-net legacy
con el puerto 45680, sirve un repositorio `xaudit` generado, inyecta
`userland/xpm-net.sh` en una ESP temporal y exige `cache/xpm/xpm-local` y
busybox; 9p va después de tcp y antes de persist/xpm/xpm-net/job, usa virtio-9p
legacy y ejecuta la fase RW con verificación en el host; persist hace dos
arranques sobre 9p y requiere busybox; xpm usa el fixture externo
`cache/xpm/xpm-local`; pthread se ejecuta después del pty y se omite si el
fixture C no se compiló.

A continuación ejecuta `ash-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`,
siempre que exista el fixture opcional `userland/build/busybox`; `ASH=0` lo
omite y, si falta el fixture, se omite con un mensaje (no es un fallo). El
smoke ash entra en la ash interactiva de busybox con `bb sh`, ejecuta
`ls /`, `cat /hello.txt`, `echo hi`, `mount -t proc proc /proc`, `ls /proc`,
`cat /proc/version`, `umount /proc` y `exit`, y exige `hello.txt`,
`hello from tmpfs`, `hi`, `uptime`/`version`, `Linux version`, `bb: status=0`
y el prompt `kernel> `. Acepta los prompts `/ # `, `/proc # ` y `# ` porque el
prompt de ash puede incluir el cwd.

Después del ash y antes del preempt, `matrix-smoke.sh` ejecuta
`qemu/signal-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `SIGNAL=0` lo
omite y, si falta `python3`, se omite con un aviso. El test espera `kernel> `,
envía `sig` y exige `sig handler ok`, `sig ignore ok` y `sig: status=0` (en
cualquier orden) más el prompt siguiente: el builtin hace `fork` + `execve` de
`/bin/sig`, que cubre `rt_sigaction`/`rt_sigreturn` con `SIGUSR1`, `SIG_IGN`
para `SIGTERM`, `kill` sobre el propio proceso y el estado de salida cosechado
con `wait4`. Después entra en la ash interactiva con `bb sh`, envía `cat\r`,
espera 0,8 s y escribe el byte crudo `0x03` (`VINTR`, `Ctrl-C`) directamente en
el stdin de QEMU, sin el `\r` que añade el driver, para que la consola entregue
`SIGINT` al grupo de primer plano; exige que vuelva el prompt `# `, ejecuta
`echo after\r` y comprueba la salida `after` y el prompt, sale de ash con
`exit\r` y exige `bb: status=0` y `kernel> `, y por último `exit\r` con
`kernel: userland exit status=0`. Necesita busybox en la imagen (`bb sh`), es
decir, que el fixture `userland/build/busybox` exista al generar la ESP.
Limitaciones: no hay `stop`/`cont` ni suspensión con `SIGTSTP`; `kill` y
`tgkill` usan el modelo de un hilo por grupo (sin hilos reales) y `SIGKILL` no
se prueba porque no se puede capturar ni ignorar.

Después del signal y antes del preempt, `matrix-smoke.sh` ejecuta
`qemu/poll-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `POLL=0` lo omite y,
si falta `python3`, se omite con un aviso. El test espera `kernel> `, envía
`poll` y exige `poll ok`, `epoll ok` y `poll: status=0` (en cualquier orden)
más el prompt siguiente. El builtin hace `fork` + `execve` de `/bin/polltest`:
el fixture se bloquea en `poll(read_fd, POLLIN, -1)` hasta que un hijo escribe,
verifica el payload y repite el intercambio con
`epoll_create1`/`epoll_ctl(ADD)`/`epoll_wait(-1)`, comprobando `events` y
`data`. El padre cosecha con `wait4(WNOHANG)` + `sched_yield`. No necesita
busybox. Limitaciones: timeout positivo aproximado por ticks del LAPIC; sin
`epoll_create`, `EPOLLET`, `EPOLLONESHOT` ni anidamiento de epoll; `ppoll`
ignora la máscara y las señales pendientes devuelven `EINTR`.

Tras el smoke interactivo, el ash, el signal y el poll, `matrix-smoke.sh` ejecuta
`qemu/preempt-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `PREEMPT=0` lo
omite. El test arranca la ESP, espera `kernel> `, envía `spin` y exige
`spin: parent alive`, `spin done`, `spin: status=0` y al menos una línea
`kernel: preempt `; después envía `exit` y comprueba
`kernel: userland exit status=0`. El builtin `spin` hace `fork` + `execve` de
`/bin/spin`, cuyo hijo gira 300M iteraciones sin syscalls: sin preempción el
padre no recupera la CPU hasta que el hijo termina, así que la línea
`kernel: preempt` es la prueba directa del cambio de tarea por timer. No
necesita busybox y omite el paso si falta `python3` (con aviso).

Tras el preempt y antes del screenshot, `matrix-smoke.sh` ejecuta
`qemu/fpu-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `FPU=0` lo omite con
un mensaje y, si falta `python3`, se omite con un aviso. El smoke arranca la
ESP, espera `kernel> `, envía `fpu` y exige `fpu ok` y `fpu: status=0` (en
cualquier orden) más el prompt siguiente; después envía `exit` y comprueba
`kernel: userland exit status=0`. El builtin `fpu` hace `fork` + `execve` de
`/bin/fpu`: el hijo carga XMM0..XMM7 con SSE2, los conserva durante 1000
`sched_yield` y un spin sin syscalls, y verifica la copia; el padre reporta el
estado con `wait4(WNOHANG)` + `sched_yield`. El test valida el `FXSAVE`/
`FXRSTOR` por tarea y `CR4.OSFXSR` a través de syscalls y de la preempción por
timer. No necesita busybox. Limitación: sin XSAVE/AVX; `CR4.OSXSAVE` se limpia,
una instrucción AVX provoca `#UD` y el fixture solo usa XMM (SSE2).

El smoke de la región alta (`qemu/high-smoke.py`) se ejecuta tras el fpu y
antes del screenshot con `ACCEL=tcg` y el mismo `TIMEOUT`; `HIGH=0` lo omite y,
si falta `python3`, se omite con un aviso. Espera `kernel> `, envía `highmem`
y exige `highmem: ok`, `highmem: status=0` y el prompt siguiente. El fixture
usa `mmap` anónimo en la región alta (base de 64 GiB, 256 MiB), comprueba W^X (`EINVAL`),
`mprotect`/`munmap`, `EFAULT` en un `write` alto y que los hijos que tocan
páginas read-only o desmunmapadas mueren con `SIGSEGV`. No necesita busybox y
no debe ejecutarse como gate hasta que el kernel integre la región alta.

El smoke de `mmap` file-backed (`qemu/filemap-smoke.py`) se ejecuta tras el high
y antes del screenshot con `ACCEL=tcg` y el mismo `TIMEOUT`; `FILEMAP=0` lo
omite y, si falta `python3`, se omite con un aviso. Espera `kernel> `, envía
`filemap` y exige `filemap: ok`, `filemap: status=0` y el prompt siguiente. El
fixture mapea `/hello.txt` (tmpfs) en solo lectura, exige `EINVAL` para
`offset` no alineado y `MAP_SHARED|PROT_WRITE`, y mapea `/usr/bin/hello-dyn`
desde el `CpioFs` de `/usr` con `PROT_READ|PROT_EXEC` para comprobar el magic
ELF. Si el fichero no existe (`ENOENT`), imprime `filemap: cpio skip`; el smoke
lo registra pero no falla. No necesita busybox.

El smoke dinámico (`qemu/dyn-smoke.py`) se ejecuta tras el filemap y antes del
screenshot con `ACCEL=tcg` y el mismo `TIMEOUT`; `DYN=0` lo omite y, si falta
`python3`, se omite con un aviso. Espera `kernel> `, envía `dyn` y exige
`hello dynamic`, `dyn: status=0` y el prompt siguiente. El builtin hace `fork` +
`execve("/usr/bin/hello-dyn")`, un `ET_DYN` con
`PT_INTERP = /lib64/ld-linux-x86-64.so.2`; el smoke inspecciona el
`initramfs.cpio` y falla con un mensaje claro si falta `usr/bin/hello-dyn`,
`lib64/ld-linux-x86-64.so.2` o `usr/lib/libc.so.6`. Un `dyn: exec error 2`
se reporta como binario/intérprete no visible en la imagen y un
`dyn: exec error 8` como loader sin `PT_INTERP`/`ET_DYN`. Requiere el loader
del Bloque 3 integrado; no necesita busybox.

El smoke de bash/coreutils (`qemu/bash-smoke.py`) se ejecuta tras el dyn y
antes del screenshot con `ACCEL=tcg` y el mismo `TIMEOUT`; `BASH=0` lo omite y,
si falta `python3`, se omite con un aviso. Espera `kernel> `, envía `bash` y
exige `bash-ok`, `pipe-ok`, `bash: status=0` y el prompt siguiente. El builtin
hace `fork` + `execve("/usr/bin/bash")` con argv fijo
`["bash", "-c", "echo bash-ok; echo pipe-ok | cat; ls /usr | head -n 1",
NULL]`; el smoke inspecciona el `initramfs.cpio` y falla con un mensaje claro
si falta la closure de bash/coreutils (`usr/bin/bash`,
`lib64/ld-linux-x86-64.so.2`, `usr/lib/libc.so.6`, `libreadline.so.8`,
`libncursesw.so.6`, `libcap.so.2`, `usr/bin/cat`, `usr/bin/ls` o
`usr/bin/head`). Un `bash: exec error 2` se reporta como binario/intérprete/
biblioteca no visible en la imagen y un `bash: exec error 8` como loader sin
`PT_INTERP`/`ET_DYN`. Requiere el Bloque 4 integrado; no necesita busybox.
`BASH` es una variable especial de bash, así
que el valor se recupera del entorno original (`/proc/$$/environ`); para
omitir el paso se pasa en el comando (`BASH=0 bash .../matrix-smoke.sh`).

El smoke de PTY (`qemu/pty-smoke.py`) se ejecuta tras el bash y antes del
screenshot con `ACCEL=tcg` y el mismo `TIMEOUT`; `PTY=0` lo omite y, si falta
`python3`, se omite con un aviso. Espera `kernel> `, envía `pty` y exige
`pty-ok`, `pty: ok`, `pty: status=0` y el prompt siguiente. El builtin hace
`fork` + `execve("/bin/pty")`; el fixture abre `/dev/ptmx`, desbloquea el
esclavo con `TIOCSPTLCK`, obtiene `N` con `TIOCGPTN`, abre `/dev/pts/<N>`,
hace `setsid`/`TIOCSCTTY`/`dup2` y ejecuta `bash -i` con `TERM=dumb`; el padre
escribe `echo pty-ok`, lee el maestro con `poll` y valida el eco y la salida.
El smoke inspecciona el `initramfs.cpio` y falla con un mensaje claro si falta
`bin/pty` o la closure de bash (`usr/bin/bash`, el intérprete, `libc.so.6`,
readline o ncursesw). Un `pty: fail open-master` se reporta como
`/dev/ptmx` ausente, `open-slave` como `/dev/pts/N` inaccesible y
`ptnum`/`unlock` como ioctls sin implementar. Requiere el Bloque 6 integrado y
no necesita busybox. Limitación: esta prueba solo valida el eco y `exit`; el
job control de `bash -i` (`SIGWINCH`, Ctrl-Z, `jobs`, `bg`, `fg`, `kill`) se
prueba en `ptyjob-smoke.py`.

Tras los boot smoke y antes del interactivo, `matrix-smoke.sh` ejecuta
`qemu/virtio-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `VIRTIO=0` lo
omite con un mensaje y, si falta `python3`, se omite con un aviso. El smoke
crea un disco raw temporal de 1 MiB cuyo sector 0 empieza por `KERNEL0!` y lo
adjunta con `-drive if=none,id=disk,file=<img>,format=raw` y
`-device virtio-blk-pci,disable-modern=on,drive=disk`; además añade
`-device virtio-rng-pci,disable-modern=on`. Exige
`kernel: virtio-blk capacity=2048`,
`kernel: virtio-blk sector0=0x000000004e52454b` (primer dword little-endian de
`KERN`) y `kernel: virtio-rng ok`, termina QEMU, verifica que la imagen no
cambió y la borra junto con las variables OVMF temporales. Limitación: cubre
solo el self-test de lectura del boot y la inicialización del RNG;
`write_sectors` y `fill_random` existen pero no se ejercitan en el arranque. El
disco del smoke no es ext4, así que el boot registra `kernel: ext4 none`.

Después del virtio y antes del interactivo, `matrix-smoke.sh` ejecuta
`qemu/ext4-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `EXT4=0` lo omite,
igual que si falta `python3` o `mkfs.ext4`. El smoke crea un directorio
temporal con `hello.txt` (`hello from ext4\n`) y `subdir/`, genera una imagen
de 16 MiB con `mkfs.ext4 -q -F -b 4096 -d <dir> <img> 16M`, la adjunta como
`-device virtio-blk-pci,disable-modern=on,drive=disk` y exige
`kernel: ext4 mounted`, `ls /mnt` (`hello.txt`, `subdir`),
`cat /mnt/hello.txt` (`hello from ext4`) y
`kernel: userland exit status=0`. Limpia siempre la imagen, el árbol temporal
y las variables OVMF. Limitación: valida montaje y lectura, no escritura,
journal, overlay ni page cache.

Después del ext4 y antes del overlay, `matrix-smoke.sh` ejecuta
`qemu/partition-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT` por arranque;
`PARTITION=0` lo omite, igual que si falta `python3`, `sfdisk`, `sgdisk` o
`mkfs.ext4`. El smoke crea dos imágenes de 32 MiB (MBR con
`sfdisk --label dos`, partición tipo 83 en 2048/32768; GPT con
`sgdisk -n 1:2048:32767 -t 1:8300`), formatea la partición en el mismo
fichero con `mkfs.ext4 -F -E offset=1048576 -d <dir> <img> <bloques>` (sin
loop ni root), valida la tabla y el magic ext4, arranca QEMU/OVMF con la
imagen como virtio-blk legacy y exige `ls /mnt` (`hello.txt`, `subdir`),
`cat /mnt/hello.txt` (`hello from partition`) y el prompt siguiente, con
`partition-smoke: MBR OK` y `partition-smoke: GPT OK`. Con busybox exige
además `bb stat -c %F /dev/vda1` (`block special file`),
`bb stat -c %t:%T /dev/vda1` (solo status; `0:0` es válido),
`bb mkdir -p /mnt2`, `bb mount -n -t ext4 /dev/vda1 /mnt2`,
`bb cat /mnt2/hello.txt` (`hello from partition`) y `bb umount -n /mnt2`; sin
busybox omite esos checks con un aviso. Requiere que el kernel integre
`kernel-fs::partition::read_partitions` y monte la primera partición en
`/mnt`; con busybox, además, que exponga `/dev/vda1` y acepte el montaje por
fuente. Limitación: una partición primaria MBR (sin extendidas/lógicas) y la
primera entrada GPT, en lectura.

Después del partition y antes del interactivo, `matrix-smoke.sh` ejecuta
`qemu/overlay-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `OVERLAY=0` lo
omite, igual que si falta `python3` o el fixture `userland/build/busybox`. El
smoke espera `kernel> `, comprueba el lower con `ls /overlay`
(`hello.txt`, `dir`) y `cat /overlay/hello.txt` (`hello from overlay`), entra
en ash con `bb sh` y valida copy-up/whiteout y las operaciones de F3.1-c:
`echo new > /overlay/new.txt`, `cat /overlay/new.txt` (`new`), symlink y
`readlink`/`stat %F`, chmod 640, chown 1000:1000, `touch @1234567890`,
set/remove de xattr (`user.k`), hard link (`nlink` 2→1), rename de fichero con
comprobación del nombre viejo, `rm /overlay/hello.txt` (crea el whiteout
`.wh.hello.txt` en el upper) y `cat /overlay/hello.txt`, que debe fallar con
ENOENT (`No such file` o `cat: error`). Un `true` posterior restaura `$?`
porque `exit` sin argumentos devuelve el estado del último comando; después
exige `bb: status=0` y el prompt `kernel> `, y el `exit` final
`kernel: userland exit status=0`. Limitaciones del overlay: cubre hard link y
rename de ficheros en el upper y set/remove de xattrs sobre un fichero copiado,
pero no ACL, copy-up de xattrs del lower, rename de directorios, directorios
opacos ni redirect, ni copia de metadatos de directorios; el workdir se valida
pero no se usa. El applet `setfattr` de busybox es necesario para el tramo de
xattrs.

Después del xattrflock y antes del job, `matrix-smoke.sh` ejecuta
`qemu/mknod-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `MKNOD=0` lo omite
y, si falta `python3`, se omite con un aviso. Espera `kernel> `, envía `mknod`
y exige `mknod: ok`, `mknod: status=0` y el prompt siguiente. El fixture crea
una FIFO y ficheros regulares con `mknodat` (y uno con `mknod` absoluto),
comprueba los tipos con `newfstatat`, hace I/O no bloqueante sobre la FIFO,
verifica el EOF al cerrar el último escritor y limpia con `unlinkat`; no
necesita busybox ni `cache/rootfs`.

Después del mknod y antes del job, `matrix-smoke.sh` ejecuta
`qemu/net-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `NET=0` lo omite y, si
falta `python3`, se omite con un aviso. Espera `kernel> `, envía `net` y exige
`net: ok`, `net: status=0` y el prompt siguiente. El smoke levanta un servidor
UDP de eco en `0.0.0.0:45678`; el fixture crea un socket UDP, hace `bind` a un
puerto efímero, valida `getsockname`, envía `ping` a `10.0.2.2:45678` con
`sendto` y bloquea en `recvfrom` hasta recibir `pong`. El smoke comprueba que el
servidor recibió el datagrama. Si el puerto está ocupado, falla antes de
arrancar QEMU; no necesita busybox ni `cache/rootfs`.

Después del net y antes del job, `matrix-smoke.sh` ejecuta
`qemu/tcp-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `TCP=0` lo omite y, si
falta `python3`, se omite con un aviso. Espera `kernel> `, envía `tcp` y exige
`tcp: ok`, `tcp: status=0` y el prompt siguiente. El smoke levanta un servidor
TCP de eco en `0.0.0.0:45679`; el fixture conecta a `10.0.2.2:45679` con
reintento `EAGAIN`, escribe `ping` con `write`, lee `pong` con `read`
bloqueante y cierra. El smoke comprueba que el servidor recibió el `ping`. Si el
puerto está ocupado, falla antes de arrancar QEMU; no necesita busybox ni
`cache/rootfs`.

Después del tcp y antes del job, `matrix-smoke.sh` ejecuta
`qemu/9p-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `NINEP=0` lo omite y,
si falta `python3`, se omite con un aviso. El smoke crea un share temporal con
`hello.txt` (`hello from 9p`), `subdir/` y `nested.txt`, arranca QEMU/OVMF con
`-fsdev local,id=fsdev0,path=<share>,security_model=none` y
`-device virtio-9p-pci,fsdev=fsdev0,mount_tag=host0,disable-legacy=off,disable-modern=on`,
espera `kernel> `, exige la fase de lectura (`ls /host`, `cat
/host/hello.txt` = `hello from 9p`, `bb stat -c %F` = `regular file`, `cat
/host/subdir/nested.txt` = `nested` y `echo 9p-ok`) y ejecuta la fase RW en
ash (`bb sh`): crea `rw.txt`, `rwdir`, un symlink, un hard link, una FIFO y
`trunc.txt`, renombra `rw.txt` a `moved.txt`, aplica `chmod 600` y
`touch -d @1234567890`, y borra `rm.txt`. Al cerrar QEMU comprueba el share en
el host: contenido `rw`, modo `600`, mtime `1234567890`, `nlink = 2`, FIFO,
directorio, `trunc.txt` vacío y ausencia de nombres viejos. No necesita `mkfs`,
loop ni root; crea y borra share y variables OVMF. No hace preflight de
busybox: `bb` y `bb sh` son obligatorios y, sin `/bin/busybox`, falla.

Después del 9p y antes de xpm/xpm-net/job, `matrix-smoke.sh` ejecuta
`qemu/persist-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT` por arranque;
`PERSIST=0` lo omite y, si falta `python3` o el fixture busybox, se omite con
un aviso. El smoke exporta un directorio temporal por virtio-9p legacy
(`mount_tag=host0`), arranca dos veces la ESP y exige
`kernel: persist overlay ok` en ambos arranques. El primer arranque escribe
`/persist/file.txt` con `bb sh`; el host comprueba `root/upper/file.txt` y que
`root/lower` no cambia; el segundo arranque recupera el archivo por `/persist`.
Si el fixture existe pero la imagen no lleva `/bin/busybox`, falla.

Después del persist y antes de xpm-net/job, `matrix-smoke.sh` ejecuta
`qemu/xpm-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `XPM=0` lo omite y,
si falta `python3` o `cache/xpm/xpm-local`, se omite con un aviso. El smoke
arranca la ESP, ejecuta `bb sh /usr/opt/xpm/xpm-local.sh` y exige
`xpm 0.1.1`, `XPM-VERSION=0`, `XPM-INSTALL=0`, el symlink
`xaudit-link -> xaudit-hello`, el payload `payload` y `XPM-SMOKE-DONE`.
`userland/xpm-local.sh` está versionado; la cache externa solo aporta
`bin/xpm`, `lib/` y `share/*.xp`, que `build.sh` copia a `/usr/opt/xpm`. El
smoke individual no hace preflight del bundle y falla si la imagen no lo lleva.

Después del xpm y antes de job, `matrix-smoke.sh` ejecuta
`qemu/xpm-net-smoke.py` con `ACCEL=tcg` y el mismo `TIMEOUT`; `XPMNET=0` lo
omite y, si falta `python3`, `cache/xpm/xpm-local` o el fixture busybox, se
omite con un aviso. El smoke genera un repositorio `xaudit` desde
`cache/xpm/xpm-local/share/xaudit-hello-1.0.0-1-x86_64.xp`, lo sirve en
`0.0.0.0:45680`, arranca QEMU con red user-mode y virtio-net legacy, inyecta
`userland/xpm-net.sh` en una copia temporal del initramfs y ejecuta el `xpm`
pristine `-Sy`/`-Ss xaudit-hello`. Exige `XPM-NET-SYNC=0`,
`XPM-NET-SEARCH=0`, la entrada `xaudit/xaudit-hello 1.0.0-1` y
`XPM-NET-SMOKE-DONE`; no descarga ni instala paquetes y no modifica `esp/`. Si
el puerto 45680 está ocupado, falla antes de arrancar QEMU. `userland/xpm-net.sh`
está versionado, pero `build.sh` no lo empaqueta: lo inyecta el smoke.

## 2. Requisitos

- Linux x86_64 con `bash`, `timeout` y `grep`.
- `python3` para los smokes virtio, ext4, partition, overlay, interactivo, ash,
  signal, poll, preempt, fpu, high, filemap, fsmeta, fsat, xattrflock, mknod,
  net, tcp, 9p, persist, xpm, xpm-net, job, dyn, bash, pty, ptyjob y pthread
  (solo biblioteca estándar).
  Si falta, `matrix-smoke.sh` omite el paso con un aviso; con `INTERACTIVE=1`
  explícito el fallo es intencionado.
- `gcc` o `cc` (opcional) para compilar el fixture C `pthread.c`; sin
  compilador, `userland/build.sh` avisa `pthread: fixture omitido (sin gcc)` y
  la matriz omite el paso pthread.
- `cache/rootfs` (fixture externo del workspace) para que el initramfs incluya
  la closure de hello-dyn y la de bash/coreutils; sin ella, `bash-smoke.py` y
  `pty-smoke.py` fallan en el preflight del cpio con un mensaje claro y
  `pthread-smoke.py` falla si el fixture C no se compiló (la matriz lo omite
  con aviso cuando falta `build/pthread.elf`).
- `cache/xpm/xpm-local` (fixture externo) para `xpm-smoke.py` y
  `xpm-net-smoke.py`: aporta `bin/xpm`, `lib/` y `share/*.xp`;
  `userland/xpm-local.sh` y `userland/xpm-net.sh` se versionan. `build.sh`
  copia el bundle y `xpm-local.sh` a `/usr/opt/xpm`; `xpm-net.sh` lo inyecta su
  smoke en una ESP temporal. Sin este directorio la matriz omite `xpm` y
  `xpm-net`; el smoke individual de `xpm` falla si la imagen no lleva el bundle
  y el de `xpm-net` se omite si falta la cache o el fixture busybox.
- `e2fsprogs` (`mkfs.ext4`) para los smokes ext4 y partition; `util-linux`
  (`sfdisk`) y `gdisk` (`sgdisk`) para el smoke partition. Sin la herramienta
  correspondiente se omite con aviso.
- Espacio en `TMPDIR` para el disco raw temporal de 1 MiB del smoke virtio, la
  imagen de 16 MiB del smoke ext4, las dos imágenes de 32 MiB del smoke
  partition, el share temporal de 9p y las copias temporales de `OVMF_VARS`.
- Red user-mode de QEMU y los puertos UDP 45678, TCP 45679 y HTTP 45680 libres
  en el host para `net-smoke.py`, `tcp-smoke.py` y `xpm-net-smoke.py`; no hace
  falta salida a Internet. Si un puerto está ocupado, el smoke falla antes de
  arrancar QEMU.
- QEMU con `virtio-9p-pci` para `9p-smoke.py`; el share es temporal read-write,
  se verifica en el host y no necesita herramientas de imagen ni root.
- `userland/build/busybox` (fixture opcional, no versionado) para los smokes
  ash, signal, overlay, persist y xpm-net (`bb sh` y, en overlay, el applet
  `setfattr`), para los checks de `/dev/vda1` de partition y para `9p`
  (`bb` y `bb sh`). Sin él, `ash-smoke.py`, `overlay-smoke.py`,
  `persist-smoke.py` y `xpm-net-smoke.py` imprimen
  `skipped (busybox fixture missing)` y salen con 0, y `matrix-smoke.sh` omite
  esos pasos con un mensaje; el smoke signal necesita que busybox esté dentro
  de la imagen generada (`cargo xtask image`). Partition omite solo los checks
  de bloque; `9p` no se omite y falla. `persist` falla si el fixture existe pero
  la imagen no lleva `/bin/busybox`.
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

En CI hospedada (Ubuntu) no existe `cache/rootfs` ni `cache/xpm/xpm-local` ni
`cache/f6/arch-rootfs.img`: son fixtures locales no versionados. El workflow
hospedado prepara `userland/build/busybox` desde `busybox-static` y omite con
aviso los pasos que necesitan la closure dinámica (`dyn`, `bash`, `pty`,
`ptyjob`, `pthread`) o los fixtures de laboratorio. Para ejecutar los smokes
dinámicos en CI hay que aportar `cache/rootfs` antes de `cargo xtask image`
(por ejemplo en un runner self-hosted o desde una caché de laboratorio).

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
python3 repos/kernel-tests/qemu/virtio-smoke.py
python3 repos/kernel-tests/qemu/ext4-smoke.py
python3 repos/kernel-tests/qemu/partition-smoke.py
python3 repos/kernel-tests/qemu/overlay-smoke.py
python3 repos/kernel-tests/qemu/interactive-smoke.py
python3 repos/kernel-tests/qemu/ash-smoke.py
python3 repos/kernel-tests/qemu/signal-smoke.py
python3 repos/kernel-tests/qemu/preempt-smoke.py
python3 repos/kernel-tests/qemu/fpu-smoke.py
python3 repos/kernel-tests/qemu/high-smoke.py
python3 repos/kernel-tests/qemu/filemap-smoke.py
python3 repos/kernel-tests/qemu/mknod-smoke.py
python3 repos/kernel-tests/qemu/net-smoke.py
python3 repos/kernel-tests/qemu/tcp-smoke.py
python3 repos/kernel-tests/qemu/9p-smoke.py
python3 repos/kernel-tests/qemu/dyn-smoke.py
python3 repos/kernel-tests/qemu/bash-smoke.py
python3 repos/kernel-tests/qemu/pty-smoke.py
python3 repos/kernel-tests/qemu/pthread-smoke.py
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
# TCG + KVM (si /dev/kvm) + interactivo + screenshot.
bash repos/kernel-tests/qemu/matrix-smoke.sh

# Solo boot, sin screenshot (job de PR).
SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Matriz sin el smoke virtio, ext4, partition, overlay, el interactivo, el ash,
# el signal, el poll, el preempt, el fpu, el high, el filemap, el mknod, el net,
# el tcp, el 9p, el persist, el xpm, el xpm-net, el dyn, el bash, el pty o el
# pthread.
VIRTIO=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
EXT4=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PARTITION=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
OVERLAY=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
INTERACTIVE=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
ASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
SIGNAL=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
POLL=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PREEMPT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
FPU=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
HIGH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
FILEMAP=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
MKNOD=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
NET=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
TCP=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
NINEP=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PERSIST=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
XPM=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
XPMNET=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
DYN=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
BASH=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PTY=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
PTHREAD=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Solo el smoke de mmap file-backed (tmpfs + CpioFs del initramfs).
python3 repos/kernel-tests/qemu/filemap-smoke.py

# Solo el smoke UDP (F3.2; puerto 45678 libre).
python3 repos/kernel-tests/qemu/net-smoke.py

# Solo el smoke TCP cliente (F3.2; puerto 45679 libre).
python3 repos/kernel-tests/qemu/tcp-smoke.py

# Solo el smoke 9p read-write (F3.3-c; share host0 en /host).
python3 repos/kernel-tests/qemu/9p-smoke.py

# Solo el smoke de overlay persistente sobre 9p (F3.4; dos arranques).
python3 repos/kernel-tests/qemu/persist-smoke.py

# Solo el smoke de instalación local de xpm (F3.4; requiere cache/xpm/xpm-local).
python3 repos/kernel-tests/qemu/xpm-smoke.py

# Solo el smoke de sincronización/búsqueda HTTP de la base de datos de xpm
# (F3.2-a; requiere cache/xpm/xpm-local, busybox y el puerto 45680 libre).
python3 repos/kernel-tests/qemu/xpm-net-smoke.py

# Solo el smoke dinámico (hello-dyn + ld.so; requiere el Bloque 3).
python3 repos/kernel-tests/qemu/dyn-smoke.py

# Solo el smoke de bash/coreutils dinámicos (requiere el Bloque 4).
python3 repos/kernel-tests/qemu/bash-smoke.py

# Solo el smoke de PTY y bash -i (requiere el Bloque 6).
python3 repos/kernel-tests/qemu/pty-smoke.py

# Solo el smoke de pthread (requiere el Bloque 7).
python3 repos/kernel-tests/qemu/pthread-smoke.py

# Solo el smoke virtio legacy (disco temporal de 1 MiB + virtio-rng).
python3 repos/kernel-tests/qemu/virtio-smoke.py

# Solo el smoke ext4 read-only sobre virtio-blk (imagen real de 16 MiB).
python3 repos/kernel-tests/qemu/ext4-smoke.py

# Solo el smoke MBR/GPT de la primera partición (dos imágenes de 32 MiB).
python3 repos/kernel-tests/qemu/partition-smoke.py

# Solo el smoke de la demo overlay (lower, copy-up y whiteout; necesita busybox).
python3 repos/kernel-tests/qemu/overlay-smoke.py

# Forzar solo TCG en una máquina con KVM.
KVM=0 bash repos/kernel-tests/qemu/matrix-smoke.sh

# Matriz de release completa (host + TCG + KVM si hay /dev/kvm y rootfs).
scripts/ci-release-matrix.sh

# Matriz de release con opciones completas y tarball de fuentes.
FULL=1 DIST=1 scripts/ci-release-matrix.sh
```

`scripts/ci-release-matrix.sh` es el ejecutor de matriz de release del
workspace. No usa `git` ni requiere `sudo`; escribe un log por paso en
`cache/logs/release-matrix-<timestamp>` (o en `LOG_DIR` si se define), imprime
un resumen `PASS/FAIL/SKIP` y devuelve código distinto de cero si algo falla.
Variables principales:

| Variable | Defecto | Uso |
|---|---|---|
| `DIST` | `0` | `1` ejecuta `CARGO_NET_OFFLINE=true cargo xtask dist --release` |
| `FULL` | `0` | `1` activa las opciones completas de `matrix-smoke.sh` (`SMP`, `KMA`, `NVMe`, `xHCI`, `e1000e`, `IOMMU`, `AML`) y deja `SECUREBOOT`/`TPM` a `1` salvo override |
| `SECUREBOOT` | `0` | `1` ejecuta `secureboot-smoke.py` en KVM si hay firmware Secure Boot y herramientas (`openssl`, `sbsign`, `sbverify`, `virt-fw-vars` en `PATH` o `cache/tools/root`) |
| `TPM` | `0` | `1` ejecuta `tpm-smoke.py` en KVM si hay `swtpm` |
| `LOG_DIR` | `cache/logs/release-matrix-<timestamp>` | Directorio de logs y resumen |
| `TIMEOUT` | `120` | Timeout de smokes TCG (`poll`, `filemap`, `pty`, `ptyjob`, `matrix-smoke.sh`) |
| `KVM_TIMEOUT` | `300` | Timeout de F6 contenedor y Mesa |
| `KVM_LOGIN_TIMEOUT` | `900` | Timeout de F6 login serie sin contenedor |
| `MESA_TIMEOUT` | `KVM_TIMEOUT` | Timeout de `mesa-smoke.py` |
| `WAYLAND_TIMEOUT` | `300` | Timeout de `wayland-smoke.py` |
| `SB_TIMEOUT` / `TPM_TIMEOUT` | `90` | Timeouts de los smokes Secure Boot y TPM |
| `ROOTFS_IMG` | `cache/f6/arch-rootfs.img` | Imagen ext4 del laboratorio F6 |
| `ROOTFS_BUS` | `virtio` | Bus del rootfs F6 (`virtio` o `nvme`) |
| `SCREENSHOT` | `0` | `1` deja que `matrix-smoke.sh` ejecute `cargo xtask screenshot` |

La matriz TCG del script ejecuta `poll-smoke.py`, `filemap-smoke.py`,
`pty-smoke.py` y `ptyjob-smoke.py` (estos dos solo si el initramfs contiene la
closure dinámica de `cache/rootfs`) y `matrix-smoke.sh` con `KVM=0`,
`SCREENSHOT=0` y flags seguros según los fixtures presentes: sin closure
desactiva `DYN`, `BASH`, `PTY`, `PTYJOB` y `PTHREAD`; sin `bin/busybox` en el
cpio desactiva `ASH`, `OVERLAY`, `SIGNAL`, `FSMETA`, `NINEP`, `PERSIST`,
`XPMNET` y `XPMAUR`; sin `cache/xpm/xpm-local` desactiva `XPM`, `XPMNET` y
`XPMAUR`. Los smokes KVM solo se ejecutan si `/dev/kvm` es legible y
escribible y existe `cache/f6/arch-rootfs.img`; si faltan, se marcan `SKIP`.

| Variable | Defecto | Uso |
|---|---|---|
| `SCREENSHOT` | `1` | `0` omite `cargo xtask screenshot` |
| `OVERLAY` | `1` | `0` omite el smoke overlay; sin fixture busybox se omite igualmente |
| `INTERACTIVE` | `1` | `0` omite el smoke interactivo |
| `ASH` | `1` | `0` omite el smoke ash; sin fixture busybox se omite igualmente |
| `SIGNAL` | `1` | `0` omite el smoke de señales y Ctrl-C |
| `POLL` | `1` | `0` omite el smoke de poll/epoll bloqueante |
| `PREEMPT` | `1` | `0` omite el smoke de preempción por timer |
| `FPU` | `1` | `0` omite el smoke de estado FPU/SSE2 por tarea |
| `HIGH` | `1` | `0` omite el smoke de la región alta de usuario |
| `FILEMAP` | `1` | `0` omite el smoke de `mmap` file-backed (tmpfs + `CpioFs`) |
| `FSMETA` | `1` | `0` omite el smoke de metadatos/enlaces en tmpfs |
| `FSAT` | `1` | `0` omite el smoke de `*at` con dirfd real |
| `XATTRFLOCK` | `1` | `0` omite el smoke de xattrs y flock |
| `MKNOD` | `1` | `0` omite el smoke de `mknod`/FIFO |
| `NET` | `1` | `0` omite el smoke UDP sobre virtio-net; también falla si el puerto 45678 está ocupado |
| `TCP` | `1` | `0` omite el smoke TCP cliente sobre virtio-net; también falla si el puerto 45679 está ocupado |
| `NINEP` | `1` | `0` omite el smoke 9p read-write; sin busybox (`bb`/`bb sh`) falla |
| `PERSIST` | `1` | `0` omite el smoke de overlay persistente `/persist`; sin fixture busybox se omite |
| `XPM` | `1` | `0` omite la instalación local de `xpm`; sin `cache/xpm/xpm-local` se omite |
| `XPMNET` | `1` | `0` omite la sincronización/búsqueda HTTP de la base de datos de `xpm`; sin cache, busybox o `python3` se omite; falla si el puerto 45680 está ocupado |
| `DYN` | `1` | `0` omite el smoke dinámico (`hello-dyn` + `ld.so`) |
| `BASH` | `1` | `0` omite el smoke de bash/coreutils dinámicos; se pasa en el entorno (`BASH=0 bash ...`) porque bash sobrescribe la variable |
| `PTY` | `1` | `0` omite el smoke de `/dev/ptmx`, `/dev/pts/<N>` y `bash -i` |
| `PTHREAD` | `1` | `0` omite el smoke de pthread (create/join, mutex y condición); sin fixture C se omite igualmente |
| `VIRTIO` | `1` | `0` omite el smoke virtio legacy (blk + rng) |
| `EXT4` | `1` | `0` omite el smoke ext4 read-only; también se omite sin `mkfs.ext4` |
| `PARTITION` | `1` | `0` omite el smoke MBR/GPT; también se omite sin `sfdisk`, `sgdisk` o `mkfs.ext4` |
| `KVM` | `1` | `0` no prueba KVM aunque exista `/dev/kvm` |
| `TIMEOUT` | `60` | segundos por arranque y para los smokes virtio, ext4, partition, overlay, interactivo, ash, signal, poll, preempt, fpu, high, filemap, fsmeta, fsat, xattrflock, mknod, net, tcp, 9p, persist, xpm, xpm-net, job, dyn, bash, pty, ptyjob y pthread; persist lo aplica por arranque y xpm/xpm-net usan 240 s si no se define |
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

Los smokes virtio, ext4, partition, overlay, interactivo, ash, signal, poll,
preempt, fpu, high, filemap, fsmeta, fsat, xattrflock, mknod, net, tcp, 9p,
persist, xpm, xpm-net, job, dyn, bash, pty, ptyjob y pthread no escriben un log
propio: anuncian su progreso por stdout
y, si fallan, imprimen las últimas 40 líneas de la consola serie (y el
`stderr` de QEMU) por stderr. `SERIAL_LOG=<ruta>` guarda la consola cruda en
todos ellos.

## 5. Líneas serie esperadas

Salida observada en F0/L0 (los valores exactos dependen de QEMU/OVMF):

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
kernel: timer post-cr3
kernel: virtio-blk sector0=0x000000004e52454b
kernel: virtio-blk capacity=2048
kernel: virtio-rng ok
kernel: entering userland
kernel>
hello.txt
hello from tmpfs
pid 1
child pid 2
wait pid=2 status=7
hello from exec
run: status=0
kernel: userland exit status=0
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

Con el disco y el RNG virtio del smoke, la secuencia incluye además
`kernel: virtio-blk sector0=0x000000004e52454b`,
`kernel: virtio-blk capacity=2048` (1 MiB = 2048 sectores de 512 bytes) y
`kernel: virtio-rng ok` antes de `kernel: processes ok`, con
`kernel: ext4 none` porque ese disco no contiene ext4. Sin dispositivo, el
boot normal registra `kernel: virtio-blk none`, `kernel: ext4 none` y
`kernel: virtio-rng none`. `virtio-smoke.py` exige las dos líneas del disco y
la del RNG, y comprueba después que la imagen sigue empezando por `KERNEL0!`.
El smoke ext4 exige `kernel: ext4 mounted` y ejercita `ls`/`cat` sobre `/mnt`.

`interactive-smoke.py` espera el prompt `kernel> `, envía `ls\r`,
`cat /hello.txt\r`, `pid\r`, `fork\r`, `run\r` y `exit\r`, y exige `hello.txt`,
`hello from tmpfs`, `pid 1`, los dos marcadores del ciclo fork/wait
`child pid 2` y `wait pid=2 status=7`, los dos del ciclo fork/exec/wait
`hello from exec` y `run: status=0` (todos en cualquier orden) y
`kernel: userland exit status=0`. Tras `fork` y `run` espera ambos marcadores y
el prompt siguiente antes de enviar el comando siguiente (en particular, `exit`
solo se envía cuando la shell vuelve a estar lista). El `TIMEOUT` es global para
todo el arranque y los comandos; si no llega una marca, imprime las últimas
líneas recibidas, mata QEMU y sale con código 1. El script siempre termina QEMU y
borra el tmpfile de variables OVMF, también en caso de fallo. Su éxito se anuncia
como `interactive-smoke: OK`.

`ash-smoke.py` es el test e2e de aceptación F1/F2 con la ash interactiva de
busybox. Espera `kernel> `, envía `bb sh\r` y, tras el prompt de ash
(`/ # `, `/proc # ` o `# `, según el cwd), ejecuta `ls /\r`,
`cat /hello.txt\r`, `ls -l /hello.txt\r`, `echo hi\r`,
`mount -t proc proc /proc\r`, `ls /proc\r`, `cat /proc/version\r`,
`umount /proc\r` y `exit\r`. Exige `hello.txt`, `hello from tmpfs`, el modo
`-rw-r--r--` y el tamaño 17 de `ls -l`, `hi`, `uptime` y `version`,
`Linux version`, `bb: status=0` y el prompt `kernel> ` final. Falla si el
arranque de ash imprime `can't access tty; job control turned off`: con
termios real y `TIOCGPGRP`/`TIOCSPGRP` sobre `/dev/tty`, ash se convierte en el
grupo de primer plano y activa job control. El `TIMEOUT` es global; en fallo
imprime las últimas 40 líneas de la consola, termina QEMU y borra el tmpfile de
variables OVMF. Su éxito se anuncia como `ash-smoke: OK`. Si el fixture
`userland/build/busybox` no existe imprime
`ash-smoke: skipped (busybox fixture missing)` y sale con 0. Limitaciones: la
entrega de `SIGCHLD` es mínima; `SIGINT` se entrega por la consola (`Ctrl-C`),
pero `SIGTSTP` no suspende ni reanuda (no hay `stop`/`cont`). La secuencia
observada es:

```text
kernel> bb sh
/ # ls /
bin        dev        etc        hello.txt  motd       proc       tmp
/ # cat /hello.txt
hello from tmpfs
/ # ls -l /hello.txt
-rw-r--r--    1 0        0               17 Jan  1  1970 /hello.txt
/ # echo hi
hi
/ # mount -t proc proc /proc
/ # ls /proc
1            filesystems  mounts       uptime
cmdline      meminfo      self         version
/ # cat /proc/version
Linux version 0.1.0 (kavrion) #1
/ # umount /proc
/ # exit
bb: status=0
kernel>
```

`signal-smoke.py` es el test e2e de señales básicas y `Ctrl-C`. Espera
`kernel> `, envía `sig` y exige `sig handler ok`, `sig ignore ok` y
`sig: status=0` (en cualquier orden) más el prompt siguiente; el builtin hace
`fork` + `execve("/bin/sig")` y el fixture cubre `rt_sigaction`/`rt_sigreturn`
con `SIGUSR1`, `SIG_IGN` para `SIGTERM`, `kill` sobre el propio proceso y el
estado de salida cosechado con `wait4`. Después entra en ash con `bb sh`, envía
`cat\r`, espera 0,8 s y escribe el byte crudo `0x03` (`VINTR`) directamente en
el stdin de QEMU; la consola debe entregar `SIGINT` al grupo de primer plano y
devolver el prompt `# `. Ejecuta `echo after\r` y exige la salida `after` y el
prompt, sale de ash con `exit\r` (`bb: status=0` y `kernel> `) y por último
`exit\r` (`kernel: userland exit status=0`). En fallo imprime las últimas 40
líneas de la consola, termina QEMU y borra el tmpfile de variables OVMF; su
éxito se anuncia como `signal-smoke: OK`. Necesita busybox en la imagen
(`bb sh`). Limitaciones: no hay `stop`/`cont` ni suspensión con `SIGTSTP`;
`kill`/`tgkill` usan un hilo por grupo (sin hilos reales) y `SIGKILL` no se
prueba porque no se puede capturar ni ignorar. Salida esperada (el eco de
`cat` y del byte de control puede variar; las líneas asíncronas
`kernel: enosys`/`kernel: preempt` no forman parte del contrato):

```text
kernel> sig
sig handler ok
sig ignore ok
sig: status=0
kernel> bb sh
/ # cat
/ # echo after
after
/ # exit
bb: status=0
kernel> exit
kernel: userland exit status=0
```

`preempt-smoke.py` es el test e2e de la preempción por timer. Espera
`kernel> `, envía `spin` y exige, en este orden, `spin: parent alive`,
`spin done` y `spin: status=0`; además busca al menos una línea
`kernel: preempt ` desde el momento en que envió `spin` (la primera preempción
puede ocurrir antes de que el padre imprima su marcador). Después espera el
prompt, envía `exit` y exige `kernel: userland exit status=0`. El builtin
`spin` hace `fork` y el hijo ejecuta `execve("/bin/spin")`: 300M iteraciones
de usuario sin syscalls. El padre imprime `spin: parent alive` y hace polling
con `wait4(WNOHANG)` + `sched_yield`; sin preempción no vuelve a ejecutar hasta
que el hijo termina, por lo que la línea del kernel demuestra el cambio de
tarea desde la IRQ 32. El `TIMEOUT` es global (60 s por defecto); en fallo
imprime las últimas 40 líneas de la consola, termina QEMU y borra el tmpfile de
variables OVMF. Su éxito se anuncia como `preempt-smoke: OK`. No necesita
busybox ni el fixture `userland/build/busybox`. Salida esperada (los valores de
`from`/`to` dependen del orden de planificación):

```text
kernel> spin
kernel: preempt 1 from=2 to=1
kernel: preempt 2 from=1 to=2
spin: parent alive
...
spin done
spin: status=0
kernel>
exit
kernel: userland exit status=0
```

`fpu-smoke.py` es el test e2e del estado FPU/SSE por tarea. Espera `kernel> `,
envía `fpu` y exige `fpu ok` y `fpu: status=0` (el orden puede variar) y el
prompt siguiente; después envía `exit` y comprueba
`kernel: userland exit status=0`. El builtin `fpu` hace `fork` + `execve` de
`/bin/fpu`, que carga XMM0..XMM7 con SSE2 `movdqu`, los mantiene vivos durante
1000 `sched_yield` y un spin de 300M iteraciones sin syscalls, y verifica la
copia. El padre espera con `wait4(WNOHANG)` + `sched_yield` e imprime
`fpu: status=<code>`. El paso demuestra que el kernel habilita SSE en ring 3
(`CR4.OSFXSR`) y guarda/restaura el estado XMM por tarea con `FXSAVE`/`FXRSTOR`
tanto en la entrada/salida de syscalls como en la preempción por timer. El
`TIMEOUT` es global; en fallo imprime las últimas 40 líneas de la consola,
termina QEMU y borra el tmpfile de variables OVMF. Su éxito se anuncia como
`fpu-smoke: OK`. Si el kernel pierde los XMM, el hijo imprime `fpu mismatch` y
sale con 1, o sufre `#UD` en el primer `movdqu`; en ambos casos faltan los
marcadores. Limitación: no hay XSAVE/AVX; `CR4.OSXSAVE` se limpia y una
instrucción AVX provoca `#UD`, así que el fixture solo usa SSE2 (XMM), no YMM.
No necesita busybox.

Salida esperada (el orden de `fpu ok` y `fpu: status=0` puede variar):

```text
kernel> fpu
fpu ok
fpu: status=0
kernel>
exit
kernel: userland exit status=0
```

`run` hace `fork` y el hijo ejecuta `execve` (`rax = 59`) de `/bin/echo` con
argv `["echo", "hello", "from", "exec"]` y entorno `NULL`; `/bin/echo` imprime
`hello from exec\n` y el padre espera con `wait4` y escribe `run: status=0\n`.
Syscalls que el kernel debe soportar para el smoke interactivo:

| Syscall | Número | Uso en el smoke |
|---|---|---|
| `read` | 0 | lectura de la shell |
| `write` | 1 | salida de los builtins, `fork` y `run` |
| `close` | 3 | `ls` y `cat` |
| `sched_yield` | 24 | espera no bloqueante del padre en `fork` |
| `getpid` | 39 | `pid` y el hijo de `fork` |
| `fork` | 57 | `fork` y `run` |
| `execve` | 59 | `run` ejecuta `/bin/echo` |
| `exit` | 60 | hijo de `fork` y `exit` de la shell |
| `wait4` | 61 | `fork` y `run` |
| `getdents64` | 217 | `ls` |
| `openat` | 257 | `ls` y `cat` |

## 6. Screenshot

`cargo xtask screenshot` compila y prepara `esp/`, arranca QEMU sin pantalla,
espera `kernel: framebuffer ` y pide `screendump` por el monitor Unix. Después
comprueba cuatro bandas horizontales en el PPM:

- rojo, verde, azul y blanco;
- en `x = width * (2 * banda + 1) / 8`, `y = height / 2`;
- tolerancia de 8 por canal.

El éxito se anuncia como `screenshot: OK /tmp/kernel-screenshot.ppm`. Este test
no necesita servidor gráfico ni `$DISPLAY`.

## 7. Workflows de GitHub Actions

Los workflows reales viven en el repo `kavrion/workspace`, no en
`kernel-tests`:

- `.github/workflows/ci.yml`: CI hospedada sobre `ubuntu-24.04` (solo TCG).
- `.github/workflows/ci-kvm.yml`: CI de release/nightly en un runner
  self-hosted con KVM.

Motivo: GitHub Actions solo lee `.github/workflows/` en la raíz del
repositorio, y el repo workspace es el que tiene el `Cargo.toml` raíz, los
scripts y la toolchain. `repos/kernel-tests`, `repos/kernel*`, `libs/` y
`vendor/` son repositorios independientes ignorados por el workspace. Cada job
hace checkout del workspace y ejecuta `scripts/sync-repos.sh` antes de compilar
o lanzar smokes; `sync-repos.sh` clona los repos que falten y actualiza la rama
`dev` indicada en `scripts/repos.list`.

`ci/github-actions.yml` es solo un boceto histórico superado; no es un workflow
activo y no debe copiarse a `.github/workflows/`. La fuente de verdad son los
dos workflows del workspace y el ejecutor local `scripts/ci-release-matrix.sh`.

### Permisos y secretos

- Ambos workflows declaran `permissions: contents: read` (mínimo privilegio).
- Para clonar repositorios privados hermanos se usa el secreto
  `KAVRION_SYNC_TOKEN` (PAT fine-grained o token de GitHub App con
  `contents: read` sobre `kavrion/kernel*`, `kavrion/libs` y
  `kavrion/vendor`). Si el secreto no existe, se usa `github.token`; sirve si
  los repos son públicos o el token del repositorio tiene acceso de lectura a
  la organización.
- El token se pasa al paso de sincronización como configuración temporal de
  `git` (`GIT_CONFIG_COUNT`/`GIT_CONFIG_KEY_0`/`GIT_CONFIG_VALUE_0`), no como
  `git config --global` persistente. No se imprime ni se guarda en disco.

### `ci.yml` (hospedada, TCG)

Se dispara en `push` y `pull_request` a `main`/`dev` y en
`workflow_dispatch`, con grupo de concurrencia por workflow y ref (cancela
ejecuciones antiguas solo en PR). Instala Rust 1.100.0 con
`dtolnay/rust-toolchain@master` (componentes `rustfmt`, `clippy`, `rust-src`,
`llvm-tools-preview`; targets `x86_64-unknown-none` y
`x86_64-unknown-uefi`).

| Job | Qué ejecuta | Notas |
|---|---|---|
| `fmt` | `cargo fmt --check` | Tras sincronizar repos |
| `clippy-workspace` | `cargo clippy --workspace --all-targets --offline -- -D warnings` | Tras sincronizar repos |
| `clippy-uefi` | `cargo clippy -p kernel --target x86_64-unknown-uefi --features uefi --bin kernel-uefi --offline -- -D warnings` | Stub UEFI |
| `test` | `cargo test --workspace --offline` | Tests de host |
| `release-image` | `cargo xtask image --release --offline` | Prepara `userland/build/busybox` desde `busybox-static`; sube `esp/` y el PE UEFI con `if: always()` |
| `tcg-smokes` | `cargo xtask image --release --offline` y smokes QEMU TCG | Instala QEMU/OVMF/`python3`/`gcc`/`cpio`/`zstd`/`tar`/`fakeroot`/`e2fsprogs`/`util-linux`/`gdisk`/`busybox-static`/`binutils`/`openssl`; selecciona OVMF de Ubuntu por `GITHUB_ENV`; sube `esp/`, `target/kernel-tests/` y `target/ci-logs/` con `if: always()` |

`tcg-smokes` ejecuta, con `SCREENSHOT=0`, `KVM=0` y `TIMEOUT=120`:

- `poll-smoke.py esp`, `filemap-smoke.py esp`, `pty-smoke.py esp` y
  `ptyjob-smoke.py esp`, cada uno con su `SERIAL_LOG` en `target/ci-logs/`.
  `pty` y `ptyjob` inspeccionan el `initramfs.cpio` y se omiten con aviso si
  falta la closure dinámica de `cache/rootfs`.
- `matrix-smoke.sh esp` con flags seguros para los fixtures presentes: sin
  closure dinámica desactiva `DYN`, `BASH`, `PTY`, `PTYJOB` y `PTHREAD`; sin
  `bin/busybox` en el cpio desactiva `ASH`, `OVERLAY`, `SIGNAL`, `FSMETA`,
  `NINEP`, `PERSIST`, `XPMNET` y `XPMAUR`; sin `cache/xpm/xpm-local` desactiva
  `XPM`, `XPMNET` y `XPMAUR`. `NVME`, `IOMMU`, `XHCI`, `E1000E` y `KMA` quedan
  en su valor por defecto (off) en hosted. `interactive` sigue activo si está
  disponible; los pasos con fixture ausente se omiten o desactivan.

El runner hospedado no tiene `cache/rootfs` (closure dinámica Arch/glibc),
`cache/xpm/xpm-local` ni `cache/f6/arch-rootfs.img`. Por eso el workflow no
inventa esa closure: prepara solo `userland/build/busybox` con
`busybox-static`, de modo que `userland/build.sh` empaqueta `/bin/busybox` y
los smokes de busybox/ash/overlay/fsmeta/9p/persist puedan correr. `dyn`,
`bash`, `pty`, `ptyjob` y `pthread` requieren que el runner tenga
`cache/rootfs` antes de `cargo xtask image`; si se restaura esa cache, los
pasos se ejecutan automáticamente (la condition mira el cpio generado).

### `ci-kvm.yml` (self-hosted, KVM)

Se dispara en `workflow_dispatch`, `schedule` nocturno (`30 3 * * *`) y `push`
a `main`/`dev`. Corre en `[self-hosted, linux, x64, kvm]`, con concurrencia
serializada (`cancel-in-progress: false`). El checkout usa `clean: false` para
no borrar `cache/` (ignorado por git) en el runner persistente.

Entradas de `workflow_dispatch`:

- `timeout`: timeout en segundos de F6 contenedor y Mesa/Wayland (por defecto
  `300`; el login serie usa `3x`, `900` por defecto, o `F6_LOGIN_TIMEOUT`).
- `full_matrix`: `"true"` ejecuta `scripts/ci-release-matrix.sh` con
  `FULL=1 SECUREBOOT=1 TPM=1` (host + TCG + KVM + opcionales); `"false"` (por
  defecto) ejecuta los pasos KVM individuales.
- `skip_rootfs`: `"true"` omite los smokes F6, Mesa y Wayland que usan
  `cache/f6/arch-rootfs.img`.

Pasos: verificar `/dev/kvm` legible/escribible; sincronizar repos; instalar
Rust 1.100.0; comprobar herramientas de host; detectar OVMF (`OVMF_CODE`,
`OVMF_VARS` y `SECBOOT_OVMF_CODE`); preparar logs y fixtures; construir la
imagen release con `cargo xtask image --release --offline`; y ejecutar:

| Paso | Comando/env | Condición |
|---|---|---|
| F6 contenedor | `F6_SYSTEMD=1 ROOTFS_BUS=virtio TIMEOUT=$timeout ACCEL=kvm SERIAL_LOG=... python3 repos/kernel-tests/qemu/f6-rootfs-smoke.py esp` | `skip_rootfs=false`, existe `cache/f6/arch-rootfs.img` y el script |
| F6 login serie | `F6_SYSTEMD_NOCONTAINER=1 ROOTFS_BUS=virtio TIMEOUT=3*timeout ACCEL=kvm ... f6-rootfs-smoke.py esp` | Igual que el anterior (o `F6_LOGIN_TIMEOUT`) |
| Mesa | `ACCEL=kvm ROOTFS_BUS=virtio TIMEOUT=$timeout ... mesa-smoke.py esp` | `skip_rootfs=false`, existen `mesa-smoke.py` y `cache/f6/arch-rootfs.img` |
| Wayland | `ACCEL=kvm ROOTFS_BUS=virtio TIMEOUT=$timeout ... wayland-smoke.py esp` | `skip_rootfs=false`, existen `wayland-smoke.py` y `cache/f6/arch-rootfs.img` |
| Secure Boot | `ACCEL=kvm TIMEOUT=90 OVMF_CODE=<secboot> OVMF_VARS=... SB_WORK_DIR=cache/sb ... secureboot-smoke.py esp` | Existe el script, firmware Secure Boot y herramientas `openssl`, `sbsign`, `sbverify`, `virt-fw-vars` en `PATH` o `cache/tools/root` |
| TPM | `ACCEL=kvm TIMEOUT=90 SWTPM=<bin> ... tpm-smoke.py esp` | Existe el script y `swtpm` en `PATH`, `cache/tools/root` o `SWTPM` |

Si falta `cache/f6/arch-rootfs.img` o `skip_rootfs=true`, los pasos F6/Mesa/
Wayland emiten `::warning::` y salen con 0 (SKIP). Secure Boot y TPM emiten
aviso y salen con 0 si faltan herramientas/firmware. Los pasos usan
`continue-on-error: true` y un paso final comprueba los `outcome` para fallar
el job si algún smoke ejecutado falló, conservando logs de todos los pasos.
Siempre se suben `cache/logs/ci-kvm/`, `esp/` y `target/kernel-tests/` como
artefacto (`if: always()`).

### Aprovisionamiento de fixtures en el runner KVM

Los fixtures no se versionan; el runner self-hosted debe mantenerlos en
`cache/` (por eso `clean: false`):

- `cache/f6/arch-rootfs.img`: imagen ext4 de laboratorio Arch + systemd 262 +
  pila Mesa/Wayland y probes (`/usr/local/bin/mesa-lab-probe.sh`,
  `/usr/local/bin/wayland-lab-probe.sh`, shim `f6-sysconf.so`). Se construye
  fuera del repo con el bootstrap Arch, `fakeroot` y `mkfs.ext4 -d`; el repo
  solo consume la imagen. Sin ella, F6/Mesa/Wayland se omiten.
- `cache/rootfs`: closure dinámica mínima (glibc, `ld.so`, bash/coreutils,
  `hello-dyn`) que `userland/build.sh` empaqueta en el `initramfs.cpio` cuando
  existe. Sin ella, `dyn`/`bash`/`pty`/`ptyjob`/`pthread` no pueden ejecutarse.
- `cache/xpm/xpm-local`: bundle opcional de `xpm` para `xpm-smoke.py` y
  `xpm-net-smoke.py`.
- `cache/tools/root`: herramientas extraídas localmente para Secure Boot
  (`sbsign`, `sbverify`, `virt-fw-vars` y sus dependencias Python); alternativa
  a instalarlas en el `PATH` del runner. `swtpm` se instala aparte o se extrae
  en la misma ruta.

El runner debe tener además `qemu-system-x86_64`, OVMF/`edk2-ovmf`, `python3`,
`gcc`, `cpio`, `tar`, `zstd`, `fakeroot`, `e2fsprogs`, `binutils`, `git` y
`/dev/kvm` con permisos de lectura/escritura para el usuario del servicio.
Los detalles de cada smoke están en [`../qemu/README.md`](../qemu/README.md) y
[`../docs/matriz-y-variables.md`](../docs/matriz-y-variables.md).

## 8. Futuro: LTP y syzkaller

F0/L0 **no** ejecuta LTP ni syzkaller: ambos necesitan syscalls y un rootfs
estable (F2/F3). El plan es:

- **LTP subset** (`syscalls/`, `fs/`, `mm/`, `sched/`) en guest, con tarball
  pinneado y cacheado; job nightly, no gate de PR.
- **strace diff** contra Arch para las syscalls usadas.
- **syzkaller** cuando L2 sea estable; corpus versionado y triage de crashes.
  Job nightly separado, sin red externa salvo el job explícito de pacman.
- Los fallos nuevos bloquean release, no cada PR.

La matriz completa (SMP, RAM, NVMe, UKI, hardware) también será nightly; ver
la documentación del proyecto, §4, §6 y §11.

## 9. Reglas

- Tests herméticos: sin red externa salvo el job explícito de pacman. Los
  smokes `net`/`tcp` usan la red user-mode local de QEMU y puertos del host.
- Todo fallo deja log y, si aplica, screenshot.
- Un test que no se reproduce no cuenta.
- Gate de merge en `ci.yml`: `fmt`, `clippy-workspace`, `clippy-uefi`, `test`,
  `release-image` y `tcg-smokes` (poll, filemap, pty/ptyjob si hay closure y
  subset seguro de `matrix-smoke.sh`; los pasos sin fixture se omiten o
  desactivan).
- La matriz completa hospedada/KVM y el estrés corren en nightly; el runner
  KVM ejecuta F6 contenedor/login, Mesa, Wayland y, si hay herramientas,
  Secure Boot y TPM. `cargo xtask screenshot` queda como paso local/opcional
  (`SCREENSHOT=1` en `scripts/ci-release-matrix.sh`).
