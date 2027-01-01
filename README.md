# FP2 Studio

**简体中文** · [English](README.en.md)

在 Mac 上操作一台虚拟的 SIGMA fp2。旋转三维机身、翻开屏幕、练习拍摄和回放。相机菜单由你导入的原厂固件驱动，无需连接实体相机。

**[下载 Mac 版](https://github.com/mimibumi12/FP2-Emulator/releases/latest)** · [SHA-256 校验文件](https://github.com/mimibumi12/FP2-Emulator/releases/latest/download/SHA256SUMS.txt)

适用于搭载 Apple 芯片、运行 macOS 15 或更高版本的 Mac。应用采用本地签名，未经 Apple 公证。

## 快速开始

1. 下载并解压 ZIP，将 `FP2 Studio.app` 拖入「应用程序」。
2. 从[适马官网](https://www.sigma-global.com/en/support/firmware/fp2/)下载 FP2 1.01 完整固件 `FP2_V101.BIN`。安装包不含固件。
3. 打开应用，点右上角「选择固件」并导入 BIN。启动后，按机背 **MENU** 打开相机菜单。

**选配镜头**　机身启动后，点「固件」→「导入固件」，选择从[松下官网](https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/ff/dl/r1840.html)下载的 `S-R1840V020.zip` 或其中的 `4016V020.plf`。退出并重新打开应用，默认机身会自动挂载 [LUMIX S 18–40 mm](lens/README.md)。未导入时可单独使用机身。

点右上角 **EN / 中文** 切换模拟器语言。相机菜单语言在机内 **SYSTEM** 中单独设置。

## 常用操作

| 操作 | 方法 |
| --- | --- |
| 查看机身 | 拖动旋转，按住右键拖动平移，滚轮缩放。点缩放百分比复位。拖动屏幕外框翻屏，双击外框切换机顶和机背双视图。 |
| 取景与拍摄 | 点「画面」选择测试图或本机图片。按住快门即半按，拖到「按下快门」后松手完成全按。 |
| 操作菜单 | 用后拨轮四个方向移动，按中心确认，按 **MENU** 返回。 |
| 回放与读卡 | 按播放键查看照片。打开机底电池盖，按 SD 卡弹出，再点一次取下，即可点右上角 **SD** 浏览文件。 |
| 查看配件 | 点左侧的电池或 SD 卡放大查看，拖动旋转，按 **Esc** 返回。拖到对应仓口，自动对齐后松手装回。 |

FP2 Studio 是非官方模拟器。取景、曝光和色彩均为模拟效果，不能用于评估真机画质。

[公开版构建与验证](docs/BUILD.md) · 本地构建完成后，从项目根目录的 `FP2 Studio.app` 启动。
