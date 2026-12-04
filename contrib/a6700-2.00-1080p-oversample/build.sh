#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-only
# Reproducibly builds libJit_a6700_L41.so (apply) and libJit_a6700_L42.so (putback).
# Usage: sh build.sh NEW_OUTPUT_DIRECTORY
set -eu
if [ "$#" -ne 1 ]; then
    echo 'usage: sh build.sh NEW_OUTPUT_DIRECTORY' >&2
    exit 2
fi

src=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
out_arg=$1
if [ -e "$out_arg" ]; then
    echo "output directory already exists: $out_arg" >&2
    exit 1
fi

run_cc() {
    if [ -n "${ZIG_PY:-}" ]; then
        "$ZIG_PY" -m ziglang cc "$@"
    elif [ -n "${ZIG:-}" ]; then
        "$ZIG" cc "$@"
    elif command -v zig >/dev/null 2>&1; then
        zig cc "$@"
    else
        py="/Users/jeromykovatana/Camera Upgrades/sony-opengate-studio/.venv/bin/python"
        if [ -x "$py" ]; then
            "$py" -m ziglang cc "$@"
        else
            python3 -m ziglang cc "$@"
        fi
    fi
}

mkdir -p -- "$out_arg"
cd -- "$out_arg"
out=$(pwd)
mkdir intermediates
cd intermediates

export LC_ALL=C
export TMPDIR="$PWD"
export ZIG_GLOBAL_CACHE_DIR="$PWD/cache/global"
export ZIG_LOCAL_CACHE_DIR="$PWD/cache/local"
export SOURCE_DATE_EPOCH=0

cat > sencore_stub.c <<'EOF'
unsigned long _Z9dmm_allocjPj(unsigned int s, unsigned int *h) { (void)s; (void)h; return 0; }
unsigned long _Z8dmm_freej(unsigned int h) { (void)h; return 0; }
unsigned int sen_dma_transfer(unsigned int d, unsigned long s, unsigned long dst, unsigned int sz) {
    (void)d; (void)s; (void)dst; (void)sz; return 0;
}
EOF

run_cc -target aarch64-linux-gnu -shared -fPIC -nostdlib \
    -Wl,--build-id=none -Wl,-soname,libsencore.so \
    sencore_stub.c -o libsencore.so

for level in 41 42; do
    run_cc -target aarch64-linux-gnu -shared -fPIC -O2 -s -nostdlib \
        -ffreestanding -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables \
        -Wall -Wextra -Werror -DLEVEL="$level" \
        -Wl,--build-id=none -Wl,--no-undefined -Wl,-z,now -Wl,-z,max-page-size=4096 \
        -Wl,-soname,libJit.so \
        "$src/src/a6700_1080pos.c" libsencore.so -o "$out/libJit_a6700_L$level.so"
done
