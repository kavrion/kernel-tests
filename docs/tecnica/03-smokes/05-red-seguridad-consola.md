# 32-37 — Red avanzada, seguridad, `xpm-aur` y consola

Parte de la [documentación técnica](../../tecnica.md) de kernel-tests y del
[catálogo de smokes](../03-smokes.md).

Esta página cubre los smokes que no formaban parte del catálogo técnico
original y que sí están en [`qemu/README.md`](../../../qemu/README.md), en las
guías de dominio y en la matriz. El detalle de ejecución y los mensajes exactos
viven en esas referencias; aquí se fija el contrato técnico y la relación entre
smoke, fixture y variable.

| Smoke | Script | Qué valida | Requisitos |
|---|---|---|---|
| Consola GOP | `qemu/fbcon-smoke.py` | `kernel: fbcon ok`, prompt, `clear` y `echo FBCON_PROBE_12345`; no muestrea píxeles. `FBCON=0` lo omite con código 0. | ESP, OVMF, `bash`, `timeout`, `grep`. |
| Cliente DHCP | `qemu/dhcp-smoke.py` | Lease del DHCP de QEMU user-mode: `kernel: dhcp lease ip=10.0.2.15 gw=<no vacío> dns=<IPv4 no vacía>` y `nameserver <dns>` en `/etc/resolv.conf` si existe. `DHCP_FALLBACK=1` exige `kernel: dhcp fallback static`. El kernel aplica renovación/rebinding T1/T2; el smoke valida el lease inicial. | ESP, OVMF, `python3`, `grep`; el puerto/red de QEMU user-mode; smoke hermético sin Internet ni DNS externo. |
| Servidor TCP | `qemu/tcp-server-smoke.py` | El guest ejecuta `bind`/`listen`/`accept` bloqueante en `0.0.0.0:45679` (`Pending::NetAccept` en el kernel); el host entra por `hostfwd 45682->45679`, envía `hello\n` y exige `tcp-server: hello\n`, `tcp-server: ok` y `tcp-server: status=0`. | ESP, OVMF, `python3`, fixture `userland/build/tcp-server.elf` y puerto TCP 45682 libre. |
| `xpm-aur` tier 0 | `qemu/xpm-aur-smoke.py` | Carga el PIE dinámico `xpm-aur 0.1.4` y valida `--version`/`--help`; exige `XPM-AUR-VERSION=0`, `XPM-AUR-HELP=0` y `XPM-AUR-SMOKE-DONE`. El flujo AUR real se validó en el E2E del instalador online; no hay smoke QEMU AUR dedicado y la integración del helper se prueba en el repo externo `xpm-aur`. | `bb sh`, `cache/xpm/xpm-aur/bin/xpm-aur` y las bibliotecas de `cache/xpm/xpm-local/lib` o `cache/xpm/bundle/lib`; se omite si falta el fixture. |
| Firmas GPG | `qemu/gpg-smoke.py` | Anillo legacy RSA, payload firmado y copia manipulada; exige `Good signature`, `GPG-GOOD=0`, `GPG-BAD=0` y `GPG-SMOKE-DONE`. | `bb sh`, `gpg` del host, `ldd` y `cache/rootfs/usr/bin/gpg`; sin keyboxd/common.conf. |
| TLS verificado | `qemu/tls-smoke.py` | CA local, CA incorrecta y certificado para `10.0.2.2`; servidor HTTPS en `0.0.0.0:45681` y cliente hermético; exige `TLS-SMOKE=OK`, `TLS-SMOKE-GOOD=0`, `TLS-SMOKE-BAD-CA=0` y `TLS-SMOKE-DONE`. | `bb sh`, `openssl` del host, puerto 45681 libre y cliente de `cache/rootfs` o compilado contra OpenSSL; se omite con motivo si falta. |
| Secure Boot | `qemu/secureboot-smoke.py` | Arranca con `OVMF_CODE.secboot.4m.fd` y claves PK/KEK/db desechables (openssl + `virt-fw-vars`) en una copia privada de `OVMF_VARS`; exige rechazo del PE sin firmar (sin banner del kernel, rechazo de firmware), firma y arranque del PE firmado (`sbverify` + prompt/userland) y, con `SB_KBI=1` (por defecto), arranque del KBI firmado con initramfs embebido si existen `build-kbi.sh`, `initramfs.cpio`, `objcopy` y `objdump`; si faltan, omite solo el KBI. `sbverify` debe rechazar el PE sin firmar y aceptar el firmado. | `qemu-system-x86_64`, OVMF Secure Boot, `openssl`, `sbsign`/`sbverify` (`sbsigntools`), `virt-fw-vars` (`virt-firmware` + `python-cryptography`); `objcopy`/`objdump` opcionales para el KBI. Se omiten si faltan (código 0; `SB_STRICT=1` falla con 2). |
| TPM 2.0 (firmware y kernel) | `qemu/tpm-smoke.py` | Arranca con `swtpm` (`tpmdev emulator` + `tpm-crb`) y comprueba: sin regresión de arranque; OVMF expone ACPI `TPM2` con `start_method=7` (CRB) y área de control leída por QMP `pmemsave`; `swtpm` recibe comandos TPM2 (incluido `PCR_Extend`); el kernel emite `kernel: acpi tpm2 ...`, `kernel: tpm2 ready`, `kernel: tpm2 pcr16 extend ok`, publica `/sys/class/tpm/tpm0` (`dev=10:224`, `tpm_version_major=2`) y registra `/dev/tpm0`. | `qemu-system-x86_64`, `swtpm`, OVMF y `python3`; se omite si faltan (código 0; `TPM_STRICT=1` falla con 2). |

## Relación con las guías de dominio

- [`smokes-graficos.md`](../../smokes-graficos.md) cubre la guía de uso de
  `fbcon`, DRM, GPU, compositor e input.
- [`smokes-almacenamiento-y-red.md`](../../smokes-almacenamiento-y-red.md)
  cubre DHCP, UDP/TCP, servidor TCP, `xpm`, `xpm-net`, TLS y GPG desde la
  perspectiva de uso.
- [`smokes-arranque-y-shell.md`](../../smokes-arranque-y-shell.md) cubre la
  shell, busybox y los fixtures que necesitan `bb sh`.
- [`04-matriz-y-variables.md`](../04-matriz-y-variables.md) define las
  variables de omisión (`FBCON`, `DHCP`, `TCPSRV`, etc.), los timeouts y el
  orden de la matriz.

## Secure Boot y TPM

Estado verificado en el laboratorio:

- **Secure Boot positivo y negativo verificado** con OVMF Secure Boot
  (`OVMF_CODE.secboot.4m.fd`), claves PK/KEK/db generadas localmente y una
  `OVMF_VARS` privada: `secureboot-smoke.py` pasa el caso negativo (PE sin
  firmar rechazado por el firmware) y el positivo (PE firmado y, cuando hay
  `build-kbi.sh`/`initramfs.cpio`/`objcopy`/`objdump`, KBI firmado alcanzan el
  banner del kernel y userland). Las herramientas locales
  (`sbsign`/`sbverify`, `virt-fw-vars`, `openssl`) se extraen bajo
  `cache/tools/root` o se localizan con `SB_TOOLS_DIR`.
- **TPM 2.0 firmware/ACPI y driver del kernel verificados**: `tpm-smoke.py`
  con `swtpm` + `tpm-crb` confirma que OVMF publica la tabla ACPI `TPM2` (CRB,
  área de control y logs), que el firmware usa el TPM, y que el kernel parsea
  ACPI `TPM2`, ejecuta `GetCapability`, lee y extiende PCR 16, publica
  `/sys/class/tpm/tpm0` (`dev=10:224`, versión 2) y registra `/dev/tpm0`.

Entorno de los smokes:

- `secureboot-smoke.py`: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `ACCEL` (tcg por
  defecto), `TIMEOUT` (90 s), `NEG_TIMEOUT` (20 s), `SB_TOOLS_DIR`, `SBSIGN`,
  `SBVERIFY`, `VIRT_FW_VARS`, `OPENSSL`, `SB_WORK_DIR` (por defecto `cache/sb`),
  `SB_LOG_DIR` (`cache/sb/logs/`), `SB_KBI` (1/0; 1 por defecto), `SB_KEEP`
  (0/1) y `SB_STRICT` (0/1). Logs en `cache/sb/logs/`
  (`secureboot-unsigned.log`, `secureboot-signed.log`, `secureboot-kbi.log`).
- `tpm-smoke.py`: `OVMF_CODE`, `OVMF_VARS`, `QEMU`, `SWTPM`, `ACCEL` (tcg por
  defecto), `TIMEOUT` (90 s), `TPM_WORK_DIR` (`cache/sb`), `TPM_STATE_DIR`,
  `TPM_LOG_DIR` (`cache/sb/logs/`), `TPM_KEEP` (0/1) y `TPM_STRICT` (0/1).
  Logs en `cache/sb/logs/` (`tpm-boot.log`, `tpm-swtpm.log`, `tpm-acpi.txt`).
- Las claves y `OVMF_VARS` generadas son desechables y viven en el directorio
  de trabajo temporal salvo `SB_KEEP=1`; no hay secretos persistidos en el
  repositorio. Ambos scripts se omiten con código 0 si faltan herramientas o
  firmware (salvo el modo estricto).

## Límites conocidos

- `xpm-aur` tier 0 solo prueba el binario y la ABI; el flujo AUR real se validó
  en el E2E del instalador online (no hay smoke QEMU AUR dedicado) y la
  integración del helper se prueba en `xpm-aur`; `makepkg`, chroot y
  `arch-chroot` quedan fuera de este smoke.
- GPG no cubre keyboxd/gpg-agent ni anillos modernos.
- TLS usa una CA local y un cliente hermético; el mirror HTTPS externo no se
  ejerce en smokes herméticos (sin Internet ni DNS externo).
- DHCP valida el lease inicial y un DNS; el kernel aplica renovación/rebinding
  T1/T2, pero este smoke no los ejercita ni cubre múltiples servidores u
  opciones avanzadas.
- El servidor TCP ejercita un cliente y handshake/echo simples; el kernel cubre
  TCP fiable (retransmisión SYN/datos/FIN, RTO, timers, ventana, keepalive,
  TIME_WAIT), `O_NONBLOCK`/`SOCK_NONBLOCK`/`MSG_DONTWAIT` y
  `listen`/`accept`/`accept4`, sin SACK/SYN cookies/PMTU. La deuda de red es
  IPv6, offloads/VLAN/jumbo/varias colas, NICs más allá de virtio/e1000e/r8169 y
  cobertura incompleta de errores ICMP.
- Secure Boot cubre firmware OVMF y PE/KBI firmados con claves de laboratorio;
  no hay firma de producción, `sbctl`, MOK ni medición PCR en usuario.
- El smoke TPM cubre CRB, ACPI `TPM2`, PCR 16 y `/dev/tpm0`; quedan fuera TIS
  (start method 6), TPM 1.2, `/dev/tpmrm0`, log TCG2/`tpm_event_log`,
  `tpm2-tools`/atestación/sellado y hardware físico.
- `mesa-smoke.py` y `wayland-smoke.py` (ver
  [`06-wayland-mesa.md`](06-wayland-mesa.md)) no están cableados en la matriz
  (se ejecutan a mano) y pasan en el kernel actual con la región alta de 4 GiB,
  `MAX_VMAS = 1024` (evidencia original con 1 GiB), `WAYLAND_SMOKE_SHIM=0` y
  `fsconfig` aplicando las opciones tmpfs; `sandbox-smoke.py` también pasa y no
  está cableado.
