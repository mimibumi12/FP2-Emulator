#!/bin/sh
set -eu
cd "$(dirname "$0")"
src=.build/qemu-10.2.0
if ! grep -q 'fp_rx_devices(sysmem,' "$src/hw/rx/rx-gdbsim.c"; then
    patch -d "$src" -p1 --forward < rx-board.patch
fi
if ! grep -q 'RXv1 ABS updates' "$src/target/rx/translate.c"; then
    patch -d "$src" -p1 --forward < rx-abs.patch
fi
if grep -q 'rx_index_addr(ctx, mem, a->sz, a->ld, a->rd)' "$src/target/rx/translate.c"; then
    patch -d "$src" -p1 --forward < rx-sccnd.patch
fi
cp wire.inc rx-ports.inc rx-clock.inc rx-flash.inc "$src/hw/rx/"
ninja -j8 -C .build/rxbuild qemu-system-rx > .build/relink.log 2>&1 || { tail -15 .build/relink.log; exit 1; }
