# -*- coding: utf-8 -*-
"""从 Razer 官方 CDN 抓取任意产品的 dashboard 产品图，生成面板用的透明 PNG。

用法：
    py -3 tools_fetch_product_image.py 165              # 抓产品 165（Razer Viper V2 Pro）
    py -3 tools_fetch_product_image.py 165 190 --force  # 多个产品，覆盖已有文件
    py -3 tools_fetch_product_image.py --list           # 只列出本机日志里出现过的产品

产物：assets/<productId>.png（面板启动时优先使用它；缺失时面板会自己尝试下载）。

URL 规律（从 Synapse 日志里抓到的真实请求）：
    https://apps.razer.com/synapse/products/<pid>/ui/<pid>_<layout>/PluginImages/<pid>_<edition>_0_dashboard3x.avif
"""
import io
import os
import sys
import urllib.error
import urllib.request

from PIL import Image

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ASSET_DIR = os.path.join(SCRIPT_DIR, "assets")
CDN_URL = ("https://apps.razer.com/synapse/products/{pid}/ui/{pid}_{layout}"
           "/PluginImages/{pid}_{edition}_0_dashboard3x.avif")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) RazerBatteryTray/2.0.5-preview")


def fetch(pid: str, layout: int = 0, edition: int = 0, timeout: float = 15.0):
    """下载产品图字节流。"""
    url = CDN_URL.format(pid=pid, layout=layout, edition=edition)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(), url


def prepare(data: bytes, dst: str, pad: int = 4) -> tuple:
    """把 CDN 原始图（AVIF，自带 alpha）裁边后存成 PNG。"""
    im = Image.open(io.BytesIO(data))
    im.load()
    import tools_prepare_mouse_image as prep

    if prep.has_alpha(im):
        im = im.convert("RGBA")
        note = "源图自带 alpha"
    else:
        im = prep.strip_white(im)
        note = "源图无 alpha，按亮度抠白底"
    box = im.split()[-1].getbbox()
    if box:
        box = (max(0, box[0] - pad), max(0, box[1] - pad),
               min(im.width, box[2] + pad), min(im.height, box[3] + pad))
        im = im.crop(box)
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    im.save(dst)
    return im.size, note


def main() -> int:
    args = [a for a in sys.argv[1:]]
    force = "--force" in args
    args = [a for a in args if not a.startswith("--")]

    if "--list" in sys.argv[1:]:
        sys.path.insert(0, SCRIPT_DIR)
        import razer_tray
        for dev in razer_tray.log_devices(force=True):
            have = "有" if os.path.exists(os.path.join(ASSET_DIR, dev["pid"] + ".png")) else "无"
            print("[%s] %-36s 产品图=%s" % (dev["pid"], dev["name"], have))
        return 0

    if not args:
        print(__doc__)
        return 2

    rc = 0
    for pid in args:
        dst = os.path.join(ASSET_DIR, "%s.png" % pid)
        if os.path.exists(dst) and not force:
            print("[%s] 已存在 %s（用 --force 覆盖）" % (pid, dst))
            continue
        try:
            data, url = fetch(pid)
        except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
            print("[%s] 下载失败：%r\n     %s" % (pid, exc, CDN_URL.format(
                pid=pid, layout=0, edition=0)))
            rc = 1
            continue
        size, note = prepare(data, dst)
        print("[%s] 已生成 %s  %dx%d（%s，%d 字节源图）"
              % (pid, os.path.relpath(dst, SCRIPT_DIR), size[0], size[1],
                 note, len(data)))
        print("     来源 %s" % url)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
