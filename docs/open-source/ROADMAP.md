# Roadmap / 路线图

This roadmap is directional, not a promise of dates. Priorities may change based on contributor hardware and maintainer availability.

## Now — 2.0.x

- Stable Windows tray/taskbar experience with the WebView2 device panel (automatic fallback to Tk when WebView2 is missing).
- **Razer Synapse 4 local-log source only.** Primary validation is on Razer DeathAdder V4 Pro (product 190); older releases also recognized Razer Viper V2 Pro (165). Other models and brands are not claimed as supported.
- Public, sanitized source repository, clear license/trademark boundaries, reproducible build instructions and good-first-issues.

## Next — harden the platform

- Automated tests with synthetic, privacy-safe fixtures for log parsing, battery estimation, charge cycles and release/update signature checks.
- Clearer provider boundary inside `app/razer_tray.py`: separate "where readings come from" from tray, UI, history and update infrastructure. The current code is Razer-specific and not yet a plug-in framework.
- English UI/localization groundwork and accessibility polish (keyboard exploration of charts, reduced transparency, high contrast).
- Smaller binary footprint and a documented matrix of tested Windows versions/DPI scales, including compact layouts for small or high-scaled displays.

## Later — community-driven device breadth

**Other brands are not supported today.** The maintainer only owns Razer hardware, so adapters for Logitech, SteelSeries, Corsair, Microsoft, Keychron, generic HID battery devices, etc. cannot be implemented or verified responsibly without real hardware and contributor-maintained tests. We prefer honest "not yet" over untested claims.

Desired shape of contributions:

1. A small read-only data provider per vendor/family returning a normalized reading (level, charging state, timestamp, device identity) and, where available, optional panels such as DPI stages.
2. Preference for official local APIs, documented SDKs, or files that the vendor's own software writes for the user. No credential theft, security bypass, or redistribution of proprietary binaries.
3. A compatibility report with hardware model, firmware, OS, vendor software version and **redacted** sample data. See the device compatibility issue template.

## Non-goals

- Modifying mouse DPI, polling rate, macros or firmware from this panel; battery display is read-only.
- Circumventing Synapse, licensing or device security.
- Bundling Razer proprietary software or third-party artwork under the MIT license.
- Telemetry or uploading a user's battery logs.
