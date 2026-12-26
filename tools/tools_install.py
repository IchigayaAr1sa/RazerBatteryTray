# -*- coding: utf-8 -*-
"""Build the installer step for tools_release.cmd (Voltpebble).

Why this file exists: cmd.exe batch files that name 安装.cmd directly break
when the console code page is 65001 (the GBK bytes of the name turn into
mojibake and cmd says `'"安装.cmd"' is not recognized`). So the .cmd stays
pure ASCII and delegates to this Python helper, which locates the installer
by content signature (the one that mentions "autostart").
"""
import glob
import os
import subprocess
import sys


def main() -> int:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ver = sys.argv[1] if len(sys.argv) > 1 else ""
    if not ver:
        import re
        m = re.search(r'^APP_VERSION\s*=\s*"([^"]+)"',
                      open(os.path.join(root, "app", "razer_tray.py"), encoding="utf-8").read(), re.M)
        ver = m.group(1) if m else ""
    d = os.path.join(root, "dist", "Voltpebble-%s" % ver)
    cands = glob.glob(os.path.join(d, "*.cmd"))
    inst = [c for c in cands
            if "autostart" in open(c, encoding="utf-8", errors="replace").read()]
    if len(inst) != 1:
        print("[X] installer not found in %s (%d candidates)" % (d, len(inst)))
        return 1
    r = subprocess.run(["cmd", "/c", "call", inst[0]],
                       cwd=d, stdin=subprocess.DEVNULL)
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main())
