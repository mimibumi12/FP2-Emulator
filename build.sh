#!/bin/sh
set -eu
cd "$(dirname "$0")"
app="FP2 Studio.app/Contents"
mkdir -p "$app/MacOS" "$app/Resources"
cat > "$app/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>FP2Studio</string>
<key>CFBundleIdentifier</key><string>local.mimi.fp2-studio</string>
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
cc -O3 -Wall -Wextra -dynamiclib hardware/native/firmware_bin.c -o hardware/native/.build/fp2-bin.dylib
swiftc -O app/qr_image.swift -o hardware/native/.build/qr-image
swiftc -O app/studio_image.swift -o hardware/native/.build/studio-image
if [ ! -s "$app/Resources/Studio.icns" ] || [ app/Icon.swift -nt "$app/Resources/Studio.icns" ]; then
    swift app/Icon.swift .local/checks/Studio.iconset
    iconutil -c icns .local/checks/Studio.iconset -o "$app/Resources/Studio.icns"
fi
swiftc -parse-as-library -O app/Viewer.swift -o .local/checks/Studio.next
mv -f .local/checks/Studio.next "$app/MacOS/FP2Studio"
codesign -f -s - "FP2 Studio.app"
