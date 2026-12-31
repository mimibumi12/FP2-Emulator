#!/bin/sh
set -eu
cd "$(dirname "$0")"
src=.build/qemu-10.2.0
if ! grep -q 'bool fp2_fixed;' "$src/hw/sd/sd.c"; then
    patch -s -d "$src" -p1 < fp2-emmc.patch
fi
swiftc -O Panel.swift -o .build/Panel
cc -O3 -Wall -Wextra icon-decode.c -o .build/icon-decode
if ! grep -q 'Studio media journal' "$src/hw/sd/sd.c"; then
    patch -s -d "$src" -p1 < fp2-media.patch
fi
cp af_trace.inc beep.inc phase.inc lens.inc touch.inc rtc.inc settings.inc qr.inc jpeg.inc vip.inc "$src/hw/core/"
cp usb.inc wire.inc "$src/hw/core/"
cp peripherals.inc "$src/hw/core/peripherals.inc"
cp mailbox.inc "$src/hw/core/mailbox.inc"
cp idmac.inc "$src/hw/core/idmac.inc"
cp b2r.inc dce.inc rsz.inc "$src/hw/core/"
cp r2y.inc "$src/hw/core/r2y.inc"
cp sensor.inc "$src/hw/core/sensor.inc"
cp display.inc "$src/hw/core/display.inc"
cp m20v-timer.inc "$src/hw/core/m20v-timer.inc"
cp fp2-board.c "$src/hw/core/fp2-board.c"
grep -q 'fp2-board.c' "$src/hw/core/meson.build" || echo "system_ss.add(when: 'CONFIG_ARM_VIRT', if_true: files('fp2-board.c'))" >> "$src/hw/core/meson.build"
grep -q 'ImageIO' "$src/hw/core/meson.build" || echo "system_ss.add(when: 'CONFIG_ARM_VIRT', if_true: dependency('appleframeworks', modules: ['ImageIO', 'CoreGraphics']))" >> "$src/hw/core/meson.build"
cp fp2-fp.c "$src/hw/arm/fp2-fp.c"
grep -q 'fp2-fp.c' "$src/hw/arm/meson.build" || echo "arm_ss.add(files('fp2-fp.c'))" >> "$src/hw/arm/meson.build"
ninja -j12 -C .build/qbuild qemu-system-aarch64 > .build/board.log 2>&1 || { tail -15 .build/board.log;exit 1; }
