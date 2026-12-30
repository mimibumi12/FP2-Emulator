#!/bin/sh
set -eu
cd "$(dirname "$0")"
case "${1:-}" in
    ""|--prepare) ;;
    *) echo "Usage: ./build.sh [--prepare]" >&2; exit 2 ;;
esac
# The launcher and the optional standalone package share metadata and the icon.
app=".local/checks/Studio.template/Contents"
mkdir -p "$app/Resources"
cat > "$app/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>FP2Studio</string>
<key>CFBundleIdentifier</key><string>local.fp2.studio.preview</string>
<key>CFBundleName</key><string>FP2 Studio</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleIconFile</key><string>Studio.icns</string>
<key>CFBundleVersion</key><string>6</string>
<key>CFBundleShortVersionString</key><string>1.5.0</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
<key>LSMinimumSystemVersion</key><string>14.0</string>
<key>NSPrincipalClass</key><string>NSApplication</string>
</dict></plist>
PLIST
mkdir -p .local/checks/Studio.iconset hardware/native/.build
bin=hardware/native/.build
if [ ! -s "$bin/fp2-bin.dylib" ] || [ hardware/native/firmware_bin.c -nt "$bin/fp2-bin.dylib" ]; then
    cc -O3 -Wall -Wextra -dynamiclib hardware/native/firmware_bin.c -o "$bin/fp2-bin.dylib"
fi
for tool in qr-image studio-image; do
    src="app/${tool%-image}_image.swift"
    if [ ! -x "$bin/$tool" ] || [ "$src" -nt "$bin/$tool" ]; then
        swiftc -O "$src" -o "$bin/$tool"
    fi
done
if [ ! -s "$app/Resources/Studio.icns" ] || [ app/Icon.swift -nt "$app/Resources/Studio.icns" ]; then
    swift app/Icon.swift .local/checks/Studio.iconset
    iconutil -c icns .local/checks/Studio.iconset -o "$app/Resources/Studio.icns"
fi
[ "${1:-}" != --prepare ] || exit 0
target="FP2 Studio.app/Contents"
if [ -L "FP2 Studio.app" ] || [ -d "$target/Resources/Runtime" ]; then
    echo "请先移走根目录的独立包或链接，再构建本地启动器。" >&2
    exit 1
fi
if [ -x "$target/MacOS/FP2Studio" ] && [ "$target/MacOS/FP2Studio" -nt app/Viewer.swift ] &&
    [ "$target/MacOS/FP2Studio" -nt build.sh ] && cmp -s "$app/Info.plist" "$target/Info.plist" &&
    cmp -s "$app/Resources/Studio.icns" "$target/Resources/Studio.icns" &&
    codesign --verify --strict "FP2 Studio.app"; then
    exit 0
fi
swiftc -D LOCAL_STUDIO -parse-as-library -O app/Viewer.swift -o .local/checks/Studio.next
mkdir -p "$target/MacOS" "$target/Resources"
cp "$app/Info.plist" "$target/"
cp "$app/Resources/Studio.icns" "$target/Resources/"
mv -f .local/checks/Studio.next "$target/MacOS/FP2Studio"
codesign -f -s - "FP2 Studio.app"
codesign --verify --strict "FP2 Studio.app"
