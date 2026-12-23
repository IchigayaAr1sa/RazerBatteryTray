# -*- coding: utf-8 -*-
"""Dump HID report descriptors for VID 0x1532 collections and summarise item types."""
import ctypes
from ctypes import wintypes
import hid

kernel32 = ctypes.WinDLL("kernel32")
IOCTL_HID_GET_REPORT_DESCRIPTOR = 0x000B0190
GENERIC_READ = 0x80000000
FILE_SHARE_READ = 0x01
FILE_SHARE_WRITE = 0x02
OPEN_EXISTING = 3
INVALID = wintypes.HANDLE(-1).value


def parse(desc):
    """Return counts of input/output/feature report item types and report ids."""
    counts = {"input": 0, "output": 0, "feature": 0}
    ids = []
    i = 0
    while i < len(desc):
        b = desc[i]
        if b == 0xFE:  # long item
            i += 3 + desc[i + 1]
            continue
        size = b & 0x03
        size = 4 if size == 3 else size
        btag = (b >> 4) & 0x0F
        btype = (b >> 2) & 0x03
        data = desc[i + 1:i + 1 + size]
        if btag == 8 and btype == 1 and len(data) == 1:  # Report ID (global)
            ids.append(data[0])
        if btype == 0:  # main
            if btag == 8:
                counts["input"] += 1
            elif btag == 9:
                counts["output"] += 1
            elif btag == 11:
                counts["feature"] += 1
        i += 1 + size
    return counts, ids


def main():
    for info in hid.enumerate(0x1532, 0):
        path = info["path"].decode() if isinstance(info["path"], bytes) else info["path"]
        label = path.split("#")[1]
        h = kernel32.CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                                 None, OPEN_EXISTING, 0, None)
        if h == INVALID:
            print("OPEN FAIL %s" % label)
            continue
        buf = ctypes.create_string_buffer(4096)
        ret = wintypes.DWORD(0)
        ok = kernel32.DeviceIoControl(h, IOCTL_HID_GET_REPORT_DESCRIPTOR, None, 0,
                                      buf, 4096, ctypes.byref(ret), None)
        if ok:
            desc = buf.raw[:ret.value]
            counts, ids = parse(desc)
            print("%-42s len=%4d input=%d output=%d feature=%d report_ids=%s" % (
                label, len(desc), counts["input"], counts["output"], counts["feature"],
                ["%02X" % x for x in ids]))
            if counts["feature"] or counts["output"]:
                print("    RAW: %s" % desc.hex())
        else:
            print("IOCTL FAIL %s err=%d" % (label, ctypes.get_last_error()))
        kernel32.CloseHandle(h)


if __name__ == "__main__":
    main()
