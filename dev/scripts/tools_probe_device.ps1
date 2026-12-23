<#
设备探测（开发工具，不随发行包分发）

用途：让别人的机器跑一次，生成一份环境报告，用来判断这台机器上的外设电量
      可以从哪里读到（品牌软件日志、通用 HID、还是只能人工录入）。

只做三件事：
  1. 记录系统与输入设备清单（型号、VID/PID、连接方式）
  2. 记录装了哪些品牌软件、它们的日志目录长什么样
  3. 把最新几个日志文件的末尾片段抄一份出来

不联网、不上传、不改任何设置、不需要管理员。
结果放在脚本旁边的「设备报告_日期时间」文件夹里，并压缩成一个 zip。
zip 里可能包含计算机名、用户名路径、设备序列号，发出去之前可以先打开看一眼。
#>

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $root) { $root = (Get-Location).Path }
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$outDir = Join-Path $root ("设备报告_" + $stamp)
$sampleDir = Join-Path $outDir '日志片段'
New-Item -ItemType Directory -Path $outDir -Force | Out-Null
New-Item -ItemType Directory -Path $sampleDir -Force | Out-Null

$sb = New-Object System.Text.StringBuilder
function Add-Line([string]$text = '') { [void]$sb.AppendLine($text) }
function Add-Section([string]$title) {
    Add-Line ''
    Add-Line ('=' * 66)
    Add-Line $title
    Add-Line ('=' * 66)
}

$brandPattern = 'Razer|Logitech|Logi|G HUB|Corsair|iCUE|SteelSeries|ROCCAT|ASUS|Armoury|HyperX|Keychron|Glorious|Wooting|Finalmouse|Pulsar|Lamzu|Zowie|BenQ|Cooler ?Master|Mionix|Xtrfy|Pwnage|G-Wolves|VGN|Attack Shark|Mad ?Catz|Endgame'

$candidates = [ordered]@{
    'Razer'      = @("$env:LOCALAPPDATA\Razer", "$env:APPDATA\Razer", "$env:ProgramData\Razer")
    'Logitech'   = @("$env:LOCALAPPDATA\LGHUB", "$env:ProgramData\LGHUB",
                     "$env:LOCALAPPDATA\LogiOptionsPlus", "$env:APPDATA\Logitech",
                     "$env:LOCALAPPDATA\Logitech")
    'Corsair'    = @("$env:LOCALAPPDATA\Corsair", "$env:APPDATA\Corsair", "$env:ProgramData\Corsair")
    'SteelSeries'= @("$env:ProgramData\SteelSeries", "$env:LOCALAPPDATA\SteelSeries", "$env:APPDATA\SteelSeries")
    'ROCCAT'     = @("$env:LOCALAPPDATA\ROCCAT", "$env:APPDATA\ROCCAT", "$env:ProgramData\ROCCAT")
    'ASUS'       = @("$env:ProgramData\ASUS", "$env:LOCALAPPDATA\ASUS", "$env:APPDATA\ASUS")
    'HyperX'     = @("$env:LOCALAPPDATA\HyperX", "$env:ProgramData\HyperX")
    'Keychron'   = @("$env:LOCALAPPDATA\Keychron", "$env:APPDATA\Keychron")
}

function Get-BrandKind([string]$instanceId) {
    if ($instanceId -match '^BTHENUM|^BTHLE') { return '蓝牙' }
    if ($instanceId -match '^USB\\') { return 'USB' }
    if ($instanceId -match 'VID_[0-9A-F]{4}&PID_[0-9A-F]{4}') { return 'USB/接收器' }
    if ($instanceId -match '^HID\\SYNA') { return '内置(触摸板等)' }
    if ($instanceId -match 'VHF') { return '虚拟设备' }
    return '未知'
}

# ---------- 1. 系统信息 ----------
Add-Section '系统信息'
try {
    $os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
    $build = $os.CurrentBuild
    if ($os.UBR) { $build = "$($os.CurrentBuild).$($os.UBR)" }
    Add-Line ("采集时间   : " + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
    Add-Line ("计算机名   : " + $env:COMPUTERNAME)
    Add-Line ("用户名     : " + $env:USERNAME)
    Add-Line ("系统       : " + $os.ProductName + " " + $os.DisplayVersion + " (build " + $build + ")")
    Add-Line ("架构       : " + $env:PROCESSOR_ARCHITECTURE + " / PowerShell " + $PSVersionTable.PSVersion.ToString())
    Add-Line ("语言/区域  : " + (Get-Culture).Name + " / " + (Get-WinSystemLocale).Name)
    $dpi = (Get-ItemProperty 'HKCU:\Control Panel\Desktop' -Name LogPixels -ErrorAction SilentlyContinue).LogPixels
    Add-Line ("缩放       : LogPixels=" + $dpi)
    Get-CimInstance Win32_DesktopMonitor -ErrorAction SilentlyContinue |
        ForEach-Object { Add-Line ("显示器     : " + $_.Name + " " + $_.ScreenWidth + "x" + $_.ScreenHeight) }
} catch { Add-Line ("系统信息读取失败: " + $_.Exception.Message) }

# ---------- 2. 输入设备 ----------
Add-Section '鼠标 / 键盘 / HID 设备'
try {
    $devices = Get-PnpDevice -Class Mouse, Keyboard, HIDClass -ErrorAction SilentlyContinue |
        Where-Object { $_.Status -eq 'OK' -or $_.Status -eq 'Unknown' } |
        Sort-Object Class, FriendlyName
    foreach ($d in $devices) {
        $vid = ''
        if ($d.InstanceId -match 'VID_([0-9A-F]{4})') { $vid = $Matches[1] }
        $pid2 = ''
        if ($d.InstanceId -match 'PID_([0-9A-F]{4})') { $pid2 = $Matches[1] }
        Add-Line ("[{0}] {1}" -f $d.Class, $d.FriendlyName)
        Add-Line ("    VID/PID : " + $vid + "/" + $pid2 + "   连接: " + (Get-BrandKind $d.InstanceId) + "   状态: " + $d.Status)
        Add-Line ("    实例ID  : " + $d.InstanceId)
    }
    if (-not $devices) { Add-Line '(没有读到输入设备)' }
} catch { Add-Line ("设备枚举失败: " + $_.Exception.Message) }

# ---------- 3. 已安装品牌软件 ----------
Add-Section '已安装的品牌软件（注册表卸载项）'
$uninstallRoots = @(
    'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',
    'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall',
    'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'
)
$found = $false
foreach ($r in $uninstallRoots) {
    try {
        Get-ChildItem $r -ErrorAction SilentlyContinue | ForEach-Object {
            $p = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue
            $name = $p.DisplayName
            if (-not $name) { return }
            if ($name -match $brandPattern) {
                $found = $true
                Add-Line ("- " + $name + "   版本 " + $p.DisplayVersion + "   发布者 " + $p.Publisher)
                if ($p.InstallLocation) { Add-Line ("    安装位置: " + $p.InstallLocation) }
            }
        }
    } catch { }
}
if (-not $found) { Add-Line '(没有匹配到已知品牌软件)' }

# ---------- 4. 相关进程 ----------
Add-Section '正在运行的相关进程'
try {
    $procPattern = 'synapse|razer|LGHUB|logi|corsair|icue|steelseries|gg|roccat|armoury|asus|hyperx|keychron'
    $procs = Get-Process -ErrorAction SilentlyContinue |
        Where-Object { $_.ProcessName -match $procPattern } |
        Sort-Object ProcessName -Unique
    foreach ($p in $procs) { Add-Line ("- " + $p.ProcessName) }
    if (-not $procs) { Add-Line '(没有匹配到)' }
} catch { }

# ---------- 5. 电池类线索 ----------
Add-Section '系统电池类信息（外设通常读不到）'
try {
    $bat = Get-CimInstance -Namespace root\WMI -ClassName BatteryStatus -ErrorAction SilentlyContinue
    if ($bat) {
        foreach ($b in $bat) {
            Add-Line ("WMI BatteryStatus: " + $b.InstanceName + " 剩余=" + $b.EstimatedChargeRemaining)
        }
    } else { Add-Line 'WMI BatteryStatus: 无' }
    Get-PnpDevice -ErrorAction SilentlyContinue |
        Where-Object { $_.FriendlyName -match 'Battery|电池' } |
        Select-Object -First 10 |
        ForEach-Object { Add-Line ("PnP: " + $_.FriendlyName + "  " + $_.InstanceId) }
} catch { }

# ---------- 6. 品牌目录清单 ----------
Add-Section '品牌目录与日志文件'
$existingDirs = New-Object System.Collections.ArrayList
foreach ($brand in $candidates.Keys) {
    foreach ($dir in $candidates[$brand]) {
        if (Test-Path -LiteralPath $dir) {
            [void]$existingDirs.Add([pscustomobject]@{ Brand = $brand; Path = $dir })
        }
    }
}

# 兜底：在 LOCALAPPDATA / APPDATA / ProgramData 顶层按关键字找一遍
foreach ($base in @($env:LOCALAPPDATA, $env:APPDATA, $env:ProgramData)) {
    try {
        Get-ChildItem $base -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match $brandPattern } |
            ForEach-Object {
                if (-not ($existingDirs | Where-Object { $_.Path -eq $_.FullName })) {
                    [void]$existingDirs.Add([pscustomobject]@{ Brand = '(关键字匹配)'; Path = $_.FullName })
                }
            }
    } catch { }
}

Add-Line ("共找到 " + $existingDirs.Count + " 个相关目录")
Add-Line ''
foreach ($dirInfo in $existingDirs) {
    Add-Line ('-' * 60)
    Add-Line ("目录: " + $dirInfo.Path + "   [" + $dirInfo.Brand + "]")
    try {
        Get-ChildItem -LiteralPath $dirInfo.Path -ErrorAction SilentlyContinue |
            Select-Object -First 30 |
            ForEach-Object {
                $type = if ($_.PSIsContainer) { 'DIR ' } else { 'FILE' }
                $size = if ($_.PSIsContainer) { '' } else { ' ' + [Math]::Round($_.Length / 1KB, 1) + ' KB' }
                $time = $_.LastWriteTime.ToString('yyyy-MM-dd HH:mm')
                Add-Line ("  {0} {1}{2}  {3}" -f $type, $_.Name, $size, $time)
            }
    } catch { Add-Line ("  列出失败: " + $_.Exception.Message) }

    # 找 2 层以内最新的日志/配置，抄末尾一段
    try {
        $files = Get-ChildItem -LiteralPath $dirInfo.Path -Recurse -Depth 1 -File -ErrorAction SilentlyContinue |
            Where-Object { $_.Extension -match '^\.(log|txt|json|xml|ini|cfg)$' } |
            Sort-Object LastWriteTime -Descending |
            Select-Object -First 3
        foreach ($f in $files) {
            Add-Line ("  最新文件: " + $f.FullName + "  " + [Math]::Round($f.Length / 1KB, 1) + " KB  " + $f.LastWriteTime.ToString('yyyy-MM-dd HH:mm'))
            $safeName = ($dirInfo.Brand + '_' + $f.Name) -replace '[\\/:*?"<>|]', '_'
            $dest = Join-Path $sampleDir $safeName
            try {
                $tail = Get-Content -LiteralPath $f.FullName -Tail 200 -ErrorAction SilentlyContinue
                $tail | Out-File -LiteralPath $dest -Encoding UTF8
            } catch { Add-Line ("    读取失败: " + $_.Exception.Message) }
        }
    } catch { }
}

# ---------- 7. 已装应用（快捷方式）----------
Add-Section '开始菜单里疑似品牌名的程序'
try {
    $dirs = @(
        "$env:ProgramData\Microsoft\Windows\Start Menu\Programs",
        "$env:APPDATA\Microsoft\Windows\Start Menu\Programs"
    )
    $hits = @()
    foreach ($d in $dirs) {
        if (-not (Test-Path $d)) { continue }
        $hits += Get-ChildItem $d -Recurse -File -ErrorAction SilentlyContinue |
            Where-Object { $_.BaseName -match $brandPattern } |
            Select-Object -First 40
    }
    if ($hits) { $hits | ForEach-Object { Add-Line ("- " + $_.BaseName) } }
    else { Add-Line '(没有匹配到)' }
} catch { }

# ---------- 写出 ----------
$reportPath = Join-Path $outDir '设备报告.txt'
try {
    $sb.ToString() | Out-File -LiteralPath $reportPath -Encoding UTF8
} catch {
    Write-Host ("写报告失败: " + $_.Exception.Message) -ForegroundColor Red
}

$zipPath = Join-Path $root ("设备报告_" + $stamp + ".zip")
try {
    if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
    Compress-Archive -LiteralPath $outDir -DestinationPath $zipPath -Force
    Remove-Item $outDir -Recurse -Force -ErrorAction SilentlyContinue
} catch {
    Write-Host ("压缩失败，报告仍在文件夹里: " + $outDir) -ForegroundColor Yellow
    $zipPath = $outDir
}

Write-Host ''
Write-Host '==============================================' -ForegroundColor Green
Write-Host ' 设备报告已生成' -ForegroundColor Green
Write-Host (' ' + $zipPath)
Write-Host '==============================================' -ForegroundColor Green
Write-Host ''
Write-Host '把这个 zip 发回给对方即可。' -ForegroundColor Gray
Write-Host '（里面会包含计算机名、用户名路径和日志片段，发送前可以先打开看一遍。）' -ForegroundColor Gray
Write-Host ''
try { Start-Process explorer.exe -ArgumentList ('/select,"' + $zipPath + '"') } catch { }
