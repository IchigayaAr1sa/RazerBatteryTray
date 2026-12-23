# RazerBatteryTray

A native-feeling **Windows battery tray and device panel for Razer wireless mice**, powered by the logs Razer Synapse 4 already writes locally. Lightweight Python core, a WebView2 device panel, signed automatic updates, no telemetry.

![RazerBatteryTray 2.0.0 device panel](<docs/screenshots/面板截图-2.0.0.png>)

> **Unofficial project / 非官方项目.** Not affiliated with, endorsed by or sponsored by Razer Inc. “Razer”, “DeathAdder”, “Synapse” and product imagery belong to their respective owners and are **not** MIT-licensed. See [`NOTICE.md`](NOTICE.md).

## Project status

- **Current stable: 2.0.0** — the WebView2 device panel shipped as the official 2.0 release.
- **Platform:** Windows 11 (primary); Windows 10 is supported in code, with WebView2 Runtime required for the new panel. Without WebView2/pywebview the app falls back to the legacy Tk panel.
- **Data source:** Razer Synapse 4 local logs only. This is a **read-only, Razer-only** project today.
- **Other brands:** not supported yet. The maintainer does not own non-Razer hardware, so no untested brand adapters are shipped. See [`docs/open-source/ROADMAP.md`](docs/open-source/ROADMAP.md) for the long-term, community-driven direction.

### Compatibility today

| Device | Status | Notes |
|---|---|---|
| Razer DeathAdder V4 Pro / 炼狱蝰蛇 V4 专业版 (product 190) | Primary tested device | Battery, estimated runtime, history, usage, DPI stages, firmware and specs verified; the 2.0.0 WebView2 panel was validated on this mouse. |
| Razer Viper V2 Pro / 毒蝰 V2 专业版 (product 165) | Recognized in earlier testing | Historical support for compatible Synapse logs; not the primary 2.0.0 UI validation device. |
| Other Razer models | Best-effort / unknown | May work if Synapse writes similarly structured logs and exposes the same fields; not guaranteed. Please file a device compatibility report. |
| Logitech, SteelSeries, Corsair, Microsoft, Keychron, generic HID, etc. | Not supported | No adapters implemented or verified. Contributions with real hardware are welcome. |

This tool does not bypass device security, talk to HID feature reports for battery data, or change DPI, polling rate, macros or firmware. Synapse remains the source of truth and must be installed and have run at least once.

## Features

- **Tray icon + optional taskbar widget** showing live battery level, with low/critical/full notifications and charging state.
- **Device panel (WebView2):** large battery ring, estimated remaining runtime with the estimation source, product artwork, six device specs, DPI preset strip (display only), smooth battery-history chart with hover values, usage and drain statistics.
- **Battery trend:** 24 hours / 7 days / all history, up to 1,000 locally kept points; adaptive axis, smooth area curve, hover crosshair.
- **Insights:** today / yesterday / 7-day average / previous-week average, daily drain bars, and by-charge-cycle view (drain, duration, bars).
- **Smart charging/discharging estimates** from recent discharge rate blended with learned history; clear labels when data is insufficient or stale.
- **Signed auto-updates:** Ed25519-signed manifest + SHA-256 verification; onedir PyInstaller build with a rollback-capable applier.
- **Legacy fallback UI** (`--panel-tk` or config `web_panel: false`) and non-resizable Tk panel retained for machines without WebView2.
- **Privacy by design:** local processing, no analytics/ads/log upload.

Screens and what changed: [`CHANGELOG.md`](CHANGELOG.md) · user-facing Chinese notes: [`更新日志.txt`](更新日志.txt).

## Installation

### Packaged build (recommended for users)

Official 2.0.0 binaries are published through the project's signed update channel and GitHub Releases once available. Download/extract the release archive, run `安装.cmd` (Installer), or launch `RazerBatteryTray.exe` directly from the extracted folder. Windows 11 includes WebView2 Runtime; if it is missing on Windows 10, install Microsoft Edge WebView2 Runtime or the app will use its legacy Tk panel.

Runtime data lives in `%LOCALAPPDATA%\RazerBatteryTray` (history, usage, config, logs). Updating over an existing install keeps that data.

### From source

Requirements: Windows 10/11 x64, Python 3.13, Razer Synapse 4, internet access only for `pip` and optional product-art/update checks.

```powershell
py -3 -m pip install -r requirements.txt
py -3 app\razer_tray.py --devices   # confirm Synapse logs and devices are discovered
py -3 app\razer_tray.py             # start tray app
```

Use the tray icon's left-click to open the device panel. While developing, `py -3 app\web_panel.py` prints a one-shot state snapshot (without writing mouse settings).

## Build from source

Dependencies are pinned in [`requirements.txt`](requirements.txt). Build the onedir executable, refresh the release folder/zip and verify the packaged exe is fresh:

```powershell
tools\tools_release.cmd              # PyInstaller → build_release → freshness check; no upload
tools\tools_release.cmd install      # additionally install on this machine
```

Outputs stay in `dist/`: `RazerBatteryTray\` (PyInstaller build), `RazerBatteryTray-<ver>\` and `.zip`. Signing/publishing (`tools_publish_update.py`) requires private keys that are intentionally not in this repository; forks must generate their own key pair and change the update URL/public key. See [`docs/open-source/ROADMAP.md`](docs/open-source/ROADMAP.md) and source docstrings.

## Project layout

```text
app/        Python runtime source, assets/, web/ (HTML/CSS/JS panel), PyInstaller spec, installer scripts
tools/      Build, install, manifest signing and release publishing pipeline
dev/        Diagnostics and development utilities (not required at runtime)
docs/       Screenshots, legal/open-source notes, roadmap, historical documents
dist/       Current release artifacts (git-ignored)
keys/       Credentials and signing private key (git-ignored, never shipped)
archive/    Local old-build archive (git-ignored; not part of the public source tree)
```

The user-facing entry points are `app\razer_tray.py`, `app\web_panel.py`, `app\web\index.html`, `app\assets\`. Architectural and Windows-specific notes live in module docstrings and comments.

## Privacy & network

- Battery readings, profiles, usage counters and history come from local Synapse 4 logs and are processed locally in `%LOCALAPPDATA%\RazerBatteryTray`.
- No telemetry, account system, analytics, ads or log upload is included.
- Optional network activity in an official packaged build: (1) fetching a missing device picture from Razer's public product image CDN (cached locally, skipped after recent failures); (2) automatic update checks against the configured signed manifest URL and downloading an update only after a newer signed version exists; (3) opening Razer Synapse when you click the button, which is a system application launch.
- Forks/builds for other audiences should change `update_url` and the embedded update public key. No user mouse settings are ever modified.

## Contributing & security

- Read [`.github/CONTRIBUTING.md`](.github/CONTRIBUTING.md) before a pull request; use the device compatibility issue template if you own hardware from another brand.
- Please report vulnerabilities privately as described in [`.github/SECURITY.md`](.github/SECURITY.md). Never post tokens, OSS credentials, signing keys, serial numbers or unredacted personal logs.
- Community expectations: be constructive, evidence-based and honest about what hardware/firmware you tested.

## License & notices

- Original source code and original documentation: **MIT License**, see [`LICENSE`](LICENSE).
- Non-affiliation, trademarks, third-party product art/screenshots, privacy and warranty disclaimers: [`NOTICE.md`](NOTICE.md).
- Dependency inventory and license identifiers: [`docs/open-source/THIRD_PARTY_NOTICES.md`](docs/open-source/THIRD_PARTY_NOTICES.md).
- Roadmap incl. multi-brand boundary: [`docs/open-source/ROADMAP.md`](docs/open-source/ROADMAP.md).

---

## 中文简介

RazerBatteryTray 是一个独立的 Windows 小工具：把雷蛇无线鼠标的电量常驻显示在托盘/任务栏，并提供一个观感接近原生系统的设备面板（电量圆环、预计可用时间、电量趋势、使用统计、DPI 档位只读展示、固件/报告率/连接方式等规格）。

- **当前正式版本 2.0.0**：设备面板用 WebView2 重做；缺少 WebView2 时自动回退旧 Tk 面板。核心、托盘、通知、自动更新仍是 Python 实现。
- **目前只支持读取 Razer Synapse 4 写在用户本机的日志**，不改任何鼠标设置。主要在雷蛇炼狱蝰蛇 V4 专业版（DeathAdder V4 Pro）上验证；其他雷蛇型号只能说是“可能兼容”；**其他品牌暂不支持**，维护者手上没有对应硬件，不会声称未经验证的兼容性。长期欢迎有硬件的贡献者按路线图参与只读数据适配。
- **隐私**：不包含遥测、统计或日志上传。数据只在本机处理；官方打包版只会在缺产品图时访问雷蛇公开图片服务器，以及向配置的更新清单检查签名版本。
- **许可**：项目原创代码与文档采用 MIT；雷蛇名称、商标、官方产品图片等第三方素材不在 MIT 授权范围内，详见 [`NOTICE.md`](NOTICE.md)。这是非官方项目，与 Razer Inc. 无从属、赞助或背书关系。
- 安装：下载发行包解压后运行 `安装.cmd`；源码运行先 `py -3 -m pip install -r requirements.txt`，再 `py -3 app\razer_tray.py`。构建用 `tools\tools_release.cmd`。
- 贡献与漏洞报告：见 [`.github/CONTRIBUTING.md`](.github/CONTRIBUTING.md)、[`.github/SECURITY.md`](.github/SECURITY.md)；请勿公开令牌、私钥、设备序列号或未脱敏日志。
