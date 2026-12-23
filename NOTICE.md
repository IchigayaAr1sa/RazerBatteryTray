# Notice / 声明

This file is part of the project's public documentation. It does not modify the MIT license in [`LICENSE`](LICENSE); it records which materials are **not** ours to license and which third-party components are involved.

## 1. Non-affiliation / 非官方声明

**English.** RazerBatteryTray is an independent, unofficial, fan-made utility. It is not affiliated with, authorized, sponsored, endorsed by, or in any way officially connected with Razer Inc. or any of its subsidiaries or affiliates. “Razer”, “DeathAdder”, “Viper”, “Synapse” and other product names, logos and marks are trademarks or registered trademarks of their respective owners. Third-party names are used only to identify compatible hardware and software and to provide attribution. They do not imply endorsement or partnership.

**中文。** RazerBatteryTray 是独立的非官方工具，与 Razer Inc. 及其子公司、关联公司没有任何从属、授权、赞助、背书或官方联系。“Razer”“DeathAdder”“Viper”“Synapse”等产品名称、标识和商标归各自权利人所有。第三方名称仅用于说明兼容设备和来源归属，不代表认可、合作或授权。

## 2. What the project does / 项目做什么

- Reads battery, profile, DPI-stage and related information **only from local log files written by Razer Synapse 4** on the user's own computer. The display of DPI stages is read-only; the app does not change DPI, polling rate, macros or any other mouse setting.
- Does not bypass authentication, licensing, firmware protections or access controls, and does not include code copied from Razer's proprietary software.
- Is not a replacement for Synapse. A working Synapse installation and compatible device remain necessary for data to exist.
- May fetch a product picture from Razer's public product image server only when no local picture is available, and a packaged release may check a signed update manifest. Source forks can disable or replace these endpoints. See [`README.md`](README.md#privacy--network).

## 3. Third-party assets and trademarks / 第三方素材与商标

The MIT license applies to **original project code and original documentation**, not to third-party materials. In particular:

- Razer product names, official product renders/photographs and other trademarks are not licensed under MIT. Product images included in a source checkout, documentation screenshots or a release package remain the property of their respective rights holders and are used for identification, compatibility illustration or documentation only.
- Screenshots may show real-world compatibility data such as a device name, generic profile name, battery readings and a UI design. They are illustrative; item-level values are not a statement of any user's current battery.
- Third-party reference material used during early research (for example OmniHID binaries or decompiled sources) is **not** part of the public repository or release packages.
- If you are a rights holder and believe a particular asset should be removed or replaced, please open an issue or contact the maintainer; assets can be taken down independently of the code license.

## 4. Third-party software / 第三方软件

The application is built with open-source dependencies. Their licenses remain in force; see [`THIRD_PARTY_NOTICES.md`](docs/open-source/THIRD_PARTY_NOTICES.md) for the component list and license identifiers. Notable cases:

- **pystray** is LGPL-3.0; it is used as an independent Python dependency and is not statically merged into original project source.
- **PyInstaller** is GPL-2.0-or-later with a special exception permitting distribution of bundled executables.
- **Microsoft Edge WebView2** runtime/SDK components are supplied by Microsoft under Microsoft's terms, not under this project's MIT license.

Nothing in this project's MIT license grants rights to third-party names, logos, product pictures or software.

## 5. Privacy and warranty / 隐私与保证

**English.** No telemetry, analytics, advertising identifiers or cloud upload of logs is built in. Battery data is processed locally. The software is provided “as is”, without warranty of any kind. Battery estimates are heuristic approximations from observed discharge/charge history and may be inaccurate; do not rely on them for safety, aviation, medical or other critical decisions. You use the software at your own risk. Third-party services (Razer Synapse, Razer image servers, GitHub, the release mirror) have their own terms and privacy practices.

**中文。** 软件不包含遥测、统计、广告标识或日志上传，电量数据只在本机处理。软件按“现状”提供，不附带任何明示或暗示的保证；预计可用时间只是根据历史充放电数据做的估算，可能不准，不能用于安全、医疗、航空等关键决策，使用风险自负。Razer Synapse、Razer 图片服务器、GitHub、更新镜像等第三方服务适用各自的条款与隐私政策。

This notice is a good-faith engineering statement, not legal advice.
