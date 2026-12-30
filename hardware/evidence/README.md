# 证据记录

## 固件与源码

使用 REA 技能，当前会话没有 REA MCP 工具，采用 rea-agents 6.8.0 命令行。未修改 Codex 配置，未调用在线固件上传服务。

| 范围 | 结果 | 留档 |
| --- | --- | --- |
| 1.01 BIN 全文件字节统计 | 130,901,760 字节，SHA-256 为 936bf6b2fb70cbd5de2acf64d16883dc2189cc90d2116ac333a87e642645583a。该项不识别内部程序 | [ev_0a4593a05a9f1e3e13ef423eb60273df5a1de95a43eecc0772c353e96d7d28df](inspect-byte-entropy.redacted.json) |
| 1.00 开源包 | ZIP 静态目录清单 | [ev_022cb143dee1f730163e6122297e0cc065d339cf3e7225816b9014d97895be8f](oss.redacted.json) |
| 升级包通用格式检查 | 解析器报告 unsupported binary format，不可据此推断不存在可执行组件 | [原始结果](inspect-artifact.redacted.json) |
| 原厂固件区域检查 | macOS CLI 缺少该项要求的 Linux Binwalk 提供程序，未产生区域分析证据 | [原始结果](inspect-firmware-regions.json) |

[厂商升级说明](https://www.sigma-global.com/en/support/firmware/fp2/) 将该文件用作机身更新输入。开源包的 Linux 4.19.124 参考源码及设备树不等于 1.01 的量产系统和板级模型。没有在本次可用材料中确认可直接运行的 FP2 系统镜像。未重新验证其他会话的内部程序分析，未绕过固件保护。

## 已验证

- [虚拟机与只读校验](boot-test.txt) 覆盖错误输入拒绝、读写权限、串口、关机和原始摘要。
- [菜单遍历](menu-test.txt) 对照目录检验 131 项、两种模式、选项读回和两个 QS 面板。测的是自编程序与目录的一致性。
- [原生窗口验收](ui-test.txt) 启动 macOS 应用，切换至录制设定，检查菜单文字和 PDF 载入，正常关机。[窗口截图](window.png)

未验证 FP2 原厂启动和真实拍摄功能。应用没有把文件验证成功标为相机系统启动成功。
