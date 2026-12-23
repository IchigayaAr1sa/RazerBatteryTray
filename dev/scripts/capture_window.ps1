# Capture a window of a given PID (PrintWindow, works even if occluded).
# ASCII only on purpose: keeps Windows PowerShell 5.1 happy regardless of file encoding.
param(
  [Parameter(Mandatory=$true)][int]$ProcessId,
  [string]$Out = "D:\razerPower\dev\scripts\_panel_check.png"
)
# 抓图进程自己也要 DPI 感知，否则拿到的是被系统虚拟化压缩后的坐标/尺寸
Add-Type -Namespace Dpi -Name Aware -MemberDefinition @"
[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
"@
[void][Dpi.Aware]::SetProcessDPIAware()

Add-Type -ReferencedAssemblies System.Drawing, System.Windows.Forms -TypeDefinition @"
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Text;

public class WinCap {
    delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumWindowsProc cb, IntPtr lParam);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr hWnd, out RECT r);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hWnd, IntPtr hdc, uint flags);

    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }

    public static IntPtr FindBiggest(uint target) {
        IntPtr best = IntPtr.Zero;
        long bestArea = 0;
        EnumWindows((h, l) => {
            uint pid; GetWindowThreadProcessId(h, out pid);
            if (pid != target || !IsWindowVisible(h)) return true;
            RECT r; GetWindowRect(h, out r);
            long area = (long)(r.R - r.L) * (r.B - r.T);
            if (area > bestArea) { bestArea = area; best = h; }
            return true;
        }, IntPtr.Zero);
        return best;
    }

    public static string Describe(IntPtr h) {
        RECT r; GetWindowRect(h, out r);
        return string.Format("{0}x{1} at {2},{3}", r.R - r.L, r.B - r.T, r.L, r.T);
    }

    public static string Capture(IntPtr h, string path) {
        RECT r; GetWindowRect(h, out r);
        int w = r.R - r.L, hh = r.B - r.T;
        if (w <= 0 || hh <= 0) return "bad rect";
        using (var bmp = new Bitmap(w, hh))
        using (var g = Graphics.FromImage(bmp)) {
            IntPtr hdc = g.GetHdc();
            PrintWindow(h, hdc, 2);
            g.ReleaseHdc(hdc);
            bmp.Save(path, ImageFormat.Png);
        }
        return string.Format("{0}x{1} at {2},{3}", w, hh, r.L, r.T);
    }
}
"@

$h = [WinCap]::FindBiggest([uint32]$ProcessId)
if ($h -eq [IntPtr]::Zero) { Write-Output "no visible window for pid $ProcessId" }
else {
  Write-Output ("window: " + [WinCap]::Describe($h))
  Write-Output ("saved: " + [WinCap]::Capture($h, $Out))
}

