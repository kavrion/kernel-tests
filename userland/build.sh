#!/usr/bin/env bash
# build.sh — compila hello/shell/echo/spin/fpu/sig/polltest/highmem/filemap/pty
# y genera build/initramfs.cpio.
#
# Uso:
#   bash build.sh          # o ./build.sh
#
# Salidas:
#   build/hello.elf        ELF estático x86_64 con entry en 0x400000
#   build/shell.elf        ELF estático x86_64 con entry en 0x400000
#   build/echo.elf         ELF estático x86_64 con entry en 0x400000
#   build/spin.elf         ELF estático x86_64 con entry en 0x400000
#   build/fpu.elf          ELF estático x86_64 con entry en 0x400000
#   build/sig.elf          ELF estático x86_64 con entry en 0x400000
#   build/polltest.elf     ELF estático x86_64 con entry en 0x400000
#   build/highmem.elf      ELF estático x86_64 con entry en 0x400000
#   build/filemap.elf      ELF estático x86_64 con entry en 0x400000
#   build/pty.elf          ELF estático x86_64 con entry en 0x400000
#   build/initramfs.cpio   archivo newc con init, bin/echo, bin/spin, bin/fpu,
#                          bin/sig, bin/polltest, bin/highmem, bin/filemap y
#                          bin/pty
#                          (y bin/busybox más los symlinks bin/<applet> ->
#                          busybox si existe build/busybox; y la closure
#                          dinámica mínima de cache/rootfs, si existe)
#
# La closure dinámica copia solo usr/bin/hello-dyn, lib64/ y lib/
# ld-linux-x86-64.so.2, usr/lib/libc.so.6, los binarios de bash/coreutils de
# usr/bin y sus bibliotecas (libreadline, libncursesw, libcap, libpcre2-8)
# cuando existen. Nunca copia cache/rootfs entero.
set -euo pipefail

# --- Toolchain ---------------------------------------------------------------
# Preferimos el entorno del kernel si existe; si no, el rustup del usuario;
# en último término, el rustc del PATH.
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$script_dir"
workspace_root="$(cd -- "$script_dir/../../.." && pwd)"
if [[ -f "$workspace_root/scripts/env.sh" ]]; then
    # shellcheck disable=SC1091
    source "$workspace_root/scripts/env.sh"
else
    export PATH="$HOME/.cargo/bin:$PATH"
fi

if [[ -x "$HOME/.cargo/bin/rustc" ]]; then
    RUSTC="$HOME/.cargo/bin/rustc"
else
    RUSTC="$(command -v rustc || true)"
    if [[ -z "$RUSTC" ]]; then
        echo "error: no se encontró rustc" >&2
        exit 1
    fi
fi
# rustup resuelve rust-toolchain.toml (si existe) a partir del cwd.

SYSROOT="$("$RUSTC" --print sysroot)"
RUST_LLD="$SYSROOT/lib/rustlib/x86_64-unknown-linux-gnu/bin/rust-lld"
if [[ ! -x "$RUST_LLD" ]]; then
    # El host puede llamarse distinto; se busca el primer rust-lld disponible.
    RUST_LLD="$(find "$SYSROOT/lib/rustlib" -path '*/bin/rust-lld' -type f -perm -u+x 2>/dev/null | head -n1 || true)"
fi

echo "== toolchain =="
echo "rustc:      $RUSTC"
echo "version:    $("$RUSTC" --version)"
echo "sysroot:    $SYSROOT"
if [[ -n "$RUST_LLD" && -x "$RUST_LLD" ]]; then
    echo "linker:     $RUST_LLD"
    LINKER_ARG=(-C "linker=$RUST_LLD")
else
    echo "linker:     driver por defecto de rustc (cc/ld)"
    LINKER_ARG=()
fi

# --- Compilación -------------------------------------------------------------
mkdir -p build
rm -f build/hello.elf build/shell.elf build/echo.elf build/spin.elf build/fpu.elf build/sig.elf build/polltest.elf build/highmem.elf build/filemap.elf build/pty.elf build/initramfs.cpio

echo
echo "== rustc =="
set -x
for program in hello shell echo spin fpu sig polltest highmem filemap pty; do
    "$RUSTC" \
        --edition 2024 \
        --target x86_64-unknown-none \
        -C panic=abort \
        -C relocation-model=static \
        -C strip=symbols \
        "${LINKER_ARG[@]}" \
        -C link-arg=-nostdlib \
        -C link-arg=-Tuser.ld \
        -C link-arg=--build-id=none \
        -o "build/$program.elf" \
        "$program.rs"
done
set +x

# --- Initramfs ---------------------------------------------------------------
# init at the root; echo, spin, fpu, sig, polltest, highmem, filemap and pty
# under bin/ (newc, no "./" prefix).
rm -rf build/initramfs-root
mkdir -p build/initramfs-root/bin
cp build/shell.elf build/initramfs-root/init
chmod 0755 build/initramfs-root/init
cp build/echo.elf build/initramfs-root/bin/echo
chmod 0755 build/initramfs-root/bin/echo
cp build/spin.elf build/initramfs-root/bin/spin
chmod 0755 build/initramfs-root/bin/spin
cp build/fpu.elf build/initramfs-root/bin/fpu
chmod 0755 build/initramfs-root/bin/fpu
cp build/sig.elf build/initramfs-root/bin/sig
chmod 0755 build/initramfs-root/bin/sig
cp build/polltest.elf build/initramfs-root/bin/polltest
chmod 0755 build/initramfs-root/bin/polltest
cp build/highmem.elf build/initramfs-root/bin/highmem
chmod 0755 build/initramfs-root/bin/highmem
cp build/filemap.elf build/initramfs-root/bin/filemap
chmod 0755 build/initramfs-root/bin/filemap
cp build/pty.elf build/initramfs-root/bin/pty
chmod 0755 build/initramfs-root/bin/pty

# Optional dynamic closure: when cache/rootfs exists in the workspace, copy
# only the files hello-dyn needs so the kernel can mount the initramfs as
# CpioFs on /usr, /lib and /lib64. The full rootfs (~27 MB) is never copied.
# cp -a preserves symlinks and modes; the optional entries are skipped.
cache_included=0
cache_rootfs="$workspace_root/cache/rootfs"
cache_count=0
cache_bash_count=0
if [[ -d "$cache_rootfs" ]]; then
    cache_required=(
        usr/bin/hello-dyn
        lib64/ld-linux-x86-64.so.2
        lib/ld-linux-x86-64.so.2
        usr/lib/libc.so.6
    )
    cache_optional=(
        usr/lib/ld-linux-x86-64.so.2
        usr/lib/libm.so.6
    )
    # Bloque 4: bash y coreutils dinámicos de Arch. Solo se copian los que
    # existan en la cache; libc/libm ya vienen en las listas anteriores.
    cache_bash_bins=(
        usr/bin/bash
        usr/bin/ls
        usr/bin/cat
        usr/bin/grep
        usr/bin/sort
        usr/bin/wc
        usr/bin/head
        usr/bin/env
        usr/bin/id
        usr/bin/uname
        usr/bin/echo
        usr/bin/pwd
        usr/bin/true
        usr/bin/false
        usr/bin/sleep
    )
    cache_bash_libs=(
        usr/lib/libreadline.so.8
        usr/lib/libncursesw.so.6
        usr/lib/libcap.so.2
        usr/lib/libpcre2-8.so.0
    )

    # Copy one cache entry preserving symlinks and modes. Returns 1 when the
    # optional entry does not exist so the caller can skip it.
    copy_cache_entry() {
        local relative="$1"
        if [[ ! -e "$cache_rootfs/$relative" ]]; then
            return 1
        fi
        mkdir -p "build/initramfs-root/$(dirname -- "$relative")"
        cp -a "$cache_rootfs/$relative" "build/initramfs-root/$relative"
        cache_count=$((cache_count + 1))
        return 0
    }

    for relative in "${cache_required[@]}"; do
        if [[ ! -e "$cache_rootfs/$relative" ]]; then
            echo "error: cache rootfs sin '$relative'" >&2
            exit 1
        fi
        copy_cache_entry "$relative"
    done
    for relative in "${cache_optional[@]}"; do
        copy_cache_entry "$relative" || true
    done
    for relative in "${cache_bash_bins[@]}" "${cache_bash_libs[@]}"; do
        if copy_cache_entry "$relative"; then
            cache_bash_count=$((cache_bash_count + 1))
        fi
    done
    cache_included=1
    echo
    echo "cache rootfs: incluida ($cache_count archivos, $cache_bash_count de bash/coreutils)"
    if [[ ! -e build/initramfs-root/usr/bin/bash ]]; then
        echo "aviso: cache rootfs sin usr/bin/bash; bash-smoke.py fallará" >&2
    fi
    if [[ ! -e build/initramfs-root/usr/lib/libreadline.so.8 ]]; then
        echo "aviso: cache rootfs sin usr/lib/libreadline.so.8; bash-smoke.py fallará" >&2
    fi
else
    echo
    echo "cache rootfs: no encontrada"
fi

# Optional fixture: a static busybox dropped in build/ is packaged as
# /bin/busybox. The source binary stays untracked (build/ is ignored); the
# initramfs is still valid without it.
#
# Every applet is also installed as a relative symlink to busybox so ash (which
# has no standalone-applet support in this build) can find `ls`, `cat`, etc.
# through the default PATH.
busybox_included=0
APPLETS=(ls cat sh pwd true false mkdir rmdir rm mv cp ln sleep mount umount
    ps kill grep sed wc head tail sort uniq env id df du find tar gzip)
if [[ -f build/busybox ]]; then
    cp build/busybox build/initramfs-root/bin/busybox
    chmod 0755 build/initramfs-root/bin/busybox
    (cd build/initramfs-root && for applet in "${APPLETS[@]}"; do
        ln -sfn busybox "bin/$applet"
    done)
    busybox_included=1
    echo
    echo "busybox: build/busybox -> bin/busybox"
    echo "busybox applets: ${#APPLETS[@]} symlinks bin/<applet> -> busybox"
else
    echo
    echo "busybox: build/busybox no existe; initramfs sin busybox ni symlinks de applets"
fi

echo
echo "== cpio =="
if command -v bsdcpio >/dev/null 2>&1; then
    (cd build/initramfs-root && find . -mindepth 1 -printf "%P\0" \
        | bsdcpio -o --format newc --quiet --null > ../initramfs.cpio)
elif command -v cpio >/dev/null 2>&1; then
    (cd build/initramfs-root && find . -mindepth 1 -printf "%P\0" \
        | cpio -o -H newc --quiet -0 > ../initramfs.cpio)
else
    echo "error: se requiere bsdcpio o cpio" >&2
    exit 1
fi

if [[ ! -s build/initramfs.cpio ]]; then
    echo "error: build/initramfs.cpio vacío o no creado" >&2
    exit 1
fi

# --- Verificación ------------------------------------------------------------
echo
echo "== verificación =="

CPIO_FILE="build/initramfs.cpio"
ELF_FILES=(build/hello.elf build/shell.elf build/echo.elf build/spin.elf build/fpu.elf build/sig.elf build/polltest.elf build/highmem.elf build/filemap.elf build/pty.elf)

if command -v file >/dev/null 2>&1; then
    file "${ELF_FILES[@]}"
    file "$CPIO_FILE"
fi

if command -v readelf >/dev/null 2>&1; then
    for elf in "${ELF_FILES[@]}"; do
        echo
        readelf -h "$elf" | sed -n '/Class:/p;/OS\/ABI:/p;/Type:/p;/Machine:/p;/Entry point/p;/program headers/p;/section headers/p'
        echo
        readelf -l "$elf"
    done
fi

# Sanidad: entry == 0x400000 en todos los programas.
if command -v readelf >/dev/null 2>&1; then
    for elf in "${ELF_FILES[@]}"; do
        ENTRY="$(readelf -h "$elf" | sed -n 's/^ *Entry point address: *//p')"
        if [[ "$ENTRY" != "0x400000" ]]; then
            echo "error: $elf: entry point inesperado: '$ENTRY' (se esperaba 0x400000)" >&2
            exit 1
        fi
        echo "entry point OK ($elf): $ENTRY"

        # Sanidad del layout esperado: R-X en 0x400000.
        if ! readelf -lW "$elf" | grep -q 'LOAD.*0x0000000000400000.*R E'; then
            echo "error: $elf: falta el segmento R-X en 0x400000" >&2
            exit 1
        fi
    done

    # hello.elf además valida el segmento RW con .bss NOBITS.
    ELF_FILE="build/hello.elf"
    if ! readelf -SW "$ELF_FILE" | grep -q '\.bss[[:space:]]*NOBITS'; then
        echo "error: .bss no es NOBITS" >&2
        exit 1
    fi
    echo "segmentos OK: R-X 0x400000 en todos + .bss NOBITS en $ELF_FILE"
fi

# Sanidad: el initramfs contiene init, bin, bin/echo, bin/spin, bin/fpu,
# bin/sig, bin/polltest, bin/highmem, bin/filemap y bin/pty (y bin/busybox más los
# symlinks de applets si se copió; y usr/bin/hello-dyn + usr/lib/libc.so.6
# cuando cache/rootfs está presente, más usr/bin/bash y
# usr/lib/libreadline.so.8 si la cache los trae).
CPIO_ENTRIES=""
CPIO_VERBOSE=""
if command -v bsdcpio >/dev/null 2>&1; then
    CPIO_ENTRIES="$(bsdcpio -it --quiet < "$CPIO_FILE")"
    CPIO_VERBOSE="$(bsdcpio -itv --quiet < "$CPIO_FILE")"
elif command -v cpio >/dev/null 2>&1; then
    CPIO_ENTRIES="$(cpio -it --quiet < "$CPIO_FILE")"
    CPIO_VERBOSE="$(cpio -itv --quiet < "$CPIO_FILE")"
fi

if [[ -z "$CPIO_ENTRIES" ]]; then
    echo "error: no se pudo listar $CPIO_FILE" >&2
    exit 1
fi

echo
echo "contenido del initramfs:"
printf '%s\n' "$CPIO_ENTRIES"

required_entries=(init bin bin/echo bin/spin bin/fpu bin/sig bin/polltest bin/highmem bin/filemap bin/pty)
if [[ "$busybox_included" == "1" ]]; then
    required_entries+=(bin/busybox)
fi
if [[ "$cache_included" == "1" ]]; then
    required_entries+=(usr/bin/hello-dyn usr/lib/libc.so.6)
    # Bloque 4: si la cache trae bash, el cpio debe llevar bash y readline.
    if [[ -e "$cache_rootfs/usr/bin/bash" ]]; then
        required_entries+=(usr/bin/bash)
    fi
    if [[ -e "$cache_rootfs/usr/lib/libreadline.so.8" ]]; then
        required_entries+=(usr/lib/libreadline.so.8)
    fi
fi

for entry in "${required_entries[@]}"; do
    if ! grep -qxF -- "$entry" <<<"$CPIO_ENTRIES"; then
        echo "error: falta '$entry' en $CPIO_FILE" >&2
        exit 1
    fi
    echo "cpio entry OK: $entry"
done

# Los applets deben aparecer como symlinks relativos a busybox en el cpio
# (`bsdcpio -itv` los muestra como `bin/ls -> busybox`), no como copias.
if [[ "$busybox_included" == "1" ]]; then
    for applet in "${APPLETS[@]}"; do
        if ! grep -qxF -- "bin/$applet" <<<"$CPIO_ENTRIES"; then
            echo "error: falta 'bin/$applet' en $CPIO_FILE" >&2
            exit 1
        fi
        if ! grep -qF -- "bin/$applet -> busybox" <<<"$CPIO_VERBOSE"; then
            echo "error: 'bin/$applet' no es un symlink a busybox en $CPIO_FILE" >&2
            echo "  bsdcpio -itv no muestra 'bin/$applet -> busybox'" >&2
            exit 1
        fi
    done
    echo "cpio symlink OK: bin/ls -> busybox"
    echo "cpio symlink OK: bin/sh -> busybox"
fi

echo
echo "== tamaños =="
ls -l "${ELF_FILES[@]}" "$CPIO_FILE"
if [[ "$busybox_included" == "1" ]]; then
    ls -l build/initramfs-root/bin/busybox
fi
if [[ "$cache_included" == "1" ]]; then
    for extra in usr/bin/hello-dyn usr/lib/libc.so.6 usr/bin/bash \
        usr/lib/libreadline.so.8 usr/lib/libncursesw.so.6 \
        usr/lib/libcap.so.2 usr/lib/libpcre2-8.so.0; do
        if [[ -e "build/initramfs-root/$extra" ]]; then
            ls -l "build/initramfs-root/$extra"
        fi
    done
fi
for elf in "${ELF_FILES[@]}"; do
    printf '%-20s %s bytes\n' "$elf" "$(stat -c %s "$elf")"
done
printf '%-20s %s bytes\n' "$CPIO_FILE" "$(stat -c %s "$CPIO_FILE")"

echo
echo "OK: build/hello.elf, build/shell.elf, build/echo.elf, build/spin.elf, build/fpu.elf, build/sig.elf, build/polltest.elf, build/highmem.elf, build/filemap.elf, build/pty.elf y build/initramfs.cpio generados"
