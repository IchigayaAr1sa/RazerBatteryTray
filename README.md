# RazerBatteryTray

简体中文 | [English](README.en.md)

一个观感接近原生 Windows 体验的**雷蛇无线鼠标电量托盘与设备面板**。它直接读取 Razer Synapse 4 已经写在本机的日志，不修改任何鼠标设置。核心用轻量 Python 实现，设备面板基于 WebView2，提供可选的多种状态栏小组件风格和带签名的自动更新，并且没有遥测。

![RazerBatteryTray 2.0.0 设备面板](<docs/screenshots/面板截图-2.0.0.png>)

![RazerBatteryTray 2.0.5 设置中心：简洁的桌面设置对话框](<docs/screenshots/设置-2.0.5-外观.png>)

![RazerBatteryTray 2.0.5 充电状态：完整读数、正在估算或预计充满时间与说明](<docs/screenshots/充电状态-2.0.5.png>)

> **先说清楚：这是一个业余爱好项目。** RazerBatteryTray 是作者利用业余时间开发和维护的个人项目，背后没有公司或专职团队，也没有 SLA、工单时限、“一定会回复”或“一定会支持某个型号”的承诺。作者只是觉得它可能对别人有用，所以开源分享出来。欢迎 Issue 和 Pull Request，但请理解回复与排期可能很慢，甚至可能没有精力处理。
>
> **非官方项目。** 本项目与 Razer Inc. 没有从属、授权、赞助或背书关系。“Razer”“DeathAdder”“Synapse”等名称、商标及官方产品图片归各自权利人所有，**不在 MIT 授权范围内**。详见 [`NOTICE.md`](NOTICE.md)。

## 项目现状

- **当前版本：2.0.5（设置中心精简 · 跟随图标状态色 · 充电显示修复）。** 设置中心改为克制的桌面设置对话框：左侧分类导航，右侧只放当前页选项；外观页压缩为显示位置、任务栏样式、图标、强调色与状态色，常见模式在 1000×912 窗口内无需滚动；中英文设置文案与「关于」页全部重写得更简洁、专业。任务栏「跟随电量图标」现在与主界面一样按 ≥50% 强调色、20–49% 偏低色、<20% 告急色着色，充电统一冰蓝闪电；修复充电时大闪电叠住圆环读数，估算样本不足时明确显示「正在估算…」，样本足够后显示预计充满时间。2.0.4 为电量趋势图加入自适应纵轴、滚轮缩放、拖动平移与重置视野；2.0.3 恢复每日（含今天）的 `%/h` 速率摘要并支持拖动窗口；2.0.2 起提供主题强调色、偏低/告急色板、中英文切换及「曜石仪表 / 跟随电量图标 / 经典细圆环」三种任务栏样式。更多预览见下文。
- **支持平台：** 主要验证 Windows 11；代码同时支持 Windows 10。新的 WebView2 面板需要系统安装 WebView2 Runtime；如果缺少 WebView2 或 pywebview，程序会自动回退到旧版 Tk 面板。
- **数据来源：** 目前**只读取 Razer Synapse 4 写在本机的日志**。现阶段这是一个**只读、只面向雷蛇**的工具。
- **其他品牌：** **暂不支持。** Logitech（罗技）、SteelSeries（赛睿）、Corsair（海盗船）、Microsoft（微软）、Keychron、通用 HID 设备等非雷蛇品牌目前都没有适配器，也不声称能够使用。维护者手上没有这些品牌的硬件，因此不会发布未经实机验证的适配器。欢迎参考[其他品牌与贡献者工具](#其他品牌与贡献者工具)和[路线图](docs/open-source/ROADMAP.md)。

### 当前兼容性

| 设备 | 当前状态 | 说明 |
|---|---|---|
| Razer DeathAdder V4 Pro / 炼狱蝰蛇 V4 专业版（产品 ID 190） | 主要测试设备 | 电量、预计可用时间、历史、使用统计、DPI 档位、固件与规格均已验证；2.0.0 的 WebView2 设备面板在这款鼠标上完成验证。 |
| Razer Viper V2 Pro / 毒蝰 V2 专业版（产品 ID 165） | 早期测试中可识别 | 对结构兼容的 Synapse 日志提供过历史支持；不是 2.0 界面验证的主要设备。 |
| 其他雷蛇型号 | 尽力而为 / 未知 | 如果 Synapse 写出了结构相近的日志并提供相同字段，可能可以使用，但不保证。欢迎提交设备兼容性报告。 |
| Logitech、SteelSeries、Corsair、Microsoft、Keychron、通用 HID 等 | **暂不支持** | 没有实现或验证过任何适配器。如果你有对应硬件，可以协助收集脱敏证据，供未来可能实现的只读适配器参考。 |

一句话总结：**目前只支持本机的 Razer Synapse 4 日志**；主要测试型号是炼狱蝰蛇 V4 专业版，其他雷蛇型号属于尽力而为；**其他品牌尚未支持，维护者也没有这类硬件**，请勿把本项目理解为通用外设电量工具。Synapse 才是数据的源头，必须已安装并至少运行过一次。

程序不会绕过设备安全机制，不会为了读取电量而向 HID 设备发送特性报告等请求，也不会修改 DPI、轮询率、宏或固件。它只读取 Synapse 已经写入本机的数据。

2.0.2 任务栏电量组件与设置联动（离屏原生 DPI 渲染预览）：曜石仪表实时跟随主题强调色；偏低/告急使用新的紫/玫红色板并可独立选择；切到「跟随电量图标」后，六种图标样式、配色和透明底会直接显示在任务栏上；经典细圆环保留固定状态色。

![2.0.2 外观联动预览：曜石仪表五色、跟随电量图标与悬停卡片](docs/screenshots/taskbar-widget-2.0.2-preview.png)

![2.0.2 跟随电量图标模式下的设置中心（外观页）](<docs/screenshots/外观设置-2.0.2-跟随图标.png>)

## 主要功能

- **电量、托盘与任务栏小组件：** 实时电量、低/严重低电量和充满提醒、充电状态；悬浮卡片和曜石仪表使用所选主题强调色、偏低色与告急色。电量状态由数值决定：≥50% 正常、20–49% 偏低、<20% 告急；颜色仅影响显示，切换时还会改变徽标图标与文字，不会出现分界状态错乱。
- **设置中心：** 点击主面板的「设置」或托盘「打开设置…」打开同一桌面对话框，分为 **外观 / 通用 / 语言 / 关于**。外观页只显示对当前显示位置与样式真正有效的选项，修改即时生效，并预览正常、偏低、告急、充电四种状态；通用页管理自启、更新、提醒、全屏静音、雷云守护与首选设备；语言页即时切换简体中文 / English；关于页展示版本、作者、MIT 许可、项目链接与商标声明。全部设置可键盘/读屏操作。
- **设备面板（WebView2）：** 大号电量圆环、预计可用时间及其估算依据、产品外观图、六项设备规格、DPI 档位条（仅展示）、可悬停查看数值的电量历史曲线，以及使用与耗电统计。
- **电量趋势：** 支持 24 小时、7 天和全部历史，本机最多保留 1,000 个记录点；坐标轴自适应，曲线平滑填充，悬停显示十字线与数值。
- **使用洞察：** 今天、昨天、7 日均值、上周均值，按天耗电柱状图，以及按充电周期查看耗电、时长和柱状图。
- **智能充放电估算：** 将近期的放电速度与已学习的历史数据融合；数据不足或已经过时时会明确标注。
- **带签名的自动更新：** Ed25519 签名的更新清单加 SHA-256 校验；PyInstaller onedir 打包，更新器支持回滚。
- **旧版回退界面：** 没有 WebView2 的电脑仍可使用旧 Tk 面板（`--panel-tk` 或配置 `web_panel: false`）。
- **隐私优先：** 数据只在本机处理，不包含统计、广告或日志上传。
- **公开的贡献者工具：** `tools/` 下提供面向其他品牌的只读证据收集脚本；它不属于运行时，也不会打包进发行版。

各版本变化：英文见 [`CHANGELOG.md`](CHANGELOG.md)，中文用户向说明见 [`更新日志.txt`](更新日志.txt)。

## 安装

### 发行包（普通用户推荐）

官方打包版本通过项目自带的签名更新通道和 GitHub Releases 发布；如果某个版本尚未出现在 Releases 中，请以签名更新通道推送的版本为准。下载并解压发行压缩包后，运行 `安装.cmd`（安装脚本），或者直接从解压目录启动 `RazerBatteryTray.exe`。

Windows 11 自带 WebView2 Runtime。Windows 10 如果缺少它，请安装 Microsoft Edge WebView2 Runtime，否则程序会使用旧版 Tk 面板。

程序运行时数据保存在 `%LOCALAPPDATA%\RazerBatteryTray`（历史、使用统计、配置、日志）。覆盖安装新版本不会清除这些数据。

### 从源码运行

环境要求：Windows 10/11 x64、Python 3.13、已安装并可正常显示电量的 Razer Synapse 4。只有安装 `pip` 依赖以及程序可选的产品图/更新检查需要联网。

```powershell
py -3 -m pip install -r requirements.txt
py -3 app\razer_tray.py --devices   # 检查能否发现 Synapse 日志和设备
py -3 app\razer_tray.py             # 启动托盘程序
```

左键单击托盘图标即可打开设备面板。开发时可以运行 `py -3 app\web_panel.py` 输出一次性的状态快照，不会写入鼠标设置。

## 从源码构建

运行时依赖锁定在 [`requirements.txt`](requirements.txt) 中。下面的命令会构建 onedir 可执行文件、刷新发行目录和压缩包，并检查打包出的 exe 是否为本次新构建的版本：

```powershell
tools\tools_release.cmd              # PyInstaller -> build_release -> 新鲜度检查；不上传
tools\tools_release.cmd install      # 另外安装到本机
```

构建产物保留在 `dist/`：`RazerBatteryTray\` 是 PyInstaller 构建目录，另有 `RazerBatteryTray-<ver>\` 和对应的 `.zip`。签名与发布（`tools_publish_update.py`）需要私有密钥，这些密钥有意不放在仓库里；**Fork 必须生成自己的密钥对，并修改更新地址和内置的更新公钥**。细节见 [`docs/open-source/ROADMAP.md`](docs/open-source/ROADMAP.md) 及源码说明。

## 项目结构

```text
app/        Python 运行时源码、assets/、web/（HTML/CSS/JS 面板）、PyInstaller 配置与安装脚本
tools/      发布流程（构建/安装/签名/发布）+ 公开的贡献者工具（证据收集脚本，不打包进运行时）
dev/        诊断与开发辅助脚本（运行时不依赖，也不随发行包分发）
docs/       截图、法律与开源说明、路线图、证据收集指南、历史文档
dist/       当前发行构建产物（已写入 .gitignore）
keys/       凭据与更新签名私钥（已写入 .gitignore，绝不随发行包分发）
archive/    本地旧版本归档（已写入 .gitignore；不属于公开源码树）
```

面向用户的入口是 `app\razer_tray.py`、`app\web_panel.py`、`app\web\index.html` 和 `app\assets\`。架构与 Windows 相关注意事项写在模块的文档字符串和注释中。

更多 2.0.5 界面预览：[外观·跟随电量图标](<docs/screenshots/设置-2.0.5-外观-跟随电量图标.png>) · [外观·托盘图标](<docs/screenshots/设置-2.0.5-外观-托盘图标.png>) · [通用](<docs/screenshots/设置-2.0.5-通用.png>) · [语言](<docs/screenshots/设置-2.0.5-语言.png>) · [关于](<docs/screenshots/设置-2.0.5-关于.png>) · [English Appearance](<docs/screenshots/设置-2.0.5-外观-English.png>) · [English About](<docs/screenshots/设置-2.0.5-关于-English.png>)。

## 隐私与联网行为

- 电量读数、配置档、使用计数和历史都来自本机 Synapse 4 日志，由程序在 `%LOCALAPPDATA%\RazerBatteryTray` 本地处理。
- 不包含遥测、账号系统、统计分析、广告或日志上传。
- 官方打包版可能产生的网络行为只有：(1) 本地缺少某款设备的图片时，从雷蛇公开的产品图片 CDN 获取并缓存在本机，近期多次失败后会跳过；(2) 自动向配置好的签名更新清单地址检查版本，只有存在更新的已签名版本时才会下载更新；(3) 点击面板里的按钮时启动 Razer Synapse，这属于打开本机已安装的程序。
- 面向其他用途的 Fork 或重新打包应修改 `update_url` 和程序内置的更新公钥。程序不会修改你的鼠标设置。
- 贡献者证据收集脚本与运行时相互独立：它不访问网络、不上传任何内容，只在本地生成报告，是否公开发布完全由你决定。详见[使用说明](docs/open-source/OTHER_BRAND_EVIDENCE.md)。

## 其他品牌与贡献者工具

**其他品牌目前不支持。** 项目没有 Logitech、SteelSeries、Corsair、Microsoft、Keychron 或通用 HID 的适配器，维护者也没有相应硬件可用于测试；同时，通用 HID 并没有一个可以直接打开就能读到所有鼠标电量的统一标准。

如果你拥有其他品牌的硬件并愿意帮忙，请从只读证据收集脚本 [`tools/collect_battery_report.py`](tools/collect_battery_report.py) 开始。它只使用 Python 3 标准库，不需要管理员权限，也不会被打包进托盘程序。默认模式只收集清单，**不会读取厂商日志或配置文件的内容**。

```powershell
py -3 tools\collect_battery_report.py --help
py -3 tools\collect_battery_report.py --self-test   # 离线合成数据自检，不读取本机真实数据
py -3 tools\collect_battery_report.py               # 生成脱敏 Markdown 报告后请先自行检查
```

它会收集这些线索：

- 操作系统版本与构建号；已安装的相关厂商软件名称、版本；正在运行的厂商进程名称和相关 Windows 服务；
- Windows PnP 报告的鼠标、键盘、HID 设备名称、型号级硬件 ID（VID/PID 等），以及系统电池类设备和 `Win32_Battery` 信息；
- 已知或名称匹配的厂商软件数据/日志目录是否存在，以及目录名、相关文件名、大小、修改时间等安全元数据。

如果你愿意提供更多线索，可以显式加上 `--include-log-excerpts`：脚本才会读取最近的相关厂商文本日志末尾，并只摘录自动脱敏后的、与电池/充电关键词相关的短片段。还可以用 `--json PATH` 另外保存一份同样脱敏的结构化 JSON。脚本**不会**记录键盘输入或原始输入流量，不会打开 HID 设备查询电量，不会绕过任何安全机制，不会安装软件或联网。自动脱敏会尽力处理序列号、用户名、计算机名、令牌/密钥等，但**不能保证万无一失，发布前务必自己通读一遍**。

收集完成后，请通过 **Other-brand battery support report** Issue 模板提交生成的报告（可直接粘贴或作为附件），并填写品牌型号、连接方式、固件以及厂商软件里能看到哪些电量信息。维护者或社区贡献者可以据此判断：是否有可能利用厂商已经为本机用户写下的官方本地 API、日志或文件，添加一个只读的适配器或协议支持。这属于**尽力而为的社区协作，取决于是否有相应硬件和贡献者，不承诺一定支持，也没有 ETA**。运行脚本或提交 Issue 都不会让设备立刻变成“已支持”，请把它当作提供线索，而不是通用兼容性的承诺。

完整说明、隐私注意事项与局限性见 [`docs/open-source/OTHER_BRAND_EVIDENCE.md`](docs/open-source/OTHER_BRAND_EVIDENCE.md)。

## 贡献与安全

- 提交 Pull Request 前请先阅读 [`.github/CONTRIBUTING.md`](.github/CONTRIBUTING.md)。雷蛇型号使用 **Device compatibility report** 模板；其他品牌请使用 **Other-brand battery support report** 模板并附上证据收集脚本生成的脱敏报告。
- 安全问题请按 [`.github/SECURITY.md`](.github/SECURITY.md) 私下报告，不要在公开 Issue 中粘贴漏洞细节或任何密钥。任何时候都不要公开访问令牌、OSS 凭据、更新签名私钥、设备序列号或未脱敏的个人日志。
- 社区交流请保持友善、尊重事实；关于兼容性，请如实说明你测试过的硬件、固件版本以及哪些部分没有条件验证。没有验证过的内容，欢迎写成“待验证”，而不是“应该支持”。
- **发布与暂停：** 这是一个业余项目，提交可以勤，但稳定版会攒成一批再发；普通改进通常按周/双周节奏，只有确认影响使用的回归或严重问题才优先热修。详见[发布节奏与更新成本](docs/open-source/RELEASE_POLICY.md)。

## 许可、Fork 与声明

- **项目原创代码与原创文档**采用 **MIT License**，见 [`LICENSE`](LICENSE)。软件按“现状”提供，不附带任何明示或暗示的保证；完整免责声明见许可证与 [`NOTICE.md`](NOTICE.md)。
- **欢迎在 MIT 许可下 Fork 和再分发**，但请保留署名。如果你修改后重新发布，请保留原始版权声明和许可证文本，保留 [`NOTICE.md`](NOTICE.md) 及相关第三方声明，并链接回[原仓库](https://github.com/IchigayaAr1sa/RazerBatteryTray)、说明你做了哪些改动。Fork **不得暗示获得原项目或 Razer 的官方认可、赞助或从属关系**；同时必须使用**你自己的签名密钥、更新地址和公钥**，不要复用维护者的私钥、签名更新通道或把构建冒充为官方版本。
- **MIT 不覆盖的内容：** Razer 名称、标识、官方产品渲染图/照片及其他第三方产品图片、商标和第三方依赖仍归各自权利人所有，并适用其各自许可。详见 [`NOTICE.md`](NOTICE.md) 和 [`docs/open-source/THIRD_PARTY_NOTICES.md`](docs/open-source/THIRD_PARTY_NOTICES.md)。
- 项目方向与多品牌边界见 [`docs/open-source/ROADMAP.md`](docs/open-source/ROADMAP.md)；为什么不会每个小改动都立刻发稳定版、以及如何控制 OSS 更新流量，见[发布节奏与更新成本](docs/open-source/RELEASE_POLICY.md)。以上声明是出于善意的工程说明，不构成法律意见。

---

[English](README.en.md) · [回到顶部](#razerbatterytray)
