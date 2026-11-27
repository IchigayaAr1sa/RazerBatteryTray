' ============================================================
'  Razer Mouse Battery Tray - silent launcher (no console)
'  Double-click this file to start the tray program.
'  Uses RazerBatteryTray.exe when it sits next to this file
'  (no Python needed), otherwise falls back to razer_tray.py.
' ============================================================
Option Explicit

Dim fso, sh, base, script, app, launcher, folder, sub_, exe
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh  = CreateObject("WScript.Shell")

base = fso.GetParentFolderName(WScript.ScriptFullName)
app  = base & "\RazerBatteryTray.exe"

' 1) packaged exe (the install created by 安装.cmd has this one)
If fso.FileExists(app) Then
    sh.Run """" & app & """", 0, False
    WScript.Quit 0
End If

script = base & "\razer_tray.py"

If Not fso.FileExists(script) Then
    MsgBox "Neither RazerBatteryTray.exe nor razer_tray.py was found next to this launcher:" & vbCrLf & base, 16, "Razer Battery Tray"
    WScript.Quit 1
End If

' 2) Python launcher (pyw.exe) - preferred, keeps the console hidden
Dim cands
cands = Array( _
    sh.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python\Launcher\pyw.exe"), _
    sh.ExpandEnvironmentStrings("%WINDIR%\pyw.exe"), _
    "C:\Windows\pyw.exe" )
For Each launcher In cands
    If fso.FileExists(launcher) Then
        sh.Run """" & launcher & """ -3 """ & script & """", 0, False
        WScript.Quit 0
    End If
Next

' 3) pythonw.exe inside a normal per-user Python installation
On Error Resume Next
Set folder = fso.GetFolder(sh.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python"))
On Error GoTo 0
If Not folder Is Nothing Then
    For Each sub_ In folder.SubFolders
        exe = sub_.Path & "\pythonw.exe"
        If fso.FileExists(exe) Then
            sh.Run """" & exe & """ """ & script & """", 0, False
            WScript.Quit 0
        End If
    Next
End If

' 4) last resort: pythonw.exe from PATH
On Error Resume Next
sh.Run "pythonw.exe """ & script & """", 0, False
If Err.Number = 0 Then WScript.Quit 0

MsgBox "Python 3 was not found. Please install Python 3 and tick ""Add python.exe to PATH"".", 16, "Razer Battery Tray"
WScript.Quit 1
