"""「本次更新」弹窗：从 更新日志.txt 里取出当前版本那一段。

日志文件在发布包里跟 exe 放在一起（build_release 会把 更新日志.txt 一起打进去），
所以这里按「exe 所在目录 / 源码目录」去找，找不到就当没有更新说明。
"""
from __future__ import annotations

import io
import os
import re
import sys
from typing import Dict, List, Optional, Tuple

VERSION_RE = re.compile(r"^\s*(\d+\.\d+(?:\.\d+)?(?:fix\d*)?)\s+\d{4}-\d{2}-\d{2}\s*$")
SECTION_NAMES = ("新增", "改进", "修复", "移除")
BULLET_RE = re.compile(r"^\s*[·•]\s*(.*)$")


def base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    here = os.path.dirname(os.path.abspath(__file__))
    # 仓库布局：源码在 app/，面向用户的更新日志在上一级仓库根；发行包里仍在 exe 旁边。
    for candidate in (here, os.path.dirname(here)):
        if os.path.exists(os.path.join(candidate, "更新日志.txt")):
            return candidate
    return here


def notes_path() -> str:
    return os.path.join(base_dir(), "更新日志.txt")


def parse(text: str) -> Dict[str, List[Tuple[str, List[str]]]]:
    """把日志切成 {版本: [(分类, [条])]}，只有最新几个版本会用到。"""
    out: Dict[str, List[Tuple[str, List[str]]]] = {}
    version: Optional[str] = None
    section: Optional[str] = None
    bullet: Optional[str] = None

    def flush_bullet() -> None:
        nonlocal bullet
        if bullet is not None and version is not None and section is not None:
            groups = out.get(version) or []
            if groups and groups[-1][0] == section:
                groups[-1][1].append(bullet.strip())
            else:
                groups.append((section, [bullet.strip()]))
                out[version] = groups
        bullet = None

    def flush_section() -> None:
        nonlocal section
        if section is not None and version is not None:
            out[version].append((section, []))
        section = None

    for raw in text.splitlines():
        line = raw.rstrip()
        m = VERSION_RE.match(line)
        if m:
            flush_bullet()
            flush_section()
            version = m.group(1)
            out.setdefault(version, [])
            continue
        if version is None:
            continue
        stripped = line.strip()
        if stripped in SECTION_NAMES:
            flush_bullet()
            flush_section()
            section = stripped
            continue
        m = BULLET_RE.match(line)
        if m:
            flush_bullet()
            if section is None:
                section = "新增"
                out[version].append((section, []))
            bullet = m.group(1)
            continue
        # 分隔线不是正文：2.0.4 曾因条目前面缺空行，把 ---- 粘在最后一条更新说明末尾。
        if stripped and (set(stripped) == {"-"} or set(stripped) == {"="}) and len(stripped) >= 8:
            flush_bullet()
            continue
        if bullet is not None and stripped:
            # 折行的续行：接着上一条继续拼
            bullet += stripped
            continue
        if not stripped:
            flush_bullet()
    flush_bullet()
    flush_section()
    return {k: [(s, b) for s, b in v if b] for k, v in out.items()}


def for_version(version: str) -> List[Tuple[str, List[str]]]:
    """当前版本的更新条目；读不到返回空列表。"""
    path = notes_path()
    try:
        with io.open(path, encoding="utf-8-sig") as f:
            data = parse(f.read())
    except OSError:
        return []
    return data.get(str(version), [])


def mark_seen(version: str) -> None:
    """记下「这个版本的更新说明已经看过」，下次打开面板不再弹。"""
    try:
        import razer_tray as rt
        cfg = rt.load_config()
        if str(cfg.get("seen_version") or "") == str(version):
            return
        cfg["seen_version"] = str(version)
        rt.save_config(cfg)
    except Exception:
        pass


if __name__ == "__main__":
    ver = sys.argv[1] if len(sys.argv) > 1 else ""
    for name, items in for_version(ver or "1.7.8"):
        print("==", name)
        for it in items:
            print("  -", it)
