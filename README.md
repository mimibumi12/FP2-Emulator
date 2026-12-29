# FP2 Studio

在 Mac 上操作一台虚拟的 SIGMA fp2。转动三维机身、翻开屏幕、拨动拨轮，菜单和设置由你导入的 FP2 1.01 原厂固件控制。模拟器在本机运行，无需连接相机。

**[下载 FP2 Studio 1.2.0 · Mac ZIP](https://github.com/mimibumi12/FP2-Emulator/releases/download/v1.2.0/FP2-Studio-1.2.0-Mac-Apple-Silicon.zip)**　·　[发布说明](https://github.com/mimibumi12/FP2-Emulator/releases/tag/v1.2.0)　·　[SHA-256 校验文件](https://github.com/mimibumi12/FP2-Emulator/releases/download/v1.2.0/SHA256SUMS.txt)

适用于 **Apple 芯片 Mac，macOS 15 或更高版本**。这是非官方模拟器，应用采用本地签名，未经 Apple 公证。

> **下载前请确认你有 FP2 1.01 原厂固件分段。** 安装包不含固件。首次启动需要 `1002.bin`、`2000.bin` 和 `3004.bin` 三个文件。仅有 `FP2_V101.BIN` 升级包时，无法完成首次导入。

![FP2 Studio 模拟器中翻开 45° 的 LCD 和原厂拍摄菜单](results/翻屏45度.png)

## 第一次使用

1. **打开应用**　解压 ZIP，将 `FP2 Studio.app` 拖到「应用程序」并打开。从 1.1 升级时请先退出旧版，原有设置、固件库和虚拟 SD 卡会保留。
2. **导入固件**　选择包含上述三个文件的文件夹。如果文件夹名为 `segments`，也可以选择它的上一级。校验通过后应用会保存本机副本，下次启动自动加载。
3. **打开菜单**　等左上角显示「运行中」，点击机背的 **MENU**。用后拨轮四个方向移动，点中心确认。双击 LCD 可放大菜单。

**切换简体中文**　初始菜单为日文。从首次打开的 **SHOOT** 标签开始，依次按后拨轮的 **左 → 下 → 下 → 确认 → 确认 → 上 → 右 → 确认**。[查看中文菜单](results/虚拟SD与读卡/中文菜单.png)

<details>
<summary>打不开应用，或启动时再次要求选择固件</summary>

- 如果 macOS 提示无法验证开发者，请先核对下载来源及 SHA-256。确认信任后，可在「系统设置 → 隐私与安全性」中找到 FP2 Studio，选择「仍要打开」。
- 首次导入只接受完整的原厂 1.01 分段目录。取消选择会退出应用。分段缺失或损坏时，重新选择完整目录即可。
- 公开版将校验通过的副本保存在 `~/Library/Application Support/FP2 Studio/1002/Original/segments/`。后续在「固件」中选择单个官方 BIN 时，应用会校验升级包，再用首次导入的本机分段建立副本。

</details>

## 操作机身

| 想做什么 | 操作 |
| --- | --- |
| 观察机身 | 拖动机身旋转，滚轮缩放。底栏可切换背面、顶部和正面，点缩放百分比复位。 |
| 翻开屏幕 | 在背面视角上下拖动 LCD，或用底栏滑块调整 0° 至 90°。双击可放大或返回。 |
| 翻页和选项 | 在顶部视角滚动快门外圈的前拨轮翻页。滚动后拨轮选择项目，点中心确认。 |
| 半按和全按 | 按住快门即半按，原地松开会结束半按。保持按住，拖到「按下快门」浮钮再松开才会全按。[查看手势](results/虚拟SD与读卡/拖动快门.png) |
| 拍照和录像 | 用机顶拨杆切换 STILL 和 CINE。STILL 全按拍照，CINE 全按或点 REC 开始录像，再次操作停止。 |
| 回放文件 | 公开版点机背左下方播放键，左右切换文件，点 OK 播放或暂停。再点播放键或 MENU 返回。 |
| 待机和唤醒 | 拨动机顶电源开关。待机后再开机回到原页面，退出 Mac 应用则结束会话。 |

点左下角查看[按键位置](results/按键位置.png)，点右上角「？」查看操作说明。

<details>
<summary>用设置码导入相机设置</summary>

进入 SYSTEM → 管理设置 → 读取设置，点击右上角「选择图片」。也可以先点扫码图标选择图片，再进入读取页。照片只在本机处理。支持 PNG、JPEG、HEIC 和 HEIF，最多 16 MiB、6400 万像素。请选仅包含一个清晰 FP2 设置码的图片。

原厂程序识别后会显示名称和登记目标。选择 M/S/A/P 或 C1–C6 并确认，在原厂确认页选择执行才会应用。若想只看预览，可按 MENU 退出。选取含 SYSTEM 的码时，请留意相机对覆盖现有设置的提示。

可用原厂模拟会话生成的 [A 档与 RICH 示例](results/虚拟SD与读卡/FP2-A-RICH.png) 或 [P 档示例](results/虚拟SD与读卡/FP2-P.png) 试读。两份示例只包含 SHOOT 1–6。[查看识别结果](results/虚拟SD与读卡/识别结果.png)

</details>

<details>
<summary>保存设置、切换固件和查找本机文件</summary>

在右上角「固件」中选择「导入固件」，核对名称和编号后点「切换并重启」。请先结束录像。重新打开应用时会加载默认的原厂 1.01。模拟器不会向相机写入固件。

- **自定义副本**　请选择包含 `1002.bin`、`2000.bin`、`3004.bin` 的目录或其上一级（子目录名须为 `segments`）。实验性支持 1.01 同布局的等长主程序改动和能完整解码的图标。副控、启动段、主程序开头 64 KiB、内核、文件系统和设备树须保持原版。导入校验不能保证程序行为正确，请只运行可信来源的副本。

本机资料位于 `~/Library/Application Support/FP2 Studio/1002/`。

| 位置 | 内容 |
| --- | --- |
| `fp2-1002.settings` | 默认固件已确认的设置，退出后保留。 |
| `Firmware/` 和 `Profiles/` | 按内容去重的固件副本，以及各副本独立的设置。修改源文件后需重新导入。 |
| `SD/` | 各固件共用的虚拟 SD 卡文件，照片在 `DCIM`，录像在 `CINEMA`。 |

应用会自动保存已确认的设置，例如[距离单位](results/重启后距离单位.png)和[色彩模式](results/重启后色彩模式.png)。只有首个应用窗口会写入设置。文件损坏或目录不可写时，应用会提示并保留原文件。导入的副本若 40 秒内没有出画，可切回默认版本。

</details>

## 公开版与开发版

[公开版 v1.2.0 源码](https://github.com/mimibumi12/FP2-Emulator/tree/v1.2.0) 对应上面的下载包。`main` 包含之后的开发工作。

| 功能 | 公开版 v1.2.0 | 开发版 `main` |
| --- | --- | --- |
| 取景与拍摄 | 以黑场练习拍摄流程 | 可选测试图、黑场或本机图片，支持色彩模式和反挤压预览 |
| 存储 | 虚拟 SD 卡 | 虚拟 SD 卡和内部存储，可分别选择记录与回放位置 |
| 照片回放 | 应用读取本机文件 | 固件控制选片、放大、九宫格和直方图 |
| 视频回放 | 应用播放无声 MOV | 机内显示封面、信息和缩略图，连续播放使用「本机预览」 |

两版均由 Mac 编码拍摄文件。模拟器没有真实镜头和传感器，无法据此判断真机的曝光、对焦或色准。

| 开发版取景 | 开发版回放 |
| --- | --- |
| ![测试图与固件取景信息](results/固件色彩与回放/取景.png) | ![固件绘制的亮度与 RGB 直方图](results/固件色彩与回放/直方图.png) |

[半按与反挤压实测](results/半按与反挤压/README.md) · [色彩与回放实测](results/固件色彩与回放/README.md) · [虚拟 SD 卡与扫码](results/虚拟SD与读卡/README.md)

<details>
<summary>开发版的取景、色彩与反挤压</summary>

打开右上角「画面」选择图片。按 COLOR 后用上下键切换模式，按 OK 确认。

默认测试图含肤色样块、彩条、灰阶与线对。「画面」接受 PNG、JPEG、HEIC、HEIF，最大 32 MiB、6400 万像素，长边最多 16384 像素。导入时按方向和内嵌色彩描述转换为 sRGB，等比适配 3:2，空白处填黑。图片仅在当前应用会话使用，冷重启相机仍保留，退出应用后清除。右上角扫码键继续用于读取设置。

原厂菜单提供 13 档色彩。模拟器读取固件写入的 [R2Y 色彩矩阵和曲线](results/取景与原厂回放/R2Y.md)，未收到有效配置时保留输入。sRGB 图片与传感器原色不同，标准档也可能过饱和。尚未模拟完整 ISP，不能据此评估真机色准、测光、曝光或白平衡。

在 SHOOT 第 5 页选择「变宽反挤压」。模拟器按 1.01 实际写入的垂直步长和显示窗口调整取景，保留原厂文字和图标比例。STILL 打开后使用 21:9 画幅，较低倍率上下裁切，较高倍率上下留黑。CINE 只调整监看，录制文件保留原比例。

全按和录制由本机编码，拍摄文件不含屏幕文字。JPEG 关闭反挤压时为 3840 × 2560，开启时为 3840 × 1620。视频取正中 16:9 区域，录制静态图像，固定为 1920 × 1080、24 fps、无声 H.264 MOV。

</details>

<details>
<summary>开发版的双存储与原厂回放</summary>

进入 SYSTEM 第 1 页的「记录存储」选择 SD 卡或内部存储。暂不支持 USB 存储设备。

两个独立目录位于 `~/Library/Application Support/FP2 Studio/1002/` 下，分别为 `SD/` 和 `Internal/`。冷启动时从两处 DCIM、CINEMA 建立两份 64 GiB 稀疏 exFAT 镜像，内部 eMMC 尾部另留原厂资源区。拍摄目标由 [记录存储](results/取景与原厂回放/记录存储.png) 决定。回放中将前拨轮向左转三档，到「回放存储选择」后用后拨轮切换，再用前拨轮返回。单独切换回放存储不改变拍摄目标。

使用原厂 1.01 主程序时，在 SD 卡上拍摄后直接按播放键。模拟器在后台生成更新的卡镜像，触发拔卡与插卡中断，等固件重新挂载后送入按键。内置存储及更改过 1002 的固件需点「重启并载入新文件」。机内删除、格式化等更改只作用于临时镜像。换卡或重启会从本机目录重新载入，对应文件可能再次出现。

点机背左下方的播放键进入回放。左右键翻页，DISPLAY 切换信息，MENU 进入 PLAY 菜单。半按快门或再按播放键回到取景。画面先恢复，原厂拍摄信息随后出现。

JPEG 回放中，按 DISPLAY 查看文件信息，再按一次查看亮度和 RGB 直方图。前拨轮向左切换九宫格和日期索引，向右放大，方向键平移。固件选择 JPEG 码流并设置缩放、裁切和显示地址。模拟器按这些地址读写图像，文字、图标和直方图均由固件绘制。详情页的部分拍摄参数缺失。

新录 MOV 支持固件封面、信息和缩略图。机内连续播放尚未接通。右上角存储图标 →「本机预览」可单独播放文件。旧版文件可能无法在机内回放。

</details>

## 开发与验证

[模拟器功能边界](AGENTS.md) · [虚拟机与外设](FP2-VM/native) · [三维界面](web) · [测试脚本](tests) · [Three.js 许可](web/vendor/LICENSE)

两台 QEMU 虚拟机分别运行 1002 主程序和 2000 副控。Three.js 将固件输出的 1024 × 682 画面贴到三维 LCD 上。机身按键向虚拟机发送输入，菜单文字、选项和设置由固件处理。

**仅克隆仓库无法直接运行开发版。** `main` 依赖本地固件分段、Python 虚拟环境、已构建的 QEMU 和 FFmpeg。只想使用模拟器时，请下载页面顶部的公开版。

<details>
<summary>本地构建、机身模型与启动过程</summary>

开发环境将 `FP2-Emulator` 和 `FP2-Analysis` 放在同一级目录。原厂分段位于 `../FP2-Analysis/output/FP2_V101_完整提取/segments/`。原厂资料及 `FP2-VM/native` 下的 `.venv` 和 `.build` 均需另行准备。

应用闲置约 12 秒后会暂停虚拟时钟，按键即可唤醒。设置码图片由 macOS Vision 和 Core Image 处理，再交给原厂程序识别。

在仓库根目录运行 `./build.sh` 重建窗口。修改外设模型后，在 `FP2-VM/native` 下运行 `sh board.sh`。开发版应用依赖相对路径，请保留在项目目录中。

机身以 [Sigma_FP2.glb](output/FP2_GLB/Sigma_FP2.glb) 为基础。`parts.py` 和 `tilt.py` 根据合拢与翻开 90° 两份 STEP 文件的面分组重建 [分件模型](model.glb)，含 583,102 个三角形。LCD 面板和支撑臂分别按铰轴转动，支撑臂的中间角度按两个端点线性插值。拨杆行程按槽长与帽宽估算。机顶电源控制本地会话，镜头释放键仅做机械演示。

[机顶](results/机顶丝印.png)、[后排按键](results/下排丝印.png)与[侧面 USB 标识](results/侧面10G.png)使用原厂中文手册第 21 页的矢量轮廓，按机身照片和模型尺寸定位。新丝印与机身颗粒分别使用两套 UV。重建时用 `.checks/cadenv/bin/python` 执行 `markings.py` 和 `tilt.py` 生成丝印及翻屏缓存，再执行 `python3 parts.py` 生成分件模型。

Studio 在本机校验已解出的 `1002.cpio`，并将相同的原厂文件系统交给客体 Linux。缓存缺失或校验失败会从已校验的 1002 分段重新解压。仅临时设备树的 initrd 长度和结束位置随之调整。虚拟 eMMC 按 64 KiB 预读连续块，复位、写入和下一条命令都使缓存失效。

原厂菜单切换会等待影像和音频处理。模拟器为 B2R、R2Y、降噪和缩放模块提供帧边界，并模拟音频时钟和 DMA 中断。音频采集时序按 48 kHz 估算，未使用电脑麦克风。机身操作音效在本机单独合成。虚拟机收到首帧后开始扫描按键，切换页面时给原厂程序留出安装新按键处理器的时间。

1.2 使用多线程 TCG，按原厂消抖与派发状态缩短按键周期。机身 MENU、QS、MODE、COLOR、DISPLAY 与放大画面的 MENU、四方向在按下时立即发送，移开指针不会撤销。确认、录制及拨轮点击保留松手判定。

开关机画面使用本机 FP2 1.01 资源。模拟器在三维 LCD 上播放，随屏幕翻折和放大。冷启动时 Σ 保留到固件首帧，待机唤醒显示约半秒。操作按键可以提前结束开机显示。开关机动画不会改变相机菜单或虚拟 SD 内容。

</details>

<details>
<summary>回归测试命令</summary>

[1.2 本地构建测试](results/正式版1.2/README.md) · [1.1 固件切换与响应实测](results/固件切换/README.md)

历史测试记录中的独立包路径和校验值对应当时的本机构建。公开版请使用本页顶部的下载和校验链接。

从项目根目录运行以下命令。测试使用独立的临时目录，不访问应用的用户配置。

```sh
FP2-VM/native/.venv/bin/python -B tests/studio_storage.py
FP2-VM/native/.venv/bin/python -B tests/studio.py --long
FP2-VM/native/.venv/bin/python -B tests/settings_roundtrip.py --batch
FP2-VM/native/.venv/bin/python -B tests/card.py
FP2-VM/native/.venv/bin/python -B tests/image_source.py
FP2-VM/native/.venv/bin/python -B tests/image_modes.py
FP2-VM/native/.venv/bin/python -B tests/half_shutter.py
FP2-VM/native/.venv/bin/python -B tests/desqueeze.py
FP2-VM/native/.venv/bin/python -B tests/dual_media.py
FP2-VM/native/.venv/bin/python -B tests/storage_menu.py
FP2-VM/native/.venv/bin/python -B tests/native_playback.py
FP2-VM/native/.venv/bin/python -B tests/playback_histogram.py
FP2-VM/native/.venv/bin/python -B tests/playback_resize.py
FP2-VM/native/.venv/bin/python -B tests/sd_exchange.py
FP2-VM/native/.venv/bin/python -B tests/movie_cover.py
node tests/scene_ui.cjs
FP2-VM/native/.venv/bin/python -B tests/qr_roundtrip.py
FP2-VM/native/.venv/bin/python -B tests/firmware_store.py
FP2-VM/native/.venv/bin/python -B tests/firmware_session.py
FP2-VM/native/.venv/bin/python -B tests/latency.py
FP2-VM/native/.venv/bin/python -B tests/keys.py
node tests/firmware_ui.cjs
node tests/press_ui.cjs
node tests/power_ui.cjs
node tests/window_latency.cjs
```

这些测试复核存储、按键、待机、CINE 模式、六次冷启动恢复、双存储、图像来源、色彩、原厂回放、二维码、固件导入、修改版与内置版来回切换、按键延迟与逐帧匹配，以及使用模拟文件选择和接口的 WebKit 界面交互。

窗口测试使用 Playwright WebKit。power_ui.cjs 和 window_latency.cjs 可以将解压后的 app 路径作为首个参数。tests/upgrade.py 接收 1.1、1.2 两个独立版 app 路径并在同一个临时主目录中先后启动。

</details>
