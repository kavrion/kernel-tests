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
| Cliente DHCP | `qemu/dhcp-smoke.py` | Lease del DHCP de QEMU user-mode: `kernel: dhcp lease ip=10.0.2.15 gw=<no vacío> dns=<IPv4 no vacía>` y `nameserver` en `/etc/resolv.conf` si existe. `DHCP_FALLBACK=1` exige `kernel: dhcp fallback static`. | ESP, OVMF, `python3`, `grep`; el puerto/red de QEMU user-mode. |
| Servidor TCP | `qemu/tcp-server-smoke.py` | El guest ejecuta `bind`/`listen`/`accept` bloqueante en `0.0.0.0:45679`; el host entra por `hostfwd 45682->45679`, envía `hello\n` y exige `tcp-server: hello\n`, `tcp-server: ok` y `tcp-server: status=0`. | ESP, OVMF, `python3`, fixture `userland/build/tcp-server.elf` y puerto TCP 45682 libre. |
| `xpm-aur` tier 0 | `qemu/xpm-aur-smoke.py` | Carga el PIE dinámico `xpm-aur 0.1.4` y valida `--version`/`--help`; exige `XPM-AUR-VERSION=0`, `XPM-AUR-HELP=0` y `XPM-AUR-SMOKE-DONE`. El AUR real y los builds en chroot son F6 (ADR-0018). | `bb sh`, `cache/xpm/xpm-aur/bin/xpm-aur` y las bibliotecas de `cache/xpm/xpm-local/lib` o `cache/xpm/bundle/lib`; se omite si falta el fixture. |
| Firmas GPG | `qemu/gpg-smoke.py` | Anillo legacy RSA, payload firmado y copia manipulada; exige `Good signature`, `GPG-GOOD=0`, `GPG-BAD=0` y `GPG-SMOKE-DONE`. | `bb sh`, `gpg` del host, `ldd` y `cache/rootfs/usr/bin/gpg`; sin keyboxd/common.conf. |
| TLS verificado | `qemu/tls-smoke.py` | CA local, CA incorrecta y certificado para `10.0.2.2`; servidor HTTPS en `0.0.0.0:45681` y cliente hermético; exige `TLS-SMOKE=OK`, `TLS-SMOKE-GOOD=0`, `TLS-SMOKE-BAD-CA=0` y `TLS-SMOKE-DONE`. | `bb sh`, `openssl` del host, puerto 45681 libre y cliente de `cache/rootfs` o compilado contra OpenSSL; se omite con motivo si falta. |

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

## Límites conocidos

- `xpm-aur` solo prueba el binario y la ABI; el RPC AUR, `makepkg`, chroot y
  `arch-chroot` siguen en F6.
- GPG no cubre keyboxd/gpg-agent ni anillos modernos.
- TLS usa una CA local y un cliente hermético; el mirror HTTPS real sigue
  pendiente de la red del host.
- DHCP valida un lease y un DNS; no cubre renovación, múltiples servidores ni
  opciones avanzadas.
- El servidor TCP no cubre retransmisión/RTO, ventana dinámica ni `O_NONBLOCK`
  real.
