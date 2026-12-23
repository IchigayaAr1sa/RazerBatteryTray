# List top-level windows of a PID; optionally post a tray left-click to every SystemTrayIcon window.
# ASCII only on purpose (Windows PowerShell 5.1 encoding safe).
param(
  [Parameter(Mandatory=$true)][int]$ProcessId,
  [switch]$Click
)
Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

public class WinList {
    delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumWindowsProc cb, IntPtr lParam);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowTextW(IntPtr hWnd, StringBuilder s, int n);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassNameW(IntPtr hWnd, StringBuilder s, int n);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr hWnd, uint msg, IntPtr w, IntPtr l);

    public static List<string> Rows = new List<string>();
    public static List<IntPtr> TrayHandles = new List<IntPtr>();

    public static void Collect(uint pid) {
        Rows.Clear(); TrayHandles.Clear();
        EnumWindows((h, l) => {
            uint p; GetWindowThreadProcessId(h, out p);
            if (p != pid) return true;
            var t = new StringBuilder(256); GetWindowTextW(h, t, 256);
            var c = new StringBuilder(256); GetClassNameW(h, c, 256);
            string cls = c.ToString();
            Rows.Add(h + "|vis=" + (IsWindowVisible(h) ? "1" : "0") + "|cls=" + cls + "|title=" + t);
            if (cls.EndsWith("SystemTrayIcon")) TrayHandles.Add(h);
            return true;
        }, IntPtr.Zero);
    }
}
"@

[WinList]::Collect([uint32]$ProcessId)
Write-Output ("windows of pid " + $ProcessId + ":")
[WinList]::Rows | ForEach-Object { Write-Output ("  " + $_) }
Write-Output ("SystemTrayIcon handles: " + [WinList]::TrayHandles.Count)
if ($Click) {
  foreach ($h in [WinList]::TrayHandles) {
    $ok = [WinList]::PostMessage($h, 0x40B, [IntPtr]::Zero, [IntPtr]0x0202)
    Write-Output ("  posted click to " + $h + " -> " + $ok)
  }
}
