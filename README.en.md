# RazerBatteryTray

[简体中文](README.md) | English

A native-feeling **Windows battery tray and device panel for Razer wireless mice**, powered by the logs Razer Synapse 4 already writes locally. Lightweight Python core, a WebView2 device panel, optional status-bar widget styles, signed automatic updates, and no telemetry.

![RazerBatteryTray 2.0.0 device panel](<docs/screenshots/面板截图-2.0.0.png>)

![RazerBatteryTray 2.0.2 appearance settings: only controls that affect the currently visible target are shown](<docs/screenshots/外观设置-2.0.2-曜石仪表.png>)

> **A friendly note.** RazerBatteryTray is an amateur, spare-time **hobby project**. There is no company or team behind it, no SLA, no guaranteed support and no promised roadmap dates. It is shared in the hope that it is useful to someone else. Issues and pull requests are welcome, but replies may be slow or may never come; please be patient and kind.
>
> **Unofficial project.** Not affiliated with, endorsed by or sponsored by Razer Inc. “Razer”, “DeathAdder”, “Synapse” and product imagery belong to their respective owners and are **not** MIT-licensed. See [`NOTICE.md`](NOTICE.md).

## Project status

- **Current release: 2.0.2 (appearance-linkage hotfix).** On top of the 2.0 WebView2 panel, the default taskbar widget is the “Obsidian Instrument” (`signature`, accent follows the selected accent color). `auto` means “follow battery icon”: the chosen icon style, accent and transparent-background setting are drawn directly on the taskbar. `ring` keeps the classic thin ring. Appearance settings now live in an in-window WebView2 sheet and are **WYSIWYG**: only options that truly affect the currently visible target are shown. The first screenshot above is the 2.0.0 main panel; the second is the 2.0.2 appearance sheet, with new taskbar previews below.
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

2.0.2 taskbar battery widgets and how settings apply (offscreen native-DPI render preview): the Obsidian Instrument follows mint / blue / purple / orange / pink immediately. In “follow battery icon” mode, all six icon styles, accent colors and background modes are drawn directly on the taskbar. The classic ring keeps its fixed status palette.

![2.0.2 appearance linkage preview: five Obsidian Instrument accents, follow-icon modes and hover cards](docs/screenshots/taskbar-widget-2.0.2-preview.png)

![2.0.2 appearance sheet in follow-battery-icon mode](<docs/screenshots/外观设置-2.0.2-跟随图标.png>)

## Features

- **Tray icon + optional status-bar/taskbar widget** showing live battery level, with low/critical/full notifications and charging state. The taskbar capsule and hover card use a graphite-glass body, a level-tracking battery glyph, crisp large numerals with an accent-colored percent sign, distinct discharging / charging / low / unknown states, and native rendering from 100%–200% DPI. The default `signature` (Obsidian Instrument) follows the selected accent color; `auto` (follow battery icon) draws the chosen icon style, accent and transparent-background setting directly on the taskbar; `ring` keeps the classic thin ring with its fixed status palette.
- **Unified, WYSIWYG appearance settings:** clicking “外观” opens a settings sheet inside the same WebView2 window and labels its target as “taskbar widget” or “tray icon”. With the Obsidian Instrument, only the accent choices that actually tint the capsule are shown. Switch to “follow battery icon” to reveal the six icon styles, accents and transparent-background toggle that are then rendered on the taskbar itself. The classic ring hides controls it does not use. In tray-icon mode the same options directly control the visible tray icon. Every save applies immediately; opening “外观设置” from the tray menu lands on the same interface (legacy Tk settings remain only as a fallback without WebView2).
- **Device panel (WebView2):** large battery ring, estimated remaining runtime with its estimation source, product artwork, six device specs, DPI preset strip (display only), battery-history chart with hover values, usage and drain statistics.
- **Battery trend:** 24 hours / 7 days / all history, up to 1,000 locally kept points; adaptive axis, smooth area curve and hover crosshair.
- **Insights:** today / yesterday / 7-day average / previous-week average, daily drain bars, and a by-charge-cycle view (drain, duration, bars).
- **Smart charging/discharging estimates** from recent discharge rate blended with learned history; clear labels when data is insufficient or stale.
- **Signed auto-updates:** Ed25519-signed manifest + SHA-256 verification; onedir PyInstaller build with a rollback-capable applier.
- **Legacy fallback UI** (`--panel-tk` or config `web_panel: false`) retained for machines without WebView2.
- **Privacy by design:** local processing, no analytics, ads or log upload.
- **Public contributor tooling:** a read-only evidence collector for other brands lives in `tools/`; it is not part of the runtime or the packaged app.

Screens and what changed: [`CHANGELOG.md`](CHANGELOG.md) · user-facing Chinese notes: [`更新日志.txt`](更新日志.txt).

## Installation

### Packaged build (recommended for users)

Official packaged builds are distributed through the project's signed update channel and GitHub Releases when published. Download and extract the release archive, then run `安装.cmd` (the installer) or launch `RazerBatteryTray.exe` directly from the extracted folder. Windows 11 includes WebView2 Runtime; if it is missing on Windows 10, install Microsoft Edge WebView2 Runtime or the app will use its legacy Tk panel.

Runtime data lives in `%LOCALAPPDATA%\RazerBatteryTray` (history, usage, config, logs). Updating over an existing install keeps that data.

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

Outputs stay in `dist/`: `RazerBatteryTray\` (PyInstaller build), `RazerBatteryTray-<ver>\` and `.zip`. Signing and publishing (`tools_publish_update.py`) requires private keys that are intentionally not in this repository; forks must generate their own key pair and change the update URL and embedded public key. See [`docs/open-source/ROADMAP.md`](docs/open-source/ROADMAP.md) and the source docstrings.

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

## Privacy & network

- Battery readings, profiles, usage counters and history come from local Synapse 4 logs and are processed locally in `%LOCALAPPDATA%\RazerBatteryTray`.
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
- **Forks and redistribution are welcome** under the MIT License and with attribution. If you fork or redistribute a modified build, please keep the original copyright and license notice, retain [`NOTICE.md`](NOTICE.md) and the relevant third-party notices, link back to the [original repository](https://github.com/IchigayaAr1sa/RazerBatteryTray), and make clear what you changed. Forks must not imply official endorsement or affiliation with the original project or Razer. Use your **own signing keys and your own update URL/public key**; do not reuse the maintainer's private keys or signed update channel.
- Not covered by the MIT License: Razer names, logos, product renders/photographs and other third-party product art or marks remain with their owners; dependencies remain under their own licenses. See [`NOTICE.md`](NOTICE.md) and [`docs/open-source/THIRD_PARTY_NOTICES.md`](docs/open-source/THIRD_PARTY_NOTICES.md).
- Roadmap, including the multi-brand boundary: [`docs/open-source/ROADMAP.md`](docs/open-source/ROADMAP.md). Why small edits do not become immediate stable releases, and how update traffic is kept modest: [release cadence & update costs](docs/open-source/RELEASE_POLICY.md). These notices are good-faith engineering statements, not legal advice.

---

[简体中文](README.md) · [Back to top](#razerbatterytray)
