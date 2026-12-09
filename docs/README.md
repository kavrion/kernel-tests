# kernel-tests — documentación

`kernel-tests` reúne las pruebas de integración del sistema completo: arranque
UEFI en QEMU/OVMF, smokes de consola serie, fixtures de userland para el
cargador ELF, la matriz de CI y el boceto de GitHub Actions. No es un crate del
workspace: no se compila con `cargo test -p kernel-tests`; los smokes se
ejecutan con scripts y `python3`.

## Estado

- F0 completo y L0 inicial: arranque en QEMU/OVMF, framebuffer, memoria,
  paging, ACPI/APIC, entrada a ring 3 y shell interactiva.
- Aceptación F1 con ash interactiva de busybox: job control, `statx`, `ls -l`,
  redirecciones, pipes y procfs.
- Señales básicas con `rt_sigaction`/`rt_sigreturn`, `kill` y `Ctrl-C` sobre el
  grupo de primer plano.
- `poll`/`ppoll` con bloqueo real por `Pending` y `epoll_create1`/`epoll_ctl`/
  `epoll_wait` básicos sobre pipes (`poll-smoke.py`).
- Preempción por timer y estado FPU/SSE2 por tarea.
- Región alta de usuario de 64 GiB: fixture `highmem` y smoke `high-smoke.py`
  para `mmap` anónimo, `mprotect`/`munmap`, W^X, `EFAULT` y `SIGSEGV` (se
  ejecutará cuando aterrice la integración de F2).
- Bloque 2 de F2: fixture `filemap` y smoke `filemap-smoke.py` para `mmap`
  file-backed sobre tmpfs (`/hello.txt`) y el `CpioFs` del initramfs
  (`/usr/bin/hello-dyn`), con `EINVAL` para `offset` no alineado y
  `MAP_SHARED|PROT_WRITE`; `build.sh` empaqueta la closure dinámica mínima de
  `cache/rootfs` (`hello-dyn`, `ld-linux`, `libc.so.6`, `libm.so.6`) sin
  copiar el rootfs completo.
- Bloque 3 de F2 (preparado, pendiente del loader): builtin `dyn` y smoke
  `dyn-smoke.py` para `/usr/bin/hello-dyn` (`ET_DYN` con `PT_INTERP` a
  `ld.so`), con preflight del `initramfs.cpio` y mensajes claros si falta la
  closure dinámica; se ejecuta con `DYN=1` en la matriz y falla contra un
  kernel sin `PT_INTERP`/auxv/`ld.so`.
- Bloque 4 de F2 (preparado, pendiente de la integración): builtin `bash`,
  closure de bash/coreutils en `build.sh` (`bash`, coreutils seleccionados,
  readline, ncursesw, libcap y libpcre2) y smoke `bash-smoke.py` que exige
  `bash-ok`, `pipe-ok` y `bash: status=0`; se ejecuta con `BASH=1` en la
  matriz y falla contra un kernel sin loader dinámico.
- Bloque 6 de F2 (preparado, pendiente de la integración): fixture `pty`
  (`/dev/ptmx`, `TIOCSPTLCK`/`TIOCGPTN`/`TIOCSCTTY`, `/dev/pts/<N>` y
  `bash -i`) y smoke `pty-smoke.py` que exige `pty-ok`, `pty: ok` y
  `pty: status=0`; se ejecuta con `PTY=1` en la matriz y falla con
  `pty: fail open-master`/`open-slave`/`ptnum` contra un kernel sin PTY.
- Bloque 7 de F2 (preparado, pendiente de la integración): fixture C
  `pthread.c` (create/join, mutex y variable de condición) compilado con
  `gcc -O2 -pthread` y empaquetado como `usr/bin/pthread`, builtin `pthread` y
  smoke `pthread-smoke.py` que exige `pthread: join ok`, `pthread: cond ok`,
  `pthread: ok` y `pthread: status=0`; se ejecuta con `PTHREAD=1` en la matriz,
  se omite con aviso si el fixture no se pudo compilar y falla con
  `pthread: fail <step>` contra un kernel sin `CLONE_THREAD`/futex.
- Smoke legacy de virtio-blk (`disable-modern=on`) y virtio-rng.
- F3: smoke ext4 read-only sobre virtio-blk con una imagen real de 16 MiB
  creada con `mkfs.ext4 -d` (`/mnt`, `hello.txt`, `subdir`), smoke MBR/GPT de
  la primera partición con dos imágenes de 32 MiB y `mkfs.ext4 -E offset`
  (preparado para el bloque extra de F3 y activo en la matriz con
  `PARTITION=1`), y smoke overlay `/overlay` con copy-up y whiteout (necesita
  busybox para `bb sh`).
- Fixtures `userland/` sin libc y initramfs `newc`; busybox es un fixture
  opcional no versionado.

Las limitaciones conocidas (SIGCHLD mínimo, sin `SIGTSTP`/`stop`/`cont`, procfs
estática, sin XSAVE/AVX, ext4 solo lectura sin journal/page cache, overlay sin
xattrs/opaque/rename, kernel sin `CLONE_THREAD`/futex compartido todavía) están
en `tecnica.md` y en el README del repo.

## Índice

| Documento | Qué contiene |
|---|---|
| [`../README.md`](../README.md) | Uso rápido, estado detallado, variables de entorno y comandos de cada smoke. |
| [`tecnica.md`](tecnica.md) | Pirámide de pruebas, QEMU/OVMF, cobertura ABI, gráficos, CI y puertas de release. |
| [`estructura.md`](estructura.md) | Árbol del repo, responsabilidad de cada archivo, dónde añadir smokes/fixtures y qué no debe entrar. |
| [`../qemu/README.md`](../qemu/README.md) | Requisitos de QEMU/OVMF y comportamiento de cada smoke. |
| [`../userland/README.md`](../userland/README.md) | Fixtures de usuario, layout ELF, ABI de syscalls, `build.sh` y stack inicial SysV. |
| [`../ci/README.md`](../ci/README.md) | Matriz F0/L0, requisitos, logs, líneas serie y workflow de GitHub Actions. |

## Por dónde empezar

1. Desde la raíz del workspace, prepara el entorno y la imagen:

   ```bash
   source scripts/env.sh
   cargo xtask image
   ```

2. Ejecuta la matriz de humo sin screenshot:

   ```bash
   SCREENSHOT=0 bash repos/kernel-tests/qemu/matrix-smoke.sh
   ```

   La matriz arranca TCG, añade KVM si `/dev/kvm` está disponible y ejecuta los
   smokes virtio, ext4, partition, overlay, interactivo, ash, signal, poll,
   preempt, fpu, high, filemap, dyn, bash, pty y pthread.

3. Si un paso falla, revisa el log serie de la matriz en
   `target/kernel-tests/` y el README de `qemu/`. Cada smoke imprime las últimas
   40 líneas de consola al fallar.

4. Para añadir un smoke o un fixture nuevo, consulta `estructura.md` antes de
   tocar `matrix-smoke.sh`, `ci/` o `userland/build.sh`.

## Convenciones

- Documentación en español; código, identificadores y comentarios técnicos en
  inglés.
- Los tests son herméticos: no se descarga nada durante el smoke; busybox es un
  fixture local opcional.
- Un fallo debe dejar log y, cuando aplique, screenshot reproducible.
- Los scripts de `qemu/` usan solo la biblioteca estándar de Python y bash; los
  smokes de consola reutilizan el driver de `interactive-smoke.py` mediante
  `importlib`, sin `pexpect`.
- Los artefactos (`userland/build/`, `__pycache__/`, logs, `target/`) no se
  versionan.
