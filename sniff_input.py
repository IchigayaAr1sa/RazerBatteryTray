# -*- coding: utf-8 -*-
"""Sniff HID input reports from the Razer dongle's vendor collections."""
import sys
import time
import threading
import hid

VID = 0x1532
DURATION = 8.0

TARGETS = []


def classify(info):
    return "MI=%s up=0x%04X u=0x%04X" % (info.get("interface_number"),
                                         info.get("usage_page"), info.get("usage"))


def worker(info, stop):
    path = info["path"]
    label = classify(info)
    try:
        d = hid.device()
        d.open_path(path)
    except Exception as e:
        print("[%s] open failed %r" % (label, e), flush=True)
        return
    seen = {}
    try:
        while not stop.is_set():
            try:
                data = d.read(64, 200)
            except Exception as e:
                print("[%s] read error %r" % (label, e), flush=True)
                return
            if data:
                key = bytes(data[:8]).hex()
                if key not in seen:
                    seen[key] = 0
                seen[key] += 1
                if seen[key] <= 3:
                    print("[%s] %s" % (label, " ".join("%02X" % b for b in data)), flush=True)
    finally:
        d.close()
    print("[%s] done, %d distinct prefixes" % (label, len(seen)), flush=True)


def main():
    infos = [i for i in hid.enumerate(VID, 0)]
    stop = threading.Event()
    threads = []
    for i in infos:
        if i.get("usage_page") not in (0x0001, 0xFF00, 0xFF01):
            continue
        if i.get("usage") == 0x0002 and i.get("interface_number") == 0:
            pass
        t = threading.Thread(target=worker, args=(i, stop), daemon=True)
        t.start()
        threads.append(t)
        print("listening on %s path=%s" % (classify(i), i["path"]), flush=True)
    print("--- move the mouse / click now, %.0fs ---" % DURATION, flush=True)
    time.sleep(DURATION)
    stop.set()
    for t in threads:
        t.join(timeout=2)
    print("--- end ---", flush=True)


if __name__ == "__main__":
    main()
