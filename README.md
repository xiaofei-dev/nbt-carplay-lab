# BMW NBT · Wired CarPlay 227

面向 BMW NBT 的有线 CarPlay 延迟与恢复改动。目标是缩短 USB 暂时出错后的额外等待，并让视频恢复和旋钮输入更稳定。实际车辆上的卡顿原因仍待确认。

[逐行查看 16 个文件的改动](https://github.com/xiaofei-dev/nbt-carplay-lab/commit/54ed12368d134578529ecda5f010f9502b6c2d53) · [完整补丁](patches/m6-227-lab2.patch) · [工具说明](tools/m6_latency/README.md) · [上游基线](https://github.com/valinet/nbt-aacp/commit/ad47da27ae29faa440ef2311c4837b9ae23f5832)

## 改了什么

| 范围 | 改动 |
| --- | --- |
| [USB 接收](src/carplay/cp_usb.c) · [接口](src/carplay/cp_usb.h) · [主循环](src/carplay/nbt_carplay.c) | 连续正常接收至少 4 次后，符合条件的临时失败可将一次等待从 50 或 100 毫秒缩短到 8 毫秒。两次快速重试至少间隔 250 毫秒。持续失败沿用原来的等待间隔。 |
| [NCM](src/carplay/cp_ncm.c) | 汇总发送队列深度、排队耗时、发送耗时和错误数，便于定位发送端的等待。 |
| [视频](src/carplay/cp_screen.c) | 缓冲足够时合并写入视频帧和结束标记，保留未写完的数据。解码器停止推进一秒后退出写入等待，重连后收到关键帧再报告就绪。 |
| [旋钮输入](src/carplay/cp_input.c) · [AirPlay](src/carplay/cp_airplay.c) | 中断后沿用原来的等待截止时间，发送和确认共用一把锁。保留原来的 40 毫秒检查周期，两个实验性旋钮加速开关默认关闭。 |
| [iAP2 播放列表](src/carplay/cp_iap2.c) | 从首次实际请求开始计算 5 秒冷却期，避免刚连接时首次翻页被挡住。 |
| [开发工具](tools/m6_latency/) | 新增 8 个文件，提供离线回放、汇总统计、编译准备和使用说明。 |

## 如何阅读和使用

本仓库只保存本次改动涉及的文件。基线标签 `upstream-227-app` 保存 8 个原始源码文件，`m6-227-lab2` 标记本次发布。上游版本为 [valinet/nbt-aacp 227](https://github.com/valinet/nbt-aacp/releases/tag/v2027.01.01.227-ad47da27)。

需要完整目录时，在上游提交 `ad47da27ae29faa440ef2311c4837b9ae23f5832` 的干净工作树中应用 [完整补丁](patches/m6-227-lab2.patch) 一次即可。补丁已包含全部 16 个文件的变化。工具说明中的路径以该完整工作树为准，构建依赖及 QNX 开发套件需自行提供。

```text
SHA-256  99451fe24f96c7a417b281fc846dda4873a18e35653007ccf09b95f2e814d69f
```

## 验证范围

已有离线回放和虚拟 NBT 的模块验证。尚未完成定制 QNX 主程序的整机验证，也未用真实 iPhone 和外接供电盒确认效果。本次只发布源码，不含车机安装包。

## 来源与许可

2027-01-01，xiaofei-dev 基于上述上游版本修改了表中 8 个 CarPlay 源文件，并添加了开发工具。代码文件保留 `GPL-3.0-only` 标记。详见 [GPLv3 全文](LICENSE-GPL-3.0.txt)、[上游版权声明和附加许可](NOTICE.md#gplv3-parts)及[上游许可文件](LICENSE)。上游声明中还列有原项目的其他组件。
