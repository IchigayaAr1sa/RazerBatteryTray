# Real left-click on the tray battery icon (SendInput), then capture the panel window.
# ASCII only on purpose: Windows PowerShell 5.1 reads non-ASCII scripts as ANSI.
param(
  [string]$Out = "D:\razerPower\docs\screenshots\panel_screenshot.png",
  [int]$WaitPanel = 6
)
Add-Type -ReferencedAssemblies System.Drawing, System.Windows.Forms -TypeDefinition @"
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Text;

public class Click {
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint f, int dx, int dy, uint d, IntPtr e);
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumWindowsProc cb, IntPtr l);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassNameW(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
    delegate bool EnumWindowsProc(IntPtr h, IntPtr l);
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }

    public const uint LEFTDOWN = 0x0002, LEFTUP = 0x0004;

    // Look for the tray icon by its exact palette (drawn by Pillow, so the colors are exact).
    // The grey "unknown" color is deliberately excluded: it matches too much other UI.
    static readonly Color[] PALETTE = {
        Color.FromArgb(46, 204, 113), Color.FromArgb(243, 156, 18),
        Color.FromArgb(231, 76, 60), Color.FromArgb(255, 235, 59)
    };

    static bool IsPalette(Color c) {
        foreach (Color p in PALETTE)
            if (Math.Abs(c.R - p.R) <= 10 && Math.Abs(c.G - p.G) <= 10 && Math.Abs(c.B - p.B) <= 10)
                return true;
        return false;
    }

    // Cluster matching columns and keep the densest cluster (an icon is ~24 px wide),
    // so a stray match in a neighbouring icon cannot drag the click point between icons.
    public static Point FindIcon() {
        var scr = System.Windows.Forms.Screen.PrimaryScreen.Bounds;
        int x0 = scr.Width - 700, y0 = scr.Height - 60;
        using (var bmp = new Bitmap(700, 60))
        using (var g = Graphics.FromImage(bmp)) {
            g.CopyFromScreen(x0, y0, 0, 0, new Size(700, 60));
            var cols = new int[700];
            var minY = new int[700];
            var maxY = new int[700];
            for (int x = 0; x < 700; x++) { minY[x] = 9999; maxY[x] = -1; }
            for (int y = 0; y < 60; y++)
                for (int x = 0; x < 700; x++) {
                    if (IsPalette(bmp.GetPixel(x, y))) {
                        cols[x]++;
                        if (y < minY[x]) minY[x] = y;
                        if (y > maxY[x]) maxY[x] = y;
                    }
                }
            int bestStart = -1, bestEnd = -1, bestHits = 0;
            int runStart = -1, runHits = 0;
            for (int x = 0; x <= 700; x++) {
                bool inRun = x < 700 && cols[x] > 1;
                if (inRun) {
                    if (runStart < 0) { runStart = x; runHits = 0; }
                    runHits += cols[x];
                } else if (runStart >= 0) {
                    if (runHits > bestHits) { bestHits = runHits; bestStart = runStart; bestEnd = x - 1; }
                    runStart = -1;
                }
            }
            if (bestStart < 0 || bestHits < 120) return new Point(-1, -1);
            int midX = (bestStart + bestEnd) / 2;
            int ty = (minY[midX] + maxY[midX]) / 2;
            return new Point(x0 + midX, y0 + ty);
        }
    }

    public static string ClickAt(int x, int y) {
        if (!SetCursorPos(x, y)) return "SetCursorPos failed";
        System.Threading.Thread.Sleep(150);
        mouse_event(LEFTDOWN, 0, 0, 0, IntPtr.Zero);
        System.Threading.Thread.Sleep(70);
        mouse_event(LEFTUP, 0, 0, 0, IntPtr.Zero);
        return string.Format("clicked at {0},{1}", x, y);
    }

    public static IntPtr BiggestVisible(uint pid) {
        IntPtr best = IntPtr.Zero; long area = 0;
        EnumWindows((h, l) => {
            uint p; GetWindowThreadProcessId(h, out p);
            if (p != pid || !IsWindowVisible(h)) return true;
            RECT r; GetWindowRect(h, out r);
            long a = (long)(r.R - r.L) * (r.B - r.T);
            if (a > area) { area = a; best = h; }
            return true;
        }, IntPtr.Zero);
        return best;
    }

    public static string Title(IntPtr h) {
        var sb = new StringBuilder(256);
        GetClassNameW(h, sb, 256);
        return sb.ToString();
    }

    public static string Capture(IntPtr h, string path) {
        RECT r; GetWindowRect(h, out r);
        int w = r.R - r.L, hh = r.B - r.T;
        if (w <= 0 || hh <= 0) return "bad rect";
        using (var bmp = new Bitmap(w, hh))
        using (var g = Graphics.FromImage(bmp)) {
            IntPtr hdc = g.GetHdc(); PrintWindow(h, hdc, 2); g.ReleaseHdc(hdc);
            bmp.Save(path, ImageFormat.Png);
        }
        return string.Format("{0}x{1} at {2},{3}", w, hh, r.L, r.T);
    }
}
"@

[void][Click]::SetProcessDPIAware()
$point = [Click]::FindIcon()
if ($point.X -lt 0) { Write-Output "green tray icon not found in the notification area"; exit 1 }
Write-Output ("icon at: {0},{1}" -f $point.X, $point.Y)
Write-Output ([Click]::ClickAt($point.X, $point.Y))
Start-Sleep -Seconds $WaitPanel

$targets = Get-Process -Name pythonw, python, RazerBatteryTray -ErrorAction SilentlyContinue
foreach ($p in $targets) {
  $h = [Click]::BiggestVisible([uint32]$p.Id)
  if ($h -ne [IntPtr]::Zero) {
    $cls = [Click]::Title($h)
    Write-Output ("pid {0} ({1}): biggest window class={2}" -f $p.Id, $p.ProcessName, $cls)
    if ($cls -like "*Tk*") {
      Write-Output ("captured: " + [Click]::Capture($h, $Out))
    }
  }
}
