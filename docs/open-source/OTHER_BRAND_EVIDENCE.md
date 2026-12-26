# Other-brand battery evidence collection / 其他品牌电量线索收集

[English](#english) · [中文说明](#中文说明)

## English

### What this is (and what it is not)

Voltpebble (formerly RazerBatteryTray) is currently a **Razer-only, read-only** project: it reads battery data only from local Razer Synapse 4 logs. The primary tested device is the Razer DeathAdder V4 Pro; other Razer models are best-effort. **Logitech, SteelSeries, Corsair, Microsoft, Keychron, generic HID and every other non-Razer brand are not supported yet.** The maintainer is an individual working on a spare-time hobby project, has no company or team behind it, and does not own hardware from those brands.

[`tools/collect_battery_report.py`](../../tools/collect_battery_report.py) is a public contributor tool for those other brands. It gathers a small, redacted inventory of clues that may help maintainers or community contributors decide whether a read-only adapter or protocol could be built from official local data the vendor already provides to the user (local logs, documented local APIs/SDKs, or files the vendor software writes). It does **not** implement an adapter, does **not** make a brand supported, and comes with **no promise of support and no ETA**. Any future work is best-effort, volunteer-driven, and needs real hardware plus someone who can test it.

This tool is separate from the tray runtime. It is not bundled into release builds, and it is not needed by existing Razer users. It makes no network requests and never uploads anything.

### Requirements

- Windows 10 or Windows 11.
- Python 3.13 recommended (the version the app uses; the script uses only the standard library, so there is nothing to `pip install`). It was self-tested on Python 3.13.0.
- The built-in Windows PowerShell (`powershell.exe`, version 5.1 or later) for read-only PnP/CIM/service/process inventory. No extra modules are installed.
- **No administrator rights.** Registry reads are limited to uninstall entries, and the PowerShell queries used are normal user-readable inventory.
- A vendor's own software installed and configured is helpful, but not required to run the inventory.

### Quick start

Run from the repository root in Windows PowerShell. Use the `py -3` launcher so the intended Python installation is selected.

```powershell
# Show all options and examples
py -3 tools\collect_battery_report.py --help

# Offline synthetic checks; does not inspect this PC
py -3 tools\collect_battery_report.py --self-test

# Recommended first run: inventory only, no log/config contents read
py -3 tools\collect_battery_report.py

# Choose the output path explicitly
py -3 tools\collect_battery_report.py --output battery-support-report.md

# Optional: also save the same redacted inventory as JSON
py -3 tools\collect_battery_report.py --output battery-support-report.md --json battery-support-report.json

# Opt in to short, automatically redacted battery-related log excerpts
py -3 tools\collect_battery_report.py --include-log-excerpts --output battery-support-report-with-excerpts.md
```

By default the Markdown report is written to `battery-support-report-<UTC timestamp>.md` in the current directory. `--output -` prints only the Markdown report to stdout; `--json -` does the same for JSON. Status messages go to stderr when stdout is used for a report. The tool exits with code 0 on success, 2 for usage/non-Windows errors and 1 for collection/write failures. The optional JSON output uses `"schema": "voltpebble.other_brand_evidence"` with `"schema_version": 1`, and records the collector version and the Voltpebble repository URL under `generated_by`.

`--self-test` uses only in-memory synthetic strings and a temporary directory. It does not read this PC's environment, registry, devices or logs. Adding `--self-test --output sample.md` saves the clearly fictional inventory-only sample report for previewing the format.

### What the report collects

| Section | Contents | Notes |
|---|---|---|
| At a glance / System | Windows edition, version, build, architecture; Python and tool versions | No computer name or username is put in the report. |
| Installed vendor software | Uninstall-registry entries whose display name or publisher matches a vendor keyword: name, version, publisher, install location | Heuristic. Microsoft Store or per-user apps may be missing. Install paths become environment placeholders such as `%ProgramFiles%`. |
| Processes and services | Running process names and Windows services whose names match a vendor keyword: service name, display name, state, start mode | Names only; no command lines, memory contents or window titles. |
| Input / HID devices | Present PnP devices in `Mouse`, `Keyboard` and `HIDClass`: friendly name, class, status, manufacturer, coarse connection type, model-level hardware IDs | Windows instance IDs are not included. `DEV_<12 hex>` compact Bluetooth device addresses are redacted even inside hardware IDs. |
| Battery-related Windows data | PnP devices in the `Battery` class, and `Win32_Battery` name/status/charge fields | These generic Windows views usually describe the laptop/system battery, sometimes standard Bluetooth battery services. They are not a reliable test for whether vendor software shows peripheral battery level. |
| Vendor software data locations | Existence of known candidate folders plus top-level app-data folders matching a vendor keyword; top-level entry names; relevant file names, sizes and UTC modification times | Metadata only, up to 5 folder levels deep, capped per folder. Relevant extensions include logs, config formats and local databases; databases are never opened. |
| Battery-related log excerpts (optional) | Up to 5 recent matching text logs, at most 6 short snippets per file, each around a battery-related keyword | Only with `--include-log-excerpts`. Tails up to 256 KiB per candidate file are decoded and searched. |
| Redaction summary / warnings | Counts per redaction category and any partial-collection warnings | Counts are diagnostics, not a guarantee of completeness. |

Locations checked include known candidates for Razer, Logitech (G HUB / Logi Options+), Corsair, SteelSeries, ROCCAT/Turtle Beach, ASUS, HyperX, Keychron, Microsoft Mouse and Keyboard Center, Glorious and Wooting, plus a top-level keyword scan under `%LOCALAPPDATA%`, `%APPDATA%` and `%ProgramData%`. Other vendor folder names may be matched only if they contain a keyword in the list. A folder match is a clue, not proof that it holds battery data. Symbolic links and Windows reparse points (including junctions) are not followed.

### Privacy model

The collector is built to bring back clues without bringing back your identity or secrets:

- **Omitted by design:** computer name, username, Windows PnP instance IDs, command lines, environment-variable values, full file contents, HID reports and any captured input. There is no input capture code at all.
- **Known local identity:** the current username, user domain(s), computer name and hostname are detected locally and replaced with `[REDACTED_IDENTITY]`. Profile paths are replaced with `%LOCALAPPDATA%`, `%APPDATA%`, `%USERPROFILE%`, `%TEMP%`, `%ProgramData%`, `%ProgramFiles%` and similar placeholders. Other `C:\Users\<name>` style paths are replaced by `[REDACTED_USER]`.
- **Secrets and tokens:** private-key blocks, JWT-looking strings, credentials in URLs, `Authorization`/`Cookie` headers, Bearer tokens and common token/password/secret/api-key/session fields in JSON-like, key=value, XML and CLI forms become `[REDACTED_SECRET]`-style markers. Long random-looking alphanumeric tokens and raw hex byte dumps are scrubbed too.
- **Serial numbers and identifiers:** fields named serial/serialNumber/sn/PSN/service tag/IMEI and similar become `[REDACTED_SERIAL]`. Email addresses, account SIDs, MAC addresses, IPv4 addresses, GUIDs in free text or file names, and long standalone numbers are replaced. Device manufacturers' model-level hardware IDs keep useful VID/PID and standard GUIDs; compact `DEV_` device addresses are masked.
- **Opt-in log excerpts:** the whole matching log line is redacted before a short window around the battery keyword is cut, so a secret just before the snippet is not accidentally left half-redacted. Only lines containing battery/charge/power-type keywords are eligible; unrelated lines are not copied. These are generic vendor text logs only: the tool never reads raw HID traffic, and it does not open database/cache files as text.

**Important limitations.** Automatic redaction is best-effort pattern matching, not a guarantee. It can miss personal data hidden in free-form text, profile names, unlabeled short serials, unusual binary encodings, proprietary log formats or screenshots. It can also over-redact and hide useful clues. Vendor logs may contain more than you expect. Default inventory mode is the lower-risk choice; only enable excerpts if you are willing to review them carefully.

**Always open and read the generated report before posting it.** Delete anything you are unsure about or that you do not want public. GitHub issues are public and may be indexed or mirrored. Store reports outside the repository if you do not plan to publish them; do not commit them to the project. Never attach raw vendor logs, `keys/` contents, tokens or unredacted screenshots. If you accidentally expose a credential, revoke or rotate it with the issuer immediately.

### What to do with the report

1. Run the collector, starting with the default inventory-only command.
2. Open the generated Markdown file and complete the **Reporter summary** at the top: brand and exact model, connection type (Bluetooth / 2.4 GHz dongle / USB cable), and what the vendor's own software shows for battery level or charging state and where.
3. Remove anything you do not want public. Optionally attach the JSON only if you find it useful; the Markdown report is the primary artifact.
4. Open the repository's **Other-brand battery support report** issue template and paste the report or attach the `.md`/`.txt` file. Add firmware version if the vendor software shows it. A short description of what you already tried is welcome.
5. Be honest about what you can help test. A future read-only adapter needs someone with the hardware to run and verify changes; saying whether you can keep the device available for follow-up tests is helpful.

### How the evidence may be used

Contributors may use the inventory to look for vendor-provided local logs, documented local APIs/SDKs or user-readable files that already contain battery level and charging state. A future provider would preferably normalize a read-only reading (level, charging state, timestamp and device identity) from such official local sources. Possible outcomes include "not feasible from local data", "needs more evidence", or a draft experimental adapter that needs a hardware owner to test it. There is no obligation, promise or schedule attached to any report.

Out of scope: bypassing authentication, licensing, firmware or device security; extracting credentials; capturing keystrokes or raw input; replaying proprietary protocols to defeat access controls; redistributing vendor binaries or third-party product art.

### Contributing and security

Read [`../../.github/CONTRIBUTING.md`](../../.github/CONTRIBUTING.md) and [`../../.github/SECURITY.md`](../../.github/SECURITY.md). Report security problems privately as described there, never in a public issue with live secrets or exploit details. The collector itself is original project code under the repository's MIT License; see [`../../LICENSE`](../../LICENSE), [`../../NOTICE.md`](../../NOTICE.md) and [`ROADMAP.md`](ROADMAP.md).

### Tool development notes

- Single file, Python standard library only; it does not import `app/` or `dev/` and adds no pip dependencies.
- `--self-test` currently runs 60 offline checks covering identity/path redaction, token/serial/network/opaque-token handling, idempotence, preservation of model-level hardware IDs and version fields, synthetic vendor-folder discovery, metadata-only inventory, opt-in snippet extraction and Markdown/JSON rendering. It exits non-zero on failure.
- Live inventory was intentionally kept separate from the self-test: it reads Windows registry and asks the built-in PowerShell for PnP/CIM data. The embedded PowerShell inventory is read-only and static. If it is unavailable or blocked, the report still renders with warnings and omits those sections where possible.
- Test changes with `py -3 tools\collect_battery_report.py --self-test` and inspect `--self-test --output <path>` in a Markdown viewer. Do not add real personal logs or serials as test fixtures; use synthetic values only.

## 中文说明

### 定位：只收集线索，不等于支持

Voltpebble（原名 RazerBatteryTray）目前**只读取 Razer Synapse 4 的本机日志**，是只读、只面向雷蛇的工具。主要测试设备是炼狱蝰蛇 V4 专业版（DeathAdder V4 Pro），其他雷蛇型号只能尽力而为。**Logitech（罗技）、SteelSeries（赛睿）、Corsair（海盗船）、Microsoft（微软）、Keychron、通用 HID 等非雷蛇品牌目前都不支持。** 这是一个利用业余时间维护的个人爱好项目，没有公司或团队，维护者也没有上述品牌的硬件。本项目不提供 SLA，也不保证某个品牌或型号最终会被支持。

[`tools/collect_battery_report.py`](../../tools/collect_battery_report.py) 是给这些其他品牌用户使用的公开贡献者工具。它只读收集一份尽量简短、自动脱敏的环境线索，帮助维护者或社区判断：能否利用厂商已经为本机用户提供的官方本地数据（本地日志、有文档的本地 API/SDK，或厂商软件自己写下的文件）实现只读适配。**它本身不实现任何适配器，不会因为运行了一次脚本或提交了一份报告就让某品牌变成“已支持”，也不承诺支持的品牌、功能或时间表。** 未来如果要做，也是社区志愿者在拥有真实硬件并能协助测试的前提下的尽力而为。

这个工具属于公开的仓库工具，不在托盘程序运行时里，也不会打进发行包；普通雷蛇用户不需要它。它不访问网络，也不会上传任何内容。

### 运行条件

- Windows 10 或 Windows 11。
- 推荐 Python 3.13（与程序运行时一致）；脚本只用标准库，**不需要 `pip install` 任何东西**。自检在 Python 3.13.0 上通过。
- 系统自带的 Windows PowerShell（`powershell.exe` 5.1 或更高）用于只读查询 PnP/CIM、服务和进程；不会安装额外模块。
- **不需要管理员权限**，不需要额外安装驱动，不会修改任何设置。

### 使用方法

在仓库根目录打开 Windows PowerShell。请使用 `py -3`，不要用裸 `python`，以免选到缺少运行库的解释器。

```powershell
# 查看全部参数和示例
py -3 tools\collect_battery_report.py --help

# 离线合成数据自检：不读取本机环境、注册表、设备或日志
py -3 tools\collect_battery_report.py --self-test

# 推荐先跑默认模式：只收集清单，不读取任何日志/配置文件的内容
py -3 tools\collect_battery_report.py

# 指定输出文件；可选地另存一份同样脱敏的 JSON
py -3 tools\collect_battery_report.py --output battery-support-report.md --json battery-support-report.json

# 可选：显式允许摘录最近的、与电池相关的厂商日志短片段（摘录会自动脱敏）
py -3 tools\collect_battery_report.py --include-log-excerpts --output battery-support-report-with-excerpts.md
```

默认在当前目录生成 `battery-support-report-<UTC 时间戳>.md`。`--output -` 把 Markdown 报告输出到标准输出，`--json -` 对 JSON 同理。可选的 JSON 输出使用 `"schema": "voltpebble.other_brand_evidence"` 和 `"schema_version": 1`，并在 `generated_by` 中记录脚本版本与 Voltpebble 仓库地址。报告是一份独立的 Markdown 文件，顶部有“Not supported yet（暂不支持）”的明确说明和供报告人补充的摘要栏，适合粘贴到 Issue 或作为附件上传。`--self-test --output sample.md` 会另外保存一份虚构的示例报告，方便预览格式。脚本不联网，也不会上传任何内容。

### 报告里有什么

- **系统：** Windows 版本、构建号、架构，以及 Python 和脚本版本。报告不写入计算机名和用户名。
- **已安装的相关厂商软件：** 从系统卸载注册表项中按品牌/厂商关键词匹配出的软件名称、版本、发布者、安装路径。属于启发式匹配，Microsoft Store 应用或某些按用户安装的软件可能找不到。安装路径会尽量替换为 `%ProgramFiles%` 等环境变量占位符。
- **进程与服务：** 名称匹配厂商关键词的运行中进程名，以及相关 Windows 服务的名称、显示名、运行状态和启动方式。只记名称，不读取命令行、窗口标题或进程内容。
- **输入/HID 设备：** Windows PnP 当前报告的鼠标、键盘、HIDClass 设备：友好名称、类别、状态、厂商、粗略连接类型，以及型号级硬件 ID（VID/PID 等）。不包含 Windows 实例 ID；硬件 ID 里的 `DEV_` 紧凑蓝牙地址也会打码。
- **Windows 电池类信息：** PnP `Battery` 类设备，以及 `Win32_Battery` 的名称、状态和电量字段。这些通常只反映笔记本/系统电池或少量标准蓝牙电池服务，**不能仅凭这里有没有鼠标就断定厂商软件有没有外设电量数据**。
- **厂商数据/日志位置：** 已知候选目录和 app-data 顶层名称匹配厂商关键词的目录是否存在，列出一级目录/文件名称，以及最多向下 5 层的相关文件名、大小和 UTC 修改时间。数据库只列元数据，不会打开读取。符号链接、目录联接等重解析点不会跟随。
- **可选的日志摘录：** 只有显式加 `--include-log-excerpts` 才会读取最近的相关文本日志末尾（每个候选最多末尾 256 KiB），最多展示 5 个有匹配的文件、每个文件最多 6 条短片段，只截取电池/充电类关键词附近的内容。
- **脱敏统计与警告：** 显示各类自动替换的次数，以及某些系统查询不可用时的提示。计数只是参考，不代表万无一失。

脚本识别的是启发式线索：没有匹配到厂商软件或目录，不代表对方没有电量数据；也可能只是软件名称、目录名不在关键词表中，或数据存放在别处。

### 隐私与脱敏：发布前请务必自己检查

脚本内置多层自动脱敏：

- **主动不收集：** 计算机名、用户名、Windows 实例 ID、命令行、环境变量真实值、任意文件内容（除非可选摘录）、HID 报告、键盘输入。脚本里没有任何键盘记录或原始输入捕获代码。
- **已知本机身份：** 当前用户名、用户域、计算机名和主机名会替换为 `[REDACTED_IDENTITY]`。用户目录等替换为 `%LOCALAPPDATA%`、`%APPDATA%`、`%USERPROFILE%`、`%TEMP%` 等占位符；其他 `C:\Users\<用户名>` 路径替换为 `[REDACTED_USER]`。
- **令牌/密钥：** 私钥块、JWT 形式字符串、URL 中的账号密码、`Authorization`/`Cookie` 请求头、Bearer 令牌，以及 JSON、键值、XML、命令行形式的 token/password/secret/api_key/session 等字段会替换为 `[REDACTED_SECRET]` 等标记；长随机字母数字串和原始十六进制字节串也会擦除。
- **序列号与标识符：** serial/serialNumber/sn/PSN/服务标签/IMEI 等字段替换为 `[REDACTED_SERIAL]`；邮箱、Windows SID、MAC、IPv4、自由文本或文件名中的 GUID、较长纯数字等也会隐藏。硬件 ID 中的标准型号信息（VID/PID 与标准 GUID）会保留，`DEV_` 设备地址会打码。
- **可选摘录：** 先对整条匹配的日志行脱敏，再截取电池关键词附近的短窗口，避免片段开头刚好把敏感字段截断而漏脱敏。只有包含电池/充电/电量等关键词的行才会入选，无关日志行不会复制。仅处理厂商普通文本日志，不读取数据库/缓存二进制作为文本，更不会抓取任何 HID 输入流量。

**必须知道的局限：** 自动脱敏是尽力而为的模式匹配，不是安全保证。它可能漏掉自由文本中的人名、自定义配置档名称、没有字段标签的短序列号、特殊编码、专有格式或截图里的信息；也可能过度脱敏而隐藏有用线索。厂商日志的内容可能超出你的预期，默认清单模式风险较低；只有愿意逐条检查时才启用 `--include-log-excerpts`。

**发布前请打开报告逐行检查。** 不确定或不想公开的内容请直接删掉。GitHub Issue 是公开的，可能被索引、镜像或存档。不打算公开的报告请放在仓库之外，不要提交进项目。永远不要附带原始厂商日志、`keys/` 下的任何凭据、访问令牌或未脱敏截图；如果怀疑凭据已经泄露，请立即向签发方吊销或轮换。

### 如何提交

1. 先运行默认的清单模式；确实愿意承担逐行检查的成本时再加 `--include-log-excerpts`。
2. 打开生成的 Markdown，补全顶部的 **Reporter summary**：品牌与准确型号、连接方式（蓝牙 / 2.4 GHz 接收器 / USB 线）、厂商软件里在哪里显示电量百分比或充电状态。
3. 删除任何不想公开的内容。Markdown 是主要材料，JSON 是可选的附加格式。
4. 在 GitHub 选择 **Other-brand battery support report** Issue 模板，粘贴报告内容或把 `.md`/`.txt` 作为附件上传，并补充固件版本（如果厂商软件能看到）和你已经尝试过的办法。
5. 如实说明你能否帮忙测试。未来任何只读适配都需要有硬件的人实际运行和验证，能否在后续测试中继续提供设备会很有帮助。

维护者或社区可能据此寻找厂商已提供的本地日志、有文档的本地 API/SDK 或用户可读文件，评估能否提取电量、充电状态等只读信息。可能的结论包括“本地数据无法实现”“还需要更多线索”或“有一个需要硬件所有者测试的实验性草稿适配器”。**提交报告不等于接受委托，也没有任何支持承诺或时间表。** 绕过安全机制、窃取凭据、记录键盘、抓取原始输入流量、重放专有协议绕过访问控制、再分发厂商二进制或第三方图片都不在范围内。

安全漏洞请按 [`../../.github/SECURITY.md`](../../.github/SECURITY.md) 私下报告；参与贡献前请读 [`../../.github/CONTRIBUTING.md`](../../.github/CONTRIBUTING.md)。脚本本身是原项目代码，适用仓库的 MIT 许可；第三方名称、商标和素材的边界见 [`../../NOTICE.md`](../../NOTICE.md) 与 [`ROADMAP.md`](ROADMAP.md)。
