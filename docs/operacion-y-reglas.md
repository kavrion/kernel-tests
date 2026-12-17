# Operación y reglas

Reglas de los tests, recuento de tests de host y validación local. El mapa de
código y las reglas de extensión están en [`estructura.md`](estructura.md); la
matriz F0/L0 y sus criterios, en [`../ci/README.md`](../ci/README.md).

## Reglas

- Tests herméticos: sin red externa salvo el job explícito de pacman. Los
  smokes `net`, `tcp`, `e1000e` y `xpm-net` usan la red user-mode local de
  QEMU y puertos del host.
- Cada fallo deja log y (si aplica) screenshot.
- Un test que no se puede reproducir no cuenta.
- No hay CI remoto: todo se ejecuta en local. La matriz completa se ejecuta en
  local antes de release y el subconjunto de humo, en la validación de cada
  cambio. Si se conserva algún workflow, queda limitado a `workflow_dispatch`
  manual y no se usa como gate ni dependencia.

## Tests de host

El workspace ejecuta su suite con `cargo test --workspace --offline`; en la
última validación local de esta oleada también están verdes `cargo fmt --check`,
clippy host+UEFI y los tests de `kernel-packaging`
(`bash repos/kernel-packaging/tests/run.sh`). `kernel-tests` no tiene tests de
host propios: las pruebas de este repo son los smokes y la matriz. El recuento
de tests del workspace cambia con cada bloque y no es un contrato de este repo.

## Validación local

La matriz F0/L0, los requisitos de OVMF/QEMU, las líneas serie esperadas y los
criterios están documentados en `ci/README.md`. `ci/github-actions.yml` es un
boceto histórico no activo; no hay CI remoto ni runners hospedados.
