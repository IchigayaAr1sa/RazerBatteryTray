# Third-party notices

The original source code of Voltpebble (formerly RazerBatteryTray) is licensed under the MIT License (see [`LICENSE`](../../LICENSE)). The components below are separate works by their respective authors and remain under their own licenses. This file is an inventory, not a replacement for the license texts shipped with each component.

## Runtime dependencies

| Component | Version used for 2.0.0 | License (as reported by the upstream distribution) | Role |
|---|---|---|---|
| [pystray](https://github.com/moses-palmer/pystray) | 0.19.5 | LGPL-3.0 | Tray icon and menu |
| [Pillow](https://python-pillow.org/) | 12.3.0 | MIT-CMU (HPND-style) | Tray icon drawing, product image handling |
| [pywebview](https://pywebview.flowrl.com/) | 6.2.1 | BSD-3-Clause | Native WebView2 host for the device panel |
| [pythonnet](https://pythonnet.github.io/) | 3.2.1 | MIT | CLR bridge used by pywebview on Windows |
| [clr-loader](https://github.com/pythonnet/clr-loader) | 0.3.1 | MIT | .NET runtime loader used by pythonnet |
| [cffi](https://cffi.readthedocs.io/) | 2.1.1 | MIT-0 | Foreign-function interface used by dependencies |
| [pycparser](https://github.com/eliben/pycparser) | 3.12 | BSD-3-Clause | C parser used by cffi |
| [Bottle](https://bottlepy.org/) | 0.13.5 | MIT | Local HTTP server used by pywebview |
| [proxy_tools](https://pypi.org/project/proxy-tools/) | 0.1.0 | MIT | Proxy helper used by pywebview |
| [typing_extensions](https://pypi.org/project/typing-extensions/) | 4.16.0 | PSF-2.0 | Typing compatibility |

`pystray` is dynamically imported as a separate Python package. The MIT-licensed original project code does not include pystray source. Redistributors of bundled binaries must comply with LGPL-3.0 for pystray and retain applicable notices.

## Build tooling

| Component | Version used for 2.0.0 | License | Notes |
|---|---|---|---|
| [PyInstaller](https://pyinstaller.org/) | 6.22.3 | GPL-2.0-or-later with a special exception | The exception permits building and distributing bundled executables, including proprietary ones. PyInstaller is a build tool, not embedded as project source. |
| [pywebview / Microsoft.Web.WebView2 interop DLLs](https://learn.microsoft.com/microsoft-edge/webview2/) | shipped with pywebview 6.2.1 | Microsoft / upstream terms | `Microsoft.Web.WebView2.Core.dll`, WinForms interop and `WebView2Loader.dll` are redistributable components supplied by their publishers, not MIT-licensed project files. |

## Platform components

- **Microsoft Windows / Microsoft Edge WebView2 Runtime**: installed and licensed by Microsoft, not bundled as open-source code by this project. The application requires WebView2 Runtime for the new panel and falls back to the legacy Tk panel when it is unavailable.
- **Python 3.13 runtime**: embedded in packaged builds under the Python Software Foundation License; see the Python distribution for details.
- **Razer Synapse 4**: separate proprietary software by Razer Inc.; not included or redistributed here. Its local logs are the data source.

## Branding and visual assets

Razer product names, logos, official product pictures and related marks belong to Razer Inc. or its affiliates. They are **not** covered by the MIT license. See [`NOTICE.md`](../../NOTICE.md) for the full non-affiliation, trademark and asset statement.

If you redistribute a modified build, keep this file and `NOTICE.md` with it, and review the licenses of any dependencies you add or upgrade.
