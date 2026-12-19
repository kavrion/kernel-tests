#!/usr/bin/env bash
# build.sh — compila hello/shell/echo/spin/fpu/sig/polltest/highmem/filemap/job/
# pty/ptyjob/fsat/xattrflock/mknod/ext4rw/net/tcp/tcp-server/drm/input/compositor
# y pthread (C), y genera build/initramfs.cpio.
#
# El fixture compositor enlaza el rlib real de kernel-gfx para
# x86_64-unknown-none (cargo build -p kernel-gfx --target x86_64-unknown-none
# --release --offline). Si cargo o el rlib no están disponibles, el fixture se
# omite con un aviso documentado; el resto del initramfs sigue siendo válido.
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
#   build/job.elf          ELF estático x86_64 con entry en 0x400000
#   build/pty.elf          ELF estático x86_64 con entry en 0x400000
#   build/ptyjob.elf       ELF estático x86_64 con entry en 0x400000
#   build/ext4rw.elf       ELF estático x86_64 con entry en 0x400000
#   build/drm.elf          ELF estático x86_64 con entry en 0x400000
#   build/input.elf        ELF estático x86_64 con entry en 0x400000
#   build/compositor.elf   ELF estático con kernel-gfx (F4.3), si hay rlib
#   build/pthread.elf      ELF dinámico glibc (gcc -O2 -pthread), si hay
#                          gcc/cc y cache/rootfs; interpreter
#                          /lib64/ld-linux-x86-64.so.2
#   build/initramfs.cpio   archivo newc con init, bin/echo, bin/spin, bin/fpu,
#                          bin/sig, bin/polltest, bin/highmem, bin/filemap, bin/job,
#                          bin/pty, bin/ptyjob, bin/ext4rw, bin/tcp-server,
#                          bin/drm, bin/input, bin/compositor (si se compiló)
#                          y usr/bin/pthread
#                          (y bin/busybox más los symlinks bin/<applet> ->
#                          busybox si existe build/busybox; y la closure
#                          dinámica mínima de cache/rootfs, si existe)
#
# La closure dinámica copia solo usr/bin/hello-dyn, lib64/ y lib/
# ld-linux-x86-64.so.2, usr/lib/libc.so.6, los binarios de bash/coreutils de
# usr/bin y sus bibliotecas (libreadline, libncursesw, libcap, libpcre2-8)
# cuando existen. Nunca copia cache/rootfs entero. El fixture pthread usa
# gcc/cc y la libc de cache/rootfs; si falta el compilador o la cache se omite
# con un aviso y el cpio sigue siendo válido.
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

# --- kernel-gfx rlib ---------------------------------------------------------
# El compositor de usuario no reimplementa la librería: enlaza el mismo rlib
# no_std que usan el kernel y los tests de host. El perfil release del
# workspace compila sin std para x86_64-unknown-none.
compositor_included=0
kernel_gfx_rlib="$workspace_root/target/x86_64-unknown-none/release/libkernel_gfx.rlib"
kernel_gfx_deps="$workspace_root/target/x86_64-unknown-none/release/deps"
CARGO_BIN="${CARGO:-}"
if [[ -z "$CARGO_BIN" ]]; then
    if [[ -x "$HOME/.cargo/bin/cargo" ]]; then
        CARGO_BIN="$HOME/.cargo/bin/cargo"
    else
        CARGO_BIN="$(command -v cargo || true)"
    fi
fi
echo
echo "== kernel-gfx (rlib no_std) =="
if [[ -z "$CARGO_BIN" ]]; then
    echo "aviso: cargo no encontrado; compositor omitido" >&2
elif (cd "$workspace_root" && "$CARGO_BIN" build -p kernel-gfx --target x86_64-unknown-none --release --offline); then
    if [[ -f "$kernel_gfx_rlib" ]]; then
        compositor_included=1
        echo "kernel-gfx: $kernel_gfx_rlib"
    else
        echo "aviso: cargo terminó pero falta $kernel_gfx_rlib; compositor omitido" >&2
    fi
else
    echo "aviso: no se pudo compilar kernel-gfx; compositor omitido" >&2
fi

# --- Compilación -------------------------------------------------------------
mkdir -p build
rm -f build/hello.elf build/shell.elf build/echo.elf build/spin.elf build/fpu.elf build/sig.elf build/polltest.elf build/highmem.elf build/filemap.elf build/job.elf build/pty.elf build/ptyjob.elf build/fsat.elf build/xattrflock.elf build/mknod.elf build/sandbox.elf build/ext4rw.elf build/net.elf build/tcp.elf build/tcp-server.elf build/drm.elf build/input.elf build/compositor.elf build/pthread.elf build/initramfs.cpio

echo
echo "== rustc =="
set -x
for program in hello shell echo spin fpu sig polltest highmem filemap job pty ptyjob fsat xattrflock mknod sandbox ext4rw net tcp tcp-server drm input; do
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

if [[ "$compositor_included" == "1" ]]; then
    echo
    echo "== compositor (kernel-gfx) =="
    set -x
    "$RUSTC" \
        --edition 2024 \
        --target x86_64-unknown-none \
        -C panic=abort \
        -C relocation-model=static \
        -C code-model=large \
        -C strip=symbols \
        "${LINKER_ARG[@]}" \
        -C link-arg=-nostdlib \
        -C link-arg=-Tuser-compositor.ld \
        -C link-arg=--build-id=none \
        -L "dependency=$kernel_gfx_deps" \
        --extern "kernel_gfx=$kernel_gfx_rlib" \
        -o build/compositor.elf \
        compositor.rs
    set +x
else
    echo
    echo "compositor: fixture omitido (kernel-gfx rlib no disponible)"
fi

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
cp build/job.elf build/initramfs-root/bin/job
chmod 0755 build/initramfs-root/bin/job
cp build/pty.elf build/initramfs-root/bin/pty
chmod 0755 build/initramfs-root/bin/pty
cp build/ptyjob.elf build/initramfs-root/bin/ptyjob
chmod 0755 build/initramfs-root/bin/ptyjob
cp build/fsat.elf build/initramfs-root/bin/fsat
chmod 0755 build/initramfs-root/bin/fsat
cp build/xattrflock.elf build/initramfs-root/bin/xattrflock
chmod 0755 build/initramfs-root/bin/xattrflock
cp build/mknod.elf build/initramfs-root/bin/mknod
chmod 0755 build/initramfs-root/bin/mknod
cp build/sandbox.elf build/initramfs-root/bin/sandbox
chmod 0755 build/initramfs-root/bin/sandbox
mkdir -p build/initramfs-root/usr/bin
cp build/sandbox.elf build/initramfs-root/usr/bin/sandbox
chmod 0755 build/initramfs-root/usr/bin/sandbox
cp build/ext4rw.elf build/initramfs-root/bin/ext4rw
chmod 0755 build/initramfs-root/bin/ext4rw
cp build/net.elf build/initramfs-root/bin/net
chmod 0755 build/initramfs-root/bin/net
cp build/tcp.elf build/initramfs-root/bin/tcp
chmod 0755 build/initramfs-root/bin/tcp
cp build/tcp-server.elf build/initramfs-root/bin/tcp-server
chmod 0755 build/initramfs-root/bin/tcp-server
cp build/drm.elf build/initramfs-root/bin/drm
chmod 0755 build/initramfs-root/bin/drm
cp build/input.elf build/initramfs-root/bin/input
chmod 0755 build/initramfs-root/bin/input
if [[ "$compositor_included" == "1" ]]; then
    cp build/compositor.elf build/initramfs-root/bin/compositor
    chmod 0755 build/initramfs-root/bin/compositor
fi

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
        usr/lib/libcrypt.so.2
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

# Optional pthread fixture: glibc pthreads need the host gcc/cc and the libc
# closure from cache/rootfs (both are glibc 2.44 on this host). The binary is
# linked dynamically against libc with the normal interpreter
# /lib64/ld-linux-x86-64.so.2, so only the executable is added to the image;
# libc and ld.so are already in the closure. Without a compiler the build
# stays green and the PTHREAD smoke is skipped.
pthread_included=0
pthread_cc=""
if command -v gcc >/dev/null 2>&1; then
    pthread_cc="$(command -v gcc)"
elif command -v cc >/dev/null 2>&1; then
    pthread_cc="$(command -v cc)"
fi
if [[ -n "$pthread_cc" && -d "$cache_rootfs" ]]; then
    echo
    echo "== pthread =="
    "$pthread_cc" -O2 -pthread -o build/pthread.elf pthread.c
    mkdir -p build/initramfs-root/usr/bin
    cp build/pthread.elf build/initramfs-root/usr/bin/pthread
    chmod 0755 build/initramfs-root/usr/bin/pthread
    pthread_included=1
    echo "pthread: $pthread_cc -O2 -pthread -> usr/bin/pthread"
elif [[ -z "$pthread_cc" ]]; then
    echo
    echo "pthread: fixture omitido (sin gcc)"
else
    echo
    echo "pthread: fixture omitido (sin cache/rootfs)"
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
    ps kill grep sed wc head tail sort uniq env id df du find tar gzip
    chmod chown readlink stat touch)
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
# Optional xpm local-install bundle: cache/xpm/xpm-local contains the pristine
# dynamically linked xpm binary, its runtime libraries and a tiny .xp package.
xpm_bundle="$workspace_root/cache/xpm/xpm-local"
xpm_included=0
if [[ -d "$xpm_bundle" ]]; then
    mkdir -p build/initramfs-root/usr/opt/xpm/bin build/initramfs-root/usr/opt/xpm/lib \
        build/initramfs-root/usr/opt/xpm/share
    cp "$xpm_bundle/bin/xpm" build/initramfs-root/usr/opt/xpm/bin/xpm
    cp "$xpm_bundle/lib/liblzma.so.5" build/initramfs-root/usr/opt/xpm/lib/
    cp "$xpm_bundle/lib/libbz2.so.1.0" build/initramfs-root/usr/opt/xpm/lib/
    cp "$xpm_bundle/lib/libgcc_s.so.1" build/initramfs-root/usr/opt/xpm/lib/
    cp "$xpm_bundle/share/xaudit-hello-1.0.0-1-x86_64.xp" \
        build/initramfs-root/usr/opt/xpm/share/
    cp "$script_dir/xpm-local.sh" build/initramfs-root/usr/opt/xpm/xpm-local.sh
    chmod 0755 build/initramfs-root/usr/opt/xpm/bin/xpm \
        build/initramfs-root/usr/opt/xpm/xpm-local.sh
    xpm_included=1
    echo "xpm: cache/xpm/xpm-local -> /usr/opt/xpm"
else
    echo "xpm: cache/xpm/xpm-local no existe; sin smokes xpm/xpm-net"
fi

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
ELF_FILES=(build/hello.elf build/shell.elf build/echo.elf build/spin.elf build/fpu.elf build/sig.elf build/polltest.elf build/highmem.elf build/filemap.elf build/job.elf build/pty.elf build/ptyjob.elf build/fsat.elf build/xattrflock.elf build/mknod.elf build/sandbox.elf build/net.elf build/tcp.elf build/tcp-server.elf build/drm.elf build/input.elf)
if [[ "$compositor_included" == "1" ]]; then
    ELF_FILES+=(build/compositor.elf)
fi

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

# pthread fixture sanity: it must be a normal dynamic ELF with interpreter
# /lib64/ld-linux-x86-64.so.2 and NEEDED libc.so.6 (glibc >= 2.34 ships pthread
# in libc; libpthread.so.0 is not required).
if [[ "$pthread_included" == "1" ]]; then
    echo
    echo "pthread: fixture dinámico"
    if command -v file >/dev/null 2>&1; then
        file build/pthread.elf
    fi
    if command -v readelf >/dev/null 2>&1; then
        readelf -h build/pthread.elf | sed -n '/Class:/p;/OS\/ABI:/p;/Type:/p;/Machine:/p;/Entry point/p'
        readelf -lW build/pthread.elf | sed -n '/INTERP/p;/Requesting program interpreter/p'
        readelf -dW build/pthread.elf | sed -n '/NEEDED/p'
        PTHREAD_TYPE="$(readelf -h build/pthread.elf | sed -n 's/^ *Type: *//p')"
        case "$PTHREAD_TYPE" in
            *DYN*|*EXEC*) ;;
            *)
                echo "error: build/pthread.elf no es ET_DYN/ET_EXEC: '$PTHREAD_TYPE'" >&2
                exit 1
                ;;
        esac
        PTHREAD_INTERP="$(readelf -lW build/pthread.elf | sed -n 's/.*Requesting program interpreter: \(.*\)]/\1/p')"
        if [[ "$PTHREAD_INTERP" != "/lib64/ld-linux-x86-64.so.2" ]]; then
            echo "error: build/pthread.elf: interpreter inesperado: '$PTHREAD_INTERP' (se esperaba /lib64/ld-linux-x86-64.so.2)" >&2
            exit 1
        fi
        if ! readelf -dW build/pthread.elf | grep -q 'NEEDED.*libc\.so\.6'; then
            echo "error: build/pthread.elf no tiene NEEDED libc.so.6" >&2
            exit 1
        fi
        echo "pthread: ELF dinámico OK ($PTHREAD_TYPE, interpreter $PTHREAD_INTERP)"
    else
        echo "aviso: readelf no está; no se valida el intérprete de build/pthread.elf" >&2
    fi
fi

# Sanidad: el initramfs contiene init, bin, bin/echo, bin/spin, bin/fpu,
# bin/sig, bin/polltest, bin/highmem, bin/filemap, bin/job, bin/pty, bin/ptyjob, bin/fsat, bin/xattrflock, bin/mknod, bin/net, bin/tcp, bin/tcp-server y, si se compiló,
# usr/bin/pthread (y bin/busybox más los symlinks de applets si se copió; y
# usr/bin/hello-dyn + usr/lib/libc.so.6 cuando cache/rootfs está presente, más
# usr/bin/bash y usr/lib/libreadline.so.8 si la cache los trae).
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

required_entries=(init bin bin/echo bin/spin bin/fpu bin/sig bin/polltest bin/highmem bin/filemap bin/job bin/pty bin/ptyjob bin/fsat bin/xattrflock bin/mknod bin/sandbox usr/bin/sandbox bin/net bin/tcp bin/tcp-server bin/drm bin/input)
if [[ "$compositor_included" == "1" ]]; then
    required_entries+=(bin/compositor)
fi
if [[ "$xpm_included" == "1" ]]; then
    required_entries+=(usr/opt/xpm/bin/xpm usr/opt/xpm/xpm-local.sh usr/opt/xpm/share/xaudit-hello-1.0.0-1-x86_64.xp)
fi
if [[ "$busybox_included" == "1" ]]; then
    required_entries+=(bin/busybox)
fi
if [[ "$pthread_included" == "1" ]]; then
    required_entries+=(usr/bin/pthread)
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
if [[ "$pthread_included" == "1" ]]; then
    ls -l build/pthread.elf build/initramfs-root/usr/bin/pthread
fi
if [[ "$compositor_included" == "1" ]]; then
    ls -l build/compositor.elf build/initramfs-root/bin/compositor
fi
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
if [[ "$pthread_included" == "1" ]]; then
    printf '%-20s %s bytes\n' "build/pthread.elf" "$(stat -c %s build/pthread.elf)"
fi
printf '%-20s %s bytes\n' "$CPIO_FILE" "$(stat -c %s "$CPIO_FILE")"

echo
echo "OK: build/hello.elf, build/shell.elf, build/echo.elf, build/spin.elf, build/fpu.elf, build/sig.elf, build/polltest.elf, build/highmem.elf, build/filemap.elf, build/job.elf, build/pty.elf, build/ptyjob.elf, build/fsat.elf, build/xattrflock.elf, build/mknod.elf, build/ext4rw.elf, build/net.elf, build/tcp.elf, build/tcp-server.elf, build/drm.elf, build/input.elf, build/compositor.elf (si hay kernel-gfx rlib), build/pthread.elf (si gcc y cache/rootfs) y build/initramfs.cpio generados (incluye bin/drm, bin/input y bin/compositor cuando se compiló)"
