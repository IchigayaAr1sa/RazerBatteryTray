"""一键发布：构建（可选）→ 出包 → 签名 manifest → 上传 OSS → 回读复核。

依赖只用标准库：OSS 的签名（V1）自己算，不需要 ossutil / oss2 / boto3。

准备一次性配置 `D:\\razerPower\\keys\\oss_access.json`（*不要*把这些写进仓库/包里）：

    {
      "endpoint":  "oss-cn-hangzhou.aliyuncs.com",
      "bucket":    "batterytray-update",
      "prefix":    "rel-a1cc97d2af3519b68fb9",
      "access_key_id":     "LTAI...(RAM 子账号)",
      "access_key_secret": "...."
    }

RAM 子账号只给这个 bucket 的 PutObject/GetObject 权限即可（见答复里的策略 JSON）。

用法：
    py -3 tools_publish_update.py --version 1.8 --notes "修了什么"
    py -3 tools_publish_update.py --version 1.8 --build --notes "修了什么"   # 连构建一起
    py -3 tools_publish_update.py --dry-run                                 # 只看要传什么
"""

import argparse
import base64
import hashlib
import hmac
import json
import os
import subprocess
import sys
import time
from email.utils import formatdate
from urllib.parse import quote
from urllib.request import Request, urlopen

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OSS_KEY_FILE = os.path.join(BASE_DIR, "keys", "oss_access.json")
SIGN_KEY_FILE = os.path.join(BASE_DIR, "keys", "update_ed25519.key")


def load_oss_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)
    for key in ("endpoint", "bucket", "prefix", "access_key_id", "access_key_secret"):
        if not str(cfg.get(key) or "").strip():
            raise SystemExit("oss_access.json 缺少字段：%s" % key)
    cfg["prefix"] = str(cfg["prefix"]).strip("/")
    return cfg


def oss_signature(secret: str, method: str, content_md5: str, content_type: str,
                  date: str, resource: str) -> str:
    to_sign = "\n".join([method, content_md5, content_type, date, resource])
    digest = hmac.new(secret.encode(), to_sign.encode(), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def put_object(cfg: dict, name: str, body: bytes, content_type: str) -> str:
    """PUT 到 OSS，返回对象 URL。失败抛 RuntimeError。"""
    endpoint = cfg["endpoint"]
    bucket = cfg["bucket"]
    key = "%s/%s" % (cfg["prefix"], name)
    url = "https://%s.%s/%s" % (bucket, endpoint, quote(key))
    md5 = base64.b64encode(hashlib.md5(body).digest()).decode()
    date = formatdate(usegmt=True)
    resource = "/%s/%s" % (bucket, key)
    sig = oss_signature(cfg["access_key_secret"], "PUT", md5, content_type,
                        date, resource)
    req = Request(url, data=body, method="PUT", headers={
        "Date": date,
        "Content-Type": content_type,
        "Content-MD5": md5,
        "Content-Length": str(len(body)),
        "Authorization": "OSS %s:%s" % (cfg["access_key_id"], sig),
    })
    try:
        with urlopen(req, timeout=120) as resp:
            if resp.status not in (200, 201):
                raise RuntimeError("上传 %s 失败：HTTP %s" % (name, resp.status))
    except Exception as exc:
        raise RuntimeError("上传 %s 失败：%r" % (name, exc)) from None
    return url


def http_get(url: str, timeout: float = 120) -> bytes:
    with urlopen(url, timeout=timeout) as resp:
        return resp.read()


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(cmd: list) -> None:
    print("  $ %s" % " ".join(cmd))
    proc = subprocess.run(cmd, cwd=BASE_DIR)
    if proc.returncode != 0:
        raise SystemExit("命令失败（%d）：%s" % (proc.returncode, " ".join(cmd)))


def build_all() -> None:
    print("[1/4] 构建 exe …")
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--windowed", "--onefile", "--name", "RazerBatteryTray",
         "--icon", os.path.join("assets", "app_icon.ico"),
         "--add-data", "assets;assets", "razer_tray.py"])
    print("[2/4] 打发行包 …")
    run([sys.executable, "build_release.py"])


def main() -> int:
    ap = argparse.ArgumentParser(description="构建 + 签名 + 上传 + 复核")
    ap.add_argument("--version", default=None)
    ap.add_argument("--notes", default="")
    ap.add_argument("--zip", default=None)
    ap.add_argument("--build", action="store_true", help="先跑 PyInstaller 与 build_release.py")
    ap.add_argument("--dry-run", action="store_true", help="只生成 manifest 并打印计划")
    ap.add_argument("--oss", default=OSS_KEY_FILE)
    args = ap.parse_args()

    version = args.version
    if not version:
        sys.path.insert(0, BASE_DIR)
        import razer_tray
        version = razer_tray.APP_VERSION
    zip_path = args.zip or os.path.join(BASE_DIR, "dist", "RazerBatteryTray-%s.zip" % version)

    if args.build:
        build_all()
    if not os.path.exists(zip_path):
        raise SystemExit("找不到安装包：%s（先打包，或加 --build）" % zip_path)

    print("[3/4] 生成并签名 manifest …")
    run([sys.executable, "tools_make_manifest.py", "--version", version,
         "--zip", zip_path, "--notes", args.notes, "--out",
         os.path.join(BASE_DIR, "dist", "manifest.json")])
    manifest_path = os.path.join(BASE_DIR, "dist", "manifest.json")
    with open(manifest_path, "rb") as fh:
        manifest_bytes = fh.read()
    manifest = json.loads(manifest_bytes.decode("utf-8"))

    zip_bytes_size = os.path.getsize(zip_path)
    print("  版本 %s · zip %.1f MB · sha256 %s…" % (
        version, zip_bytes_size / 1048576.0, manifest["sha256"][:16]))

    if args.dry_run:
        print("[dry-run] 不上传。以下两个文件会被传到 %s/%s/" % (
            "（bucket）", "（prefix）"))
        print("  %s" % os.path.basename(zip_path))
        print("  manifest.json")
        return 0

    cfg = load_oss_config(args.oss)
    print("[4/4] 上传到 OSS …")
    with open(zip_path, "rb") as fh:
        zip_bytes = fh.read()
    if sha256_of(zip_bytes) != manifest["sha256"]:
        raise SystemExit("本地 zip 与 manifest 的 sha256 不一致，中止")
    put_object(cfg, os.path.basename(zip_path), zip_bytes, "application/zip")
    print("  已上传 %s（%.1f MB）" % (os.path.basename(zip_path), len(zip_bytes) / 1048576.0))
    time.sleep(0.5)
    put_object(cfg, "manifest.json", manifest_bytes, "application/json")
    print("  已上传 manifest.json")

    base = "https://%s.%s/%s" % (cfg["bucket"], cfg["endpoint"], quote(cfg["prefix"]))
    print("[复核] 回读 OSS …")
    remote_manifest = http_get(base + "/manifest.json")
    if remote_manifest != manifest_bytes:
        raise SystemExit("回读的 manifest 与本地不一致")
    remote_zip = http_get(base + "/" + quote(os.path.basename(zip_path)))
    if sha256_of(remote_zip) != manifest["sha256"]:
        raise SystemExit("回读的 zip sha256 与 manifest 不一致")
    print("  OK：manifest 与 zip 都已就位，sha256 一致")
    print()
    print("对外地址：")
    print("  %s/manifest.json" % base)
    print("  %s/%s" % (base, os.path.basename(zip_path)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
