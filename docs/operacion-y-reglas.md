# Operación y reglas

Reglas de los tests, recuento de tests de host y validación local. El mapa de
código y las reglas de extensión están en [`estructura.md`](estructura.md); la
matriz F0/L0 y sus criterios, en [`../ci/README.md`](../ci/README.md).

## Reglas

- Tests herméticos: sin red externa salvo el job explícito de pacman. Los
  smokes de red (`dhcp`, `net`, `tcp`, `e1000e`, `tcp-server`, `xpm-net` y
  `tls`) usan la red user-mode local de QEMU y puertos del host; no salen a
  Internet ni usan DNS externo.
- Cada fallo deja log y (si aplica) screenshot.
- Un test que no se puede reproducir no cuenta.
- No hay CI remoto: todo se ejecuta en local. La matriz completa se ejecuta en
  local antes de release y el subconjunto de humo, en la validación de cada
  cambio. Si se conserva algún workflow, queda limitado a `workflow_dispatch`
  manual y no se usa como gate ni dependencia.

## Tests de host

El workspace ejecuta su suite con `cargo test --workspace --offline`; en la
validación local del 2026-12-20 también pasaron `cargo fmt --check`, clippy
host+UEFI, `scripts/ci-release-matrix.sh` (16 PASS / 0 FAIL / 7 SKIP), los
tests de `kernel-packaging` (`bash repos/kernel-packaging/tests/run.sh`, 252
checks) y los de `mkxiso` (785 tests); la integración del helper AUR se prueba
en el repo externo `xpm-aur`. `kernel-tests` no tiene tests de host propios:
las pruebas de este repo son los smokes y la matriz. El recuento de tests del
workspace cambia con cada bloque y no es un contrato de este repo.

## Validación local

La matriz F0/L0, los requisitos de OVMF/QEMU, las líneas serie esperadas y los
criterios están documentados en `ci/README.md`. La validación local de
referencia es del 2026-12-20 (matriz 16 PASS / 0 FAIL / 7 SKIP, ISO online
reproducible bit a bit y E2E de instalación `core`/`full`+Hyprland); el detalle
histórico de la validación offline del 2026-12-17 está en `docs/README.md` §2.
`ci/github-actions.yml` es un boceto histórico no activo; no hay CI remoto ni
runners hospedados.
