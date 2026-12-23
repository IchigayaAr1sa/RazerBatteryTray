# -*- coding: utf-8 -*-
"""临时诊断：直接测"光标位置变化的间隔分布"。

原理：鼠标每发一次报文，光标就按报文里的位移更新一次位置。所以
「光标位置变化次数 / 秒」就是链路真实交付的报文频率 —— 它不会像
WM_INPUT 那样被 Windows 合并掉（合并只会减少消息条数，不会减少
实际发生的位移次数）。

用法：py -3 _cursor_rate.py [秒数]
"""
import ctypes
import ctypes.wintypes
import sys
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.GetCursorPos.restype = ctypes.wintypes.BOOL


def main():
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 5.0
    print("测量 %.0f 秒 —— 请在这段时间里持续快速移动鼠标（绕圈）\n" % seconds)
    pt = POINT()
    last = None
    stamps = []
    moves = 0
    samples = 0
    t_end = time.perf_counter() + seconds
    while True:
        now = time.perf_counter()
        if now >= t_end:
            break
        user32.GetCursorPos(ctypes.byref(pt))
        samples += 1
        cur = (pt.x, pt.y)
        if cur != last:
            stamps.append(now)
            last = cur
            if len(stamps) > 1:
                moves += 1
    elapsed = seconds
    print("采样循环 %d 次（%.0f 次/秒，够分辨 %.0f Hz 以下的报文）"
          % (samples, samples / elapsed, samples / elapsed / 2))
    if len(stamps) < 3:
        print("光标几乎没动 —— 静止时设备不发报文，测不出报告率")
        return 1
    gaps = sorted((b - a) * 1000.0 for a, b in zip(stamps, stamps[1:]))
    n = len(gaps)

    def pct(p):
        return gaps[min(n - 1, int(n * p))]

    print("\n光标位置变化 %d 次 → 平均 %.0f 次/秒" % (n, n / elapsed))
    print("间隔（毫秒）：最小 %.3f  5%% %.3f  中位 %.3f  95%% %.3f  最大 %.3f"
          % (gaps[0], pct(0.05), pct(0.5), pct(0.95), gaps[-1]))
    print("由中位间隔推算：%.0f Hz；由平均值推算：%.0f Hz"
          % (1000.0 / max(0.001, pct(0.5)), n / elapsed))
    bins = (0.4, 0.6, 1.1, 2.1, 4.1, 8.1, 16.1, 33.0)
    label = ["<0.4ms(≈2500Hz+)", "0.4~0.6(≈2000)", "0.6~1.1(≈1000~1600)",
             "1.1~2.1(≈500~900)", "2.1~4.1(≈250~480)", "4.1~8.1(≈125~240)",
             "8.1~16.1(≈62~123)", "16~33(≈30~61)", ">=33ms"]
    counts = [0] * (len(bins) + 1)
    for g in gaps:
        for i, b in enumerate(bins):
            if g < b:
                counts[i] += 1
                break
        else:
            counts[-1] += 1
    print("\n间隔分布：")
    for lb, c in zip(label, counts):
        if c:
            print("  %-20s %5d 次  %5.1f%%  %s" % (lb, c, 100.0 * c / n, "#" * int(60.0 * c / n)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
