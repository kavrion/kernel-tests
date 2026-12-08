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
- Smoke legacy de virtio-blk (`disable-modern=on`) y virtio-rng.
- F3: smoke ext4 read-only sobre virtio-blk con una imagen real de 16 MiB
  creada con `mkfs.ext4 -d` (`/mnt`, `hello.txt`, `subdir`) y smoke overlay
  `/overlay` con copy-up y whiteout (necesita busybox para `bb sh`).
- Fixtures `userland/` sin libc y initramfs `newc`; busybox es un fixture
  opcional no versionado.

Las limitaciones conocidas (SIGCHLD mínimo, sin `SIGTSTP`/`stop`/`cont`, procfs
estática, sin XSAVE/AVX, ext4 solo lectura sin journal/page cache, overlay sin
xattrs/opaque/rename) están en `tecnica.md` y en el README del repo.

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
   smokes virtio, ext4, overlay, interactivo, ash, signal, poll, preempt, fpu
   y high.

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
