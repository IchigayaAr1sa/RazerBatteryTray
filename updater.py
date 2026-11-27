"""自动更新客户端：取 manifest → 验签 → 比版本 → 下载。

只用标准库（urllib / hashlib / json），不打第三方依赖，PyInstaller 打包几乎不增体积。

安全模型：
  * manifest.json 由发布者用 Ed25519 私钥签名，程序里只放公钥；
  * 包本体下载后再校验 SHA256，签名与哈希任一不符都拒收；
  * 传输走 HTTPS（OSS 默认域名支持）。
所以托管方可以随便公开（公共读 + 随机目录名），泄露链接也改不出一个能装的包。

私钥只在开发机上（D:\\razerPower\\keys\\update_ed25519.key），`build_release.py`
只打包 .py/.png 等白名单文件，key 不可能被带进 zip。
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from urllib.parse import urljoin, urlparse

# 签名覆盖的字段（顺序无关，canonical 时会排序）
MANIFEST_FIELDS = ("version", "url", "sha256", "size", "notes", "published")

# Ed25519 公钥（hex，32 字节）。由 tools_update_key.py 生成，把打印出来的值填这里。
UPDATE_PUBKEY_HEX = "e09912f8abc786a57b2412cf451e871c38b8c9f73074580291924a314cc129f8"

USER_AGENT = "RazerBatteryTray-updater/1.7.9"


# --------------------------------------------------------------------------
# Ed25519（RFC 8032 参考实现，纯 Python；只做验签，签名在工具脚本里）
# --------------------------------------------------------------------------
_p = 2 ** 255 - 19
_q = 2 ** 252 + 27742317777372353535851937790883648493


def _sha512(data: bytes) -> bytes:
    return hashlib.sha512(data).digest()


def _inv(x: int) -> int:
    return pow(x, _p - 2, _p)


_d = -121665 * _inv(121666) % _p
_I = pow(2, (_p - 1) // 4, _p)


def _xrecover(y: int) -> int:
    xx = (y * y - 1) * _inv(_d * y * y + 1) % _p
    x = pow(xx, (_p + 3) // 8, _p)
    if (x * x - xx) % _p != 0:
        x = x * _I % _p
    if x % 2 != 0:
        x = _p - x
    return x


_By = 4 * _inv(5) % _p
_Bx = _xrecover(_By)
_B = (_Bx, _By)


def _edwards(P, Q):
    x1, y1 = P
    x2, y2 = Q
    k = _d * x1 * x2 * y1 * y2 % _p
    x3 = (x1 * y2 + x2 * y1) * _inv(1 + k) % _p
    y3 = (y1 * y2 + x1 * x2) * _inv(1 - k) % _p
    return (x3, y3)


def _scalarmult(P, e: int):
    if e == 0:
        return (0, 1)
    Q = _scalarmult(P, e // 2)
    Q = _edwards(Q, Q)
    if e & 1:
        Q = _edwards(Q, P)
    return Q


def _decodepoint(s: bytes):
    y = int.from_bytes(s, "little") & ((1 << 255) - 1)
    if y >= _p:
        raise ValueError("bad point")
    x = _xrecover(y)
    if (x & 1) != (s[31] >> 7):
        x = _p - x
    return (x, y)


def _encodepoint(P) -> bytes:
    x, y = P
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def verify(sig: bytes, msg: bytes, pub: bytes) -> bool:
    """校验 Ed25519 签名。任何异常都当失败处理。"""
    if len(sig) != 64 or len(pub) != 32:
        return False
    try:
        R = _decodepoint(sig[:32])
        A = _decodepoint(pub)
        S = int.from_bytes(sig[32:], "little")
        if S >= _q:
            return False
        h = int.from_bytes(_sha512(sig[:32] + pub + msg), "little") % _q
        return _scalarmult(_B, S) == _edwards(R, _scalarmult(A, h))
    except Exception:
        return False


def sign(seed: bytes, msg: bytes) -> bytes:
    """用 32 字节种子签名（只有 tools_make_manifest.py 用得到）。"""
    if len(seed) != 32:
        raise ValueError("seed 必须是 32 字节")
    h = _sha512(seed)
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    prefix = h[32:]
    r = int.from_bytes(_sha512(prefix + msg), "little") % _q
    R = _scalarmult(_B, r)
    A = _scalarmult(_B, a)
    k = int.from_bytes(_sha512(_encodepoint(R) + _encodepoint(A) + msg), "little") % _q
    S = (r + k * a) % _q
    return _encodepoint(R) + S.to_bytes(32, "little")


def public_key(seed: bytes) -> bytes:
    h = _sha512(seed)
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return _encodepoint(_scalarmult(_B, a))


# --------------------------------------------------------------------------
# manifest / 版本
# --------------------------------------------------------------------------
def canonical(manifest: dict) -> bytes:
    body = {k: manifest.get(k) for k in MANIFEST_FIELDS if k in manifest}
    return json.dumps(body, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def version_tuple(text) -> tuple:
    """把版本号拆成可比较的四段：主版本、次版本、修订号、修复序号。

    修复版带 fix 后缀（``1.7.2fix``），必须排在 ``1.7.2`` 之后、``1.7.3`` 之前，
    所以第四段是"这一版里第几次修复"：没有后缀记 0，``fix`` 记 1，``fix2`` 记 2。
    """
    chunks = (str(text or "").strip().split(".") + ["0", "0", "0"])[:3]
    parts = []
    for index, chunk in enumerate(chunks):
        match = re.match(r"^(\d*)\s*([A-Za-z]*)\s*(\d*)$", chunk.strip())
        digits = int(match.group(1) or 0) if match else 0
        markers = (match.group(2) or "").lower() if match else ""
        tail = int(match.group(3) or 0) if match else 0
        parts.append(digits)
        if index == 2:
            rank = 0
            if markers == "fix":
                rank = tail if tail else 1
            parts.append(rank)
    return tuple(parts[:4])


def is_newer(remote, current) -> bool:
    return version_tuple(remote) > version_tuple(current)


def _fetch(url: str, timeout: float) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def check_for_update(manifest_url: str, current_version: str,
                     timeout: float = 15.0):
    """拉 manifest、验签、比版本。

    返回 None 表示已是最新；否则返回 dict（含 resolved_url，绝对地址）。
    验签失败/字段缺失抛 ValueError。
    """
    pub_hex = (UPDATE_PUBKEY_HEX or "").strip()
    if not pub_hex:
        raise ValueError("程序里还没填更新公钥（UPDATE_PUBKEY_HEX）")
    raw = _fetch(manifest_url, timeout)
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except ValueError as exc:
        raise ValueError("manifest.json 不是合法 JSON：%r" % (exc,)) from None
    if not isinstance(data, dict):
        raise ValueError("manifest.json 结构不对")
    sig_b64 = str(data.get("sig") or "")
    try:
        sig = base64.b64decode(sig_b64, validate=True)
    except Exception:
        raise ValueError("manifest 缺少有效签名") from None
    if not verify(sig, canonical(data), bytes.fromhex(pub_hex)):
        raise ValueError("manifest 签名校验失败（文件被改过，或公钥不匹配）")
    for key in ("version", "url", "sha256", "size"):
        if not data.get(key):
            raise ValueError("manifest 缺少字段：%s" % key)
    if not is_newer(data.get("version"), current_version):
        return None
    resolved = urljoin(manifest_url, str(data.get("url")))
    out = dict(data)
    out["resolved_url"] = resolved
    return out


def download(manifest: dict, dest_dir: str = None, timeout: float = 120.0,
             progress=None) -> str:
    """下载包并校验 SHA256，返回本地路径。失败抛异常。"""
    url = str(manifest.get("resolved_url") or "")
    if not url:
        raise ValueError("manifest 里没有下载地址")
    if dest_dir is None:
        dest_dir = os.path.join(os.path.expanduser("~"), "Downloads")
    os.makedirs(dest_dir, exist_ok=True)
    name = os.path.basename(urlparse(url).path) or "RazerBatteryTray-update.zip"
    dest = os.path.join(dest_dir, name)
    tmp = dest + ".part"
    want_size = int(manifest.get("size") or 0)
    try:
        with urllib.request.urlopen(urllib.request.Request(
                url, headers={"User-Agent": USER_AGENT}), timeout=timeout) as resp, \
                open(tmp, "wb") as fh:
            got = 0
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                fh.write(chunk)
                got += len(chunk)
                if progress is not None:
                    try:
                        progress(got, want_size)
                    except Exception:
                        pass
        sha = hashlib.sha256()
        with open(tmp, "rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                sha.update(chunk)
        actual = sha.hexdigest()
    except urllib.error.HTTPError as exc:
        _cleanup(tmp)
        raise ValueError("下载失败：HTTP %s（%s）" % (exc.code, exc.reason)) from None
    except urllib.error.URLError as exc:
        _cleanup(tmp)
        raise ValueError("下载失败：%s" % (exc.reason,)) from None
    except OSError as exc:
        _cleanup(tmp)
        raise ValueError("下载失败：%r" % (exc,)) from None
    if want_size and got != want_size:
        _cleanup(tmp)
        raise ValueError("下载不完整：%d/%d 字节" % (got, want_size))
    if actual.lower() != str(manifest.get("sha256") or "").lower():
        _cleanup(tmp)
        raise ValueError("SHA256 不匹配，文件可能被替换")
    os.replace(tmp, dest)
    return dest


def _cleanup(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


if __name__ == "__main__":       # 开发自检：python updater.py <manifest-url>
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else ""
    cur = sys.argv[2] if len(sys.argv) > 2 else "0.0.0"
    print("公钥: %s" % (UPDATE_PUBKEY_HEX or "(空)"))
    if not target:
        print("用法: python updater.py <manifest.json 的 URL> [当前版本]")
        raise SystemExit(0)
    info = check_for_update(target, cur)
    print("检查结果: %s" % ("已是最新" if info is None else "发现 %s" % info.get("version")))
    if info:
        print("下载地址: %s" % info["resolved_url"])
        print("大小    : %s 字节" % info.get("size"))
        print("说明    : %s" % info.get("notes"))
