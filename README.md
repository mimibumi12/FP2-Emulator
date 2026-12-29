# FP2 Studio 1.2 · 半按与反挤压开发版

**[模拟器功能边界](AGENTS.md)**　机身功能以当前加载的固件为准。不主动建议或添加固件未提供的相机功能。模拟器负责提供外设和测试输入，缺少硬件依据的能力应明确列为未实现。

[正式版 1.2 验证](results/正式版1.2/README.md) · [1.1 固件切换与响应速度实测](results/固件切换/README.md) · [FP2 Analysis](https://github.com/mimibumi12/FP2-Analysis)

本仓库保存模拟器源码、机身模型、测试与打包脚本。开发版依赖同级 FP2-Analysis 中的本地固件资料、Python 环境及已构建的 QEMU。仅克隆两个仓库还不能启动应用。独立包、应用、原厂资料和构建缓存留在本机。下文涉及这些文件的链接仅在本地工作区可用。带有 `.redacted` 的记录已移除本机路径。

[半按与反挤压开发包](output/FP2-Studio-半按与反挤压-开发版-Mac-Apple-Silicon.zip) · [半按计时与倍率实测](results/半按与反挤压/README.md)

[固件色彩与回放开发包](output/FP2-Studio-固件色彩与回放-开发版-Mac-Apple-Silicon.zip) · [色彩与回放验收](results/固件色彩与回放/README.md) · [上一开发包](output/FP2-Studio-取景与原厂回放-开发版-Mac-Apple-Silicon.zip) · [原 1.2 独立包](output/FP2-Studio-1.2-Mac-Apple-Silicon.zip) · [保留的 1.1 包](output/FP2-Studio-1.1-Mac-Apple-Silicon.zip)

1.2 沿用正式版 1.1 的设置、固件库和虚拟 SD 卡。升级前请退出旧版。FP2 Studio Lab 的资料仍在独立目录中。

双击本目录里的 **FP2 Studio.app**，等待左上角显示「运行中」。初次启动需加载原厂固件，约需数秒。启动时点击 MENU，首帧就绪后会自动送入相机。机背默认合拢。开机自动载入 SD 卡和内部存储。右上角「画面」选择测试图或自己的照片。点存储图标可在访达中打开当前记录目录。

## 操作

| 位置 | 动作 |
|---|---|
| 机身 | 拖动顶部空白区域移动窗口。拖动机身旋转，滚轮缩放。底栏提供背面、顶部和正面视角。点击缩放百分比复位视角。 |
| LCD | 默认 0°。在背面视角按住屏幕向上拖动展开，向下拖动合拢。底栏滑块可在 0° 到 90° 之间精调。双击屏幕放大，再次双击返回。 |
| MENU | 点击机背上的 MENU，放大时点击底栏 MENU。 |
| 后拨轮 | 点击环的四个方向移动，点击中心确认。沿圆周拖动或滚动鼠标滚轮可选择不同项目。 |
| 前拨轮 | 切到顶部，沿快门外围的拨轮转动或滚动以翻页。 |
| 机顶 | 点击或沿槽拖动电源和 CINE／STILL 拨杆。关机时白环翻转成 Σ 后淡出并进入待机，再次开机显示 Σ 后回到原页面。 |
| 快门 | 鼠标按下即半按。保持按住，拖到「按下快门」浮钮上松手才全按。原地松开或拖到其他位置松开只结束半按。 |
| 录制 | STILL 全按拍照。CINE 全按或点击 REC 开始录像，再次操作停止。关机或退出也会结束当前录像。 |
| 画面 | 打开「画面」，选择色彩测试图、黑场或本机图片。按 COLOR 后用上下键切换模式，OK 确认。 |
| 存储 | 在原厂 SYSTEM 第 1 页 → 记录存储选择 SD 卡或内部存储。USB 存储设备不可用。 |
| 机内回放 | 点机背左下方播放键。原厂 1.01 拍到 SD 卡后可直接回放。内置存储需重启载入。左右键翻页，DISPLAY 切换信息，MENU 进入 PLAY 菜单。半按快门或再按播放键回到取景。画面先恢复，原厂拍摄信息随后出现。 |
| 本机预览 | 点右上角存储图标 → 本机预览，可立即查看刚拍的照片和录像。左右键翻页，OK 播放或暂停视频。 |
| 按键提示 | 点击左下角显示各键位置，右上角问号查看操作说明。 |

按键的按下与回弹、拨杆到位和拨轮过档使用本地合成的机械音效。快速转动时，拨轮按每圈 24 档反馈，菜单刷新取决于原厂程序的处理速度。

**简体中文**　从默认日文拍摄界面进入 MENU，停在最初的 SHOOT 标签时，依次点击后拨轮的左、下、下、确认、确认、上、右、确认。点 MENU 返回，再点上、上、右可回到第一张拍摄菜单。

![按住快门拖动全按](results/虚拟SD与读卡/拖动快门.png)

## 更换固件

点击右上角「固件」（窄窗口显示芯片图标）→「导入固件」，选择文件或目录。导入完成后先核对名称和编号，再点「切换并重启」。录像期间须先结束录像。再次打开固件管理，选择内置 FP2 1.01 即可切回。每次重新打开应用都从内置版启动。

- **官方升级包**　仅识别原厂 FP2 1.01 BIN。应用核对整个文件的 SHA-256 后，用本机已经提取并校验的同版分段建立独立副本。其他版本的升级包尚未适配。
- **自定义副本**　请选择包含 `1002.bin`、`2000.bin`、`3004.bin` 的目录或其上一级（子目录名须为 `segments`）。实验性支持 1.01 同布局的等长主程序改动和能完整解码的图标。副控、启动段、主程序开头 64 KiB、内核、文件系统和设备树须保持原版。导入校验不能保证程序行为正确，请只运行可信来源的副本。

已导入的三个分段按内容去重，保存在 `~/Library/Application Support/FP2 Studio/1002/Firmware/`。更改源文件后需重新导入。每份内容有独立的 `Profiles/<编号>/` 设置目录，原厂设置路径不变，各版本共用虚拟 SD 卡和内部存储。首次启动导入版若 40 秒内没有出画，会提示超时，可切回内置。只读窗口不能导入。

## 读取设置图片

进入 SYSTEM → 管理设置 → 读取设置，点击右上角「选择图片」。也可以先点扫码图标选择图片，再进入读取页。照片只在本机处理。支持 PNG、JPEG、HEIC 和 HEIF，最多 16 MiB、6400 万像素。请选仅包含一个清晰 FP2 设置码的图片。

原厂程序识别后会显示名称和登记目标。选择 M/S/A/P 或 C1–C6 并确认，在原厂确认页选择执行才会应用。若想只看预览，可按 MENU 退出。选取含 SYSTEM 的码时，请留意相机对覆盖现有设置的提示。

可用原厂模拟会话生成的 [A 档与 RICH 示例](results/虚拟SD与读卡/FP2-A-RICH.png) 或 [P 档示例](results/虚拟SD与读卡/FP2-P.png) 试读。两份示例只包含 SHOOT 1–6。[查看识别结果](results/虚拟SD与读卡/识别结果.png)

## 取景、拍摄和原厂回放

![原厂取景屏显与测试图](results/固件色彩与回放/取景.png)

默认测试图含肤色样块、彩条、灰阶与线对。「画面」接受 PNG、JPEG、HEIC、HEIF，最大 32 MiB、6400 万像素，长边最多 16384 像素。导入时按方向和内嵌色彩描述转换为 sRGB，等比适配 3:2，空白处填黑。图片仅在当前应用会话使用，冷重启相机仍保留，退出应用后清除。右上角扫码键继续用于读取设置。

按 COLOR 可在原厂菜单中切换 13 档色彩。模拟器读取固件写入的 [R2Y 色彩矩阵和曲线](results/取景与原厂回放/R2Y.md)，未收到有效配置时保留输入。sRGB 图片与传感器原色不同，标准档也可能过饱和。尚未模拟完整 ISP，不能据此评估真机色准、测光、曝光或白平衡。

在 SHOOT 第 5 页选择「变宽反挤压」。模拟器按 1.01 实际写入的垂直步长和显示窗口调整取景，保留原厂文字和图标比例。STILL 打开后使用 21:9 画幅，较低倍率上下裁切，较高倍率上下留黑。CINE 只调整监看，录制文件保留原比例。

全按和录制由本机编码，拍摄文件不含屏幕文字。JPEG 关闭反挤压时为 3840 × 2560，开启时为 3840 × 1620。视频取正中 16:9 区域，录制静态图像，固定为 1920 × 1080、24 fps、无声 H.264 MOV。

两个独立目录位于 `~/Library/Application Support/FP2 Studio/1002/` 下，分别为 `SD/` 和 `Internal/`。冷启动时从两处 DCIM、CINEMA 建立两份 64 GiB 稀疏 exFAT 镜像，内部 eMMC 尾部另留原厂资源区。拍摄目标由 [记录存储](results/取景与原厂回放/记录存储.png) 决定。回放中将前拨轮向左转三档，到「回放存储选择」后用后拨轮切换，再用前拨轮返回。单独切换回放存储不改变拍摄目标。

使用原厂 1.01 主程序时，在 SD 卡上拍摄后直接按播放键。模拟器在后台生成更新的卡镜像，触发拔卡与插卡中断，等固件重新挂载后送入按键。内置存储及更改过 1002 的固件需点「重启并载入新文件」。机内删除、格式化等更改只作用于临时镜像。换卡或重启会从本机目录重新载入，对应文件可能再次出现。

JPEG 回放中，按 DISPLAY 查看文件信息，再按一次查看亮度和 RGB 直方图。前拨轮向左切换九宫格和日期索引，向右放大，方向键平移。固件选择 JPEG 码流并设置缩放、裁切和显示地址。模拟器按这些地址读写图像，文字、图标和直方图均由固件绘制。详情页的部分拍摄参数缺失。

新录 MOV 支持固件封面、信息和缩略图。机内连续播放尚未接通。右上角存储图标 →「本机预览」可单独播放文件。旧版文件可能无法在机内回放。

[实测与截图](results/固件色彩与回放/README.md) · [旧版虚拟 SD 与扫码](results/虚拟SD与读卡/README.md)

## 设置与待机

应用会自动保存原厂程序已经确认的设置。退出再开或点击右上角重新启动，会重新运行原厂程序并恢复配置。无需选择 AEL。验证过的设置包括简体中文、[距离单位](results/重启后距离单位.png)、A 档和[色彩模式](results/重启后色彩模式.png)。

配置文件位于 `~/Library/Application Support/FP2 Studio/1002/fp2-1002.settings`。模拟器用虚拟非易失存储保留 1002 自己维护的 13,808 字节设置区，执行版本、长度、内容和完整性检查。遇到文件损坏或目录不可写会提示，不覆盖原文件。同一时间仅首个应用实例写入设置。用于诊断的独立 bridge.py 默认不访问用户配置。诊断模式和无写入权限的次窗口使用临时目录。

## 运行条件

本机版从当前项目读取 [FP2-VM/native](FP2-VM/native) 中的虚拟机与 Python 环境，以及 [原厂分段](../FP2-Analysis/output/FP2_V101_完整提取/segments/)。请保持 FP2-Emulator 和 FP2-Analysis 两个文件夹同级。「原厂资料」是指向分析目录的相对链接。单独移动开发版 app 会失去相对路径。无需联网或连接相机。关闭窗口会退出两台虚拟机。通常闲置 12 秒会暂停两个虚拟时钟，按键自动唤醒。图片预处理使用 macOS Vision 和 Core Image。虚拟拍摄依赖本机 FFmpeg。

机身使用 [Sigma_FP2.glb](output/FP2_GLB/Sigma_FP2.glb)。parts.py 和 tilt.py 按[合拢 STEP](原厂资料/Sigma_FP2_ver1.STEP) 与 [90° STEP](原厂资料/Sigma_FP2_LCD90degree_without_cover_ver1.STEP) 的面分组重组模型，含 583,102 个三角形。LCD 面板和支撑臂分别按铰轴转动，支撑臂的中间角度按两个端点线性插值。拨杆行程按槽长与帽宽估算。机顶电源控制本地会话，镜头释放键仅做机械演示。

[机顶](results/机顶丝印.png)、[后排按键](results/下排丝印.png)与[侧面 USB 标识](results/侧面10G.png)使用[原厂中文手册](原厂资料/FP2_SC.pdf)第 21 页的矢量轮廓，按机身照片和模型尺寸定位。新丝印与机身颗粒分别使用两套 UV。重建时用 .checks/cadenv/bin/python 执行 markings.py 和 tilt.py 可重新生成丝印及翻屏缓存，再执行 python3 parts.py 生成分件模型。

屏幕由原厂 1002 主程序与 2000 副控的本地 QEMU 会话驱动。Three.js 读取 1024 × 682 的 BGRA 屏显层，不绘制菜单文字或代替固件处理设置。设置图片由本机定位及矫正后送入 1600 × 804 灰度取景缓冲，内容校验、选择与写入均由 1002 完成。录像计时和单独的本机文件预览由应用处理。尚未验证所有菜单选项。

开发时在此目录执行 ./build.sh 重建窗口。若修改原厂虚拟机的外设模型，在 FP2-VM/native 目录执行 sh board.sh。保留相同的 .venv 和 .build。原始模型与固件均未写入。Three.js 许可见 web/vendor/LICENSE。

## 启动和按键

Studio 在本机校验已解出的 1002.cpio，并将相同的原厂文件系统交给客体 Linux。缓存缺失或校验失败会从已校验的 1002 分段重新解压。仅临时设备树的 initrd 长度和结束位置随之调整。虚拟 eMMC 按 64 KiB 预读连续块，复位、写入和下一条命令都使缓存失效。

原厂菜单切换会等待影像和音频处理。模拟器为 B2R、R2Y、降噪和缩放模块提供帧边界，并模拟音频时钟和 DMA 中断。音频采集时序按 48 kHz 估算，未使用电脑麦克风。机身操作音效在本机单独合成。虚拟机收到首帧后开始扫描按键，切换页面时给原厂程序留出安装新按键处理器的时间。

1.2 使用多线程 TCG，按原厂消抖与派发状态缩短按键周期。机身 MENU、QS、MODE、COLOR、DISPLAY 与放大画面的 MENU、四方向在按下时立即发送，移开指针不会撤销。确认、录制及拨轮点击保留松手判定。

开关机画面使用本机 FP2 1.01 资源。模拟器在三维 LCD 上播放，随屏幕翻折和放大。冷启动时 Σ 保留到固件首帧，待机唤醒显示约半秒。操作按键可以提前结束开机显示。开关机动画不会改变相机菜单或虚拟 SD 内容。

## 验证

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
