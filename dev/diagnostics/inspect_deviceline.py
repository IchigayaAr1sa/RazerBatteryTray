# -*- coding: utf-8 -*-
"""找出含完整设备信息(dpiStages)的日志行，并尝试 json 解析。"""
import json
import os
import re

LOG_DIR = os.path.join(os.environ["LOCALAPPDATA"], "Razer", "RazerAppEngine", "User Data", "Logs")

want = re.compile(r'"dpiStages"')

files = []
for name in os.listdir(LOG_DIR):
    if name.endswith(".log") and ("_mw" in name or "background-manager" in name or "dashboard" in name) and "manifest" not in name:
        files.append((os.stat(os.path.join(LOG_DIR, name)).st_mtime, os.path.join(LOG_DIR, name)))
files.sort(reverse=True)

for _, path in files[:8]:
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        fh.seek(max(0, size - 800 * 1024))
        text = fh.read().decode("utf-8", "replace")
    lines = [l for l in text.splitlines() if want.search(l)]
    if not lines:
        continue
    line = lines[-1]
    print("\n########## %s   matches=%d  line_len=%d" % (os.path.basename(path), len(lines), len(line)))
    print("HEAD: %s" % line[:160])
    print("TAIL: %s" % line[-160:])
    # 尝试找到 JSON 数组/对象
    for pat in (r'\[\{"serialNumber"', r'\{"serialNumber"'):
        i = line.find(pat[1:].replace("\\", ""))
        if i < 0:
            m = re.search(pat, line)
            i = m.start() if m else -1
        if i >= 0:
            depth = 0
            end = None
            for k in range(i, min(len(line), i + 20000)):
                ch = line[k]
                if ch in "[{":
                    depth += 1
                elif ch in "]}":
                    depth -= 1
                    if depth == 0:
                        end = k + 1
                        break
            if end:
                blob = line[i:end]
                try:
                    obj = json.loads(blob)
                    dev = obj[0] if isinstance(obj, list) else obj
                    print("JSON OK, keys=%s" % sorted(dev.keys()))
                    print("  dpiStages = %s" % json.dumps(dev.get("dpiStages"), ensure_ascii=False))
                    print("  powerStatus = %s" % json.dumps(dev.get("powerStatus"), ensure_ascii=False))
                    print("  serial = %s  fw = %s  realProductId = %s" % (
                        dev.get("serialNumber"), (dev.get("firmwareInfo") or {}).get("currentFWVersion"),
                        dev.get("realProductId")))
                    break
                except Exception as exc:
                    print("JSON 解析失败: %r ; blob head=%s" % (exc, blob[:200]))
