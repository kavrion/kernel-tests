# Operación y reglas

Reglas de los tests, recuento de tests de host y enlaces de CI. El mapa de
código y las reglas de extensión están en [`estructura.md`](estructura.md); la
matriz F0/L0 y el workflow, en [`../ci/README.md`](../ci/README.md).

## Reglas

- Tests herméticos: sin red externa salvo el job explícito de pacman. Los
  smokes `net`, `tcp`, `e1000e` y `xpm-net` usan la red user-mode local de
  QEMU y puertos del host.
- Cada fallo deja log y (si aplica) screenshot.
- Un test que no se puede reproducir no cuenta.
- La matriz completa corre en nightly; el smoke test, en cada PR.

## Tests de host

El workspace suma 1790 tests de host (503 en `kernel`; `kernel-tests` no tiene
tests de host propios): las pruebas de este repo son los smokes y la matriz.

## CI

La matriz F0/L0, los requisitos de OVMF/QEMU, las líneas serie esperadas y el
workflow de CI están documentados en `ci/README.md`; el boceto ejecutable es
`ci/github-actions.yml`.
