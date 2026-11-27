# -*- coding: utf-8 -*-
"""Inspect HID collections for VID 0x1532 using hid.enumerate paths + Windows HID API."""
import ctypes
from ctypes import wintypes
import hid

hid_dll = ctypes.WinDLL("hid")
kernel32 = ctypes.WinDLL("kernel32")
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x01
FILE_SHARE_WRITE = 0x02
OPEN_EXISTING = 3
INVALID = wintypes.HANDLE(-1).value


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Size", ctypes.c_ulong), ("VendorID", ctypes.c_ushort),
                ("ProductID", ctypes.c_ushort), ("VersionNumber", ctypes.c_ushort)]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [("Usage", ctypes.c_ushort), ("UsagePage", ctypes.c_ushort),
                ("InputReportByteLength", ctypes.c_ushort),
                ("OutputReportByteLength", ctypes.c_ushort),
                ("FeatureReportByteLength", ctypes.c_ushort),
                ("Reserved", ctypes.c_ushort * 17),
                ("NumberLinkCollectionNodes", ctypes.c_ushort),
                ("NumberInputButtonCaps", ctypes.c_ushort),
                ("NumberInputValueCaps", ctypes.c_ushort),
                ("NumberInputDataIndices", ctypes.c_ushort),
                ("NumberOutputButtonCaps", ctypes.c_ushort),
                ("NumberOutputValueCaps", ctypes.c_ushort),
                ("NumberOutputDataIndices", ctypes.c_ushort),
                ("NumberFeatureButtonCaps", ctypes.c_ushort),
                ("NumberFeatureValueCaps", ctypes.c_ushort),
                ("NumberFeatureDataIndices", ctypes.c_ushort)]


def main():
    for info in hid.enumerate(0x1532, 0):
        path = info["path"].decode() if isinstance(info["path"], bytes) else info["path"]
        h = kernel32.CreateFileW(path, GENERIC_READ | GENERIC_WRITE,
                                 FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
        label = path.split("#")[1] + ("\\KBD" if path.endswith("KBD") else "")
        if h == INVALID:
            print("OPEN FAIL %s err=%d" % (label, ctypes.get_last_error()))
            continue
        pp = ctypes.c_void_p()
        caps_txt = "no-preparsed"
        if hid_dll.HidD_GetPreparsedData(h, ctypes.byref(pp)):
            caps = HIDP_CAPS()
            st = hid_dll.HidP_GetCaps(pp, ctypes.byref(caps))
            caps_txt = "st=0x%X usage=0x%04X:0x%04X in=%d out=%d feat=%d" % (
                st, caps.UsagePage, caps.Usage, caps.InputReportByteLength,
                caps.OutputReportByteLength, caps.FeatureReportByteLength)
            hid_dll.HidD_FreePreparsedData(pp)
        print("%s\n    %s" % (label, caps_txt))
        for rlen in (8, 64, 90, 91):
            buf = ctypes.create_string_buffer(bytes(rlen))
            buf[0] = b"\x00"
            ctypes.set_last_error(0)
            ok = hid_dll.HidD_GetFeature(h, buf, rlen)
            print("    GetFeature(%d) ok=%s err=%d  %s" % (
                rlen, bool(ok), ctypes.get_last_error(),
                " ".join("%02X" % b for b in buf.raw[:12])))
        kernel32.CloseHandle(h)
        print()


if __name__ == "__main__":
    main()
