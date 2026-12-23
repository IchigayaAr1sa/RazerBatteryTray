# -*- coding: utf-8 -*-
"""雷蛇无线外设电量 HID 直读（纯 ctypes，无第三方依赖）。

协议来源：OpenRazer / Razer Synapse 的 USB control transfer，与开源项目
OmniHid (MIT, https://github.com/nikpsov/omni-hid) 一致。

做法：
  1. 用 SetupAPI 枚举 HID 接口，挑出雷蛇（VID 0x1532）且 feature report
     长度 >= 91 字节的「控制接口」；
  2. 通过 HidD_SetFeature 发一帧 91 字节命令（Report ID 0x00 + 90 字节
     Razer 报文），8 ms 后用 HidD_GetFeature 读回结果；
  3. 电量原始值在 args[1]（报文第 10 字节），0..255 映射到 0..100%；
     充电状态用 0x84 命令查询，args[1] = 0x01 表示正在充电。

好处：不依赖 Synapse 写日志的节奏，15 秒（甚至 5 秒）就能拿到最新电量；
Synapse 关掉也能读。缺点：拿不到 DPI/报告率/宏这些配置信息，
那些仍然从 Synapse 日志里读。
"""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

RAZER_VID = 0x1532

RAZER_REPORT_SIZE = 91          # Windows 下：Report ID(1) + 90 字节报文
DELAY_QUERY_MS = 8              # 发命令到读回复之间的等待

CMD_CLASS_POWER = 0x07
CMD_GET_BATTERY_LEVEL = 0x80
CMD_GET_CHARGING_STATUS = 0x84

TX_ID_STANDARD = 0x1F           # 现代鼠标 / 有线
TX_ID_KEYBOARD_WIRELESS = 0x9F  # 无线键盘
TX_ID_ALT = 0x3F
TX_ID_LEGACY = 0xFF

STATUS_BUSY = 0x01
STATUS_SUCCESS = 0x02
STATUS_NEW_COMMAND = 0x00

MIN_FEATURE_LEN = 90            # 控制接口的 feature report 至少要这么长

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
DIGCF_PRESENT = 0x00000002
DIGCF_DEVICEINTERFACE = 0x00000010
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


# ---------------------------------------------------------------------------
# Win32 结构体与函数原型
# ---------------------------------------------------------------------------

class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    def __str__(self) -> str:
        d4 = self.Data4
        return "{%08X-%04X-%04X-%02X%02X-%02X%02X%02X%02X%02X%02X}" % (
            self.Data1, self.Data2, self.Data3,
            d4[0], d4[1], d4[2], d4[3], d4[4], d4[5], d4[6], d4[7],
        )


def _guid(text: str) -> GUID:
    """把 '{4D1E55B2-F16F-11CF-88CB-001111000030}' 解析成 GUID。"""
    body = text.strip().strip("{}")
    parts = body.split("-")
    g = GUID()
    g.Data1 = int(parts[0], 16)
    g.Data2 = int(parts[1], 16)
    g.Data3 = int(parts[2], 16)
    hi, lo = parts[3], parts[4]
    raw = bytes.fromhex(hi + lo)
    for i, b in enumerate(raw):
        g.Data4[i] = b
    return g


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("InterfaceClassGuid", GUID),
        ("Flags", wintypes.DWORD),
        ("Reserved", ctypes.c_void_p),
    ]


class SP_DEVICE_INTERFACE_DETAIL_DATA_W(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("DevicePath", ctypes.c_wchar * 1),
    ]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Size", wintypes.ULONG),
        ("VendorID", wintypes.USHORT),
        ("ProductID", wintypes.USHORT),
        ("VersionNumber", wintypes.USHORT),
    ]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", wintypes.USHORT),
        ("UsagePage", wintypes.USHORT),
        ("InputReportByteLength", wintypes.USHORT),
        ("OutputReportByteLength", wintypes.USHORT),
        ("FeatureReportByteLength", wintypes.USHORT),
        ("Reserved", wintypes.USHORT * 17),
        ("NumberLinkCollectionNodes", wintypes.USHORT),
        ("NumberInputButtonCaps", wintypes.USHORT),
        ("NumberInputValueCaps", wintypes.USHORT),
        ("NumberInputDataIndices", wintypes.USHORT),
        ("NumberOutputButtonCaps", wintypes.USHORT),
        ("NumberOutputValueCaps", wintypes.USHORT),
        ("NumberOutputDataIndices", wintypes.USHORT),
        ("NumberFeatureButtonCaps", wintypes.USHORT),
        ("NumberFeatureValueCaps", wintypes.USHORT),
        ("NumberFeatureDataIndices", wintypes.USHORT),
    ]


_setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
_hid = ctypes.WinDLL("hid", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

_setupapi.SetupDiGetClassDevsW.restype = wintypes.HANDLE
_setupapi.SetupDiGetClassDevsW.argtypes = [
    ctypes.POINTER(GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
_setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL
_setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, ctypes.POINTER(GUID),
    wintypes.DWORD, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
_setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL
_setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
    wintypes.HANDLE, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
    ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p]
_setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL
_setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wintypes.HANDLE]

_kernel32.CreateFileW.restype = wintypes.HANDLE
_kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

_hid.HidD_GetAttributes.restype = wintypes.BOOL
_hid.HidD_GetAttributes.argtypes = [wintypes.HANDLE, ctypes.POINTER(HIDD_ATTRIBUTES)]
_hid.HidD_GetPreparsedData.restype = wintypes.BOOL
_hid.HidD_GetPreparsedData.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
_hid.HidD_FreePreparsedData.restype = wintypes.BOOL
_hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
_hid.HidP_GetCaps.restype = ctypes.c_long
_hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
_hid.HidD_GetProductString.restype = wintypes.BOOL
_hid.HidD_GetProductString.argtypes = [wintypes.HANDLE, ctypes.c_wchar_p, wintypes.ULONG]
_hid.HidD_GetManufacturerString.restype = wintypes.BOOL
_hid.HidD_GetManufacturerString.argtypes = [wintypes.HANDLE, ctypes.c_wchar_p, wintypes.ULONG]
_hid.HidD_GetFeature.restype = wintypes.BOOL
_hid.HidD_GetFeature.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
_hid.HidD_SetFeature.restype = wintypes.BOOL
_hid.HidD_SetFeature.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]


# ---------------------------------------------------------------------------
# 设备枚举
# ---------------------------------------------------------------------------

class HidInterface(object):
    """一个雷蛇 HID 控制接口。"""

    def __init__(self, path, vid, pid, product, feature_len):
        self.path = path
        self.vid = vid
        self.pid = pid
        self.product = product or ""
        self.feature_len = feature_len

    def __repr__(self) -> str:
        return "<%04X:%04X %s len=%d>" % (self.vid, self.pid, self.product, self.feature_len)

    def label(self) -> str:
        name = self.product or "Razer 设备"
        return "%s (%04X:%04X)" % (name, self.vid, self.pid)


def _open(path):
    handle = _kernel32.CreateFileW(
        path,
        GENERIC_READ | GENERIC_WRITE,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        None,
        OPEN_EXISTING,
        0,
        None,
    )
    if handle is None or handle == wintypes.HANDLE(-1).value or handle == INVALID_HANDLE_VALUE:
        return None
    if not isinstance(handle, int):
        handle = ctypes.cast(handle, ctypes.c_void_p).value
    if handle in (None, 0, INVALID_HANDLE_VALUE):
        return None
    return handle


def _close(handle) -> None:
    if handle:
        _kernel32.CloseHandle(handle)


def _product_string(handle) -> str:
    buf = ctypes.create_unicode_buffer(256)
    try:
        if _hid.HidD_GetProductString(handle, buf, ctypes.sizeof(buf)):
            return buf.value.strip()
    except Exception:
        pass
    return ""


def _read_attrs(handle):
    attrs = HIDD_ATTRIBUTES()
    attrs.Size = ctypes.sizeof(HIDD_ATTRIBUTES)
    try:
        if _hid.HidD_GetAttributes(handle, ctypes.byref(attrs)):
            return attrs.VendorID, attrs.ProductID
    except Exception:
        pass
    return 0, 0


def _feature_len(handle) -> int:
    preparsed = ctypes.c_void_p()
    try:
        if not _hid.HidD_GetPreparsedData(handle, ctypes.byref(preparsed)):
            return 0
        caps = HIDP_CAPS()
        try:
            if _hid.HidP_GetCaps(preparsed, ctypes.byref(caps)) != 0:  # HIDP_STATUS_SUCCESS = 0
                return 0
            return int(caps.FeatureReportByteLength)
        finally:
            _hid.HidD_FreePreparsedData(preparsed)
    except Exception:
        return 0


def enumerate_hid(vid=RAZER_VID, min_feature_len=0):
    """枚举 HID 接口。返回 HidInterface 列表（默认只返回雷蛇的）。"""
    guid = _guid("{4D1E55B2-F16F-11CF-88CB-001111000030}")  # GUID_DEVINTERFACE_HID
    info = _setupapi.SetupDiGetClassDevsW(
        ctypes.byref(guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if not info or info == INVALID_HANDLE_VALUE:
        return []
    found = []
    try:
        index = 0
        while True:
            iface = SP_DEVICE_INTERFACE_DATA()
            iface.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
            if not _setupapi.SetupDiEnumDeviceInterfaces(
                    info, None, ctypes.byref(guid), index, ctypes.byref(iface)):
                break
            index += 1

            need = wintypes.DWORD(0)
            _setupapi.SetupDiGetDeviceInterfaceDetailW(
                info, ctypes.byref(iface), None, 0, ctypes.byref(need), None)
            if need.value < 8:
                continue
            buf = ctypes.create_string_buffer(need.value)
            detail = ctypes.cast(buf, ctypes.POINTER(SP_DEVICE_INTERFACE_DETAIL_DATA_W))
            # 64 位下结构体按 8 字节对齐，cbSize 要用 8；32 位是 6
            detail.contents.cbSize = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if not _setupapi.SetupDiGetDeviceInterfaceDetailW(
                    info, ctypes.byref(iface), buf, need, None, None):
                continue
            # 注意：cbSize 要按 8 填（64 位结构体对齐），但 DevicePath 实际从
            # 偏移 4 开始（结构体里 cbSize 之后紧跟宽字符数组，没有填充）。
            path = buf[4:].decode("utf-16-le", "ignore").split("\x00", 1)[0]

            handle = _open(path)
            if not handle:
                continue
            try:
                dev_vid, dev_pid = _read_attrs(handle)
                if vid is not None and dev_vid != vid:
                    continue
                flen = _feature_len(handle)
                if flen < min_feature_len:
                    continue
                found.append(HidInterface(path, dev_vid, dev_pid, _product_string(handle), flen))
            finally:
                _close(handle)
    finally:
        _setupapi.SetupDiDestroyDeviceInfoList(info)
    return found


def find_control_interfaces(vid=RAZER_VID):
    """雷蛇控制接口：feature report 长度 >= 90（91 字节的报文）。"""
    return enumerate_hid(vid=vid, min_feature_len=MIN_FEATURE_LEN)


# ---------------------------------------------------------------------------
# 协议
# ---------------------------------------------------------------------------

def build_report(tx_id, command_class, command_id, data_size=0x02):
    """构造 91 字节的 Windows HID Feature Report（含 XOR 校验）。"""
    report = bytearray(RAZER_REPORT_SIZE)
    report[0] = 0x00              # Report ID
    report[1] = STATUS_NEW_COMMAND
    report[2] = tx_id
    report[3] = 0x00              # 剩余包数 MSB
    report[4] = 0x00              # 剩余包数 LSB
    report[5] = 0x00              # 协议类型
    report[6] = data_size
    report[7] = command_class
    report[8] = command_id
    crc = 0
    for i in range(3, 89):
        crc ^= report[i]
    report[89] = crc
    report[90] = 0x00
    return report


class HidReader(object):
    """对雷蛇无线外设做电量查询。"""

    def __init__(self):
        self.interfaces = []
        self._last_error = ""
        self.refresh()

    def refresh(self):
        try:
            self.interfaces = find_control_interfaces()
            self._last_error = ""
        except Exception as exc:  # pragma: no cover - 防御性
            self.interfaces = []
            self._last_error = "%s: %s" % (type(exc).__name__, exc)
        return self.interfaces

    # -- 底层：发一帧、收一帧 ------------------------------------------------
    def _exchange(self, handle, tx_id, command_class, command_id):
        request = build_report(tx_id, command_class, command_id)
        if not _hid.HidD_SetFeature(handle, bytes(request), RAZER_REPORT_SIZE):
            return None
        time.sleep(DELAY_QUERY_MS / 1000.0)
        response = ctypes.create_string_buffer(RAZER_REPORT_SIZE)
        response[0:1] = b"\x00"
        if not _hid.HidD_GetFeature(handle, response, RAZER_REPORT_SIZE):
            return None
        data = response.raw
        status = data[1]
        if status not in (STATUS_SUCCESS, STATUS_BUSY):
            return None
        if data[7] != command_class or data[8] != command_id:
            return None
        return data

    def _query_battery(self, handle):
        for tx_id in (TX_ID_STANDARD, TX_ID_KEYBOARD_WIRELESS, TX_ID_ALT, TX_ID_LEGACY):
            data = self._exchange(handle, tx_id, CMD_CLASS_POWER, CMD_GET_BATTERY_LEVEL)
            if not data:
                continue
            raw = data[10]
            level = int(round(raw / 255.0 * 100.0))
            level = max(0, min(100, level))
            charging = False
            status = self._exchange(handle, tx_id, CMD_CLASS_POWER, CMD_GET_CHARGING_STATUS)
            if status:
                charging = status[10] == 0x01
            return level, charging, tx_id
        return None

    # -- 对外：读所有雷蛇控制接口 --------------------------------------------
    def read_all(self):
        """返回 [{'product','vid','pid','level','charging','tx'}...]；读不到的跳过。"""
        if not self.interfaces:
            self.refresh()
        results = []
        for iface in list(self.interfaces):
            handle = _open(iface.path)
            if not handle:
                continue
            try:
                got = self._query_battery(handle)
            finally:
                _close(handle)
            if got is None:
                continue
            level, charging, tx_id = got
            results.append({
                "product": iface.product,
                "vid": iface.vid,
                "pid": iface.pid,
                "level": level,
                "charging": charging,
                "tx": tx_id,
                "label": iface.label(),
            })
        return results

    def read_one(self, product_hint=None):
        """读一只设备。product_hint 用于在多设备时挑名字最像的那个。"""
        results = self.read_all()
        if not results:
            return None
        if product_hint:
            want = _norm_name(product_hint)
            best = None
            best_score = 0
            for item in results:
                score = _name_score(want, _norm_name(item["product"]))
                if score > best_score:
                    best, best_score = item, score
            if best is not None and best_score > 0:
                return best
        if len(results) == 1:
            return results[0]
        return results[0]


# ---------------------------------------------------------------------------
# 名字匹配（多设备时挑对应的那一个）
# ---------------------------------------------------------------------------

_SKIP_WORDS = ("razer", "雷蛇", "gaming", "mouse", "鼠标", "wireless", "wireless", "hypespeed", "hyperspeed")


def _norm_name(name):
    text = (name or "").lower()
    for ch in " \t-_·()（）[]【】":
        text = text.replace(ch, "")
    return text


def _name_score(a, b):
    """简单包含度打分：一方完整包含另一方给高分，共享前缀也给分。"""
    if not a or not b:
        return 0
    if a == b:
        return 100
    if a in b or b in a:
        return 80
    common = 0
    for ch1, ch2 in zip(a, b):
        if ch1 != ch2:
            break
        common += 1
    return common


# ---------------------------------------------------------------------------
# 调试入口
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("雷蛇 HID 接口：")
    for it in enumerate_hid(vid=None):
        print("  %-60s feat=%-3d %s" % (it.path[-60:], it.feature_len, it.product))
    print("\n控制接口（feature >= 90）：")
    for it in find_control_interfaces():
        print("  ", it, "path=", it.path)
    reader = HidReader()
    print("\n读数：")
    for item in reader.read_all():
        print("  %-45s %3d%% %s tx=0x%02X" % (
            item["label"], item["level"], "充电中" if item["charging"] else "放电", item["tx"]))
    if not reader.read_all():
        print("  （没读到，用管理员权限或确认鼠标在唤醒状态）")
