# FP2 1.01 原厂联调证据

## 画面

下表每一行均来自独立 QEMU 虚拟机的原厂图像 DMA。PNG 只将 1024 × 682 的 16 位 OSD 数据按 RGBA4444 解释并叠在黑色背景上。未加入文字、按键图案或外部字体。各张图的出现顺序不代表同一次启动的画面顺序。没有实机 LCD 对色。

| 画面 | 运行条件 | 复核文件 |
|---|---|---|
| [正在更新](update.png) | 0002 最新双机配置 | [记录](update.json) · [原始像素](update.raw.gz) |
| [不可选择提示](notice.png) | 同一次运行后段 | [记录](notice.json) · [原始像素](notice.raw.gz) |
| [拍摄栏与过热提示](thermal.png) | 1002 早期加载字库的试验，尚无主板 ADC 转换完成中断 | [记录](thermal.json) · [原始像素](thermal.raw.gz) |
| [拍摄栏与更换电池提示](battery.png) | 1002 接入 ADC，尚未修复 RX 模拟器 ABS 状态标志 | [记录](battery.json) · [原始像素](battery.raw.gz) |

## 已验证的部分

- [0002](0002.json) 运行 50 秒，两端各读取 182 字节，21 次双方同时传 0xAA。主控在等就绪的超时处理路径命中 30 次。[1002](1002.json) 运行 65 秒，两端各读取 491 字节，50 次双方同时传 0xAA，该路径命中 1 次。[无按键对照](1002-idle.json) 同样有双向数据。这些是单次记录，独立时钟会带来抖动。paired_aa 是实际收发数据匹配次数，accepted_hits 是主控接受 0xAA 或 0xBB 分支的翻译块执行次数。电平轮询可合并多次变化，不能把序号当作收包数。
- 临时盘容量 64 GiB，MBR 分区从 LBA 2048 开始，结束于 0x7d60000 之前。模拟主控 SRS、PHY 间接寄存器及 ADMA 地址映射。两份主程序都经过 0x4d30386f4、386fc、38700、38714、38718，避开失败入口 3878c、387b0。读到引导区、FAT 和根目录。[未格式化对照](unformatted.json) 在同一控制器上进入 3878c。真实机身存储、标定数据和用户照片均未接入。
- 用原程序的码表、转换表与 3004.bin 模拟安装阶段的图形解压，将 40.5 MiB 像素放入临时盘保留区。启动阶段由原厂代码从 LBA 0x7d87454 和 0x7d8fc54 读取至 0x40399a200 和 0x404a9a200，长度分别为 17 和 23.5 MiB。分别采集两段来宾 RAM，拼接摘要与盘中原始数据一致。解码发生在宿主机，页面、字形选择和绘制由来宾程序完成。
- 模拟条件为 8V 电池、约 25°C。主板 ADC 的 6、7 通道各给 513，副控热敏通道给 512。主控缓存回读为 25°C、25°C，副控为 25.15°C。修正本地 QEMU RX 的 ABS 标志后，原厂电量计算在第 1 秒与第 6 秒均得到 200 个半百分点。此前相同输入约 6 秒即降至 0。
- [按键回读](gpio.json) 中的 key_state 分别是虚拟 GPIO 拉低的位掩码和原厂程序消抖后写到 0x4d748cb18 的按键状态。物理引脚 2、11、12 分别变为 0x40、0x80、0x20。[分发采样](buttons.json) 显示扫描已运转，但尚未看到菜单页面。未确认这些引脚的实机键名。

[延后输入实验](post-boot.json) 中等待 Linux 核首次回应主控后，再虚拟按下 6 次。原厂程序均更新按键位图。105 秒内未捕获变化画面。[单独跟踪](dispatcher.json) 中按键处理循环持续运行，但 UI 消息读取后的执行点 0x4d344d248 只出现两次，分发函数入口 0x4d344c5d0 只出现一次。尚需查明按键状态变化何时会成为有效的 UI 消息。当前无法从这些读数判断哪一个缺失外设是唯一原因。

## 参考资料

- [Renesas RXv1 软件手册，第 51 页](https://www.renesas.com/en/document/mas/rx-family-rxv1-instruction-set-architecture-users-manual-software-rev130?r=1054446#page=51) 说明 ABS 如何更新 Z、S 和 O。
- [MAX77958 寄存器](https://www.analog.com/media/en/technical-documentation/data-sheets/MAX77958.pdf)及[命令手册](https://www.analog.com/media/en/technical-documentation/user-guides/max77958-customization-script-and-opcode-command-guide.pdf)用于虚拟 USB PD 控制器。[MAX77963 手册第 72 页](https://www.analog.com/media/en/technical-documentation/data-sheets/max77963.pdf#page=72)用于对照充电寄存器自清零行为。型号与接线均根据访问行为推定。
