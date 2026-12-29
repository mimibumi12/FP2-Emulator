# FP2 Studio 1.2

[正式版 1.2 验证](results/正式版1.2/README.md) · [1.1 固件切换与响应速度实测](results/固件切换/README.md) · [FP2 Analysis](https://github.com/mimibumi12/FP2-Analysis)

本仓库保存模拟器源码、机身模型、测试与打包脚本。开发版依赖同级 FP2-Analysis 中的本地固件资料、Python 环境及已构建的 QEMU。仅克隆两个仓库还不能启动应用。独立包、应用、原厂资料和构建缓存留在本机。下文涉及这些文件的链接仅在本地工作区可用。带有 `.redacted` 的记录已移除本机路径。

[本机 Apple 芯片 Mac 独立包](output/FP2-Studio-1.2-Mac-Apple-Silicon.zip) · [保留的 1.1 包](output/FP2-Studio-1.1-Mac-Apple-Silicon.zip)

1.2 沿用正式版 1.1 的设置、固件库和虚拟 SD 卡。升级前请退出旧版。FP2 Studio Lab 的资料仍在独立目录中。

双击本目录里的 **FP2 Studio.app**，等待左上角显示「运行中」。初次启动需加载原厂固件，约需数秒。启动时点击 MENU，首帧就绪后会自动送入相机。机背默认合拢。虚拟 SD 卡会在启动时自动挂载，点右上角卡片图标可在 Finder 打开保存目录。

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
| 回放 | 点机背左下方的播放键。左右键、拨轮或下方箭头切换文件，OK 播放或暂停。再次点播放键、MENU 或关闭按钮返回。 |
| 按键提示 | 点击左下角显示各键位置，右上角问号查看操作说明。 |

按键的按下与回弹、拨杆到位和拨轮过档使用本地合成的机械音效。快速转动时，拨轮按每圈 24 档反馈，菜单刷新取决于原厂程序的处理速度。

**简体中文**　从默认日文拍摄界面进入 MENU，停在最初的 SHOOT 标签时，依次点击后拨轮的左、下、下、确认、确认、上、右、确认。点 MENU 返回，再点上、上、右可回到第一张拍摄菜单。

![按住快门拖动全按](results/虚拟SD与读卡/拖动快门.png)

## 更换固件

点击右上角「固件」（窄窗口显示芯片图标）→「导入固件」，选择文件或目录。导入完成后先核对名称和编号，再点「切换并重启」。录像期间须先结束录像。再次打开固件管理，选择内置 FP2 1.01 即可切回。每次重新打开应用都从内置版启动。

- **官方升级包**　仅识别原厂 FP2 1.01 BIN。应用核对整个文件的 SHA-256 后，用本机已经提取并校验的同版分段建立独立副本。其他版本的升级包尚未适配。
- **自定义副本**　请选择包含 `1002.bin`、`2000.bin`、`3004.bin` 的目录或其上一级（子目录名须为 `segments`）。实验性支持 1.01 同布局的等长主程序改动和能完整解码的图标。副控、启动段、主程序开头 64 KiB、内核、文件系统和设备树须保持原版。导入校验不能保证程序行为正确，请只运行可信来源的副本。

已导入的三个分段按内容去重，保存在 `~/Library/Application Support/FP2 Studio/1002/Firmware/`。更改源文件后需重新导入。每份内容有独立的 `Profiles/<编号>/` 设置目录，原厂设置路径不变，各版本共用虚拟 SD 卡。首次启动导入版若 40 秒内没有出画，会提示超时，可切回内置。只读窗口不能导入。

## 读取设置图片

进入 SYSTEM → 管理设置 → 读取设置，点击右上角「选择图片」。也可以先点扫码图标选择图片，再进入读取页。照片只在本机处理。支持 PNG、JPEG、HEIC 和 HEIF，最多 16 MiB、6400 万像素。请选仅包含一个清晰 FP2 设置码的图片。

原厂程序识别后会显示名称和登记目标。选择 M/S/A/P 或 C1–C6 并确认，在原厂确认页选择执行才会应用。若想只看预览，可按 MENU 退出。选取含 SYSTEM 的码时，请留意相机对覆盖现有设置的提示。

可用原厂模拟会话生成的 [A 档与 RICH 示例](results/虚拟SD与读卡/FP2-A-RICH.png) 或 [P 档示例](results/虚拟SD与读卡/FP2-P.png) 试读。两份示例只包含 SHOOT 1–6。[查看识别结果](results/虚拟SD与读卡/识别结果.png)

## 拍摄和虚拟 SD 卡

没有连接镜头和光学传感器，拍摄内容为黑场。半按真实送入原厂程序。全按使用本机虚拟拍摄模块，避免 P 档黑场触发 30 秒曝光。当前照片固定为 3840 × 2560 JPEG，视频为 1920 × 1080、24 fps、无声 H.264 MOV。格式、分辨率及编码参数暂时不随原厂菜单改变。

文件保存在 `~/Library/Application Support/FP2 Studio/1002/SD/`，按手册示例分别放入 DCIM 的日期子目录和 CINEMA。回放直接读取这些文件，关闭应用后保留。每次冷启动，模拟器把已保存的文件载入独立 64 GiB 稀疏 exFAT 卡镜像。机身程序通过 SDHCI 识别该镜像。当前会话新拍的内容可立即回放，下次冷启动才进入原厂程序所见的卡镜像。客体格式化和删除不会改动 Finder 中的文件。相机菜单自行生成的文件目前留在临时镜像内。

[查看本轮测试和拍摄样例](results/虚拟SD与读卡/README.md)

## 设置与待机

应用会自动保存原厂程序已经确认的设置。退出再开或点击右上角重新启动，会重新运行原厂程序并恢复配置。无需选择 AEL。验证过的设置包括简体中文、[距离单位](results/重启后距离单位.png)、A 档和[色彩模式](results/重启后色彩模式.png)。

配置文件位于 `~/Library/Application Support/FP2 Studio/1002/fp2-1002.settings`。模拟器用虚拟非易失存储保留 1002 自己维护的 13,808 字节设置区，执行版本、长度、内容和完整性检查。遇到文件损坏或目录不可写会提示，不覆盖原文件。同一时间仅首个应用实例写入设置。用于诊断的独立 bridge.py 默认不访问用户配置。诊断模式和无写入权限的次窗口使用临时目录。

## 运行条件

本机版从当前项目读取 [FP2-VM/native](FP2-VM/native) 中的虚拟机与 Python 环境，以及 [原厂分段](../FP2-Analysis/output/FP2_V101_完整提取/segments/)。请保持 FP2-Emulator 和 FP2-Analysis 两个文件夹同级。「原厂资料」是指向分析目录的相对链接。单独移动开发版 app 会失去相对路径。无需联网或连接相机。关闭窗口会退出两台虚拟机。通常闲置 12 秒会暂停两个虚拟时钟，按键自动唤醒。图片预处理使用 macOS Vision 和 Core Image。虚拟拍摄依赖本机 FFmpeg。

机身使用 [Sigma_FP2.glb](output/FP2_GLB/Sigma_FP2.glb)。parts.py 和 tilt.py 按[合拢 STEP](原厂资料/Sigma_FP2_ver1.STEP) 与 [90° STEP](原厂资料/Sigma_FP2_LCD90degree_without_cover_ver1.STEP) 的面分组重组模型，含 583,102 个三角形。LCD 面板和支撑臂分别按铰轴转动，支撑臂的中间角度按两个端点线性插值。拨杆行程按槽长与帽宽估算。机顶电源控制本地会话，镜头释放键仅做机械演示。

[机顶](results/机顶丝印.png)、[后排按键](results/下排丝印.png)与[侧面 USB 标识](results/侧面10G.png)使用[原厂中文手册](原厂资料/FP2_SC.pdf)第 21 页的矢量轮廓，按机身照片和模型尺寸定位。新丝印与机身颗粒分别使用两套 UV。重建时用 .checks/cadenv/bin/python 执行 markings.py 和 tilt.py 可重新生成丝印及翻屏缓存，再执行 python3 parts.py 生成分件模型。

屏幕由原厂 1002 主程序与 2000 副控的本地 QEMU 会话驱动。Three.js 读取 1024 × 682 的 BGRA 屏显层，不绘制菜单文字或代替固件处理设置。设置图片由本机定位及矫正后送入 1600 × 804 灰度取景缓冲，内容校验、选择与写入均由 1002 完成。录像计时和媒体回放由应用处理。尚未验证所有菜单选项。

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

前五项复核存储、按键、待机、CINE 模式、六次冷启动恢复、虚拟卡和二维码。其余测试验证固件导入、修改版与内置版来回切换、按键延迟与逐帧匹配，以及使用模拟文件选择和接口的 WebKit 界面交互。

窗口测试使用 Playwright WebKit。power_ui.cjs 和 window_latency.cjs 可以将解压后的 app 路径作为首个参数。tests/upgrade.py 接收 1.1、1.2 两个独立版 app 路径并在同一个临时主目录中先后启动。
