# -*- coding: utf-8 -*-
"""看看日志里 powerStatus 出现在哪些行、确切格式是什么。"""
import os
import re

LOG_DIR = os.path.join(os.environ["LOCALAPPDATA"], "Razer", "RazerAppEngine", "User Data", "Logs")

for name in os.listdir(LOG_DIR):
    if not (name.startswith("products_") and "_mw" in name and name.endswith(".log")):
        continue
    path = os.path.join(LOG_DIR, name)
    st = os.stat(path)
    with open(path, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        size = fh.tell()
        fh.seek(max(0, size - 512 * 1024))
        data = fh.read().decode("utf-8", "replace")
    hits = [m.start() for m in re.finditer("powerStatus", data)]
    print("\n=== %s  size=%d  hits_in_tail=%d  tail_from=%d" % (name, size, len(hits), max(0, size - 512 * 1024)))
    for pos in hits[-3:]:
        print("   ...%s..." % data[max(0, pos - 60):pos + 120].replace("\n", "\\n"))
