$ErrorActionPreference = 'SilentlyContinue'
$devs = Get-PnpDevice -PresentOnly
$info = @{}
foreach ($d in $devs) {
    $p = (Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName 'DEVPKEY_Device_Parent').Data
    $l = (Get-PnpDeviceProperty -InstanceId $d.InstanceId -KeyName 'DEVPKEY_Device_LocationInfo').Data
    $info[$d.InstanceId] = [pscustomobject]@{ Name = $d.FriendlyName; Class = $d.Class; Parent = $p; Loc = $l }
}

$kids = @{}
foreach ($id in $info.Keys) {
    $par = $info[$id].Parent
    if ($par) {
        if (-not $kids.ContainsKey($par)) { $kids[$par] = New-Object System.Collections.ArrayList }
        [void]$kids[$par].Add($id)
    }
}

function Show-Node([string]$id, [int]$depth) {
    $n = $info[$id]
    if (-not $n) { return }
    $loc = if ($n.Loc) { $n.Loc } else { '' }
    ('{0}{1} [{2}] {3}' -f ('  ' * $depth), $n.Name, $loc, $id) | Write-Output
    if ($kids.ContainsKey($id)) {
        foreach ($c in $kids[$id]) { Show-Node $c ($depth + 1) }
    }
}

Write-Output '== USB hubs with children =='
foreach ($id in $info.Keys) {
    if ($info[$id].Class -eq 'USB' -and $info[$id].Name -match '集线器|Hub|hub') {
        $hasHubChild = $false
        if ($kids.ContainsKey($id)) {
            foreach ($c in $kids[$id]) { if ($info[$c].Name -match '集线器|Hub') { $hasHubChild = $true } }
        }
        if ($kids.ContainsKey($id)) {
            Show-Node $id 0
            Write-Output ''
        }
    }
}
