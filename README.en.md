# Voltpebble

**An unofficial battery tray and monitoring tool for Razer wireless mice** (formerly RazerBatteryTray)

[简体中文](README.md) | English

**Voltpebble** (formerly RazerBatteryTray) is a native-feeling **Windows battery tray, monitoring tool and device panel for Razer wireless mice**, powered by the logs Razer Synapse 4 already writes locally. Lightweight Python core, a WebView2 device panel, optional status-bar widget styles, signed automatic updates, and no telemetry.

![Voltpebble 2.1.0 live panel with charging reading and preserved battery history](<docs/screenshots/Voltpebble-2.1.0-主面板.png>)

![Historical 2.0.5 Settings preview: a restrained desktop settings dialog](<docs/screenshots/设置-2.0.5-外观-English.png>)

![Historical 2.0.5 charging preview: readable level, a pending or estimated full-charge time, and its basis](<docs/screenshots/充电状态-2.0.5.png>)

> **About the screenshots:** the first panel is a live screenshot of installed Voltpebble 2.1.0, showing the new brand in the footer and the preserved charging history after migration. The remaining settings/charging previews are from 2.0.5 and still show the former name; they are kept only as historical feature and appearance previews. The current release, 2.1.0, uses Voltpebble throughout the app and documentation.

> **A friendly note.** Voltpebble (formerly RazerBatteryTray) is an amateur, spare-time **hobby project**. There is no company or team behind it, no SLA, no guaranteed support and no promised roadmap dates. It is shared in the hope that it is useful to someone else. Issues and pull requests are welcome, but replies may be slow or may never come; please be patient and kind.
>
> **Unofficial project.** Not affiliated with, endorsed by or sponsored by Razer Inc. “Razer”, “DeathAdder”, “Synapse” and product imagery belong to their respective owners and are **not** MIT-licensed. See [`NOTICE.md`](NOTICE.md).

## Project status

- **Current release: 2.1.0 (Voltpebble rename · settings and history preserved · legacy auto-update bridge).** The project has been renamed from RazerBatteryTray to **Voltpebble**; the new name is used for the app, install directory, executable, release archives and repository. Upgrading preserves existing settings, battery history and learned data: on first launch they are copied to `%LOCALAPPDATA%\Voltpebble`, while the old directory stays in place as a backup, neither moved nor deleted. Clients still installed under the old name (2.0.5 and earlier) can upgrade and migrate automatically through the compatibility bridge when 2.1.0 is offered on the signed update channel, without manually changing configuration. This source version also includes all the 2.0.5 improvements: a compact desktop settings center (left navigation rail, an Appearance page that fits a 1000×912 window without scrolling, clearer bilingual copy), status-aware icon colors (>=50% accent, 20–49% low, <20% critical; ice-blue bolt while charging), and charging display fixes (the bolt no longer obscures the ring reading; “Estimating…” appears while samples are insufficient, followed by an estimated time to full once enough data exists). Earlier, 2.0.4 added an adaptive chart axis, wheel zoom, drag-to-pan and Reset view; 2.0.3 restored per-day `%/h` rates and window dragging; 2.0.2 introduced accent themes, low/critical palettes, Chinese/English switching, and the Obsidian Gauge / Follow Battery Icon / Classic Ring taskbar styles. More previews below.
- **Platform:** Windows 11 (primary); Windows 10 is supported in code, with WebView2 Runtime required for the WebView2 panel. Without WebView2/pywebview the app falls back to the legacy Tk panel.
- **Data source:** local Razer Synapse 4 logs only. This is a **read-only, Razer-only** project today.
- **Other brands:** **not supported yet.** Logitech, SteelSeries, Corsair, Microsoft, Keychron, generic HID and other non-Razer devices have no adapter and are not claimed to work. The maintainer does not own hardware from these brands, so no untested adapters are shipped. See [Other brands and contributor tooling](#other-brands-and-contributor-tooling) and the [roadmap](docs/open-source/ROADMAP.md).

### Compatibility today

| Device | Status | Notes |
|---|---|---|
| Razer DeathAdder V4 Pro / 炼狱蝰蛇 V4 专业版 (product 190) | Primary tested device | Battery, estimated runtime, history, usage, DPI stages, firmware and specs verified; the WebView2 device panel was validated on this mouse in 2.0.0. |
| Razer Viper V2 Pro / 毒蝰 V2 专业版 (product 165) | Recognized in earlier testing | Historical support for compatible Synapse logs; not the primary device for the 2.0 UI validation. |
| Other Razer models | Best-effort / unknown | May work if Synapse writes similarly structured logs and exposes the same fields; not guaranteed. Please file a device compatibility report. |
| Logitech, SteelSeries, Corsair, Microsoft, Keychron, generic HID, etc. | **Not supported** | No adapters implemented or verified. You can help collect redacted evidence for a future read-only adapter; see below. |

In short: **only Razer Synapse 4 local logs are supported right now**. Testing is primarily on the DeathAdder V4 Pro; other Razer models are best-effort. Synapse remains the source of truth and must be installed and have run at least once.

The app does not bypass device security, send HID feature reports or other requests to read battery data, or change DPI, polling rate, macros or firmware. It only reads data that Synapse has already written locally.

2.0.2 taskbar battery widgets and how settings apply (offscreen native-DPI render preview): the Obsidian gauge immediately follows the theme accent. Low/critical states use the new violet/magenta-family palettes and are separately selectable. In “follow battery icon” mode all six icon styles, accents and transparent-background modes are drawn directly on the taskbar. The classic ring keeps its fixed status palette.

![2.0.2 appearance linkage preview: five Obsidian Instrument accents, follow-icon modes and hover cards](docs/screenshots/taskbar-widget-2.0.2-preview.png)

![2.0.2 Settings Center Appearance page in follow-battery-icon mode](<docs/screenshots/外观设置-2.0.2-跟随图标.png>)

## Features

- **Live battery, tray and taskbar widget:** real-time level, low/critical/full notifications and charging state; the hover card and Obsidian gauge follow the selected theme accent and low/critical palettes. State thresholds are numeric and unchanged (>=50% normal, 20–49% low, <20% critical); color is presentation only and is reinforced with distinct badge shapes and text at each boundary.
- **Settings:** click “设置” in the panel or “Open settings…” in the tray to open one desktop settings dialog with **Appearance / General / Language / About**. Appearance shows only controls that apply to the current display location and style, applies changes immediately, and previews normal, low, critical and charging states. General manages startup, updates, notifications, fullscreen quiet mode, the Synapse wake guard and preferred device. Language switches 简体中文 / English immediately. About lists the version, author, MIT license, project link and trademark notice. All settings are keyboard and screen-reader accessible.
- **Device panel (WebView2):** large battery ring, estimated remaining runtime with its estimation source, product artwork, six device specs, DPI preset strip (display only), battery-history chart with hover values, usage and drain statistics.
- **Battery trend:** 24 hours / 7 days / all history, up to 1,000 locally kept points; adaptive axis, smooth area curve and hover crosshair.
- **Insights:** today / yesterday / 7-day average / previous-week average, daily drain bars, and a by-charge-cycle view (drain, duration, bars).
- **Smart charging/discharging estimates** from recent discharge rate blended with learned history; clear labels when data is insufficient or stale.
- **Signed auto-updates and rename migration:** Ed25519-signed manifest + SHA-256 verification; onedir PyInstaller build with a rollback-capable applier. When a client still on the old name (2.0.5 or earlier) upgrades to 2.1.0 through the compatibility bridge, its settings, history and learned data are migrated to `%LOCALAPPDATA%\Voltpebble`, the executable and startup entry switch to Voltpebble, and startup stays disabled if the user had explicitly turned it off.
- **Legacy fallback UI** (`--panel-tk` or config `web_panel: false`) retained for machines without WebView2.
- **Privacy by design:** local processing, no analytics, ads or log upload.
- **Public contributor tooling:** a read-only evidence collector for other brands lives in `tools/`; it is not part of the runtime or the packaged app.

Screens and what changed: [`CHANGELOG.md`](CHANGELOG.md) · user-facing Chinese notes: [`更新日志.txt`](更新日志.txt).

## Installation

### Packaged build (recommended for users)

Official packaged builds are distributed through the project's signed update channel and GitHub Releases when published. Download and extract the release archive (`Voltpebble-<version>.zip`), then run `安装.cmd` (the installer) or launch `Voltpebble.exe` directly from the extracted folder.

**Upgrading from the old name:** RazerBatteryTray 2.0.5 and earlier do not need to be uninstalled first; run `安装.cmd` from the 2.1.0 package to upgrade. In-app auto-updates from the old name can also migrate through the signed compatibility bridge. Existing settings and battery history are copied into `%LOCALAPPDATA%\Voltpebble`, and the old directory is kept as a backup.

Windows 11 includes WebView2 Runtime; if it is missing on Windows 10, install Microsoft Edge WebView2 Runtime or the app will use its legacy Tk panel.

Runtime data lives in `%LOCALAPPDATA%\Voltpebble` (history, usage, config, logs). Updating over an existing install keeps that data; the first upgrade from the old name migrates the data from the legacy directory.

### From source

Requirements: Windows 10/11 x64, Python 3.13, Razer Synapse 4. Internet access is only needed for `pip` installation and the app's optional product-art/update checks.

```powershell
py -3 -m pip install -r requirements.txt
py -3 app\razer_tray.py --devices   # confirm Synapse logs and devices are discovered
py -3 app\razer_tray.py             # start the tray app
```

Use the tray icon's left-click to open the device panel. While developing, `py -3 app\web_panel.py` prints a one-shot state snapshot without writing mouse settings.

## Build from source

Dependencies are pinned in [`requirements.txt`](requirements.txt). Build the onedir executable, refresh the release folder/zip and verify the packaged exe is fresh:

```powershell
tools\tools_release.cmd              # PyInstaller -> build_release -> freshness check; no upload
tools\tools_release.cmd install      # additionally install on this machine
```

Outputs stay in `dist/`: `Voltpebble\` (PyInstaller build), `Voltpebble-<ver>\` and `.zip`. Signing and publishing (`tools_publish_update.py`) requires private keys that are intentionally not in this repository; forks must generate their own key pair and change the update URL and embedded public key. See [`docs/open-source/ROADMAP.md`](docs/open-source/ROADMAP.md) and the source docstrings.

## Project layout

```text
app/        Python runtime source, assets/, web/ (HTML/CSS/JS panel), PyInstaller spec, installer scripts
tools/      Release pipeline (build/install/sign/publish) + public contributor tooling (evidence collector, not packaged)
dev/        Diagnostics and development utilities (not required at runtime, not shipped)
docs/       Screenshots, legal/open-source notes, roadmap, evidence-collection guide, historical documents
dist/       Current release artifacts (git-ignored)
keys/       Credentials and signing private key (git-ignored, never shipped)
archive/    Local old-build archive (git-ignored; not part of the public source tree)
```

The user-facing entry points are `app\razer_tray.py`, `app\web_panel.py`, `app\web\index.html` and `app\assets\`. Architectural and Windows-specific notes live in module docstrings and comments.

More historical 2.0.5 previews: [Appearance · Follow Battery Icon](<docs/screenshots/设置-2.0.5-外观-跟随电量图标.png>) · [Appearance · Tray icon](<docs/screenshots/设置-2.0.5-外观-托盘图标.png>) · [General](<docs/screenshots/设置-2.0.5-通用-English.png>) · [Language](<docs/screenshots/设置-2.0.5-语言-English.png>) · [中文外观](<docs/screenshots/设置-2.0.5-外观.png>). Footers or About details in these 2.0.5 images may still show the former name; see the note above.

## Privacy & network

- Battery readings, profiles, usage counters and history come from local Synapse 4 logs and are processed locally in `%LOCALAPPDATA%\Voltpebble`.
- No telemetry, account system, analytics, ads or log upload is included.
- Optional network activity in an official packaged build: (1) fetching a missing device picture from Razer's public product image CDN (cached locally, skipped after recent failures); (2) automatic update checks against the configured signed manifest URL and downloading an update only after a newer signed version exists; (3) opening Razer Synapse when you click the button, which is a system application launch.
- Forks and builds for other audiences should change `update_url` and the embedded update public key. The app never modifies your mouse settings.
- The contributor evidence collector is separate from the runtime: it makes no network requests and uploads nothing. It writes a local report, and you decide whether to post it. See its [usage guide](docs/open-source/OTHER_BRAND_EVIDENCE.md).

## Other brands and contributor tooling

**Other brands are not supported yet.** There is no Logitech, SteelSeries, Corsair, Microsoft, Keychron or generic-HID adapter, and the maintainer has no such hardware to test. There is also no universal HID battery standard this project can simply switch on.

If you own another brand and want to help, start with the read-only evidence collector in [`tools/collect_battery_report.py`](tools/collect_battery_report.py). It is Python 3 stdlib-only, needs no administrator rights and is not packaged into the app. Default mode collects an inventory only and does **not** read vendor log/config contents.

```powershell
py -3 tools\collect_battery_report.py --help
py -3 tools\collect_battery_report.py --self-test   # offline synthetic checks; no real machine data
py -3 tools\collect_battery_report.py               # review the generated redacted Markdown report
```

- It gathers OS and vendor-software clues: related installed software names/versions, process names, services, input/HID device names and model-level hardware IDs, generic Windows battery-class devices, and vendor data/log folder locations with safe metadata.
- `--include-log-excerpts` is an explicit opt-in to read tails of recent vendor logs and include short, automatically redacted battery-related snippets. `--json PATH` optionally saves the same redacted inventory as JSON.
- It does **not** capture keystrokes or raw input traffic, open HID devices for battery queries, bypass security, install anything, or contact the network. Automatic redaction (serials, usernames, computer names, tokens/secrets and more) is best-effort, so **review the report before posting**.
- Then open an **Other-brand battery support report** issue with the generated report. Maintainers or community contributors can use the evidence to decide whether a read-only adapter or protocol can be added from official local APIs, logs or files that the vendor already writes for the user. This is best-effort, depends on volunteers with the hardware, and comes with **no promise of support and no ETA**. Opening an issue or running the tool does not make a device supported.

Full instructions, privacy notes and limitations: [`docs/open-source/OTHER_BRAND_EVIDENCE.md`](docs/open-source/OTHER_BRAND_EVIDENCE.md).

## Contributing & security

- Read [`.github/CONTRIBUTING.md`](.github/CONTRIBUTING.md) before a pull request. Use the **Device compatibility report** template for Razer models and the **Other-brand battery support report** template for other brands.
- Please report vulnerabilities privately as described in [`.github/SECURITY.md`](.github/SECURITY.md). Never post tokens, OSS credentials, signing keys, serial numbers or unredacted personal logs.
- Community expectations: be constructive, evidence-based and honest about what hardware/firmware you tested. Say what you could not test.
- **Release pace:** this is a spare-time project. Commits may be frequent, but stable releases are batched — ordinary improvements typically wait weeks rather than hours, and prompt hotfixes are reserved for confirmed usability regressions or serious issues. See [release cadence & update costs](docs/open-source/RELEASE_POLICY.md).

## License, forks & notices

- Original source code and original documentation: **MIT License**, see [`LICENSE`](LICENSE). The software is provided “as is”, without warranty of any kind; see the license and [`NOTICE.md`](NOTICE.md).
- **Forks and redistribution are welcome** under the MIT License and with attribution. If you fork or redistribute a modified build, please keep the original copyright and license notice, retain [`NOTICE.md`](NOTICE.md) and the relevant third-party notices, link back to the [original Voltpebble repository](https://github.com/IchigayaAr1sa/Voltpebble), and make clear what you changed. Forks must not imply official endorsement or affiliation with the original project or Razer. Use your **own signing keys and your own update URL/public key**; do not reuse the maintainer's private keys or signed update channel.
- Not covered by the MIT License: Razer names, logos, product renders/photographs and other third-party product art or marks remain with their owners; dependencies remain under their own licenses. See [`NOTICE.md`](NOTICE.md) and [`docs/open-source/THIRD_PARTY_NOTICES.md`](docs/open-source/THIRD_PARTY_NOTICES.md).
- Roadmap, including the multi-brand boundary: [`docs/open-source/ROADMAP.md`](docs/open-source/ROADMAP.md). Why small edits do not become immediate stable releases, and how update traffic is kept modest: [release cadence & update costs](docs/open-source/RELEASE_POLICY.md). These notices are good-faith engineering statements, not legal advice.

---

[简体中文](README.md) · [Back to top](#voltpebble)
