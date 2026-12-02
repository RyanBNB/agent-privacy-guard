$port = 18888
$url = "http://127.0.0.1:$port/"

function Test-LocalPort($p) {
    try {
        $c = New-Object System.Net.Sockets.TcpClient
        $c.Connect("127.0.0.1", $p)
        $c.Close()
        return $true
    } catch {
        return $false
    }
}

if (-not (Test-LocalPort $port)) {
    $uiScript = Join-Path $PSScriptRoot "ui.py"
    Start-Process -FilePath "pythonw.exe" -ArgumentList "`"$uiScript`"" -WindowStyle Hidden
    for ($i = 0; $i -lt 20; $i++) {
        Start-Sleep -Milliseconds 250
        if (Test-LocalPort $port) { break }
    }
}

Start-Process $url
Start-Sleep -Milliseconds 500

$wshell = New-Object -ComObject WScript.Shell
$null = $wshell.AppActivate('Privacy Guard')
$null = $wshell.AppActivate('Chrome')

Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win32Focus {
    [DllImport("user32.dll")]
    public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")]
    public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")]
    public static extern bool IsIconic(IntPtr hWnd);
    [DllImport("user32.dll")]
    public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")]
    public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);
    [DllImport("kernel32.dll")]
    public static extern uint GetCurrentThreadId();
    [DllImport("user32.dll")]
    public static extern bool AttachThreadInput(uint idAttach, uint idAttachTo, bool fAttach);
}
"@

$chrome = Get-Process chrome -ErrorAction SilentlyContinue |
    Where-Object { $_.MainWindowHandle -ne 0 } |
    Select-Object -First 1

if ($chrome) {
    $hwnd = $chrome.MainWindowHandle
    if ([Win32Focus]::IsIconic($hwnd)) {
        [Win32Focus]::ShowWindow($hwnd, 9) | Out-Null
    } else {
        [Win32Focus]::ShowWindow($hwnd, 5) | Out-Null
    }
    $fg = [Win32Focus]::GetForegroundWindow()
    $pidOut = 0
    $fgThread = [Win32Focus]::GetWindowThreadProcessId($fg, [ref]$pidOut)
    $curThread = [Win32Focus]::GetCurrentThreadId()
    if ($fgThread -ne 0 -and $fgThread -ne $curThread) {
        [Win32Focus]::AttachThreadInput($curThread, $fgThread, $true) | Out-Null
        [Win32Focus]::SetForegroundWindow($hwnd) | Out-Null
        [Win32Focus]::AttachThreadInput($curThread, $fgThread, $false) | Out-Null
    } else {
        [Win32Focus]::SetForegroundWindow($hwnd) | Out-Null
    }
}
