# FP2 Studio 1.6.0 公开版

本仓库的公开构建使用用户在本机导入并校验的 FP2 1.01 原厂 BIN 初始化虚拟盘。发布归档排除固件、升级实验镜像、用户存储和本机配置。旧版系统盘会继续使用。沿用 1.5.0 的 256 GiB 虚拟卡，保留旧的 64 GiB 镜像。

## 目录

- `app/` 和 `src/` 分别存放 macOS 窗口及 Python 启动与模拟器服务。
- `hardware/` 存放虚拟硬件和验证资料，`web/` 与 `assets/` 存放界面、模型、贴图和声音。
- `tools/` 存放建模、原生拍摄和打包工具，`tests/` 存放测试与样本。

本地构建缓存放在 `.local/checks/`。将自行取得的固件及建模参考文件放在 `.local/原厂资料/`，也可以将该目录链接到已有资料。历史实验和预览版保存在 `archive/`，正式发布包保存在 `output/`。这些本地目录均不提交。

## 本地启动

在下述开发环境中执行 `./build.sh`，打开根目录的 `FP2 Studio.app`，首次启动时选择原厂 `FP2_V101.BIN`。本地启动器与公开版均使用已校验的固件初始化新卡，复用已有虚拟卡和系统盘。两者都无需另行准备 `.fp2sim` 测试镜像。

## 构建

在准备好开发环境的 Apple 芯片 Mac 上，从仓库根目录执行。构建需要本机 Python 3.13、FATtools、Clang、Swift、Homebrew 动态库和已有的 QEMU、FFmpeg 构建产物。还需要 `.local/checks/packed.zwcrqG` 的本机辅助工具和许可证、`.local/checks/fieldpack/qemu-10.2.0-fp2.tar.xz` 源码归档。镜头运行环境使用虚拟环境中的 Unicorn 2.1.4（Apple 芯片版），并将 [PyPI 源码包](https://pypi.org/project/unicorn/2.1.4/#files) 保存为 `.local/checks/fieldpack/unicorn-2.1.4.tar.gz`，打包时核对 SHA-256。镜头测试还需要本机的 `.local/原厂资料/S-R1840V020.zip`。仅克隆仓库没有这些依赖。独立应用附带的 Licenses 中有 QEMU 和 FFmpeg 对应源文件及构建材料。

```sh
./build.sh --prepare
(
  cd hardware/native
  sh board.sh
  sh rx-board.sh
  python3 cold-build.py
  python3 update-build.py
  python3 update-build.py --native
)
python3 tools/release/package.py public160 --public
python3 tools/release/archive.py .local/checks/fieldpack/public160 output/FP2-Studio-1.6.0-Public
```

构建和归档使用新的输出目录。仅发布 `--public` 的产物。测试脚本从本地读取用户提供的原厂 BIN，使用独立的临时用户目录。固件副本测试还需要相邻的 FP2-Analysis 参考目录。

```sh
app=".local/checks/fieldpack/public160/FP2 Studio/FP2 Studio.app"
codesign --verify --deep --strict "$app"
node tests/first_launch.cjs "$app"
hardware/native/.venv/bin/python -B tests/public_import.py "$app" .local/原厂资料/FP2_V101.BIN
hardware/native/.venv/bin/python -B tests/firmware_session.py --app "$app"
hardware/native/.venv/bin/python -B tests/lens_recognition.py --app "$app"
node tests/lens_ui.cjs --live "$app"
```

发布前在输出目录运行 `shasum -a 256 -c SHA256SUMS.txt` 并验证解压后应用的本地签名。公开应用未经 Apple 公证。
