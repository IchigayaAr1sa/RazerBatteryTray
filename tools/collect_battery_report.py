#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Collect read-only, redacted battery-support clues on Windows.

This is public contributor tooling for RazerBatteryTray, not part of the tray
runtime. It gathers an inventory of vendor software, services, input/HID
devices, battery-class devices and vendor data paths so that maintainers and
contributors can judge whether a brand exposes battery data in a local,
read-only way. Generating a report does not add or promise support.

Privacy and safety properties:
  * standard-library only; no network access, HID handles or input capture;
  * no administrator rights, installs, settings changes or process launches
    other than the built-in Windows PowerShell used for read-only inventory;
  * inventory-only by default: file contents are not read unless the user
    explicitly passes --include-log-excerpts;
  * automatic redaction is best-effort, not a guarantee. Always review the
    generated report before posting it publicly.
"""

from __future__ import annotations

import argparse
import datetime as _datetime
import json
import os
import platform
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

TOOL_NAME = "collect_battery_report.py"
TOOL_VERSION = "1.0.0"
SCHEMA_VERSION = 1
REPO_SLUG = "IchigayaAr1sa/RazerBatteryTray"
REPO_URL = "https://github.com/" + REPO_SLUG
USAGE_DOC = "docs/open-source/OTHER_BRAND_EVIDENCE.md"

# ---------------------------------------------------------------------------
# Vendor hints (heuristic; appearing here does not mean a brand is supported)
# ---------------------------------------------------------------------------

VENDOR_PATTERN = re.compile(
    r"(?i)(?:"
    r"Razer|Logitech|LogiOptions|Logi\b|LGHUB|G[ _-]?HUB|Corsair|iCUE|SteelSeries|"
    r"ROCCAT|Turtle ?Beach|ASUS|Armoury|HyperX|NGENUITY|Keychron|Glorious|Wooting|"
    r"Finalmouse|Pulsar|Lamzu|Zowie|BenQ|Cooler ?Master|Mionix|Xtrfy|Pwnage|"
    r"G-?Wolves|Attack ?Shark|Mad ?Catz|Endgame(?: ?Gear)?|A4-?Tech|Bloody|Dareu|"
    r"Rapoo|Ajazz|Delux|MCHOSE|Scyrox|Incott|Kysona|Waizowl|Zaopin|Ninjutso|"
    r"Darmoshark|Fantech|Redragon|WLmouse|"
    r"Mouse ?and ?Keyboard ?Center|MouseKeyboardCenter|IntelliPoint|IntelliType"
    r")"
)

# Top-level folder names are matched more narrowly than free-text software names.
VENDOR_DIR_PATTERN = re.compile(
    r"(?i)^(?:"
    r"Razer|Logitech.*|Logi.*|LGHUB.*|G[ _-]?HUB.*|Corsair.*|iCUE.*|SteelSeries.*|"
    r"ROCCAT.*|Turtle ?Beach.*|ASUS.*|Armoury.*|HyperX.*|NGENUITY.*|Keychron.*|"
    r"Glorious.*|Wooting.*|Finalmouse.*|Pulsar.*|Lamzu.*|Zowie.*|BenQ.*|"
    r"Cooler ?Master.*|Mionix.*|Xtrfy.*|Pwnage.*|G-?Wolves.*|Attack ?Shark.*|"
    r"Mad ?Catz.*|Endgame.*|A4-?Tech.*|Bloody.*|Dareu.*|Rapoo.*|Ajazz.*|Delux.*|"
    r"MCHOSE.*|Scyrox.*|Incott.*|Kysona.*|Waizowl.*|Zaopin.*|Ninjutso.*|"
    r"Darmoshark.*|Fantech.*|Redragon.*|WLmouse.*"
    r")$"
)

# (brand label, environment-variable name, path components below it)
KNOWN_VENDOR_DIRS: Tuple[Tuple[str, str, Tuple[str, ...]], ...] = (
    ("Razer", "LOCALAPPDATA", ("Razer",)),
    ("Razer", "APPDATA", ("Razer",)),
    ("Razer", "ProgramData", ("Razer",)),
    ("Logitech", "LOCALAPPDATA", ("LGHUB",)),
    ("Logitech", "ProgramData", ("LGHUB",)),
    ("Logitech", "LOCALAPPDATA", ("LogiOptionsPlus",)),
    ("Logitech", "LOCALAPPDATA", ("Logitech",)),
    ("Logitech", "APPDATA", ("Logitech",)),
    ("Logitech", "APPDATA", ("Logi",)),
    ("Logitech", "LOCALAPPDATA", ("Logi",)),
    ("Logitech", "ProgramData", ("Logitech",)),
    ("Corsair", "LOCALAPPDATA", ("Corsair",)),
    ("Corsair", "APPDATA", ("Corsair",)),
    ("Corsair", "ProgramData", ("Corsair",)),
    ("SteelSeries", "ProgramData", ("SteelSeries",)),
    ("SteelSeries", "LOCALAPPDATA", ("SteelSeries",)),
    ("SteelSeries", "APPDATA", ("SteelSeries",)),
    ("ROCCAT / Turtle Beach", "LOCALAPPDATA", ("ROCCAT",)),
    ("ROCCAT / Turtle Beach", "APPDATA", ("ROCCAT",)),
    ("ROCCAT / Turtle Beach", "ProgramData", ("ROCCAT",)),
    ("ROCCAT / Turtle Beach", "LOCALAPPDATA", ("Turtle Beach",)),
    ("ROCCAT / Turtle Beach", "APPDATA", ("Turtle Beach",)),
    ("ASUS", "LOCALAPPDATA", ("ASUS",)),
    ("ASUS", "APPDATA", ("ASUS",)),
    ("ASUS", "ProgramData", ("ASUS",)),
    ("HyperX", "LOCALAPPDATA", ("HyperX",)),
    ("HyperX", "APPDATA", ("HyperX",)),
    ("HyperX", "ProgramData", ("HyperX",)),
    ("Keychron", "LOCALAPPDATA", ("Keychron",)),
    ("Keychron", "APPDATA", ("Keychron",)),
    ("Microsoft", "LOCALAPPDATA", ("Microsoft", "Mouse and Keyboard Center")),
    ("Microsoft", "ProgramData", ("Microsoft", "Mouse and Keyboard Center")),
    ("Microsoft", "LOCALAPPDATA", ("Microsoft", "MouseKeyboardCenter")),
    ("Microsoft", "ProgramData", ("Microsoft", "MouseKeyboardCenter")),
    ("Glorious", "LOCALAPPDATA", ("Glorious",)),
    ("Glorious", "APPDATA", ("Glorious",)),
    ("Glorious", "ProgramData", ("Glorious",)),
    ("Wooting", "LOCALAPPDATA", ("Wooting",)),
    ("Wooting", "APPDATA", ("Wooting",)),
    ("Wooting", "ProgramData", ("Wooting",)),
)

# Top-level folder scan for vendor-looking app-data directories outside the list.
SCAN_BASES: Tuple[str, ...] = ("LOCALAPPDATA", "APPDATA", "ProgramData")

# Only names and safe metadata are recorded for these extensions; never contents.
RELEVANT_METADATA_EXTS = frozenset(
    {
        ".log", ".txt", ".json", ".jsonl", ".ndjson", ".xml", ".ini", ".cfg",
        ".conf", ".yaml", ".yml", ".toml", ".csv", ".db", ".sqlite", ".sqlite3",
        ".ldb", ".sst", ".dat",
    }
)
TEXT_LOG_EXTS = frozenset({".log", ".txt", ".jsonl", ".ndjson"})

MAX_SCAN_DEPTH = 5
MAX_SCAN_ENTRIES_PER_ROOT = 5000
MAX_TOP_LEVEL_ENTRIES = 20
MAX_RELEVANT_FILES_PER_ROOT = 20
MAX_HARDWARE_IDS_PER_DEVICE = 8
MAX_SOFTWARE_ENTRIES = 40

MAX_EXCERPT_FILES = 5
MAX_EXCERPT_CANDIDATES_EXAMINED = 20
MAX_SNIPPETS_PER_FILE = 6
MAX_EXCERPT_TAIL_BYTES = 256 * 1024
MAX_SNIPPET_CHARS = 320
POWERSHELL_TIMEOUT_SECONDS = 60

# ---------------------------------------------------------------------------
# Redaction
# ---------------------------------------------------------------------------

PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|$)"
)
JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\b")
URL_CREDENTIALS_RE = re.compile(r"(?i)\b([a-z][a-z0-9+.-]{1,15}://)([^/\s:@]+):([^/\s@]+)@")
HTTP_HEADER_RE = re.compile(
    r"(?im)\b((?:Proxy-)?Authorization|Cookie|Set-Cookie|X-Api-Key|X-Auth-Token|X-Access-Token)\s*:\s*(?!\s*\[REDACTED_)[^\r\n]+"
)
BEARER_RE = re.compile(r"(?i)\b(Bearer)\s+[A-Za-z0-9._~+/=-]{8,}")
EMAIL_RE = re.compile(r"(?i)\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
SID_RE = re.compile(r"\bS-1-5-\d+(?:-\d+){2,}\b")
DEVICE_ADDRESS_RE = re.compile(r"(?i)\b(DEV_)([0-9A-F]{12})\b")
MAC_RE = re.compile(r"(?i)(?<![0-9A-F])(?:[0-9A-F]{2}[:-]){5}[0-9A-F]{2}(?![0-9A-F])")
IPV4_RE = re.compile(
    r"\b(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\b"
)
GUID_RE = re.compile(
    r"(?i)(?<![0-9a-f-])\{?[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\}?(?![0-9a-f-])"
)
HEX_DUMP_RE = re.compile(r"(?i)(?<![0-9a-f])(?:[0-9a-f]{2}[\s,:-]+){7,}[0-9a-f]{2}(?![0-9a-f])")
OPAQUE_B64_RE = re.compile(r"(?<![A-Za-z0-9+/=_-])([A-Za-z0-9+/]{24,}={0,2})(?![A-Za-z0-9+/=_-])")
OPAQUE_MIXED_RE = re.compile(r"(?<![A-Za-z0-9_+=-])([A-Za-z0-9_+=-]{16,})(?![A-Za-z0-9_+=-])")
LONG_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9])[0-9]{10,}(?![A-Za-z0-9])")

USER_PATH_RE = re.compile(
    r"(?i)\b([A-Za-z]:(?:\\{1,2}|/)(?:Users|Documents and Settings)(?:\\{1,2}|/))([^\\/\r\n\"'<>|,;]+)"
)
PROTECTED_SPLIT_RE = re.compile(r"(\[REDACTED_[A-Z_]+\]|%[A-Za-z][A-Za-z0-9_()]*%)")

SECRET_KEY = (
    r"(?:access[_-]?token|refresh[_-]?token|id[_-]?token|auth[_-]?token|session[_-]?token|"
    r"csrf[_-]?token|xsrf[_-]?token|api[_-]?key|client[_-]?secret|secret[_-]?key|"
    r"private[_-]?key|encryption[_-]?key|master[_-]?key|password|passwd|passphr(?:ase|ase)|pwd|"
    r"secret|token|authorization|proxy[_-]?authorization|cookie|set[_-]?cookie|"
    r"session[_-]?id|session[_-]?key|credentials?|signature|auth)"
)
SERIAL_KEY = (
    r"(?:serial(?:[_-]?(?:number|no|num|id))?|deviceserial|unit[_-]?serial|hardware[_-]?serial|"
    r"battery[_-]?serial|psn|service[_-]?tag|s/n|sn|imei|meid|iccid|imsi)"
)
IDENTITY_KEY = (
    r"(?:user[_-]?name|user[_-]?id|user[_-]?email|login(?:[_-]?(?:name|id))?|"
    r"account(?:[_-]?(?:name|id|email))?|owner(?:[_-]?name)?|email(?:[_-]?address)?|"
    r"computer[_-]?name|machine[_-]?name|host[_-]?name|full[_-]?name|user|email)"
)


def _compile_field_patterns(key: str, token: str) -> List[Tuple[re.Pattern[str], Any]]:
    double = re.compile(
        r'(?i)(["\']?)(' + key + r')\1(\s*[:=]\s*)"(?!\[REDACTED_)((?:[^"\\\r\n]|\\.)*)"'
    )
    single = re.compile(
        r"(?i)([\"']?)(" + key + r")\1(\s*[:=]\s*)'(?!\[REDACTED_)((?:[^'\\\r\n]|\\.)*)'"
    )
    bare = re.compile(
        r'(?i)(?<![A-Za-z0-9_])(["\']?)(' + key + r')\1(\s*[:=]\s*)(?!\[REDACTED_)([^\s,;&{}\[\]"\'<>]+)'
    )
    return [
        (double, r'\1\2\1\3"' + token + '"'),
        (single, r"\1\2\1\3'" + token + "'"),
        (bare, r"\1\2\1\3" + token),
    ]


SECRET_PATTERNS = _compile_field_patterns(SECRET_KEY, "[REDACTED_SECRET]")
SERIAL_PATTERNS = _compile_field_patterns(SERIAL_KEY, "[REDACTED_SERIAL]")
IDENTITY_PATTERNS = _compile_field_patterns(IDENTITY_KEY, "[REDACTED_IDENTITY]")
SECRET_XML_RE = re.compile(r"(?i)<(" + SECRET_KEY + r")>(?!\[REDACTED_)([^<\r\n]*)</\1>")
SERIAL_XML_RE = re.compile(r"(?i)<(" + SERIAL_KEY + r")>(?!\[REDACTED_)([^<\r\n]*)</\1>")
SECRET_CLI_RE = re.compile(
    r"(?i)(--?(?:token|password|passwd|secret|api[_-]?key|auth[_-]?token)\b\s*(?:=|\s)\s*)(?!\[REDACTED_)([^\s,;&\"']+)"
)
CN_SERIAL_RE = re.compile(r"(序列号|设备序列号)(\s*[:：]\s*)(?!\[REDACTED_)([^\s,;，；]+)")

CATEGORY_LABELS: Dict[str, str] = {
    "env_path": "user/profile paths replaced by environment placeholders",
    "user_path": "other Windows user-profile path names",
    "private_key": "private key blocks",
    "jwt": "JWT-looking tokens",
    "url_credentials": "credentials embedded in URLs",
    "http_header": "Authorization / Cookie headers",
    "bearer": "Bearer tokens",
    "secret_field": "token / password / secret fields",
    "serial_field": "serial-number fields",
    "identity_field": "username / account / computer-name fields",
    "email": "email addresses",
    "sid": "Windows account SIDs",
    "device_address": "compact DEV_ device addresses",
    "mac": "MAC addresses",
    "ipv4": "IPv4 addresses",
    "guid": "GUIDs in free text or names",
    "hex_dump": "raw hex byte dumps",
    "opaque_token": "opaque long alphanumeric tokens",
    "long_number": "long standalone numbers",
    "known_identity": "known local usernames / computer names",
}


class Redactor:
    """Best-effort text scrubber with per-category replacement counters."""

    def __init__(
        self,
        known_names: Iterable[str] = (),
        env_roots: Optional[Mapping[str, str]] = None,
    ) -> None:
        self.counts: Dict[str, int] = defaultdict(int)
        names: List[str] = []
        for name in sorted({str(n).strip() for n in known_names if str(n).strip()}, key=len, reverse=True):
            if len(name) >= 3 and name not in names:
                names.append(name)
        self._known_names = names
        self._env_patterns: List[Tuple[re.Pattern[str], str]] = []
        variants: Dict[str, str] = {}
        for token, root in (env_roots or {}).items():
            root = str(root).strip()
            if len(root) <= 3:
                continue
            for variant in (root, root.replace("\\", "\\\\"), root.replace("\\", "/")):
                if len(variant) > 3 and variant not in variants:
                    variants[variant] = token
        for variant in sorted(variants, key=len, reverse=True):
            token = variants[variant]
            self._env_patterns.append(
                (re.compile(re.escape(variant) + r"(?=$|[\\/\"'\s,;])", re.IGNORECASE), token)
            )

    def _sub(self, category: str, regex: Any, repl: Any, text: str) -> str:
        new_text, count = regex.subn(repl, text)
        if count:
            self.counts[category] += count
        return new_text

    @staticmethod
    def _looks_opaque(token: str) -> bool:
        digits = sum(ch.isdigit() for ch in token)
        alpha = sum(ch.isalpha() for ch in token)
        if len(token) >= 24 and digits >= 2 and alpha >= 2:
            return True
        if len(token) >= 16 and digits >= 3 and alpha >= 3:
            return True
        return False

    def redact(self, text: Any, *, generic: bool = True) -> str:
        """Return a redacted copy. generic=False keeps model IDs and versions readable."""
        if text is None:
            return ""
        s = str(text)

        for pattern, token in self._env_patterns:
            def _env_repl(match: re.Match[str], _token: str = token) -> str:
                self.counts["env_path"] += 1
                return _token

            s = pattern.sub(_env_repl, s)

        s = self._sub("user_path", USER_PATH_RE, r"\1[REDACTED_USER]", s)
        s = self._sub("private_key", PRIVATE_KEY_RE, "[REDACTED_PRIVATE_KEY]", s)
        s = self._sub("jwt", JWT_RE, "[REDACTED_JWT]", s)
        s = self._sub("url_credentials", URL_CREDENTIALS_RE, r"\1[REDACTED_CREDENTIALS]@", s)
        s = self._sub("http_header", HTTP_HEADER_RE, r"\1: [REDACTED_HTTP_HEADER]", s)
        s = self._sub("bearer", BEARER_RE, r"\1 [REDACTED_TOKEN]", s)

        for regex, repl in SECRET_PATTERNS:
            s = self._sub("secret_field", regex, repl, s)
        s = self._sub("secret_field", SECRET_XML_RE, r"<\1>[REDACTED_SECRET]</\1>", s)
        s = self._sub("secret_field", SECRET_CLI_RE, r"\1[REDACTED_SECRET]", s)

        for regex, repl in SERIAL_PATTERNS:
            s = self._sub("serial_field", regex, repl, s)
        s = self._sub("serial_field", SERIAL_XML_RE, r"<\1>[REDACTED_SERIAL]</\1>", s)
        s = self._sub("serial_field", CN_SERIAL_RE, r"\1\2[REDACTED_SERIAL]", s)

        for regex, repl in IDENTITY_PATTERNS:
            s = self._sub("identity_field", regex, repl, s)

        s = self._sub("email", EMAIL_RE, "[REDACTED_EMAIL]", s)
        s = self._sub("sid", SID_RE, "[REDACTED_SID]", s)
        s = self._sub("device_address", DEVICE_ADDRESS_RE, r"\1[REDACTED_ADDRESS]", s)

        if generic:
            s = self._sub("mac", MAC_RE, "[REDACTED_MAC]", s)
            s = self._sub("ipv4", IPV4_RE, "[REDACTED_IP]", s)
            s = self._sub("guid", GUID_RE, "[REDACTED_GUID]", s)
            s = self._sub("hex_dump", HEX_DUMP_RE, "[REDACTED_HEX_DUMP]", s)

            def _opaque_repl(match: re.Match[str]) -> str:
                token = match.group(1)
                if self._looks_opaque(token):
                    self.counts["opaque_token"] += 1
                    return "[REDACTED_OPAQUE]"
                return token

            s = OPAQUE_B64_RE.sub(_opaque_repl, s)
            s = OPAQUE_MIXED_RE.sub(_opaque_repl, s)
            s = self._sub("long_number", LONG_NUMBER_RE, "[REDACTED_NUMBER]", s)

        if self._known_names:
            parts = PROTECTED_SPLIT_RE.split(s)
            for index in range(0, len(parts), 2):
                part = parts[index]
                if not part:
                    continue
                for name in self._known_names:
                    pattern = re.compile(
                        r"(?i)(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])"
                    )

                    def _name_repl(match: re.Match[str]) -> str:
                        self.counts["known_identity"] += 1
                        return "[REDACTED_IDENTITY]"

                    part = pattern.sub(_name_repl, part)
                parts[index] = part
            s = "".join(parts)
        return s

    def summary(self) -> Tuple[int, Dict[str, int]]:
        nonzero = {key: int(value) for key, value in self.counts.items() if value}
        return sum(nonzero.values()), nonzero


def build_live_redactor() -> Redactor:
    names: List[str] = []
    for key in ("USERNAME", "USERDOMAIN", "USERDNSDOMAIN", "COMPUTERNAME"):
        value = os.environ.get(key, "").strip()
        if value:
            names.append(value)
    try:
        names.append(Path.home().name)
        names.append(socket.gethostname())
    except Exception:
        pass
    roots: Dict[str, str] = {}
    for var, token in (
        ("USERPROFILE", "%USERPROFILE%"),
        ("LOCALAPPDATA", "%LOCALAPPDATA%"),
        ("APPDATA", "%APPDATA%"),
        ("TEMP", "%TEMP%"),
        ("TMP", "%TEMP%"),
        ("ProgramData", "%ProgramData%"),
        ("ProgramFiles", "%ProgramFiles%"),
        ("ProgramFiles(x86)", "%ProgramFiles(x86)%"),
        ("PUBLIC", "%PUBLIC%"),
        ("SystemRoot", "%SystemRoot%"),
        ("windir", "%SystemRoot%"),
    ):
        value = os.environ.get(var)
        if value:
            roots.setdefault(token, value)
    return Redactor(known_names=names, env_roots=roots)


# ---------------------------------------------------------------------------
# Windows inventory (read-only)
# ---------------------------------------------------------------------------

PS_INVENTORY_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
$ProgressPreference = 'SilentlyContinue'
$WarningPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
$result = [ordered]@{
    os = $null
    pnp = @()
    system_battery = @()
    services = @()
    processes = @()
    errors = @()
}
try {
    $os = Get-CimInstance -ClassName Win32_OperatingSystem -ErrorAction Stop
    if ($os) {
        $result.os = [ordered]@{
            caption = [string]$os.Caption
            version = [string]$os.Version
            build = [string]$os.BuildNumber
            architecture = [string]$os.OSArchitecture
        }
    }
} catch { $result.errors += ('Win32_OperatingSystem: ' + $_.Exception.Message) }

$classes = @('Mouse', 'Keyboard', 'HIDClass', 'Battery')
$devices = @()
foreach ($cls in $classes) {
    try {
        $found = @(Get-PnpDevice -Class $cls -PresentOnly -ErrorAction Stop)
    } catch {
        $result.errors += ('Get-PnpDevice ' + $cls + ': ' + $_.Exception.Message)
        continue
    }
    foreach ($d in $found) {
        $manufacturer = ''
        try {
            $m = Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName 'DEVPKEY_Device_Manufacturer' -ErrorAction Stop
            if ($m -and $m.Data) { $manufacturer = [string]$m.Data }
        } catch { }
        $hardwareIds = @()
        try {
            $h = Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName 'DEVPKEY_Device_HardwareIds' -ErrorAction Stop
            if ($h -and $h.Data) { $hardwareIds = @($h.Data | ForEach-Object { [string]$_ }) }
        } catch { }
        $instance = [string]$d.InstanceId
        $connection = 'Other'
        if ($instance -match '^BTHLE') { $connection = 'Bluetooth LE' }
        elseif ($instance -match '^BTHENUM') { $connection = 'Bluetooth' }
        elseif ($instance -match '^USB\\') { $connection = 'USB' }
        elseif ($instance -match '^HID\\SYNA') { $connection = 'Internal' }
        elseif ($instance -match '^HID\\') {
            if ($instance -match 'VID_[0-9A-Fa-f]{4}.+PID_[0-9A-Fa-f]{4}') { $connection = 'HID (VID/PID)' } else { $connection = 'HID' }
        }
        elseif ($instance -match '^ACPI\\') { $connection = 'ACPI' }
        elseif ($instance -match '^ROOT\\') { $connection = 'Root-enumerated' }
        $devices += [ordered]@{
            class = [string]$d.Class
            name = [string]$d.FriendlyName
            status = [string]$d.Status
            manufacturer = $manufacturer
            connection = $connection
            hardware_ids = @($hardwareIds)
        }
    }
}
$result.pnp = @($devices)

try {
    $batteries = @(Get-CimInstance -ClassName Win32_Battery -ErrorAction Stop)
    foreach ($b in $batteries) {
        $result.system_battery += [ordered]@{
            name = [string]$b.Name
            status = [string]$b.Status
            estimated_charge_remaining = $b.EstimatedChargeRemaining
            battery_status = $b.BatteryStatus
        }
    }
} catch { $result.errors += ('Win32_Battery: ' + $_.Exception.Message) }

try {
    $services = @(Get-CimInstance -ClassName Win32_Service -ErrorAction Stop)
    foreach ($svc in $services) {
        $result.services += [ordered]@{
            name = [string]$svc.Name
            display_name = [string]$svc.DisplayName
            state = [string]$svc.State
            start_mode = [string]$svc.StartMode
        }
    }
} catch { $result.errors += ('Win32_Service: ' + $_.Exception.Message) }

try {
    $result.processes = @(Get-Process -ErrorAction SilentlyContinue | ForEach-Object { [string]$_.ProcessName } | Sort-Object -Unique)
} catch { $result.errors += ('Get-Process: ' + $_.Exception.Message) }

$result | ConvertTo-Json -Depth 7 -Compress
"""


def _as_list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]


def _clean_text(value: Any, limit: int = 500) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\r", " ").replace("\n", " ").strip()
    if len(text) > limit:
        text = text[: limit - 3] + "..."
    return text


def _find_powershell() -> Optional[str]:
    sysroot = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or r"C:\Windows"
    candidate = os.path.join(sysroot, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    if os.path.isfile(candidate):
        return candidate
    return shutil.which("powershell.exe") or shutil.which("powershell")


def query_windows_inventory() -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Run one read-only PowerShell inventory. Returns (data, warning)."""
    exe = _find_powershell()
    if not exe:
        return None, "Windows PowerShell was not found; PnP/CIM sections may be incomplete."
    kwargs: Dict[str, Any] = {}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            [exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", PS_INVENTORY_SCRIPT],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=POWERSHELL_TIMEOUT_SECONDS,
            **kwargs,
        )
    except subprocess.TimeoutExpired:
        return None, "Windows PowerShell inventory timed out; PnP/CIM sections may be incomplete."
    except OSError as exc:
        return None, "Windows PowerShell could not be started (%s); PnP/CIM sections may be incomplete." % type(exc).__name__
    raw = proc.stdout.decode("utf-8", "replace").strip().lstrip("\ufeff")
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("unexpected JSON shape")
        return data, None
    except (ValueError, TypeError):
        return None, "Windows PowerShell inventory returned no usable JSON (exit code %s); PnP/CIM sections may be incomplete." % proc.returncode


def collect_local_system_info() -> Dict[str, str]:
    release = platform.release()
    info: Dict[str, str] = {
        "os_name": "Windows " + release if release else platform.system(),
        "os_version": release,
        "os_build": platform.version(),
        "os_architecture": os.environ.get("PROCESSOR_ARCHITECTURE", platform.machine() or "unknown"),
    }
    try:
        import winreg  # type: ignore

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
            def _get(name: str) -> str:
                try:
                    value, _ = winreg.QueryValueEx(key, name)
                    return str(value).strip()
                except OSError:
                    return ""

            product = _get("ProductName")
            display = _get("DisplayVersion") or _get("ReleaseId")
            build = _get("CurrentBuild")
            ubr = _get("UBR")
            if product:
                info["os_name"] = product
            if display:
                info["os_version"] = display
            if build:
                info["os_build"] = build + ("." + ubr if ubr.isdigit() else "")
    except Exception:
        pass
    return info


def read_installed_vendor_software() -> Tuple[List[Dict[str, str]], Optional[str]]:
    """Read only name/version/publisher/install-location of vendor-matching uninstall entries."""
    try:
        import winreg  # type: ignore
    except Exception as exc:
        return [], "Registry inventory unavailable (%s)." % type(exc).__name__
    roots = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    )
    entries: List[Dict[str, str]] = []
    seen = set()
    access = winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0)
    for hive, path in roots:
        try:
            parent = winreg.OpenKey(hive, path, 0, access)
        except OSError:
            continue
        try:
            index = 0
            while True:
                try:
                    child_name = winreg.EnumKey(parent, index)
                except OSError:
                    break
                index += 1
                try:
                    with winreg.OpenKey(parent, child_name, 0, access) as child:
                        values: Dict[str, str] = {}
                        for field in ("DisplayName", "DisplayVersion", "Publisher", "InstallLocation"):
                            try:
                                raw, _ = winreg.QueryValueEx(child, field)
                                values[field] = _clean_text(raw, 400)
                            except OSError:
                                values[field] = ""
                except OSError:
                    continue
                name = values.get("DisplayName", "")
                publisher = values.get("Publisher", "")
                if not name or not (VENDOR_PATTERN.search(name) or VENDOR_PATTERN.search(publisher)):
                    continue
                record = {
                    "name": name,
                    "version": values.get("DisplayVersion", ""),
                    "publisher": publisher,
                    "install_location": values.get("InstallLocation", ""),
                }
                dedup = (record["name"], record["version"], record["publisher"], record["install_location"])
                if dedup not in seen:
                    seen.add(dedup)
                    entries.append(record)
        finally:
            try:
                winreg.CloseKey(parent)
            except OSError:
                pass
    entries.sort(key=lambda item: (item["name"].casefold(), item["version"], item["publisher"]))
    warning = None
    if len(entries) > MAX_SOFTWARE_ENTRIES:
        entries = entries[:MAX_SOFTWARE_ENTRIES]
        warning = "Installed-software matches were truncated to %d entries." % MAX_SOFTWARE_ENTRIES
    return entries, warning


# ---------------------------------------------------------------------------
# Vendor data directory discovery and metadata inventory
# ---------------------------------------------------------------------------

_FILE_ATTRIBUTE_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def _is_link_like(entry: os.DirEntry) -> bool:
    try:
        if entry.is_symlink():
            return True
        info = entry.stat(follow_symlinks=False)
        return bool(getattr(info, "st_file_attributes", 0) & _FILE_ATTRIBUTE_REPARSE_POINT)
    except OSError:
        return True


def _display_placeholder(var_name: str, rest: Sequence[str]) -> str:
    return "%" + var_name + "%" + ("\\" + "\\".join(rest) if rest else "")


def discover_vendor_dirs(env: Mapping[str, str]) -> Tuple[List[Dict[str, str]], List[str], int]:
    """Return existing candidate dirs, missing known dirs, and total checked."""
    existing: List[Dict[str, str]] = []
    missing: List[str] = []
    seen = set()

    def _norm(path: str) -> str:
        return os.path.normcase(os.path.normpath(path))

    for brand, var_name, rest in KNOWN_VENDOR_DIRS:
        base = env.get(var_name)
        if not base:
            continue
        actual = os.path.join(base, *rest)
        display = _display_placeholder(var_name, rest)
        key = _norm(actual)
        if key in seen:
            continue
        seen.add(key)
        if os.path.isdir(actual):
            existing.append({"brand": brand, "path": display, "source": "known", "actual": actual})
        else:
            missing.append(display)

    for var_name in SCAN_BASES:
        base = env.get(var_name)
        if not base or not os.path.isdir(base):
            continue
        try:
            with os.scandir(base) as it:
                for entry in it:
                    try:
                        if _is_link_like(entry) or not entry.is_dir(follow_symlinks=False):
                            continue
                    except OSError:
                        continue
                    if not VENDOR_DIR_PATTERN.match(entry.name):
                        continue
                    key = _norm(entry.path)
                    if key in seen:
                        continue
                    seen.add(key)
                    existing.append(
                        {
                            "brand": "Keyword match",
                            "path": _display_placeholder(var_name, (entry.name,)),
                            "source": "keyword",
                            "actual": entry.path,
                        }
                    )
        except OSError:
            continue
    existing.sort(key=lambda item: (item["brand"] != "Keyword match", item["path"].casefold()))
    return existing, missing, len(existing) + len(missing)


def _utc_iso(timestamp: float) -> str:
    return _datetime.datetime.fromtimestamp(timestamp, tz=_datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _walk_vendor_files(
    root: str, extensions: frozenset[str] = RELEVANT_METADATA_EXTS
) -> Tuple[List[Dict[str, Any]], List[str], bool]:
    """Metadata-only scan below a vendor data directory. Never opens file contents."""
    files: List[Dict[str, Any]] = []
    errors: List[str] = []
    truncated = False
    scanned = 0
    stack: List[Tuple[str, int]] = [(root, 0)]
    while stack:
        directory, depth = stack.pop()
        try:
            with os.scandir(directory) as it:
                for entry in it:
                    scanned += 1
                    if scanned > MAX_SCAN_ENTRIES_PER_ROOT:
                        truncated = True
                        stack.clear()
                        break
                    try:
                        if _is_link_like(entry):
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if depth + 1 < MAX_SCAN_DEPTH:
                                stack.append((entry.path, depth + 1))
                            continue
                        if not entry.is_file(follow_symlinks=False):
                            continue
                        ext = os.path.splitext(entry.name)[1].lower()
                        if ext not in extensions:
                            continue
                        info = entry.stat(follow_symlinks=False)
                        if not stat.S_ISREG(info.st_mode):
                            continue
                        rel = os.path.relpath(entry.path, root).replace("/", "\\")
                        files.append(
                            {
                                "relative_path": rel,
                                "size_bytes": int(info.st_size),
                                "modified_utc": _utc_iso(info.st_mtime),
                                "_mtime": float(info.st_mtime),
                                "_ext": ext,
                            }
                        )
                    except OSError:
                        continue
        except OSError as exc:
            label = "subdirectory listing failed (%s)" % type(exc).__name__
            if label not in errors:
                errors.append(label)
    files.sort(key=lambda item: (-item["_mtime"], item["relative_path"].casefold()))
    if len(files) > MAX_RELEVANT_FILES_PER_ROOT:
        truncated = True
        files = files[:MAX_RELEVANT_FILES_PER_ROOT]
    if truncated:
        errors.append("scan limit reached; list may be incomplete")
    return files, errors, truncated


def scan_vendor_root(root: str) -> Dict[str, Any]:
    """Inventory one existing vendor data directory using metadata only."""
    errors: List[str] = []
    top_level: List[Dict[str, str]] = []
    total_entries = 0
    try:
        with os.scandir(root) as it:
            raw_entries = []
            for entry in it:
                if _is_link_like(entry):
                    continue
                try:
                    is_dir = entry.is_dir(follow_symlinks=False)
                except OSError:
                    continue
                kind = "dir" if is_dir else ("file" if entry.is_file(follow_symlinks=False) else "other")
                raw_entries.append((kind, entry.name))
    except OSError as exc:
        raw_entries = []
        errors.append("top-level listing failed (%s)" % type(exc).__name__)
    raw_entries.sort(key=lambda item: (item[0] != "dir", item[1].casefold()))
    total_entries = len(raw_entries)
    top_level = [{"name": name, "kind": kind} for kind, name in raw_entries[:MAX_TOP_LEVEL_ENTRIES]]
    files, walk_errors, _ = _walk_vendor_files(root)
    errors.extend(walk_errors)
    public_files = [
        {"relative_path": item["relative_path"], "size_bytes": item["size_bytes"], "modified_utc": item["modified_utc"]}
        for item in files
    ]
    return {"top_level": top_level, "top_level_total": total_entries, "files": public_files, "errors": errors}


# ---------------------------------------------------------------------------
# Opt-in log excerpts (battery-related snippets only)
# ---------------------------------------------------------------------------

BATTERY_KEYWORD_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:batter(?:y|ies)|charging|charger|discharg\w*|"
    r"charge[ _-]?(?:level|state|status|percent\w*|remaining|cycles?)|"
    r"power[ _-]?(?:status|supply|source|level|remaining|percent\w*)|"
    r"percentage|percent|capacity|remaining|state[ _-]?of[ _-]?charge|"
    r"fuel[ _-]?gauge|millivolts?|mah)\b"
    r"|电量|電池|电池|充电|充電|放电|放電|续航|續航|剩余电量|剩餘電量|百分比"
    r")"
)


def _decode_log_bytes(data: bytes) -> str:
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    sample = data[:4096]
    if sample:
        zeros = sample.count(b"\x00")
        if zeros > max(8, len(sample) // 4):
            even_zero = sum(1 for i in range(0, len(sample), 2) if sample[i] == 0)
            odd_zero = sum(1 for i in range(1, len(sample), 2) if sample[i] == 0)
            encoding = "utf-16-be" if even_zero > odd_zero else "utf-16-le"
            return data.decode(encoding, "replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("utf-8-sig", "replace")


def _read_tail(path: str) -> Optional[str]:
    try:
        info = os.stat(path, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or info.st_size <= 0:
            return None
        with open(path, "rb") as handle:
            if info.st_size > MAX_EXCERPT_TAIL_BYTES:
                handle.seek(info.st_size - MAX_EXCERPT_TAIL_BYTES)
            data = handle.read(MAX_EXCERPT_TAIL_BYTES)
        return _decode_log_bytes(data)
    except OSError:
        return None


def _snippets_from_text(text: str, redactor: Redactor) -> List[str]:
    snippets: List[str] = []
    for raw_line in text.splitlines():
        if not raw_line.strip() or not BATTERY_KEYWORD_RE.search(raw_line):
            continue
        line = redactor.redact(raw_line, generic=True)
        line = re.sub(r"[\x00-\x1f\x7f]+", " ", line)
        covered_until = -1
        for match in BATTERY_KEYWORD_RE.finditer(line):
            if match.start() < covered_until:
                continue
            start = max(0, match.start() - 110)
            end = min(len(line), match.end() + 190)
            if end - start > MAX_SNIPPET_CHARS:
                end = start + MAX_SNIPPET_CHARS
            fragment = line[start:end].strip()
            if not fragment:
                continue
            if start > 0:
                fragment = "..." + fragment
            if end < len(line):
                fragment = fragment + "..."
            snippets.append(fragment)
            covered_until = end
            if len(snippets) >= MAX_SNIPPETS_PER_FILE:
                return snippets
    return snippets


def collect_log_excerpts(
    existing_dirs: Sequence[Mapping[str, str]], redactor: Redactor
) -> Tuple[List[Dict[str, Any]], int]:
    """Read only recent relevant text log tails, and only after explicit opt-in."""
    candidates: List[Tuple[float, str, str, str]] = []
    for location in existing_dirs:
        root = location["actual"]
        files, _, _ = _walk_vendor_files(root, TEXT_LOG_EXTS)
        for item in files:
            actual = os.path.join(root, item["relative_path"])
            candidates.append((item["_mtime"], item["relative_path"], actual, location["path"]))
    candidates.sort(key=lambda entry: (-entry[0], entry[1].casefold()))
    records: List[Dict[str, Any]] = []
    examined = 0
    for mtime, relative_path, actual, display_root in candidates[:MAX_EXCERPT_CANDIDATES_EXAMINED]:
        if len(records) >= MAX_EXCERPT_FILES:
            break
        examined += 1
        text = _read_tail(actual)
        if not text:
            continue
        snippets = _snippets_from_text(text, redactor)
        if not snippets:
            continue
        records.append(
            {
                "location": display_root.rstrip("\\") + "\\" + relative_path,
                "modified_utc": _utc_iso(mtime),
                "snippets": snippets,
            }
        )
    return records, examined


# ---------------------------------------------------------------------------
# Inventory assembly and sanitisation
# ---------------------------------------------------------------------------

TRUSTED_VALUE_KEYS = frozenset(
    {
        "tool_version", "schema_version", "python_version", "generated_utc",
        "modified_utc", "os_version", "os_build",
    }
)


def sanitize_inventory(value: Any, redactor: Redactor, key: str = "") -> Any:
    if isinstance(value, dict):
        return {str(k): sanitize_inventory(v, redactor, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_inventory(item, redactor, key) for item in value]
    if isinstance(value, str):
        if key in TRUSTED_VALUE_KEYS:
            return value
        if key == "version":
            return redactor.redact(value, generic=False)
        if key == "hardware_ids":
            return redactor.redact(value, generic=False)
        return redactor.redact(value, generic=True)
    return value


def _normalize_pnp(item: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(item, dict):
        return None
    cls = _clean_text(item.get("class"), 40) or "Unknown"
    name = _clean_text(item.get("name"), 240) or cls
    hardware = [_clean_text(h, 300) for h in _as_list(item.get("hardware_ids")) if _clean_text(h, 300)]
    return {
        "class": cls,
        "name": name,
        "status": _clean_text(item.get("status"), 40) or "Unknown",
        "manufacturer": _clean_text(item.get("manufacturer"), 160),
        "connection": _clean_text(item.get("connection"), 40) or "Other",
        "hardware_ids": hardware[:MAX_HARDWARE_IDS_PER_DEVICE],
    }


def _coerce_int(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return None


def sanitize_hardware_ids(raw_ids: Iterable[str]) -> List[str]:
    result: List[str] = []
    for raw in raw_ids:
        text = str(raw).strip()
        if not text:
            continue
        # Hardware IDs are model-level, but strip any unexpected instance suffix.
        if "\\" in text and text.count("\\") > 1 and not text.upper().startswith("BTHENUM\\{"):
            head, tail = text.rsplit("\\", 1)
            if len(tail) > 20 and not re.match(r"(?i)^(?:MI_|Col|VID_|PID_|REV_|[0-9A-F]{1,4}$)", tail):
                text = head
        result.append(text)
    return result


def collect_live_inventory(include_excerpts: bool) -> Tuple[Dict[str, Any], Redactor]:
    redactor = build_live_redactor()
    generated = _datetime.datetime.now(tz=_datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    warnings: List[str] = []
    system = collect_local_system_info()
    software, software_warning = read_installed_vendor_software()
    if software_warning:
        warnings.append(software_warning)

    ps_data, ps_warning = query_windows_inventory()
    if ps_warning:
        warnings.append(ps_warning)
    input_devices: List[Dict[str, Any]] = []
    battery_devices: List[Dict[str, Any]] = []
    processes: List[str] = []
    services: List[Dict[str, str]] = []
    system_battery: List[Dict[str, Any]] = []
    if ps_data:
        ps_os = ps_data.get("os")
        if isinstance(ps_os, dict):
            caption = _clean_text(ps_os.get("caption"), 200)
            if caption:
                system["os_name"] = caption
            arch = _clean_text(ps_os.get("architecture"), 80)
            if arch:
                proc_arch = os.environ.get("PROCESSOR_ARCHITECTURE", "")
                system["os_architecture"] = arch + (" (%s)" % proc_arch if proc_arch and proc_arch not in arch else "")
            ps_build = _clean_text(ps_os.get("build"), 40)
            if ps_build and not system.get("os_build", "").startswith(ps_build):
                system["os_build"] = ps_build
        for raw in _as_list(ps_data.get("errors")):
            message = _clean_text(raw, 240)
            if message and message not in warnings:
                warnings.append("Windows query: " + message)
        for raw in _as_list(ps_data.get("pnp")):
            record = _normalize_pnp(raw)
            if not record:
                continue
            record["hardware_ids"] = sanitize_hardware_ids(record["hardware_ids"])
            if record["class"].lower() == "battery":
                battery_devices.append(record)
            elif record["class"].lower() in {"mouse", "keyboard", "hidclass"}:
                input_devices.append(record)
        class_order = {"Mouse": 0, "Keyboard": 1, "HIDClass": 2}
        input_devices.sort(key=lambda d: (class_order.get(d["class"], 9), d["name"].casefold()))
        battery_devices.sort(key=lambda d: d["name"].casefold())
        seen_proc = set()
        for raw in _as_list(ps_data.get("processes")):
            name = _clean_text(raw, 120)
            if name and name.casefold() not in seen_proc and VENDOR_PATTERN.search(name):
                seen_proc.add(name.casefold())
                processes.append(name)
        processes.sort(key=str.casefold)
        seen_svc = set()
        for raw in _as_list(ps_data.get("services")):
            if not isinstance(raw, dict):
                continue
            record = {
                "name": _clean_text(raw.get("name"), 160),
                "display_name": _clean_text(raw.get("display_name"), 200),
                "state": _clean_text(raw.get("state"), 40),
                "start_mode": _clean_text(raw.get("start_mode"), 40),
            }
            if not record["name"]:
                continue
            if not (VENDOR_PATTERN.search(record["name"]) or VENDOR_PATTERN.search(record["display_name"])):
                continue
            key = record["name"].casefold()
            if key not in seen_svc:
                seen_svc.add(key)
                services.append(record)
        services.sort(key=lambda s: s["name"].casefold())
        for raw in _as_list(ps_data.get("system_battery")):
            if not isinstance(raw, dict):
                continue
            system_battery.append(
                {
                    "name": _clean_text(raw.get("name"), 200) or "Battery",
                    "status": _clean_text(raw.get("status"), 60) or "Unknown",
                    "estimated_charge_remaining": _coerce_int(raw.get("estimated_charge_remaining")),
                    "battery_status": _coerce_int(raw.get("battery_status")),
                }
            )
        system_battery.sort(key=lambda b: b["name"].casefold())

    existing_dirs, missing_dirs, checked = discover_vendor_dirs(os.environ)
    locations: List[Dict[str, Any]] = []
    for location in existing_dirs:
        scan = scan_vendor_root(location["actual"])
        locations.append(
            {
                "brand": location["brand"],
                "path": location["path"],
                "source": location["source"],
                "top_level": scan["top_level"],
                "top_level_total": scan["top_level_total"],
                "files": scan["files"],
                "errors": scan["errors"],
            }
        )

    excerpts: List[Dict[str, Any]] = []
    examined = 0
    if include_excerpts:
        excerpts, examined = collect_log_excerpts(existing_dirs, redactor)

    raw: Dict[str, Any] = {
        "collector": {
            "tool_version": TOOL_VERSION,
            "schema_version": SCHEMA_VERSION,
            "python_version": platform.python_version(),
            "generated_utc": generated,
            "log_excerpts_requested": bool(include_excerpts),
        },
        "system": system,
        "software": software,
        "processes": processes,
        "services": services,
        "input_devices": input_devices,
        "battery_devices": battery_devices,
        "system_battery": system_battery,
        "vendor_locations_checked": checked,
        "vendor_locations_found": len(locations),
        "vendor_locations": locations,
        "vendor_locations_missing": missing_dirs,
        "excerpts": excerpts,
        "excerpt_files_examined": examined,
        "warnings": warnings,
    }
    sanitized = sanitize_inventory(raw, redactor)
    return sanitized, redactor


# ---------------------------------------------------------------------------
# Markdown / JSON rendering
# ---------------------------------------------------------------------------

def md_code(value: Any) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\r", " ").replace("\n", " ")
    if "`" not in text:
        return "`" + text + "`"
    return "`` " + text.replace("`", "`\u200b") + " ``"


def md_fence(content: str, lang: str = "text") -> str:
    longest_backtick = max((len(m) for m in re.findall(r"`+", content)), default=0)
    longest_tilde = max((len(m) for m in re.findall(r"~+", content)), default=0)
    fence_len = max(3, longest_backtick + 1, longest_tilde + 1)
    fence = "`" * fence_len if longest_tilde <= longest_backtick or fence_len > longest_tilde else "~" * fence_len
    return fence + lang + "\n" + content + "\n" + fence


def format_size(num: int) -> str:
    value = float(num)
    if value < 1024:
        return "%d B" % int(value)
    for unit in ("KiB", "MiB", "GiB", "TiB"):
        value /= 1024.0
        if value < 1024.0 or unit == "TiB":
            return "%.1f %s" % (value, unit)
    return "%d B" % num


def format_utc(iso_value: str) -> str:
    return iso_value.replace("T", " ").replace("Z", " UTC")


def redaction_summary_lines(total: int, counts: Mapping[str, int]) -> List[str]:
    if not counts:
        return ["- Automatic redaction filters triggered on nothing in this inventory."]
    lines = ["- Automatic redaction replacements: **%d**" % total]
    for key in sorted(counts, key=lambda k: CATEGORY_LABELS.get(k, k)):
        lines.append("  - %s: %d" % (CATEGORY_LABELS.get(key, key), counts[key]))
    return lines


def render_markdown(inventory: Mapping[str, Any], redactor: Redactor) -> str:
    collector = inventory.get("collector", {})
    system = inventory.get("system", {})
    software = inventory.get("software", [])
    processes = inventory.get("processes", [])
    services = inventory.get("services", [])
    input_devices = inventory.get("input_devices", [])
    battery_devices = inventory.get("battery_devices", [])
    system_battery = inventory.get("system_battery", [])
    locations = inventory.get("vendor_locations", [])
    missing = inventory.get("vendor_locations_missing", [])
    excerpts = inventory.get("excerpts", [])
    warnings = inventory.get("warnings", [])
    excerpts_on = bool(collector.get("log_excerpts_requested"))
    total, counts = redactor.summary()

    out: List[str] = []
    add = out.append
    add("# Other-brand battery support: evidence report")
    add("")
    add("> **Not supported yet.** RazerBatteryTray currently reads battery data only from local Razer Synapse 4 logs. "
        "If your device is from another brand (Logitech, SteelSeries, Corsair, Microsoft, Keychron, generic HID, etc.), "
        "it is **not supported**. This report only collects clues that may help maintainers or community contributors "
        "design a read-only adapter on a best-effort basis. There is no promise of support and no ETA.")
    add(">")
    add("> **Review before posting.** This report was generated locally and redacted automatically on a best-effort basis. "
        "Automatic filtering cannot guarantee that every personal or sensitive detail was removed. Read it before sharing, "
        "delete anything you are unsure about, and never post raw logs, serial numbers, tokens or keys.")
    add("")
    add("## Reporter summary (please complete before posting)")
    add("")
    add("- Brand and exact model: <!-- e.g. Logitech MX Master 3S -->")
    add("- Connection: <!-- Bluetooth / 2.4 GHz dongle / USB cable -->")
    add("- What the vendor's own software displays: <!-- battery %, charging state, where -->")
    add("- Anything else you tried or noticed: <!-- optional -->")
    add("")
    add("## 1. At a glance")
    add("")
    add("- **Support status:** not supported yet (evidence collection only)")
    add("- **Generated (UTC):** %s" % md_code(collector.get("generated_utc", "")))
    add("- **Tool:** %s %s (public contributor tooling, not part of the tray runtime)" % (md_code(TOOL_NAME), md_code("v" + str(collector.get("tool_version", "")))))
    add("- **Collection mode:** %s" % (
        "inventory plus opt-in, automatically redacted battery-related log excerpts" if excerpts_on
        else "inventory only; vendor log and configuration file contents were not read"
    ))
    add("- **Operating system:** %s" % md_code("%s %s (build %s)" % (system.get("os_name", ""), system.get("os_version", ""), system.get("os_build", ""))))
    add("- **Input/HID devices found:** %d · **PnP Battery-class devices:** %d · **System batteries (Win32_Battery):** %d" % (
        len(input_devices), len(battery_devices), len(system_battery)))
    add("- **Installed vendor software matches:** %d · **Running vendor processes:** %d · **Vendor services:** %d" % (
        len(software), len(processes), len(services)))
    add("- **Vendor data locations:** %d found out of %d checked" % (inventory.get("vendor_locations_found", len(locations)), inventory.get("vendor_locations_checked", len(locations) + len(missing))))
    add("- **Automatic redaction replacements so far:** %d%s" % (total, "" if counts else " (no filter matched)"))
    add("")
    add("No network requests are made by this tool. It does not open HID devices, send feature reports, capture keystrokes or raw input traffic, change settings, install software, or require administrator rights.")
    add("")

    add("## 2. System")
    add("")
    add("- OS: %s" % md_code(system.get("os_name", "")))
    add("- Version / build: %s (build %s)" % (md_code(system.get("os_version", "")), md_code(system.get("os_build", ""))))
    add("- Architecture: %s" % md_code(system.get("os_architecture", "")))
    add("- Report tooling: %s %s on Python %s (stdlib only)" % (md_code(TOOL_NAME), md_code("v" + str(collector.get("tool_version", ""))), md_code(collector.get("python_version", ""))))
    add("")

    add("## 3. Installed vendor software, services and processes")
    add("")
    add("Matched heuristically from uninstall registry entries, running process names and service names. Names that do not contain a recognizable vendor keyword are not listed.")
    add("")
    add("### Installed vendor software (registry uninstall entries)")
    add("")
    if software:
        for item in software:
            line = "- %s" % md_code(item.get("name", ""))
            if item.get("version"):
                line += " — version %s" % md_code(item["version"])
            if item.get("publisher"):
                line += " — publisher %s" % md_code(item["publisher"])
            add(line)
            if item.get("install_location"):
                add("  - Install location: %s" % md_code(item["install_location"]))
    else:
        add("_No matching entries found. This can happen for Microsoft Store or per-user installs, or if the vendor software is not installed._")
    add("")
    add("### Running vendor processes")
    add("")
    if processes:
        add(", ".join(md_code(p) for p in processes))
    else:
        add("_No matching running process names found._")
    add("")
    add("### Vendor-related Windows services")
    add("")
    if services:
        for item in services:
            line = "- %s" % md_code(item["name"])
            if item.get("display_name") and item["display_name"] != item["name"]:
                line += " — %s" % md_code(item["display_name"])
            details = [part for part in (item.get("state"), item.get("start_mode")) if part]
            if details:
                line += " — " + ", ".join(md_code(part) for part in details)
            add(line)
    else:
        add("_No matching services found._")
    add("")

    add("## 4. Input / HID devices")
    add("")
    add("Present devices reported by Windows PnP for the Mouse, Keyboard and HIDClass classes. Hardware IDs are model-level identifiers (VID/PID and similar); Windows instance IDs are not included.")
    add("")
    if input_devices:
        for cls in ("Mouse", "Keyboard", "HIDClass"):
            group = [d for d in input_devices if d.get("class") == cls]
            if not group:
                continue
            add("### %s (%d)" % (cls, len(group)))
            add("")
            for device in group:
                header = "- %s — status %s · connection %s" % (md_code(device.get("name", "")), md_code(device.get("status", "")), md_code(device.get("connection", "")))
                if device.get("manufacturer"):
                    header += " · manufacturer %s" % md_code(device["manufacturer"])
                add(header)
                hw = device.get("hardware_ids") or []
                if hw:
                    add("  - Hardware IDs: " + ", ".join(md_code(h) for h in hw))
                else:
                    add("  - Hardware IDs: none reported")
            add("")
    else:
        add("_No matching input/HID devices were reported._")
        add("")

    add("## 5. Battery-related Windows information")
    add("")
    add("These are generic Windows views. They often show only laptop/system batteries or standard Bluetooth battery data, so entries here are **not** a reliable indicator of whether a vendor's own software can display peripheral battery level. Absence of a device here does not mean the vendor software lacks battery data.")
    add("")
    add("### PnP Battery-class devices (%d)" % len(battery_devices))
    add("")
    if battery_devices:
        for device in battery_devices:
            header = "- %s — status %s" % (md_code(device.get("name", "")), md_code(device.get("status", "")))
            if device.get("manufacturer"):
                header += " · manufacturer %s" % md_code(device["manufacturer"])
            add(header)
            hw = device.get("hardware_ids") or []
            if hw:
                add("  - Hardware IDs: " + ", ".join(md_code(h) for h in hw))
            else:
                add("  - Hardware IDs: none reported")
    else:
        add("_No PnP Battery-class devices were reported. This is common on desktops and does not by itself mean peripheral batteries are unavailable to vendor software._")
    add("")
    add("### Win32_Battery (%d)" % len(system_battery))
    add("")
    if system_battery:
        for item in system_battery:
            parts = ["status %s" % md_code(item.get("status", ""))]
            if item.get("battery_status") is not None:
                parts.append("BatteryStatus %s" % md_code(item["battery_status"]))
            if item.get("estimated_charge_remaining") is not None:
                parts.append("EstimatedChargeRemaining %s" % md_code(item["estimated_charge_remaining"]))
            add("- %s — %s" % (md_code(item.get("name", "")), ", ".join(parts)))
        add("")
        add("_Win32_Battery normally describes the system/laptop battery, not a wireless mouse._")
    else:
        add("_None reported. This is typical on desktops and only describes the system battery view, not vendor peripheral data._")
    add("")

    add("## 6. Vendor software data locations")
    add("")
    add("Locations checked are a mix of known candidate folders and top-level app-data folders whose names match a vendor keyword. A match is a heuristic, not proof of relevance. Only names and safe metadata are shown here; no configuration or log file contents are read in inventory mode.")
    add("")
    add("Summary: **%d found / %d checked**." % (inventory.get("vendor_locations_found", len(locations)), inventory.get("vendor_locations_checked", len(locations) + len(missing))))
    add("")
    if locations:
        for loc in locations:
            source_label = "top-level keyword match" if loc.get("source") == "keyword" else "listed vendor location"
            add("### %s — %s (%s)" % (md_code(loc.get("path", "")), loc.get("brand", "Vendor"), source_label))
            add("")
            entries = loc.get("top_level") or []
            total_entries = loc.get("top_level_total", len(entries))
            if entries:
                parts = []
                for item in entries:
                    name = item.get("name", "")
                    parts.append(md_code(name + ("/" if item.get("kind") == "dir" else "")))
                suffix = " (showing %d of %d)" % (len(entries), total_entries) if total_entries > len(entries) else ""
                add("- Top-level entries%s: %s" % (suffix, ", ".join(parts)))
            else:
                add("- Top-level entries: none listed")
            files = loc.get("files") or []
            if files:
                add("- Candidate files up to %d folder levels deep (newest first, max %d, metadata only):" % (MAX_SCAN_DEPTH, MAX_RELEVANT_FILES_PER_ROOT))
                for item in files:
                    add("  - %s — %s — modified %s" % (md_code(item.get("relative_path", "")), format_size(int(item.get("size_bytes", 0))), format_utc(str(item.get("modified_utc", "")))))
            else:
                add("- Candidate files: none found within the scan depth/extension filter")
            for note in loc.get("errors") or []:
                add("- Note: %s" % note)
            add("")
    else:
        add("_No configured or keyword-matching vendor data folders were found._")
        add("")
    if missing:
        add("### Checked but not present")
        add("")
        for item in missing:
            add("- %s" % md_code(item))
        add("")

    add("## 7. Battery-related log excerpts (opt-in)")
    add("")
    if not excerpts_on:
        add("Not requested. This report was generated in **inventory-only** mode: the tool did not open vendor log or configuration files. Re-run with `--include-log-excerpts` to opt in to a small, automatically redacted sample of recent battery-related lines.")
        add("")
    else:
        add("Opt-in enabled. Only the most recent eligible text logs under discovered vendor data folders were examined, up to the last %d KiB of each file. Only short snippets around battery-related keywords are shown. Raw HID traffic and keystrokes are never captured by this tool, but vendor logs may contain unexpected data, so review every line before posting." % (MAX_EXCERPT_TAIL_BYTES // 1024))
        add("")
        add("Files examined: **%d** · Files with battery-related matches shown: **%d** (max %d)." % (inventory.get("excerpt_files_examined", 0), len(excerpts), MAX_EXCERPT_FILES))
        add("")
        if excerpts:
            for item in excerpts:
                add("### %s" % md_code(item.get("location", "")))
                add("")
                add("Modified %s. Automatically redacted battery-related snippets:" % format_utc(str(item.get("modified_utc", ""))))
                add("")
                for snippet in item.get("snippets") or []:
                    add(md_fence(str(snippet)))
                    add("")
        elif not inventory.get("excerpt_files_examined", 0):
            add("_No eligible recent `.log`, `.txt`, `.jsonl` or `.ndjson` files were found within the scanned vendor folders._")
            add("")
        else:
            add("_No battery-related keyword matches were found in the examined log tails. This does not prove the vendor software has no battery data; it may keep it elsewhere or in another format._")
            add("")

    add("## 8. Redaction summary and collection notes")
    add("")
    out.extend(redaction_summary_lines(total, counts))
    add("- Redaction is best-effort pattern matching plus known local identity terms. Review the whole report yourself; remove anything you do not want public.")
    add("- Removed or generalized values may include useful clues such as tokens in filenames. Hardware class GUIDs inside model-level hardware IDs are intentionally kept.")
    add("- The report deliberately omits computer name, username, Windows instance IDs, account identifiers, environment secret values and file contents (unless opt-in excerpts above).")
    add("")
    if warnings:
        add("### Collection warnings")
        add("")
        for warning in warnings:
            add("- " + str(warning))
        add("")
    add("---")
    add("")
    add("Generated by %s version %s from %s. This tool is evidence-collection tooling for a hobby project; it is not a promise that any brand will be supported. See %s." % (md_code("tools/" + TOOL_NAME), md_code(collector.get("tool_version", "")), REPO_URL, md_code(USAGE_DOC)))
    add("")
    return "\n".join(out)


def render_json(inventory: Mapping[str, Any], redactor: Redactor) -> str:
    total, counts = redactor.summary()
    payload = {
        "schema": "razerbatterytray.other_brand_evidence",
        "schema_version": SCHEMA_VERSION,
        "generated_by": {"name": TOOL_NAME, "version": TOOL_VERSION, "repository": REPO_URL},
        "support_status": "not_supported_yet_evidence_only",
        "redaction": {"total_replacements": total, "by_category": counts},
        "inventory": inventory,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False) + "\n"


# ---------------------------------------------------------------------------
# Self-test (offline synthetic data only)
# ---------------------------------------------------------------------------

def synthetic_inventory(generated_utc: str = "2026-01-02T03:04:05Z") -> Dict[str, Any]:
    """Small fictional inventory used by --self-test; never touches this PC."""
    return {
        "collector": {
            "tool_version": TOOL_VERSION,
            "schema_version": SCHEMA_VERSION,
            "python_version": "3.13.0",
            "generated_utc": generated_utc,
            "log_excerpts_requested": True,
        },
        "system": {
            "os_name": "Example Windows 11 Pro",
            "os_version": "24H2 (synthetic)",
            "os_build": "26100.0",
            "os_architecture": "64-bit (AMD64)",
        },
        "software": [
            {"name": "Example Vendor Control Center", "version": "7.8.9.10", "publisher": "Example Peripherals Ltd.", "install_location": "%ProgramFiles%\\ExampleVendor"},
        ],
        "processes": ["ExampleVendorAgent", "ExampleVendorUI"],
        "services": [{"name": "ExampleVendorSvc", "display_name": "Example Vendor Service", "state": "Running", "start_mode": "Auto"}],
        "input_devices": [
            {
                "class": "Mouse",
                "name": "ExampleMouse Wireless Receiver",
                "status": "OK",
                "manufacturer": "Example Peripherals",
                "connection": "HID (VID/PID)",
                "hardware_ids": ["HID\\VID_1D6B&PID_0104&REV_0100", "HID\\VID_1D6B&PID_0104&MI_01"],
            }
        ],
        "battery_devices": [],
        "system_battery": [{"name": "Example System Battery", "status": "OK", "estimated_charge_remaining": 80, "battery_status": 2}],
        "vendor_locations_checked": 2,
        "vendor_locations_found": 1,
        "vendor_locations": [
            {
                "brand": "Example Vendor",
                "path": "%LOCALAPPDATA%\\ExampleVendor",
                "source": "keyword",
                "top_level": [{"name": "logs", "kind": "dir"}, {"name": "settings.db", "kind": "file"}],
                "top_level_total": 2,
                "files": [{"relative_path": "logs\\battery.log", "size_bytes": 2048, "modified_utc": generated_utc}],
                "errors": [],
            }
        ],
        "vendor_locations_missing": ["%LOCALAPPDATA%\\ExampleVendorMissing"],
        "excerpts": [
            {
                "location": "%LOCALAPPDATA%\\ExampleVendor\\logs\\battery.log",
                "modified_utc": generated_utc,
                "snippets": ["...batteryLevel=62 charging=false... (synthetic snippet)"],
            }
        ],
        "excerpt_files_examined": 1,
        "warnings": ["Synthetic warning for self-test only."],
    }


def run_self_test(demo_output: Optional[str] = None) -> int:
    checks = 0
    passed: List[str] = []
    demo_markdown = ""

    def check(condition: bool, label: str) -> None:
        nonlocal checks
        checks += 1
        if not condition:
            raise AssertionError(label)
        passed.append(label)

    try:
        demo_user = "zq7demoUser"
        demo_pc = "DESKTOP-QA7DEMO"
        env_roots = {
            "%USERPROFILE%": r"C:\Users\zq7demoUser",
            "%LOCALAPPDATA%": r"C:\Users\zq7demoUser\AppData\Local",
            "%APPDATA%": r"C:\Users\zq7demoUser\AppData\Roaming",
            "%ProgramFiles%": r"C:\Program Files",
        }
        redactor = Redactor(known_names=[demo_user, demo_pc], env_roots=env_roots)
        text = (
            "host=" + demo_pc + " user=" + demo_user + " local=C:\\Users\\zq7demoUser\\AppData\\Local\\Contoso\\state.json "
            "roaming=C:/Users/zq7demoUser/AppData/Roaming/Contoso/prefs.json other=D:\\Users\\other.person\\private.txt "
            "json=C:\\\\Users\\\\zq7demoUser\\\\AppData\\\\Local\\\\Contoso\\\\x.json"
        )
        cleaned = redactor.redact(text, generic=False)
        check(demo_user.lower() not in cleaned.lower(), "known username removed from free text")
        check(demo_pc.lower() not in cleaned.lower(), "known computer name removed from free text")
        check("%LOCALAPPDATA%\\Contoso\\state.json" in cleaned, "LOCALAPPDATA path becomes environment placeholder")
        check("%APPDATA%/Contoso/prefs.json" in cleaned, "forward-slash profile path becomes placeholder")
        check("D:\\Users\\[REDACTED_USER]\\private.txt" in cleaned, "other user's profile name redacted")
        check(demo_user.lower() not in cleaned.lower().replace("%userprofile%", ""), "escaped JSON profile path contains no username")
        check("[REDACTED_IDENTITY]" in cleaned, "identity replacement token is present")

        # A user literally named like a keyword must not corrupt placeholders or tokens.
        odd = Redactor(known_names=["redacted", "localappdata"], env_roots={"%LOCALAPPDATA%": r"C:\Users\redacted\AppData\Local"})
        odd_out = odd.redact("token=demosecretvalue C:\\Users\\redacted\\AppData\\Local\\x redacted", generic=False)
        check("token=[REDACTED_SECRET]" in odd_out, "secret field survives a keyword-like username")
        check("%LOCALAPPDATA%\\x" in odd_out, "placeholder survives a keyword-like username")

        redactor2 = Redactor(known_names=[demo_user, demo_pc], env_roots=env_roots)
        secret_values = [
            "demo_jwt_header_payload_signature_0001",
            "syntheticBearerToken0042",
            "demo_api_value_123",
            "syntheticPass42",
            "demoquerytoken123",
            "DEMO-SERIAL-0001",
            "DEMOXMLSERIAL02",
            "qa.demo@example.invalid",
            "S-1-5-21-1111111111-2222222222-333333333333-4444",
            "02-00-00-AA-BB-CC",
            "192.0.2.77",
            "12345678-1234-1234-1234-123456789abc",
            "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6",
            "1234567890123456",
            "acct_demo_7f3a91c2d4e6",
            "CN-SERIAL-778899",
        ]
        raw_fields = "\n".join(
            [
                "eyJkZW1vSGVhZGVyX2RlbW8i.eyJkZW1vUGF5bG9hZF9kZW1vIn0.demo_jwt_header_payload_signature_0001",
                "Authorization: Bearer syntheticBearerToken0042",
                'api_key = "demo_api_value_123"',
                "password=syntheticPass42",
                "https://demo_user:syntheticPass42@example.invalid/path?access_token=demoquerytoken123&x=1",
                "-----BEGIN PRIVATE KEY-----",
                "MIIEdemoSyntheticPrivateKeyMaterialOnly",
                "-----END PRIVATE KEY-----",
                '{"serialNumber": "DEMO-SERIAL-0001", "batteryLevel": 62, "charging": false}',
                "<serial>DEMOXMLSERIAL02</serial>",
                "contact qa.demo@example.invalid",
                "sid S-1-5-21-1111111111-2222222222-333333333333-4444",
                "mac 02-00-00-AA-BB-CC",
                "ip 192.0.2.77",
                "guid 12345678-1234-1234-1234-123456789abc",
                "bytes 00 11 22 33 44 55 66 77 88 99 AA BB",
                "opaque a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6",
                "longnum 1234567890123456",
                "session_id=acct_demo_7f3a91c2d4e6",
                "序列号：CN-SERIAL-778899",
                "userName: 'demo_account_value'",
            ]
        )
        scrubbed = redactor2.redact(raw_fields)
        for value in secret_values:
            check(value not in scrubbed, "sensitive synthetic value removed: " + value[:12] + "...")
        check("[REDACTED_PRIVATE_KEY]" in scrubbed, "private key block replaced")
        check("[REDACTED_JWT]" in scrubbed, "JWT-looking token replaced")
        check("[REDACTED_SECRET]" in scrubbed, "secret fields replaced")
        check("[REDACTED_SERIAL]" in scrubbed, "serial fields replaced")
        check('"batteryLevel": 62' in scrubbed and '"charging": false' in scrubbed, "non-sensitive battery evidence is preserved")
        check("demo_account_value" not in scrubbed, "quoted account field value removed")
        check(redactor2.counts["secret_field"] >= 4 and redactor2.counts["serial_field"] >= 3, "redaction counters record replacements")
        counts_before = dict(redactor2.counts)
        again = redactor2.redact(scrubbed)
        changed_counts = {k: redactor2.counts.get(k, 0) - counts_before.get(k, 0) for k in set(counts_before) | set(redactor2.counts) if redactor2.counts.get(k, 0) != counts_before.get(k, 0)}
        check(again == scrubbed and not changed_counts, "redaction is idempotent and does not double-count replacements" + ((" (categories changed: %s, text_same=%s)" % (changed_counts, again == scrubbed)) if changed_counts or again != scrubbed else ""))

        hw_id = "HID\\VID_1D6B&PID_0104&REV_0100"
        check(Redactor().redact(hw_id, generic=False) == hw_id, "model-level HID hardware ID is preserved")
        bt_id = "BTHENUM\\{00001124-0000-1000-8000-00805f9b34fb}_VID&000205d5_PID&0000"
        check(Redactor().redact(bt_id, generic=False) == bt_id, "model-level Bluetooth hardware ID with standard GUID is preserved")
        addr = Redactor().redact("BTHLE\\DEV_02A1B2C3D4E5", generic=False)
        check("02A1B2C3D4E5" not in addr and "[REDACTED_ADDRESS]" in addr, "compact DEV_ device address is redacted even in hardware IDs")
        check(Redactor().redact("1.2.3.4", generic=False) == "1.2.3.4", "version-like software field is not mistaken for an IPv4 address")
        check(Redactor().redact("10.20.30.40", generic=True) == "[REDACTED_IP]", "real-looking IPv4 token is redacted in free text")

        # Synthetic vendor filesystem: discovery, metadata-only inventory, opt-in excerpts.
        with tempfile.TemporaryDirectory(prefix="rbt-selftest-") as tmp:
            local = os.path.join(tmp, "Local")
            os.makedirs(local)
            vendor_root = os.path.join(local, "LogitechSelftestFixture")
            os.makedirs(vendor_root)
            env = {"LOCALAPPDATA": local, "APPDATA": os.path.join(tmp, "Roaming"), "ProgramData": os.path.join(tmp, "ProgramData")}
            os.makedirs(env["APPDATA"])
            os.makedirs(os.path.join(env["APPDATA"], "PulsarSelftestFixture"))
            os.makedirs(env["ProgramData"])
            os.makedirs(os.path.join(env["ProgramData"], "UnrelatedFolder"))
            nested = os.path.join(vendor_root, "logs", "old")
            os.makedirs(nested)
            battery_log = os.path.join(vendor_root, "logs", "background.log")
            with open(battery_log, "w", encoding="utf-8") as handle:
                handle.write("INFO startup complete host=" + demo_pc + "\n")
                handle.write('INFO {"serialNumber":"DEMO-SERIAL-0001","batteryLevel":62,"charging":false,"user":"' + demo_user + '"}\n')
                handle.write("INFO plain text without a keyword\n")
                handle.write("INFO battery low 5% device serial: DEMO-SERIAL-0001\n")
            with open(os.path.join(nested, "older.log"), "w", encoding="utf-8") as handle:
                handle.write("DEBUG charge state 99 token=demoTinyToken42\n")
            with open(os.path.join(vendor_root, "settings.json"), "w", encoding="utf-8") as handle:
                handle.write('{"batteryLevel": 77, "serialNumber": "DEMO-JSON-CONFIG-SERIAL"}')
            relevant, missing, checked = discover_vendor_dirs(env)
            paths = [item["path"] for item in relevant if item.get("source") == "keyword"]
            check("%LOCALAPPDATA%\\LogitechSelftestFixture" in paths and "%APPDATA%\\PulsarSelftestFixture" in paths, "vendor-looking top-level folders discovered")
            check(not any("UnrelatedFolder" in p for p in paths), "unrelated top-level folders ignored")
            check(checked == len(relevant) + len(missing), "checked-location count adds up")
            scan = scan_vendor_root(vendor_root)
            names = [item["name"] for item in scan["top_level"]]
            check("logs" in names and "settings.json" in names, "top-level metadata lists folders and files")
            rels = [item["relative_path"] for item in scan["files"]]
            check("logs\\background.log" in rels and "logs\\old\\older.log" in rels and "settings.json" in rels, "relevant files found within scan depth")
            check(all("batteryLevel" not in rel and "DEMO-SERIAL" not in rel for rel in rels), "metadata inventory contains no file contents")
            check(all(isinstance(item["size_bytes"], int) and item["modified_utc"].endswith("Z") for item in scan["files"]), "file metadata has safe size/timestamp fields")

            inventory = synthetic_inventory()
            rt = Redactor(known_names=[demo_user, demo_pc], env_roots=env_roots)
            markdown = render_markdown(inventory, rt)
            payload = json.loads(render_json(inventory, rt))
            check("Not supported yet" in markdown and "no ETA" in markdown, "report header states expectations clearly")
            check("Review before posting" in markdown, "report warns user to review before posting")
            check("inventory plus opt-in" in markdown, "synthetic report shows excerpts mode")
            check("ExampleMouse Wireless Receiver" in markdown, "synthetic device inventory renders")
            check(payload["inventory"]["software"][0]["version"] == "7.8.9.10", "version-like software metadata survives JSON rendering")
            check(payload["redaction"]["total_replacements"] == sum(payload["redaction"]["by_category"].values()), "JSON redaction totals are consistent")

            rt3 = Redactor(known_names=[demo_user, demo_pc], env_roots={"%LOCALAPPDATA%": local})
            excerpts, examined = collect_log_excerpts(relevant, rt3)
            joined = "\n".join(s for item in excerpts for s in item["snippets"])
            check(examined >= 2 and len(excerpts) >= 1, "opt-in excerpts read synthetic vendor logs")
            check("batteryLevel" in joined and "charging" in joined and "charge state" in joined, "battery-related snippets extracted from nested logs")
            check("plain text without a keyword" not in joined and "startup complete" not in joined, "unrelated log lines are not included")
            check("DEMO-SERIAL-0001" not in joined and "DEMO-JSON-CONFIG-SERIAL" not in joined, "serials removed from excerpt output")
            check(demo_user.lower() not in joined.lower() and demo_pc.lower() not in joined.lower(), "local identity removed from excerpt output")
            check("demoTinyToken42" not in joined and "token=[REDACTED_SECRET]" in joined, "secret in excerpt output is redacted")
            check(all(item["location"].startswith("%LOCALAPPDATA%\\LogitechSelftestFixture\\") for item in excerpts), "excerpt source paths use environment placeholders")
            inventory["excerpts"] = []
            inventory["log_excerpts_requested"] = False
            inventory["collector"]["log_excerpts_requested"] = False
            inventory["excerpt_files_examined"] = 0
            plain_md = render_markdown(inventory, Redactor())
            check("inventory-only" in plain_md and "Re-run with `--include-log-excerpts`" in plain_md, "default report states that file contents were not read")
            check("settings.db" in plain_md and "batteryLevel" not in plain_md, "inventory-only report has names/metadata but no config contents")
            demo_markdown = plain_md

        for label in passed:
            print("[PASS] " + label)
        print("")
        print("Self-test passed: %d checks. Offline synthetic data only; no real registry, device, log file, network or PowerShell was used." % checks)
        if demo_output:
            _write_text(demo_output, demo_markdown)
            print("Synthetic sample report written: %s (fictional data; not collected from this PC)." % demo_output)
        return 0
    except AssertionError as exc:
        for label in passed:
            print("[PASS] " + label)
        print("[FAIL] " + str(exc))
        return 1
    except Exception as exc:  # keep self-test failure concise
        print("[FAIL] unexpected %s: %s" % (type(exc).__name__, exc))
        return 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    epilog = (
        "Examples:\n"
        "  py -3 tools\\collect_battery_report.py\n"
        "  py -3 tools\\collect_battery_report.py --output my-report.md\n"
        "  py -3 tools\\collect_battery_report.py --include-log-excerpts --output my-report.md --json my-report.json\n"
        "  py -3 tools\\collect_battery_report.py --self-test\n"
        "\n"
        "The default run collects inventory only and never reads vendor log/config contents.\n"
        "Review the generated report for personal data before posting it to GitHub.\n"
        "Read-only, no admin, no network, stdlib only. Evidence collection does not add brand support.\n"
        "Usage guide: " + USAGE_DOC + "\n"
    )
    parser = argparse.ArgumentParser(
        prog=TOOL_NAME,
        description=(
            "Collect a redacted, read-only evidence report for a mouse brand that RazerBatteryTray does not support yet. "
            "RazerBatteryTray currently supports only Razer Synapse 4 local logs; this tool is public contributor tooling "
            "and is not packaged into the tray app."
        ),
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--output", metavar="PATH", default=None,
        help="Write the Markdown report to PATH. Default: battery-support-report-<UTC timestamp>.md in the current directory. Use '-' for stdout. With --self-test, saves a synthetic sample report instead.",
    )
    parser.add_argument(
        "--json", dest="json_path", metavar="PATH", default=None,
        help="Also write the same redacted inventory as JSON to PATH (optional; '-' for stdout).",
    )
    parser.add_argument(
        "--include-log-excerpts", action="store_true",
        help="Opt in to reading tails of recent vendor text logs and including short, automatically redacted battery-related snippets. Off by default.",
    )
    parser.add_argument(
        "--self-test", action="store_true",
        help="Run offline synthetic redaction/rendering/filesystem checks and exit. Does not read this PC's registry, devices, logs or environment.",
    )
    parser.add_argument("--version", action="version", version="%(prog)s " + TOOL_VERSION)
    return parser


def _write_text(path: str, content: str) -> None:
    if path == "-":
        data = content.encode("utf-8")
        sys.stdout.flush()
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
        return
    target = Path(path)
    if target.parent and not target.parent.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        if args.output == "-":
            parser.error("--output - is not supported with --self-test; pass a file path for the synthetic sample")
        return run_self_test(demo_output=args.output)
    if args.output == "-" and args.json_path == "-":
        parser.error("--output - and --json - cannot both use stdout")
    if os.name != "nt":
        print("This evidence collector reads Windows inventory only; run it on Windows 10 or 11.", file=sys.stderr)
        return 2
    if args.output is None:
        stamp = _datetime.datetime.now(tz=_datetime.timezone.utc).strftime("%Y%m%d-%H%M%SZ")
        args.output = "battery-support-report-%s.md" % stamp
    try:
        inventory, redactor = collect_live_inventory(include_excerpts=bool(args.include_log_excerpts))
        markdown = render_markdown(inventory, redactor)
        json_text = render_json(inventory, redactor) if args.json_path else None
        _write_text(args.output, markdown)
        if args.json_path and json_text is not None:
            _write_text(args.json_path, json_text)
    except KeyboardInterrupt:
        print("Cancelled.", file=sys.stderr)
        return 130
    except OSError as exc:
        print("Could not write output: %s" % exc, file=sys.stderr)
        return 1
    except Exception as exc:
        print("Collection failed: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 1
    total, _ = redactor.summary()
    stream = sys.stderr if args.output == "-" or args.json_path == "-" else sys.stdout
    print("Report written: %s" % args.output, file=stream)
    if args.json_path:
        print("Redacted JSON written: %s" % args.json_path, file=stream)
    print("Automatic redaction replacements: %d. Review the report before posting; automatic redaction is best-effort." % total, file=stream)
    print("Support status: other brands are NOT supported yet. This report is evidence only, with no promise of support or ETA.", file=stream)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
