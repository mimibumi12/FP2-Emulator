# LUMIX S 18–40 mm F4.5–6.3

[三维模型](S-R1840.glb) · [产品视图](hero.png) · [正面](front.png) · [六档变焦](zoom.png) · [收纳](parked.png) · [拨杆](slider.png) · [刻度](top.png) · [卡口](rear.png) · [装机 40 mm](preview/FP2-S-R1840-tele.jpg)

用于 FP2 Studio 的分件模型，默认 18 mm、MF。GLB 单位为米，卡口接触面圆心在原点，局部 +Z 指向镜头前方，+Y 指向变焦基准点。外观模型只用于显示和定位操作部件。镜头识别由模拟器硬件和固件负责。

| 尺寸或结构 | 来源 |
| --- | --- |
| 最大径 67.9 mm、收纳长度 40.9 mm、滤镜口径 62 mm、七片光圈 | [松下规格](https://panasonic.jp/dc/products/S-R1840/spec.html) |
| 双级伸缩，外筒在拍摄区间基本保持不动 | [松下开发记录](https://note.com/lumix_magazine/n/nef61292c9c89)与[五档同机位对照](https://asobinet.com/review-lumix-s-18-40mm-f4-5-6-3-outside/) |
| 镜筒基准、滤镜螺纹和防尘圈 | [松下产品图](https://panasonic.jp/dc/products/S-R1840.html)、[侧视图](https://shop.panasonic.com/cdn/shop/files/S-R1840_side3.jpg?v=1728335643&width=1200)、[卡口图](https://shop.panasonic.com/cdn/shop/files/S-R1840_side2.jpg?v=1728335643&width=1200)、[前组实拍](https://www.fujiya-camera.co.jp/shop/g/gC2120134762273/) |
| 卡口、十枚触点与锁销孔 | 对齐本项目 [FP2 机身模型](../assets/model.glb)，锁销孔圆心约 (−21.2194, −17.8052) mm，接触面在 Z = −4.25 mm |

### 变焦与拨杆

本次以八张实拍为准。图 1 以 40 mm 对齐基准线，图 2、3、8 校对展开外形，图 4 校对前组，图 5、6、7 校对收纳状态、握环和拨杆。参考图中的镜头盖、后盖、机身卡口座和标注未并入镜头。保留 FP2 原有机身和触点位置。

图 4 的前缘半径约 285 像素。以此为基准，铭牌外径、可见玻璃直径、内圈直径占比分别约 78.6%、48.1%、21.1%，新版 GLB 对应 78.8%、47.7%、21.5%。筒身分为粗颗粒固定座、细纹双环、两级缎面套筒与黑色前缘，叠加纹理法线和粗糙度贴图。镜片高光含模拟反射，颜色会随照明和视角变化。

| 标尺焦距 | 18 mm | 20 mm | 24 mm | 28 mm | 35 mm | 40 mm |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 传感器序号（从 0 起） | 0 | 41 | 87 | 130 | 194 | 236 |
| 变焦环角度 | 0° | 7.65° | 16.55° | 24.9° | 38° | 45.2° |
| 法兰至前缘约 | 68.4 mm | 66.6 mm | 64.3 mm | 62.3 mm | 61.7 mm | 63.4 mm |

- `ZoomRing.extras.scaleStops` 依次为十分之一毫米焦距、绕 +Z 的角度、前筒相对 18 mm 的位移和 V020 输入序号。机械收纳时白点对线，长度 40.9 mm。收纳状态单独渲染，不改变模拟器的工作焦段。
- 对焦开关按斜拍特写校正。槽口约 9.16 × 5.22 mm，其中 7.29 × 4.60 mm 的整块拨片、凸台与偏置白条组成 `FocusSelector`。底槽固定，拨片沿 +Z 移动约 1.45 mm，白条中心分别对准 MF 和 AF 的独立短标。尺寸根据照片比例估算。
- S 徽标、`18-40` 和 `0.15m/0.49ft[min.]-∞` 按实拍重绘，使用单独的轮廓和间距。徽标使用独立的灰色印刷材质，镜筒纹理与槽口连续。

[镜身铭文](inscriptions.png) · [型号与距离特写](type.png) · [AF 档](af.png) · [MF 档](mf.png)
- 展开长度、刻度角、齿数及材质为依据照片估算的外观参数，不能作为制造尺寸。模拟的前组与七叶光圈没有复原镜片处方。

## 本地重建

在本目录使用带 NumPy、Pillow 的 Python 3 环境和 macOS 自带的 Arial 字体。首条命令重建 GLB，第二条可选命令用 Blender 4.5 重新生成各视角及同尺度的六档变焦对照图。

```sh
python3 build_lens.py
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --threads 4 --python preview.py
```

生成器使用毫米建模并在导出时换算为米。生成时逐项检查索引、法线和三角形面积，GLB 内嵌全部材质与纹理，无需联网读取图片。

## FP2 Studio 本地接入

退出旧窗口，打开项目根目录的 [FP2 Studio.app](../FP2%20Studio.app)。本地启动器读取 `.local/原厂资料/S-R1840V020.zip` 并核验其中的 `4016V020.plf`。缺包时按无镜头启动。独立分发版和自定义机身固件副本没有自动挂载这支镜头。

- **拍照**　默认 MF。按住机身快门，拖至「按下快门」后松开。新建虚拟机的 P 档在当前模拟测光下可能曝光 30 秒，定时验证使用 S 档 1/15 秒。
- **变焦**　顶部或双屏视角下，拖动宽变焦环或在环上滚动。18–40 mm 范围含 237 个传感器位置。镜筒、刻度和焦距跟随镜头程序返回值。视角按平面测试图在 18 mm 处铺满画面计算，原厂菜单和回放保持原尺寸。
- **自动对焦**　点击镜身侧面的 AF/MF 拨杆切换。在 AF 档，机身会请求对焦，镜头程序驱动虚拟执行器并回报位置。等待对焦与写卡完成再操作。AF-S 可以搜索并拍摄，尚不能保证合焦。无纹理输入或反差不足时可能长时间搜索。
- **版本**　进入 SYSTEM → 固件更新 → 镜头。原厂页面会显示 LUMIX S 18-40/F4.5-6.3 和 2.0。卡上未放更新包时，底部会同时提示没有更新文件。

[原厂版本页](preview/FP2-S-R1840-version.png) · [18 mm 取景](preview/FP2-S-R1840-live.png) · [40 mm 取景](preview/FP2-S-R1840-live40.png) · [整机正面](preview/FP2-S-R1840-front.jpg) · [顶部](preview/FP2-S-R1840-top.jpg)

## 拍摄核验

| 虚拟卡的原始 JPEG | 机身记录 | 来源 |
| --- | --- | --- |
| [第一张](preview/camera/S-R1840-18mm.JPG) | MF · 18 mm · F4.5 | FP2 1.01.3288，S 档 1/15 秒 |
| [第二张](preview/camera/S-R1840-40mm.JPG) | MF · 40 mm · F6.3 | 同一会话转动变焦环后再次拍摄 |
| [AF-S](preview/camera/S-R1840-18mm-AFS.JPG) | AF · 18 mm · F4.5 | 同一会话转回广角并切至 AF 后的第三张 |
| [P 档长曝光](preview/camera/S-R1840-Program.JPG) | MF · 25.8 mm · F4.5 | 3290 9:8 隔离实例，原厂记录 30 秒，曝光期间焦段有变化，约 69 秒后导出 |

四张文件均由机身程序完成封装、写 EXIF、命名并落在虚拟 SD 卡，尺寸 6016 × 4012。宿主提供 1024 × 682 测试输入，模拟光学投影、硬件缩放、JPEG 编码和存储设备。文件尺寸不能用来评价真实解析力。AF 标签只表明拍摄模式。用独立测试板把测试图设在约 1.05 m 处时，镜头反馈没有稳定收敛到对应位置，不能据此确认自动合焦。日常模拟器按一张远处的平面图像估计相位差与散焦，无法恢复真实场景深度。模拟距离轴和无穷远占位值不宜当作真实测距。

## 两侧程序与模拟边界

[镜头运行时与校准依据](../hardware/native/sr1840_runtime.md) · [机身控制器](../hardware/native/lens.inc) · [镜头通信进程](../hardware/native/lens_device.py) · [相位与反差统计](../hardware/native/phase.inc) · [拍摄测试](../tests/lens_capture.py)

机身侧运行 FP2 原厂 1.01 的 1002 和副控，另用本机已有 3290 9:8 实验映像核验长焦拍摄。镜头应用在独立进程中从 0x20300 持续执行，处理机身发出的原始帧、IRQ、DMA、归零和驱动采样。总线协处理器、定时、电机负载、编码器、供电和有限的光学统计由虚拟硬件模拟。升级包缺少复位向量指向的引导 ROM 和单支镜头标定，无法验证从复位开始的完整启动。

拍摄调试中发现两次等待。切换相位取景时，机身在 +0x3a294c 等待 PBLM 硬件返回，完成中断为 199。连续拍摄时，第一次曝光后 +0x2de72c 等待 EEF 的 PWM0 A 比较中断。原厂 +0x2de408、+0x2de448 写入比较值并启动，IRQ 280 对应 +0x43a84，+0xda1f4 清除中断，再由原厂回调通知任务结束。未修改机身程序或写入机身内部的完成标志。

从项目根目录复测。需要本地原厂文件、已重建的虚拟板、项目虚拟环境、ExifTool 和 WebKit 测试依赖。

```sh
hardware/native/.venv/bin/python -B hardware/native/test_sr1840.py
hardware/native/.venv/bin/python -B hardware/native/test_sr1840_runtime.py
hardware/native/.venv/bin/python -B tests/lens_recognition.py
hardware/native/.venv/bin/python -B tests/lens_capture.py
python3 -B tests/lens_mesh.py
node tests/lens_ui.cjs
node tests/lens_ui.cjs --live
```
