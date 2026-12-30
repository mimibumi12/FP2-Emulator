# FP2 Studio

在 Mac 上操作一台虚拟的 SIGMA fp2。转动三维机身、翻开屏幕、拨动拨轮，菜单和设置由你导入的 FP2 1.01 原厂固件控制。模拟器在本机运行，无需连接相机。

**FP2 Studio 1.5.0**　打开模拟器后，点击右上角「选择固件」，选取适马 FP2 1.01 原厂完整固件 [`FP2_V101.BIN`](https://www.sigma-global.com/en/support/firmware/fp2/)。安装包不含固件。

适用于 **Apple 芯片 Mac，macOS 15 或更高版本**。这是非官方模拟器，应用采用本地签名，未经 Apple 公证。

**[下载 FP2 Studio 1.5.0 · Mac ZIP](https://github.com/mimibumi12/FP2-Emulator/releases/download/v1.5.0/FP2-Studio-1.5.0-Mac-Apple-Silicon.zip)**　·　[发布说明](https://github.com/mimibumi12/FP2-Emulator/releases/tag/v1.5.0)　·　[SHA-256 校验文件](https://github.com/mimibumi12/FP2-Emulator/releases/download/v1.5.0/SHA256SUMS.txt)

![FP2 Studio 模拟器中翻开 45° 的 LCD 和原厂拍摄菜单](results/翻屏45度.png)

## 1.5.0 新增功能

- **虚拟时钟**　首次使用电脑时间，机内可以设置时区和日期。修改时间后，即使关机、拔电池或退出应用，虚拟时钟仍会继续走时。
- **机身与配件**　新增可取出的 BP-91 电池与 256 GiB 虚拟 SD 卡。点击左侧物件可放大、旋转查看，按 Esc 返回，拖回对应仓口即可装入。改进了翻屏、活动肩带环、快门、接口和卡扣的细节，操作音来自实机录音。
- **中英文界面**　右上角 EN / 中文 切换模拟器语言，机身菜单语言由固件独立控制。

**从旧版升级**　原有系统盘和设置会保留。新版首次创建独立的 256 GiB 虚拟卡并载入本机 SD 目录里的兼容文件。旧 64 GiB 卡镜像保留，卡中未导出的文件不会自动迁移。

## 1.4.0 功能回顾

- **同一台虚拟相机**。开机直接载入机身固件，设置、系统盘和 SD 卡随重启保留。旧版 1.3.0 的固件库可继续使用。
- **机身拍照和回放**。STILL 全按由相机程序处理，模拟器提供虚拟传感器和 JPEG 编码硬件。机身负责封装照片、写卡并绘制回放画面。建议先用全幅 JPEG、SD 卡和 S 档 1/15 秒测试。
- **持久化存储**。首次建立虚拟盘时会导入旧版本机目录中的兼容媒体。已有盘直接挂载。照片会导出到本机，遇到同名文件会保留原件。
- **虚拟升级流程**。机身的 SYSTEM 第 5 页可检查相机固件。公开版首次创建的虚拟卡使用你导入的原厂 1.01 文件，同版文件不会触发新版升级。此前演示的 1.01.3290、0.75X 和 9:8 来自独立的本地实验，公开包不含该镜像。

[使用说明](experiments/studio140/公开版说明.txt) · [公开版构建与校验](experiments/studio140/PUBLIC.md)

## 第一次使用

1. **打开应用**　解压 ZIP，将 `FP2 Studio.app` 拖到「应用程序」并打开。升级时请先退出旧版，原有设置、固件库和虚拟 SD 卡会保留。
2. **导入固件**　主窗口会先显示三维机身。点击右上角「选择固件」，选取 `FP2_V101.BIN` 并点「导入并启动」。应用校验文件大小和 SHA-256，再创建虚拟机身系统盘。无需拆分文件或保留下载目录里的原件。
3. **打开菜单**　等左上角显示「运行中」，点击机背的 **MENU**。用后拨轮四个方向移动，点中心确认。双击屏幕外框可同时操作机顶和机背。

**切换简体中文**　初始菜单为日文。从首次打开的 **SHOOT** 标签开始，依次按后拨轮的 **左 → 下 → 下 → 确认 → 确认 → 上 → 右 → 确认**。[查看中文菜单](results/虚拟SD与读卡/中文菜单.png)

<details>
<summary>打不开应用，或窗口显示「未加载固件」</summary>

- 如果 macOS 提示无法验证开发者，请先核对下载来源及 SHA-256。确认信任后，可在「系统设置 → 隐私与安全性」中找到 FP2 Studio，选择「仍要打开」。
- 首次导入只接受未修改的 FP2 1.01 完整固件。取消选择会留在主窗口，仍可旋转机身和翻屏。副本缺失或损坏时，点击右上角「选择固件」重新导入即可。
- 本机原厂固件保存在 `~/Library/Application Support/FP2 Studio/1002/Original/FP2_V101.BIN`。已有有效 1.01 完整 BIN 时自动加载。仅有旧分段时需选择一次完整 BIN。

</details>

## 操作机身

| 想做什么 | 操作 |
| --- | --- |
| 观察机身 | 拖动机身旋转时保持缩放比例，滚轮缩放。底栏可切换背面、顶部和正面，点缩放百分比复位。 |
| 翻开屏幕 | 在背面视角上下拖动 LCD 外框调整 0° 至 90°。双击外框或点「屏幕」切换到上方机顶、下方机背的双视图，再次切换恢复原视角和翻屏角度。 |
| 翻页和选项 | 在顶部视角滚动快门外圈的前拨轮翻页。滚动后拨轮选择项目，点中心确认。 |
| 半按和全按 | 按住快门即半按，原地松开会结束半按。保持按住，拖到「按下快门」浮钮再松开才会全按。[查看手势](results/虚拟SD与读卡/拖动快门.png) |
| 拍照和录像 | 用机顶拨杆切换 STILL 和 CINE。STILL 全按拍照，CINE 全按或点 REC 开始录像，再次操作停止。 |
| 回放文件 | 点机背左下方播放键，左右切换文件。取出虚拟卡后，录像可在 SD 侧栏的「本机导出」中点开播放。 |
| 待机和唤醒 | 拨动机顶电源开关。待机后再开机回到原页面，退出 Mac 应用则结束会话。 |

关机后仍可以试按机身按键、拨杆、快门和拨轮。普通动作只产生机械反馈，开机时只同步 CINE／STILL 拨杆的最终位置。按住镜头释放键可看到卡口定位柱缩回。两侧肩带环随转动惯性摆动。

将机底转向自己，点按或沿槽滑动 LOCK 打开电池盖。打开盖板仍有供电。点白色卡扣弹起电池，触点脱离即熄屏并结束虚拟机。再点一次将电池取到左侧。将电池拖回仓口，自动对齐后松手装入，再点盖板合盖。无电池时仍能拨动电源开关，只有电池装到位且开关在 ON 时才开机。装回后从虚拟系统盘冷启动。点右上角「？」查看操作说明。

**SD 卡侧栏**　打开电池盖，按一下 SD 卡弹出，再点一次取下。取卡后点击右上角 SD 浏览目录。结束录像并回到取景后，可将原厂 1.01 完整 BIN 拖到侧栏，也可以点选文件。确认「写卡并重启」后，模拟器校验文件，在 APFS 副本上写入根目录的 `FP2_V101.BIN` 并回读，校验通过才更换虚拟卡。机身升级仍需在 SYSTEM → 固件更新 → 相机中确认。点 DCIM 里的照片可直接预览卡内文件。有导出影像时，点「本机导出」中的文件可预览本机照片或播放录像。

<details>
<summary>用设置码导入相机设置</summary>

进入 SYSTEM → 管理设置 → 读取设置，点击右上角「选择图片」。也可以先点扫码图标选择图片，再进入读取页。照片只在本机处理。支持 PNG、JPEG、HEIC 和 HEIF，最多 16 MiB、6400 万像素。请选仅包含一个清晰 FP2 设置码的图片。

原厂程序识别后会显示名称和登记目标。选择 M/S/A/P 或 C1–C6 并确认，在原厂确认页选择执行才会应用。若想只看预览，可按 MENU 退出。选取含 SYSTEM 的码时，请留意相机对覆盖现有设置的提示。

可用原厂模拟会话生成的 [A 档与 RICH 示例](results/虚拟SD与读卡/FP2-A-RICH.png) 或 [P 档示例](results/虚拟SD与读卡/FP2-P.png) 试读。两份示例只包含 SHOOT 1–6。[查看识别结果](results/虚拟SD与读卡/识别结果.png)

</details>

<details>
<summary>保存设置、切换固件和查找本机文件</summary>

在右上角「固件」中选择「导入固件」，核对名称和编号后点「切换并重启」。请先结束录像并返回取景画面。重新打开应用时会加载机身已安装的固件。模拟器不会向相机写入固件。

- **单独导入主程序**　选择完整提取目录中的 `images/1002/01_main.bin` 或其同布局副本。仅替换 1002 的第二个 MILBEAUT 块载荷。选择 0002 下的同名文件会被拒绝。
- **单独导入图标**　选择 `resources/3004` 目录。目录须含原厂 `header.bin` 和等长的 `part_1.bin`、`part_2.bin`、`part_3.bin`。单独导入一项时，其他分段使用原厂 1.01，和当前运行的副本无关。
- **同时导入主程序和图标**　请选择包含 `1002.bin`、`2000.bin`、`3004.bin` 的目录或其上一级（子目录名须为 `segments`）。实验性支持 1.01 同布局的等长主程序改动和能完整解码的图标。副控、启动段、主程序开头 64 KiB、内核、文件系统和设备树须保持原版。导入校验不能保证程序行为正确，请只运行可信来源的副本。

本机资料位于 `~/Library/Application Support/FP2 Studio/1002/`。

| 位置 | 内容 |
| --- | --- |
| `fp2-rtc.offset` | 相机设置目录内的时钟偏移，按秒保存。 |
| `fp2-1002.settings` | 默认固件已确认的设置，退出后保留。 |
| `Firmware/` 和 `Profiles/` | 按内容去重的固件副本，以及各副本独立的设置。修改源文件后需重新导入。 |
| `SD/` 和 `Internal/` | 本机媒体与导出副本，照片在 `DCIM`，录像在 `CINEMA`。 |
| `Native3290/` | 机身系统盘、持久化虚拟 SD 卡和升级前快照。请勿在运行时直接编辑镜像。 |

应用会自动保存已确认的设置，例如[距离单位](results/重启后距离单位.png)和[色彩模式](results/重启后色彩模式.png)。只有首个应用窗口会写入设置。文件损坏或目录不可写时，应用会提示并保留原文件。导入的副本若 40 秒内没有出画，可切回默认版本。

</details>

## 版本对照

[历史版本 v1.2.0 源码](https://github.com/mimibumi12/FP2-Emulator/tree/v1.2.0) 保留供对照。下表列出 1.3.0 的主要变化。

| 功能 | 历史版本 v1.2.0 | 正式版 v1.3.0 |
| --- | --- | --- |
| 第一次启动 | 选择含 `1002.bin`、`2000.bin` 和 `3004.bin` 的原厂分段目录 | 直接选择 `FP2_V101.BIN` |
| 取景与拍摄 | 以黑场练习拍摄流程 | 可选测试图、黑场或本机图片，支持色彩模式和反挤压预览 |
| 存储 | 虚拟 SD 卡 | SD 卡和内部存储独立，机内删除、格式化结果跨重启保留 |
| 触控 | 拖动画面翻屏 | 点选或拖动对焦框，回放时滑动翻页。拖动外框翻屏，双击外框或点底栏「屏幕」切换双视图 |
| 电平表 | 无输入 | 在「画面」中启用双声道测试信号，切到 CINE 后按 DISPLAY 查看 |
| 照片回放 | 应用读取本机文件 | 固件控制选片、放大、九宫格和直方图 |
| 视频回放 | 应用播放无声 MOV | 机内显示封面、信息和缩略图，连续播放请在「本机导出」中点开录像 |

两版均由 Mac 编码拍摄文件。模拟器没有真实镜头和传感器，无法据此判断真机的曝光、对焦或色准。

| 1.3.0 取景 | 1.3.0 回放 |
| --- | --- |
| ![测试图与固件取景信息](results/固件色彩与回放/取景.png) | ![固件绘制的亮度与 RGB 直方图](results/固件色彩与回放/直方图.png) |

[触控与双存储实测](results/触控与虚拟外设/README.md) · [半按与反挤压实测](results/半按与反挤压/README.md) · [色彩与回放实测](results/固件色彩与回放/README.md) · [虚拟 SD 卡与扫码](results/虚拟SD与读卡/README.md)

[固件分析集成的验证与限制](results/固件分析集成/README.md)

<details>
<summary>1.3.0 的取景、色彩与反挤压</summary>

打开右上角「画面」选择图片。按 COLOR 后用上下键切换模式，按 OK 确认。

默认测试图含肤色样块、彩条、灰阶与线对。「画面」接受 PNG、JPEG、HEIC、HEIF，最大 32 MiB、6400 万像素，长边最多 16384 像素。导入时按方向和内嵌色彩描述转换为 sRGB，等比适配 3:2，空白处填黑。图片仅在当前应用会话使用，冷重启相机仍保留，退出应用后清除。右上角扫码键继续用于读取设置。

原厂菜单提供 13 档色彩。模拟器读取固件写入的 [R2Y 色彩矩阵和曲线](results/取景与原厂回放/R2Y.md)，选择黑白并确认，进入 SHOOT 第 3 页的「滤镜效果」可切换[关闭、红、橙、黄、绿、蓝](results/固件分析集成/色彩.md)。画面按 CC0 的三通道系数与裁切上限处理。未收到有效配置时保留输入。sRGB 图片与传感器原色不同，标准档也可能过饱和。尚未模拟完整 ISP，不能据此评估真机色准、测光、曝光或白平衡。

在 SHOOT 第 5 页选择「变宽反挤压」。模拟器按 1.01 实际写入的垂直步长和显示窗口调整取景，保留原厂文字和图标比例。STILL 打开后使用 21:9 画幅，较低倍率上下裁切，较高倍率上下留黑。CINE 只调整监看，录制文件保留原比例。

全按和录制由本机编码，拍摄文件不含屏幕文字。JPEG 关闭反挤压时为 3840 × 2560，原厂八档开启时为 3840 × 1620。视频取正中 16:9 区域，录制静态图像，固定为 1920 × 1080、24 fps、无声 H.264 MOV。

</details>

<details>
<summary>1.3.0 的双存储与原厂回放</summary>

进入 SYSTEM 第 1 页的「记录存储」选择 SD 卡或内部存储。暂不支持 USB 存储设备。

两个独立目录位于 `~/Library/Application Support/FP2 Studio/1002/` 下，分别为 `SD/` 和 `Internal/`。1.5.0 使用 256 GiB 虚拟 SD 卡和 64 GiB 内部存储，内部 eMMC 尾部另留原厂资源区。拍摄目标由 [记录存储](results/取景与原厂回放/记录存储.png) 决定。回放中将前拨轮向左转三档，到「回放存储选择」后用后拨轮切换，再用前拨轮返回。单独切换回放存储不改变拍摄目标。

在 SYSTEM → 文档名 / 编号中，STILL 的「文档编号」与 CINE 的「剪辑编号」分别影响本机编码器。「顺序」按两盘已有文件续号。「自动重设」在当前盘续号，照片仅计当天的文件，录像仅计当前相机 ID 和卷号。可在 CINE 的同一菜单中修改相机 ID 和卷号，按 OK 确认。机内预览编号可能与最终文件名不同。模拟器不保存已从本机目录移除的文件编号。

原厂 1.01、仅改图标的副本，以及只改了已核验菜单文字的兼容副本，拍到 SD 卡后可直接按播放键。模拟器在后台生成更新的卡镜像，触发拔卡与插卡中断，等固件重新挂载后送入按键。录像时关机也会通知更新。内置存储及未通过 SD 兼容检查的副本需点「重启并载入新文件」。机内删除和格式化对已载入的影像生效，换卡与重启后仍保留。原件继续占用 Mac 存储空间。两盘分别以 `.SD-removed.json` 和 `.Internal-removed.json` 记录移除项，电脑上的原件不变。

点机背左下方的播放键进入回放。左右键翻页，DISPLAY 切换信息，MENU 进入 PLAY 菜单。半按快门或再按播放键回到取景。画面先恢复，原厂拍摄信息随后出现。

JPEG 回放中，按 DISPLAY 查看文件信息，再按一次查看亮度和 RGB 直方图。前拨轮向左切换九宫格和日期索引，向右放大，方向键平移。固件选择 JPEG 码流并设置缩放、裁切和显示地址。模拟器按这些地址读写图像，文字、图标和直方图均由固件绘制。详情页的部分拍摄参数缺失。

新录 MOV 支持固件封面、信息和缩略图。机内连续播放尚未接通。取出虚拟卡后，点右上角 SD →「本机导出」，点录像文件即可播放。旧版文件可能无法在机内回放。

</details>

## 开发与验证

[模拟器功能边界](AGENTS.md) · [虚拟机与外设](FP2-VM/native) · [三维界面](web) · [测试脚本](tests) · [Three.js 许可](web/vendor/LICENSE)

两台 QEMU 虚拟机分别运行 1002 主程序和 2000 副控。Three.js 将固件输出的 1024 × 682 画面贴到三维 LCD 上。机身按键向虚拟机发送输入，菜单文字、选项和设置由固件处理。

**仅克隆仓库无法直接运行开发版。** `main` 依赖原厂完整固件、Python 虚拟环境、已构建的 QEMU 和 FFmpeg。

<details>
<summary>本地构建、机身模型与启动过程</summary>

独立版直接读取完整 BIN。部分分析脚本及回归测试仍使用同级的 `FP2-Analysis` 目录，参考分段位于 `../FP2-Analysis/output/FP2_V101_完整提取/segments/`。原厂资料及 `FP2-VM/native` 下的 `.venv` 和 `.build` 均需另行准备。

使用持久化系统盘时，虚拟时钟会在没有按键输入时继续运行，以便机身完成写入。设置码图片由 macOS Vision 和 Core Image 处理，再交给原厂程序识别。

在仓库根目录运行 `./build.sh` 重建窗口。修改外设模型后，在 `FP2-VM/native` 下运行 `sh board.sh`。开发版应用依赖相对路径，请保留在项目目录中。

机身以 [Sigma_FP2.glb](output/FP2_GLB/Sigma_FP2.glb) 为基础。`parts.py` 和 `tilt.py` 根据合拢与翻开 90° 两份 STEP 文件的面分组重建 [分件模型](model.glb)，含 697,021 个三角形。LCD 面板和支撑臂分别按铰轴转动，支撑臂的中间角度按两个端点线性插值。拨杆行程按槽长与帽宽估算。机顶电源控制本地会话，镜头释放键仅做机械演示。

[机顶](results/机顶丝印.png)、[后排按键](results/下排丝印.png)与[侧面 USB 标识](results/侧面10G.png)使用原厂中文手册第 21 页的矢量轮廓，按机身照片和模型尺寸定位。新丝印与机身颗粒分别使用两套 UV。重建时用 `.checks/cadenv/bin/python` 执行 `markings.py` 和 `tilt.py` 生成丝印及翻屏缓存，再执行 `python3 parts.py` 生成分件模型。

Studio 在本机校验已解出的 `1002.cpio`，并将相同的原厂文件系统交给客体 Linux。缓存缺失或校验失败会从已校验的 1002 分段重新解压。仅临时设备树的 initrd 长度和结束位置随之调整。虚拟 eMMC 按 64 KiB 预读连续块，复位、写入和下一条命令都使缓存失效。

原厂菜单切换会等待影像和音频处理。模拟器为 B2R、R2Y、降噪和缩放模块提供帧边界，并模拟音频时钟和 DMA 中断。音频采集时序按 48 kHz 估算，未使用电脑麦克风。机身操作音效来自仅做轻微低频处理的实机录音，在本机单独播放。虚拟机收到首帧后开始扫描按键，切换页面时给原厂程序留出安装新按键处理器的时间。

1.2 使用多线程 TCG，按原厂消抖与派发状态缩短按键周期。机身 MENU、QS、MODE、COLOR、DISPLAY、PLAY 在按下时立即发送，移开指针不会撤销。确认、录制及拨轮点击保留松手判定。

开关机画面使用本机 FP2 1.01 资源。模拟器在三维 LCD 上播放，随屏幕翻折和视角切换。冷启动时 Σ 保留到固件首帧，待机唤醒显示约半秒。操作按键可以提前结束开机显示。开关机动画不会改变相机菜单或虚拟 SD 内容。

</details>

<details>
<summary>回归测试命令</summary>

[1.2 本地构建测试](results/正式版1.2/README.md) · [1.1 固件切换与响应实测](results/固件切换/README.md)

历史测试记录中的独立包路径和校验值对应当时的本机构建。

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
FP2-VM/native/.venv/bin/python -B tests/storage_naming.py
FP2-VM/native/.venv/bin/python -B tests/native_playback.py
FP2-VM/native/.venv/bin/python -B tests/playback_histogram.py
FP2-VM/native/.venv/bin/python -B tests/playback_resize.py
FP2-VM/native/.venv/bin/python -B tests/sd_exchange.py
FP2-VM/native/.venv/bin/python -B tests/movie_cover.py
node tests/scene_ui.cjs
FP2-VM/native/.venv/bin/python -B tests/qr_roundtrip.py
FP2-VM/native/.venv/bin/python -B tests/firmware_store.py
FP2-VM/native/.venv/bin/python -B tests/firmware_session.py
python3 tests/public_import.py "/path/to/FP2 Studio.app" 原厂资料/FP2_V101.BIN
FP2-VM/native/.venv/bin/python -B tests/menu_storage.py
FP2-VM/native/.venv/bin/python -B tests/latency.py
FP2-VM/native/.venv/bin/python -B tests/keys.py
node tests/first_launch.cjs
node tests/firmware_ui.cjs
node tests/press_ui.cjs
node tests/power_ui.cjs
node tests/window_latency.cjs
```

这些测试复核存储、按键、待机、CINE 模式、六次冷启动恢复、双存储、图像来源、色彩、原厂回放、二维码、固件导入、修改版与原厂版来回切换、按键延迟与逐帧匹配，以及使用模拟文件选择和接口的 WebKit 界面交互。

窗口测试使用 Playwright WebKit。power_ui.cjs 和 window_latency.cjs 可以将解压后的 app 路径作为首个参数。tests/upgrade.py 接收 1.1、1.2 两个独立版 app 路径并在同一个临时主目录中先后启动。

</details>
