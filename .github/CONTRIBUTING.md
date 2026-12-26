# Contributing to Voltpebble

Thanks for helping! Voltpebble (formerly RazerBatteryTray) is currently Windows/Python and Razer-only; multi-brand contributions are welcome, but must be honest about what was tested. See [`docs/open-source/ROADMAP.md`](../docs/open-source/ROADMAP.md).

## Ground rules

- Be respectful and constructive. Assume good faith; discuss ideas with data.
- **Never commit** API keys, OSS credentials, signing private keys, GitHub tokens, unredacted Synapse logs, device serial numbers, real names of other people, or personal PC/user paths. Use `VOLTPEBBLE_DATA=<temp dir>` for test data; the legacy `RAZER_TRAY_DATA` variable is still recognized for compatibility.
- Only submit code/assets you have the right to contribute. Do not paste decompiled or proprietary vendor code, official product renders you do not own, or third-party binaries. Contributions are accepted under the repository's MIT License; third-party marks/assets are excluded as described in [`NOTICE.md`](../NOTICE.md).

## Development setup

```powershell
py -3 -m pip install -r requirements.txt
py -3 app\razer_tray.py --probe
py -3 app\razer_tray.py --once      # needs Razer Synapse 4 logs; add --devices to inspect
```

The app stores runtime data in `%LOCALAPPDATA%\Voltpebble`. Set `VOLTPEBBLE_DATA` to a temporary folder to isolate a test. For UI work, the WebView2 panel is `app\web\`; its host is `app\web_panel.py`; the legacy Tk fallback is `app\device_panel.py`.

Build a release package (without uploading):

```powershell
tools\tools_release.cmd
```

## What to check before opening a PR

- Python syntax/import checks, `py -3 app\razer_tray.py --probe`, and `node --check app\web\app.js` for frontend edits.
- `py -3 app\device_panel.py --check` when touching the legacy Tk panel.
- A synthetic or redacted fixture for parser/estimation changes; state what hardware/firmware you tested and what you could not test.
- Screenshots if visuals changed. Redact serials, real usernames and other personal data from screenshots/logs.
- Update `CHANGELOG.md` and `更新日志.txt` for user-visible changes, and keep version rules documented there.

## Device compatibility contributions

Please open the **Device compatibility report** issue first. Include brand/model/product ID, firmware, Windows version, vendor software version, connection mode, and which fields are readable. Attach only short, redacted excerpts. Because the maintainer has no non-Razer hardware, a vendor adapter without a contributor who can test it is unlikely to be merged as "supported"; draft/experimental status must be labelled clearly.

## Security

Do not open a public issue containing an exploit, live credential or private key. Follow [`SECURITY.md`](SECURITY.md).
