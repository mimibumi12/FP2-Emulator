# FP2 1.01 原厂程序试跑

**现已用 1002 原厂程序进入设置菜单，验证了方向键、确认键、返回，以及中日文各 13 个顶层页面。**

## 启动

本机双击 [FP2.command](FP2.command)，保持终端运行。等待原厂屏显出现后点窗口下方 MENU 或按 M。未插入 SD 卡的提示可直接按 MENU 进入设置。左右翻页，上下选项，回车或空格确认，Esc 或退格返回。关闭窗口即可结束双机进程。本目录内的 .build、.venv 及原始分段需保留。

切换简体中文时，从首次进入的 SHOOT 标签依次按左、下、下、确认、确认、上、右、确认。原厂语言选择页可见“简体中文”。更改只在本次运行中保留。测试用的卡槽为空，内部存储是临时 exFAT 镜像。取景区无真实传感器图像。

[查看 26 张中日文原厂截图](results/menu/index.html) · [联调说明与限制](results/menu/README.md) · [原厂窗口按键测试](results/menu/window-nav.json)

```sh
./FP2.command
.venv/bin/python capture.py --menu --seconds 55
.venv/bin/python verify-menu.py
```

第二条命令重新启动固件并自动按一次 MENU，终端会打印结果目录。第三条复核已保存的图像与按键记录。重编译时还需本机的 Swift 编译器。所有实测都直接加载用户提供的原厂程序，未修改固件。下面为不同阶段的诊断对照，早期结果保留供复核。

## 双机联调与原厂图形

先查看[本轮证据](results/linked/README.md)。下面的命令使用本项目已配置的环境。首次重新编译需要本机私有 QEMU 10.2 源码、已配置的 qbuild 与 rxbuild、C 编译器、Ninja、Node 和 .venv 中的 FATtools 1.1.23。

```sh
sh board.sh
sh rx-board.sh
.venv/bin/python verify-linked.py
.venv/bin/python capture.py --native --image 0002 --seconds 50
.venv/bin/python capture.py --native --image 1002 --seconds 65
```

capture.py 会打印本次结果目录，包含 run.json、变化帧的压缩原始像素和 PNG。默认采用 shift 3。联调中的两个模拟器独立调度，时限为宿主机秒数。每次帧数与握手情况会有差异。空帧不保存。PNG 按 RGBA4444 推定方向叠到黑底，未合成传感器画面。普通检查只需已有的项目构建。verify-linked.py 复核存档、重新解码资源和建盘，重新跑固件请用 capture.py。

```sh
# 只测未格式化盘，作为挂载失败对照
FP2_CHECK_MOUNT=1 ./run.sh --profile phys-paced --image 0002 --seconds 9 --shift 3
# 试按主控输入端口的三个引脚，观察识别值，未确定哪个是 MENU
FP2_KEYS=2bc .venv/bin/python capture.py --native --image 1002 --seconds 45
# 待 Linux 首次回应邮箱再试按，不打开耗时的执行跟踪
FP2_AFTER_LINUX=1 FP2_KEYS=2bc28b ./run.sh --profile inputs --image 1002 --shift 3 --seconds 105
```

menu 是当前联调档，inputs 是早期输入对照。native 保留了添加主板 ADC 前的硬件条件，linked-paced 还去除了 3004 图形资源。未加 --native 的 capture.py 沿用早期单机灰度诊断。下文保留先前实验及各档当时的限制。

## 邮箱异常与原厂画面采样

本轮复现了 0002、1002 的异常自循环。旧板级控制器只发送中断，同时把邮箱地址寄存器保持在零。原厂请求处理函数据此计算出无效的邮箱位置，CPU 0 随即发生 Data Abort，进入异常向量，保存现场后到达自跳转。两份映像的相机侧终点不同，但发生异常的指令和无效地址相同。

板级修复让 MBADR 随当前中断锁存邮箱槽位置，并报告请求状态。原厂代码随后完成读取、清除、应答与读取应答。保留 scan-control 用于对照。这个修复覆盖已观测的邮箱异常，其他等待、缺少硬件、设备返回错误仍需分别判断。

| 测试 | 0002 | 1002 |
|---|---|---|
| 原邮箱对照 | CPU 0 数据访问异常后进入自循环 | 同一原因 |
| 修正后运行 | 已完成双向消息应答 | 已完成双向消息应答 |
| 虚拟 DSI 接收端 | 194 次报头提交 | 194 次报头提交，观察到原厂清除模拟刷新中断 |
| 捕获的非均匀屏显层 | 两种字值 | 五种字值，图块可见 |

[诊断与对照日志](results/mailbox-and-display.json) · [0002 数值图](results/frames/0002.png) · [1002 数值图](results/frames/1002.png)

在本目录运行以下命令，输出路径在终端中打印。每次均启动独立的四核来宾。capture.py 仅收集来宾提交图像 DMA 后实际写入的可见区域，并对变化的平面输出原始数据和灰度数值图。调度与时限会影响捕获结果，某次运行可能没有变化帧。灰度映射只表达数值分布，未还原 LCD 颜色、透明度、字形或菜单。

```sh
python3 capture.py --image 1002 --seconds 25
python3 capture.py --image 0002 --seconds 25
python3 capture.py --control --image 1002 --seconds 22
python3 rx-probe.py
```

DSI 模型按客体时钟消耗包，模拟四条数据线的空闲状态。扫描试验假设 60 Hz，按原厂写入的使能位产生中断并等待原厂写入清除。虚拟控制器不合成文字、菜单或像素。1002 的完整暂存区与一次 DMA 提交时采样的可见区域逐字节相同。旧测试中先于本次修复捕获的完整副本保存在 results/first-1002-layer-6-0.raw.gz。

副控候选 2000.bin 独立运行在 QEMU RX 模型中。rx-clock.inc 参照 [Renesas RX113 时钟寄存器资料](https://www.renesas.com/en/document/man/rx113-group-user-s-manual-hardware#page=175) 和固件访问顺序，模拟时钟启动、端口和滤波寄存器。具体 MCU 型号未定。私有 QEMU 源码修改见 rx-board.patch，重建使用 rx-board.sh。此独立测试不启动主控。

早期 scan 档未处理主控与副控握手、eMMC 挂载和传感器时序。翻译块对照里可以看到相关报错分支，不能归结为某一项故障独自阻止菜单显示。wide 档是采用厂商寄存器分区的独立存储试验，出现了未初始化对象访问，未并入 scan。

## 早期联合启动进展

相机程序运行在 0–2 号虚拟核，原厂 Linux 在 3 号核。直接从两个程序入口启动，使用原厂未修改的内核、压缩文件系统和设备树。原厂内核已打印启动版本、释放 initrd、运行 /sbin/finit 和启动 eudev。只在 Linux 启动参数中发现过的名称不计作运行证据。尚未实现从复位到多核交接的全流程。

- 两次联合运行拿到同一组非均匀数据。原厂代码设置两层 OSD 的尺寸、行距和缓冲地址，发起图像 DMA，再切换缓冲槽。层 6 中可见区域的 16 位取值为 0 和 15。参见[数值图](results/osd-values.png)和[压缩原始采样](results/0002-layer6.raw.gz)。这是对指定平面的灰度映射，无法据此判断图案语义或最终 LCD 色彩。
- [联合测试摘要](results/joint.json) 中包含各档的实际停点与部分内核消息。定时采样表示到达宿主时间上限，不代表已启动完成。多线程与固定节拍的时间关系不同，结果可能不同。
- 定时器中断按 12 号通道对应 INTID 259 建模。图像搬运用两个通道处理等宽复制和有限的填充操作，使用 INTID 169 和 170。I²C 空总线返回未应答。外设寄存器、NoC、PWM、DSP、SPI、传感器和显示控制仍有大量行为使用寄存器暂存，缺少完整物理响应。移植测试中的时钟、共享内存页与初始寄存器状态含推定值。
- 设备树提供了跨核控制区和中断通道，开源驱动给出 24 个 32 KiB 邮箱缓冲区。同步页临时放在其后。三组邮箱只按实际命令传递消息，不自动替对端确认。已观测到发送，长时试验里 0 号核发起消息，3 号核执行了接收及确认写入。0 号核是否处理确认、握手能否持续仍待验证。
- 测试用空白 eMMC 是一次性创建的稀疏磁盘，容量 8 GiB，仅用于对照。未取得量产机存储布局、校准区和外部控制器的实际通信记录。其他分段已检查文件头；需要装载地址或设备归属的资源未任意拼入内存。

### 联合启动命令

```sh
# 只跑原厂 Linux，检查 init 和服务启动情况
./run.sh --profile shared --image 0002 --seconds 6
# 四核联合运行，按固定指令节拍采样
./run.sh --profile mail-paced --image 1002 --shift 3 --seconds 125
# 联合运行，临时空白 eMMC
./run.sh --profile storage-mt --image 0002 --seconds 27
# 根据已留存的原始平面重建数值图
node buffer-view.cjs results/0002-layer6.raw.gz .build/osd-check.png
```

运行中由 QEMU 采集来宾 CPU 状态、时钟、GIC、DMA、邮箱和显示寄存器。只读输入由本地脚本校验。每次运行把检测到的非均匀候选面放在 .build，实际采到的文件以当次 JSON 的 surface_hashes 为准；同名旧文件可能来自上一次试验。没有输出原厂菜单图片时请勿以手册界面替代。

## 复测

从本目录执行。首次启动不需要下载或安装，使用本机已编译的 QEMU 10.2.0 与 Python 3。终端输出的是实际访问记录，遇到未模拟的硬件即停止。

```sh
./run.sh
./run.sh --image 1002 --profile minimal
./run.sh --profile noc --pll 600
./run.sh --stage startup
python3 verify.py
```

开发版从同级项目 [FP2-Analysis/output](../../../FP2-Analysis/output/) 读取固件，优先使用 FP2_V101_完整提取，兼容 FP2_V101_重新提取，可用 FP2_INPUT 指定同结构目录。仅接受已核验的两个分段摘要。默认运行 app 的 display 档，遇到显示接口即停。noc 档带有显示及存储替代设备。startup 为独立启动段。verify.py 逐档执行并将记录写入 [runs.json](results/runs.json)。[本次测试记录](results/check.log) 共 30 次，脚本检查停止位置和文件一致性。30 次均通过预期停止测试，不代表完成启动。

## 原件与执行对象

| 输入 | 大小 | 相机侧程序大小 | REA 静态证据 |
|---|---:|---:|---|
| 0002.bin | 58,980,992 | 17,400,448 | [ev_b9ecb06edb96e6cfbc8d9701ae1c49349f318d4bbb2c019219aaa9be83857e71](results/rea-0002.redacted.json) |
| 1002.bin | 59,022,448 | 17,441,904 | [ev_b750695b83ac41e0732f9422b62f00e48748ebcba2b4c2ec87cb57efcb8e2947](results/rea-1002.redacted.json) |

按用户提供的两个文件内的 MILBEAUT 头顺序读取。每份 6 段，仅第 2 段有差异，其余 5 段逐字节相同。第 1 段为启动代码，第 2 段是独立 ARM64 程序，含菜单文字、调度和显示驱动，第 3–5 段为 Linux 4.19.124 内核、压缩文件系统和设备树，末段用途未定。压缩文件系统与用户提供的两个 CPIO 解压对照一致。未证实两个版本各对应哪台机身或地区。

运行方式为独立加载第 1 段或第 2 段原始机器码，没有修改固件指令。将第 2 段起始地址按异常向量、自身数据复制位置及程序内地址关系推定，按 EL1 启动。模拟初始浮点状态参考第 1 段的 CPU 设置，不等同于整机从冷启动完成交接。基础回归只运行单独分段，联合启动需用上面的专项配置。

两份内置 Linux 设备树均标注 M20V EVB、四个 Cortex-A53 节点，Linux 侧 CPU 0–2 标为 disabled、CPU 3 标为 okay。相机程序自身的多核入口也将第 4 核送入等待。二者支持存在不同执行环境的判断，实际量产机的分工仍需独立确认。

## 运行证据与限制

| 测试档 | 程序实际接触的下一项 | 判断依据 |
|---|---|---|
| minimal | 中断控制器分发器 | 设备树 GICv3 区间 |
| one-gic | 其他核的中断重分发接口 | 单核模型范围不足 |
| counter | 高低位组合计数器 | 原程序高、低、高读序推断，未确定物理时钟 |
| clock | M20V 时钟控制区 | 设备树、频率计算逻辑 |
| timers | 计时通道 | 通道间距、开源 timer-milbeaut.c |
| pwm | PWM 配置 | 设备树的 PWM 节点 |
| display | 读取显示接口，未提供响应 | 两份都在 CPU 0 同一位置读 4 字节，对应函数内部的 IM_DISP_Get_Display_Interface 名称 |
| emmc-reset | eMMC 复位控制 | 显示影子寄存器加入后，按设备树及 reset-milbeaut.c 核对 |
| emmc-host | 存储控制器版本相关读取 | 复位和时钟配置仅保存读写，参照 sdhci-milbeaut.c |
| noc | 片上互连地址范围操作 | 加入无介质通用 SDHCI 后访问，函数内名称 IM_NoC_Disable_Range |

默认显示档下，未模拟读数由 QEMU 板级回调拦截并终止进程。日志中的 pc 和 address 来自实际执行回调。函数名依据当前代码块及其错误处理分支引用的内部名称静态关联，无调试符号。SVC 是软件调用事件，不是菜单次数。早期独立启动段在引脚和公共配置寄存器后，还会写入未识别的板级寄存器。该段没有走到相机程序。

显示及后续档的推断程度不同。时钟采用 24 MHz 计数假设及 600、1200 MHz 两组 PLL 试验值；定时器模型仅实现部分计数与轮询语义，未实现完整中断。引脚、PWM 等仅暂存配置。显示对照档仅将未设置的寄存器初始值置零并记录读写，不产生画面、就绪信号或垂直同步。没有真实 eMMC 存储内容。基础档在此停止，联合运行档在有限的 NoC 寄存器模型下继续。原厂菜单必须有来宾程序产生的帧缓冲和按键响应才能验收。

## 实现位置

- firmware.py 读取分段和设备树，diagnose.py 建立单次隔离执行并收集结果。
- fp2-board.c、fp2-fp.c、m20v-timer.inc、display.inc 为 QEMU 诊断板和局部设备模型。board.sh 将这些文件编入本项目私有的 QEMU 构建。
- 1.00 开源组件包的时钟、复位、存储控制器及定时器驱动仅用于对照，版本不同于 1.01。
- initial.py 与 app.py 是早期 Unicorn 对照实验，出现特权寄存器和 MMU 相关异常。最终结论以 QEMU 回调和复测记录为准。
- 本机私有构建目录 .build 约 1.3 GB，含 [QEMU 10.2.0 源码](https://download.qemu.org/qemu-10.2.0.tar.xz)、编译器产物及可执行文件。修改诊断板后在本目录执行 sh board.sh。没有系统级安装。
