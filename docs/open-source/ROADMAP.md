# Roadmap / 路线图

**English.** This roadmap is directional, not a promise of dates or deliverables. Voltpebble (formerly RazerBatteryTray) is an **amateur, spare-time hobby project** with no company or team behind it, no SLA and no guaranteed support. Priorities may change or stop based on maintainer availability, health and contributor hardware. It is shared in case it is useful.

**中文。** 本路线图只表示大致方向，不构成日期或交付承诺。Voltpebble（原名 RazerBatteryTray）是**利用业余时间维护的个人爱好项目**，背后没有公司或团队，不提供 SLA，也不保证支持或回复。优先级可能根据维护者精力、可用时间和贡献者硬件而变化甚至停止；分享出来只是希望它对别人有用。

## Now — 2.1.x / 当前阶段

- Current release: **2.1.0 — Voltpebble** (formerly RazerBatteryTray). The rename covers the app, install directory, executable, release archives and repository. Settings, battery history and learned data are carried over from the old name; existing 2.0.5-and-earlier clients can migrate through the legacy auto-update bridge when 2.1.0 is offered on the signed channel. This source version includes the compact desktop Settings dialog, status-aware icon colors and charging display fixes from 2.0.5, on top of the stable Windows tray experience with the WebView2 device panel (automatic fallback to Tk when WebView2 is missing), the redesigned “Obsidian Instrument” taskbar battery widget (`signature` default with selectable accent; `auto` follows the selected battery icon style/accent/transparent background and low/critical status colors; classic `ring` retained), and the adaptive zoomable trend chart. Publication status is tracked on GitHub Releases and the signed channel. / 当前源码版本 **2.1.0 — Voltpebble**（原名 RazerBatteryTray）：更名覆盖程序、安装目录、可执行文件、发行包与仓库。迁移会保留旧名下的设置、电量历史与学习数据；当 2.1.0 在签名更新通道上线时，2.0.5 及更早的旧名客户端可经兼容桥自动迁移。本源码版本包含 2.0.5 的紧凑桌面设置中心、跟随图标状态色与充电显示修复，并延续稳定的 Windows 托盘体验、WebView2 设备面板（缺少 WebView2 时自动回退 Tk）、「曜石仪表」任务栏电量组件（默认 `signature` 可选强调色；`auto` 跟随所选图标的样式、配色、透明底及偏低/告急状态色；保留经典 `ring`）以及自适应可缩放趋势图。公开发行状态以 GitHub Releases 和签名更新通道为准。
- **Razer Synapse 4 local-log source only, read-only.** Primary validation is on Razer DeathAdder V4 Pro (product 190); older releases also recognized Razer Viper V2 Pro (165). Other Razer models are best-effort only. / **只读、只支持 Razer Synapse 4 本地日志**。主要在 DeathAdder V4 Pro 上验证，其他雷蛇型号尽力而为。
- **Other brands are not supported.** No Logitech, SteelSeries, Corsair, Microsoft, Keychron, generic-HID or other non-Razer adapter is implemented or verified. The maintainer has no such hardware and makes no universal-support claim. / **其他品牌暂不支持**，维护者没有对应硬件，也不声称通用兼容。
- Public, sanitized source repository with clear license/trademark boundaries, reproducible build instructions, honest issue templates and public contributor tooling: the read-only, no-admin, redacting evidence collector in `tools/collect_battery_report.py` and its [usage guide](OTHER_BRAND_EVIDENCE.md). / 公开、脱敏的源码仓库，清晰的许可与商标边界、可复现构建说明、诚实的 Issue 模板，以及公开的只读、免管理员、自动脱敏证据收集脚本和[使用说明](OTHER_BRAND_EVIDENCE.md)。

## Next — harden the platform / 下一步：打磨现有平台

- Automated tests with synthetic, privacy-safe fixtures for log parsing, battery estimation, charge cycles and release/update signature checks. / 用合成的隐私安全测试数据，为日志解析、电量估算、充电周期、发布与更新签名校验增加自动化测试。
- Clearer provider boundary inside the app: separate "where readings come from" from tray, UI, history and update infrastructure. The current code is Razer-specific and is not yet a plug-in framework; wanting an adapter does not make one exist. / 在程序内部进一步区分“读数来自哪里”与托盘、界面、历史、更新设施。当前代码仍是雷蛇专用，并不是插件框架；有愿望不等于已经有适配器。
- English UI/localization groundwork and accessibility polish (keyboard exploration of charts, reduced transparency, high contrast). / 英文界面与本地化基础，以及无障碍改进（键盘浏览图表、降低透明度、高对比度）。
- Smaller binary footprint and a documented matrix of tested Windows versions and display scales, including compact layouts for small or high-scaled displays. / 减小体积，记录经过测试的 Windows 版本与缩放矩阵，并改进小屏或高缩放下的紧凑布局。

## Later — community-driven device breadth / 后期：由社区推动更多设备

**Other brands are not supported today.** The maintainer only owns Razer hardware, so adapters for Logitech, SteelSeries, Corsair, Microsoft, Keychron, generic HID battery devices, etc. cannot be implemented or verified responsibly without real hardware and contributor-maintained tests. We prefer an honest "not yet" over untested claims. / **其他品牌目前不支持。** 维护者只有雷蛇硬件；没有真实设备与贡献者维护的测试，我们不会声称 Logitech、SteelSeries、Corsair、Microsoft、Keychron、通用 HID 等已获支持。

The evidence-first path for another brand / 其他品牌的“先收集证据”路径：

1. An owner of the hardware runs the read-only [evidence collector](../../tools/collect_battery_report.py) and reviews the automatically redacted report. Default mode reads no log/config contents; excerpts are opt-in. / 硬件所有者运行只读[证据收集脚本](../../tools/collect_battery_report.py)，并检查自动脱敏后的报告；默认不读取日志/配置内容，摘录需显式开启。
2. They open an **Other-brand battery support report** issue with the redacted report and describe the model, connection and what the vendor software displays. / 通过 **Other-brand battery support report** 模板提交脱敏报告，并说明型号、连接方式和厂商软件显示的内容。
3. Maintainers or community contributors use that evidence to judge whether a read-only adapter or protocol is feasible from official local vendor logs, documented local APIs/SDKs, or files the vendor software already writes for the user. This is best-effort, depends on volunteers with real hardware, and carries **no promise of support and no ETA**. Running the tool or filing a report does not make a device supported. / 维护者或社区贡献者据此判断能否从官方本地日志、有文档的本地 API/SDK 或厂商软件已写下的文件实现只读适配。这取决于是否有具备硬件的志愿者，属于尽力而为，**不承诺支持，也没有 ETA**；运行脚本或提交报告不等于设备已支持。

Desired shape of contributions / 期望的贡献形式：

1. A small, **read-only** data provider per vendor or device family returning a normalized reading (level, charging state, timestamp, device identity) and, where available, optional panels such as DPI stages. / 每个厂商或设备系列一个小的**只读**数据提供器，输出规范化的电量、充电状态、时间戳、设备标识等；可选展示 DPI 档位等只读信息。
2. Preference for official local APIs, documented SDKs, or files that the vendor's own software writes for the user. No credential theft, security bypass, raw input capture or redistribution of proprietary binaries. / 优先使用官方本地 API、有文档的 SDK 或厂商软件自己为用户写下的文件；禁止窃取凭据、绕过安全机制、抓取原始输入或再分发专有二进制。
3. A compatibility report with hardware model, firmware, OS, vendor software version and **redacted** sample data. See the issue templates. / 提交包含硬件型号、固件、系统、厂商软件版本和**脱敏**样本的兼容性报告，见 Issue 模板。

## Forks, attribution and warranty / Fork、署名与保证

Forks and redistribution of original code and documentation are welcome under the **MIT License**. Please keep the original copyright and license notice, retain [`NOTICE.md`](../../NOTICE.md) and applicable third-party notices, link back to the [original Voltpebble repository](https://github.com/IchigayaAr1sa/Voltpebble), and state what you changed. Forks must not imply official endorsement or affiliation with the original project or Razer, and must use their own signing keys and their own update URL/public key rather than the maintainer's private keys or update channel.

欢迎在 **MIT 许可**下 Fork 和再分发原创代码与文档。请保留原始版权与许可声明，保留 [`NOTICE.md`](../../NOTICE.md) 和适用的第三方声明，链接回[Voltpebble 原仓库](https://github.com/IchigayaAr1sa/Voltpebble)并说明修改内容。Fork 不得暗示获得原项目或 Razer 的官方认可或从属关系，必须使用自己的签名密钥、更新地址与公钥，不得复用维护者的私钥或更新通道。

The software is provided **“as is”, without warranty of any kind**; battery estimates are heuristic and may be inaccurate. The maintainer is not obligated to provide support, fixes, updates or any particular brand adapter. Razer names, logos, product imagery and third-party dependencies are excluded from the MIT License as described in [`NOTICE.md`](../../NOTICE.md) and [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). This is a good-faith engineering statement, not legal advice.

软件按**“现状”提供，不附带任何保证**；电量估算属于启发式结果，可能不准确。维护者没有义务提供支持、修复、更新或实现任何特定品牌适配器。雷蛇名称、标识、产品图片与第三方依赖不在 MIT 授权范围内，详见 [`NOTICE.md`](../../NOTICE.md) 和 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。以上是善意的工程说明，不构成法律意见。

## Non-goals / 非目标

- Modifying mouse DPI, polling rate, macros or firmware from this app; battery display and DPI-stage display are read-only. / 通过本程序修改鼠标 DPI、轮询率、宏或固件；电量与 DPI 档位只做只读展示。
- Circumventing Synapse, licensing, firmware/device security or access controls. / 绕过 Synapse、授权、固件/设备安全或访问控制。
- Capturing keystrokes or raw input traffic, or extracting credentials, tokens or private keys. / 记录键盘输入、抓取原始输入流量，或提取凭据、令牌、私钥。
- Bundling or relicensing Razer proprietary software, third-party artwork or trademarks under the MIT License. / 把雷蛇专有软件、第三方图片或商标按 MIT 许可打包或再授权。
- Telemetry, analytics or automatic uploading of a user's battery logs or evidence reports. / 遥测、统计或自动上传用户的电量日志、证据报告。
- Guaranteeing support for any specific other brand, model, date or timeframe. / 保证支持任何其他品牌、型号、日期或时间表。
