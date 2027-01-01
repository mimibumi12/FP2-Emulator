# LUMIX S 18–40 mm F4.5–6.3

[三维模型](S-R1840.glb) · [产品视图](hero.png) · [正面](front.png) · [六档变焦](zoom.png) · [收纳](parked.png) · [拨杆](slider.png) · [刻度](top.png) · [卡口](rear.png) · [装机 40 mm](preview/FP2-S-R1840-tele.jpg)

用于 FP2 Studio 的分件模型，默认 18 mm、AF。GLB 单位为米，卡口接触面圆心在原点，局部 +Z 指向镜头前方，+Y 指向变焦基准点。外观模型只用于显示和定位操作部件。镜头识别由模拟器硬件和固件负责。

| 尺寸或结构 | 来源 |
| --- | --- |
| 最大径 67.9 mm、收纳长度 40.9 mm、滤镜口径 62 mm、七片光圈 | [松下规格](https://panasonic.jp/dc/products/S-R1840/spec.html) |
| 双级伸缩，外筒在拍摄区间基本保持不动 | [松下开发记录](https://note.com/lumix_magazine/n/nef61292c9c89)与[五档同机位对照](https://asobinet.com/review-lumix-s-18-40mm-f4-5-6-3-outside/) |
| 镜筒基准、滤镜螺纹和防尘圈 | [松下产品图](https://panasonic.jp/dc/products/S-R1840.html)、[侧视图](https://shop.panasonic.com/cdn/shop/files/S-R1840_side3.jpg?v=1728335643&width=1200)、[卡口图](https://shop.panasonic.com/cdn/shop/files/S-R1840_side2.jpg?v=1728335643&width=1200)、[前组实拍](https://www.fujiya-camera.co.jp/shop/g/gC2120134762273/) |
| 卡口、十枚触点与锁销孔 | 对齐本项目 [FP2 机身模型](../assets/model.glb)，锁销孔圆心约 (−21.2194, −17.8052) mm，接触面在 Z = −4.25 mm |

### 变焦与拨杆

本次以八张实拍为准。图 1 以 40 mm 对齐基准线，图 2、3、8 校对展开外形，图 4 校对前组，图 5、6、7 校对收纳状态、握环和拨杆。参考图中的镜头盖、后盖、机身卡口座和标注未并入镜头。保留 FP2 原有机身和触点位置。

图 4 的前缘半径约 285 像素。以此为基准，铭牌外径、可见玻璃直径、内圈直径占比分别约 78.6%、48.1%、21.1%，新版 GLB 对应 78.8%、47.7%、21.5%。筒身分为粗颗粒固定座、细纹双环、两级缎面套筒与黑色前缘，叠加纹理法线和粗糙度贴图。前组四层曲面和后镜片使用 glTF 薄膜干涉材质（KHR_materials_iridescence）。[转动预览](preview/FP2-S-R1840-coating.mp4)展示了固定棚灯下随视角移动的反光。镀膜参数按外观估算，其他查看器的光照和材质支持会影响显示效果。

| 标尺焦距 | 18 mm | 20 mm | 24 mm | 28 mm | 35 mm | 40 mm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 传感器序号（从 0 起） | 0 | 41 | 87 | 130 | 194 | 236 |
| 变焦环角度 | 0° | 7.65° | 16.55° | 24.9° | 38° | 45.2° |
| 法兰至前缘约 | 68.4 mm | 66.6 mm | 64.3 mm | 62.3 mm | 61.7 mm | 63.4 mm |

- `ZoomRing.extras.scaleStops` 依次为十分之一毫米焦距、绕 +Z 的角度、前筒相对 18 mm 的位移和 V020 输入序号。机械收纳时白点对线，长度 40.9 mm。收纳时向 V020 提供收纳档传感器输入，展开后回到 18 mm。
- 对焦开关按斜拍特写校正。槽口约 9.16 × 5.22 mm，其中 7.29 × 4.60 mm 的整块拨片、凸台与偏置白条组成 `FocusSelector`。底槽固定，拨片沿 +Z 移动约 1.45 mm，白条中心分别对准 MF 和 AF 的独立短标。尺寸根据照片比例估算。
- S 徽标、`18-40` 和 `0.15m/0.49ft[min.]-∞` 按实拍重绘，使用单独的轮廓和间距。灰色圆角底板直接镂出 S 形，露出下层镜筒纹理。按模型展开面计算，字形两侧各留约 2.03 mm。

[镂空徽标](badge.png) · [镜身铭文](inscriptions.png) · [型号与距离特写](type.png) · [AF 档](af.png) · [MF 档](mf.png)
- 展开长度、刻度角、齿数及材质为依据照片估算的外观参数，不能作为制造尺寸。模拟的前组与七叶光圈没有复原镜片处方。

## 本地重建

在本目录使用带 NumPy、Pillow 的 Python 3 环境和 macOS 自带的 Arial 字体。首条命令重建 GLB，第二条可选命令用 Blender 4.5 重新生成各视角及同尺度的六档变焦对照图。

```sh
python3 build_lens.py
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --threads 4 --python preview.py
```

生成器使用毫米建模并在导出时换算为米。生成时逐项检查索引、法线和三角形面积，GLB 内嵌全部材质与纹理，无需联网读取图片。

## FP2 Studio 镜头接入

从 1.6.0 起，在「固件」→「导入固件」中选择[松下原厂镜头固件](https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/ff/dl/r1840.html) `S-R1840V020.zip` 或 `4016V020.plf`。通过校验后退出并重新打开应用，默认机身自动挂载镜头。未导入或使用自定义机身固件副本时以无镜头机身启动。开发版未导入时还会查找 `.local/原厂资料/S-R1840V020.zip`。

- **取景**　启动应用时镜头已装好并展开到 18 mm，拨杆默认在 AF。关机再开机和重新装镜会保留当前拨杆位置。右键拖动平移，滚轮缩放，点百分比复位。操作配件时保留视图比例。双屏可单独平移上、下视图。
- **变焦和收纳**　拖动宽环或用滚轮变焦。18–40 mm 共 237 个传感器位置。拖动时外观直接跟手，镜头程序采样后更新光学投影。18 mm 时点击宽环收纳，或继续向广角端拖过白点。再点展开。[收纳外观](preview/FP2-S-R1840-retracted.png) · [原厂屏幕提示](preview/FP2-S-R1840-retract-lcd.png)
- **装卸**　点击机身正面的镜头释放键，镜头反向旋出，移到左侧。可点击放大查看。将镜头拖回卡口，对准后松手。红点相差约 51.65°，沿轴向压入时按钮与锁销下沉，贴合后转到锁定位，按钮回弹时播放释放键的回弹录音。保留拆下时的收纳状态。[配件位置](preview/FP2-S-R1840-tray.png)
- **对焦**　点击镜头拨杆切换 AF/MF，声音复用机身拨杆录音。前端窄环在两档均可转动。每步 1.5° 为显示映射，原厂程序根据当前模式决定是否驱动镜组。MF 下转环调焦。AF 下按住快门，等待原厂合焦框和提示音，再拖到「按下快门」松手拍照。弱纹理时可能持续搜索，提前松开可能取消拍摄。
- **版本**　进入 SYSTEM → 固件更新 → 镜头。原厂页面会显示 LUMIX S 18-40/F4.5-6.3 和 2.0。卡上未放更新包时，底部会同时提示没有更新文件。

[原厂版本页](preview/FP2-S-R1840-version.png) · [18 mm 取景](preview/FP2-S-R1840-live.png) · [40 mm 取景](preview/FP2-S-R1840-live40.png) · [整机正面](preview/FP2-S-R1840-front.jpg) · [顶部](preview/FP2-S-R1840-top.jpg)

## 测光与合焦核验

FP2 1.01.3288 的 P 档此前总在 30 秒，原因是传感器只发了统计中断，机身读取的亮度为零。现在按机身 SPI0 快门起始行、模拟及数字增益和 SG0 帧行数，在线性空间累积 24 × 16 个窗口。按 +0x3930e0 配置的八个循环 DMA 地址和 +0x392460 的行格式提交，IRQ199 仍由设备触发。此处为灰度测光模型，虚拟光强是估计值。P 档曝光参数由机身决定。

同一台隔离模拟器，18 mm、MF、F4.5、曝光补偿 0，连续拍摄三张灰阶条纹图。标准 ISO 字段取自 ExifIFD。

| 输入灰度 | 快门 | ISO | EV100 |
| --- | --- | --- | --- |
| 210 ± 6 | 1/640 s | 400 | 11.66 |
| 110 ± 6 | 1/125 s | 400 | 9.31 |
| 48 ± 6 | 1/40 s | 1000 | 6.34 |

测试图和导入的图片都作为 500 mm 处的平面。V020 的运行时变焦曲线提供 525 与 420 mm 两点，用倒数距离内插 500 mm 处的编码器参考值。参考值只参与光学模拟。相位统计按 +0x191b40、+0x192080、+0x19259c 的不同采样间距生成，反差窗口按传感器配置投影。独立保存清晰输入，用镜头反馈计算实时散焦，避免屏幕刷新滞后影响下一帧反差。机身下发驱动命令，镜头程序执行并返回位置。

### 120 Hz 相位对焦实测

[对照表与开发复测](measurements/af-s-500mm.csv) · [逐帧记录](measurements/af-s-events.csv) · [测量脚本](../tests/af_timing.py)

FP2 1.01.3288，S-R1840 V020，P 档 AF-S，默认色卡位于虚拟 500 mm 平面。每次在独立临时目录中冷启动，核对镜头处于无穷远，再闭合半按触点。起点为 GPIO 首次采样到闭合，终点为首次提交带绿色标记的 LCD 帧。另查实际像素中的完整边框、原厂绿框寄存器、合焦音 DMA、全按写卡与照片 EXIF。计时不含鼠标传输、实体屏幕和扬声器延迟。

| 焦距 | 旧版绿框 | 新版绿框 | 首条驱动指令 | EXIF 物距 | 电机反向次数 |
| --- | --- | --- | --- | --- | --- |
| 18 mm | 388 / 358 ms | 377 / 233 / 260 ms | 150 / 112 / 124 ms | 444 / 550 / 505 mm | 3 / 1 / 1 |
| 40 mm | 818 / 1742 ms | 430 / 419 / 434 ms | 127 / 145 / 163 ms | 499 / 499 / 506 mm | 1 / 1 / 1 |

旧版两轮，第一轮仅半按。当前构建按 120Hz-A、B、C 排列。高速阶段传感器实测 117.36–119.33 Hz，镜头帧时钟 117.36–119.33 Hz。共 210 个镜头帧脉冲，V020 确认执行两个时隙的有 210 帧。两路时钟的目标间隔为 8.333 ms，实测最长 11.21 ms。09 查询可以在同帧内重复，串行包数单独统计。普通取景维持 30 Hz 配置。

18 mm 的首个目标 7762 接近光学参考 7755，后续修正仍可能偏离。40 mm 有向近端扫描后再反向的过程。反向次数按相邻有效编码差大于 3 步统计，重复目标也保留在表中。两端均未稳定实现一次驱动或 100 ms 合焦。绿框和提示音由机身控制，绿框本身无法证明精确落在 500 mm。

开发阶段的反例也列在表里。18 mm 曾回到 564 mm，超出测试容差。另有首帧含绿色标记但未读到完整边框的记录，未全按时 EXIF 留空。40 mm 曾在回读延迟期间退出，记录停在 1002 +0x17aa70。一次退出未保存完整逐帧日志。已加入待确认中断与串行读回的限时等待。短时复测无法排除高负载下复发。相位斜率、曝光相位和反差响应为模拟参数，结果仅适用于此模拟器和上述输入。

### 早期 50 cm 平面测试（同步优化前）

先前 18 mm 的 0.541 m 是镜头停在编码 7701 后由 V020 换算的结果。500 mm 目标对应约 7755。原先的相位模型对近、远两侧使用相同增益，初次指令接近目标后，返程修正过大。现在按两侧扫描分别估计增益，按焦段调整反差响应宽度。测距标尺、主体距离和原厂程序的合焦判定保持独立。

在隔离的 1.01.3288 模拟器中连续半按两次并完成拍摄。取景输入为默认色卡，时间从提交半按触点起算，到同时观测到绿色框和合焦音 DMA 事件为止，轮询间隔约 100 ms。物距来自随后保存的 JPEG，首个绿框与最终距离文本的刷新时间可能不同。

| 样片 | 半按至确认 | EXIF 物距 | 快门 | ISO |
| --- | ---: | ---: | ---: | ---: |
| [18 mm](preview/camera/AFS-500mm-18mm.JPG) | 0.527 s | 0.501 m | 1/40 s | 500 |
| [40 mm](preview/camera/AFS-500mm-40mm.JPG) | 0.871 s | 0.518 m | 1/125 s | 400 |

[校准前的指示](preview/FP2-S-R1840-AF-frame.png) · [18 mm 原厂合焦框](preview/FP2-S-R1840-lock.png) · [机顶录制灯](preview/FP2-REC-top.png) · [正面提示灯](preview/FP2-REC-front.png)

同场景再跑一轮，18 mm 为 0.531 秒、0.501 m，40 mm 为 0.862 秒、0.524 m。在 3290 9:8 隔离应用中复测 18 mm，约 0.463 秒确认，JPEG 物距为 0.501 m。单次结果会随输入纹理、焦段、虚拟机调度和起始位置变化。大幅扫焦尤其在长焦端仍可能较慢或失焦。距离轴是模拟标定，单幅输入不包含真实景深。这些时间没有包含扬声器或显示器的输出延迟。

### 显示和录制反馈

- 机身用 DISP 的 +0x5800 至 +0x5b24 配置两组硬件框。按原厂坐标、优先级、边宽、颜色及使能状态合成。多点区域由机身选择，单点模式可显示白框、合焦绿框和失焦时闪烁的红框。
- 合焦、普通快门及长曝光的分段声音来自用户导入的 1.01 固件。原厂 AudioSE 启动 HDMAC2 播放时输出事件。机身主音量及分项音量为零时对应音效静音。机械按键声与电子提示音是两条独立路径。
- Studio 现有录像由宿主编码。确认开始、停止后分别播放原厂第 3、4 号音效，并控制机顶 REC 灯和前置提示灯。前置灯跟随「提示灯设置 → REC 通知」。对应中文说明书第 21–22、66、249、251 页。录像未录入这些操作提示声，视频编码和声音响度都不代表实机表现。WebKit 联测用静音输出检查音频缓冲播放，未外放。

装卸时在虚拟控制器上断开触点并触发 IRQ371 的 bit 11。重装后重新建立 V020 实例，由相机重新握手。3290 9:8 隔离应用已检查中文收纳提示、拆卸、收纳状态重装和再次展开。调整相位模型前保存的 [P 档 AF-S 原始样片](preview/camera/S-R1840-P-AFS-50cm.JPG) 记录为 18 mm、F4.5、1/40 秒、ISO 500、物距 0.541 m。这张样片与早期 18 mm 清晰色卡样片解码到 RGB24 后，逐像素一致。模拟机身缺少卡爪背面的让位槽，镜尾卡爪外径据此调整。装配路径检查仅验证模型几何。

## 早期拍摄样本（测光和 50 cm 输入接入前）

| 虚拟卡的原始 JPEG | 机身记录 | 来源 |
| --- | --- | --- |
| [第一张](preview/camera/S-R1840-18mm.JPG) | MF · 18 mm · F4.5 | FP2 1.01.3288，S 档 1/15 秒 |
| [第二张](preview/camera/S-R1840-40mm.JPG) | MF · 40 mm · F6.3 | 同一会话转动变焦环后再次拍摄 |
| [AF-S](preview/camera/S-R1840-18mm-AFS.JPG) | AF · 18 mm · F4.5 | 同一会话转回广角并切至 AF 后的第三张 |
| [P 档长曝光](preview/camera/S-R1840-Program.JPG) | MF · 25.8 mm · F4.5 | 3290 9:8 隔离实例，原厂记录 30 秒，曝光期间焦段有变化，约 69 秒后导出 |

四张文件均由机身程序完成封装、写 EXIF、命名并落在虚拟 SD 卡，尺寸 6016 × 4012。宿主提供 1024 × 682 测试输入，模拟光学投影、硬件缩放、JPEG 编码和存储设备。文件尺寸不能用来评价真实解析力。早期 AF 标签只表明拍摄模式。旧长曝光样本保留作测光修复前的对照。

## 两侧程序与模拟边界

[镜头运行时与校准依据](../hardware/native/sr1840_runtime.md) · [机身控制器](../hardware/native/lens.inc) · [镜头通信进程](../hardware/native/lens_device.py) · [相位与反差统计](../hardware/native/phase.inc) · [拍摄测试](../tests/lens_capture.py)

机身侧运行 FP2 原厂 1.01 的 1002 和副控，另用本机已有 3290 9:8 实验映像核验长焦拍摄。镜头应用在独立进程中从 0x20300 持续执行，处理机身发出的原始帧、IRQ、DMA、归零和驱动采样。总线协处理器、定时、电机负载、编码器、供电和有限的光学统计由虚拟硬件模拟。升级包缺少复位向量指向的引导 ROM 和单支镜头标定，无法验证从复位开始的完整启动。

拍摄调试中发现两次等待。切换相位取景时，机身在 +0x3a294c 等待 PBLM 硬件返回，完成中断为 199。连续拍摄时，第一次曝光后 +0x2de72c 等待 EEF 的 PWM0 A 比较中断。原厂 +0x2de408、+0x2de448 写入比较值并启动，IRQ 280 对应 +0x43a84，+0xda1f4 清除中断，再由原厂回调通知任务结束。未修改机身程序或写入机身内部的完成标志。

从项目根目录复测。需要本地原厂文件、已重建的虚拟板、项目虚拟环境、ExifTool 和 WebKit 测试依赖。

```sh
hardware/native/.venv/bin/python -B hardware/native/test_sr1840.py
hardware/native/.venv/bin/python -B hardware/native/test_sr1840_runtime.py
hardware/native/.venv/bin/python -B tests/lens_recognition.py
hardware/native/.venv/bin/python -B hardware/native/test_sr1840_device.py
hardware/native/.venv/bin/python -B tests/lens_capture.py
hardware/native/.venv/bin/python -B tests/lens_meter.py
hardware/native/.venv/bin/python -B tests/lens_focus.py
hardware/native/.venv/bin/python -B tests/af_timing.py --json /tmp/fp2-af-timing.json
hardware/native/.venv/bin/python -B tests/m20v_timer.py
hardware/native/.venv/bin/python -B tests/lens_frames.py
hardware/native/.venv/bin/python -B tests/lens_frames.py --single
hardware/native/.venv/bin/python -B tests/speaker.py
node tests/speaker_ui.cjs
node tests/recording_ui.cjs
node tests/recording_live.cjs
python3 -B tests/lens_mesh.py
node tests/lens_ui.cjs
node tests/lens_ui.cjs --live
```
