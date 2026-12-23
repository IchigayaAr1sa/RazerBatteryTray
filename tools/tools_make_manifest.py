"""生成并签名 manifest.json（发版时用）。

流程：
    py -3 tools/tools_make_manifest.py --zip dist\\RazerBatteryTray-2.0.0.zip ^
        --version 2.0.0 --notes "面板重做、自动更新"

manifest 的 url 字段只写文件名（相对路径），客户端用 urljoin(manifest 的地址, url)
解析。这样 manifest 里不含 bucket 域名，换托管/换目录都不用重新签名。

签名体（canonical）：version/url/sha256/size/notes/published 按 key 排序、
无空格 separators 的 UTF-8 JSON，与 updater.canonical() 完全一致。
"""

import argparse
import base64
import json
import os
import sys
from datetime import datetime

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(TOOLS_DIR)
APP_DIR = os.path.join(BASE_DIR, "app")
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import updater

KEY_FILE = os.path.join(BASE_DIR, "keys", "update_ed25519.key")


def sha256_of(path: str) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_seed(path: str) -> bytes:
    with open(path, "r", encoding="ascii") as fh:
        return bytes.fromhex(fh.read().strip())


def current_version() -> str:
    try:
        import razer_tray
        return str(razer_tray.APP_VERSION)
    except Exception:
        return "0.0.0"


def main() -> int:
    ap = argparse.ArgumentParser(description="生成并签名 manifest.json")
    ap.add_argument("--zip", default=None, help="要发布的 zip（默认 dist\\RazerBatteryTray-<版本>.zip）")
    ap.add_argument("--version", default=None, help="版本号（默认取 razer_tray.APP_VERSION）")
    ap.add_argument("--notes", default="", help="更新说明（单行，展示在通知里）")
    ap.add_argument("--key", default=KEY_FILE, help="Ed25519 私钥文件")
    ap.add_argument("--out", default=os.path.join(BASE_DIR, "dist", "manifest.json"),
                    help="输出路径")
    ap.add_argument("--published", default=None, help="发布日期 YYYY-MM-DD")
    args = ap.parse_args()

    version = args.version or current_version()
    zip_path = args.zip or os.path.join(BASE_DIR, "dist", "RazerBatteryTray-%s.zip" % version)
    if not os.path.exists(zip_path):
        print("找不到安装包: %s" % zip_path)
        return 2
    if not os.path.exists(args.key):
        print("找不到私钥: %s（先跑 dev/tools/tools_update_key.py）" % args.key)
        return 2

    body = {
        "version": version,
        "url": os.path.basename(zip_path),
        "sha256": sha256_of(zip_path),
        "size": os.path.getsize(zip_path),
        "notes": args.notes or "见「更新日志.txt」",
        "published": args.published or datetime.now().strftime("%Y-%m-%d"),
    }
    seed = load_seed(args.key)
    sig = updater.sign(seed, updater.canonical(body))
    manifest = dict(body)
    manifest["sig"] = base64.b64encode(sig).decode("ascii")

    # 写完立刻用公钥验一遍，防止 manifest 与程序里填的公钥不配套
    ok = updater.verify(sig, updater.canonical(manifest), updater.public_key(seed))
    print("签名自检: %s" % ("OK" if ok else "失败"))

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("已写入: %s" % args.out)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    print()
    print("上传这两个文件到 OSS 的同一个目录：")
    print("  %s" % os.path.basename(zip_path))
    print("  manifest.json")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
