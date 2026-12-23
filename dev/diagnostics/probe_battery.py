# -*- coding: utf-8 -*-
"""Probe Razer HID battery protocol (read-only diagnostics)."""
import time
import hid

VID = 0x1532
REPORT_LEN = 90


def build(txn=0x1F, cls=0x07, cmd=0x80, args=(0, 0), size=2):
    buf = bytearray(REPORT_LEN)
    buf[0] = 0x00          # report id
    buf[1] = txn           # transaction id
    buf[2] = 0x00          # remaining packets hi
    buf[3] = 0x00          # remaining packets lo
    buf[4] = 0x00          # protocol type
    buf[5] = size          # data size
    buf[6] = cls           # command class
    buf[7] = cmd           # command id
    for i, a in enumerate(args):
        buf[8 + i] = a
    return bytes(buf)


def hexs(b):
    return " ".join("%02X" % x for x in b[:16])


def try_device(info):
    label = "MI=%s usage_page=0x%04X usage=0x%04X %s" % (
        info.get("interface_number"), info.get("usage_page"), info.get("usage"),
        info.get("product_string"))
    print("\n=== %s\n    path=%s" % (label, info["path"]))
    d = hid.device()
    try:
        d.open_path(info["path"])
    except Exception as e:
        print("    open failed: %r" % (e,))
        return
    try:
        # 0) plain feature read (no request) - shows if feature reports work at all
        try:
            r = d.get_feature_report(0x00, REPORT_LEN)
            print("    [plain get_feature_report] len=%d: %s" % (len(r), hexs(bytes(r))))
        except Exception as e:
            print("    [plain get_feature_report] failed: %r" % (e,))

        # 1) set device mode (driver mode 0x00)
        try:
            d.send_feature_report(build(cls=0x00, cmd=0x04, args=(0x00, 0x00)))
            time.sleep(0.05)
            r = d.get_feature_report(0x00, REPORT_LEN)
            print("    [device_mode] -> %s" % hexs(bytes(r)))
        except Exception as e:
            print("    [device_mode] failed: %r" % (e,))

        for txn in (0x1F, 0x1E, 0xFF):
            for cls, cmd, name in ((0x07, 0x80, "battery_level"), (0x07, 0x84, "charging")):
                req = build(txn=txn, cls=cls, cmd=cmd)
                # A: send_feature_report + get_feature_report
                try:
                    d.send_feature_report(req)
                    time.sleep(0.08)
                    r = d.get_feature_report(0x00, REPORT_LEN)
                    print("    [txn=%02X %s] feat -> %s" % (txn, name, hexs(bytes(r))))
                except Exception as e:
                    print("    [txn=%02X %s] feat failed: %r" % (txn, name, e))
                # B: write + read
                try:
                    d.write(req)
                    r = d.read(REPORT_LEN, 300)
                    if r:
                        print("    [txn=%02X %s] w+r  -> %s" % (txn, name, hexs(bytes(r))))
                    else:
                        print("    [txn=%02X %s] w+r  -> no data" % (txn, name))
                except Exception as e:
                    print("    [txn=%02X %s] w+r failed: %r" % (txn, name, e))
    finally:
        d.close()


def main():
    devs = [i for i in hid.enumerate(VID, 0)]
    print("found %d HID interfaces with VID 0x%04X" % (len(devs), VID))
    for i in devs:
        print("  PID=0x%04X MI=%s usage_page=0x%04X usage=0x%04X %r" % (
            i["product_id"], i.get("interface_number"), i.get("usage_page"),
            i.get("usage"), i.get("product_string")))
    for i in devs:
        try_device(i)


if __name__ == "__main__":
    main()
