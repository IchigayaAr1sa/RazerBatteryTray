# Notice / 声明

This file is part of the project's public documentation. It does not modify the MIT license in [`LICENSE`](LICENSE); it records which materials are **not** ours to license, which third-party components are involved, and the good-faith expectations that accompany forks and redistributions. It is an engineering statement, not legal advice.

本文件是项目公开文档的一部分，不修改 [`LICENSE`](LICENSE) 中的 MIT 许可；它说明哪些材料并非本项目所能授权、涉及哪些第三方组件，以及我们对 Fork 和再分发出于善意的说明。这是工程层面的声明，不构成法律意见。

**Project name / 项目名称.** **Voltpebble** is the current name of this project. **RazerBatteryTray** is its former name and a historical alias retained only where needed for compatibility with pre-2.1.0 installations and upgrade migration; references to the old name describe that history.

**项目名称。** **Voltpebble** 是本项目当前名称。**RazerBatteryTray** 是原名，仅作为历史名称以及兼容 2.1.0 之前的旧安装、升级迁移所需的别名保留；文档中提及旧名时均指这段历史。

## 1. Hobby project, non-affiliation and scope / 业余爱好项目、非官方声明与支持范围

**English.**

- Voltpebble is an **amateur, spare-time hobby project**. It is built and shared by an individual maintainer with help from volunteers; there is no company or staffed team behind it. It comes with **no SLA, no guaranteed support, no guaranteed response time and no promised roadmap dates**. It is shared in the hope that it may be useful; issues and pull requests are welcome but may be answered slowly or not at all.
- It is an independent, unofficial utility. It is **not affiliated with, authorized, sponsored, endorsed by, or in any way officially connected with Razer Inc.** or any of its subsidiaries or affiliates. “Razer”, “DeathAdder”, “Viper”, “Synapse” and other product names, logos and marks are trademarks or registered trademarks of their respective owners. Third-party names are used only to identify compatible hardware and software and to give attribution. They do not imply endorsement, partnership or certification.
- **Support scope today:** only battery and related data read from local **Razer Synapse 4** logs is supported, and the app is read-only. The primary tested device is Razer DeathAdder V4 Pro (product 190); Razer Viper V2 Pro (product 165) was recognized in earlier testing. Other Razer models are **best-effort only** and may not work if Synapse does not write compatible fields.
- **Other brands are not supported.** Logitech, SteelSeries, Corsair, Microsoft, Keychron, generic HID and other non-Razer hardware have no implemented or verified adapter. The maintainer does not own such hardware. Nothing in this repository should be read as a claim of universal mouse or peripheral support. The public evidence collector in `tools/collect_battery_report.py` only gathers redacted clues for possible future community work; running it or filing a report does not make a device supported and carries no promise or ETA.

**中文。**

- Voltpebble 是一个**利用业余时间开发和维护的个人爱好项目**，由个人维护者与志愿贡献者共同改进，背后没有公司或专职团队。项目**不提供 SLA、不保证支持、不保证回复时限，也不承诺路线图日期**。作者只是希望它可能对别人有用才分享出来；欢迎 Issue 和 Pull Request，但回复可能很慢，也可能没有精力处理。
- 本项目是独立、非官方的工具，与 Razer Inc. 及其子公司、关联公司**没有任何从属、授权、赞助、背书或官方联系**。“Razer”“DeathAdder”“Viper”“Synapse”等产品名称、标识和商标归各自权利人所有。第三方名称只用于说明兼容设备与来源归属，不代表认可、合作、认证或授权。
- **目前的支持范围：** 仅支持读取本机 **Razer Synapse 4** 写入的日志中的电量及相关数据，且程序只读。主要测试设备是 Razer DeathAdder V4 Pro 炼狱蝰蛇 V4 专业版（产品 ID 190），Razer Viper V2 Pro 毒蝰 V2 专业版（产品 ID 165）在早期测试中可识别。其他雷蛇型号仅**尽力而为**，如果 Synapse 没有写入兼容字段就可能无法使用。
- **其他品牌暂不支持。** Logitech（罗技）、SteelSeries（赛睿）、Corsair（海盗船）、Microsoft（微软）、Keychron、通用 HID 及其他非雷蛇硬件都没有已实现或经过验证的适配器，维护者也没有这些品牌的硬件。仓库中的任何内容都不应被理解为声称支持所有鼠标或外设。`tools/collect_battery_report.py` 只是为未来可能的社区协作收集脱敏线索的公开工具；运行它或提交报告不会让设备立刻获得支持，也不附带任何承诺或时间表。

## 2. What the project does / 项目做什么

**English.**

- Reads battery, profile, DPI-stage and related information **only from local log files written by Razer Synapse 4** on the user's own computer. Showing DPI stages is read-only; the app does not change DPI, polling rate, macros, firmware or any other mouse setting.
- Does not bypass authentication, licensing, firmware protections or access controls, and does not include code copied from Razer's proprietary software. It is not a replacement for Synapse: a working Synapse installation and compatible device remain necessary for data to exist.
- May fetch a product picture from Razer's public product image server only when no local picture is available, and a packaged release may check a signed update manifest. Source forks can disable or replace these endpoints. See [`README.en.md`](README.en.md#privacy--network).
- Public contributor tooling under `tools/` is original project code, not part of the tray runtime, and is not included in packaged releases. The battery evidence collector is read-only and uploads nothing. Its optional log excerpts are processed locally and may be shared only at the user's discretion after review; the report is not a support guarantee or a substitute for the vendor's own software.

**中文。**

- 电量、配置档、DPI 档位等信息**只从用户本机 Razer Synapse 4 写入的本地日志**读取。DPI 档位只做展示，程序不会修改 DPI、轮询率、宏、固件或任何其他鼠标设置。它不能替代 Synapse，仍需要正常工作且兼容的 Synapse 环境才能产生数据。
- 不绕过认证、授权、固件保护或访问控制，也不包含从雷蛇专有软件复制的代码。
- 只有在本地缺少产品图片时才可能访问雷蛇公开产品图片服务器，打包版还可能检查签名更新清单；源码 Fork 可以关闭或替换这些地址，见 [`README.md`](README.md#隐私与联网行为)。
- `tools/` 下的公开贡献者工具是项目原创代码，不属于托盘运行时，也不会打包进发行版。电量证据收集脚本只读且不上传任何内容；可选日志摘录在本机处理，是否分享完全由用户检查后自行决定，报告不构成支持保证，也不能替代厂商官方软件。

## 3. Forks and redistribution / Fork 与再分发

**English.** We welcome forks and redistribution of the original code and documentation under the MIT License. If you fork or redistribute, please honor both the license and the project's attribution expectations:

- Keep the original copyright notice and the MIT permission notice in copies or substantial portions of the software, as required by [`LICENSE`](LICENSE), and clearly identify the source as the [original Voltpebble repository](https://github.com/IchigayaAr1sa/Voltpebble) (formerly RazerBatteryTray).
- Link back to the original repository from your project page or documentation so users can find the upstream project, and state clearly what you changed. Retain [`NOTICE.md`](NOTICE.md), [`THIRD_PARTY_NOTICES.md`](docs/open-source/THIRD_PARTY_NOTICES.md) and any third-party license texts that apply to what you distribute.
- Do not imply that your fork, build, domain, download package or update feed is official, endorsed by, affiliated with or sponsored by the original project or Razer. Do not reuse the project's name or product art in a way that suggests official status. Use your own signing keys and your own update URL/public key; never reuse the maintainer's private signing keys or signed update channel. Forks are independent and the original maintainer is not responsible for modified builds.
- The MIT License does not grant rights to third-party trademarks, logos, official product imagery or proprietary software. Review section 4 and 5 below and the licenses of any dependencies you add or upgrade.

**中文。** 我们欢迎在 MIT 许可下 Fork、修改和再分发本项目的原创代码与文档。请在 Fork 或再分发时同时尊重许可证和项目的署名期待：

- 按 [`LICENSE`](LICENSE) 的要求，在软件副本或重要部分中保留原始版权声明和 MIT 许可文本，并清楚标明来源为 [Voltpebble 原仓库](https://github.com/IchigayaAr1sa/Voltpebble)（原名 RazerBatteryTray）。
- 请在项目主页或文档中链接回原仓库，方便用户找到上游项目，并说明你做了哪些修改。保留 [`NOTICE.md`](NOTICE.md)、[`THIRD_PARTY_NOTICES.md`](docs/open-source/THIRD_PARTY_NOTICES.md) 以及你所分发内容适用的第三方许可文本。
- 不要暗示你的 Fork、构建、域名、下载包或更新源是官方的，也不要暗示获得原项目或 Razer 的认可、赞助或从属关系。不要以让人误以为官方的方式使用项目名称或产品图片。请使用**自己的签名密钥、自己的更新地址和公钥**，绝不复用维护者的签名私钥或签名更新通道。Fork 是独立项目，原维护者不对修改后的构建负责。
- MIT 许可不授予第三方商标、标识、官方产品图片或专有软件的任何权利。请同时阅读下文第 4、5 节，以及你新增或升级依赖所适用的许可。

## 4. Third-party assets and trademarks / 第三方素材与商标

The MIT license applies to **original project code and original documentation**, not to third-party materials. / MIT 许可只适用于**项目原创代码与原创文档**，不适用于第三方素材。

- Razer product names, official product renders/photographs and other trademarks are not licensed under MIT. Product images included in a source checkout, documentation screenshots or a release package remain the property of their respective rights holders and are used for identification, compatibility illustration or documentation only. / Razer 产品名称、官方产品渲染图/照片及其他商标不在 MIT 授权范围内；源码、文档截图或发行包中的产品图片归各自权利人所有，仅用于说明兼容设备或文档展示。
- Screenshots may show real-world compatibility data such as a device name, a generic profile name, battery readings and a UI design. They are illustrative; item-level values are not a statement of any user's current battery. / 截图可能包含设备名、配置档名、电量数值或界面设计等实际兼容性信息，仅作示意，不代表任何用户当前的准确电量。
- Third-party reference material used during early research (for example OmniHID binaries or decompiled sources) is **not** part of the public repository or release packages. / 早期调研中接触到的第三方参考材料（例如 OmniHID 二进制或反编译内容）不属于公开仓库或发行包的一部分。
- If you are a rights holder and believe a particular asset should be removed or replaced, please open an issue or contact the maintainer; assets can be taken down independently of the code license. / 如果你是权利人并认为某项素材应当移除或替换，请通过 Issue 联系维护者；相关素材可以在不影响代码许可的情况下单独下架或替换。

## 5. Third-party software / 第三方软件

The application is built with open-source dependencies. Their licenses remain in force; see [`THIRD_PARTY_NOTICES.md`](docs/open-source/THIRD_PARTY_NOTICES.md) for the component list and license identifiers. Notable cases / 应用使用开源依赖构建，各依赖仍适用自己的许可，组件清单与许可标识见 [`THIRD_PARTY_NOTICES.md`](docs/open-source/THIRD_PARTY_NOTICES.md)。其中：

- **pystray** is LGPL-3.0; it is used as an independent Python dependency and is not statically merged into original project source. / pystray 采用 LGPL-3.0，作为独立 Python 依赖使用，未静态并入项目原创源码。
- **PyInstaller** is GPL-2.0-or-later with a special exception permitting distribution of bundled executables. / PyInstaller 适用 GPL-2.0-or-later 及允许分发打包可执行文件的特别例外。
- **Microsoft Edge WebView2** runtime/SDK components are supplied by Microsoft under Microsoft's terms, not under this project's MIT license. / Microsoft Edge WebView2 运行时/SDK 组件由 Microsoft 按其条款提供，不适用本项目 MIT 许可。
- **Razer Synapse 4**, Razer's services and any other vendor software are proprietary third parties, not bundled or licensed by this project. The public evidence collector uses only the Python standard library and built-in Windows PowerShell; it does not redistribute vendor software. / Razer Synapse 4、Razer 服务及其他厂商软件属于专有第三方软件，本项目不打包也不授权它们；公开证据收集脚本只使用 Python 标准库和 Windows 自带 PowerShell，不再分发任何厂商软件。

Nothing in this project's MIT license grants rights to third-party names, logos, product pictures, trademarks or software. / 本项目的 MIT 许可不授予第三方名称、标识、产品图片、商标或软件的任何权利。

## 6. Privacy, warranty and estimates / 隐私、保证与估算

**English.** No telemetry, analytics, advertising identifiers or cloud upload of logs is built in. Battery data is processed locally. The software is an amateur hobby project provided **“as is”, without warranty of any kind, express or implied**, and without any SLA or guaranteed support. Battery estimates are heuristic approximations from observed discharge/charge history and may be inaccurate; do not rely on them for safety, aviation, medical, financial or other critical decisions. You use the software at your own risk. The contributor evidence collector is also provided as-is; its automatic redaction is best-effort and cannot guarantee that a report is free of personal or sensitive information, so you are responsible for reviewing anything you publish. Third-party services (Razer Synapse, Razer image servers, GitHub, any release mirror) have their own terms and privacy practices.

**中文。** 软件不包含遥测、统计、广告标识或日志上传，电量数据只在本机处理。本项目是个人业余爱好项目，软件按**“现状”提供，不附带任何明示或暗示的保证**，也不提供 SLA 或保证支持。预计可用时间只是根据观察到的充放电历史做的启发式估算，可能不准确，不能用于安全、医疗、航空、财务等关键决策，使用风险自负。贡献者证据收集脚本同样按现状提供，其自动脱敏是尽力而为，不能保证报告绝对不含个人信息或敏感内容，发布前请自行检查并承担相应责任。Razer Synapse、Razer 图片服务器、GitHub、更新镜像等第三方服务适用各自的条款与隐私政策。

This notice is a good-faith engineering statement, not legal advice. / 本声明是出于善意的工程说明，不构成法律意见。
