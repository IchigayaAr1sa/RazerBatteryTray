# -*- coding: utf-8 -*-
"""打一个"解压即可安装"的发行包。

用法（在仓库根执行）：
    py -3 tools/build_release.py                # 打 dist/Voltpebble-<版本>.zip
    py -3 tools/build_release.py --out D:\\tmp   # 换个输出目录
    py -3 tools/build_release.py --no-zip       # 只准备目录，不压缩

产物：
    dist/Voltpebble-<版本>/          解压出来就能用的目录
    dist/Voltpebble-<版本>.zip       发给别人 / 备份

压缩包里第一层就是 Voltpebble-<版本>/ 文件夹，解压后双击
「安装.cmd」即可（会把程序复制到 %LOCALAPPDATA%\\Voltpebble 并设置开机自启）。
"""
import argparse
import os
import shutil
import sys
import time
import zipfile
from datetime import datetime

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS_DIR)
APP_DIR = os.path.join(ROOT, "app")
sys.path.insert(0, APP_DIR)

import razer_tray as rt          # noqa: E402  (只为了读版本号；运行时源码都在 app/)

# 一起打包的东西（不存在的会自动跳过）
FILES = (
    "razer_tray.py",                 # 托盘主程序
    "taskbar_widget.py",             # 任务栏电量小组件（1.5 起）
    "device_panel.py",               # 设备面板旧 Tk 版（WebView2 不可用时回退）
    "web_panel.py",                  # 设备面板 WebView2 宿主（2.0.0 起）
    "settings_window.py",            # 外观设置窗口（1.7.8 起）
    "icon_styles.py",                # 六种图标样式的画法（1.7.8 起）
    "theme_palette.py",              # 主题强调色 / 偏低与告急状态色板（2.0.2 起）
    "tray_i18n.py",                  # 托盘菜单、通知的中英文词条（2.0.2 起）
    "whats_new.py",                  # 升级后「本次更新」卡片（1.7.9 起）
    "updater.py",                    # 自动更新客户端（验签 + 下载，1.7 起）
    "selfupdate.py",                 # 自替换安装（下载完自动换 exe 并重启，1.7.1 起）
    "report_rate.py",                # 实时上报率测量
    "report_rate_hist.py",           # 上报率分布直方图
    "tools_fetch_product_image.py",  # 抓产品图（面板用）
    "tools_prepare_mouse_image.py",  # 产品图裁剪
    "安装.cmd",
    "卸载.cmd",
    "启动电量托盘.vbs",
    "测量报告率.cmd",
    "调试运行.cmd",
    "README.md",
    "CHANGELOG.md",                  # 更新日志（托盘菜单「查看更新日志」会用）
    "更新日志.txt",                   # 中文简版更新日志（只列改了什么，随包发给用户）
)
ASSETS = ("190.png", "165.png", "razer_deathadder_v4_pro.png",
          "app_icon.ico")        # 程序图标（窗口标题栏用；exe 自己也嵌了这个图标）
# 文本类文件打进包时统一转成 CRLF —— 踩过的坑：.cmd 用裸 LF 时 cmd.exe 的
# 逐行读取会和文件里的 chcp 65001 打架，中文行被当成命令执行（报一堆
# "'的' is not recognized" / "| was unexpected at this time."）。
TEXT_EXT = (".cmd", ".vbs", ".txt", ".md")


def copy_text_crlf(src: str, dst: str) -> None:
    """复制成 CRLF + UTF-8 无 BOM 的文本（非文本文件保持原样）。"""
    if not src.lower().endswith(TEXT_EXT):
        shutil.copy2(src, dst)
        return
    with open(src, "rb") as fh:
        data = fh.read()
    # .txt 保留原来的 BOM：这类文件是给用户双击用记事本看的，没有 BOM 时
    # 老编辑器/别的软件可能把中文显示成乱码（.cmd/.vbs 则必须无 BOM，cmd 会把它当命令）。
    keep_bom = data.startswith(b"\xef\xbb\xbf") and src.lower().endswith(".txt")
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n").replace(b"\n", b"\r\n")
    with open(dst, "wb") as fh:
        if keep_bom:
            fh.write(b"\xef\xbb\xbf")
        fh.write(data)


# PyInstaller 打出来的免 Python 文件夹版（onedir）：dist\Voltpebble\Voltpebble.exe
# 旁边还有 _internal\（Python 运行时与依赖）。安装脚本/自动更新只使用文件夹版。
# ZIP 额外带一份旧名 RazerBatteryTray.exe 的新二进制副本，专供 2.0.5 及以前的自更新器过渡。
EXE = os.path.join(ROOT, "dist", "Voltpebble", "Voltpebble.exe")
# 调试/逆向用的脚本不进发行包，但列出来免得以后忘了它们的存在
DEV_FILES = ("dev/diagnostics/probe_battery.py", "dev/diagnostics/probe_rate.py",
             "dev/diagnostics/probe_rate_raw.py", "dev/diagnostics/hid_caps.py",
             "dev/diagnostics/hid_desc.py", "dev/diagnostics/sniff_input.py",
             "dev/diagnostics/mem_test.py", "dev/diagnostics/inspect_deviceline.py",
             "dev/diagnostics/inspect_powerstatus.py",
             "dev/tools/tools_make_app_icon.py",
             "dev/tools/tools_update_key.py",   # 只在本机生成/查看签名私钥，绝不进包
             "tools/tools_make_manifest.py")     # 只在本机签名 manifest


def build(out_dir: str, make_zip: bool = True) -> str:
    version = rt.APP_VERSION
    folder = "Voltpebble-%s" % version
    staging = os.path.join(out_dir, folder)
    if os.path.exists(staging):
        try:
            shutil.rmtree(staging)
        except OSError as exc:
            # 目录被别的进程占着（例如后台跑的安装脚本把 CWD 放在这儿）：
            # 先试着改名挪走，还是不行就直接往里写（文件会被逐个覆盖）。
            trash = "%s.old-%d" % (staging, int(time.time()))
            try:
                os.rename(staging, trash)
                print("  提示：%s 被占用，已挪到 %s" % (folder, os.path.basename(trash)))
            except OSError:
                print("  提示：%s 被占用（%s），直接覆盖其中的文件" % (folder, exc))
    os.makedirs(staging, exist_ok=True)

    copied = []
    for name in FILES:
        # 运行时源码在 app/，README/CHANGELOG/更新日志在仓库根；发行包里仍平铺到同一层。
        src = os.path.join(APP_DIR, name)
        if not os.path.exists(src):
            src = os.path.join(ROOT, name)
        if os.path.exists(src):
            copy_text_crlf(src, os.path.join(staging, name))
            copied.append(name)
        else:
            print("  [跳过] 缺少 %s" % name)

    asset_dir = os.path.join(staging, "assets")
    os.makedirs(asset_dir, exist_ok=True)
    for name in ASSETS:
        src = os.path.join(APP_DIR, "assets", name)
        if os.path.exists(src):
            shutil.copy2(src, asset_dir)
            copied.append("assets/" + name)

    web_src = os.path.join(APP_DIR, "web")
    if os.path.isdir(web_src):
        shutil.copytree(web_src, os.path.join(staging, "web"), dirs_exist_ok=True)
        copied.append("web/")

    bundled_exe = os.path.exists(EXE)
    if bundled_exe:
        exe_path = EXE
        shutil.copy2(exe_path, os.path.join(staging, "Voltpebble.exe"))
        copied.append("Voltpebble.exe")
        internal_src = os.path.join(os.path.dirname(exe_path), "_internal")
        if os.path.isdir(internal_src):
            shutil.copytree(internal_src, os.path.join(staging, "_internal"),
                            dirs_exist_ok=True)
            copied.append("_internal/")

    readme = os.path.join(staging, "先读我.txt")
    with open(readme, "w", encoding="utf-8", newline="\r\n") as fh:
        fh.write(
            "Voltpebble 电量托盘 %s\n"
            "%s 打包（%s）\n"
            "\n"
            "怎么装\n"
            "------\n"
            "1. 把整个文件夹解压到任意位置（桌面也行）\n"
            "2. 双击「安装.cmd」\n"
            "   * 脚本会把程序复制到 %%LOCALAPPDATA%%\\Voltpebble，设置开机自启并启动\n"
            "%s"
            "3. 任务栏右侧通知区出现一个绿底数字图标（就是电量百分比）\n"
            "\n"
            "怎么更新（已经装过旧版本）\n"
            "--------------------------\n"
            "不用先卸载：解压新包，再双击里面的「安装.cmd」就行。\n"
            "从 RazerBatteryTray 2.0.5 及更早版本升级：脚本会先停掉旧进程，把程序装到\n"
            "%%LOCALAPPDATA%%\\Voltpebble；首次启动会把旧目录里的设置、电量历史、学习数据\n"
            "复制过来（旧目录保留为备份，不移动也不删除），并把开机自启切到 Voltpebble。\n"
            "之后的在线更新会自动完成同样的迁移；旧名 RazerBatteryTray 只作为兼容标识保留。\n"
            "装完确认版本：右键菜单里有一行版本，设备面板页脚显示 Voltpebble x.y。\n"
            "\n"
            "怎么用\n"
            "------\n"
            "* 左键/双击图标   打开设备面板（电量曲线、DPI 档位、报告率、设备信息）\n"
            "* 右键图标         菜单：刷新 / 切换设备 / 低电量提醒 / 游戏时静音 / 开机自启 / 退出\n"
            "* 鼠标移到图标上   提示里显示电量与剩余可用时间\n"
            "* 多只雷蛇鼠标     菜单「设备」里切换，右边那只是当前显示的\n"
            "* 版本与更新日志   右键菜单「查看更新日志」，或直接看 更新日志.txt（中文简版，只列改动）\n"
            "                   详细的版本说明在 CHANGELOG.md\n"
            "\n"
            "依赖\n"
            "----\n"
            "%s"
            "* Razer Synapse 4 需要装好并至少启动过一次 —— 电量是从它写的本地日志里读的\n"
            "\n"
            "卸载\n"
            "----\n"
            "运行「卸载.cmd」，会结束进程、去掉开机自启、清理通知区图标设置，\n"
            "并询问是否删除安装目录（电量历史与配置都在里面）。\n"
            "\n"
            "数据在哪\n"
            "--------\n"
            "%%LOCALAPPDATA%%\\Voltpebble\\\n"
            "  razer_tray_config.json    设置\n"
            "  battery_history_<设备>.json  每只鼠标各一份电量历史\n"
            "  razer_tray.log            运行日志（排错用）\n"
            % (version, datetime.now().strftime("%Y-%m-%d %H:%M"),
               "带免 Python 的 exe" if bundled_exe else "源码版（需要 Python）",
               ("   * 免 Python：直接用文件夹里的 Voltpebble.exe，什么都不用装\n"
                if bundled_exe else
                "   * 需要系统里已经有 Python 3.8+（安装时勾选 Add python.exe to PATH）\n"
                "   * 会自动补装 Pillow（画图标用）\n"),
               ("* 免 Python 模式：不需要 Python / Pillow，运行时都打在 exe 旁边的 _internal 里\n"
                "* 设备面板使用系统的 WebView2 Runtime（Win11 自带；Win10 多数已有，可从微软官网安装）；\n"
                "  缺少时面板会自动回退到旧界面，其余功能不受影响\n"
                "* 安装目录里是 Voltpebble.exe + _internal 文件夹，两个必须放在一起；\n"
                "  只把 exe 拷走会启动失败（缺运行库）\n"
                "* 想用命令行工具（调试运行.cmd / 测量报告率.cmd / --devices / --check）\n"
                "  就在这个解压出来的文件夹里跑，这边有源码\n"
                if bundled_exe else
                "* Python 3.8+（Tkinter 随 Python 一起装）\n"
                "* Pillow（安装脚本会用 pip 自动装）\n")))

    total = sum(os.path.getsize(os.path.join(root, f))
                for root, _dirs, files in os.walk(staging) for f in files)
    print("已准备 %s（%d 个文件，%.1f KB）"
          % (os.path.relpath(staging, ROOT), len(copied) + 1, total / 1024.0))

    if not make_zip:
        return staging

    zip_path = os.path.join(out_dir, folder + ".zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, _dirs, files in os.walk(staging):
            for name in files:
                full = os.path.join(root, name)
                zf.write(full, os.path.join(folder, os.path.relpath(full, staging)))
        if bundled_exe:
            # 2.0.5 及以前的更新器只会在包里找 RazerBatteryTray.exe。ZIP 内保留
            # 同一份新二进制的旧名副本作为过渡桥；发行目录没有这个副本，安装脚本
            # 只装 Voltpebble.exe。新程序首次启动会搬到新目录并退出旧路径。
            zf.write(os.path.join(staging, "Voltpebble.exe"),
                     os.path.join(folder, "RazerBatteryTray.exe"))
    print("已生成 %s（%.1f KB）" % (os.path.relpath(zip_path, ROOT),
                                  os.path.getsize(zip_path) / 1024.0))
    return zip_path


def main() -> int:
    ap = argparse.ArgumentParser(description="打包 Voltpebble 发行包")
    ap.add_argument("--out", default=os.path.join(ROOT, "dist"),
                    help="输出目录（默认 dist）")
    ap.add_argument("--no-zip", action="store_true", help="只准备目录，不压缩")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    print("版本 %s" % rt.APP_VERSION)
    build(args.out, make_zip=not args.no_zip)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
