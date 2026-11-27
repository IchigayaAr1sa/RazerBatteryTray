"""生成（或查看）自动更新用的 Ed25519 密钥对。

私钥：D:\\razerPower\\keys\\update_ed25519.key（32 字节种子的 hex，千万别进包、别上传）
公钥：打印到屏幕上，填进 updater.py 的 UPDATE_PUBKEY_HEX

用法：
    py -3 tools_update_key.py          # 没有就生成，有就只显示公钥
    py -3 tools_update_key.py --force  # 强制重新生成（旧签名会全部失效！）
"""

import os
import sys

import updater

KEY_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "keys")
KEY_FILE = os.path.join(KEY_DIR, "update_ed25519.key")


def load_seed() -> bytes:
    with open(KEY_FILE, "r", encoding="ascii") as fh:
        return bytes.fromhex(fh.read().strip())


def main() -> int:
    force = "--force" in sys.argv[1:]
    if force or not os.path.exists(KEY_FILE):
        os.makedirs(KEY_DIR, exist_ok=True)
        seed = os.urandom(32)
        with open(KEY_FILE, "w", encoding="ascii") as fh:
            fh.write(seed.hex() + "\n")
        try:
            os.chmod(KEY_FILE, 0o600)
        except OSError:
            pass
        print("已生成新私钥: %s" % KEY_FILE)
    else:
        print("沿用已有私钥: %s" % KEY_FILE)
    seed = load_seed()
    pub = updater.public_key(seed)
    print()
    print("公钥（hex，32 字节）:")
    print(pub.hex())
    print()
    print("把它填进 updater.py：")
    print('UPDATE_PUBKEY_HEX = "%s"' % pub.hex())
    print()
    # 自检：签一个再验一个
    msg = b"self-test"
    sig = updater.sign(seed, msg)
    ok = updater.verify(sig, msg, pub)
    print("自检: sign/verify -> %s" % ("OK" if ok else "失败"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
