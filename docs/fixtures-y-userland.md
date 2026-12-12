# Fixtures y userland

Detalle de los fixtures de `userland/` y de su empaquetado. El contrato de los
binarios, el layout ELF, el ABI de syscalls y la verificación manual están en
[`../userland/README.md`](../userland/README.md); el mapa de archivos y las
reglas de extensión, en [`estructura.md`](estructura.md).

## Fixture pthread

`userland/pthread.c` es el fixture del Bloque 7 (hilos reales y futex
compartido). Es C con glibc: crea dos hilos con `pthread_create` que
incrementan un contador protegido con `pthread_mutex_lock`/`unlock` 10000 veces
cada uno, hace `pthread_join` de ambos y comprueba que el total es 20000
(marcador `pthread: join ok`); después crea un hilo que espera con
`pthread_mutex`/`pthread_cond_wait`, el principal hace `pthread_cond_signal` y
espera el `pthread_join` del hilo (marcador `pthread: cond ok`). Termina con
`pthread: ok` y estado 0; cualquier fallo imprime `pthread: fail <step>` y sale
con 1. No usa rutas locales ni variables de entorno obligatorias. `build.sh`
lo compila con `gcc`/`cc -O2 -pthread` (enlazado dinámico normal, interpreter
`/lib64/ld-linux-x86-64.so.2`, `NEEDED libc.so.6`) solo cuando existe
`cache/rootfs`; lo empaqueta como `usr/bin/pthread` y valida el ELF con
`readelf`. Si no hay compilador imprime `pthread: fixture omitido (sin gcc)` y
el build sigue en verde; si falta `cache/rootfs` avisa
`pthread: fixture omitido (sin cache/rootfs)`. El fixture no necesita
`libpthread.so.0`: glibc 2.34+ incluye pthread en `libc.so.6`.

El smoke que lo ejercita es `qemu/pthread-smoke.py`; su comportamiento está en
[`smokes-arranque-y-shell.md`](smokes-arranque-y-shell.md#hilos-y-pthread).

## Closure dinámica y empaquetado en build.sh

`userland/build.sh` copia la closure dinámica mínima desde `cache/rootfs` del
workspace al initramfs cuando ese directorio existe: `usr/bin/hello-dyn`,
`lib64/ld-linux-x86-64.so.2`, `lib/ld-linux-x86-64.so.2`, `usr/lib/libc.so.6`
y, si existen, `usr/lib/ld-linux-x86-64.so.2` y `usr/lib/libm.so.6`. Desde el
Bloque 4 añade además `usr/bin/bash`, `ls`, `cat`, `grep`, `sort`, `wc`,
`head`, `env`, `id`, `uname`, `echo`, `pwd`, `true`, `false` y `sleep` (solo
los que existan en la cache) y las bibliotecas `libreadline.so.8`,
`libncursesw.so.6`, `libcap.so.2` y `libpcre2-8.so.0`. Conserva symlinks y
modos con `cp -a`, crea los directorios necesarios, informa
`cache rootfs: incluida (N archivos, M de bash/coreutils)` o
`cache rootfs: no encontrada` y nunca copia el rootfs completo (27 MB). Si la
cache trae bash, la verificación del cpio exige `usr/bin/bash` y
`usr/lib/libreadline.so.8`; si falta alguno, avisa de que `bash-smoke.py`
fallará. El cpio resultante incluye esos ficheros para que el kernel pueda
montar el initramfs como `CpioFs` en `/usr`, `/lib` y `/lib64`. El fixture
estático `bin/pty` (desde `userland/pty.rs`) se empaqueta siempre; además
`pty-smoke.py` exige `usr/bin/bash` y la closure de readline/ncursesw. Los
fixtures `bin/job` (`userland/job.rs`) y `bin/ptyjob` (`userland/ptyjob.rs`)
también se empaquetan siempre; `ptyjob-smoke.py` exige `bin/ptyjob` y la misma
closure de bash. `build.sh` verifica `bin/job`, `bin/pty` y `bin/ptyjob` en el
cpio como el resto de fixtures. Desde el
Bloque 7, cuando existen `gcc`/`cc` y `cache/rootfs`, compila
`userland/pthread.c` con `-O2 -pthread` en `build/pthread.elf`, lo copia a
`usr/bin/pthread`, comprueba con `readelf` que es un ELF dinámico con
interpreter `/lib64/ld-linux-x86-64.so.2` y `NEEDED libc.so.6`, y exige
`usr/bin/pthread` en el cpio; si no hay compilador avisa
`pthread: fixture omitido (sin gcc)` sin romper el build.

## Builtin run y tabla de syscalls

El builtin `run` de la shell y la tabla de syscalls que debe soportar el smoke
interactivo están en
[`smokes-arranque-y-shell.md`](smokes-arranque-y-shell.md#builtin-run-y-syscalls-del-smoke-interactivo).

## Fixtures opcionales

Los fixtures opcionales (`busybox`, `pthread.elf`) y su preflight se documentan
en [`../userland/README.md`](../userland/README.md) y en
[`../qemu/README.md`](../qemu/README.md).
