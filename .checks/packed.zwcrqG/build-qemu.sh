set -e
for arch in aarch64 rx; do
 opt=-O1
 if [ "$arch" = aarch64 ]; then opt=-O3; fi
 mkdir -p "build-$arch"
 ( cd "build-$arch"
   ../qemu-10.2.0/configure --target-list="$arch-softmmu" --disable-docs --disable-tools --disable-werror --without-default-features --enable-tcg --enable-fdt=internal --disable-user --disable-plugins --disable-guest-agent --disable-slirp --disable-module-upgrades --extra-cflags="$opt"
   ninja "qemu-system-$arch"
 )
done
