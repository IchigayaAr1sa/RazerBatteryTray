"""测量鼠标的实时上报率（报告率）：直接数 HID 输入上报的条数。

用法：
    py -3 probe_rate.py [秒数]      默认 6 秒

测量时请持续移动鼠标 —— 2.4G 接收器在鼠标静止时可能不进流（低功耗），
静止时数到的数字会明显偏低。这个脚本只是读输入流，不会影响鼠标正常工作。
"""
import ctypes
import sys
import time
from ctypes import wintypes

import hid


def _cursor_pos():
    pt = wintypes.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return (pt.x, pt.y)


def main():
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 6.0
    targets = []
    for d in hid.enumerate(0x1532, 0x00BF):
        if d.get("usage_page") == 0x0001 and d.get("usage") in (0x02, 0x06):
            targets.append(d)
    if not targets:
        for d in hid.enumerate(0x1532, 0x00BF):
            targets.append(d)

    print("=" * 68)
    print("测量鼠标上报率：%.1f 秒（请在这段时间里持续移动鼠标！）" % seconds)
    print("=" * 68)

    devs = []
    for d in targets:
        tag = "MI_%02d page=0x%04X usage=0x%04X" % (
            d.get("interface_number", -1), d.get("usage_page", 0), d.get("usage", 0))
        try:
            h = hid.device()
            h.open_path(d["path"])
            h.set_nonblocking(1)
            devs.append((tag, h))
            print("  打开 %-34s  OK" % tag)
        except Exception as exc:
            print("  打开 %-34s  失败: %s" % (tag, exc))

    if not devs:
        print("没有可读的接口")
        return 1

    counts = {tag: 0 for tag, _ in devs}
    sizes = {tag: set() for tag, _ in devs}
    moved = 0
    t0 = time.time()
    last = _cursor_pos()
    while time.time() - t0 < seconds:
        pos = _cursor_pos()
        if pos != last:
            moved += 1
            last = pos
        for tag, h in devs:
            try:
                data = h.read(64)
                if data:
                    counts[tag] += 1
                    sizes[tag].add(len(data))
            except Exception:
                pass
        time.sleep(0.0005)
    elapsed = time.time() - t0

    print()
    print("-" * 68)
    print("耗时 %.2f 秒，期间光标位置变化 %d 次" % (elapsed, moved))
    total = 0
    for tag, h in devs:
        n = counts[tag]
        total += n
        sz = sorted(sizes[tag])[:6]
        print("  %-34s %6d 条   约 %8.1f Hz   报文长度 %s"
              % (tag, n, n / elapsed, sz if sz else "—"))
    print("-" * 68)
    print("合计 %d 条 ≈ %.1f Hz" % (total, total / elapsed))
    if moved < 3:
        print("提示：这段时间光标几乎没动 —— 静止时接收器可能不进流，")
        print("      请一边移动鼠标一边重跑，数字才有参考价值。")
    if total == 0:
        print("提示：一条都没读到 —— 这个接口虽然是输入集合，但接收器没往这里发数据。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
