# FP2 Studio 1.5.0 公开版

本仓库的公开构建使用用户在本机导入并校验的 FP2 1.01 原厂 BIN 初始化虚拟盘。发布归档排除固件、升级实验镜像、用户存储和本机配置。旧版系统盘会继续使用。新版单独建立 256 GiB 虚拟卡，保留旧的 64 GiB 镜像。

## 构建

在准备好开发环境的 Apple 芯片 Mac 上，从仓库根目录执行。构建需要本机 Python 3.13、FATtools、Clang、Swift、Homebrew 动态库和已有的 QEMU、FFmpeg 构建产物。还需要 `.checks/packed.zwcrqG` 的本机辅助工具和许可证、`.checks/fieldpack/qemu-10.2.0-fp2.tar.xz` 源码归档。仅克隆仓库没有这些依赖。独立应用附带的 Licenses 中有 QEMU 和 FFmpeg 对应源文件及构建材料。

```sh
./build.sh
(
  cd FP2-VM/native
  sh board.sh
  sh rx-board.sh
  python3 cold-build.py
  python3 update-build.py
  python3 update-build.py --native
)
python3 experiments/release3290/package.py public150 --public
python3 experiments/studio140/archive.py .checks/fieldpack/public150 output/FP2-Studio-1.5.0-Public
```

构建和归档使用新的输出目录。仅发布 `--public` 的产物。测试脚本从本地读取用户提供的原厂 BIN，使用独立的临时用户目录。固件副本测试还需要相邻的 FP2-Analysis 参考目录。

```sh
app=".checks/fieldpack/public150/FP2 Studio/FP2 Studio.app"
codesign --verify --deep --strict "$app"
node tests/first_launch.cjs "$app"
FP2-VM/native/.venv/bin/python -B tests/public_import.py "$app" 原厂资料/FP2_V101.BIN
FP2-VM/native/.venv/bin/python -B tests/firmware_session.py --app "$app"
```

发布前在输出目录运行 `shasum -a 256 -c SHA256SUMS.txt` 并验证解压后应用的本地签名。公开应用未经 Apple 公证。
