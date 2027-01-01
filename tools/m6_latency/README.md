# M6 有线 CarPlay 227 · 本地实验 2

基于 [valinet/nbt-aacp 的 227 预发行版](https://github.com/valinet/nbt-aacp/releases/tag/v2027.01.01.227-ad47da27)，提交 `ad47da27ae29faa440ef2311c4837b9ae23f5832`。保留上游许可和版权说明。这里提供应用源码改动与离线测试，未产出车辆更新包。

## 适用条件

车主在同一次有线会话里拔掉注电器的独立电源后，旋钮选框和画面立刻变流畅，音乐原本正常。尚未观测到车机 USB 实际错误、重试或手机发送时序。现有改动针对电脑中可以稳定复现的等待和恢复问题。若手机或供电设备推迟提供数据，车机仍须等数据到达。

- 有线网络读取。在至少 4 次正常收到数据后，带错误状态且无数据的完成，或 EAGAIN、EINTR、EBUSY 这几种临时失败，最多每 250 ms 可快速重试一次。满足条件时，原来 50 或 100 ms 的暂停缩短至 8 ms。连续出错恢复原间隔。普通等待、已经挂起的传输、取消与设备离开分别处理。驱动超时、包长、充电和音频协议不变。编译时设置 `M6_RX_RETRY=0` 可关闭加速。
- 视频。有线前台有足够缓冲时把帧与 6 字节结束标记合并，`M6_JOIN_AUD=0` 可撤销合写。保留短写尾部。解码器无进展 1 秒或退出时解除写入等待，重新接通后等待关键帧再报告就绪。断开和暂停必须能恢复。
- 旋钮。中断后按原截止时间等待可读事件。发送和回复计数使用同一把锁。默认保持上游 40 ms 检查周期和积压保护。`M6_WHEEL_SINGLE` 与 `M6_WHEEL_TAIL` 两个实验开关均为 0。它们虽能缩短部分单格等待，却会拉长部分连续旋转的等待。
- 播放列表。以第一次实际请求为 5 秒冷却期起点，避免冷启动初期首次翻页被挡。此项独立于有线卡顿的判断。

## 离线复测

Windows、Python 3、Git 和 Visual Studio 2022 MSVC x86 工具。可用 `M6_VCVARS` 指定 vcvars 批处理文件。上游原始仓库位于同级 upstream。在开发仓库根目录运行下列命令。使用新的结果目录以保留上一次对照。

```powershell
python -B -X utf8 tools/m6_latency/replay.py ../upstream ../results/replay-new
python -B -X utf8 tools/m6_latency/scan.py --self-test
```

replay.py 编译原始、关闭合写、默认、单格和连续加速 5 个版本。结果含 summary.json、single-replay.csv 和 candidate-replay.csv。F 为固定间隔，J 为不规则间隔，B 为成批回复，P 预先积压 6 条，W 为无线逻辑对照。每组 12 格。每版另测 26 项上游检查、4,804 组单格、25,000 组混合输入、20,000 组写入和 832 种分帧。仅在电脑使用模拟时钟，不可据此预测实车帧率。

scan.py 可对一个或多个已经导出到本机的文本日志作只读统计。输出按文件顺序编号，不复制行内容。缺少记录表示无观测。m6cp 的 wheel、body、fifo、ncm 最多每类约 5 秒汇总一次，rx 约 10 秒。最后一个窗口可能不输出。cutMs 表示按策略少等待的毫秒数，不代表实测端到端改善。连续试验应比较同一脚本和等长时段的接外电、拔外电、再接外电记录，不要把原始私人日志放入云端。

## 编译准备

```powershell
python -B -X utf8 tools/m6_latency/application.py check
python -B -X utf8 tools/m6_latency/application.py prepare
```

本机已有同级 deps227/local 固定版本依赖。新工作区缺依赖时用 fetch 下载。prepare 独立暂存，只处理应用及所需库。check 与 build 在缺编译器或许可配置目录时返回 3。检测到目录也不代表授权有效，须由 QNX 工具验证。可用 NBT_QNX650 和 QNX_CONFIGURATION 分别指向已授权的官方 Windows SDP 6.5 和现有配置目录。请勿把许可证、凭据或工具链放进源码。环境就绪后运行 `python -B -X utf8 tools/m6_latency/application.py build`，只生成 nbt_carplay 应用，仍需在虚拟 NBT 检查加载、运行与退出。本目录不处理安装和车机访问。

## 已知边界

同级 results/227-lab2 保存本机 32 位 Linux 联测、虚拟 NBT 和 Windows 证据。虚拟 NBT 跑了上游界面、原二进制加载检查和改动模块的独立测试。Linux 的全源链接使用上游 USB 测试替身，未启用 AltScreen。没有完成定制 QNX 主程序的整机实测。没有使用实车、iPhone 会话或真实供电盒。
